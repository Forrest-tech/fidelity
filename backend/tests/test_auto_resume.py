"""A restart does not end a long run (owner, 2026-11-30): interrupted room runs carry on by themselves, bounded."""
import json
import time

import pytest

from app import db
from app.jobs import rooms as R

SRC = "/as 3500"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    db.init_trust()
    con = db.trust_rw()
    for t in ("room_file", "room", "job"):
        con.execute(f"DELETE FROM {t}")
    con.commit()
    con.close()
    monkeypatch.setenv("FIDELITY_CAPACITY_POINTS", "2")


def _room():
    r = R.create_room("Auto", "t")
    return R.update_room(r["id"], {"source": SRC})


def _jobs(rid):
    con = db.trust_rw()
    try:
        return [dict(x) for x in con.execute("SELECT * FROM job WHERE room_id=? ORDER BY created_at", (rid,)).fetchall()]
    finally:
        con.close()


def test_an_interrupted_room_run_is_started_again_and_marked_as_automatic():
    r = _room()
    (jid,) = R.auto_resume([r["id"]])
    row = next(j for j in _jobs(r["id"]) if j["id"] == jid)
    assert row["kind"] == "dropbox_sync" and json.loads(row["rel"])["auto_resume"] is True
    assert json.loads(row["rel"])["room_id"] == r["id"]


def test_a_run_that_keeps_killing_the_server_is_not_started_for_ever():
    r = _room()
    for _ in range(R.AUTO_RESUME_MAX):
        (jid,) = R.auto_resume([r["id"]])
        con = db.trust_rw()
        con.execute("UPDATE job SET status='interrupted' WHERE id=?", (jid,))      # the next restart interrupts it again
        con.commit()
        con.close()
    assert R.auto_resume([r["id"]]) == []                                          # left interrupted for the owner
    # a hand-made run does not count, and old automatic runs fall out of the window
    con = db.trust_rw()
    con.execute("UPDATE job SET created_at=?", (time.time() - R.AUTO_RESUME_WINDOW - 60,))
    con.commit()
    con.close()
    assert len(R.auto_resume([r["id"]])) == 1


def test_archived_running_and_unknown_rooms_are_left_alone():
    a, b = _room(), _room()
    R.submit_run(b["id"])                                                           # b is queued already
    con = db.trust_rw()
    con.execute("UPDATE room SET archived=1 WHERE id=?", (a["id"],))
    con.commit()
    con.close()
    assert R.auto_resume([a["id"], b["id"], "nosuchroom", None]) == []
    assert len(_jobs(b["id"])) == 1


def test_the_same_room_is_resumed_once_even_if_it_had_several_interrupted_runs():
    r = _room()
    assert len(R.auto_resume([r["id"], r["id"]])) == 1


def test_the_startup_cleanup_hands_back_the_rooms_of_the_runs_it_interrupted(monkeypatch):
    from app import main
    r = _room()
    con = db.trust_rw()
    con.execute("INSERT INTO job(id,kind,rel,status,progress,message,created_at,updated_at,room_id,priority,points) "
                "VALUES('dead1','dropbox_sync','{}','running',10,'x',?,?,?,1,1)", (db.now(), db.now(), r["id"]))
    con.execute("INSERT INTO job(id,kind,rel,status,progress,message,created_at,updated_at,room_id,priority,points) "
                "VALUES('dead2','distill','{}','running',10,'x',?,?,NULL,1,0)", (db.now(), db.now()))
    con.commit()
    con.close()
    from app.jobs import sync_job
    monkeypatch.setattr(sync_job, "adopt", lambda job, update: False)               # its process is gone
    monkeypatch.setitem(main._OWNED, "ok", True)
    assert main._reap_stale_jobs() == [r["id"]]
    status = {j["id"]: j["status"] for j in _jobs(r["id"])}
    assert status["dead1"] == "interrupted"
    monkeypatch.setitem(main._OWNED, "ok", False)
    assert main._reap_stale_jobs() == []                                            # not the instance owner: touches nothing
