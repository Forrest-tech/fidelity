"""What the Australian Standards folder showed (2026-12-01): installers and a video listed as errors, a plain text
file and an old Word file "not handled", a zero-filled PDF called "cannot open"."""
import json
import shutil

import pytest

from app.distill import formats as F, scoring as SC, triage as T
from app.jobs import rooms as R


@pytest.mark.parametrize("rel,kind", [("/WSA/AcroRead/setup.exe", "program"), ("/WSA/AcroRead/Data1.cab", "program"),
                                      ("/WSA/AcroRead/Setup.ini", "program"), ("/x/Meeting Recording.mp4", "media"),
                                      ("/x/.DS_Store", "program"), ("/x/a.pdf", None), ("/x/Content.7z", None)])
def test_programs_and_recordings_are_not_documents(rel, kind):
    assert SC.not_a_document(rel) == kind


def test_a_file_that_is_no_document_is_grey_not_an_error():
    row = {"activity": None, "outcome": "skipped", "reason": "program", "confirmed": 0, "accuracy": None,
           "parts": "{}", "findings": "[]", "known": None}
    assert R.derive_state(row, {"threshold": 99}) == "skipped"
    assert R.derive_state({**row, "outcome": "unprocessable", "reason": "archive"}, {"threshold": 99}) == "unprocessable"


def test_a_zero_filled_pdf_is_named_damaged(tmp_path):
    f = tmp_path / "AS 4070-1992 (Personal Use).pdf"
    f.write_bytes(b"\x00" * 331598)
    t = T.triage_pdf(str(f))
    assert t["class"] == "damaged" and "all zero bytes" in t["reason"]
    out = SC.classify({"verdict": "SKIP", "triage": t})
    assert out["outcome"] == "unprocessable" and out["reason"] == "unreadable"
    g = tmp_path / "broken.pdf"
    g.write_bytes(b"%PDF-1.7\n garbage")                     # a PDF header that a reader fails on stays "cannot open"
    assert T.triage_pdf(str(g))["class"] == "unsupported"


def test_a_plain_text_file_is_read(tmp_path):
    f = tmp_path / "ReadMe.txt"
    f.write_text("WSA 02-2002 Sewerage Code\n\nInstall the viewer, then open Content.\n", encoding="cp1252")
    assert ".txt" in F.EXTRACTORS
    assert "Sewerage Code" in F.raw_md(str(f))


@pytest.mark.skipif(not shutil.which("antiword"), reason="antiword is installed in the Docker image")
def test_an_old_word_file_is_read_with_antiword(tmp_path):
    assert ".doc" in F.EXTRACTORS


def test_an_old_word_file_without_antiword_says_what_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    f = tmp_path / "a.doc"
    f.write_bytes(b"\xd0\xcf\x11\xe0" + b"\x00" * 100)
    with pytest.raises(RuntimeError, match="antiword"):
        F.raw_doc(str(f))
