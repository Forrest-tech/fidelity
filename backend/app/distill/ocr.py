# -*- coding: utf-8 -*-
"""OCR framework for scans and images (spec F-14, F-22, Phase 4).

- Engines are plug-ins behind one interface: RapidOCR (PP-OCR on ONNX, pip) and Tesseract 5
  (system binary through pytesseract). Further engines (e.g. on the Mac) register the same way.
- Two engines read every page; their texts are aligned word by word. A page is accepted
  automatically only when the engines agree (>= AGREE) and both are confident (>= CONF).
  Anything else, or a page read by a single engine, goes to the human review queue.
- Rule-based corrections (correct.py) run before the vote and every change is logged.
"""
from __future__ import annotations

import difflib
import hashlib
import os
import re
import shutil
import sys
from dataclasses import dataclass, field

AGREE = 0.995          # share of words both engines read identically
CONF = 0.90            # mean engine confidence
RENDER_DPI = 300
# Longest image side fed to an engine. 1400 px (a 4 GB machine's choice) is about 120 dpi for A4 and 85 dpi for an A3 sheet:
# the small print of product sheets was lost (2026-12-01, agreement 0.52 -> 0.85 on an A3 sheet at 2800 px); on A4 pages
# with known text it changes nothing (word precision 99.6 -> 99.4 %, recall 98.4 -> 98.3 %) and costs 0.4 s a page.
MAX_SIDE = 2800

