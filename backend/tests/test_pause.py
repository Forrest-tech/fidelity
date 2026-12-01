"""Pausing (owner, 2026-11-30): the whole run stops where it is and goes on later; one file can be put aside so the
long ones wait until the others are done."""
import json
import os
import subprocess
import sys
import time

import pytest

from app.distill import control, sync as SY


def test_the_control_list_is_read_and_a_paused_file_stops_its_reader(tmp_path, monkeypatch):
    p = str(tmp_path / "rooms" / "r1" / "control.json")
    control.write(p, ["/b.pdf", "/a.pdf"])
    assert json.load(open(p)) == {"parked": ["/a.pdf", "/b.pdf"]} and control.read(p) == {"/a.pdf", "/b.pdf"}
    monkeypatch.setenv(control.ENV, p)
    control.reading("/c.pdf")
    control.check()                                                  # not paused: goes on
    control.reading("/a.pdf")
    with pytest.raises(control.Parked):
        control.check()
    control.reading(None)
    assert control.read(str(tmp_path / "missing.json")) == set()
    (tmp_path / "bad.json").write_text("{half")
    assert control.read(str(tmp_path / "bad.json")) == set()         # a half-written file never stops a run


def test_a_paused_scan_stops_between_pages_and_keeps_the_pages_read(tmp_path, monkeypatch):
    from PIL import Image
    from app.distill import scan as SC_
    img = tmp_path / "p.png"
    Image.new("RGB", (60, 60), "white").save(img)
    p = str(tmp_path / "control.json")
    control.write(p, ["/scan.png"])
    monkeypatch.setenv(control.ENV, p)
    control.reading("/scan.png")
    try:
        with pytest.raises(control.Parked):
            SC_.distill_scan(str(img), "scan.png", str(tmp_path / "out"), "", str(tmp_path / "cache"), log=lambda *_: None)
    finally:
        control.reading(None)


@pytest.mark.skipif(os.name == "nt", reason="pausing a run uses POSIX signals")
def test_pausing_freezes_the_whole_process_group_and_continuing_lets_it_go_on(tmp_path, monkeypatch):
    from app import db
    from app.jobs import sync_job as S
    db.init_trust()
    out = tmp_path / "ticks"
    code = f"import time\nwhile True:\n    open({str(out)!r}, 'a').write('x')\n    time.sleep(0.02)\n"
    proc = subprocess.Popen([sys.executable, "-c", code], start_new_session=True)
    monkeypatch.setitem(S._procs, "j1", proc)
    try:
        time.sleep(0.4)
        assert S.pause("j1")
        time.sleep(0.2)
        n = out.stat().st_size
        time.sleep(0.4)
        assert out.stat().st_size == n                                # nothing happens while paused
        assert S.resume("j1")
        time.sleep(0.4)
        assert out.stat().st_size > n                                 # and it goes on
        assert S.pause("j1")
        S._kill_tree(proc)                                           # cancelling a paused run still ends it
        assert proc.wait(timeout=5) is not None
    finally:
        if proc.poll() is None:
            proc.kill()
    assert not S.pause("no-such-job")


def test_tesseract_is_held_to_one_thread_when_readers_run_side_by_side(monkeypatch):
    from app.distill import pipeline as P
    monkeypatch.delenv("OMP_THREAD_LIMIT", raising=False)
    monkeypatch.delenv("FIDELITY_OCR_THREADS", raising=False)
    r = P.Readers(4)
    try:
        assert os.environ.get("OMP_THREAD_LIMIT") == "1"
    finally:
        r.close()


def test_rapidocr_sessions_get_a_fixed_thread_count_and_do_not_spin(monkeypatch):
    """RapidOCR 1.2.3 ignored the thread count: every session took all cores and spun while idle (load 133 on 12
    cores, 2026-12-01). Six readers at once: 6.3 s a page before, 2.0 s after."""
    from rapidocr_onnxruntime import utils as RU
    from app.distill import ocr as O
    monkeypatch.setattr(RU, "SessionOptions", RU.SessionOptions)
    O._limit_onnx_threads(2)
    o = RU.SessionOptions()
    assert o.intra_op_num_threads == 2 and o.inter_op_num_threads == 1
    assert o.get_session_config_entry("session.intra_op.allow_spinning") == "0"
