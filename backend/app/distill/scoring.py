# -*- coding: utf-8 -*-
"""One accuracy percentage per distilled file, and a clear line between "has a result" and "no result".

The verification report has many separate checks (text recall, numbers, headings, tables ...). A person
needs one number to decide with, plus the list of places that cost accuracy. A file that could not be
read at all has no percentage: it is "unprocessable", with a reason, and is not a quality problem.

    outcome  result          a result exists; `accuracy` is set (0-100)
             unprocessable   no result could be produced; `reason` says why
             skipped         deliberately not distilled (e.g. protected by the vendor)

For a scanned file there is no text layer to compare with, so the percentage is how closely the two OCR
engines agree page by page (`basis` says which). A formula the text layer cannot decode is listed as a finding
but does not count as a number difference: the output already carries an explicit warning marker there.

Whether a result is good enough is decided later, against the user's own threshold, by `decide()`.
Changing the threshold therefore never needs a re-run.
"""
from __future__ import annotations

import re

# Share of each check in the single number. Checks that do not apply to a file type are left out and the
# remaining weights are scaled up, so an image-only file is not punished for having no tables.
WEIGHTS = {"text": 0.40, "numbers": 0.30, "headings": 0.20, "tables": 0.10}

REASONS = {
    "network": "The connection to the cloud storage dropped and did not come back in time; the next run tries this file again.",
    "download": "Could not download the file (no access, or the cloud storage refused it).",
    "unreadable": "The file is damaged or cannot be read.",
    "protected": "The file is copy-protected, so its text may not be extracted.",
    "resources": "The machine ran out of memory or disk space.",
    "source_changed": "The source file changed while it was being processed, so the result cannot be trusted.",
    "unsupported": "This file type is not handled yet.",
    "program": "A program, installer or data file, not a document: there is nothing to distill.",
    "media": "A video or sound recording, not a document: there is nothing to distill.",
    "archive": "A compressed archive that could not be opened (a .rar, a password, or damaged).",
    "unpacked": "An archive: the documents inside are distilled as files of their own.",
    "drm": "The file is locked by a vendor's DRM (FileOpen, Vitrium...): it opens only in their viewer. DRM is never "
           "broken; supply a copy without DRM.",
    "duplicate": "Same content as another file in this folder; it is distilled once.",
    "other": "Processing stopped with an error.",
}

_REASON_PATTERNS = (
    ("source_changed", ("SOURCE CHANGED", "does not match the source file's checksum", "source changed")),
    ("resources", ("No space left", "not enough free disk", "MemoryError", "out of memory", "Cannot allocate memory")),
    # a dropped connection is not a download problem: it also happens while re-checking the source (seen live:
    # SSLEOFError "UNEXPECTED_EOF_WHILE_READING" from api.dropboxapi.com), and the next run simply tries again
    ("network", ("SSLError", "SSLEOFError", "ConnectionError", "ConnectionResetError", "Timeout", "timed out",
                 "Max retries", "RemoteDisconnected", "Connection aborted")),
    ("download", ("download", "shared_link", "403", "429", "5xx")),
    ("unreadable", ("MuPDF", "cannot open", "not a PDF", "broken", "damaged", "EOF marker", "Failed to open", "BadZipFile",
                    "format error", "repair")),
)


PROGRAM_EXT = (".exe", ".msi", ".cab", ".ini", ".itw", ".dll", ".bat", ".cmd", ".inf", ".lnk", ".sys", ".ocx", ".tmp",
               ".fdf", ".xfdf",                     # PDF form data (a DRM viewer's challenge.fdf, 2026-12-01)
               ".dmg", ".pkg", ".app", ".jar", ".ds_store")
MEDIA_EXT = (".mp4", ".mov", ".avi", ".wmv", ".mkv", ".m4v", ".webm", ".mp3", ".wav", ".m4a", ".wma", ".aac", ".flac")
ARCHIVES = (".7z", ".zip", ".rar", ".tar", ".gz", ".tgz")


