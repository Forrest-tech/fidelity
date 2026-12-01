## What and why

<!-- One or two lines. Name the baseline IDs this touches, e.g. PUB-4. -->

## Baseline (docs/BASELINE.md)

<!-- Tick one. CI checks it when the PR changes backend/app, web/src or deploy. -->
- [ ] Baseline: unchanged (a bug fix that brings the system back to its baseline line, or no behaviour change)
- [ ] Baseline: changed — the line is edited in docs/BASELINE.md; the old wording is in "Replaced" with the owner's reason

## Checks

- [ ] `backend/VERSION` raised (PATCH fix, MINOR feature, MAJOR owner action) — CI checks it
- [ ] Tested as a new installation; boundary values and error paths; UI checked at desktop and phone width, light and dark
- [ ] New standing rule from the owner written into CLAUDE.md in this PR
