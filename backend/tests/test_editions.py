# -*- coding: utf-8 -*-
"""Standards by edition (requirements v2, D-1 to D-5). The names are the real ones from the AS 3500 source folder."""
from app.distill import accept as AC
from app.distill import editions as E


def _id(rel, text=""):
    e = E.identify(rel, text)
    return e["designation"], e["amendment"], e["consolidated"], e["basis"]


def test_identity_comes_from_the_name_in_all_the_ways_people_write_it():
    assert _id("/1990/AS3500.1 - 1990.pdf")[0] == "AS 3500.1:1990"
    assert _id("/1990/AS 3500.3-1990 National Plumbing and Drainage code.pdf")[0] == "AS 3500.3:1990"
    assert _id("/2021/AS NZS 3500.1-2021.pdf")[0] == "AS/NZS 3500.1:2021"
    assert _id("/2021/AS-NZS_3500.0-2021 Printed Converted to Searchable.pdf")[0] == "AS/NZS 3500.0:2021"
    assert _id("/2018/3500.1-2018  Plumbing and drainage - Water services-已解锁.pdf")[0] == "AS 3500.1:2018"
    assert _id("/2018/3500.2-2018_V3  Plumbing and drainage - Sanitary plumbing and drainage.pdf")[0] == "AS 3500.2:2018"


def test_a_name_without_a_year_takes_the_folder_year_and_the_document_beats_both():
    assert _id("/2003/AS 3500.1 Plumbing and drainage - Water services.pdf")[::3] == ("AS 3500.1:2003", "folder")
    # filed under 2018, but its own title page says it is the 2003 edition
    text = "Australian/New Zealand Standard\nPlumbing and drainage\nPart 0: Glossary of terms\nAS/NZS 3500.0:2003\n"
    assert _id("/2018/AS 3500.0 Plumbing and drainage - Glossary of terms.pdf", text)[::3] == ("AS/NZS 3500.0:2003", "document")


def test_amendments_and_consolidated_texts_are_told_apart_from_the_edition():
    d, amd, cons, _ = _id("/2003/AS NZS 3500.1-2003 Amdt 1-2005 Plumbing and drainage - Water services.pdf",
                          "Amendment No. 1 (2005) to AS/NZS 3500.1:2003 Plumbing and drainage")
    assert (d, amd, cons) == ("AS/NZS 3500.1:2003", 1, False)
    assert _id("/2003/AS 3500.2-2003 Plumbing and Drainage - Sanitary Plumbing and Drainage Amended.pdf")[2] is True
    assert _id("/2018/3500.4-2018  Plumbing and drainage - Heated water services (Amendment 1 included).pdf")[2] is True


def test_a_file_that_names_no_standard_has_no_edition():
    assert E.identify("/notes/site visit.pdf")["designation"] == ""
    (r,) = E.registry([{"rel": "/notes/site visit.pdf", "edition": E.identify("/notes/site visit.pdf")}])
    assert r["edition"]["status"] == "" and r["edition"]["copy_of"] is None


def _rows(*specs):
    rows = []
    for rel, outcome, acc, confirmed in specs:
        rows.append({"rel": rel, "outcome": outcome, "accuracy": acc, "confirmed": confirmed,
                     "edition": E.identify(rel)})
    return {r["rel"]: r for r in E.registry(rows)}


def test_the_best_copy_of_an_edition_is_published_and_the_others_point_to_it():
    rows = _rows(("/2021/AS-NZS_3500.4-2021 Printed.pdf", "result", 84.7, 0),
                 ("/2021/AS-NZS_3500.4-2021 Printed Converted to Searchable.pdf", "result", 99.6, 1),
                 ("/2018/3500.2-2018_V3  Sanitary.pdf", "unprocessable", None, 0),
                 ("/2018/3500.2-2018_V3  Sanitary-已解锁.pdf", "result", 99.9, 1))
    best = "/2021/AS-NZS_3500.4-2021 Printed Converted to Searchable.pdf"
    assert rows[best]["edition"]["copy_of"] is None and rows[best]["edition"]["copies"] == 2
    assert rows["/2021/AS-NZS_3500.4-2021 Printed.pdf"]["edition"]["copy_of"] == best
    assert rows["/2018/3500.2-2018_V3  Sanitary.pdf"]["edition"]["copy_of"] == "/2018/3500.2-2018_V3  Sanitary-已解锁.pdf"


