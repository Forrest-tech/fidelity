"""Sideways pages are turned upright before OCR (AS/NZS 5601.1:2013 p.111, 2026-11-30)."""
import pytest
from PIL import Image, ImageDraw

from app.distill import ocr as O

pytest.importorskip("pytesseract")
needs_tesseract = pytest.mark.skipif(O.tesseract_cmd() is None, reason="Tesseract is not installed")


def _page():
    """A page of ordinary text in a real font (Tesseract's orientation detector needs real letters)."""
    import pymupdf
    doc = pymupdf.open()
    pg = doc.new_page()
    text = ("The separation between any underground consumer piping and a communication cable shall be at least 100 mm. "
            "Pipes shall be installed so that they can be inspected and maintained. ") * 12
    pg.insert_textbox(pymupdf.Rect(60, 60, 540, 780), text, fontsize=11, fontname="helv")
    pix = pg.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def test_a_turn_is_made_only_when_the_turned_page_reads_better(monkeypatch):
    """Measured on AS/NZS 5601.1:2022 and AS/NZS 5601.1:2013 (2026-11-30)."""
    import pytesseract
    monkeypatch.setattr(O, "tesseract_cmd", lambda: "/usr/bin/tesseract")
    img = Image.new("L", (300, 200), 255)
    # (what the detector says, words as is, words turned, expected turn)
    cases = [("Rotate: 90\nOrientation confidence: 6.40", 186, 829, 90),     # a real sideways table page: x4.5
             ("Rotate: 180\nOrientation confidence: 4.98", 192, 43, 0),       # false "upside down" at confidence 5: x0.22
             ("Rotate: 180\nOrientation confidence: 5.07", 264, 64, 0),
             ("Rotate: 180\nOrientation confidence: 8.78", 69, 300, 180),     # really upside down: x4.35
             ("Rotate: 180\nOrientation confidence: 8.00", 100, 150, 0),      # a half turn must at least double
             ("Rotate: 270\nOrientation confidence: 9.19", 301, 300, 270),    # a quarter turn must not read worse
             ("Rotate: 90\nOrientation confidence: 9.00", 300, 100, 0),
             ("Rotate: 90\nOrientation confidence: 6.40", 0, 15, 0),          # too few words to trust a turn
             ("Rotate: 180\nOrientation confidence: 0.04", 50, 300, 0),       # the detector itself is unsure
             ("Rotate: 0\nOrientation confidence: 9.00", 300, 300, 0)]
    for osd, before, after, want in cases:
        monkeypatch.setattr(pytesseract, "image_to_osd", lambda im, osd=osd: osd)
        monkeypatch.setattr(O, "_confident_words", lambda im, b=before, a=after: a if im is not img else b)
        out, rot = O.upright(img)
        assert rot == want, (osd, before, after)
        assert (out.size == (200, 300)) == (want in (90, 270))                       # a quarter turn swaps the sides
    monkeypatch.setattr(pytesseract, "image_to_osd", lambda im: (_ for _ in ()).throw(RuntimeError("Too few characters")))
    assert O.upright(img) == (img, 0)                                                 # cannot tell: as it is


def test_without_tesseract_the_page_is_read_as_it_is(monkeypatch):
    monkeypatch.setattr(O, "tesseract_cmd", lambda: None)
    img = Image.new("L", (10, 10))
    assert O.upright(img) == (img, 0)


@needs_tesseract
def test_a_page_turned_either_way_or_upside_down_is_restored_exactly_and_an_upright_one_is_left():
    import numpy as np
    page = _page()
    out, rot = O.upright(page)
    assert rot == 0 and out is page
    for damaged in (page.rotate(90, expand=True), page.rotate(-90, expand=True), page.rotate(180)):
        fixed, rot = O.upright(damaged)
        assert rot in (90, 180, 270) and fixed.size == page.size
        assert np.abs(np.asarray(fixed, dtype=int) - np.asarray(page, dtype=int)).mean() == 0.0


def test_ocr_image_reads_the_turned_page_and_records_it(monkeypatch):
    seen = []

    class Eng:
        name, model = "rapidocr", "x"

        def read(self, img):
            seen.append(img.size)
            return ("word " * 80, 0.9)

    monkeypatch.setattr(O, "upright", lambda im: (im.rotate(-90, expand=True), 90))
    r = O.ocr_image(Image.new("L", (400, 200)), 1, [Eng()])
    assert seen == [(200, 400)] and r.rotated == 90
    seen.clear()
    r2 = O.ocr_image(lambda: (_ for _ in ()).throw(AssertionError("a cached page is not rendered again")), 1, [Eng()],
                     cached={O.engine_key(Eng()): ["word " * 80, 0.9]})
    assert seen == [] and r2.rotated == 0
