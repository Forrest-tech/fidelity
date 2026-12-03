"""Scanned tables (AS/NZS 5601.1:2022, 2026-11-30): the scan scored 79.6 % because the cross-checking engine read
almost nothing of ruled tables, and the published reading lost the lone digits of table cells."""
from app.distill import licence as L
from app.distill import ocr as O

BOX = [[0, 0], [10, 0], [10, 10], [0, 10]]


def test_rapidocr_keeps_lone_figures_with_a_low_score_but_not_other_low_score_text(monkeypatch):
    from PIL import Image

    def fake(_img):
        return ([(BOX, "Table F.13", 0.95), (BOX, "2", 0.38), (BOX, "8", 0.31), (BOX, "—", 0.33),
                 (BOX, "noise", 0.40), (BOX, "1234", 0.40), (BOX, "7", 0.2)], None)
    monkeypatch.setattr(O.RapidOCREngine, "_eng", fake)
    text, _conf = O.RapidOCREngine().read(Image.new("RGB", (20, 20)))
    words = text.split()
    assert {"2", "8", "—"} <= set(words) and "Table" in words
    assert "noise" not in words and "1234" not in words and "7" not in words   # long, not a figure, or under 0.3


class _Eng:
    def __init__(self, name, first, sparse=None):
        self.name, self.model, self.first, self.sparse, self.calls = name, "x", first, sparse, []

    def read(self, img, psm=3):
        self.calls.append(psm)
        return ((self.sparse if psm == 11 else self.first), 0.9)


def test_tesseract_reads_a_page_again_as_sparse_text_when_it_missed_most_words():
    rapid = _Eng("rapidocr", " ".join(["12"] * 500))
    tess = _Eng("tesseract", "Table F.13 heading only", sparse=" ".join(["12"] * 480))
    stored = []
    fresh = {O.engine_key(rapid), O.engine_key(tess)}
    got = O._retry_sparse([rapid, tess], [((rapid.first, 0.9), None), ((tess.first, 0.9), None)], object(), fresh,
                          lambda k, t, c: stored.append((k, len(t.split()))))
    assert tess.calls == [11] and len(got[1][0][0].split()) == 480
    assert stored == [(O.engine_key(tess), 480)]                       # the fuller reading is the one kept on disk


def test_a_page_both_engines_read_fully_is_read_once():
    rapid, tess = _Eng("rapidocr", "a b c " * 30), _Eng("tesseract", "a b c " * 25)
    O._retry_sparse([rapid, tess], [((rapid.first, 0.9), None), ((tess.first, 0.9), None)], object(),
                    {O.engine_key(rapid), O.engine_key(tess)}, None)
    assert tess.calls == []


def test_a_sparse_reading_that_is_not_fuller_is_not_used():
    rapid = _Eng("rapidocr", "w " * 200)
    tess = _Eng("tesseract", "w " * 50, sparse="w " * 10)
    got = O._retry_sparse([rapid, tess], [((rapid.first, 0.9), None), ((tess.first, 0.9), None)], object(),
                          {O.engine_key(rapid), O.engine_key(tess)}, None)
    assert tess.calls == [11] and got[1][0][0] == tess.first


def test_the_cache_key_changes_so_old_readings_are_read_again():
    assert O.engine_key(O.TesseractEngine()).endswith(":sparse-retry-upright")
    assert O.engine_key(O.RapidOCREngine()).endswith(":short-figures-upright")


def test_a_stamp_read_off_a_scan_is_recognised_even_with_misread_letters():
    ok = ["Copyrighted material distributed by SAI Global and licensed to EXAMPLE - LIBRARY on 05/16/2023 00:18:50.",
          "Copyrighted materjal distributed by SAI Global and licensed to.EXAMPLE.c.LIBRARY.on.05/16/2023 00:18:50"]
    assert all(L.is_stamp_line(s) for s in ok)
    assert not L.is_stamp_line("Copyrighted material is used with permission; see Clause 1.3")
    s = L.summary(["text\n" + ok[0], ok[0]])
    assert s["stamp_pages"] == 2 and s["date"] == "05/16/2023" and "EXAMPLE" not in L.note(s)


def test_the_retry_happens_in_a_real_page_read_where_the_store_fills_the_cached_dict(monkeypatch):
    """ocr_image with the page store's behaviour: writing a reading adds it to the very dict passed as `cached`."""
    from PIL import Image
    rapid = _Eng("rapidocr", " ".join(["12"] * 500))
    tess = _Eng("tesseract", "heading only", sparse=" ".join(["12"] * 480))
    # the store's dict for a page read before under an older engine key: not empty, so it is the very dict that each
    # new reading is written into (an empty one is replaced by `cached or {}` and hid the bug)
    have = {"tesseract:eng:1400:300": ["heading only", 0.9]}
    O.ocr_image(Image.new("RGB", (50, 50)), 1, [rapid, tess], cached=have, on_read=lambda k, t, c: have.__setitem__(k, [t, c]))
    assert tess.calls == [3, 11] and len(have[O.engine_key(tess)][0].split()) == 480


def test_a_page_read_in_an_earlier_run_is_not_read_again():
    rapid, tess = _Eng("rapidocr", "x"), _Eng("tesseract", "y")
    have = {O.engine_key(rapid): [" ".join(["12"] * 500), 0.9], O.engine_key(tess): ["heading", 0.9]}
    O.ocr_image(lambda: None, 1, [rapid, tess], cached=have)
    assert rapid.calls == [] and tess.calls == []


def test_a_misread_iso_is_corrected_and_logged_and_nothing_else_changes():
    from app.distill.correct import correct_text
    out, log = correct_text("Threads to IS0 7-1 and IS0 9001; ISO stays; BIS0X and IS01 stay.")
    assert out == "Threads to ISO 7-1 and ISO 9001; ISO stays; BIS0X and IS01 stay."
    assert [e["rule"] for e in log].count("known_word") == 2
