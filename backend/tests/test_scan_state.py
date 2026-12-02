"""A scan's figure is the OCR engines' agreement, not an accuracy: the threshold does not hold it (owner, 2026-11-30)."""
import json

from app.jobs import rooms as R

ROOM = {"threshold": 99}


def row(acc, parts, **o):
    base = {"activity": None, "outcome": "result", "reason": "", "confirmed": 0, "accuracy": acc,
            "parts": json.dumps(parts), "findings": "[]", "known": None, "rule_checks": 0, "number_diffs": 0}
    return {**base, **o}


SCAN = {"text": 0.896, "numbers": None, "headings": None, "tables": None}
TEXT = {"text": 0.9, "numbers": 0.9, "headings": 1.0, "tables": None}


def test_a_scan_with_ordinary_agreement_meets_whatever_the_threshold():
    assert R.is_scan(row(89.6, SCAN)) and R.derive_state(row(89.6, SCAN), ROOM) == "ok"


def test_a_scan_the_engines_hardly_agree_on_is_published_too():
    """Owner, 2026-12-01: everything that can be distilled is published. Under 80 % its file says so (reading: low)."""
    assert R.derive_state(row(79.9, SCAN), ROOM) == "ok"
    assert R.derive_state(row(2.0, SCAN), ROOM) == "ok"
    assert R.publish_folder(row(79.9, SCAN)) == ""                                   # a poor scan keeps its place ...
    assert R.publish_folder(row(49.9, SCAN)) == "_Drawings and pictures"             # ... a picture goes to its folder


def test_a_text_pdf_is_still_judged_by_its_accuracy():
    assert not R.is_scan(row(98.0, TEXT)) and R.derive_state(row(98.0, TEXT), ROOM) == "below"
    assert R.derive_state(row(99.2, TEXT), ROOM) == "ok"


def test_rows_without_parts_or_with_broken_parts_are_not_scans():
    assert not R.is_scan(row(90, {})) and not R.is_scan({**row(90, {}), "parts": "{bad"}) and not R.is_scan({**row(90, {}), "parts": None})
