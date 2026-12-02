# -*- coding: utf-8 -*-
"""Distillation rooms: file states, thresholds, folder roll-ups, the queue (priority, capacity, output conflicts), the API."""
import asyncio
import json
import os

import pytest
from fastapi.testclient import TestClient

from app import db
from app.auth.models import Role, User
from app.auth.schemas import UserCreate
from app.auth.users import UserManager
from app.jobs import capacity, rooms as R
from app.jobs.queue import JobQueue, queue
from app.main import app
from app.migrate import upgrade
from app.orm import SessionLocal
from fastapi_users.db import SQLAlchemyUserDatabase

PW = "correct-horse-battery"
SRC = "/as 3500"
DST = "/Transfer_Md/as 3500"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    db.init_trust()
    con = db.trust_rw()
    for t in ("room_file", "room"):
        con.execute(f"DELETE FROM {t}")
    con.execute("DELETE FROM job")
    con.commit()
    con.close()
    monkeypatch.setenv("FIDELITY_CAPACITY_POINTS", "2")
    yield


def _file_event(rel, acc, **kw):
    ev = {"t": 1.0, "type": "file", "rel": rel, "kind": "pdf", "outcome": "result", "accuracy": acc, "diffs": 0,
          "number_diffs": 0, "parts": {}, "pages": 10}
    ev.update(kw)
    return ev


def _load(room_id, events, job="j1"):
    con = db.trust_rw()
    for ev in events:
        R.apply_event(con, room_id, job, ev)
    con.commit()
    con.close()


def _room(**fields):
    r = R.create_room(None, "t@example.com")
    return R.update_room(r["id"], fields) if fields else r


# ------------------------------------------------------------------ rooms
def test_rooms_get_default_names_and_can_be_renamed():
    a, b = R.create_room(None, "t"), R.create_room(None, "t")
    assert (a["name"], b["name"]) == ("蒸馏室 1", "蒸馏室 2")
    assert R.update_room(a["id"], {"name": "AS 3500"})["name"] == "AS 3500"
    with pytest.raises(R.RoomError):
        R.update_room(a["id"], {"name": "  "})


def test_locations_and_settings_are_validated():
    r = _room()
    with pytest.raises(R.RoomError):
        R.update_room(r["id"], {"source": "C:/Users/x"})
    with pytest.raises(R.RoomError):
        R.update_room(r["id"], {"threshold": 20})
    with pytest.raises(R.RoomError):
        R.update_room(r["id"], {"mode": "publish"})
    ok = R.update_room(r["id"], {"source": SRC, "dest": DST, "threshold": 98.5, "mode": "upload"})
    assert ok["source"]["kind"] == "dropbox" and ok["threshold"] == 98.5 and ok["mode"] == "upload"
    assert R.update_room(r["id"], {"dest": None})["dest"] is None


def test_running_a_room_needs_its_input_and_for_upload_its_output():
    r = _room()
    with pytest.raises(R.RoomError):
        R.submit_run(r["id"])
    R.update_room(r["id"], {"source": SRC, "mode": "upload"})
    with pytest.raises(R.RoomError):
        R.submit_run(r["id"])
    R.update_room(r["id"], {"mode": "distill"})
    jid = R.submit_run(r["id"])
    assert jid and queue.get(jid)["room_id"] == r["id"]
    with pytest.raises(R.RoomError):                        # one queued or running run per room
        R.submit_run(r["id"])


LINK = "https://www.dropbox.com/scl/fo/abc123/def456?rlkey=k1&dl=0"


def _fake_dropbox(monkeypatch, path="/as 3500"):
    from app.distill import dropbox_io as D
    calls = []
    monkeypatch.setattr(D, "client", lambda role="writer": calls.append(role) or object())
    monkeypatch.setattr(D, "canonical", lambda dbx, raw: raw)
    monkeypatch.setattr(D, "link_root", lambda dbx, url: path)
    return calls


def test_a_shared_link_is_kept_with_its_account_path_and_runs_use_the_path(monkeypatch):
    """S-4: five failed runs came from removed or replaced shared links; a run must not depend on the link alone."""
    _fake_dropbox(monkeypatch)
    r = _room(source=LINK)
    assert r["source"] == {"kind": "dropbox", "link": LINK, "path": "/as 3500"}
    jid = R.submit_run(r["id"])
    assert json.loads(queue.get(jid)["rel"])["source_link"] == "/as 3500"


