# -*- coding: utf-8 -*-
"""Which code this server runs: the git commit it was built from.

2026-11-28: the owner saw an old label on the Mac and neither of us could tell whether the Mac had the update.
The page now shows the commit. In Docker it is passed in at build time (FIDELITY_COMMIT, set by the Mac start
script); a server run from a git checkout reads it from git."""
import os
import subprocess
from functools import lru_cache


@lru_cache(maxsize=1)
def commit() -> str:
    v = (os.environ.get("FIDELITY_COMMIT") or "").strip()
    if v and v != "unknown":
        return v[:12]
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


@lru_cache(maxsize=1)
def release() -> str:
    """The release number (semantic versioning, MAJOR.MINOR.PATCH) from backend/VERSION: the one place it is set.
    Every change that reaches the owner's Mac raises it (2026-11-30)."""
    try:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "VERSION")
        return open(path, encoding="utf-8").read().strip() or "unknown"
    except OSError:
        return "unknown"
