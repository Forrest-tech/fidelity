# Fidelity baseline: what the system does now

This file is the agreed behaviour of Fidelity, like `main` is the agreed code. Every requirement the owner and an
agent have worked out and shipped is one line here. Later work starts from this file:

- **A bug** is the system doing something other than a line here. Fix it; the line stays as it is.
- **A change** (the owner wants a behaviour to be different) edits its line in the same PR, with the new version.
  The old wording goes to the "Replaced" table at the bottom, with the date and the owner's reason.
- **A new feature** adds a line with the next free ID in its section.
- A line is never removed silently. Each line names the release that brought it and the tests that prove it; a line
  without a test is marked *(no test)* and is the first thing to cover when it is touched.

Baseline taken 2026-12-01 at release 1.0.40 (PRs #130–#181). Standing rules (read-only source, no secrets, delivery,
who tests what) are in `CLAUDE.md` §2 and are not repeated here. Background: `docs/PRODUCT_SPEC.md`,
`docs/KB_PLAN.md`, `docs/REQUIREMENTS_V3.md`.

## IN — Input

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| IN-1 | A room's input is a Dropbox folder, a Dropbox shared link (also someone else's), a Google Drive folder, or a folder of this Mac. The Mac's home folder is mounted read-only into Docker by default; the chooser has two tabs, *This Mac* and *Cloud drive*, and a Mac folder can be browsed or pasted. | 1.0.19–1.0.21 | `test_local_source.py`, `test_storage_setup.py` |
| IN-2 | The input is never written: input is read with a read-only role or mount, and the output must lie outside the input. | before 1.0.1 | `test_upload_sandbox.py`, `test_local_source.py` |
| IN-3 | Archives (.zip, .7z, .tar, .tar.gz) are unpacked in the work folder and every document inside is distilled as `<archive folder>/<archive name>/<path inside>`; no absolute paths, `..` or links; at most 5,000 files or 8 GB; a password-protected or damaged archive says so. | 1.0.18 | `test_archives.py` |
| IN-4 | Formats read: PDF (text layer, or OCR for scans), Office files, e-mails, plain text, old Word (.doc). Programs, recordings and .fdf are "not a document". A zero-filled PDF is "damaged"; a FileOpen/Vitrium PDF is "DRM" (real DRM is not broken). | 1.0.17, 1.0.35 | `test_formats.py`, `test_not_documents.py`, `test_fire_findings.py` |
| IN-5 | Copy-restricted PDFs and vendor "expired" panels are read; the licence mark is recorded in `licence:` and never goes into the text or blocks publishing. | before 1.0.1 | `test_licence.py`, `test_licence_marks.py` |
| IN-6 | The input folder is listed with 16 folders at a time; while it is listed again the page says "last check". | 1.0.23 | `test_listing_parallel.py` |
| IN-7 | Files triaged out are looked at again on each run (a fix in triage reaches them). | 1.0.9 | `test_triage.py`, `test_fire_findings.py` |

## RUN — Runs, cores, pause

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| RUN-1 | A run carries on, never starts again: finished files are skipped, downloads resume (HTTP Range), OCR pages are kept per page. After a restart a run resumes by itself (limited number of tries); a file with no progress is stopped so it does not hold up the run. | before 1.0.1, 1.0.2 | `test_download_resume.py`, `test_auto_resume.py`, `test_run_supervision.py` |
| RUN-2 | Offline: a run waits for the network (up to 4 hours) instead of failing files; an offline source check does not stop the readers; the run panel says it waits for the network. | 1.0.13 | `test_failure_modes.py`, `test_live.py` |
| RUN-3 | Several files are read at once in worker processes; Tesseract runs one thread per program, RapidOCR gets the reader's thread count without spinning, three OCR threads per reader. | 1.0.14–1.0.20 | `test_pipeline.py`, `test_ocr_engines.py` |
| RUN-4 | The person chooses how many cores distilling uses on a bar of 12 segments (click or drag, tooltip). A run alone uses all the chosen cores; running rooms share them equally; a paused run gives its cores back; a change reaches a running run within seconds. | 1.0.8, 1.0.20, 1.0.27 | `test_cores.py`, `distill.test.tsx` |
| RUN-5 | Run now / Run first / Rerun start at once when cores are free; no room waits for another to finish. | 1.0.27 | `test_cores.py`, `test_queue_claim.py` |
| RUN-6 | Pause and continue a whole run, and pause and continue one file (a paused scan stops within a page and continues from that page). A paused run stands still on the page: no moving stripes, clocks stopped. | 1.0.14, 1.0.16 | `test_pause.py`, `distill.test.tsx` |
| RUN-7 | Rerun: *Rerun problem files* (below, pending, unprocessable that a rerun can change) or *Rerun selected*; files whose reason a rerun cannot change are not counted; the button gives feedback. | 1.0.34, 1.0.35, 1.0.38 | `test_rooms.py`, `distill.test.tsx` |
| RUN-8 | A distill-only run does not list the folder again at the end. | 1.0.38 | `test_fire_findings.py` |