def test_a_folder_path_or_website_address_needs_no_dropbox_call(monkeypatch):
    calls = _fake_dropbox(monkeypatch)
    assert R.update_room(_room()["id"], {"source": "/AS 3500"})["source"]["path"] == "/AS 3500"
    home = "https://www.dropbox.com/home/AS%203500?di=left_nav_browse"
    assert R.update_room(_room()["id"], {"source": home})["source"]["path"] == "/AS 3500"
    assert calls == []


def test_a_link_outside_the_account_or_unreachable_dropbox_keeps_the_link(monkeypatch):
    _fake_dropbox(monkeypatch, path="")                    # shared with us, not in this account: no path exists
    r = _room(source=LINK)
    assert "path" not in r["source"]
    assert json.loads(queue.get(R.submit_run(r["id"]))["rel"])["source_link"] == LINK


def test_a_room_saved_before_the_path_was_known_gets_it_before_the_next_run(monkeypatch):
    r = _room(source=LINK)                                 # Dropbox out of reach (no authorisation in the tests)
    assert "path" not in r["source"]
    _fake_dropbox(monkeypatch)
    jid = R.submit_run(r["id"])
    assert json.loads(queue.get(jid)["rel"])["source_link"] == "/as 3500"
    assert R.get_room(r["id"])["source"]["path"] == "/as 3500"   # kept, so a later dead link changes nothing


# ------------------------------------------------------------------ states
def test_state_follows_the_threshold_without_a_rerun():
    r = _room(source=SRC)
    _load(r["id"], [{"t": 1, "type": "listing", "files": [{"rel": "/a.pdf", "size": 1, "kind": "pdf"},
                                                          {"rel": "/b.pdf", "size": 1, "kind": "pdf"},
                                                          {"rel": "/c.pdf", "size": 1, "kind": "pdf"}]},
                    _file_event("/a.pdf", 99.4), _file_event("/b.pdf", 97.0),
                    _file_event("/c.pdf", None, outcome="unprocessable", reason="download")])
    c = R.counts(R.get_room(r["id"]))
    assert (c["ok"], c["below"], c["unprocessable"], c["total"]) == (1, 1, 1, 3)
    assert c["finished"] == 3 and c["rate"] == 100.0
    R.update_room(r["id"], {"threshold": 97})
    c = R.counts(R.get_room(r["id"]))
    assert (c["ok"], c["below"]) == (2, 0)                   # same results, new judgement


def test_a_number_difference_never_holds_a_file_whose_accuracy_meets_the_threshold():
    """The owner, 2026-11-29: the threshold is about accuracy only; an old room with the guard switched on included."""
    r = _room(source=SRC)
    R.update_room(r["id"], {"number_guard": True})
    _load(r["id"], [_file_event("/a.pdf", 99.4, number_diffs=3, diffs=3), _file_event("/b.pdf", 98.9, number_diffs=0, diffs=2)])
    c = R.counts(R.get_room(r["id"]))
    assert (c["ok"], c["below"]) == (1, 1)
    files = {f["rel"]: f for f in R.find_files(R.get_room(r["id"]))["files"]}
    assert files["/a.pdf"]["state"] == "ok" and files["/a.pdf"]["numbers_open"] == 3      # still listed to look at
    assert files["/b.pdf"]["state"] == "below"


def test_pending_processing_and_unchanged_files():
    r = _room(source=SRC)
    _load(r["id"], [{"t": 1, "type": "listing", "files": [{"rel": "/a.pdf", "size": 5, "kind": "pdf"},
                                                          {"rel": "/b.pdf", "size": 5, "kind": "pdf"}]},
                    {"t": 2, "type": "start", "rel": "/a.pdf"}])
    c = R.counts(R.get_room(r["id"]))
    assert (c["pending"], c["processing"]) == (1, 1) and c["finished"] == 0
    _load(r["id"], [_file_event("/a.pdf", 100.0), {"t": 3, "type": "unchanged", "rel": "/b.pdf"}])
    assert R.counts(R.get_room(r["id"]))["ok"] == 1


