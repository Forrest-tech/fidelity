# Files that are not "Meets threshold": causes and solutions (2026-12-01)

Source: the production system (version 1.0.35) with three rooms read in full: Australian Standards, n2_Technical,
Code (1,365 published, 111 below threshold, 460 cannot be processed, 467 skipped). Everything below was measured on the
records of those rooms (read-only) and on the real files, downloaded through the read-only connection; the numbers are
from this one investigation, not estimates. Scores are out of 10.

## Iteration 3: everything that can be distilled is distilled and published (owner, 2026-12-01)

Decided by the owner: drawings and pictures are published (in `_Drawings and pictures`, 1.0.42); `.xls`, `.csv`, `.eml`,
`.msg` and the "Chapter N" headings are fixed (1.0.41). What is still left out although it can be distilled, and what
each needs. Tested here means measured on the real files of the n2_Technical room.

| Group (files) | What can be distilled | How | Tested | Score |
|---|---|---|---|---|
| PDF scans under 80 % agreement (91) | all of it: the published reading is 98 % right on pages the figure put under 80 | read at 2800 px; the noise-free agreement; **publish what is still under 80 %** with `reading: low` and a notice at the top, instead of holding it (this replaces "under 80 % waits for a person") | yes: resolution 0.52 to 0.85 on an A3 sheet; metric on ground truth | 8.5 |
| Multi-page documents taken for drawings (about 25) | all of it | the "large format" test: long side from 1500 pt, the median of the vector counts, never over 800 characters a page | 5 files: all are documents (A3 spreads, tabloid) | 9 |
| PDFs with an unreadable text layer (1 seen) | all of it, by OCR | a page of control characters counts as having no text; half of the sample like that: read as a scan | yes: AS 1289.5.2.1, 8 of 13 pages | 9 |
| Revit families and projects (155 `.rfa`, 2 `.rvt`) | their metadata only: family or project name, OmniClass category, Revit version, date saved, folder it came from (the geometry is not text) | `olefile` (BSD) reads the `PartAtom` and `BasicFileInfo` streams into a short note; the picture inside (`RevitPreview`) is not read | yes: both streams read on 3 real files | 7 (small value, small cost) |
| AutoCAD drawings (269 `.dwg`, 3 `.bak` that are DWG backups) | the text and dimensions of each sheet, like the PDF sheets (the DXF route exists) | convert DWG to DXF first. Debian 12 has no package; LibreDWG (GPL, a separate program) has to be built from its source in the image, or the ODA File Converter (free of charge, not open source, rule 10) used. **Not tested**: building it in a test container was refused by the sandbox, so I stopped; this needs the owner's decision | no | 6 until tested |
| Recordings (9 `.mp4`, about 300 MB each) | the speech, as text with timestamps | Whisper (MIT) in the container on the CPU; the model (about 0.5 GB) is downloaded once; the lengths and the time per hour of speech are not measured | no | 7 |
| Installer files of a CD (10) | nothing: no knowledge in them | **not distilled**: listed in the note of their folder | | 9 |
| DRM PDFs (16) and a zero-byte PDF (1) | nothing: DRM is never broken (rule 7); the file is empty | **not distilled**: one note each, "ask for a copy without DRM" / "replace the file" | | 9 |

At the end every source file is a distilled Markdown file (in the library or in `_Drawings and pictures`) or a note in
`_Not distilled` that says why. What remains **not distilled** is about 30 files of 1,616 in the n2_Technical room (DRM,
one empty file, installers) plus whatever the owner decides about DWG and recordings.

### Order

1. Merge 1.0.41 (readers, headings) and 1.0.42 (drawings and pictures), update production. **Both are waiting for the
   macOS check of GitHub, which queues for 15 minutes or more.**
2. One PR in `triage_pdf` and the scan reading: the drawing test, the unreadable text layer, 2800 px, the agreement
   metric, publish under 80 % with the notice. Regression on the five files above, AS 5601, NCC.
3. `_Not distilled` notes and the source PDF path in `cite_as`, the skill's Source line and the cross-references.
4. Revit metadata. Then recordings, and DWG when the owner has decided on the converter.

## Iteration 2 (owner's two principles, 2026-12-01)

1. **Nothing distillable is left out.** Every source file ends in exactly one of two places: a distilled Markdown file in
   the library, or a "not distilled" note that says why. Nothing is only counted as a problem and forgotten.
2. **Citations name the source PDF, not the Markdown file.** The user opens the source to check; the path to give is the
   PDF's (`NCC 2025 Volume One.pdf`), never one that ends in `.md`.

### New finding: the reading size is a root cause for large pages

`ocr.MAX_SIDE = 1400` shrinks every page to 1400 px on its long side. For an A4 page that is about 120 dpi; for an A3
landscape product sheet (1192 x 842 pt) about 85 dpi, too small for the small print. Tested on the real files that are
still under 80 % (RapidOCR and Tesseract agreement):