# RapidOCR ships a Chinese recognition model; English documents need the English one (PP-OCRv3 en,
# Apache-2.0). It is downloaded once by scripts/fetch_ocr_models.py, pinned by revision and SHA-256.
_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
MODEL_DIR = os.environ.get("FIDELITY_OCR_MODELS") or os.path.join(_REPO, "data", "models")
EN_REC = {
    "file": "en_PP-OCRv3_rec_infer.onnx",
    "url": "https://huggingface.co/SWHL/RapidOCR/resolve/1cfba2e90fc938db55889873735088de210cc173/"
           "PP-OCRv3/en_PP-OCRv3_rec_infer.onnx",
    "sha256": "ef7abd8bd3629ae57ea2c28b425c1bd258a871b93fd2fe7c433946ade9b5d9ea",
    "size": 8967018,
}
TESSERACT_WIN = (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                 os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"))


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def en_rec_model() -> str | None:
    """Path of the verified English recognition model, or None when it is missing or altered."""
    p = os.path.join(MODEL_DIR, EN_REC["file"])
    if os.path.isfile(p) and os.path.getsize(p) == EN_REC["size"] and sha256(p) == EN_REC["sha256"]:
        return p
    return None


def tesseract_cmd() -> str | None:
    return shutil.which("tesseract") or next((p for p in TESSERACT_WIN if os.path.isfile(p)), None)


@dataclass
class PageOCR:
    page: int
    text: str                                 # text chosen for publication (primary engine, corrected)
    engines: dict = field(default_factory=dict)   # name -> {"text", "conf"}
    agreement: float | None = None
    conf: float | None = None
    status: str = "review"                    # "ok" | "review"
    reasons: list = field(default_factory=list)
    disagreements: list = field(default_factory=list)
    corrections: list = field(default_factory=list)


# ------------------------------------------------------------------ engines
TEXT_SCORE = 0.5                      # RapidOCR's own default: a line read with a lower score is left out ...
LOW_SCORE = 0.3                       # ... except a short figure, kept down to this score
SHORT_FIGURE = re.compile(r"[0-9]{1,3}|[—–-]")


class RapidOCREngine:
    name = "rapidocr"
    _eng = None
    model = None           # "en" with the English recognition model, "ch" with the bundled default
    variant = "short-figures+spreads"   # part of the cache key: pages read before short figures were kept, or
    # before two-page spreads were read page by page, are read again

    @classmethod
    def available(cls) -> bool:
        try:
            import rapidocr_onnxruntime  # noqa: F401
            return True
        except Exception:
            return False

    def read(self, img):
        import numpy as np
        if RapidOCREngine._eng is None:
            from rapidocr_onnxruntime import RapidOCR
            en = en_rec_model()
            # The 0/180 degree line classifier flips long upright lines and turns them into garbage
            # (measured: one line per page lost). Upside-down scans still go to review: Tesseract disagrees.
            # rec_batch_num=1: lines are recognised one by one. In batches every line is padded to the widest line of
            # its batch, and a standard's page mixes full-width lines with short ones: measured 2026-11-26 on a dense
            # page, recognition took 26.9 s in batches of 6 and 14.6 s one by one, with identical text.
            # text_score 0.3: a lone digit in a table cell ("2", "8") scores 0.3-0.5 and was dropped, so a pipe sizing
            # table lost its header row of lengths and its DN 6 / DN 8 rows (AS/NZS 5601.1:2022 Table F.13,
            # 2026-11-30). Below 0.5 only such short figures are kept (see SHORT_FIGURE); other text needs 0.5.
            kw = {"use_angle_cls": False, "rec_batch_num": 1, "text_score": LOW_SCORE}
            _limit_onnx_threads(int(os.environ.get("FIDELITY_OCR_THREADS") or 0))
            RapidOCREngine._eng = RapidOCR(rec_model_path=en, **kw) if en else RapidOCR(**kw)
            RapidOCREngine.model = "en" if en else "ch"
        res, _ = RapidOCREngine._eng(np.asarray(img.convert("RGB")))
        lines = []
        for item in res or []:
            box, txt, conf = item[0], item[1], float(item[2])
            if conf < LOW_SCORE or (conf < TEXT_SCORE and not SHORT_FIGURE.fullmatch(txt.strip())):
                continue
            if txt.strip():
                lines.append((min(p[1] for p in box), min(p[0] for p in box), txt.strip(), conf))
        return _join_lines(lines)


def _limit_onnx_threads(threads: int):
    """RapidOCR 1.2.3 builds its onnxruntime sessions with default options and ignores a thread count passed to it:
    every session took all cores and spun while idle, so 11 readers ran 127 busy threads on 12 cores (load 133,
    2026-12-01). Its SessionOptions are replaced by ones with a fixed thread count and no spinning."""
    import onnxruntime as ort
    from rapidocr_onnxruntime import utils as RU

    def options():
        o = ort.SessionOptions()
        if threads > 0:
            o.intra_op_num_threads = threads
        o.inter_op_num_threads = 1
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        o.add_session_config_entry("session.inter_op.allow_spinning", "0")
        return o
    RU.SessionOptions = options


class TesseractEngine:
    name = "tesseract"
    model = "eng"
    variant = "sparse-retry+spreads"   # part of the cache key: readings made before the table retry, or before
    # two-page spreads were read page by page, are read again

    @classmethod
    def available(cls) -> bool:
        try:
            import pytesseract  # noqa: F401
        except Exception:
            return False
        return tesseract_cmd() is not None

    def read(self, img, psm: int = 3):
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd()
        d = pytesseract.image_to_data(img, lang="eng", config=f"--psm {psm}", output_type=pytesseract.Output.DICT)
        words = {}
        for i, w in enumerate(d["text"]):
            if not w.strip() or float(d["conf"][i]) < 0:
                continue
            key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
            y, x = d["top"][i], d["left"][i]
            words.setdefault(key, []).append((x, y, w.strip(), float(d["conf"][i]) / 100.0))
        lines = []
        for ws in words.values():
            ws.sort()
            lines.append((min(w[1] for w in ws), ws[0][0], " ".join(w[2] for w in ws), sum(w[3] for w in ws) / len(ws)))
        return _join_lines(lines)


class AppleVisionEngine:
    """macOS Vision framework (Phase 6, Mac mini) through the `ocrmac` package; 'accurate' level."""
    name = "applevision"
    model = "vision-accurate"

    @classmethod
    def available(cls) -> bool:
        if sys.platform != "darwin":
            return False
        try:
            import ocrmac  # noqa: F401
            return True
        except Exception:
            return False

    def read(self, img):
        from ocrmac import ocrmac
        res = ocrmac.OCR(img.convert("RGB"), recognition_level="accurate", language_preference=["en-US"]).recognize()
        lines = []
        for text, conf, (x, y, w, h) in res:          # normalised box, origin bottom-left
            if text.strip():
                lines.append(((1 - y - h) * img.height, x * img.width, text.strip(), float(conf)))
        return _join_lines(lines)


class PaddleOCREngine:
    """PaddleOCR 3 (PP-OCRv5, English). Heavier than RapidOCR; meant for the Mac mini or a server."""
    name = "paddle"
    model = "pp-ocrv5-en"
    _eng = None

    @classmethod
    def available(cls) -> bool:
        try:
            import paddleocr  # noqa: F401
            return True
        except Exception:
            return False

    def read(self, img):
        import numpy as np
        if PaddleOCREngine._eng is None:
            from paddleocr import PaddleOCR
            PaddleOCREngine._eng = PaddleOCR(lang="en", use_doc_orientation_classify=False,
                                             use_doc_unwarping=False, use_textline_orientation=False)
        lines = []
        for page in PaddleOCREngine._eng.predict(np.asarray(img.convert("RGB"))):
            for text, score, box in zip(page["rec_texts"], page["rec_scores"], page["rec_boxes"]):
                if str(text).strip():
                    lines.append((float(box[1]), float(box[0]), str(text).strip(), float(score)))
        return _join_lines(lines)


ENGINES = [AppleVisionEngine, PaddleOCREngine, RapidOCREngine, TesseractEngine]
SELECTION_FILE = os.environ.get("FIDELITY_OCR_SELECTION") or os.path.join(_REPO, "data", "ocr_engines.json")


def engine_order():
    """Engine names in the order to use, best first: FIDELITY_OCR_ENGINES (comma list) wins; otherwise the
    selection the benchmark wrote (`ocr_benchmark.py --select`); otherwise the built-in order."""
    env = [x.strip() for x in os.environ.get("FIDELITY_OCR_ENGINES", "").split(",") if x.strip()]
    if env:
        return env
    try:
        import json
        with open(SELECTION_FILE, encoding="utf-8") as f:
            return list(json.load(f)["engines"])
    except (OSError, ValueError, KeyError):
        return [e.name for e in ENGINES]


def all_engines():
    """Every installed engine (for benchmarking), regardless of the selection."""
    return [e() for e in ENGINES if e.available()]


def available_engines():
    """Installed engines in the chosen order. The first one's text is published; the second cross-checks."""
    by_name = {e.name: e for e in ENGINES}
    order = [n for n in engine_order() if n in by_name] + [e.name for e in ENGINES if e.name not in engine_order()]
    chosen = [by_name[n]() for n in order if by_name[n].available()]
    if os.environ.get("FIDELITY_OCR_ENGINES"):
        wanted = engine_order()
        chosen = [e for e in chosen if e.name in wanted]
    return chosen[:2] if len(chosen) > 2 else chosen


def _join_lines(lines):
    """(top, left, text, conf) -> page text in reading order + mean confidence (weighted by length)."""
    lines.sort(key=lambda l: (round(l[0] / 12), l[1]))
    text = "\n".join(l[2] for l in lines)
    n = sum(len(l[2]) for l in lines)
    conf = sum(l[3] * len(l[2]) for l in lines) / n if n else 0.0
    return text, conf


# ------------------------------------------------------------------ voting
_WORD = re.compile(r"\S+")


_TYPO = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "–": "—"})