def test_files_in_hand_when_a_run_ends_early_go_back_to_waiting():
    """A cancelled or killed run never leaves files showing as "being processed"; finished ones keep their result."""
    r = _room(source=SRC)
    _load(r["id"], [{"t": 1, "type": "listing", "files": [{"rel": f"/{x}.pdf", "size": 5, "kind": "pdf"} for x in "abc"]},
                    {"t": 2, "type": "start", "rel": "/a.pdf"}, {"t": 2, "type": "start", "rel": "/b.pdf"},
                    _file_event("/a.pdf", 100.0)])
    assert R.counts(R.get_room(r["id"]))["processing"] == 1
    R.end_activity(r["id"])
    c = R.counts(R.get_room(r["id"]))
    assert (c["processing"], c["pending"], c["ok"]) == (0, 2, 1)


def test_a_file_removed_from_the_source_before_it_was_distilled_disappears_but_results_stay():
    r = _room(source=SRC)
    _load(r["id"], [{"t": 1, "type": "listing", "files": [{"rel": "/a.pdf", "size": 1, "kind": "pdf"}, {"rel": "/b.pdf", "size": 1, "kind": "pdf"}]},
                    _file_event("/a.pdf", 100.0)])
    _load(r["id"], [{"t": 5, "type": "listing", "files": []}])
    rels = {f["rel"] for f in R.find_files(R.get_room(r["id"]))["files"]}
    assert rels == {"/a.pdf"}


def test_a_deleted_duplicate_or_unreadable_file_leaves_the_list_but_a_result_stays():
    r = _room(source=SRC)
    files = [{"rel": f"/{x}.pdf", "size": 1, "kind": "pdf"} for x in ("a", "dup", "bad")]
    _load(r["id"], [{"t": 1, "type": "listing", "files": files}, _file_event("/a.pdf", 100.0),
                    {"t": 2, "type": "file", "rel": "/dup.pdf", "kind": "pdf", "outcome": "skipped", "reason": "duplicate",
                     "detail": "same content as /a.pdf"},
                    {"t": 3, "type": "file", "rel": "/bad.pdf", "kind": "pdf", "outcome": "unprocessable", "reason": "network"}])
    assert {f["rel"] for f in R.find_files(R.get_room(r["id"]))["files"]} == {"/a.pdf", "/dup.pdf", "/bad.pdf"}
    _load(r["id"], [{"t": 5, "type": "listing", "files": []}])
    assert {f["rel"] for f in R.find_files(R.get_room(r["id"]))["files"]} == {"/a.pdf"}


def test_a_file_that_failed_on_the_network_is_read_again_by_the_next_run(tmp_path, monkeypatch):
    from app.jobs import sync_job as SJ
    r = _room(source=SRC)
    files = [{"rel": f"/{x}.pdf", "size": 1, "kind": "pdf"} for x in ("a", "net", "dl", "prot")]
    _load(r["id"], [{"t": 1, "type": "listing", "files": files}, _file_event("/a.pdf", 100.0),
                    {"t": 2, "type": "file", "rel": "/net.pdf", "kind": "pdf", "outcome": "unprocessable", "reason": "network"},
                    {"t": 3, "type": "file", "rel": "/dl.pdf", "kind": "pdf", "outcome": "unprocessable", "reason": "download"},
                    {"t": 4, "type": "file", "rel": "/prot.pdf", "kind": "pdf", "outcome": "unprocessable", "reason": "protected"}])
    monkeypatch.setattr(SJ, "room_dir", lambda rid: str(tmp_path))
    SJ.write_known(r["id"])
    assert set(json.load(open(tmp_path / "known.json", encoding="utf-8"))) == {"/a.pdf", "/prot.pdf"}


def test_a_scanned_file_makes_later_runs_of_the_room_take_two_points():
    r = _room(source=SRC)
    assert r["points"] == 1
    _load(r["id"], [_file_event("/s.pdf", 80.0, scan=True)])
    assert R.get_room(r["id"])["points"] == 2


def test_event_reader_reads_only_complete_lines_and_continues_where_it_stopped(tmp_path):
    r = _room(source=SRC)
    path = tmp_path / "e.jsonl"
    rd = R.EventReader(r["id"], "j", str(path))
    assert rd.poll() == 0                                    # no file yet
    path.write_text(json.dumps({"t": 1, "type": "listing", "files": [{"rel": "/a.pdf", "kind": "pdf"}]}) + "\n" + '{"t": 2, "type": "fi',
                    encoding="utf-8")
    assert rd.poll() == 1                                    # the half-written second line waits
    with open(path, "a", encoding="utf-8") as f:
        f.write('le", "rel": "/a.pdf", "kind": "pdf", "outcome": "result", "accuracy": 100.0}\n')
    assert rd.poll() == 1
    assert R.counts(R.get_room(r["id"]))["ok"] == 1