def test_older_editions_are_superseded_by_the_latest_one_in_the_library():
    rows = _rows(("/2015/AS 3500.1-2015.pdf", "result", 99.9, 1),
                 ("/2021/AS NZS 3500.1-2021.pdf", "result", 99.9, 1),
                 ("/2003/AS NZS 3500.1-2003 Amdt 2-2010 Water services.pdf", "result", 99.9, 1),
                 ("/2015/AS 3500.2-2015.pdf", "result", 99.9, 1))
    assert rows["/2021/AS NZS 3500.1-2021.pdf"]["edition"]["status"] == "current"
    e = rows["/2015/AS 3500.1-2015.pdf"]["edition"]
    assert (e["status"], e["superseded_by"]) == ("superseded", "AS/NZS 3500.1:2021")
    assert e["designation"] == "AS/NZS 3500.1:2015"           # the joint prefix the 2003 amendment's name shows
    assert rows["/2003/AS NZS 3500.1-2003 Amdt 2-2010 Water services.pdf"]["edition"]["status"] == "superseded"
    assert rows["/2015/AS 3500.2-2015.pdf"]["edition"]["status"] == "current"   # nothing newer of Part 2 here


FM = '---\ndocument: "AS 3500.1-2015"\nedition_status: published\naudit_status: auto_verified\n---\n\n# Scope\n'


def test_a_superseded_edition_is_stamped_and_says_so_at_the_top():
    rows = _rows(("/2015/AS 3500.1-2015.pdf", "result", 99.9, 1), ("/2021/AS NZS 3500.1-2021.pdf", "result", 99.9, 1))
    ed = rows["/2015/AS 3500.1-2015.pdf"]["edition"]
    out = AC.accept_markdown(FM, "a", "t", 99.9, False, ed)
    assert 'edition: "AS 3500.1:2015"' in out and "edition_status: superseded" in out
    assert 'superseded_by: "AS/NZS 3500.1:2021"' in out and out.count("edition_status:") == 1
    assert "Superseded edition." in out and out.endswith("# Scope\n")
    again = AC.accept_markdown(out, "a", "t", 99.9, False, ed)
    assert again == out                                       # stamping twice changes nothing
    now_current = dict(ed, status="current", superseded_by="")
    cur = AC.accept_markdown(out, "a", "t", 99.9, False, now_current)
    assert "Superseded edition." not in cur and "superseded_by" not in cur and "edition_status: published" in cur


def test_without_an_edition_the_front_matter_is_left_as_it_was():
    assert AC.accept_markdown(FM, "a", "t", 99.9, False, None) == AC.accept_markdown(FM, "a", "t", 99.9, False)


GATE_HELD = ('---\ndocument: "AS 3500.3-1990"\nstd_id: "AS 3500.3- National Plumbing and Drainage code"\nstd_year: "1990"\n'
             'audit_status: pending_review\nverified: "FAIL — not trusted"\n---\n\nBody\n')


def test_a_file_the_gate_held_but_a_person_accepted_no_longer_says_fail():
    ed = {"designation": "AS 3500.3:1990", "prefix": "AS", "number": "3500.3", "year": "1990", "amendment": None,
          "status": "current", "superseded_by": ""}
    out = AC.accept_markdown(GATE_HELD, "wang", "2026-11-22", 99.9, False, ed)
    assert "audit_status: human_accepted" in out and "FAIL" not in out
    assert "met the room's threshold" in out and "99.9% accuracy" in out
    assert 'std_id: "AS 3500.3"' in out and out.count("std_id:") == 1 and out.count("std_year:") == 1
    # a file the gate passed keeps its status
    passed = GATE_HELD.replace("pending_review", "auto_verified").replace('"FAIL — not trusted"', '"PASS"')
    assert "audit_status: auto_verified" in AC.accept_markdown(passed, "wang", "t", 99.9, False, ed)