| page | 1400 px | 2000 px | 2800 px |
|---|---|---|---|
| Jemena Enclosure (A3 sheet) | 0.52 | 0.77 | **0.85** |
| Aglass Grease Arrestors, page 2 (A4) | 0.70 | 0.94 | **0.93** |
| Aglass Grease Arrestors, page 1 (A4) | 0.33 | 0.41 | **0.51** |
| AS 3500 gutter selection box | 0.28 | 0.50 | 0.32 |

On 12 A4 pages with ground truth (AS/NZS 5601.1) a larger size loses nothing: the published reading's word precision
is 99.6 / 99.6 / 99.4 % and recall 98.4 / 98.4 / 98.3 % at 1400 / 2000 / 2800 px; RapidOCR takes 0.5 / 0.7 / 0.9 s a
page. The 1400 cap came from a 4 GB machine; this one has 27 GB. **Solution (score 8.5):** read at 2800 px on the long
side. It costs about 0.4 s a page more for RapidOCR (Tesseract too); the cache key names the size, so the 91
below-threshold scans are read again by "Rerun problem files" and nothing that was accepted is read again.

### Who goes where

| Group | Today | Iteration 2 | Score |
|---|---|---|---|
| Text, scans, Office, e-mail that read well | published | unchanged | — |
| Scans under 80 % | "below", waiting | read at 2800 px, scored by the new metric (section 2); what is still under 80 % is distilled and **published** with a front-matter flag `reading: low` and a line at the top of the file saying so, not held back (rule 8: every file is published) | 8.5 |
| Drawings (one-page project sheets) and pictures | distilled, not published | distilled and published in a folder of their own, `_Drawings and pictures/<same path>.md`, with a notice "labels and dimensions of one project, not requirements"; the Grok skill reads that folder only when asked about a drawing. **This reverses the exception to rule 8 of 2026-12-01: the owner decides** | 8 (6 if kept unpublished, 4 if mixed in with the standards) |
| Multi-page documents taken for drawings (about 25) | grey | read as documents (section 5) | 9 |
| `.xls`, `.csv`, `.msg` with a null byte, `.log`, `.bak`, `.eml` | cannot be processed | read | 9 |
| Recordings (9 `.mp4`) | grey | transcribed with Whisper (MIT licence, runs in the container on the CPU), published as text with the timestamps; length of the 9 videos is not known yet, so this goes last | 7 |
| CAD and BIM (269 `.dwg`, 153 `.rfa`, 2 `.rvt`) | cannot be processed | **not distilled**: note per folder (see below). `.dwg` could be converted to `.dxf` (LibreDWG, GPL, a separate program) and read by the existing DXF route, but the same projects' PDF sheets are already distilled; not worth a new component. Not tested | 8 |
| Programs and installers (10) | grey | **not distilled**: listed in the note of their folder | 9 |
| DRM PDFs (16), damaged (1) | cannot be processed | **not distilled**: one note each | 9 |

### The "not distilled" notes

For a file that cannot be distilled the output holds a small Markdown note at the same path, in
`_Not distilled/<same path>.md`, so a search by the document's name still finds it and the AI can say "this document
exists but is not readable here". It has the front matter `status: not_distilled`, `reason` (a code), the source path,
size and pages, and in the text: what it is, why it was not read in one plain sentence, and what to do (for DRM: "ask
the publisher for a copy without DRM"; for a damaged file: "the file in the input folder is empty; replace it"; for
CAD: "product model of the manufacturer; the drawing sheets of this project are in `_Drawings and pictures`"). Files of
one family in one folder (CAD, programs) get **one** note per folder with a table, not one note each (424 CAD files
would otherwise be 424 notes). Score 9. The alternatives: one list per room outside the library (6: nobody searches
it), or no note (3: the gap is invisible). This is the one place where the library has files that are not distilled
text, which CLAUDE.md rule "no helper files in the output" has to allow explicitly.

### Citing the source PDF

Where the Markdown names its source today (`run.py`, `office.py`, `scan.py`, `drawing.py`):

* front matter already has `source_filename` and `source_relative_path` (for example `2025/NCC 2025 Volume One.pdf`):
  the PDF's path below the library folder, without `.md`. Correct.
* `cite_as` does not use it: it reads "NCC 2025 Volume One, <clause ID>, p.<N> …". **Change:** `cite_as:
  "<source_relative_path>, <clause ID>, p.<N>"` (and the same for scans and Office files).
* the Grok skill (`adapters/template.md.j2`, the six-line answer block) says `Source: <file path>, <clause>, <page>`:
  the AI fills in the path of the `.md` it opened. **Change:** `Source: <source_relative_path from the file's front
  matter — the PDF the user can find and open>, <clause>, p.<N>` and "never write a name ending in .md in an answer or
  in the chat log"; the chat log lists the same source paths.
* the "Cross-references" at the end of a file name other **Markdown** files (so the AI can open them); they stay, but
  carry the source path and page in words: `- 5.4.3 → <source_relative_path>, p.<N>` (the AI derives the file from the
  path: it is the same name plus `.md`, or the folder of the split document). This is what keeps `.md` out of what the
  user reads. Score 9.
* split documents (over 3 MB): every chapter file has the same `source_relative_path`, the PDF of the whole document;
  the page in the unit marker is the page of that PDF. Already so.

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
