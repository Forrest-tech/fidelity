# Files that are not "Meets threshold": causes and solutions (2026-12-01)

Source: the production system (version 1.0.35) with three rooms read in full: Australian Standards, n2_Technical,
Code (1,365 published, 111 below threshold, 460 cannot be processed, 467 skipped). Everything below was measured on the
records of those rooms (read-only) and on the real files, downloaded through the read-only connection; the numbers are
from this one investigation, not estimates. Scores are out of 10.

## Summary

| Group | Files | Root cause | Solution | Score |
|---|---|---|---|---|
| Below: text PDFs | 20 | 17 datasheets and slides: export-tool bookmarks counted as missing headings (text and numbers at 100 %) | already in main (1.0.38): verified 7 of 7 at 100 % | 9.5 |
| | | 1 manual: outline says `11. Title`, the page prints `Chapter 11 Title` | match a leading "Chapter / Section / Part" label | 8.5 |
| | | 1 standard (AS 1289.5.2.1): the text layer is control characters on 8 of 13 pages | treat a garbled text layer as a scan and read it by OCR | 9 |
| Below: scans | 91 (84 PDFs, 3 images, 4 Excel files counted below) | the agreement figure is inflated by noise only Tesseract produces (dot leaders, the licence watermark, stray punctuation) and is divided by the larger of the two word counts | score the share of the published reading's words that the second engine confirms, noise left out | 8.5 |
| Below: Excel | 4 | the check's own reader of the file is wrong (self-closing cells shift the cells; floats read as 1.0309999999999999) | fix the reader | 9.5 |
| Cannot be processed: CAD / BIM | 424 (.dwg 269, .rfa 153, .rvt 2) | manufacturers' CAD and Revit families: not documents | grey "not for the library" like programs and recordings | 9 |
| Cannot be processed: old Excel, CSV | 11 | `.xls` and `.csv` have no reader | `xlrd` (BSD) and the standard `csv` module | 9 |
| Cannot be processed: DRM | 16 | vendor DRM (FileOpen, Vitrium): never broken (rule 7) | none: ask for DRM-free copies | — |
| Skipped: drawings | 363 | 317 are one-page project drawings (correct). About 25 are multi-page documents taken for drawings: the test "large format" starts at 1000 pt, which is smaller than A3 | large format = A2 and up, and a text-rich page is never a drawing | 9 |
| Skipped: pictures, archives, programs, recordings | 104 (71 + 14 + 10 + 9) | by design (rule 8) | none | — |

## 1. Below threshold: text PDFs (20)

Production scored them 77.8 to 87.3 %, all with `text` 1.0 and `numbers` 1.0: the content was right, the heading check
failed (`headings` 0.0).

* **Export-tool bookmarks (17).** The Enware sheets carry bookmarks "SALES PAGE 1", "Drawing View13"; the slides
  "Slide 1"; Conex "CB_B-PressWater_SL". They are no text of the document. Main already has the fix (1.0.38, a bookmark
  whose title is not printed on its page is not expected): re-run with main code, 7 of 7 sample files scored 100 %
  (Enware ATMS700PRV and ATMS750, Conex, IBEX, ZIP, SPS catalogue, AS CA S008 which was 84.5). **Action: update
  production to the current main and run these again.**
* **Rheem Hot Water Manual (374 pages, 83.3 % on main).** Outline: `11. Rheem Solar Water Heaters - Commercial`; the
  page prints `Chapter 11` and the title wrapped over three lines. The title words are all there, the matcher wants the
  row to start with the outline text. **Solution:** in `structure.match_headings`, when the outline title does not start
  with a label word, compare the row after dropping a leading `chapter|section|part|appendix` (keyed, before the number);
  never for the run-in split path. Expected: 5 of 6 unmatched headings found. Score 8.5 (the match logic is
  delicate: it needs the AS 3500, AS 5601 and NCC files as regression).
* **AS 1289.5.2.1-2017 (87.3 %).** The text layer of 8 of 13 pages is `\x00\x01\x02…`: a font without a Unicode map.
  Distilling it keeps "formula not readable" markers, the text check shows 0.7466, and the verification engine is blind
  on those pages. Not a checker problem: the source's text is unreadable. **Solution:** in `triage_pdf`, a page whose
  text is mostly control characters or has under a third letters counts as having no text; when half of the sample is
  like that the class is `scan` (reason "text layer unreadable"), so it is read by OCR like any scan. Score 9.

## 2. Below threshold: scans (84 at 50 to 80 %, 3,394 pages)

The agreement is `same words / max(words of A, words of B)`, and Tesseract reads about 10 % more "words" than
RapidOCR (31,025 against 34,338 on AS/NZS 3835.2): dot leaders of contents pages, the licence watermark
("TECHNOLOGY INFORMATION CSIRO by Accessed"), table rules, `|`. Of the differences on that file only 384 are letters and
135 words; 537 involve a digit (among them the date in the watermark). The published text is RapidOCR's, and it drops
the noise.

**Ground truth.** The 39 benchmark pages of AS/NZS 5601.1 (text layer known, rendered to images):

| | published reading, true word precision | old agreement | new metric |
|---|---|---|---|
| mean | 99.2 % | 81.3 % | 89.1 % |
| mean gap to the true figure per page | | 17.9 points | 10.0 points |
| correlation with the true figure | | 0.655 | 0.783 |
| the 13 pages the old figure put under 80 % | **98.1 % right** | | 8 of 13 reach 80 |