from app.distill import references as RF  # noqa: E402

TABLE = ("No.\nDate\nTitle\nVolume One\nVolume Two\nHousing Provisions\nVolume Three\n"
         "AS/NZS 3500 Part \n0\n2021\nPlumbing and drainage — Glossary of terms\nA1G4\nA1G4\nN/A\nA1G4\n"
         "Referenced documents\nNCC 2025 Volume Three - Plumbing Code of Australia\nPage 208 \n"
         "AS/NZS 3500 Part \n1\n2018 \nPlumbing and drainage — Water services\nN/A\nN/A\nN/A\nB5D6\n"
         "AS/NZS 3500 Part \n1\n2025\nPlumbing and drainage — Water services\nN/A\nN/A\nN/A\nB1D3, B1D5, \nB1D6, B3D3\n"
         "AS 3600\n2018\nConcrete structures (incorporating amendment 1)\nB1D4\nN/A\nN/A\nN/A\n")


def test_the_codes_referenced_documents_table_is_read_row_by_row():
    rows = {r["designation"]: r for r in RF.parse_table(TABLE)}
    assert set(rows) == {"AS/NZS 3500.0:2021", "AS/NZS 3500.1:2018", "AS/NZS 3500.1:2025", "AS 3600:2018"}
    assert rows["AS/NZS 3500.1:2018"]["clauses"] == ["B5D6"]
    assert rows["AS/NZS 3500.1:2025"]["clauses"] == ["B1D3", "B1D5", "B1D6", "B3D3"]
    assert rows["AS/NZS 3500.1:2025"]["title"] == "Plumbing and drainage — Water services"


def test_the_shipped_ncc_2025_table_calls_up_the_2025_plumbing_editions():
    by = RF.by_number(RF.load())
    assert {r["year"] for r in by["3500.1"]} == {"2018", "2025"}
    assert any(r["year"] == "2025" for r in by["3500.4"])


def test_editions_say_what_the_code_calls_up_and_what_is_missing():
    code = RF.by_number({"rows": RF.parse_table(TABLE)})
    rows = {r["rel"]: r for r in E.registry([{"rel": rel, "outcome": "result", "accuracy": 99.9, "confirmed": 1,
                                              "edition": E.identify(rel)} for rel in
                                             ("/2018/3500.1-2018 Water services.pdf", "/2021/AS NZS 3500.1-2021.pdf")], code)}
    e18, e21 = rows["/2018/3500.1-2018 Water services.pdf"]["edition"], rows["/2021/AS NZS 3500.1-2021.pdf"]["edition"]
    assert e18["called_up_by"] == "B5D6" and e18["status"] == "superseded" and e18["newer_edition"] == ""
    assert e21["called_up_by"] == "" and e21["newer_edition"] == "AS/NZS 3500.1:2025"
    assert "still calls up this edition for B5D6" in E.banner(e18)
    lines = "\n".join(E.stamp_lines(e21))
    assert 'newer_edition: "AS/NZS 3500.1:2025 (called up by NCC 2025; not held in this library)"' in lines
    assert [m["designation"] for m in E.missing_editions(list(rows.values()), code)] == ["AS/NZS 3500.1:2025"]


# ------------------------------------------------------------------ 2026-11-28: amendments merged into a text
def _choose(specs):
    rows = [{"rel": r, "outcome": "result", "accuracy": a, "confirmed": c, "edition": E.identify(r, t)} for r, a, c, t in specs]
    return {r["rel"]: r["edition"] for r in E.registry(rows)}


