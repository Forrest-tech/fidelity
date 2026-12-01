# -*- coding: utf-8 -*-
"""Incremental processing ledger (spec F-17).

Records, per source file, what was distilled from which content hash with which
pipeline version. A re-run skips files whose hash and versions are unchanged; a changed
file is re-distilled; a file that disappeared from the source is only *reported* -
published files are never touched without administrator confirmation.
The ledger lives in Fidelity's own work folder, never in the knowledge base.
"""
from __future__ import annotations

import datetime as _dt
import json
import os


class locked:
    """An exclusive lock on `path` + '.lock' between processes (POSIX); a no-op where there is none."""

    def __init__(self, path: str):
        self.path = path + ".lock"
        self.f = None

    def __enter__(self):
        try:
            import fcntl
        except ImportError:                                   # pragma: no cover - Windows is no deployment target
            return self
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.f = open(self.path, "a+")
        fcntl.flock(self.f.fileno(), fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        if self.f:
            import fcntl
            fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
            self.f.close()
        return False


class Ledger:
    def __init__(self, path: str, source_key: str):
        self.path = path
        self.key = source_key
        self.data = {}
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except FileNotFoundError:
            pass
        self.docs = self.data.setdefault(source_key, {})

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)       # atomic: an interrupted run never leaves a half-written ledger

    def record(self, rel: str, content_hash: str, pipeline: str, verdict: str, dest: str = "", files: int = 0):
        entry = {"content_hash": content_hash, "pipeline": pipeline, "verdict": verdict, "dest": dest, "files": files,
                 "at": _dt.datetime.now().astimezone().isoformat(timespec="seconds")}
        self.docs[rel] = entry
        # Several runs may write one ledger at once (two rooms publishing to one library, a run beside a publish):
        # under a lock, read what is on disk now, add this entry, write. Saving the copy read at the start dropped
        # the other run's entries.
        with locked(self.path):
            try:
                with open(self.path, encoding="utf-8") as f:
                    disk = json.load(f)
            except (FileNotFoundError, ValueError):
                disk = {}
            disk.setdefault(self.key, {})[rel] = entry
            self.data = disk
            self.docs = disk[self.key]
            self.save()

    def up_to_date(self, rel: str, content_hash: str, pipeline: str) -> bool:
        e = self.docs.get(rel)
        return bool(e and e["content_hash"] == content_hash and e["pipeline"] == pipeline
                    and e["verdict"] in ("PASS", "SKIP"))

    def removed(self, current_rels) -> list:
        """Documents recorded earlier that are no longer in the source (renamed or deleted)."""
        cur = set(current_rels)
        return sorted(r for r in self.docs if r not in cur)
