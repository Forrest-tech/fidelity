当前任务见 docs/HANDOFF_PLAN.md：从第一个没勾掉的项目做起，做完勾掉，写上日期和证据。

**The baseline is `docs/BASELINE.md`** (owner, 2026-12-01): every requirement already worked out and shipped is one
line there, and all later work starts from it, as code starts from `main`. A bug is the system differing from a line:
fix it, the line stays. A change the owner asks for edits its line in the same PR and moves the old wording to
"Replaced" with the reason. A new feature adds a line. Do not re-open a baseline line unless the owner asks. CI
(`pr-rules`) fails a PR that changes the program without editing the baseline or ticking "Baseline: unchanged";
`test_baseline.py` fails when a test a line names does not exist. Precedence: CLAUDE.md §2 > BASELINE.md >
PRODUCT_SPEC / REQUIREMENTS_V3 / KB_PLAN / ADRs (background). Open work: HANDOFF_PLAN.md.

# CLAUDE.md — how to work on Fidelity

Claude Code reads this file at the start of every session in this repository. It holds the owner's standing rules,
what the system is for, how it runs, and what is still open. Keep it current: when the owner gives a new standing
rule or the state changes, update this file in the same PR.

## 1. What Fidelity is

Fidelity turns the company's source documents (Australian/NZ standards, NCC, drawings, mostly English PDFs, also
scans, Office files and e-mails) into Markdown that AI chat tools (Grok first; Claude, Codex, Gemini too) search to
answer technical questions with **exact clause and page citations**. The distilled files are the company's trusted
knowledge base, so every file is verified (target ≥ 99 % accuracy) before it is published.

- Input: Dropbox folders or shared links (also someone else's shared link), Google Drive folders, or a folder of
  the Mac itself (`/Users/<name>/...`, mounted read-only into Docker; owner, 2026-12-01). Output: the company library
  `/Library_Installation/Md_Library` in Dropbox. Output files follow the library conventions (front matter,
  `<!-- unit: p0002 | src: p.2 | … -->` page markers, large documents split into chapter files whose names start
  with the document name). No helper files in the output.
- The web app is the back-office: distilling rooms (input → output, queue, live progress), accept/publish with an
  accuracy threshold, page-by-page **Compare & review** (`/review`), correction rules, AI assistance, users with
  roles (viewer / reviewer / admin), sign-up with approval, e-mail, backups, system health. Chinese and English UI.
- The everyday consumer is the Grok skill built from `adapters/` (see `docs/acceptance/`).

Read first: `docs/BASELINE.md` (what the system does now), `docs/HANDOFF_PLAN.md` (what is open),
`docs/PROMPT_V3.md` (how the owner wants requirements worked out). Background when needed: `docs/REQUIREMENTS_V3.md`,
`docs/PRODUCT_SPEC.md`, `CONVENTIONS.md`, `docs/runbook/`.

## 2. The owner's standing rules (do not ask again)

1. **Decide yourself, report the final result.** Do not stop to ask questions mid-work. Score the options, pick the
   best, finish it, then report once: what changed, measured evidence, what is still open. Only hand back what is
   truly the owner's: payments, administrator rights on their machines, settings in external consoles (Dropbox
   App Console, GitGuardian, Google), and anything a safety rule reserves for a person.
2. **Test before saying "done", like a software tester, with real data.** Every function, boundary values, invalid
   input, error paths, and a real end-to-end run on a live-like but isolated setup (the owner's real Dropbox links,
   a separate data folder). Not only unit tests with fakes. Check the UI in a browser (desktop and phone width,
   light and dark). The owner must never be the one who finds the bugs.
3. **Deeper, not bigger.** Before any requirement or change: (1) redefine the problem and its hidden assumptions;
   (2) start from raw records (source PDFs, logs, job tables) with numbers; (3) score every option, improve anything
   under 9.5/10; (4) two independent proofs for each key conclusion; (5) proof beyond the owner and Claude; (6) then
   rewrite the requirement and do it. Prefer finishing and stabilising over adding scope. Find the **root cause**.
4. **Delivery:** work on a branch, open a PR, merge it yourself once all CI checks are green (no approval needed).
   Never push to `main` directly, never force-push.