# ------------------------------------------------------------------ folder tree
def test_folder_roll_ups_mirror_the_source_structure():
    r = _room(source=SRC)
    files = ["/2003/a.pdf", "/2003/amend/b.pdf", "/2003/amend/c.pdf", "/2018/d.pdf", "/top.pdf"]
    _load(r["id"], [{"t": 1, "type": "listing", "files": [{"rel": f, "size": 1, "kind": "pdf"} for f in files]},
                    _file_event("/2003/a.pdf", 100.0), _file_event("/2003/amend/b.pdf", 90.0),
                    _file_event("/2003/amend/c.pdf", None, outcome="unprocessable", reason="unreadable")])
    room = R.get_room(r["id"])
    top = R.children(room, "")
    assert [f["name"] for f in top["folders"]] == ["2003", "2018"] and [f["name"] for f in top["files"]] == ["top.pdf"]
    y2003 = top["folders"][0]["counts"]
    assert (y2003["total"], y2003["ok"], y2003["below"], y2003["unprocessable"]) == (4 - 1, 1, 1, 1)
    inner = R.children(room, "/2003")
    assert [f["name"] for f in inner["folders"]] == ["amend"] and [f["name"] for f in inner["files"]] == ["a.pdf"]
    only_bad = R.children(room, "", state="below")
    assert [f["name"] for f in only_bad["folders"]] == ["2003"] and only_bad["files"] == []
    found = R.find_files(room, q="amend")
    assert found["total"] == 2


# ------------------------------------------------------------------ queue
def _q(kind="dropbox_sync", **kw):
    return queue.submit(kind, "{}", "queued", **kw)


def test_higher_priority_goes_first_then_oldest():
    q = JobQueue()
    a = _q(points=1, priority=1)
    b = _q(points=1, priority=2)
    c = _q(points=1, priority=1)
    assert [q._claim()["id"], q._claim()["id"]] == [b, a]      # capacity 2: two start, in this order
    assert q._claim() is None                                  # the third waits for a free point
    assert queue.get(c)["status"] == "queued"


def test_capacity_points_hold_jobs_back_and_an_oversized_job_runs_alone():
    q = JobQueue()
    heavy = _q(points=2)
    light = _q(points=1)
    assert q._claim()["id"] == heavy
    assert q._claim() is None                                  # 2 of 2 points in use
    con = db.trust_rw()
    con.execute("UPDATE job SET status='done' WHERE id=?", (heavy,))
    con.commit()
    con.close()
    assert q._claim()["id"] == light
    big = _q(points=5)                                         # bigger than the machine
    assert q._claim() is None                                  # waits while anything runs
    con = db.trust_rw()
    con.execute("UPDATE job SET status='done' WHERE id=?", (light,))
    con.commit()
    con.close()
    assert q._claim()["id"] == big


def test_two_runs_never_write_the_same_output_folder_at_once():
    q = JobQueue()
    a = _q(points=1, dest_key="dropbox:/out")
    b = _q(points=1, dest_key="dropbox:/out")
    c = _q(points=1, dest_key="dropbox:/other")
    assert q._claim()["id"] == a
    assert q._claim()["id"] == c                               # b is skipped, c may go
    assert q._claim() is None and queue.get(b)["status"] == "queued"


def test_jobs_that_do_not_count_against_capacity_still_run():
    q = JobQueue()
    _q(points=2)
    _q(points=2)
    other = _q("parse", points=0)
    claimed = {q._claim()["id"], q._claim()["id"]}
    assert other in claimed


def test_capacity_grows_with_memory():
    assert capacity.auto_points(4 * 1024 ** 3, 4) == 2
    assert capacity.auto_points(32 * 1024 ** 3, 12) == 12
    assert capacity.auto_points(1 * 1024 ** 3, 1) == 1


def test_move_to_front_makes_a_waiting_room_next():
    q = JobQueue()
    r1, r2 = _room(source=SRC), _room(source=SRC)
    _q(points=2)                                               # fills the machine
    q._claim()
    j1, j2 = R.submit_run(r1["id"]), R.submit_run(r2["id"])
    R.move_to_front(r2["id"])
    view = R.queue_view()
    assert [x["job"] for x in view["queued"]] == [j2, j1] and view["queued"][0]["priority"] == 2