def not_a_document(rel: str) -> str | None:
    """'program' or 'media' for a file that is no document at all, else None."""
    r = rel.lower()
    if r.endswith(PROGRAM_EXT) or r.rsplit("/", 1)[-1] in (".ds_store", "thumbs.db", "desktop.ini"):
        return "program"
    if r.endswith(MEDIA_EXT):
        return "media"
    return None


def reason_code(error_text: str) -> str:
    """Map an error message from the pipeline to one of REASONS."""
    t = error_text or ""
    for code, needles in _REASON_PATTERNS:
        if any(n.lower() in t.lower() for n in needles):
            return code
    return "other"


def _num(d, key="recall"):
    v = d.get(key) if isinstance(d, dict) else None
    return float(v) if isinstance(v, (int, float)) else None


def parts_from_report(rep: dict) -> dict:
    """The per-check scores (0..1, or None when a check does not apply to this file)."""
    parts = {"text": None, "numbers": None, "headings": None, "tables": None}
    if not isinstance(rep, dict):
        return parts
    if rep.get("route") == "ocr":                       # scanned file: how closely the two OCR engines agree
        pages = rep.get("pages") or []
        if pages:
            parts["text"] = sum(float(p.get("agreement") or 0.0) for p in pages) / len(pages)
        return parts
    chars = _num(rep.get("chars"))
    if chars is not None:
        pc = rep.get("page_count") or 0
        missing = len((rep.get("pages") or {}).get("missing") or []) if isinstance(rep.get("pages"), dict) else 0
        # text found on a page that is not in its source costs its share of the document's characters. Counted as a
        # whole page, 64 stray characters on a 4-page leaflet cost 25 % of its text score (87.5 %, 2026-12-01)
        extra = (rep.get("extra_text") or {}).get("pages") or [] if isinstance(rep.get("extra_text"), dict) else []
        src = (rep.get("chars") or {}).get("source_chars") if isinstance(rep.get("chars"), dict) else None
        extra_chars = sum(int(x[1]) for x in extra if isinstance(x, (list, tuple)) and len(x) > 1)
        if src:
            penalty = missing / pc if pc else 0.0
            penalty += min(1.0, extra_chars / src)
        else:
            penalty = (missing + len(extra)) / pc if pc else 0.0   # whole pages lost or duplicated, as before
        parts["text"] = max(0.0, chars - penalty)
    parts["numbers"] = _num(rep.get("numbers"))
    h = rep.get("headings")
    if isinstance(h, dict) and isinstance(h.get("total"), int) and h["total"] > 0:
        parts["headings"] = max(0.0, 1 - (h.get("unmatched") or 0) / h["total"])
    t = rep.get("tables")
    if isinstance(t, dict) and (t.get("cells") or 0) > 0:
        parts["tables"] = max(0.0, 1 - (t.get("mismatches") or 0) / t["cells"])
    return parts


def accuracy(parts: dict, weights: dict | None = None):
    """Weighted accuracy, 0..100 with one decimal, over the checks that apply. None if none applies."""
    w = weights or WEIGHTS
    used = {k: v for k, v in parts.items() if v is not None and w.get(k)}
    if not used:
        return None
    total = sum(w[k] for k in used)
    return round(100 * sum(parts[k] * w[k] for k in used) / total, 1)


FINDINGS_LIMIT = 200                  # places listed per file; a list this long may be cut


