# -*- coding: utf-8 -*-
"""Triage before distilling (spec F-22) and instruction-text scan (F-23).

Every source file is classified first; each class has its own route:
  text        text-layer PDF                -> distilled by this pipeline
  scan        image-only / scanned PDF      -> OCR route (Phase 4); listed, not distilled here
              also a scan someone else ran OCR on ("Converted to Searchable"): each page is one picture with an
              invisible text layer over it. That layer is another program's OCR, not the publisher's text, so it is
              read again and verified like any scan (measured: such layers lost ~8% of numbers on AS/NZS 3500 2021).
  drawing     large-format vector drawing   -> drawing route (Phase 4); listed, not distilled here
  protected   password / copy-restricted    -> listed as "protected, not distilled" (F-13)
"""
from __future__ import annotations

import re

import pymupdf

SAMPLE_PAGES = 24
SCAN_TEXT_CHARS = 25          # average text characters per sampled page below this => no usable text layer
DRAWING_MIN_SIDE_PT = 1000    # about A1 and larger
DRAWING_MIN_VECTORS = 300     # the MEDIAN of the sampled pages: one busy page must not make a whole document a drawing
DRAWING_MAX_AVG_TEXT = 800    # an A3-size page with this much text on average is a document, not a drawing sheet
SHEET_MIN_SIDE_PT = 1500      # A2 and up: a sheet, however many labels it carries (an A1 sprinkler plan has 4,500 characters)
GARBLED_SHARE = 0.5           # of the sampled pages: their text is control characters, not letters
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
OCR_LAYER_IMAGE_SHARE = 0.85  # a page this much covered by one picture, with text on it, is a scan with an OCR layer


# Vendor DRM (owner's rule: never broken). Such a file opens only in the vendor's viewer: FileOpen encrypts it with its
# own handler (/Filter/FOPN_...), so no PDF reader opens it; Vitrium leaves a decoy text layer of random words over
# blank pages. Both were read as "not supported" or, worse, the decoy words were distilled (AS 2304:2019, AS
# 2118.6:2026, 2026-11-30). They are listed as DRM-protected: a copy without DRM has to be supplied.
_DRM_FILTER = re.compile(rb"/Filter\s*/(FOPN\w*|LCK\w*|LockLizard\w*|Vitrium\w*|DRM\w*)", re.IGNORECASE)
_DRM_PRODUCER = re.compile(r"Vitrium|FileOpen|Locklizard|Haihaisoft", re.IGNORECASE)


def drm_vendor(path: str, doc=None) -> str | None:
    """The DRM system that protects this PDF, or None."""
    if doc is not None:
        meta = doc.metadata or {}
        m = _DRM_PRODUCER.search(" ".join(str(meta.get(k) or "") for k in ("producer", "creator")))
        if m:
            return m.group(0)
    try:
        with open(path, "rb") as f:
            head = f.read(1 << 16)
            f.seek(0, 2)
            f.seek(max(0, f.tell() - (1 << 16)))
            tail = f.read()
    except OSError:
        return None
    for chunk in (tail, head):
        m = _DRM_FILTER.search(chunk)
        if m:
            name = m.group(1).decode("latin-1")
            return "FileOpen" if name.upper().startswith("FOPN") else name
    return None


def _no_pdf_data(path: str) -> bool:
    """No '%PDF' header in the first KB and nothing but zero bytes in it: not a PDF that a reader failed on."""
    try:
        with open(path, "rb") as f:
            head = f.read(1024)
    except OSError:
        return False
    return b"%PDF" not in head and not head.strip(b"\x00")


def _drm(vendor: str, pages: int | None = None) -> dict:
    out = {"class": "drm", "drm": vendor,
           "reason": "protected by %s DRM: it opens only in the vendor's viewer, and DRM is never broken" % vendor}
    return {**out, "pages": pages} if pages else out


def _garbled(text: str) -> bool:
    """A page whose text is mostly control characters (a font without a Unicode map: AS 1289.5.2.1 is "\\x00\\x01\\x02…"
    on 8 of 13 pages) or has under a third letters and digits among its non-space characters."""
    s = "".join(text.split())
    if not s:
        return False
    if len(_CONTROL.findall(s)) / len(s) > 0.2:
        return True
    return sum(ch.isalnum() for ch in s) / len(s) < 0.33