**New metric.** The share of the published reading's words that the second engine confirms, after leaving out tokens
with no letter or digit and the lines that are licence stamps. On the 84 below-threshold scans: **52 reach 80 %**
(2,464 of 3,394 pages), 20 are at 70 to 80, 12 under 70. Those 12 are one-page forms, product sheets and photographs,
and 55 pages of AS 4000 (contract conditions), the real residue. In all 32 stay under 80. Published scans move 87.5 to 91.8 %, so the
floor of 80 stays meaningful. **Solution** score 8.5: a clear improvement and validated on one standard; it is a
calibration, not a proof for every scan, so the page keeps the name "agreement" and the floor stays at 80 %. For the
residue the next step is Tesseract re-reading the disputed lines only (`arbiter.py`, measured before), which I do not
recommend yet: no measurement shows it is needed.

## 3. Below threshold: Excel (4)

`Gas Meter Correction Factors.xlsx` 74.6 %, `Sprinkler system Gap Analysis.xlsx` 75 %, two more. The Markdown is right;
`formats.raw_xlsx`, the second reader the check compares with, is wrong in two ways:

1. `<c\b([^>]*)>(.*?)</c>` takes a self-closing cell `<c r="B3" s="11"/>` as an opening tag and swallows the next cell
   (732 of the 760 cells of the Gap Analysis sheet are self-closing), so a shared-string cell is read as its index
   (1, 2, 25 … reported as "missing numbers").
2. Cached floats are written `1.0309999999999999` in the file; openpyxl gives the short form of the same number.

**Solution** score 9.5: read `<c … />` as empty, and normalise float text through `repr(float(x))` on both sides.

## 4. Cannot be processed (460)

* **CAD and BIM (424):** 269 `.dwg`, 153 `.rfa`, 2 `.rvt` from Rinnai, Cimberio, Itron and others. Product CAD files with no clauses
  and no prose; the same projects' PDFs are already "not for the library" drawings. Converting DWG needs LibreDWG
  (GPL) or the proprietary ODA converter for nothing the library can use. **Solution:** a reason `cad`, state
  "skipped" (grey), like programs and recordings. Score 9.
* **`.xls` (10) and `.csv` (1):** calculators and tables (stormwater sizing, gutter sizing, weather data). `xlrd` 2.x
  (BSD-3) reads `.xls`; the standard `csv` module reads `.csv`; both through the existing table writer. Score 9.
* **`.msg` (1, "embedded null byte"), `.eml` (1):** one e-mail each; the `.msg` reader fails on a null byte in a
  field: strip null bytes before decoding. Small.
* **PDF with DRM (16):** FileOpen and Vitrium. Never broken (rule 7). The files are listed as "DRM protected"; ask for
  copies without DRM.
* **Damaged (1):** a PDF of zero bytes in the source folder itself. **Work file missing (1):** `FileNotFoundError` for
  a file in a room work folder that was removed while it was read; a re-run reads it.

## 5. Skipped (467)

Grey by design (owner, 2026-12-01), except one group:

* **363 PDFs treated as drawings.** 317 are one page: project plans ("drawings & plans" 179, Rinnai Revit sheets 48,
  seismic details 59, gas arrangement drawings 36). Correct.
* **About 25 are multi-page documents.** Examples: AS 2252.2-2009 (29 pages, a Standard, 2,034 characters a page,
  median 0 vector elements), RDZ Reference Book (39), Thermann Commercial Technical Guide (23), Billi Commercial
  Brochure (23), Allpumps Pump Stations (9). Root cause, measured on these five: their pages are A3 landscape
  (1191 x 842 pt: two A4 pages side by side) or tabloid (792 x 1224), and `DRAWING_MIN_SIDE_PT = 1000` is described as
  "about A1" but 1000 pt is 353 mm, under A3 (1191 pt). With the average of vectors (one page with 8,458 elements lifts
  the average over 300) the test says "drawing". **Solution:** large format means the long side is at least 1500 pt
  (A2 is 1684; proposed, to be checked on the whole set before it ships) and the median of the sampled pages, not the average, has at least 300 vector elements; a document
  whose average text is over 800 characters a page is never a drawing. Score 9. To check on the real files: re-run the
  skipped drawings after the change (317 are one page: cheap).
* 71 pictures (OCR agreement under 50 %: 41 PDF, 20 JPG, 10 PNG), 14 archives (documents inside distilled), 9
  recordings, 10 programs (the Acrobat installer files inside a standard's CD folder): correct.

## What each fix gives (expected, after update and a re-run)

| | now | after |
|---|---|---|
| Below threshold | 111 | about 34: 32 scans (forms, product sheets, photographs, two-column contract text) and the 2 text files not yet verified |
| Cannot be processed | 460 | about 40: the 16 DRM files, 2 damaged or missing, a few e-mails |
| CAD/BIM | counted as problems (424) | grey, "not for the library" |
| Multi-page documents wrongly grey | about 25 | read and scored |

## Order I would do it in

1. Update production to the current main (the bookmark fix is already in): 17 of 20 text PDFs.
2. The scan agreement metric and the Excel reader (2 small, well-tested changes): 56 of 91 scans and the Excel files.
3. The drawing test and the garbled text layer (both in `triage_pdf`, one PR, regression on the 5 files above and the
   AS 5601 and NCC files).
4. `cad` reason, `.xls`, `.csv`, the `.msg` null byte.
5. The `Chapter N` heading label.

Each is a PATCH or MINOR release with the files of this document as tests.
