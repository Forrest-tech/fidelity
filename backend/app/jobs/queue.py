# -*- coding: utf-8 -*-
"""异步任务队列（规格 §5.1-5.2）。
解析/OCR/对比全部入队，后台 worker 执行，HTTP 立即返回 job_id，前端轮询进度。
任务持久化在 trust.db 的 job 表，重启不丢。
"""
import uuid, threading, time, traceback
from .. import db
from . import capacity

_MAX_WORKERS = 2  # 并发 worker（本地单用户，避免多开 PaddleOCR 抢内存）


def _max_parallel() -> int:
    """At most this many files of one run are read at once (FIDELITY_MAX_PARALLEL). By default no cap: a run alone on
    the machine takes all the free capacity (the owner, 2026-11-30: on the 12-core Mac mini a run held 4 of 12 points,
    so a scan and two text files were read at a time while 8 cores idled). The capacity points already follow the
    machine's cores and free memory, and each reader's OCR threads are cores / readers."""
    import os
    v = os.environ.get("FIDELITY_MAX_PARALLEL", "").strip()
    return int(v) if v.isdigit() and int(v) > 0 else 10 ** 6


def _now(row) -> bool:
    """Did a person ask for this run to start now? (Run now / Run first.) It then shares the machine at once."""
    import json
    try:
        return bool(json.loads(row["rel"] or "{}").get("now"))
    except (ValueError, TypeError, AttributeError):
        return False


def _rebalance():
    try:
        from . import rooms
        rooms.rebalance()
    except Exception:                                      # noqa: BLE001 - sharing must never stop the queue
        traceback.print_exc()


def _publish_keys(row):
    """The documents a publishing job writes (from its plan), or None when it is not one / cannot be read."""
    import json
    try:
        plan = json.loads(row["rel"] or "{}").get("publish_from")
        if not plan:
            return None
        with open(plan, encoding="utf-8") as f:
            items = json.load(f).get("items") or []
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    keys = set()
    for it in items:
        k = (it.get("out_dir") or it.get("rel") or "").replace("\\", "/")
        keys.add((k[len("_pending/"):] if k.startswith("_pending/") else k).lower())
    return keys


def _shares_dest(cand, running) -> bool:
    """May this job write its output folder while the running jobs that write it go on? Two publishes into one
    library may, when they write different documents (owner, 2026-12-01: 'when anything is free, run it'); the
    ledger and the release numbering are locked between them. The same document twice still waits."""
    mine = _publish_keys(cand)
    if mine is None:
        return False
    for r in running:
        if r["dest_key"] != cand["dest_key"]:
            continue
        theirs = _publish_keys(r)
        if theirs is None or mine & theirs:
            return False
    return True


def _parallel(row) -> bool:
    """Can this job read several files at once? (A room's distill run says so in its parameters.)"""
    import json
    try:
        return bool(json.loads(row["rel"] or "{}").get("parallel"))
    except (ValueError, TypeError, AttributeError):
        return False


class Interrupted(RuntimeError):
    """A run's process ended without finishing (killed, the machine restarted). Work already done is kept,
    so the run can simply be started again and carries on."""


