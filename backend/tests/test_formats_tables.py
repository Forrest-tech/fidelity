"""Old Excel, CSV, plain e-mail and the fixes to the Excel check and to .msg attachment names (Dropbox folders of
2026-12-01: 11 files could not be read, 4 Excel files failed only because the check's own reader was wrong)."""
import os
import shutil
import zipfile

import openpyxl
import pytest

from app.distill import formats as F
from app.distill import office as O

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _distill(tmp_path, path):
    out, cache = tmp_path / "out", tmp_path / "cache"
    out.mkdir(exist_ok=True)
    cache.mkdir(exist_ok=True)
    return O.distill_any(str(path), os.path.basename(path), str(out), "", str(cache), log=lambda *_: None)


def test_an_old_excel_file_is_read_with_its_numbers_and_dates(tmp_path):
    units = F.extract_xls(os.path.join(FIXTURES, "sizing.xls"))
    assert [u.src for u in units] == ['sheet "Sizing"', 'sheet "Notes"']
    t = units[0].text
    assert "| Downpipe A | 90 | 4.25 | 2026-01-05 |" in t and "12.0625" in t       # integers without ".0", dates as dates
    assert "AS/NZS 3500.3 clause 5.6" in units[1].text
    r = _distill(tmp_path, os.path.join(FIXTURES, "sizing.xls"))
    assert r["verdict"] == "PASS" and r["report"]["chars"]["recall"] >= 0.995


def test_a_csv_file_is_a_table_whatever_its_separator_and_encoding(tmp_path):
    p = tmp_path / "levels.csv"
    p.write_bytes("Zone;Pressure kPa;Note\nA;350;café usage\nB;500;\"two, parts\"\n".encode("cp1252", "replace"))
    u = F.extract_csv(str(p))
    assert len(u) == 1 and "| Zone | Pressure kPa | Note |" in u[0].text and "| B | 500 | two, parts |" in u[0].text
    assert _distill(tmp_path, p)["verdict"] == "PASS"
    big = tmp_path / "big.csv"
    big.write_text("a,b\n" + "\n".join(f"{i},{i * 2}" for i in range(2500)), encoding="utf-8")
    units = F.extract_csv(str(big))
    assert len(units) == 3 and units[0].src == "rows 1-1000" and units[2].text.count("\n") > 400      # cut in units of 1,000 rows
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    assert F.extract_csv(str(empty))[0].flags == ["empty"]


def test_a_plain_text_e_mail_is_read_with_its_attachment(tmp_path):
    from email.message import EmailMessage
    m = EmailMessage()
    m["Subject"], m["From"], m["To"], m["Date"] = "Condensate to stormwater", "a@example.com", "b@example.com", "Mon, 1 Dec 2025 10:00:00 +0000"
    m.set_content("The unit discharges 0.4 L/min to the stormwater pit.")
    m.add_attachment("Flow table\n| Unit | L/min |\n| A | 0.4 |\n", subtype="plain", filename="flows.txt")
    p = tmp_path / "enquiry.eml"
    p.write_bytes(bytes(m))
    texts = [u.text for u in F.extract_eml(str(p))]
    assert any("Condensate to stormwater" in t and "0.4 L/min" in t for t in texts) and any("Flow table" in t for t in texts)
    assert _distill(tmp_path, p)["verdict"] == "PASS"


def test_an_attachment_name_with_a_null_byte_no_longer_fails_the_e_mail():
    assert F._safe_name("report.pdf\x00") == "report.pdf"
    assert F._safe_name("a/b\\c\x01d.txt") == "a_b_cd.txt"
    assert F._safe_name(None) == "attachment" and F._safe_name("\x00") == "attachment" and len(F._safe_name("x" * 500)) == 120


def _xlsx_with_empty_cells(tmp_path):
    p = tmp_path / "gaps.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"], ws["K1"] = "Gap Analysis", "FPAA101H"
    ws["A3"], ws["K3"], ws["A5"], ws["K5"] = "1", "2", "25", "3"          # text numbers between empty, styled cells
    for c in "BCDEFGHIJ":
        ws[f"{c}3"].font = openpyxl.styles.Font(bold=True)               # styled empty cells are written as <c .../>
    ws["A7"] = 1.031
    wb.save(p)
    return p


def test_the_excel_check_reads_empty_cells_and_long_floats_like_the_table(tmp_path):
    p = _xlsx_with_empty_cells(tmp_path)
    with zipfile.ZipFile(p) as z:
        assert any(b"/>" in z.read(n) and b"<c r=\"B3\"" in z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/sheet"))
    raw = F.raw_xlsx(str(p))
    assert raw.split("\n").count("1") == 1 and "25" in raw.split("\n")        # indexes of shared strings are not numbers
    assert F.verify_units(F.extract_xlsx(str(p)), raw)["status"] == "PASS"
    q = tmp_path / "floats.xlsx"                                            # the cached value as Excel writes it
    with zipfile.ZipFile(p) as zin, zipfile.ZipFile(q, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("xl/worksheets/sheet"):
                data = data.replace(b"<v>1.031</v>", b"<v>1.0309999999999999</v>")
            zout.writestr(item, data)
    assert F.verify_units(F.extract_xlsx(str(q)), F.raw_xlsx(str(q)))["status"] == "PASS"


def test_these_file_types_are_supported():
    assert all(F.supported(f"x{e}") for e in (".xls", ".csv", ".eml", ".log", ".xlsx", ".msg"))
    assert not F.supported("x.dwg") and not F.supported("x.bak")
