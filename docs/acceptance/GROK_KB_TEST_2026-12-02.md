# Grok test of the knowledge base and the skill — 2026-12-02

Owner's request (2026-12-02): (1) check that the five rooms' results and the Markdown in
`/Library_Installation/Md_Library` agree in number; (2) ask about ten hard questions that need several files, judge
whether answers are complete, accurate (target 99 %) and fast, each with clause text and file path; fix what fails;
(3) test in Grok.

## 1. Counts: rooms against the library

Read from the production database (read-only, `derive_state` of `app/jobs/rooms.py`) and from a recursive Dropbox
listing of `/Library_Installation`, then compared path by path (case-insensitive, NFC).

| Room | Files | Published | Cannot be processed | Not for the library |
|---|---:|---:|---:|---:|
| Australian Standards | 751 | 725 | 15 (14 DRM, 1 unreadable) | 11 (9 programs, 1 video, 1 archive) |
| n2_Technical | 1,617 | 1,169 | 427 (269 .dwg, 153 .rfa, 2 .rvt, 3 .bak) | 21 (13 archives, 8 videos) |
| Code | 36 | 33 | 2 (DRM) | 1 (.fdf) |
| 2025 | 5 | 5 | 0 | 0 |
| NCC2022 | 8 | 8 | 0 | 0 |
| **Total** | **2,417** | **1,940** | **444** | **33** |

`Md_Library` holds 2,028 files: 1,940 Markdown files from the five rooms (1,507 documents in their source folders and
433 in `_Drawings and pictures/`), plus 87 web snapshots and one manifest in `n0_Web_Reference/` that come from no
room. **Every published file has its Markdown file and there is no Markdown file without a published file** (0
missing, 0 extra). No file is "accepted but not published".

Found on the way:
- `/Library_Installation/md_library_staging/20261201-151414/` still holds 428 staged files (the drawings of the
  2026-12-01 publish). They are outside `Md_Library`, so the skill does not read them; open item.
- The library is case-mixed in Dropbox (`Md_Library` / `md_library`); Dropbox treats them as one folder.

## 2. Two problems in the published text (fixed in 2.0.0)

1. **Licence stamps with names and an e-mail address.** The stamp filter knew only dates such as "19 July 2011" and
   only whole lines. In the published library 75 files still said "Licensed to <name> on 27-Jun-2018 …" (5,192
   times), 135 files carried "Get permission to copy from or network this publication …" (9,518 times) and 5 files
   "Authorised user: <name> (<e-mail>)" (28 times). Fix: `licence.scrub()` cuts any stamp anywhere in a line, and
   `accept_markdown()` applies it on every publish. Measured on all 2,027 library files: "Licensed to" 5,192 → 0,
   "Get permission" 9,518 → 0, "Authorised user" 28 → 0; 142 files change, only stamp text is removed.
