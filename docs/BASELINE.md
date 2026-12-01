# Fidelity baseline: what the system does now

This file is the agreed behaviour of Fidelity, like `main` is the agreed code. Every requirement the owner and an
agent have worked out and shipped is one line here, and later work starts from it:

- **A bug** is the system doing something other than a line here. Fix it; the line stays as it is.
- **A change** (the owner wants a behaviour to be different) edits its line in the same PR, with the new version.
  The old wording goes to "Replaced" at the bottom, with the date and the owner's reason.
- **A new feature** adds a line with the next free ID in its section.
- A line is never removed silently, and never re-opened unless the owner asks.
- Adding or renaming a test in a line's Proof, or a clearer wording that keeps the behaviour, is not a change: tick
  "Baseline: unchanged" or edit the line, nothing goes to "Replaced".

**Which document wins.** This file wins over `docs/PRODUCT_SPEC.md`, `docs/REQUIREMENTS_V3.md`, `docs/KB_PLAN.md`
and the ADRs: they are background (why, history, plans). A requirement there that is not a line here is either not
built yet or was replaced; it becomes a line only when it ships. `CLAUDE.md` §2 (the owner's standing rules) wins over
this file. What is still open lives in `docs/HANDOFF_PLAN.md` and GitHub issues, never here.

**Proof.** Each line names the tests that prove it: `<file>.py::<test_name>` (backend/tests) or `<file>.test.tsx › "<title>"`
(web/src/test, the start of the test's title). `backend/tests/test_baseline.py` fails when a named test does not
exist, so a renamed or deleted test cannot leave a line unproven. A line with no automated test says *(no test)*;
cover it the next time it is touched.

Baseline taken 2026-12-01 at release 1.0.42 (PRs #130–#184), checked against PRODUCT_SPEC §3 and REQUIREMENTS_V3.

## IN — Input

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| IN-1 | A room's input is a Dropbox folder, a Dropbox shared link (also someone else's), a Google Drive folder, or a folder of this Mac. The Mac's home folder is mounted read-only into Docker; the chooser has two tabs, *This Mac* and *Cloud drive*; a Mac folder can be browsed or pasted. | 1.0.19–1.0.21 | `test_local_source.py::test_the_chooser_lists_one_level_of_visible_folders_and_never_leaves_the_roots`, `test_live.py::test_a_link_from_another_account_is_read_and_counted_before_use`, `test_local_source.py::test_a_google_drive_link_is_checked_like_a_dropbox_link`, `distill.test.tsx › "has two tabs for an input"` |
| IN-2 | The input is never written: read-only Dropbox role, read-only mount; the output must lie outside the input; a link out of a local folder is refused. | before 1.0.1 | `test_local_source.py::test_a_run_reads_the_local_folder_and_never_changes_it`, `test_local_source.py::test_a_link_out_of_the_folder_is_refused`, `test_live.py::test_the_output_folder_must_be_outside_the_input_folder`, `test_storage_setup.py::test_google_connect_uses_the_read_only_scope_and_saves_the_token` |
| IN-3 | Archives (.zip, .7z, .tar, .tar.gz) are unpacked in the work folder; every document inside is distilled as `<archive folder>/<archive name>/<path inside>`; no absolute paths, `..` or links; at most 5,000 files or 8 GB; a password-protected or damaged archive says so. | 1.0.18 | `test_archives.py::test_the_documents_of_an_archive_are_listed_next_to_it`, `test_archives.py::test_unsafe_names_never_leave_the_folder`, `test_archives.py::test_too_much_unpacked_is_refused`, `test_archives.py::test_a_password_or_a_damaged_archive_says_so` |
| IN-4 | Formats read: PDF (text layer, or OCR for scans), images, Word, Excel (also old .xls), PowerPoint, e-mails (.msg and .eml, attachments inside them too), HTML and Markdown snapshots, plain text, .csv, .log, old Word (.doc), DXF drawings. Programs, recordings and .fdf are "not a document" (grey, not an error). A zero-filled PDF is "damaged"; a corrupt Office file is listed, not a crash. | before 1.0.1, 1.0.17, 1.0.35, 1.0.41 | `test_formats.py::test_supported_formats_are_registered`, `test_formats.py::test_msg_with_recursive_attachments`, `test_formats_tables.py::test_these_file_types_are_supported`, `test_formats_tables.py::test_an_old_excel_file_is_read_with_its_numbers_and_dates`, `test_formats_tables.py::test_a_csv_file_is_a_table_whatever_its_separator_and_encoding`, `test_formats_tables.py::test_a_plain_text_e_mail_is_read_with_its_attachment`, `test_not_documents.py::test_programs_and_recordings_are_not_documents`, `test_not_documents.py::test_a_zero_filled_pdf_is_named_damaged`, `test_not_documents.py::test_an_old_word_file_is_read_with_antiword` |
| IN-5 | Copy-restricted PDFs are read through their text layer (checked against page images); vendor DRM (FileOpen, Vitrium) is named "DRM" and never broken. Licence stamps and "expired" panels are recorded in `licence:` and never go into the text or block publishing; the licensee's name is never published. | before 1.0.1, 1.0.9 | `test_triage.py::test_a_copy_restricted_pdf_is_read_through_its_text_layer_when_switched_on`, `test_fire_findings.py::test_vendor_drm_is_named_and_never_read`, `test_licence_marks.py::test_extraction_drops_the_stamp_and_notice_and_a_full_page_panel_is_not_a_box`, `test_licence_marks.py::test_the_summary_keeps_kind_date_and_pages_but_never_the_licensee` |
| IN-6 | Triage sorts each file before distilling (text, scan, drawing, protected, unsupported); a scan with another program's OCR layer is read again as a scan; files triaged out are looked at again on every run. | before 1.0.1, 1.0.9 | `test_triage.py::test_scan_pdf_is_detected`, `test_triage.py::test_a_scan_with_another_programs_ocr_layer_is_read_again_as_a_scan`, `test_triage.py::test_drawing_sheet` |
| IN-7 | The input folder is listed 16 folders at a time, with exactly the same result as one by one; while it is listed again the page says "last check". | 1.0.23 | `test_listing_parallel.py::test_the_parallel_listing_finds_exactly_what_the_sequential_one_finds_and_is_faster` |
| IN-8 | Text that reads like an instruction to an AI is flagged in the result. | before 1.0.1 | `test_triage.py::test_instruction_text_flagged`, `test_formats.py::test_instruction_text_in_office_document_is_flagged` |

## RUN — Runs, cores, pause

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| RUN-1 | A run carries on, never starts again: unchanged files are skipped, downloads resume (HTTP Range), OCR pages are kept per page. | before 1.0.1 | `test_ledger.py::test_unchanged_file_is_skipped_changed_is_not`, `test_download_resume.py::test_a_partial_download_is_carried_on`, `test_pause.py::test_a_paused_scan_stops_between_pages_and_keeps_the_pages_read` |
| RUN-2 | After a restart an interrupted run resumes by itself (once per room, not for ever); a still-running process is taken back; a reader with no sign of life is stopped so it does not hold up the run. | 1.0.2 | `test_auto_resume.py::test_an_interrupted_room_run_is_started_again_and_marked_as_automatic`, `test_auto_resume.py::test_a_run_that_keeps_killing_the_server_is_not_started_for_ever`, `test_run_supervision.py::test_a_still_running_process_is_taken_back_and_finishes_the_job`, `test_run_supervision.py::test_only_reads_without_a_sign_of_life_are_stalled` |
| RUN-3 | Offline: a run waits for the network (up to 4 hours) instead of failing files; only network errors wait; the run panel says it waits for the network. | 1.0.13 | `test_failure_modes.py::test_a_request_waits_for_a_dead_network_and_then_succeeds`, `test_failure_modes.py::test_only_network_errors_wait_not_a_busy_server_or_a_windows_lock` |
| RUN-4 | Several files are read at once in worker processes, with downloads running ahead but bounded; a scan takes two capacity points; little free memory means one file at a time. Tesseract runs one thread per program, RapidOCR gets a fixed thread count without spinning, three OCR threads per reader. | before 1.0.1, 1.0.14–1.0.20 | `test_pipeline.py::test_two_reader_processes_publish_every_file`, `test_pipeline.py::test_downloads_run_ahead_of_the_reader_but_stay_bounded`, `test_pipeline.py::test_little_free_memory_means_one_file_at_a_time`, `test_pause.py::test_tesseract_is_held_to_one_thread_when_readers_run_side_by_side`, `test_pause.py::test_rapidocr_sessions_get_a_fixed_thread_count_and_do_not_spin`, `test_cores.py::test_each_ocr_reader_gets_three_threads_counted_from_the_runs_cores` |
| RUN-5 | The person chooses how many cores distilling uses on a bar of segments (click, drag or keys, tooltip, back to automatic). A run alone takes the whole machine; running rooms share the cores; a paused run gives its share back; a change reaches a running run. | 1.0.8, 1.0.20, 1.0.27 | `test_cores.py::test_a_chosen_core_count_bounds_the_capacity_and_can_go_back_to_automatic`, `test_cores.py::test_lowering_the_cores_reaches_a_running_run`, `test_cores.py::test_runs_going_at_once_share_the_cores_and_a_paused_one_gives_its_share_back`, `test_pipeline.py::test_a_run_alone_takes_the_whole_machine_by_default`, `distill.test.tsx › "shows the cores as bars"`, `distill.test.tsx › "changes the cores with the keyboard"` |
| RUN-6 | Run now / Run first / Rerun start at once; a run from the queue waits for free cores; a waiting room can be moved to the front; two runs never write the same output folder at once. | before 1.0.1, 1.0.27 | `test_cores.py::test_a_run_started_by_hand_starts_at_once_and_one_from_the_queue_waits`, `test_rooms.py::test_move_to_front_makes_a_waiting_room_next`, `test_rooms.py::test_two_runs_never_write_the_same_output_folder_at_once`, `test_queue_claim.py::test_concurrent_workers_never_claim_the_same_job` |
| RUN-7 | Pause and continue a whole run (the process group is frozen) and one file (a paused scan stops between pages and continues from there). A paused run stands still on the page. | 1.0.14, 1.0.16 | `test_pause.py::test_pausing_freezes_the_whole_process_group_and_continuing_lets_it_go_on`, `test_pause.py::test_the_control_list_is_read_and_a_paused_file_stops_its_reader`, `test_rooms.py::test_a_file_put_aside_is_written_for_the_run_and_continuing_it_starts_a_run_when_none_goes`, `distill.test.tsx › "pauses and continues the whole run"`, `distill.test.tsx › "pauses one waiting file"` |
| RUN-8 | Rerun: *Rerun problem files* (below, pending, unprocessable that a rerun can change) or *Rerun selected*; DRM, drawings and pictures are not offered; the page says when a rerun starts. | 1.0.34, 1.0.35, 1.0.38 | `test_rooms.py::test_the_problem_files_are_the_ones_a_rerun_takes`, `test_rooms.py::test_a_run_can_read_just_some_files_again`, `distill.test.tsx › "reruns only the problem files"`, `distill.test.tsx › "does not offer a rerun for DRM files"` |
| RUN-9 | A run's end leaves no file marked busy or publishing; files in hand when a run ends early go back to waiting; a distill-only run does not list the folder again at the end. | 1.0.32, 1.0.38 | `test_rooms.py::test_a_run_that_ends_leaves_no_file_marked_busy_or_publishing`, `test_rooms.py::test_files_in_hand_when_a_run_ends_early_go_back_to_waiting` |

## Q — Accuracy and file states

| ID | Behaviour | Since | Proof |
|---|---|---|---|
<<<<<<< HEAD
| Q-1 | The room's threshold is about accuracy only (default 99 %). Number differences and rule checks are places to look at in Compare & review, never a reason to hold a file that meets the threshold. | 1.0.11 | `test_scoring.py`, `test_rooms.py` |
| Q-2 | A scan's figure is the two OCR engines' agreement, not an error rate: the share of the published reading's words the other engine confirms, stamps and punctuation-only tokens left out. Agreement under 80 % is published too, with `reading: low` and a notice at the top of the file. A text PDF is still judged by its accuracy. | 1.0.5, 1.0.28, 1.0.43, 1.0.44 | `test_scan_state.py::test_a_scan_the_engines_hardly_agree_on_is_published_too`, `test_fire_findings.py::test_the_agreement_is_the_share_of_the_published_words_the_other_engine_confirms` |
| Q-3 | Drawings (labels of one project, no clauses) and image files whose engines agree on under 50 % are distilled and **published in their own folder**, `_Drawings and pictures/<same path>.md`; a drawing's file says it holds labels and dimensions of one project, a picture's says the engines agree on only so much. They need no threshold and count as ready to accept. A PDF is never a "picture". | 1.0.35, 1.0.39, 1.0.42 | `test_rooms.py`, `test_accept.py`, `test_drawing_visual.py` |
| Q-4 | Every file is distilled and may be published; duplicates and older editions are information only. | before 1.0.1 | `test_editions.py` |
| Q-5 | Small documents are not marked down for a few stray characters; bookmarks to other files and export-tool bookmarks that print nothing on their page are not expected headings. | 1.0.28, 1.0.38 | `test_scoring.py`, `test_structure_as.py` |
| Q-6 | Visible state names: Accepted, Published, Below, Pending, Unprocessable (with reason), Not for the library (was "Skipped"). | 1.0.38 | `test_rooms.py`, `distill.test.tsx` |
=======
| Q-1 | The room's threshold is about accuracy only (default 99 %) and changes the state without a rerun. Number differences and rule checks are places to look at, never a reason to hold a file that meets the threshold. | 1.0.11 | `test_scoring.py::test_the_threshold_is_about_accuracy_only_a_number_difference_does_not_hold_a_file`, `test_rooms.py::test_state_follows_the_threshold_without_a_rerun`, `distill.test.tsx › "names the files with places to look at"` |
| Q-2 | A scan's figure is the two OCR engines' agreement, not an error rate: the share of the published reading's words the other engine confirms, stamps and punctuation-only tokens left out. Agreement under 80 % is published too, with `reading: low` and a notice at the top of the file. A text PDF is still judged by its accuracy. | 1.0.5, 1.0.28, 1.0.43, 1.0.44 | `test_scan_state.py::test_a_scan_the_engines_hardly_agree_on_is_published_too`, `test_fire_findings.py::test_the_agreement_is_the_share_of_the_published_words_the_other_engine_confirms` |
| Q-3 | Drawings (labels of one project, no clauses) and image files whose engines agree on under 50 % are distilled and **published in their own folder**, `_Drawings and pictures/<same path>.md`; a drawing's file says it holds labels and dimensions of one project, a picture's says the engines agree on only so much. They need no threshold and count as ready to accept. A PDF is never a "picture". | 1.0.35, 1.0.39, 1.0.42 | `test_rooms.py::test_drawings_and_pictures_are_published_and_a_rerun_leaves_fixed_reasons_alone`, `test_accept.py::test_a_drawing_is_published_into_the_drawings_and_pictures_folder_and_looked_up_there` |
| Q-4 | Every file is distilled and may be published; a copy with the same content is not skipped; editions and duplicates are information only. | before 1.0.1 | `test_rooms.py::test_every_file_is_distilled_none_is_skipped_as_a_copy_of_another`, `test_backends_sync.py::test_two_files_with_the_same_content_are_both_distilled_and_published` |
| Q-5 | Accuracy weighs numbers above headings and missing pages above letters; stray text costs only its share; bookmarks to other files and export-tool bookmarks are not expected headings; an outline entry "11. Title" matches a page that prints "Chapter 11" over the title. | before 1.0.1, 1.0.28, 1.0.38, 1.0.41 | `test_scoring.py::test_numbers_weigh_more_than_headings`, `test_scoring.py::test_stray_text_costs_its_share_of_the_characters_not_a_whole_page`, `test_scoring.py::test_bookmarks_an_export_tool_made_are_not_expected_headings`, `test_structure_as.py::test_a_chapter_printed_as_chapter_n_matches_an_outline_entry_numbered_n` |
| Q-6 | A text layer is checked against page images; a wrong text layer is caught. | before 1.0.1 | `test_drawing_visual.py::test_visual_check_catches_a_wrong_text_layer` |
| Q-7 | Distilling the same source twice gives identical files; a rerun into the same output leaves nothing of the earlier run. | before 1.0.1 | `test_reproducible.py::test_distilling_the_same_source_twice_gives_identical_files`, `test_reproducible.py::test_a_rerun_into_the_same_output_leaves_no_files_from_the_earlier_run` |
| Q-8 | Visible state names: Accepted, Published, Below, Pending, Unprocessable (with reason), Not for the library (was "Skipped"); every state and reason is explained in one place. | 1.0.38 | `distill.test.tsx › "explains every state and reason in one place"`, `distill.test.tsx › "says why a file was skipped"` |
>>>>>>> origin/main

## PUB — Review, publishing, corrections

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| PUB-1 | Compare & review page by page: confirming every place makes a below file reached; *I have checked, accept* publishes a whole file and records who, when and the accuracy. | before 1.0.1 | `test_accept.py::test_a_result_that_did_not_pass_says_so_when_a_person_accepts_it`, `review2.test.tsx › "accepts a held file after asking"` |
| PUB-2 | The publish button follows the room's live count and says why it is off; a picked output folder is saved at once; an output folder inside the input is refused. | 1.0.7 | `distill.test.tsx › "says next to the button why it is off"`, `distill.test.tsx › "will not save an output folder inside the input folder"` |
| PUB-3 | Publishing takes no cores; publishes into one library run together unless they write the same document (the waiting one says for whom); the shared ledger and release numbering are locked. | 1.0.25, 1.0.29, 1.0.30 | `test_pipeline.py::test_publishing_is_not_held_back_by_a_run_that_holds_the_whole_machine`, `test_cores.py::test_two_publishes_into_one_library_run_together_unless_they_write_the_same_document`, `test_cores.py::test_a_publish_waiting_for_the_same_library_says_which_room_writes_it`, `test_cores.py::test_two_runs_writing_one_ledger_keep_both_entries` |
| PUB-4 | New documents go straight to their place; replacements are staged and swapped; moves and deletes go in Dropbox batches; each document is marked published as it lands; the previous version is archived and can be rolled back (administrators only). | before 1.0.1, 1.0.31, 1.0.37 | `test_publish.py::test_a_new_document_goes_straight_to_its_place_and_a_replacement_is_staged`, `test_publish.py::test_promote_uses_batches_keeps_the_way_back_and_does_a_failed_one_alone`, `test_publish.py::test_each_document_is_reported_as_soon_as_it_is_in`, `test_publish.py::test_previous_version_is_archived_and_rollback_restores_it`, `test_dropbox_batches.py::test_a_move_batch_waits_while_in_progress_and_reports_the_entries_it_refused` |
| PUB-5 | The page shows publish progress, including what Dropbox is working on, how many, for how long and about how long. A stopped publish keeps what is already in. Each publish writes a numbered release note per library. | before 1.0.1, 1.0.29, 1.0.32, 1.0.36 | `test_publish.py::test_promoting_many_documents_lists_the_folders_once_and_says_how_far_it_is`, `test_publish.py::test_a_batch_is_announced_before_dropbox_works_it_through`, `test_rooms.py::test_a_publish_stopped_part_way_marks_what_is_already_in_the_library`, `test_publish.py::test_release_numbers_count_per_library`, `distill.test.tsx › "says what Dropbox is doing"` |
| PUB-6 | Correction rules: a confirmed fix becomes a rule for the same series; rules are checked before saving, change whole words only, and can be undone per document or switched off. | before 1.0.1 | `test_corrections.py::test_a_confirmed_fix_becomes_a_rule_for_the_same_series`, `test_corrections.py::test_rules_are_checked_before_they_are_saved`, `test_corrections.py::test_switching_a_rule_off_and_applying_it_restores_every_document` |
| PUB-7 | Older editions in the library are superseded by the latest and say so at the top; the best copy of an edition is published and the others point to it. | before 1.0.1 | `test_editions.py::test_older_editions_are_superseded_by_the_latest_one_in_the_library`, `test_editions.py::test_a_superseded_edition_is_stamped_and_says_so_at_the_top` |
| PUB-8 | A weekly spot check draws 20 reviewable pages; a wrong page needs a note. | before 1.0.1 | `test_spot_check.py::test_a_week_draws_twenty_reviewable_pages_and_keeps_them`, `test_spot_check.py::test_a_wrong_page_needs_a_note_and_the_summary_uses_the_upper_bound` |

## OUT — Library output

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| OUT-1 | Output follows the library conventions: front matter, `<!-- unit: … -->` page markers, no helper files. | before 1.0.1 | `test_distill_output.py::test_front_matter_has_library_and_new_keys`, `test_distill_output.py::test_unit_markers_replace_page_tags`, `test_distill_output.py::test_no_auxiliary_files` |
| OUT-2 | One document is one Markdown file up to 3,000,000 characters; larger documents are split into chapter files (about 400,000 characters each) whose names start with the document name. | 1.0.9 | `test_distill_output.py::test_small_document_is_a_single_file`, `test_distill_output.py::test_chapter_files_start_with_document_name`, `test_structure_as.py::test_no_file_of_a_split_document_is_much_larger_than_the_cap_also_for_an_older_edition` |
| OUT-3 | AS/NZS files list the clauses they cite that live in other files, with file and page. | before 1.0.1 | `test_structure_as.py::test_a_standards_references_to_clauses_in_other_files_are_listed_at_the_end_of_the_file` |
| OUT-4 | The output mirrors the source folder structure. | before 1.0.1 | `test_rooms.py::test_folder_roll_ups_mirror_the_source_structure`, `distill.test.tsx › "mirrors the source folders"` |
| OUT-5 | Adapter packs (the Grok skill first; Claude, Codex, Gemini) are generated from the library: facts such as the editions held come from it. | before 1.0.1 | `test_adapters.py::test_facts_come_from_the_library`, `test_adapters.py::test_every_edition_held_is_listed_with_its_folder_even_when_case_differs` |

## UI — Pages

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| UI-1 | The release number is shown at the bottom of the overview, without the build id. | 1.0.3 | `test_release_version.py::test_release_is_a_semantic_version_and_is_served_by_health` |
| UI-2 | Overview per room: files, pages, run, download, reading and upload time (reused files left out of the speed); no arrow after the room name; no "New room" button there. | 1.0.7, 1.0.10 | `test_room_timing.py::test_summary_splits_download_reading_and_upload_and_leaves_reused_files_out_of_the_speed`, `pages.test.tsx › "shows counts and what needs attention"` |
| UI-3 | Rooms: the whole header opens and closes a room; open rooms stay open after a reload; rooms in work first, finished rooms below, latest finished first. | 1.0.4, 1.0.24 | `distill.test.tsx › "opens and closes a room by clicking anywhere on its header"`, `distill.test.tsx › "stays as it was after a reload"`, `distill.test.tsx › "puts finished rooms below the ones in work"` |
| UI-4 | A collapsed room shows Accepted, Not for the library and the file total. | 1.0.39 | `distill.test.tsx › "shows accepted, not-for-the-library and the file total"` |
| UI-5 | The run panel shows every file being worked on, its step and how far it is, and which files wait; file list filters include Accepted, Published and Not for the library; columns can be resized. | before 1.0.1, 1.0.34 | `distill.test.tsx › "shows every file a run works on"`, `distill.test.tsx › "has a chip for the published files too"`, `distill.test.tsx › "columns can be made wider or narrower"` |
| UI-6 | A room with results can be deleted after asking (published files stay); a draft room is kept until Save and can be discarded; leaving with an unsaved draft asks first. | before 1.0.1, 1.0.12, 1.0.22 | `test_rooms.py::test_a_room_with_results_can_be_deleted_and_only_its_own_work_folder_goes`, `distill.test.tsx › "deletes a room only after asking"`, `distill.test.tsx › "asks before leaving the page with an unsaved draft"` |
| UI-7 | Every visible text exists in Chinese and English, and none is empty. | before 1.0.1 | `pages.test.tsx › "English and Chinese define exactly the same keys"`, `pages.test.tsx › "no translation is empty"` |
| UI-8 | The pages work at phone, tablet and desktop width and pass the accessibility checks. | before 1.0.1 | *(no test here: Playwright `web/e2e/pages.spec.ts`, run in CI job e2e-a11y-responsive)* |

## ACC — People and access

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| ACC-1 | Sign-in with username and password, roles viewer / reviewer / administrator; a viewer can read but not change; user management is for administrators. | before 1.0.1 | `test_auth.py::test_viewer_can_read_but_not_mutate`, `test_auth.py::test_user_management_is_admin_only`, `distill.test.tsx › "a viewer can look but not change"` |
| ACC-2 | A session in use is renewed (8 hours from the last use); an expired one goes to the sign-in page. | 1.0.9 | `test_auth.py::test_a_session_in_use_is_renewed_and_an_old_or_forged_one_is_not`, `session.test.tsx › "goes back to the sign-in page"` |
| ACC-3 | Sign-up with approval: a new account waits for an administrator, who approves with a role; the address is confirmed by e-mail; a forgotten password is reset by a one-time link; without a mail server everything falls back to an administrator. | before 1.0.1 | `test_signup.py::test_a_new_account_waits_for_approval_and_says_so_when_its_owner_signs_in`, `test_signup.py::test_an_administrator_approves_with_a_role_and_the_person_can_then_sign_in`, `test_email_flow.py::test_a_forgotten_password_is_reset_through_a_link_that_works_once`, `test_email_flow.py::test_without_a_mail_server_everything_falls_back_to_an_administrator` |
| ACC-4 | Logins are rate limited; changes are audited; the audit log is for administrators. | before 1.0.1 | `test_auth.py::test_login_rate_limited_and_audited`, `test_auth.py::test_mutations_are_audited` |
| ACC-5 | Cloud storage is connected by administrators in one click; tokens never leave the server. | before 1.0.1 | `test_storage_setup.py::test_one_click_connects_read_then_write_and_comes_back`, `test_storage_setup.py::test_connect_reader_from_the_web_and_tokens_never_leave_the_server` |

## OPS — Running and releasing

| ID | Behaviour | Since | Proof |
|---|---|---|---|
| OPS-1 | Production is Docker on the Mac mini, started and updated with `deploy/mac/Fidelity-Docker-启动.command` (native build); scripts run under macOS bash 3.2. | before 1.0.1 | `test_deploy_scripts.py::test_no_unbraced_variable_before_non_ascii` |
| OPS-2 | Backups hold the databases, settings and results, restore to the same rows, are verified, and only the newest are kept; alerts name what needs doing. | before 1.0.1 | `test_ops.py::test_a_backup_holds_the_databases_settings_and_results_and_restores_to_the_same_rows`, `test_ops.py::test_a_damaged_backup_is_caught_by_verification`, `test_ops.py::test_alerts_name_what_needs_doing_and_stay_quiet_when_all_is_well` |
| OPS-3 | `backend/VERSION` is raised in every PR (PATCH fix, MINOR feature, MAJOR owner action); CI fails a PR whose version is not above `main`'s. | 1.0.1, 1.0.40 | `test_pr_rules.py::test_version_not_raised_fails_also_when_equal` |
| OPS-4 | A PR that changes the program edits this file, or ticks "Baseline: unchanged" in its description; CI fails it otherwise. Every test named here exists. | 1.0.40, 1.0.42 | `test_pr_rules.py::test_program_change_needs_baseline_or_unchanged_line`, `test_baseline.py::test_every_named_test_exists` |

## Replaced

| Date | ID | Old behaviour | Reason (owner) |
|---|---|---|---|
| 2026-11-29 | Q-1 | A number difference held a file even when its accuracy met the threshold | The threshold is about accuracy only |
| 2026-11-30 | Q-2 | A scan judged by the 99 % accuracy threshold | Agreement of two engines is not an error rate; a fixed 99 % would let a broken scan through |
| 2026-11-30 | OUT-2 | Large documents split into files of about 60 KB | One document, one file is faster for chat tools to find |
| 2026-12-01 | Q-3 | Drawings and pictures were distilled but not published (grey, "not for the library") | Everything that can be distilled is distilled and published; they go in a folder of their own with a notice |
| 2026-12-01 | Q-3 | PDFs with agreement under 50 % also counted as pictures | Every document is published; only image files are pictures |
| 2026-12-01 | PUB-4 | Every accepted document was staged first | New documents need no swap; staging made big publishes slow |
<<<<<<< HEAD
| 2026-12-01 | Q-3 | Drawings and pictures were distilled but not published (grey, "not for the library") | Everything that can be distilled is distilled and published; they go in a folder of their own with a notice |
| 2026-12-01 | Q-2 | Scans under 80 % waited for a person | Every file that can be distilled is published; the file says it is a poor reading |
| 2026-12-01 | Q-6 | State name "Skipped" | Read as "not processed"; the files were processed, just not for the library |
=======
| 2026-12-01 | Q-8 | State name "Skipped" | Read as "not processed"; the files were processed, just not for the library |
>>>>>>> origin/main
