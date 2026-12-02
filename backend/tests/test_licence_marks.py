"""Licence marks are removed from the text wherever they are printed and recorded without the licensee (2026-11-29).

Found in the AS 5601 shared folder: AS 5601-2004 prints its stamp upright along the left edge (it ran into the text of
30 files, with the licensee's name), and two consolidated texts carry a full-page "This document has expired" panel
(every row counted as "in a box", so no clause heading was found: 78.4 %).
"""
import pymupdf

from app.distill import licence as L
from app.distill import pdf_extract as P
from app.distill import structure as S

STAMP_2013 = ("Licensed to jane example on 7 August 2013. 1 user personal license only. Copying, copy/pasting, storage & "
              "distribution or use on network prohibited. (10000001).Get permission to copy from or network this "
              "publication www.example.com/licensing")
STAMP_2011 = ("Purchased By : Mr John Example. Licensed to Example Services Pty Ltd on 16 February 2011. 1  user personal "
              "user licence only. Storage, distribution or use on network prohibited (10000002).")
EXPIRED = "This document has expired. To access the current docum"


def test_whole_stamp_lines_and_the_expired_notice_are_recognised():
    assert L.is_stamp_line(STAMP_2013) and L.is_stamp_line(STAMP_2011) and L.is_stamp_line("   " + EXPIRED)
    assert L.is_stamp_line("Accessed by EXAMPLE ENGINEERS on 07 Jun 2017 (Document currency not guaranteed when printed)")
    assert L.is_stamp_line("Accessed by EXAMPLE ENGINEERS on 07 Jun 2017 [AVAILABLE SUPERSEDED]")
    assert not L.is_stamp_line("Accessed by EXAMPLE ENGINEERS on 07 Jun 2017 (Document currency not guaranteed when printed) 4.25")
    assert not L.is_stamp_line("The installation shall be licensed to the relevant authority on request.")
    assert not L.is_stamp_line("1.8.11A Chimney liner")
    assert L.is_stamp_line("Licensee: jane example")
    # a stamp glued to real text is not dropped as a whole line (the margin-stamp rule splits it off instead)
    assert not L.is_stamp_line(STAMP_2011 + " 5.2.8 Gas meters shall be installed")


def test_stamps_in_other_date_forms_or_glued_to_the_text_are_cut_out_and_nothing_else_is():
    # the published library on 2026-12-02: "on 27-Jun-2018" was not recognised, a stamp glued to a clause stayed in,
    # and the copy's authorised user was published with an e-mail address
    glued = ("Licensed to EXAMPLE ENGINEERS on 27-Jun-2018. 1 user personal license only. Copying, copy/pasting, "
             "storage & distribution or use on network prohibited. Get permission to copy from or network this "
             "publication www.example.com/licensing 5.2.8 Gas meters shall be installed")
    assert L.scrub(glued) == "5.2.8 Gas meters shall be installed"
    assert L.is_stamp_line(glued.rsplit(" 5.2.8", 1)[0]) and not L.is_stamp_line(glued)
    ocr = ("Licensed to EXAMPLE ENGINEERS on 18-Aug-2Q17.1 user personal license only. Copying, copy/pasting, storage "
           "& distribution or use on network prohibited.")
    assert L.scrub("A1 EXAMPLE 1\n" + ocr + "\nProblem") == "A1 EXAMPLE 1\nProblem"
    net = ("Licensed to Mr John Example on 24 January 2018. 3 concurrent user network licenses. Copying of 50% only "
           "for internal use documents permitted. (10000003).Get permission to copy from this publication "
           "www.example.com/licensing Australian Standard")
    assert L.scrub(net) == "Australian Standard"
    user = ("Copyrighted material distributed by SAI Global and licensed to EXAMPLE ENGINEERS on 03-Feb-2020. "
            "Reproduction, distribution, storage or use on a network is prohibited. Authorised user: Jane Example "
            "(jane.example@uni.example.edu.au).")
    assert L.scrub("Table 6.9.3\n" + user + "\nMinimum clearances, mm") == "Table 6.9.3\nMinimum clearances, mm"
    assert L.scrub("Reproduction, distribution, storage or use on a network is prohibited. "
                   "Authorised user: z0000000@ad.example.edu.au.\nNext") == "Next"
    # ordinary text is left exactly as it was, also text about licences and a manufacturer's e-mail address
    for keep in ("The installation shall be licensed to the relevant authority on request.",
                 "Contact sales@example.com.au for the licence.", "  | 5.2 | indented row |",
                 "Licensed to operate since 2001.", "line one\n\nline two\n"):
        assert L.scrub(keep) == keep