2. **The reviewer's e-mail in every published file.** 1,937 files said `accepted_by: "<owner's e-mail>"`. The library is
   read by Grok, so this sent personal data to an outside service (owner's rule 6). The published file now says
   "accepted by a reviewer"; who it was stays in Fidelity.

Both reach the existing library without distilling again: after updating, click "更新已发布文件的版本标注" once in each
room.

## 3. The skill

The skill installed in Grok (and the copy in Dropbox) described the library of 2026-11-25: chapter folders, 1,732 or
2,808 files, `Code/` etc. as "unverified copies", no `Australian Standards/` or `_Drawings and pictures/`. The generator
(`backend/app/adapters`) was updated and the pack regenerated from the current library:
- one file per document, clause headings `### <clause> … · p.N`, how to search a 2 MB file with a download link and
  `grep`, and how to find the page marker of a hit;
- a map of every edition held of 23 main series (AS/NZS 3500.0–.4, 5601.1/.2, 2419.1, 2441, 2118.1/.6, 2304, 2444,
  1851, 1670.1, 1668.1/.2, 1428.1, 2890.1/.6, 3740, 3000, 4032.1) with the best copy (text before scan, full text
  before amendment sheet or markup) and how many other copies exist, superseded and "called up by NCC 2025" notes;
- rules: no "unverified copy", primary text first (quote the NCC volume, not a web note), a broken table is read in
  another copy, no approximate pages, library only (no web search);
- 34 KB instead of 197 KB (the old "editions held" list named manufacturer files "AS 001" etc.).

It was installed for testing as the Grok skill `au-compliance-kb-trial` (the everyday `au-compliance-kb` is unchanged).

## 4. Ten questions in Grok (Fast mode, Dropbox connector)

Each answer was checked against the library text (`grep` with the page marker before the hit) and, for one table,
against the source PDF.

| # | Question (needs) | Round 1: old skill | Round 2: new skill |
|---|---|---|---|
| 1 | Overflow relief gully, NSW (AS/NZS 3500.2 cl 4.6.6.6/4.6.6.7, Table 4.6.6.6, NSW Note 1/2026, NCC 2025 Vol 3 NSW and WA C2D4) | correct; WA page "approx. p.366–367"; 2 m 17 s | correct; WA p.367 exact; 1 m 47 s |
| 2 | Aged-care heated water (NCC 2025 Vol 3 B2D5 and NSW B2D5, AS/NZS 3500.4:2021 cl 1.11.2, NSW Note 3/2026) | correct; 1 m 54 s | correct, now quotes NCC 2022 Vol 3 NSW B2D5 p.219 (the edition in force in NSW) and NCC 2025 p.237; about 1 m 50 s |
| 3 | Class 6 shop hydrants and hose reels (NCC 2025 E1D2/E1D3, AS 2419.1:2021 Table 2.2.5(B), Tables 2.2.6) | correct; 1 m 30 s | correct; 1 m 25 s |
| 4 | Gutters (AS/NZS 3500.3:2021 Table 3.3.4, cl 3.3.5.1, NCC 2025 F1P1, F1D3) | correct; 1 m 40 s | correct, but added "no material change indicated" about the 2025 edition, which is not held; 2 m 11 s. **Round 3: "not found"** — Grok read the 390 KB and 2 MB files with the connector's fetch, which truncates, instead of a download link and `grep` |
| 5 | Accessible parking (NCC 2025 D4D6 and its referenced-documents schedule, AS/NZS 2890.6:2009 cl 2.2.1 and 2.4, AS 2890.6:2022) | values correct; 2022 cited with table-of-contents pages p.4 and p.17–18 (right: p.10, p.23); 1 m 28 s | values correct, 2022 headroom detail right; 2022 cited by clause without page; 1 m 28 s. Round 3: pages given ("approx. pp.10–11 & 23–24", right pages inside the ranges) |
| 6 | Unenclosed shower (Housing Provisions 2022 cl 10.2.2, 10.2.18; AS 3740-2010 cl 3.13.5; edition gap) | correct; AS 3740 page given as "p.24–25 (unit src: p.26)"; 2 m 7 s. Round 3: AS 3740 cited at p.24 (the printed page number on scan page 26) |
| 7 | Gas flue terminal clearances (AS/NZS 5601.1:2013 Figure 6.2, 2022 Table 6.9.3, NCC 2025 schedule) | current values correct; **claimed 2013 differs** (window 1500 → 300, eaves 500 → 300): read from a copy whose table lost its fan-assisted column; 1 m 58 s | correct, "no difference", best copy (+A4-2020) used; about 1 m 50 s |
| 8 | Floor waste gully (AS/NZS 3500.2 cl 4.6.7.6/4.6.7.7, Table 4.6.7.7, NCC C1D2/C2D2, NSW Note 2/2023) | correct (read the shifted table right: DN 100 at 88° = 150 mm, confirmed in the PDF); 1 m 57 s | correct; NCC 2022 C1D2 p.130 / C2D2 p.136; 1 m 31 s |
| 9 | Edition not held (AS/NZS 3500.1:2025) and what the held edition says | said 2025 not held, but **did not find the 2021 edition** (cl 3.3.4, 500 kPa); 1 m 45 s | correct: 2025 not held; 2021 cl 3.3.4 p.26, 500 kPa; 1 m 11 s |
| 10 | Reflux valve (AS/NZS 3500.2 cl 4.5.2, NCC 2025 Vol 3 NSW C2D4(c)(d), NSW Note 2/2026) | correct, but the NSW variation was quoted from the web note, not from NCC Vol 3; 1 m 20 s | correct; NSW C2D4 quoted from NCC Vol 3 p.247–248, figures p.250; about 1 m 40 s |

Scoring: each required value, clause and page is one fact (101 facts for the ten questions). "Wrong" is a stated
fact that the library does not support (a wrong value, a wrong or approximate page, an unsupported claim);
"missing" is a required fact not given.

| Run | Skill | Facts | Correct | Wrong | Missing | Accuracy |
|---|---|---:|---:|---:|---:|---:|
| Round 1, questions 1–10 | installed skill (2026-11-25 layout) | 101 | 90 | 7 | 4 | 89.1 % |
| Round 2, questions 1–10 | regenerated skill (trial) | 101 | 97 | 2 | 2 | 96.0 % |
| Round 3, questions 4–6 | + "every citation has a page", "say only what the library shows" | 32 | 19 | 3 | 10 | 59 % |

Answer time: 1 m 11 s – 2 m 17 s per answer (Grok "Fast", the only mode without a paid plan).

**The 99 % target is not reached.** The regenerated skill removed the errors that came from the skill itself (wrong
copy, missing edition, web note instead of the NCC, stale layout). What is left comes from the library and from
Grok's choice of tool, and does not go away by rewording the skill (round 3 shows it varies from run to run):
1. **Large files and the connector.** The Dropbox connector's fetch truncates large files; Grok sometimes uses it
   instead of a download link and loses the whole answer (round 3, question 4). The library keeps one file per
   document up to 3,000,000 characters (BASELINE OUT-2, the owner's decision of 2026-11-30).
2. **Pages in scanned copies.** OCR text keeps the printed page numbers and has no clause headings, so Grok cites the
   printed number (AS 3740 "p.24" on scan page 26; AS 2890.6:2022 table-of-contents pages).
3. **Table extraction.** A table can lose or shift a column (AS 5601.1-2013(+A2) Figure 6.2); the skill now reads the
   best copy, but the defect stays in the other copies.

## 5. What is still open (HANDOFF_PLAN)

- Table extraction can lose or shift a column (AS 5601.1-2013(+A2) Figure 6.2; AS/NZS 3500.2:2021 Table 4.6.7.7).
- Scanned copies have no clause headings, so Grok cites them by clause without a page (AS 2890.6:2022).
- Edition detection is per room: copies of one edition disagree (AS/NZS 5601.1:2013 superseded in one room, current
  in another), and manufacturer files in `n2_Technical` get standard numbers ("AS 001").
- 428 staged files left in `md_library_staging`.
- Owner: re-send each room's published files; replace the everyday Grok skill with the trial after review.

## 6. Owner's decision and the large-file rule (2.0.1)

The owner keeps one file per document (2026-12-02). The skill now says: standards and NCC volumes are never read with
the connector's fetch (Grok reported that it cuts a file off at about 20,000 characters); download them with a link
and search them. Retest in Grok with the trial skill:

| Question | Result | Time |
|---|---|---|
| 4 (AS/NZS 3500.3 390 KB, NCC 2025 Vol One 2 MB), run A | correct, all pages right (p.27, p.341, p.345); wrote "≤ 5 % AEP" where the table and the source PDF say "≥ 5" | 1 m 40 s |
| 4, run B | **"not found"** — fetched again despite the rule, then searched the truncated result | 2 m 41 s |
| 2 (NCC 2022 and 2025 Vol 3, AS/NZS 3500.4) | correct, all pages right | 1 m 18 s |

The rule helps but does not force Grok's choice of tool: one run in three still lost the answer. Splitting large
documents into smaller files would remove the cause; the owner decided against it, so the risk stays and is
documented here.

**With "download and search again before not found" and a `Read:` line in every answer** (owner, 2026-12-02):
question 4 run twice, both complete and correct (1 m 35 s, 1 m 27 s); both downloaded the files and reported byte sizes
that match the library exactly (404,885 and 2,144,335). Two runs are a small sample, and the retry step itself was
not exercised because neither run came up empty.
