"""What the Fire folder showed (2026-11-30): booklet spreads, two-column text, picture-only pages on a turned page,
vendor DRM, and a library stamp along the page edge."""
import pymupdf
from PIL import Image, ImageDraw

from app.distill import licence as L, ocr as O, pdf_extract as X, scoring as SC, triage as T


# ------------------------------------------------------------------ two pages scanned side by side
def _spread(gap=True, w=1400, h=990):
    img = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(img)
    def line(x0, x1, y):                                                         # strokes, like letters
        for x in range(x0, x1, 7):
            d.rectangle((x, y, x + 2, y + 10), fill=0)
    for y in range(60, h - 60, 24):
        line(60, w // 2 - 60, y)                                                 # left page lines
        line(w // 2 + 60, w - 60, y)                                             # right page lines
        if not gap:
            line(w // 2 - 60, w // 2 + 60, y)                                    # lines run across the middle
    return img


def test_a_spread_is_cut_at_its_gutter_and_a_landscape_page_is_not():
    x = O.spread_gutter(_spread())
    assert x is not None and abs(x - 700) < 60
    assert O.spread_gutter(_spread(gap=False)) is None                          # a landscape table or drawing
    assert O.spread_gutter(_spread(w=990, h=1400)) is None                       # portrait: one page


def test_each_engine_reads_the_left_page_then_the_right_page_at_full_size():
    seen = []

    class E:
        def read(self, img, **kw):
            seen.append(img.size)
            return ("L" if len(seen) == 1 else "R"), 0.9
    text, conf = O.read_page(E(), _spread(w=6000, h=3960))
    assert text == "L\nR" and conf == 0.9
    assert all(max(s) == O.MAX_SIDE for s in seen) and len(seen) == 2              # each half shrunk on its own


def test_the_cache_keys_name_the_spread_reading():
    assert O.engine_key(O.RapidOCREngine()).endswith("+spreads") and O.engine_key(O.TesseractEngine()).endswith("+spreads")


# ------------------------------------------------------------------ two columns in a text PDF
class _It:
    def __init__(self, x0, y0, x1, y1, name):
        self.bbox, self.name = (x0, y0, x1, y1), name


def test_two_columns_are_read_column_by_column_with_a_wide_heading_between_bands():
    boxes = [(50, y, 280, y + 10) for y in range(100, 400, 20)] + [(320, y, 550, y + 10) for y in range(100, 400, 20)]
    g = X.text_gutter(boxes, 600)
    assert g is not None and 280 <= g <= 320
    items = [_It(50, 120, 280, 130, "L1"), _It(320, 110, 550, 120, "R1"), _It(50, 60, 550, 80, "TITLE"),
             _It(50, 500, 550, 520, "WIDE"), _It(320, 540, 550, 550, "R2"), _It(50, 560, 280, 570, "L2")]
    assert [i.name for i in X.reading_order(items, g)] == ["TITLE", "L1", "R1", "WIDE", "L2", "R2"]


def test_one_column_and_a_table_of_short_cells_have_no_gutter():
    assert X.text_gutter([(50, y, 550, y + 10) for y in range(100, 600, 20)], 600) is None
    cells = [(x, y, x + 40, y + 10) for y in range(100, 600, 20) for x in (60, 200, 340, 480)]
    assert X.text_gutter(cells, 600) is None


# ------------------------------------------------------------------ triage
def test_picture_pages_on_a_turned_page_are_a_scan(tmp_path):
    img = Image.new("RGB", (842, 595), "white")
    ImageDraw.Draw(img).text((100, 100), "SCANNED", fill="black")
    png = tmp_path / "p.png"
    img.save(png)
    doc = pymupdf.open()
    for i in range(6):
        pg = doc.new_page(width=842, height=595)
        pg.insert_image(pg.rect, filename=str(png))
        if i in (2, 4):
            pg.insert_text((300, 300), "a stray comment written over the picture of the page, " * 2, fontsize=6)
        pg.set_rotation(90)
    f = tmp_path / "marked-up scan.pdf"
    doc.save(f)
    assert T.triage_pdf(str(f))["class"] == "scan"


def test_vendor_drm_is_named_and_never_read(tmp_path):
    f = tmp_path / "fileopen.pdf"
    f.write_bytes(b"%PDF-1.7\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R/Encrypt 9 0 R>>\n"
                  b"9 0 obj<</Filter/FOPN_foweb/V 2>>endobj\n%%EOF")
    t = T.triage_pdf(str(f))
    assert t["class"] == "drm" and t["drm"] == "FileOpen"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "decoy words " * 20)
    doc.set_metadata({"producer": "iTextSharp; Vitrium Security version 2026.4.0"})
    g = tmp_path / "vitrium.pdf"
    doc.save(g)
    assert T.triage_pdf(str(g))["class"] == "drm"
    out = SC.classify({"verdict": "SKIP", "triage": T.triage_pdf(str(g))})
    assert out["outcome"] == "unprocessable" and out["reason"] == "drm"


def test_an_ordinary_pdf_is_not_taken_for_drm(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Clause 1.1 Scope " * 30)
    f = tmp_path / "plain.pdf"
    doc.save(f)
    assert T.drm_vendor(str(f), pymupdf.open(f)) is None


# ------------------------------------------------------------------ library stamps along the page edge
def test_the_library_copy_stamps_are_recognised_and_ordinary_sentences_are_not():
    assert L.is_stamp_line("Copyrighted material licensed by SAI Global TAFE NSW (TAFE Library Services). Accessed on 2020-02-14.")
    assert L.is_stamp_line("Reproduction,distribution,storage or use on a network is prohibited.")
    assert not L.is_stamp_line("Reproduction of Table 4.1 is permitted for design purposes.")


# ------------------------------------------------------------------ drawing or document, unreadable text layer (1.0.43)
def _pdf(tmp_path, name, pages, size=(842, 595), text="", vectors=0, rotate=False):
    doc = pymupdf.open()
    for _ in range(pages):
        pg = doc.new_page(width=size[0], height=size[1])
        for i in range(vectors):
            pg.draw_line((10 + i % 400, 10 + i % 300), (30 + i % 400, 60 + i % 300))
        y = 40
        for line in text.split("\n"):
            pg.insert_text((30, y), line, fontsize=6)
            y += 8
    f = tmp_path / name
    doc.save(f)
    return str(f)


PROSE = "\n".join("The unit shall be installed so that the discharge is visible and the trap is accessible. " * 2 for _ in range(30))


def test_a3_pages_of_prose_are_a_document_and_an_a1_sheet_of_labels_is_a_drawing(tmp_path):
    """AS 2252.2, Billi and Thermann were filed as drawings because A3 and tabloid are over the old 1000 pt line; the
    A1 sprinkler plan with 4,500 characters is a sheet whatever its text."""
    a3_doc = _pdf(tmp_path, "brochure.pdf", 4, size=(1191, 842), text=PROSE, vectors=400)
    assert T.triage_pdf(a3_doc)["class"] == "text"
    a3_sheet = _pdf(tmp_path, "sheet.pdf", 1, size=(1191, 842), text="DN 100 PVC\nSTACK 2", vectors=800)
    assert T.triage_pdf(a3_sheet)["class"] == "drawing"
    a1_sheet = _pdf(tmp_path, "a1.pdf", 1, size=(2384, 1684), text=PROSE, vectors=800)
    assert T.triage_pdf(a1_sheet)["class"] == "drawing"
    one_busy_page = _pdf(tmp_path, "mixed.pdf", 1, size=(1191, 842), text=PROSE, vectors=0)   # no vector elements: not a drawing
    assert T.triage_pdf(one_busy_page)["class"] == "text"


def test_a_text_layer_of_control_characters_is_read_by_ocr(tmp_path):
    """AS 1289.5.2.1: the font has no character map, the text layer is \\x00\\x01\\x02 on most pages."""
    junk = "\n".join("".join(chr(1 + (i * 7 + j) % 30) for j in range(60)) for i in range(20))
    doc = pymupdf.open()
    for _ in range(6):
        pg = doc.new_page()
        pg.insert_text((30, 60), "fallback", fontsize=8)
    f = tmp_path / "garbled.pdf"
    doc.save(f)
    assert T._garbled(junk) and not T._garbled(PROSE) and not T._garbled("")
    assert T._garbled("".join(chr(c) for c in range(1, 30)) * 5)
    assert not T._garbled("Table 3.1 | 25 | 40 | 63 | 100\n3.1 Pipe sizes in mm")        # digits and symbols are not garbage


def test_the_agreement_is_the_share_of_the_published_words_the_other_engine_confirms():
    """Tesseract's dot leaders, rules, the licence watermark and its extra marks are not differences (2026-12-01)."""
    published = "Table 4.1 Pipe sizes\nDN 100 must be installed\nSee clause 5.2"
    other = "Table 4.1 Pipe sizes .......... ... |\nDN 100 must be installed ______\nSee clause 5.2 — - |\nCopyrighted material distributed by SAI Global and licensed to EXAMPLE - LIBRARY on 05/16/2023 00:18:50."
    same, diffs = O.agreement(published, other)
    assert same == 1.0 and diffs == []
    half = O.agreement("alpha beta gamma delta", "alpha beta zzz yyy")[0]
    assert half == 0.5                                                          # 2 of the 4 published words
    assert O.agreement("", "")[0] == 1.0 and O.agreement("", "some words")[0] == 0.0
    assert O.agreement("a b c d", "a b c d e f g h i j")[0] == 1.0                # extra words in the other reading