# ------------------------------------------------------------------ archive
def test_archive_needs_everything_settled():
    r = _room(source=SRC)
    assert "nothing has been distilled yet" in R.archive_blockers(R.get_room(r["id"]))
    _load(r["id"], [{"t": 1, "type": "listing", "files": [{"rel": "/a.pdf", "size": 1, "kind": "pdf"}, {"rel": "/b.pdf", "size": 1, "kind": "pdf"}]},
                    _file_event("/a.pdf", 100.0), _file_event("/b.pdf", 90.0)])
    with pytest.raises(R.RoomError) as e:
        R.set_archived(r["id"], True, "t")
    assert e.value.status == 409 and "below the threshold" in e.value.message
    R.update_room(r["id"], {"threshold": 85})
    assert R.set_archived(r["id"], True, "t")["archived"] is True
    assert [x["id"] for x in R.list_rooms(archived=True)] == [r["id"]] and R.list_rooms() == []
    assert R.set_archived(r["id"], False, "t")["archived"] is False


# ------------------------------------------------------------------ API
async def _mk(email, role):
    async with SessionLocal() as s:
        try:
            await UserManager(SQLAlchemyUserDatabase(s, User)).create(UserCreate(email=email, password=PW, role=role, is_verified=True))
        except Exception:
            pass


@pytest.fixture()
def login():
    upgrade()
    for r in Role:
        asyncio.run(_mk("room-%s@example.com" % r.value, r))

    def do(role):
        c = TestClient(app)
        assert c.post("/api/v1/auth/login", data={"username": "room-%s@example.com" % role, "password": PW}).status_code in (200, 204)
        return c
    return do


def test_api_create_configure_run_and_browse(login):
    c = login("reviewer")
    room = c.post("/api/v1/rooms", json={}).json()
    rid = room["id"]
    assert room["name"] == "蒸馏室 1" and room["counts"]["total"] == 0
    assert c.patch(f"/api/v1/rooms/{rid}", json={"name": "AS 3500", "source": SRC, "threshold": 98}).json()["name"] == "AS 3500"
    assert c.patch(f"/api/v1/rooms/{rid}", json={"source": "C:/x"}).status_code == 422
    assert c.post(f"/api/v1/rooms/{rid}/run", json={}).status_code == 200
    assert c.post(f"/api/v1/rooms/{rid}/run", json={}).status_code == 409
    q = c.get("/api/v1/queue").json()
    assert q["capacity"] == 2 and len(q["queued"]) + len(q["running"]) == 1
    got = c.get("/api/v1/rooms").json()["rooms"]
    assert got[0]["job"]["status"] == "queued" and got[0]["job"]["position"] == 1
    assert c.get(f"/api/v1/rooms/{rid}/tree").json()["folders"] == []
    assert c.get(f"/api/v1/rooms/{rid}/files?state=nope").status_code == 422
    assert c.post(f"/api/v1/rooms/{rid}/cancel").status_code == 200
    assert c.get(f"/api/v1/rooms/{rid}/archive-check").json()["blockers"]


def test_api_viewer_can_read_but_not_change(login):
    c = login("viewer")
    assert c.get("/api/v1/rooms").status_code == 200
    assert c.post("/api/v1/rooms", json={}).status_code == 403


def test_an_interrupted_run_can_simply_be_started_again():
    r = _room(source=SRC)
    jid = R.submit_run(r["id"])
    con = db.trust_rw()
    con.execute("UPDATE job SET status='interrupted' WHERE id=?", (jid,))
    con.commit()
    con.close()
    s = R.summary(R.get_room(r["id"]))
    assert s["job"]["status"] == "interrupted"
    assert R.archive_blockers(R.get_room(r["id"])) == ["nothing has been distilled yet"]      # interrupted is not "running"
    assert R.submit_run(r["id"]) != jid



def test_api_creates_a_room_with_its_folders_in_one_step(login):
    """The page keeps a new room as a draft until Save, then makes it with its folders at once; a refused folder
    leaves no half-made room behind."""
    c = login("reviewer")
    n0 = len(c.get("/api/v1/rooms?archived=false").json()["rooms"])
    r = c.post("/api/v1/rooms", json={"prefix": "Room", "source": "/draft in", "dest": "/draft out", "mode": "distill"})
    assert r.status_code == 200, r.text
    assert r.json()["source"]["link"] == "/draft in" and r.json()["dest"]["link"] == "/draft out"
    bad = c.post("/api/v1/rooms", json={"prefix": "Room", "source": "/same", "dest": "/same/out"})
    assert bad.status_code == 422, bad.text
    assert len(c.get("/api/v1/rooms?archived=false").json()["rooms"]) == n0 + 1