## Q — Accuracy and file states

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| Q-1 | The room's threshold is about accuracy only (default 99 %). Number differences and rule checks are places to look at in Compare & review, never a reason to hold a file that meets the threshold. | 1.0.11 | `test_scoring.py`, `test_rooms.py` |
| Q-2 | A scan's figure is the two OCR engines' agreement, not an error rate: the share of the published reading's words the other engine confirms, stamps and punctuation-only tokens left out. Agreement under 80 % is published too, with `reading: low` and a notice at the top of the file. | 1.0.5, 1.0.28, 1.0.43 | `test_scan_state.py`, `test_fire_findings.py` |
| Q-3 | Drawings (labels of one project, no clauses) and image files whose engines agree on under 50 % are distilled and **published in their own folder**, `_Drawings and pictures/<same path>.md`; a drawing's file says it holds labels and dimensions of one project, a picture's says the engines agree on only so much. They need no threshold and count as ready to accept. A PDF is never a "picture". | 1.0.35, 1.0.39, 1.0.42 | `test_rooms.py`, `test_accept.py`, `test_drawing_visual.py` |
| Q-4 | Every file is distilled and may be published; duplicates and older editions are information only. | before 1.0.1 | `test_editions.py` |
| Q-5 | Small documents are not marked down for a few stray characters; bookmarks to other files and export-tool bookmarks that print nothing on their page are not expected headings. | 1.0.28, 1.0.38 | `test_scoring.py`, `test_structure_as.py` |
| Q-6 | Visible state names: Accepted, Published, Below, Pending, Unprocessable (with reason), Not for the library (was "Skipped"). | 1.0.38 | `test_rooms.py`, `distill.test.tsx` |

## PUB — Review and publishing

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| PUB-1 | Compare & review page by page; confirming every place makes a below file reached; *I have checked, accept* publishes a whole file and records who, when and the accuracy. | before 1.0.1 | `test_accept.py`, `review2.test.tsx` |
| PUB-2 | The publish button follows the room's live count and says why it is off; a picked output folder is saved at once. | 1.0.7 | `distill.test.tsx` |
| PUB-3 | Publishing takes no cores; publishes into one library run together unless they write the same document; the shared ledger and release numbering are locked. | 1.0.25, 1.0.30 | `test_publish.py`, `test_ledger.py` |
| PUB-4 | Documents the library does not hold yet go straight to their place; replacements are staged and swapped; moves and deletes go in Dropbox batches; each document is marked published as it lands. | 1.0.31, 1.0.37 | `test_publish.py`, `test_dropbox_batches.py` |
| PUB-5 | The page shows publish progress, including what Dropbox is working on, how many, for how long and about how long. A cancelled or stopped publish keeps what is already in; a run's end clears "publishing". | 1.0.29, 1.0.32, 1.0.36 | `test_publish.py`, `test_room_timing.py` |

## OUT — Library output

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| OUT-1 | Output follows the library conventions: front matter, `<!-- unit: … -->` page markers, no helper files. | before 1.0.1 | `test_distill_output.py` |
| OUT-2 | One document is one Markdown file up to 3,000,000 characters; larger documents are split into chapter files (about 400,000 characters each) whose names start with the document name. | 1.0.9 | `test_distill_output.py` |
| OUT-3 | AS/NZS files list the clauses they cite that live in other files, with file and page. | before 1.0.1 | `test_structure_as.py` |

## UI — Pages

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| UI-1 | The release number is shown at the bottom of the overview, without the build id. | 1.0.3 | `test_release_version.py`, `pages.test.tsx` |
| UI-2 | Overview per room: files, pages, run, download, reading and upload time; no arrow after the room name; no "New room" button there. | 1.0.7, 1.0.10 | `test_overview_api.py`, `pages.test.tsx` |
| UI-3 | Rooms: the whole header opens and closes a room; open rooms stay open after a reload; rooms in work first, finished rooms below, latest finished first. | 1.0.4, 1.0.24 | `distill.test.tsx` |
| UI-4 | A collapsed room shows Accepted, Not for the library and the file total. | 1.0.39 | `distill.test.tsx` |
| UI-5 | File list filters include Accepted, Published and Not for the library. | 1.0.34 | `distill.test.tsx` |
| UI-6 | A room with results can be deleted (published files stay, the dialog says so); *Discard* in the leave dialog throws a draft room away. | 1.0.12, 1.0.22 | `test_rooms.py`, `distill.test.tsx` |
| UI-7 | Every visible text exists in Chinese and English. | before 1.0.1 | `pages.test.tsx` |
| UI-8 | A session in use is renewed (8 hours from the last use); an expired one goes to the sign-in page. | 1.0.9 | `session.test.tsx`, `test_auth.py` |

## OPS — Running and releasing

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| OPS-1 | Production is Docker on the Mac mini, started and updated with `deploy/mac/Fidelity-Docker-启动.command` (native build). | before 1.0.1 | `test_deploy_scripts.py` |
| OPS-2 | `backend/VERSION` is raised in every PR (PATCH fix, MINOR feature, MAJOR owner action); CI fails a PR whose version is not above `main`'s. | 1.0.1, 1.0.40 | `test_release_version.py`, `test_pr_rules.py`, CI `pr-rules` |
| OPS-3 | A PR that changes the program edits this file, or ticks "Baseline: unchanged" in its description (PR template); CI fails it otherwise. | 1.0.40 | `test_pr_rules.py`, CI `pr-rules` |

## Replaced

| Date | ID | Old behaviour | Reason (owner) |
|---|---|---|---|
| 2026-11-30 | Q-2 | A scan judged by the 99 % accuracy threshold | Agreement of two engines is not an error rate; a fixed 99 % would let a broken scan through |
| 2026-12-01 | Q-3 | PDFs with agreement under 50 % also counted as pictures | Every document is published; only image files are pictures |
| 2026-12-01 | PUB-4 | Every accepted document was staged first | New documents need no swap; staging made big publishes slow |
| 2026-12-01 | Q-3 | Drawings and pictures were distilled but not published (grey, "not for the library") | Everything that can be distilled is distilled and published; they go in a folder of their own with a notice |
| 2026-12-01 | Q-2 | Scans under 80 % waited for a person | Every file that can be distilled is published; the file says it is a poor reading |
| 2026-12-01 | Q-6 | State name "Skipped" | Read as "not processed"; the files were processed, just not for the library |