def _typo(s: str) -> str:
    """Typographic variants of the same character compare equal (the published text is not changed)."""
    return s.translate(_TYPO).replace("--", "—")


def _content(tokens):
    """The tokens that are text: with a letter or a digit. Dot leaders, rules and stray marks are not."""
    return [w for w in tokens if any(ch.isalnum() for ch in w)]


def agreement(a: str, b: str):
    """Share of the PUBLISHED reading's words (engine A) that engine B confirms, and the spans where they differ.

    It was `same / max(words of A, words of B)` over all tokens: Tesseract reads about 10 % more "words" than RapidOCR
    (dot leaders of a contents page, table rules, the licence watermark), and each of them counted as a difference.
    Measured on 39 pages with known text (AS/NZS 5601.1): the published reading is 99.2 % right, the old figure said
    81.3 %, this one 89.1 %; the pages the old figure put under 80 % were 98.1 % right (2026-12-01)."""
    from . import licence as L
    strip = lambda t: "\n".join(ln for ln in t.split("\n") if not L.is_stamp_line(ln))        # noqa: E731
    wa, wb = _content(_WORD.findall(_typo(strip(a)))), _content(_WORD.findall(_typo(strip(b))))
    if not wa:
        return (1.0 if not wb else 0.0), []
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    same = sum(bl.size for bl in sm.get_matching_blocks())
    diffs = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        if "".join(wa[i1:i2]) == "".join(wb[j1:j2]):    # same characters, only spacing differs ("25 m." / "25m.")
            same += i2 - i1
            continue
        diffs.append((" ".join(wa[i1:i2]), " ".join(wb[j1:j2])))
    return min(1.0, same / len(wa)), diffs