def test_every_file_is_distilled_none_is_skipped_as_a_copy_of_another():
    """The owner, 2026-11-28: every file we are given is distilled and published, also one with the same content or
    the same edition as another. A protected file beside its unlocked copy is a file of its own; one an earlier
    version skipped as a duplicate counts as not distilled yet, so the next run reads it."""
    r = _room(source=SRC)
    _load(r["id"], [{"t": 1, "type": "listing", "files": [{"rel": x, "size": 1, "kind": "pdf"} for x in (
        "/2018/3500.2-2018_V3  Plumbing.pdf", "/2018/3500.2-2018_V3  Plumbing-已解锁.pdf",
        "/AS 3500.0 Glossary.pdf", "/2018/AS 3500.0 Glossary.pdf")]},
        _file_event("/2018/3500.2-2018_V3  Plumbing.pdf", 99.5),
        _file_event("/2018/3500.2-2018_V3  Plumbing-已解锁.pdf", 99.9),
        _file_event("/2018/AS 3500.0 Glossary.pdf", 100.0),
        {"t": 2, "type": "file", "rel": "/AS 3500.0 Glossary.pdf", "outcome": "skipped", "reason": "duplicate",
         "detail": "same content as /2018/AS 3500.0 Glossary.pdf"}])
    room = R.get_room(r["id"])
    files = {f["rel"]: f for f in R.find_files(room)["files"]}
    assert files["/AS 3500.0 Glossary.pdf"]["state"] == "pending"                 # read on the next run
    assert files["/2018/3500.2-2018_V3  Plumbing.pdf"]["state"] == "ok"
    assert files["/2018/3500.2-2018_V3  Plumbing.pdf"]["covered_by"] is None
    assert files["/2018/3500.2-2018_V3  Plumbing.pdf"]["edition"]["designation"]   # the edition is still told
    c = R.counts(room)
    assert (c["skipped"], c["ok"], c["pending"]) == (0, 3, 1)


def test_a_run_can_read_just_some_files_again():
    r = _room(source=SRC, mode="distill")
    p = json.loads(queue.get(R.submit_run(r["id"], only="Stormwater Drainage.pdf|(Amendment 1 included).pdf"))["rel"])
    assert p["only"] == "Stormwater Drainage.pdf|(Amendment 1 included).pdf" and p["force"]
    from app.jobs import sync_job as S
    cmd = S.command(p)
    assert cmd[cmd.index("--only") + 1] == p["only"]


def test_a_room_with_results_can_be_deleted_and_only_its_own_work_folder_goes(tmp_path):
    """Owner, 2026-11-30: test rooms with results could only be archived. Deleting one removes the room, its file list
    and its own work folder; the shared caches stay."""
    import os
    from app import db
    from app.jobs import rooms as R, sync_job as S
    r = R.create_room("Test", "t")
    con = db.trust_rw()
    R.apply_event(con, r["id"], "j1", {"t": 1.0, "type": "file", "rel": "/a.pdf", "kind": "pdf", "outcome": "result",
                                       "accuracy": 99.5, "diffs": 0, "number_diffs": 0, "parts": {}, "pages": 3})
    con.commit()
    con.close()
    work = S.room_dir(r["id"])
    os.makedirs(os.path.join(work, "out"), exist_ok=True)
    shared = os.path.join(os.path.dirname(os.path.dirname(work)), "cache")
    os.makedirs(shared, exist_ok=True)
    R.delete_room(r["id"])
    assert r["id"] not in [x["id"] for x in R.list_rooms()] and not os.path.exists(work) and os.path.isdir(shared)


