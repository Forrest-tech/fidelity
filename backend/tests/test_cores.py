"""Cores for distilling (owner, 2026-12-01): a person chooses how many, so other programs on the Mac stay quick."""
import json

from app import config, db
from app.distill import control
from app.jobs import capacity as C, rooms as R, sync_job as S


def test_a_chosen_core_count_bounds_the_capacity_and_can_go_back_to_automatic(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FIDELITY_CAPACITY_POINTS", raising=False)
    monkeypatch.setattr(C, "cpu_count", lambda: 12)
    monkeypatch.setattr(C, "auto_points", lambda *a: 12)
    monkeypatch.setattr(C, "available_memory_bytes", lambda: None)      # the test machine's free memory must not count
    assert C.chosen() is None and C.points(avail=None) == 12
    assert C.choose(8) == 8 and C.points(avail=None) == 8
    assert C.choose(40) == 12 and C.choose(0) == 1                    # never more than the machine, at least one
    assert C.choose(None) is None and C.points(avail=None) == 12


def test_lowering_the_cores_reaches_a_running_run(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FIDELITY_CAPACITY_POINTS", raising=False)
    monkeypatch.setattr(C, "cpu_count", lambda: 12)
    monkeypatch.setattr(C, "auto_points", lambda *a: 12)
    monkeypatch.setattr(C, "available_memory_bytes", lambda: None)      # the test machine's free memory must not count
    db.init_trust()
    r = R.create_room("Big", "t")
    con = db.trust_rw()
    con.execute("DELETE FROM job")
    con.execute("INSERT INTO job(id, kind, rel, status, room_id, points, created_at, updated_at) "
                "VALUES('j1','dropbox_sync','{\"parallel\": true}','running',?,12,0,0)", (r["id"],))
    con.commit()
    con.close()
    control.write(S.control_path(r["id"]), parked=["/a.pdf"])
    view = R.set_capacity(6)
    assert view["capacity"] == 6 and view["chosen"] == 6
    d = json.load(open(S.control_path(r["id"])))
    assert d == {"parked": ["/a.pdf"], "points": 6}                    # the paused files are kept
    assert control.points(S.control_path(r["id"])) == 6
    con = db.trust_rw()
    assert con.execute("SELECT points FROM job WHERE id='j1'").fetchone()[0] == 6
    con.execute("DELETE FROM job")
    con.commit()
    con.close()


def test_each_ocr_reader_gets_three_threads_counted_from_the_runs_cores(monkeypatch):
    from app.distill import pipeline as P
    for workers, want in ((12, "3"), (6, "3"), (2, "3"), (1, None)):
        monkeypatch.delenv("FIDELITY_OCR_THREADS", raising=False)
        r = P.Readers(workers)
        try:
            import os
            assert os.environ.get("FIDELITY_OCR_THREADS") == want
        finally:
            r.close()



def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FIDELITY_CAPACITY_POINTS", raising=False)
    monkeypatch.setattr(C, "cpu_count", lambda: 12)
    monkeypatch.setattr(C, "auto_points", lambda *a: 12)
    monkeypatch.setattr(C, "available_memory_bytes", lambda: None)      # the test machine's free memory must not count
    db.init_trust()
    con = db.trust_rw()
    con.execute("DELETE FROM job")
    con.commit()
    con.close()


def _run(jid, room_id, created, paused=None, status="running", now=False):
    con = db.trust_rw()
    rel = json.dumps({"parallel": True, "unit_points": 2, **({"now": True} if now else {})})
    con.execute("INSERT INTO job(id, kind, rel, status, room_id, points, priority, created_at, updated_at, paused_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)", (jid, "dropbox_sync", rel, status, room_id, 2, 1, created, created, paused))
    con.commit()
    con.close()


def _points():
    con = db.trust_rw()
    try:
        return {r["id"]: r["points"] for r in con.execute("SELECT id, points FROM job")}
    finally:
        con.close()


def test_runs_going_at_once_share_the_cores_and_a_paused_one_gives_its_share_back(tmp_path, monkeypatch):
    """Owner, 2026-12-01: a paused room held all 12 cores and the next room only waited."""
    _setup(tmp_path, monkeypatch)
    a, b = R.create_room("A", "t"), R.create_room("B", "t")
    _run("ja", a["id"], 1)
    _run("jb", b["id"], 2)
    assert R.rebalance() == {"ja": 6, "jb": 6} and _points() == {"ja": 6, "jb": 6}
    assert control.points(S.control_path(a["id"])) == 6
    con = db.trust_rw()
    con.execute("UPDATE job SET paused_at=5 WHERE id='ja'")
    con.commit()
    con.close()
    R.rebalance()
    assert _points() == {"ja": 0, "jb": 12} and control.points(S.control_path(b["id"])) == 12


def test_a_run_started_by_hand_starts_at_once_and_one_from_the_queue_waits(tmp_path, monkeypatch):
    from app.jobs.queue import JobQueue
    _setup(tmp_path, monkeypatch)
    a, b, c = R.create_room("A", "t"), R.create_room("B", "t"), R.create_room("C", "t")
    _run("ja", a["id"], 1)
    R.rebalance()                                                      # A has all 12
    _run("jc", c["id"], 2, status="queued")                            # waiting in the queue
    q = JobQueue()
    assert q._claim() is None                                          # the machine is full: it waits
    _run("jb", b["id"], 3, status="queued", now=True)                  # a person clicked Run on B
    got = q._claim()
    assert got and got["id"] == "jb"
    R.rebalance()
    assert _points()["ja"] == 6 and _points()["jb"] == 6 and _points()["jc"] == 2


def test_a_publish_waiting_for_the_same_library_says_which_room_writes_it(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    a, b = R.create_room("Australian Standards", "t"), R.create_room("n2_Technical", "t")
    con = db.trust_rw()
    for jid, rid, st, at in (("pa", a["id"], "running", 1), ("pb", b["id"], "queued", 2)):
        con.execute("INSERT INTO job(id, kind, rel, status, room_id, points, priority, dest_key, created_at, updated_at) "
                    "VALUES(?,?,?,?,?,0,1,?,?,?)", (jid, "dropbox_sync", '{"publish_from": "x"}', st, rid, "dropbox:/lib", at, at))
    con.commit()
    con.close()
    assert R.summary(R.get_room(b["id"]))["job"]["waits_for"] == "Australian Standards"


def test_two_publishes_into_one_library_run_together_unless_they_write_the_same_document(tmp_path, monkeypatch):
    """Owner, 2026-12-01: 'when anything is free, run it' - a publish waited only because another wrote the library."""
    from app.jobs.queue import JobQueue
    _setup(tmp_path, monkeypatch)
    a, b, c = R.create_room("A", "t"), R.create_room("B", "t"), R.create_room("C", "t")

    def plan(name, keys):
        p = tmp_path / f"{name}.json"
        p.write_text(json.dumps({"items": [{"rel": "/" + k, "out_dir": "_pending/" + k} for k in keys]}))
        return str(p)
    con = db.trust_rw()
    rows = (("pa", a["id"], "running", 1, plan("a", ["AS/x.pdf.md", "AS/y.pdf.md"])),
            ("pb", b["id"], "queued", 2, plan("b", ["N2/z.pdf.md"])),
            ("pc", c["id"], "queued", 3, plan("c", ["AS/y.pdf.md"])))
    for jid, rid, st, at, pl in rows:
        con.execute("INSERT INTO job(id, kind, rel, status, room_id, points, priority, dest_key, created_at, updated_at) "
                    "VALUES(?,?,?,?,?,0,1,?,?,?)", (jid, "dropbox_sync", json.dumps({"publish_from": pl}), st, rid,
                                                    "dropbox:/lib", at, at))
    con.commit()
    con.close()
    q = JobQueue()
    got = q._claim()
    assert got and got["id"] == "pb"                                   # different documents: starts now
    assert q._claim() is None                                          # C writes y.pdf.md like A: it waits


def test_two_runs_writing_one_ledger_keep_both_entries(tmp_path):
    from app.distill.ledger import Ledger
    p = str(tmp_path / "ledger.json")
    one, two = Ledger(p, "src"), Ledger(p, "src")                     # both read it before either writes
    one.record("/a.pdf", "h1", "v", "PASS")
    two.record("/b.pdf", "h2", "v", "PASS")
    again = Ledger(p, "src")
    assert set(again.docs) == {"/a.pdf", "/b.pdf"}