def decide(page: int, readings: dict, corrected: str, corrections: list) -> PageOCR:
    r = PageOCR(page=page, text=corrected, engines=readings, corrections=corrections)
    confs = [v["conf"] for v in readings.values()]
    r.conf = round(min(confs), 4) if confs else 0.0
    if len(readings) < 2:
        r.reasons.append("only one OCR engine available: cannot cross-check")
    else:
        names = list(readings)
        r.agreement, diffs = agreement(readings[names[0]]["text_corrected"], readings[names[1]]["text_corrected"])
        r.agreement = round(r.agreement, 4)
        r.disagreements = diffs[:50]
        if r.agreement < AGREE:
            r.reasons.append(f"engines disagree on {len(diffs)} span(s) (agreement {r.agreement:.3f})")
    if r.conf < CONF:
        r.reasons.append(f"low confidence {r.conf:.2f}")
    if not corrected.strip():
        r.reasons.append("no text recognised")
    r.status = "ok" if not r.reasons else "review"
    return r


def engine_key(e) -> str:
    """What an engine's reading of a page depends on (engine, model, image size fed to it)."""
    key = f"{e.name}:{getattr(e, 'model', None) or ''}:{MAX_SIDE}:{RENDER_DPI}"
    variant = getattr(e, "variant", None)
    return f"{key}:{variant}" if variant else key


def ocr_image(img, page: int = 1, engines=None, cached: dict | None = None, on_read=None) -> PageOCR:
    """OCR one page with every engine, then correct and vote. `img` is the page image, or a function that makes it
    (called only when some engine has to read the page). `cached` holds earlier raw readings {engine_key: [text,
    conf]} of this very page, and `on_read(key, text, conf)` is told each new one: a run stopped part-way through a
    long scan carries on from the pages it already read instead of starting again (2026-11-27, the owner)."""
    from .correct import correct_text
    engines = engines if engines is not None else available_engines()
    cached = cached or {}
    readings, failures = {}, []
    todo = [e for e in engines if engine_key(e) not in cached]
    if todo and callable(img):
        img = img()
    # the image is made small enough for the engines in read_page, after a two-page spread is cut in two: shrunk
    # whole first, each page of a spread had half the size and both engines misread it (2026-11-30)

    def _read(e):
        if engine_key(e) in cached:
            text, conf = cached[engine_key(e)]
            return (text, float(conf)), None
        try:
            res = read_page(e, img)
        except Exception as x:          # an engine crash sends the page to review, never stops the run
            return None, f"{e.name} failed: {str(x)[:120]}"
        if on_read is not None:
            on_read(engine_key(e), res[0], res[1])
        return res, None
    # The engines read the same page at the same time: Tesseract runs as its own program, so it costs no time
    # beside RapidOCR (about 4 s a page saved). The order of `readings` stays the engines' order.
    if len(todo) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(len(engines), thread_name_prefix="ocr-engine") as ex:
            got = list(ex.map(_read, engines))
    else:
        got = [_read(e) for e in engines]
    got = _retry_sparse(engines, got, img, {engine_key(e) for e in todo}, on_read)
    for e, (res, fail) in zip(engines, got):
        if fail:
            failures.append(fail)
            continue
        text, conf = res
        fixed, log = correct_text(text)
        readings[e.name] = {"text": text, "text_corrected": fixed, "conf": round(conf, 4), "corrections": log}
    if not readings:
        return PageOCR(page=page, text="", status="review", reasons=failures or ["no OCR engine installed"])
    if len(readings) >= 2:                  # glossary layer: choose the known word where engines differ
        from . import glossary
        n0, n1 = list(readings)[:2]
        r0, r1 = readings[n0], readings[n1]
        r0["text_corrected"], r1["text_corrected"], glog = glossary.resolve(
            r0["text_corrected"], r1["text_corrected"], glossary.load(), (n0, n1))
        for entry in glog:
            readings[entry["engine"]]["corrections"].append(entry)
        from . import llm_correct                 # layer 4 (Phase 6, opt-in): constrained local model
        if llm_correct.enabled():
            r0["text_corrected"], r1["text_corrected"], llog = llm_correct.resolve(
                r0["text_corrected"], r1["text_corrected"], (n0, n1))
            for entry in llog:
                readings[entry.get("engine") or n0]["corrections"].append(entry)
    primary = next(iter(readings.values()))
    r = decide(page, readings, primary["text_corrected"], primary["corrections"])
    if failures:
        r.reasons += failures
        r.status = "review"
    return r


SPREAD_RATIO = (1.3, 1.6)              # two portrait pages side by side: about 1.41 wide for 1 high


