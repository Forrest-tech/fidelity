# -*- coding: utf-8 -*-
"""The two rules every PR keeps, checked in CI (docs/BASELINE.md, CLAUDE.md §7).

1. `backend/VERSION` is above the one on the base branch (1.0.39 was merged with the file still at 1.0.38).
2. A PR that changes the program (backend/app, web/src, deploy) edits docs/BASELINE.md, or its description says
   "Baseline: unchanged" (a bug fix brings the system back to the baseline and leaves the file as it is).

Usage: check_pr_rules.py --base-version 1.0.38 --head-version 1.0.40 --changed files.txt --body body.txt
Prints one line per rule and exits 1 when a rule is broken."""
from __future__ import annotations

import argparse
import re
import sys

PROGRAM = ("backend/app/", "web/src/", "deploy/")
BASELINE = "docs/BASELINE.md"
# its own line, as plain text or as a ticked box ("- [x] Baseline: unchanged"); an unticked box does not count
UNCHANGED = re.compile(r"^\s*(?:[-*]\s*)?(?:\[[xX]\]\s*)?baseline\s*:\s*unchanged\b", re.IGNORECASE | re.MULTILINE)


def _v(s: str) -> tuple:
    m = re.fullmatch(r"\s*(\d+)\.(\d+)\.(\d+)\s*", s or "")
    if not m:
        raise ValueError(f"not a version: {s!r}")
    return tuple(int(x) for x in m.groups())


def check(base_version: str, head_version: str, changed: list, body: str) -> list:
    """The broken rules, as sentences a person can act on (empty: all kept)."""
    out = []
    try:
        if _v(head_version) <= _v(base_version):
            out.append(f"backend/VERSION is {head_version.strip()}, not above main's {base_version.strip()}: raise it "
                       "(PATCH fix, MINOR feature, MAJOR owner action)")
    except ValueError as e:
        out.append(f"backend/VERSION: {e}")
    program = [f for f in changed if f.startswith(PROGRAM)]
    if program and BASELINE not in changed and not UNCHANGED.search(body or ""):
        out.append(f"{len(program)} program file(s) changed but {BASELINE} did not: edit the behaviour's line, or "
                   "write 'Baseline: unchanged' in the PR description when the fix only restores the baseline")
    return out


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--base-version", required=True)
    a.add_argument("--head-version", required=True)
    a.add_argument("--changed", required=True, help="file with one changed path per line")
    a.add_argument("--body", required=True, help="file with the PR description")
    o = a.parse_args(argv)
    with open(o.changed, encoding="utf-8") as f:
        changed = [ln.strip() for ln in f if ln.strip()]
    with open(o.body, encoding="utf-8") as f:
        body = f.read()
    broken = check(o.base_version, o.head_version, changed, body)
    for b in broken:
        print(f"FAIL  {b}")
    if not broken:
        print(f"ok  version {o.head_version.strip()} > {o.base_version.strip()}; baseline rule kept")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