5. **Iron rule — the source is read-only.** Never add, change or delete anything in an input folder (e.g. Dropbox
   `/2025`, `/AS 3500`, anyone's shared link). Writes go only to the chosen output folder. The code enforces this
   (read-only Dropbox role for input, output must lie outside the input); keep it that way.
6. **No secrets in the repository.** No keys, tokens, passwords or real link keys in code, tests or docs; tests make
   their own values (see `web/playwright.config.ts`). gitleaks runs in CI on every commit of a PR. Never send the
   owner's e-mail address or personal data to outside services.
7. **Licences:** the company is licensed for this content. Copy-restricted PDFs are read (text layer, checked against
   page images; scans by OCR). Licence stamps are recorded, never block publishing. Do not break real DRM. A vendor's
   "This document has expired" panel is a licence mark too: the text layer is read and the notice is recorded in the
   result's `licence:` line (owner, 2026-11-30). Stamps and the licensee's name never go into the published text.
8. **Every file is distilled and published.** The system is responsible for every file it is given: a file with
   the same content, or the same edition, as another one under a different name is distilled and published like
   any other. Never skip or hold back a file because another copy "covers" it; edition and duplicate detection are
   information only (2026-11-28). Exception (owner, 2026-12-01): drawings (labels of one project, no clauses) and pictures whose OCR
   engines agree on under 50 % are distilled but not published to the library: chat tools would take a project's
   numbers for rules or read garbage. They show in grey, not as problems.
9. **The threshold is about accuracy only** (owner, 2026-11-29). Number differences and rule checks are places a
   person may look at in Compare & review; they cost accuracy but never hold a file whose accuracy meets the threshold.
10. Free / open-source components only; use the best-rated existing component for each job rather than writing one.
11. Reply to the owner in Chinese; code, commits and docs in English.
13. **Who tests what** (owner, 2026-11-30): real-data runs and checking in the owner's browser use the owner's Claude
    allowance, so the owner does them on the local system (http://127.0.0.1:8000, room `4e30877a94`) and reports what
    goes wrong. Claude develops, analyses requirements and writes automated tests (unit, integration, a small
    deterministic script on a sample), fixes what the owner reports, and checks a real file only when a report needs
    it. No long-running real-data rehearsals, no polling, no pasting large outputs; a check that must run long is a
    script that prints a short summary. Never restart production (the start script) while the owner may be running:
    merge, and say that the owner updates when idle.
12. **What the library is for** (owner, 2026-11-30): the distilled Markdown is a knowledge base that Grok and other chat
    tools search. What matters most is that the tool finds the exact clause **fast and completely** (no omissions) with
    a citation anyone can trace; about 99 % text accuracy is enough, not perfection. Decide file layout, front matter
    and the skill by what makes retrieval faster and more complete, and measure it in Grok (time, steps, correct
    figure, correct clause and table, format), not by OCR scores. Good answers must accumulate (verified answers, see
    `docs/KB_PLAN.md`) without letting wrong ones in. Scans are read with RapidOCR + Tesseract inside Docker: no local
    OCR service, no extra engine. A scan's percentage is the two engines' agreement, never an error rate. A scan is not judged by the accuracy threshold: agreement ≥ 80 % counts as reached and is published with the
   rest; below 80 % (blank, photo, broken scan) waits for a person. A fixed "99 %" per scan was rejected: it is a
   sample measurement, not a per-file figure, and would let a broken scan through (owner, 2026-11-30).

## 3. Where it runs

- **Production: the Mac mini (Docker), from 2026-11-29 the only production machine; the old Mac is stopped.** It runs
  from its own clone `~/fidelity` (never develop there: the start script switches to `main` and stashes changes);
  development is in `~/Documents/Dev/fidelity`. Both folders are named `fidelity`, so they share the Docker volumes.
  One click: `deploy/mac/Fidelity-Docker-启动.command` (pulls `main`,
  builds for the Mac's own chip, starts the container, opens http://127.0.0.1:8000). Stop:
  `Fidelity-Docker-停止.command`. Data lives in the Docker volumes `fidelity-data` and `fidelity-appdata`; daily
  backups are also copied to `~/FidelityBackups`. After a merge the owner double-clicks the start script to update.
- **Development:** on the Mac mini (from 2026-11-27). Run the app natively for development and tests
  (`deploy/mac/install.sh`, `deploy/mac/run.sh`, or backend `uvicorn` + `npm run dev`), keep the Docker instance for
  real use. Use a separate data folder for test servers: `FIDELITY_DATA_DIR=<folder>` gives a server (and the runs
  it starts) its own settings, users, rooms and work files, i.e. a brand-new installation.
- The old Windows VM is no longer a deployment target (`deploy/windows/` is kept for reference).

## 4. Code map

- `backend/app/` — FastAPI. `distill/` the pipeline (triage → text-layer extraction or OCR → structure → verify →
  publish; `sync.py` is the run, `scan.py`/`ocr.py` OCR, `verify.py` the checks, `scoring.py` accuracy),
  `jobs/` queue, capacity, rooms (`rooms.py`), page compare (`page_review.py`), `api/` routes, `auth/`, `ai/`.
- `web/src/` — React + antd. `pages/DistillPage.tsx` (rooms), `pages/ReviewPage.tsx` (compare & review),
  `components/RoomFiles.tsx`, `FixDrawer.tsx`, locales in `locales/zh.json` / `en.json` (every visible text in both).
- Tests: `backend/tests` (pytest; SQLite and PostgreSQL in CI), `web/src/test` (vitest), `web/e2e` (Playwright,
  accessibility and phone/tablet/desktop). CI also builds the Docker image and distils text, copy-restricted and
  scanned PDFs inside it as a new installation (`backend/scripts/docker_distill_e2e.py`).

## 5. Things learned the hard way

- Test as a **new installation**: a setting that exists only on the developer's machine hid a bug that failed every
  file on the Mac (2026-11-26). Default values in code must be the owner's decisions.
- In Docker read memory as `MemAvailable` and respect cgroup limits (`jobs/capacity.py`); "free" memory made the Mac
  read one file at a time.
- An x86 image on Apple silicon is several times slower; the start script builds natively and the page warns.
- Runs must carry on, not start again: finished files are skipped, downloads resume (HTTP Range), OCR pages are kept
  per page (`<cache>/ocr-pages/<hash>.jsonl`).
- SQL must work on SQLite and PostgreSQL (no `IS` between columns, no two-argument `MAX`).
- A value that looks like a key in a test (even a Dropbox `rlkey`) fails gitleaks; use dummy values.
- Node is pinned in `web/.nvmrc` (24, the LTS) for CI, Docker and development. Node 24+ fetch rejects jsdom's
  AbortSignal and Node 25+ hides jsdom's localStorage; `web/src/test/jsdom-env.ts` and `vite.config.ts` handle both
  (2026-11-29).
- A fake of a third-party SDK must keep the SDK's real rules, or the fake hides the bug: the Dropbox fake had no PKCE
  verifier, so one-click connect passed every test and failed every real connection. Prefer the real SDK with only
  the network call replaced (`test_storage_setup.py`, 2026-11-29).
- Before calling a file "below", look at the source page: of 5 AS 5601 files below 99 % (2026-11-29) none was the
  source's fault — a checker false alarm (upright axis labels stored one digit per line), a rule the owner had
  already overruled (number guard), and four extraction defects (a full-page expiry panel taken for a note box, table
  lines written twice, lettered clauses 1.8.11A, licence stamps along the page edge). Score each fix on the real PDFs.
- A scan's accuracy is the two OCR engines' agreement, so a blind checking engine looks like a bad scan: Debian's
  Tesseract 5.3 (Docker) skips ruled tables in --psm 3 (84 words where RapidOCR read 545), which made AS/NZS
  5601.1:2022 score 79.6 %. Compare the engines' word counts before blaming the text (2026-11-30).
- A right figure can come from the wrong table: asked for the test time of a vacuum drainage pipe, Grok gave 23 min
  from the air-test table of ordinary drainage (3 kPa) because the same cell reads 23 in the vacuum table (1 kPa).
  Check the cited clause and table against the question's subject, not only the number (2026-11-30).
- macOS runs scripts with bash 3.2: under `set -u` a `$NAME` followed directly by Chinese text fails ("unbound
  variable"); write `${NAME}` (checked by `backend/tests/test_deploy_scripts.py`, 2026-11-29).

## 6. Open items (2026-11-29)

- Verify on the owner's Mac after updating: OCR speed per page, several files read at once, the emulation warning.
- Done 2026-11-29: both Dropbox redirect URIs (`http://127.0.0.1:8000/…/storage/dropbox/callback` and the
  `localhost` one) are registered on the app `fidelity-distill-forrest`. The connect page should still name the URI to
  register (as the Google one does) — open UI item.
- A few server error messages are still English only.
- GitGuardian: an old commit holds the former fixed e2e test password (a throw-away test database); the owner closes
  the incident as a test credential.
- Remaining P1/P2 items: see `docs/REQUIREMENTS_V3.md`.

## 7. Release number (owner, 2026-11-30)

The version lives in `backend/VERSION` (semantic versioning `MAJOR.MINOR.PATCH`, first release 1.0.1) and is shown at the
bottom of the overview page next to the build (commit). **Every PR that reaches `main` raises it in the same PR**: PATCH
for fixes, MINOR for new features, MAJOR for changes that need the owner to do something (data migration, new setup).