def spread_gutter(img):
    """x where a scan of two booklet pages side by side divides, or None. A landscape image about twice as wide as a
    page, with a column near the middle that no text stroke crosses from top to bottom (white paper, or the smooth
    shadow of the fold). A landscape table or drawing has lines or text across the middle and is read whole."""
    import numpy as np
    w, h = img.size
    if not (SPREAD_RATIO[0] <= w / max(1, h) <= SPREAD_RATIO[1]):
        return None
    k = 600 / h
    g = np.asarray(img.convert("L").resize((max(2, int(w * k)), 600)), dtype=np.int16)
    edges = (np.abs(np.diff(g, axis=1)) > 40)[30:-30]        # strokes, not the margins' scanner noise
    lo, hi = int(g.shape[1] * 0.42), int(g.shape[1] * 0.58)
    # strokes in a window about 1.5 % of the width wide: the space between two letters is clear too, a gutter is wide
    win = max(5, int(g.shape[1] * 0.015))
    counts = np.convolve(edges.sum(axis=0), np.ones(win, dtype=int), mode="same")[lo:hi]
    x = int(np.argmin(counts))
    if counts[x] > 0.01 * edges.shape[0]:
        return None
    a = b = x                                                    # the middle of the clear run, not its first column
    while a > 0 and counts[a - 1] <= counts[x]:
        a -= 1
    while b < len(counts) - 1 and counts[b + 1] <= counts[x]:
        b += 1
    x = (a + b) // 2
    left, right = edges[:, :lo].sum(), edges[:, hi:].sum()
    if min(left, right) < 0.15 * max(left, right, 1):           # a half with (almost) nothing on it: one page
        return None
    return int((lo + x + 1) / k)


def _fit(img):
    """The image no larger than MAX_SIDE on its longest side (measured best for RapidOCR; fits a small machine)."""
    if img is None or not hasattr(img, "size") or max(img.size) <= MAX_SIDE:
        return img
    from PIL import Image
    k = MAX_SIDE / max(img.size)
    return img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)


def read_page(e, img, **kw):
    """One engine's reading of a page image. Two booklet pages scanned side by side are read as two pages, left then
    right: read whole, each line was taken across both pages, so the published text mixed them sentence by sentence
    and the engines agreed on only 66 % (FPAA guide to FPAA101D/H, 2026-11-30)."""
    x = None if img is None or not hasattr(img, "size") else spread_gutter(img)
    if x is None:
        return e.read(_fit(img), **kw)
    w, h = img.size
    a, b = e.read(_fit(img.crop((0, 0, x, h))), **kw), e.read(_fit(img.crop((x, 0, w, h))), **kw)
    n = len(a[0]) + len(b[0])
    return a[0] + "\n" + b[0], ((a[1] * len(a[0]) + b[1] * len(b[0])) / n if n else 0.0)


SPARSE_RETRY_SHARE = 0.6               # Tesseract read under 60 % of the other engine's words: read the page again


def _retry_sparse(engines, got, img, fresh, on_read):
    """Tesseract 5.3 (Debian, in the Docker image) takes a ruled table for a picture in its automatic layout mode
    (--psm 3) and skips it: on the pipe sizing tables of AS/NZS 5601.1:2022 it read 84 words where RapidOCR read 545,
    so the cross-check found "no agreement" on about 50 pages and the scan scored 79.6 % (2026-11-30). When it read
    far fewer words than the other engine, the page is read again as sparse text (--psm 11) and the fuller reading
    is kept. Ordinary pages are read once, as before."""
    got = list(got)
    for i, e in enumerate(engines):
        res, fail = got[i]
        # `fresh`: the engines that read the page just now, decided BEFORE reading. The store's dict for the page is
        # the very `cached` dict and gains each new reading as it is written, so it cannot tell (found 2026-11-30)
        if fail or res is None or getattr(e, "name", "") != "tesseract" or engine_key(e) not in fresh or img is None:
            continue
        others = [r for j, (r, f) in enumerate(got) if j != i and r]
        if not others:
            continue
        n_self, n_other = len(res[0].split()), max(len(r[0].split()) for r in others)
        if n_other < 40 or n_self >= SPARSE_RETRY_SHARE * n_other:
            continue
        try:
            alt = read_page(e, img, psm=11)
        except Exception:                                    # noqa: BLE001 - keep the first reading
            continue
        if len(alt[0].split()) > n_self:
            got[i] = (alt, None)
            if on_read is not None:
                on_read(engine_key(e), alt[0], alt[1])
    return got


def render_page(pdf_path: str, index: int, dpi: int = RENDER_DPI):
    import pymupdf
    from PIL import Image
    doc = pymupdf.open(pdf_path)
    try:
        pix = doc[index].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        return Image.frombytes("L", (pix.width, pix.height), pix.samples)
    finally:
        doc.close()