def test_the_summary_keeps_kind_date_and_pages_but_never_the_licensee():
    s = L.summary([STAMP_2013, "text", STAMP_2013 + "\n" + EXPIRED, EXPIRED])
    assert s["stamp_pages"] == 2 and s["expired_notice_pages"] == 2 and s["date"] == "7 August 2013" and s["kind"] == "personal"
    line = L.note(s)
    assert "jane" not in line.lower() and "licensee withheld" in line and "expired" in line
    assert L.summary(["plain page"]) is None and L.note(None) == ""


def _pdf(tmp_path):
    doc = pymupdf.open()
    pg = doc.new_page()                                                # 595 x 842
    pg.draw_rect(pg.rect, color=None, fill=(0, 0.69, 0), overlay=False)  # the vendor's full-page panel, under the text
    pg.insert_text((72, 100), "1.1 SCOPE", fontsize=11)
    pg.insert_text((72, 120), "This Standard sets out requirements for gas installations.", fontsize=10)
    pg.insert_text((2, 400), EXPIRED, fontsize=18)
    pg.insert_text((45, 600), "Licensee:", fontsize=9)                  # the cover prints label and name apart
    pg.insert_text((110, 600), "jane example", fontsize=9)
    pg.insert_text((10, 800), STAMP_2013, fontsize=4, rotate=90)       # upright along the left edge
    path = str(tmp_path / "marked.pdf")
    doc.save(path)
    return path


def test_extraction_drops_the_stamp_and_notice_and_a_full_page_panel_is_not_a_box(tmp_path):
    pages, _meta = P.extract_pdf(_pdf(tmp_path))
    rows = [it for it in pages[0].items if isinstance(it, P.Row)]
    text = " ".join(r.text for r in rows)
    assert "Licensed to" not in text and "jane" not in text and "expired" not in text
    assert "1.1 SCOPE" in text and all(r.box is None for r in rows)
    entries = S.normalize_toc([[1, "1.1 SCOPE", 1]])
    assert S.match_headings(pages, entries) == []                      # the heading is found again


def test_a_line_drawn_across_neighbouring_cells_of_a_row_belongs_to_the_table():
    """AS/NZS 5601.1 Table G3: "0.63 1.41 2.5 3.9 5.6" is one text line across five cells; it was written again below
    the table (pages 217-220, 2026-11-29)."""
    t = P.Table(1, (0, 0, 500, 500), [["Pressure", "0.2", "0.3", "0.4", "0.5", "0.6"],
                                      ["1.25", "0.63", "1.41", "2.5", "3.9", "5.6"]])
    assert t.contains_line("0.63 1.41 2.5 3.9 5.6", [P.Span("0.63 1.41 2.5 3.9 5.6", False, False, 9)])
    assert t.contains_line("1.25 0.63 1.41", [P.Span("1.25 0.63 1.41", False, False, 9)])
    assert not t.contains_line("0.63 2.5 3.9", [P.Span("0.63 2.5 3.9", False, False, 9)])          # not neighbours
    assert not t.contains_line("0.63 1.41 2.5 9.9", [P.Span("0.63 1.41 2.5 9.9", False, False, 9)])  # 9.9 is not a cell