def test_a_file_put_aside_is_written_for_the_run_and_continuing_it_starts_a_run_when_none_goes(monkeypatch):
    """Owner, 2026-11-30: pause one file, and continue it later."""
    from app import db
    from app.distill import control
    from app.jobs import rooms as R, sync_job as S
    r = R.create_room("P", "t")
    con = db.trust_rw()
    for rel in ("/long scan.pdf", "/short.pdf"):
        R.apply_event(con, r["id"], "j1", {"t": 1.0, "type": "start", "rel": rel})
    con.commit()
    con.close()
    started = []
    monkeypatch.setattr(R, "submit_run", lambda rid, only=None, **k: started.append(only) or "job2")
    out = R.park_files(r["id"], ["/long scan.pdf"], True)
    assert out == {"parked": ["/long scan.pdf"], "job": None}
    assert control.read(S.control_path(r["id"])) == {"/long scan.pdf"}
    row = next(f for f in R._files(r["id"]) if f["rel"] == "/long scan.pdf")
    assert R._file_out(row, R.get_room(r["id"]))["parked"] is True
    con = db.trust_rw()
    R.apply_event(con, r["id"], "j1", {"t": 2.0, "type": "parked", "rel": "/long scan.pdf"})
    con.commit()
    con.close()
    row = next(f for f in R._files(r["id"]) if f["rel"] == "/long scan.pdf")
    assert R.derive_state(row, R.get_room(r["id"])) == "pending"           # not shown as busy any more
    out = R.park_files(r["id"], ["/long scan.pdf"], False)
    assert out["parked"] == [] and started == ["long scan.pdf"] and out["job"] == "job2"
    assert control.read(S.control_path(r["id"])) == set()


def test_pausing_a_room_without_a_running_run_is_refused():
    import pytest
    from app.jobs import rooms as R
    r = R.create_room("Q", "t")
    with pytest.raises(R.RoomError) as e:
        R.pause_run(r["id"])
    assert e.value.status == 409


def test_a_publish_stopped_part_way_marks_what_is_already_in_the_library(tmp_path):
    """Owner, 2026-12-01: cancel a long publish; what is already in the library is published, the rest is not."""
    import json
    from app import db
    from app.jobs import rooms as R
    r = R.create_room("n2", "t")
    con = db.trust_rw()
    for rel in ("/a.pdf", "/b.pdf", "/c.pdf"):
        R.apply_event(con, r["id"], "j1", {"t": 1.0, "type": "file", "rel": rel, "kind": "pdf", "outcome": "result",
                                           "accuracy": 99.5, "diffs": 0, "number_diffs": 0, "parts": {}, "pages": 1})
    con.commit()
    con.close()
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"items": [{"rel": f"/{x}.pdf", "out_dir": f"_pending/N2/{x}.pdf.md"} for x in "abc"]}))
    (tmp_path / "publish").mkdir()
    (tmp_path / "publish" / "publish-20261201-151414.json").write_text(json.dumps({"docs": {
        "N2/a.pdf.md": {"state": "promoted"}, "N2/b.pdf.md": {"state": "promoted"}, "N2/c.pdf.md": {"state": "staged"}}}))
    assert R.reconcile_publish(r["id"], str(plan), 0, work=str(tmp_path)) == 2
    states = {f["rel"]: R.derive_state(f, R.get_room(r["id"])) for f in R._files(r["id"])}
    assert states == {"/a.pdf": "published", "/b.pdf": "published", "/c.pdf": "ok"}
    assert R.reconcile_publish(r["id"], str(plan), 0, work=str(tmp_path)) == 0          # nothing twice


def test_a_run_that_ends_leaves_no_file_marked_busy_or_publishing():
    from app import db
    from app.jobs import rooms as R
    r = R.create_room("E", "t")
    con = db.trust_rw()
    for rel, act in (("/a.pdf", "processing"), ("/b.pdf", "publishing")):
        R.apply_event(con, r["id"], "j", {"t": 1.0, "type": "file", "rel": rel, "kind": "pdf", "outcome": "result",
                                          "accuracy": 99.5, "diffs": 0, "number_diffs": 0, "parts": {}, "pages": 1})
        con.execute("UPDATE room_file SET activity=? WHERE room_id=? AND rel=?", (act, r["id"], rel))
    con.commit()
    con.close()
    R.end_activity(r["id"])
    assert {R.derive_state(f, R.get_room(r["id"])) for f in R._files(r["id"])} == {"ok"}