def findings(rep: dict, limit: int = FINDINGS_LIMIT) -> list:
    """The places that cost accuracy: [{kind, page, detail}] for the review list."""
    out = []
    if not isinstance(rep, dict):
        return out
    for page, items in ((rep.get("numbers") or {}).get("pages_with_missing") or []):
        out.append({"kind": "numbers", "page": page, "detail": "missing: " + ", ".join(map(str, items[:6]))})
    for r, page, lost in ((rep.get("chars") or {}).get("pages_below_99_5") or []):
        out.append({"kind": "text", "page": page, "detail": f"recall {r}, {lost} characters missing"})
    for page, extra in ((rep.get("extra_text") or {}).get("pages") or []):
        out.append({"kind": "text", "page": page, "detail": f"{extra} characters not on the source page"})
    for ex in ((rep.get("headings") or {}).get("examples") or []):
        m = re.match(r"p\.(\d+)\s+(.*)", ex)
        out.append({"kind": "headings", "page": int(m.group(1)) if m else None, "detail": m.group(2) if m else ex})
    for ex in ((rep.get("tables") or {}).get("examples") or []):
        out.append({"kind": "tables", "page": ex.get("page") if isinstance(ex, dict) else None,
                    "detail": ex.get("detail") if isinstance(ex, dict) else str(ex)})
    for page in sorted(set(((rep.get("unreadable") or {}).get("pages") or []))):
        out.append({"kind": "formula", "page": page, "detail": "text layer cannot be decoded"})
    # scanned pages: each place the two OCR engines read differently, with both readings (a person or the AI picks)
    read_pages = set()
    if rep.get("route") == "ocr":
        for pg in rep.get("pages") or []:
            for pair in (pg.get("disagreements") or [])[:10]:
                if isinstance(pair, (list, tuple)) and len(pair) == 2 and (pair[0] or pair[1]):
                    out.append({"kind": "reading", "page": pg.get("page"), "detail": f"{pair[0]} / {pair[1]}",
                                "a": str(pair[0]), "b": str(pair[1])})
                    read_pages.add(pg.get("page"))
    for page in (rep.get("review_pages") or []):
        if page not in read_pages:
            out.append({"kind": "text", "page": page, "detail": "the two OCR engines disagree"})
    return out[:limit]


def classify(result: dict, error: str | None = None) -> dict:
    """Turn one file's pipeline result (or its error) into an outcome. `result` is what distill_any returns."""
    if error is not None or not result:
        return {"outcome": "unprocessable", "reason": reason_code(error or ""), "accuracy": None, "parts": {},
                "diffs": 0, "number_diffs": 0, "findings": [], "detail": (error or "")[:300]}
    verdict, rep = result.get("verdict"), result.get("report") or {}
    if verdict == "SKIP":
        cls = ((result.get("triage") or {}).get("class")) or ""
        return {"outcome": "skipped" if cls not in ("protected", "drm", "damaged") else "unprocessable",
                "reason": {"protected": "protected", "drm": "drm", "damaged": "unreadable"}.get(cls, "unsupported"),
                "accuracy": None, "parts": {},
                "diffs": 0, "number_diffs": 0, "findings": [],
                "detail": ((result.get("triage") or {}).get("reason")) or ""}
    if isinstance(rep.get("source_unchanged"), dict) and rep["source_unchanged"].get("ok") is False:
        return {"outcome": "unprocessable", "reason": "source_changed", "accuracy": None, "parts": {}, "diffs": 0,
                "number_diffs": 0, "findings": [], "detail": REASONS["source_changed"]}
    parts = parts_from_report(rep)
    acc = accuracy(parts)
    items = findings(rep)
    return {"outcome": "result", "reason": "", "accuracy": acc, "parts": {k: (None if v is None else round(v, 4)) for k, v in parts.items()},
            "diffs": len(items), "number_diffs": sum(1 for f in items if f["kind"] == "numbers"),
            "findings": items, "detail": "",
            "basis": "ocr_agreement" if rep.get("route") == "ocr" else "verification"}


def decide(accuracy_value, threshold: float) -> str:
    """'ok' (meets the threshold) or 'below'. The threshold is about accuracy only (the owner, 2026-11-29): number
    differences and rule checks are places a person may look at, and they already cost accuracy, but they never hold a
    file whose accuracy meets the threshold. Before, a "number guard" did, so files at 99.4% stayed "below"."""
    if accuracy_value is None:
        return "below"
    return "ok" if accuracy_value >= threshold else "below"
