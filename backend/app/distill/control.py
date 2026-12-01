# -*- coding: utf-8 -*-
"""What a person asks of a run while it goes (owner, 2026-11-30): files put aside ("paused") so the long ones wait
until the others are done.

The web server writes the room's list of paused files to a small JSON file; the run reads it between steps, and a
reader reads it between two OCR pages, so a long scan stops within a page. Pages already read stay in the OCR page
store, so a file that is continued later starts where it stopped."""
from __future__ import annotations

import json
import os

ENV = "FIDELITY_CONTROL"          # the path, inherited by the run's reader processes
_current = {"rel": None}


class Parked(Exception):
    """The file being read was paused by a person: stop it here; it is taken up again when continued."""


def path() -> str | None:
    return os.environ.get(ENV) or None


def read(p: str | None = None) -> set:
    """The paused files (room-relative paths, "/Folder/x.pdf"). An unreadable or missing file means none."""
    p = p or path()
    if not p:
        return set()
    try:
        with open(p, encoding="utf-8") as f:
            return set(json.load(f).get("parked") or [])
    except (OSError, ValueError, AttributeError):
        return set()


def _load(p: str) -> dict:
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write(p: str, parked=None, points=None) -> None:
    """Change what is given (the paused files, the cores the run may use) and keep the rest."""
    d = _load(p)
    if parked is not None:
        d["parked"] = sorted(parked)
    if points is not None:
        d["points"] = int(points)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, p)                                       # a reader never sees half a file


def points(p: str | None = None) -> int | None:
    """How many cores a person lets the running run use now, or None (it keeps what it was given)."""
    v = _load(p or path() or "").get("points")
    return int(v) if isinstance(v, (int, float)) and v > 0 else None


def reading(rel: str | None) -> None:
    """The file this reader process works on now."""
    _current["rel"] = rel


def check() -> None:
    """Raise Parked when the file this reader works on was paused. Called between two OCR pages."""
    rel = _current["rel"]
    if rel and rel in read():
        raise Parked(rel)