def test_the_text_with_the_most_amendments_is_published_even_if_an_older_one_was_first():
    """The owner's room: '5601.1-2013(+A2)' was published, so the newer '(+A4-2020)' was skipped as the same edition."""
    preface = "x" * 900 + " incorporates Amendment No. 1 (2015) and Amendment No. 2 (2016) to AS/NZS 5601.1:2013"
    e = _choose([("/5601.1-2013(+A2)-已解锁.pdf", 98.2, 1, "AS/NZS 5601.1:2013 Gas installations " + preface),
                 ("/AS 5601.1-2013(+A2).pdf", 78.4, 0, "AS/NZS 5601.1:2013"),
                 ("/AS NZS 5601.1-2013(+A4-2020).pdf", 98.5, 0, "AS/NZS 5601.1:2013 Gas installations " + preface),
                 ("/AS 5601.1-13_Amet 1-15.pdf", 100, 0, "Amendment No. 1 (2015) to AS/NZS 5601.1:2013 Gas installations"),
                 ("/AS-NZS_5601.1-2022 Printed.pdf", 97.0, 0, "AS/NZS 5601.1:2022 Gas installations")])
    a4 = "/AS NZS 5601.1-2013(+A4-2020).pdf"
    assert e[a4]["level"] == 4 and e[a4]["copy_of"] is None and e[a4]["amendment"] is None
    assert e["/5601.1-2013(+A2)-已解锁.pdf"]["copy_of"] == a4
    assert e["/5601.1-2013(+A2)-已解锁.pdf"]["cover_reason"] == "older_consolidation"
    assert e["/AS 5601.1-13_Amet 1-15.pdf"]["cover_reason"] == "amendment_included"
    assert e["/AS-NZS_5601.1-2022 Printed.pdf"]["copy_of"] is None              # another edition: its own


def test_a_consolidated_text_is_not_taken_for_the_amendment_its_preface_names():
    e = E.identify("/5601.2-2013(+A3).pdf", "AS/NZS 5601.2:2013 LP Gas " + "y" * 900 + " Amendment No. 2 (2017) to AS/NZS 5601.2:2013")
    assert (e["amendment"], e["level"], e["consolidated"]) == (None, 3, True)
    # a full edition naming an amendment far into its preface is no amendment either
    e = E.identify("/AS 5601.2-2013.pdf", "AS/NZS 5601.2:2013 LP Gas " + "y" * 900 + " Amendment No. 2 (2017) to AS/NZS 5601.2:2013")
    assert e["amendment"] is None and e["level"] == 0


def test_an_amendment_newer_than_every_consolidated_text_is_published_on_its_own():
    e = _choose([("/5601.2-2013(+A1).pdf", 99.0, 0, "AS/NZS 5601.2:2013"),
                 ("/AS 5601.2-2013_Amdt 2-2017.pdf", 100, 0, "Amendment No. 2 (2017) to AS/NZS 5601.2:2013"),
                 ("/AS 5601.2-2013_Amdt 2-2017 copy.pdf", 99, 0, "Amendment No. 2 (2017) to AS/NZS 5601.2:2013")])
    assert e["/AS 5601.2-2013_Amdt 2-2017.pdf"]["copy_of"] is None
    assert e["/AS 5601.2-2013_Amdt 2-2017 copy.pdf"]["cover_reason"] == "copy"
    assert e["/5601.2-2013(+A1).pdf"]["copy_of"] is None


def test_plus_a_markers_in_the_ways_names_write_them():
    lv = lambda n: E.identify(n)["level"]                                      # noqa: E731
    assert (lv("/AS 5601.1-2013(+A2).pdf"), lv("/AS NZS 5601.1-2013(+A4-2020).pdf"), lv("/AS 1596-2014(+A1).pdf"),
            lv("/AS 3500.4-2018 (Amendment 1 included).pdf"), lv("/AS 3500.2 Amended.pdf"), lv("/AS 3500.1-2021.pdf")) \
        == (2, 4, 1, 1, 1, 0)
