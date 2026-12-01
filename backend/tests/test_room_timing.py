"""The overview's efficiency figures (owner, 2026-11-30): download, reading and upload time, and a reading speed that
counts only files really read, not results rebuilt from the caches."""
import json

import pytest

from app import db
from app.jobs import rooms as R
from app.distill import pipeline as P


@pytest.fixture(autouse=True)
def clean():
    db.init_trust()
    con = db.trust_rw()
    for t in ("room_file", "room", "job"):
        con.execute(f"DELETE FROM {t}")
    con.commit()
    con.close()


def _ev(rel, pages, **kw):
    return {"t": 1.0, "type": "file", "rel": rel, "kind": "pdf", "outcome": "result", "accuracy": 99.5, "diffs": 0,
            "number_diffs": 0, "parts": {}, "pages": pages, **kw}


def _job(con, jid, room_id, start, end, payload):
    con.execute("INSERT INTO job(id, kind, rel, status, created_at, updated_at, room_id) VALUES(?,?,?,?,?,?,?)",
                (jid, "dropbox_sync", json.dumps(payload), "done", start, end, room_id))


def test_summary_splits_download_reading_and_upload_and_leaves_reused_files_out_of_the_speed():
    r = R.create_room("T", "t")
    con = db.trust_rw()
    for ev in (_ev("/a.pdf", 100, read_seconds=50.0, download_seconds=4.0),
               _ev("/b.pdf", 20, read_seconds=10.0, download_seconds=1.0),
               _ev("/c.pdf", 300, read_seconds=2.0, download_seconds=0.5, reused=True)):     # rebuilt from the cache
        R.apply_event(con, r["id"], "j1", ev)
    con.execute("UPDATE room_file SET size=? WHERE room_id=?", (2_000_000, r["id"]))
    _job(con, "j1", r["id"], 1000.0, 1600.0, {"room_id": r["id"]})
    _job(con, "j2", r["id"], 2000.0, 2045.0, {"room_id": r["id"], "publish_from": "/x/publish-1.json"})
    con.commit()
    con.close()
    s = R.summary(R.get_room(r["id"]))
    assert s["pages"] == 420
    assert s["read"] == {"pages": 120, "seconds": 60.0, "reused": 1, "download_seconds": 5.5, "download_bytes": 6_000_000}
    assert s["runs"]["seconds"] == 600 and s["runs"]["count"] == 1               # the upload run is not distilling
    assert s["publish_runs"] == {"count": 1, "last": 2045.0, "seconds": 45}


def test_a_room_never_run_has_no_figures_to_mislead():
    s = R.summary(R.get_room(R.create_room("Empty", "t")["id"]))
    assert s["pages"] == 0 and s["read"]["pages"] == 0 and s["runs"]["seconds"] == 0 and s["publish_runs"]["count"] == 0


def test_a_reader_says_whether_it_really_read_the_file(monkeypatch):
    import app.distill.office as OF

    def fake(lines):
        def distill_any(*a, log, **k):
            for m in lines:
                log(m)
            return {"verdict": "PASS"}
        return distill_any
    monkeypatch.setattr(P, "_Q", type("Q", (), {"put": lambda self, x: None})())
    monkeypatch.setattr(OF, "distill_any", fake(["  verification reused from cache"]))
    assert P.read_file("x", "x", "o", "c", False, "/x.pdf")["reused"] is True
    monkeypatch.setattr(OF, "distill_any", fake(["  3 page(s) already read in an earlier run: carrying on from there", "  OCR page 4/9"]))
    r = P.read_file("x", "x", "o", "c", False, "/x.pdf")
    assert r["reused"] is False and r["read_seconds"] >= 0                       # some pages were still read
    monkeypatch.setattr(OF, "distill_any", fake([]))
    assert P.read_file("x", "x", "o", "c", False, "/x.pdf")["reused"] is False