class JobQueue:
    def __init__(self):
        self._handlers = {}
        self._threads = []
        self._stop = False
        self._wake = threading.Event()
        self._claim_lock = threading.Lock()      # capacity is checked and a job taken as one step
        self.after_done = []                     # callables(job_dict), run once a job has finished well

    def register(self, kind, fn):
        self._handlers[kind] = fn

    def submit(self, kind, rel="", message="", *, room_id=None, priority=1, points=0, dest_key=None):
        """Queue a job. `points` is how much machine capacity a run needs (0 = does not count against capacity),
        `priority` 0 low / 1 normal / 2 high, `dest_key` names an output folder that only one run may write at a time."""
        jid = uuid.uuid4().hex[:12]
        now = db.now()

        def _do():
            con = db.trust_rw()
            try:
                con.execute(
                    "INSERT INTO job(id,kind,rel,status,progress,message,created_at,updated_at,room_id,priority,points,dest_key) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (jid, kind, rel, "queued", 0.0, message, now, now, room_id, priority, points, dest_key),
                )
                con.commit()
            finally:
                con.close()

        # WAL 下多 worker + 主线程并发时偶发 "readonly database" 瞬时降级，重试吸收
        db.trust_write(_do)
        self._wake.set()
        return jid

    def _update(self, jid, **kw):
        kw["updated_at"] = db.now()
        sets = ",".join("%s=?" % k for k in kw)

        def _do():
            con = db.trust_rw()
            try:
                con.execute("UPDATE job SET %s WHERE id=?" % sets, (*kw.values(), jid))
                con.commit()
            finally:
                con.close()

        db.trust_write(_do)
        if kw.get("status") == "done":
            row = self.get(jid)
            for hook in self.after_done:
                try:
                    hook(row)
                except Exception:                              # noqa: BLE001 - a follow-up must never break the job itself
                    traceback.print_exc()

    def _claim(self):
        """Take the next job that may start now.

        Order: higher priority first, then oldest. A job is skipped for now (not dropped) when its capacity points
        do not fit beside what is already running, or when another running job writes the same output folder.
        A job larger than the whole machine still runs, but alone. The take itself is atomic: a worker only gets
        the job if ITS update moved the row from queued to running (found in testing: one Dropbox sync started
        twice and the copies collided on the same file)."""
        with self._claim_lock:
            con = db.trust_rw()
            try:
                for _ in range(5):
                    rows = con.execute(
                        "SELECT * FROM job WHERE status='queued' ORDER BY COALESCE(priority,1) DESC, created_at").fetchall()
                    if not rows:
                        return None
                    running = con.execute("SELECT points, dest_key, rel FROM job WHERE status='running'").fetchall()
                    used = sum((r["points"] or 0) for r in running)
                    busy = {r["dest_key"] for r in running if r["dest_key"]}
                    cap = capacity.points()
                    row = None
                    for cand in rows:
                        pts = cand["points"] or 0
                        # a run a person started by hand shares the machine at once (owner, 2026-12-01: "I want to
                        # run this one and cannot"); the others wait for free cores as before
                        if pts and used and used + pts > cap and not (_parallel(cand) and _now(cand)):
                            continue
                        if cand["dest_key"] and cand["dest_key"] in busy and not _shares_dest(cand, running):
                            continue
                        row = cand
                        break
                    if row is None:
                        return None
                    pts = row["points"] or 0
                    if pts and _parallel(row):
                        # a run that can read several files at once takes as many slots as are free now (at least
                        # one; FIDELITY_MAX_PARALLEL can cap it), and holds them, so the next run does not overload
                        # the machine; it gets the machine to itself when it is alone
                        free = max(0, cap - used)
                        pts *= max(1, min(_max_parallel(), free // pts))
                    cur = con.execute("UPDATE job SET status='running', points=?, updated_at=? WHERE id=? AND status='queued'",
                                      (pts or row["points"], db.now(), row["id"]))
                    con.commit()
                    if cur.rowcount == 1:
                        job = dict(row)
                        job["status"], job["points"] = "running", pts or row["points"]
                        return job
                return None                               # lost every race this round; try again on the next tick
            finally:
                con.close()

    def get(self, jid):
        con = db.trust_rw()
        row = con.execute("SELECT * FROM job WHERE id=?", (jid,)).fetchone()
        con.close()
        return dict(row) if row else None

    def _loop(self):
        while not self._stop:
            job = self._claim()
            if not job:
                self._wake.wait(2.0)
                self._wake.clear()
                continue
            base_kind = job["kind"].split(":", 1)[0]
            fn = self._handlers.get(base_kind)
            if job.get("room_id"):
                _rebalance()                       # the cores are shared among the runs going now
            try:
                if not fn:
                    raise RuntimeError("no handler for kind=%s" % job["kind"])
                # handler(job_dict, report)  report(progress:0-100, message:str)
                fn(job, lambda p, m="": self._update(job["id"], progress=p, message=m))
                self._update(job["id"], status="done", progress=100.0, message="完成")
            except Interrupted as e:
                self._update(job["id"], status="interrupted", message=str(e)[:500])
            except Exception as e:
                self._update(job["id"], status="error", message=str(e)[:500])
                traceback.print_exc()
            finally:
                if job.get("room_id"):
                    _rebalance()                   # its cores go to the runs still going
                    self._wake.set()

    def start(self, n=None):
        n = n or max(_MAX_WORKERS, capacity.points() + 1)     # one worker per capacity point, plus one for light jobs
        for i in range(n):
            t = threading.Thread(target=self._loop, daemon=True, name="job-%d" % i)
            t.start()
            self._threads.append(t)

    def stop(self):
        self._stop = True
        self._wake.set()


queue = JobQueue()