def test_the_problem_files_are_the_ones_a_rerun_takes():
    from app import db
    from app.jobs import rooms as R
    r = R.create_room("P2", "t")
    con = db.trust_rw()
    for rel, acc, outcome in (("/good.pdf", 99.8, "result"), ("/low.pdf", 90.0, "result"), ("/drm.pdf", None, "unprocessable")):
        R.apply_event(con, r["id"], "j", {"t": 1.0, "type": "file", "rel": rel, "kind": "pdf", "outcome": outcome,
                                          "accuracy": acc, "diffs": 0, "number_diffs": 0, "parts": {}, "pages": 1,
                                          "reason": "drm" if outcome == "unprocessable" else ""})
    con.commit()
    con.close()
    assert R.problem_rels(r["id"]) == ["/low.pdf"]                    # a DRM lock does not go away with a rerun


def test_drawings_and_pictures_are_published_and_a_rerun_leaves_fixed_reasons_alone():
    """Owner, 2026-12-01: 360 drawings and 99 unreadable pictures stood as 'below'; 'Rerun problem files (942)'
    counted 442 files of a type nobody can read. Later the same day: drawings and pictures are distilled AND published
    (in a folder of their own), nothing that can be distilled is left out."""
    from app import db
    from app.jobs import rooms as R
    r = R.create_room("N2", "t")
    none = {"text": None, "numbers": None, "headings": None, "tables": None}
    scan = {"text": 0.21, "numbers": None, "headings": None, "tables": None}
    rows = (("/DETAILS SHEET 2.pdf", None, none, "result", ""), ("/MicrosoftTeams-image.png", 21.0, scan, "result", ""),
            ("/bad scan.pdf", 21.0, scan, "result", ""),
            ("/poor scan.pdf", 69.0, {**scan, "text": 0.69}, "result", ""), ("/brochure.pdf", 98.2, {"text": 0.96, "numbers": 1.0, "headings": 1.0, "tables": None}, "result", ""),
            ("/plan.dwg", None, {}, "unprocessable", "unsupported"), ("/net.pdf", None, {}, "unprocessable", "network"))
    con = db.trust_rw()
    for rel, acc, parts, outcome, reason in rows:
        R.apply_event(con, r["id"], "j", {"t": 1.0, "type": "file", "rel": rel, "kind": "pdf", "outcome": outcome,
                                          "accuracy": acc, "diffs": 0, "number_diffs": 0, "parts": parts, "pages": 1,
                                          "reason": reason})
    con.commit()
    con.close()
    room = R.get_room(r["id"])
    st = {f["rel"]: R.derive_state(f, room) for f in R._files(r["id"])}
    assert st["/DETAILS SHEET 2.pdf"] == "ok" and st["/MicrosoftTeams-image.png"] == "ok"        # published, not left out
    by = {f["rel"]: f for f in R._files(r["id"])}
    assert R.publish_folder(by["/DETAILS SHEET 2.pdf"]) == "_Drawings and pictures" and R.publish_folder(by["/MicrosoftTeams-image.png"]) == "_Drawings and pictures"
    assert R.publish_folder(by["/brochure.pdf"]) == "" and R.publish_folder(by["/bad scan.pdf"]) == "_Drawings and pictures"
    assert R.publish_folder(by["/poor scan.pdf"]) == ""        # a poor scan keeps its place; a picture (under 50 %) has its folder
    assert st["/bad scan.pdf"] == "ok" and st["/poor scan.pdf"] == "ok"      # a scan is published, whatever its agreement
    assert st["/brochure.pdf"] == "below"                                    # a text PDF is judged by its accuracy
    assert R.problem_rels(r["id"]) == ["/brochure.pdf", "/net.pdf"]
    assert R.summary(room)["problems"] == 2


def test_split_missing_results_goes_back_to_not_distilled(tmp_path):
    r = _room(source=SRC, dest=DST)
    _load(r["id"], [_file_event("/a.pdf", 99.0, out_dir="n/a.pdf.md"), _file_event("/b.pdf", 99.0, out_dir="n/b.pdf.md")])
    out = os.path.join(R.S.room_dir(r["id"]), "out", "n")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "a.pdf.md"), "w") as f:
        f.write("x")
    items = [{"rel": "/a.pdf", "out_dir": "n/a.pdf.md"}, {"rel": "/b.pdf", "out_dir": "n/b.pdf.md"}]
    ok, gone = R._split_missing(r["id"], items)
    assert [i["rel"] for i in ok] == ["/a.pdf"] and [i["rel"] for i in gone] == ["/b.pdf"]
    rows = {x["rel"]: x for x in R._files(r["id"])}
    assert rows["/b.pdf"]["outcome"] is None and rows["/a.pdf"]["outcome"] == "result"
