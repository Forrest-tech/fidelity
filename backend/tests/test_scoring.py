# -*- coding: utf-8 -*-
"""One percentage per file; "no result" is a different thing from "low accuracy"."""
from app.distill import scoring as S


def _pdf_report(**over):
    rep = {"page_count": 100, "pages": {"ok": True, "missing": []},
           "headings": {"ok": True, "unmatched": 0, "total": 50, "examples": []},
           "chars": {"recall": 1.0, "pages_below_99_5": [], "ok": True},
           "extra_text": {"pages": [], "ok": True},
           "numbers": {"recall": 1.0, "pages_with_missing": [], "ok": True},
           "tables": {"ok": True, "cells": 200, "mismatches": 0, "examples": []},
           "unreadable": {"lines": 0, "pages": []},
           "source_unchanged": {"ok": True}}
    rep.update(over)
    return {"verdict": "PASS", "report": rep}


def test_perfect_file_is_100_and_ok():
    c = S.classify(_pdf_report())
    assert c["outcome"] == "result" and c["accuracy"] == 100.0 and c["diffs"] == 0
    assert S.decide(c["accuracy"], 99) == "ok"


def test_numbers_weigh_more_than_headings():
    a = S.classify(_pdf_report(numbers={"recall": 0.9, "pages_with_missing": [[5, ["10"]]], "ok": False}))
    b = S.classify(_pdf_report(headings={"ok": False, "unmatched": 5, "total": 50, "examples": ["p.3 1.1 SCOPE"]}))
    assert a["accuracy"] < b["accuracy"]                       # a 10% loss on numbers hurts more than 10% on headings
    assert a["accuracy"] == 97.0 and b["accuracy"] == 98.0


def test_threshold_is_applied_later_and_changes_without_a_rerun():
    c = S.classify(_pdf_report(chars={"recall": 0.985, "pages_below_99_5": [[0.9, 7, 40]], "ok": False}))
    assert c["accuracy"] == 99.4
    assert S.decide(c["accuracy"], 99) == "ok"
    assert S.decide(c["accuracy"], 99.5) == "below"


def test_the_threshold_is_about_accuracy_only_a_number_difference_does_not_hold_a_file():
    """The owner, 2026-11-29: files at 99.4% with number places to look at were "below" whatever the threshold."""
    c = S.classify(_pdf_report(numbers={"recall": 0.9995, "pages_with_missing": [[59, ["0133"]]], "ok": False}))
    assert c["accuracy"] >= 99 and c["number_diffs"] == 1
    assert S.decide(c["accuracy"], 99) == "ok"
    assert S.decide(98.9, 99) == "below"
    assert S.decide(None, 50) == "below"


def test_whole_missing_pages_cost_more_than_a_missing_letter():
    c = S.classify(_pdf_report(pages={"ok": False, "missing": [4, 5]}))
    assert c["parts"]["text"] == 0.98


def test_checks_that_do_not_apply_do_not_punish_the_file():
    rep = _pdf_report()["report"]
    rep["headings"] = {"ok": True, "unmatched": 0}              # no total: not applicable
    rep["tables"] = {"ok": True, "cells": 0, "mismatches": 0}   # no tables
    c = S.classify({"verdict": "PASS", "report": rep})
    assert c["parts"]["headings"] is None and c["parts"]["tables"] is None and c["accuracy"] == 100.0


def test_scanned_file_scores_by_how_closely_the_two_engines_agree():
    rep = {"route": "ocr", "pages": [{"page": i, "status": "ok" if i != 3 else "review", "agreement": 1.0 if i != 3 else 0.0}
                                      for i in range(1, 11)],
           "review_pages": [3], "source_unchanged": {"ok": True}}
    c = S.classify({"verdict": "REVIEW", "report": rep})
    assert c["outcome"] == "result" and c["accuracy"] == 90.0 and c["basis"] == "ocr_agreement"
    assert c["findings"] == [{"kind": "text", "page": 3, "detail": "the two OCR engines disagree"}]


