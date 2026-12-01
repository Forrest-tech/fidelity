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
    assert C.chosen() is None and C.points(avail=None) == 12
    assert C.choose(8) == 8 and C.points(avail=None) == 8
    assert C.choose(40) == 12 and C.choose(0) == 1                    # never more than the machine, at least one
    assert C.choose(None) is None and C.points(avail=None) == 12


def test_lowering_the_cores_reaches_a_running_run(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FIDELITY_CAPACITY_POINTS", raising=False)
    monkeypatch.setattr(C, "cpu_count", lambda: 12)
    monkeypatch.setattr(C, "auto_points", lambda *a: 12)
    db.init_trust()
    r = R.create_room("Big", "t")
    con = db.trust_rw()
    con.execute("DELETE FROM job")
    con.execute("INSERT INTO job(id, kind, status, room_id, points, created_at, updated_at) VALUES('j1','dropbox_sync','running',?,12,0,0)", (r["id"],))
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