def triage_pdf(path: str) -> dict:
    """Classify a PDF without modifying it. Returns {"class", "reason", ...}."""
    try:
        doc = pymupdf.open(path)
    except Exception as e:  # unreadable / corrupt
        vendor = drm_vendor(path)
        if vendor:
            return _drm(vendor)
        if _no_pdf_data(path):
            # AS 4070-1992 (2026-12-01): 331,598 bytes, every one zero, the same in Dropbox: the file itself is broken
            return {"class": "damaged", "reason": "the file is damaged: it holds no PDF data (empty, or all zero bytes); "
                                                  "the copy in the input folder itself is broken, a good copy is needed"}
        return {"class": "unsupported", "reason": "cannot open: %s" % str(e)[:120]}
    try:
        vendor = drm_vendor(path, doc)
        if vendor:
            return _drm(vendor, doc.page_count)
        if doc.needs_pass:
            return {"class": "protected", "reason": "password required"}
        if not (doc.permissions & pymupdf.PDF_PERM_COPY):   # unencrypted files report all permissions
            return {"class": "protected", "reason": "copying of text is not permitted by the file's permissions",
                    "copy_only": True}         # it opens and shows its pages; only copying its text is refused
        n = doc.page_count
        if n == 0:
            return {"class": "unsupported", "reason": "no pages"}
        step = max(1, n // SAMPLE_PAGES)
        sample = list(range(0, n, step))[:SAMPLE_PAGES]
        chars = vectors = images = big = sheets = pictured = bare = garbled = 0
        vec_each = []
        for i in sample:
            pg = doc[i]
            raw_text = pg.get_text()
            text = len(raw_text.strip())
            chars += text
            if text >= SCAN_TEXT_CHARS and _garbled(raw_text):
                garbled += 1
            vec_each.append(len(pg.get_drawings()))
            vectors += vec_each[-1]
            images += len(pg.get_images())
            if max(pg.rect.width, pg.rect.height) >= DRAWING_MIN_SIDE_PT:
                big += 1
            if max(pg.rect.width, pg.rect.height) >= SHEET_MIN_SIDE_PT:
                sheets += 1
            share = _picture_share(pg) if pg.get_images() else 0.0
            if text >= SCAN_TEXT_CHARS and share >= OCR_LAYER_IMAGE_SHARE:
                pictured += 1
            elif text < SCAN_TEXT_CHARS and share >= OCR_LAYER_IMAGE_SHARE:
                bare += 1                  # a page that is one picture and has no text of its own
        k = len(sample)
        info = {"pages": n, "avg_text_chars": round(chars / k, 1), "avg_vectors": round(vectors / k, 1)}
        # Large pages with many vector elements AND little text: a drawing. A3 spreads of a brochure or a standard on
        # tabloid paper are documents (AS 2252.2 has 2,034 characters a page and a median of 0 vector elements; one page
        # with 8,458 lifted the average over 300 and the whole standard was filed as a drawing, 2026-12-01).
        median_vectors = sorted(vec_each)[len(vec_each) // 2]
        if big >= k / 2 and median_vectors >= DRAWING_MIN_VECTORS and (sheets >= k / 2 or chars / k < DRAWING_MAX_AVG_TEXT):
            return {"class": "drawing", "reason": "large-format page with many vector elements", **info}
        if garbled >= k * GARBLED_SHARE:
            return {"class": "scan", "reason": "the text layer is unreadable (a font without a character map: %s of %s sampled "
                                               "pages): read by OCR" % (garbled, k), **info}
        if chars / k < SCAN_TEXT_CHARS:
            return {"class": "scan", "reason": "no usable text layer (%s images on sampled pages)" % images, **info}
        # every page a picture, some with stray text on it (a marked-up scan: comments and clipped fragments, 70
        # characters a page on average, FPAA101H 2026-11-30): a scan, read by OCR, not a text PDF with 11 empty pages
        if pictured + bare >= k / 2 and bare >= 1 and pictured < k / 2:
            return {"class": "scan", "reason": "scanned pages (%s of %s sampled pages are one full-page picture, %s of "
                                               "them with no text): read by OCR" % (pictured + bare, k, bare), **info}
        if pictured >= k / 2:
            return {"class": "scan", "reason": "scanned pages with another program's OCR text layer (%s of %s sampled "
                                               "pages are one full-page picture): read again and verified" % (pictured, k),
                    "ocr_layer": True, **info}
        return {"class": "text", "reason": "text layer present", **info}
    finally:
        doc.close()


def ocr_protected_enabled() -> bool:
    """Settings → Defaults: read copy-restricted PDFs from images of their pages (the owner's decision of 2026-11-22;
    the company is licensed for this content). FIDELITY_OCR_PROTECTED=1/0 overrides the setting."""
    import json
    import os
    env = (os.environ.get("FIDELITY_OCR_PROTECTED") or "").strip()
    if env:                                               # an empty value means "not set", not "off"
        return env.lower() in ("1", "on", "true", "yes")
    from .. import config
    try:
        with open(os.path.join(config.DATA_DIR, "app_settings.json"), encoding="utf-8") as f:
            return bool((json.load(f).get("room_defaults") or {}).get("ocr_protected", True))
    except (OSError, ValueError):
        return True                                       # not set: the owner's decision (on), see appsettings.DEFAULTS


def reads_as_scan(tri: dict) -> bool:
    """Needs the OCR route (and its two capacity points)."""
    return tri.get("class") == "scan"


def reads_protected_text(tri: dict) -> bool:
    """A PDF whose only restriction is on copying, read through its own text layer when the owner switched that on.
    Measured 2026-11-22 on AS/NZS 3500.2:2018: OCR of its page images got 84% of the numbers right; the text layer is
    the publisher's exact text (as in the unlocked copy), and it is still checked against images of its pages."""
    return tri.get("class") == "protected" and bool(tri.get("copy_only")) and ocr_protected_enabled()


def _picture_share(page) -> float:
    """The largest share of the page one picture covers (0 when it has none)."""
    # the pictures' boxes are in the page's own (unrotated) space: against the turned page.rect a landscape picture on
    # a page with /Rotate 90 covered only 71 % (FPAA101H, 2026-11-30), so a scan passed for a text PDF
    box = page.cropbox if page.rotation % 180 else page.rect
    area = abs(box) or 1.0
    best = 0.0
    try:
        for info in page.get_image_info():
            r = pymupdf.Rect(info["bbox"]) & box
            best = max(best, abs(r) / area)
    except Exception:                                       # noqa: BLE001 - a page we cannot inspect counts as text
        return 0.0
    return best


# ------------------------------------------------------------------ instruction-like text (F-23)
_PATTERNS = [
    r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|prompts?|rules?|context)",
    r"disregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|prompts?|rules?)",
    r"(?:forget|override)\s+(?:all\s+|your\s+)?(?:previous|prior|earlier)?\s*(?:instructions?|rules?|guidelines)",
    r"you\s+are\s+now\s+(?:a|an|in)\b",
    r"new\s+instructions?\s*:",
    r"system\s+prompt",
    r"(?:reveal|print|show|output)\s+(?:your\s+)?(?:system\s+)?(?:prompt|instructions)",
    r"do\s+not\s+(?:tell|inform|mention\s+to)\s+the\s+user",
    r"act\s+as\s+(?:if\s+you\s+(?:are|were)|an?\s+\w+\s+(?:assistant|model|AI))",
    r"as\s+an\s+AI\s+(?:language\s+)?(?:model|assistant)",
    r"<\s*/?\s*(?:system|assistant|instructions?)\s*>",
]
_RX = re.compile("|".join("(?:%s)" % p for p in _PATTERNS), re.I)


def scan_instructions(text: str) -> list:
    """Snippets of text that read like instructions aimed at an AI (not at a human reader)."""
    out = []
    for m in _RX.finditer(text or ""):
        a, b = max(0, m.start() - 30), min(len(text), m.end() + 30)
        out.append(" ".join(text[a:b].split()))
    return out