def test_a_file_that_could_not_be_read_has_no_percentage_and_a_reason():
    c = S.classify(None, error="download: requests.exceptions.SSLError: Max retries exceeded")
    assert c["outcome"] == "unprocessable" and c["accuracy"] is None and c["reason"] == "network"   # a dropped connection
    assert S.classify(None, error="re-checking the source: SSLError: SSLEOFError(8, 'UNEXPECTED_EOF')")["reason"] == "network"
    assert S.classify(None, error="download: ApiError 403 shared_link_access_denied")["reason"] == "download"
    assert S.classify(None, error="MemoryError")["reason"] == "resources"
    assert S.classify(None, error="No space left on device")["reason"] == "resources"
    assert S.classify(None, error="SOURCE CHANGED during the run")["reason"] == "source_changed"
    assert S.classify(None, error="MuPDF error: format error")["reason"] == "unreadable"
    assert S.classify(None, error="something odd")["reason"] == "other"


def test_protected_and_changed_files_are_not_scored():
    prot = S.classify({"verdict": "SKIP", "triage": {"class": "protected", "reason": "copying is not permitted"}})
    assert prot["outcome"] == "unprocessable" and prot["reason"] == "protected" and prot["accuracy"] is None
    chg = _pdf_report(source_unchanged={"ok": False})
    c = S.classify(chg)
    assert c["outcome"] == "unprocessable" and c["reason"] == "source_changed"


def test_findings_list_the_places_that_cost_accuracy():
    c = S.classify(_pdf_report(
        numbers={"recall": 0.99, "pages_with_missing": [[20, ["4554", "0"]]], "ok": False},
        headings={"ok": False, "unmatched": 1, "total": 50, "examples": ["p.131 APPENDIX G"]},
        unreadable={"lines": 1, "pages": [59]}))
    kinds = {(f["kind"], f["page"]) for f in c["findings"]}
    assert {("numbers", 20), ("headings", 131), ("formula", 59)} <= kinds
    assert c["number_diffs"] == 1 and c["diffs"] == 3      # a flagged formula is listed but is not a number difference


def test_stray_text_costs_its_share_of_the_characters_not_a_whole_page():
    """2026-12-01: 64 stray characters on a 4-page leaflet cost 25 % of its text score (87.5 %)."""
    rep = {"page_count": 4, "chars": {"recall": 1.0, "source_chars": 8000}, "numbers": {"recall": 1.0},
           "pages": {"missing": []}, "extra_text": {"pages": [[4, 64]], "ok": False}}
    parts = S.parts_from_report(rep)
    assert 0.99 < parts["text"] < 1.0
    rep["pages"]["missing"] = [3]                                       # a page lost still costs a whole page
    assert S.parts_from_report(rep)["text"] < 0.75


def test_bookmarks_to_other_files_are_not_headings_of_this_one():
    """2026-12-01: a CD menu's bookmarks (page -1) made a one-page WSA 02 file score 77.8 %."""
    from app.distill import structure as ST
    toc = [(1, "MAIN MENU", -1), (1, "Part 0: Glossary of terms", -1), (1, "4.1 Scope", 1), (1, "4.2 Water mains", 1)]
    assert [e.title for e in ST.normalize_toc(toc)] == ["4.1 Scope", "4.2 Water mains"]


def test_bookmarks_an_export_tool_made_are_not_expected_headings(tmp_path):
    """2026-12-01: brochures with text and numbers at 100 % scored 78-82 % because of bookmarks like 'Slide 3',
    'Drawing View12' and 'Sheet1' that print nothing on their page."""
    import pymupdf
    from app.distill import run as R, scoring as SC
    doc = pymupdf.open()
    for i in range(3):
        pg = doc.new_page()
        pg.insert_text((72, 72), f"Thermostatic mixing valve model ATMS{i} installation", fontsize=12)
        pg.insert_text((72, 100), "Maximum inlet pressure 500 kPa. Outlet temperature 43 to 50 C. " * 3, fontsize=9)
    doc.set_toc([[1, "Slide 1", 1], [1, "Drawing View12", 2], [1, "Sheet1", 3]])
    f = tmp_path / "brochure.pdf"
    doc.save(f)
    out, cache = tmp_path / "o", tmp_path / "c"
    out.mkdir(); cache.mkdir()
    r = R.distill_pdf(str(f), "brochure.pdf", str(out), "", str(cache), log=lambda *_: None)
    parts = SC.classify(r)["parts"]
    assert parts["headings"] is None or parts["headings"] == 1.0          # nothing expected, so nothing missing
    assert SC.classify(r)["accuracy"] >= 99
