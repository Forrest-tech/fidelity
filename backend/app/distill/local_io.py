# -*- coding: utf-8 -*-
"""A folder on this computer as a room's input (owner, 2026-12-01: a folder downloaded from OneDrive, read from disk).

Read-only by construction: in Docker the Mac's home folder is mounted read-only at the same path
(docker-compose.yml, `FIDELITY_LOCAL_HOST_DIR`), so `/Users/<name>/Documents/...` typed on the page is the same path
inside the container and nothing can write to it. Only folders under `FIDELITY_LOCAL_ROOTS` (colon-separated; the
mount in Docker, the home folder in a native run) are accepted, so a path cannot reach the system's own files.

A file's content hash is Dropbox's content hash (`run.dropbox_content_hash`): the same document reached from Dropbox
or from disk is recognised as the same, so its earlier results and OCR pages are reused.
"""
from __future__ import annotations

import os
import shutil

from . import run as R

PREFIX = "local:"


def roots() -> list[str]:
    """The folders local inputs may be taken from (real paths, no trailing slash)."""
    raw = os.environ.get("FIDELITY_LOCAL_ROOTS")
    if raw is None:
        raw = "" if os.path.exists("/.dockerenv") else os.path.expanduser("~")   # Docker: only what is mounted
    out = []
    for p in raw.split(":"):
        p = p.strip()
        if p and os.path.isdir(p):
            out.append(os.path.realpath(p).rstrip("/") or "/")
    return out


def _path(link: str) -> str:
    v = (link or "").strip()
    return v[len(PREFIX):] if v.startswith(PREFIX) else v


def is_local(link: str) -> bool:
    """A path under one of the local roots (written plainly, or as local:/path)."""
    p = _path(link)
    if not p.startswith("/") or ".." in p.split("/"):
        return False
    real = os.path.realpath(p)
    return any(real == r or real.startswith(r + "/") for r in roots())


def available() -> bool:
    """Whether any folder of this computer is shared with Fidelity at all."""
    return bool(roots())


def folder(link: str) -> str:
    """The real folder a local link names; ValueError when it is not one that may be read."""
    p = _path(link)
    if not is_local(link):
        if not roots():
            raise ValueError("no folder of this computer is shared with Fidelity: restart it with the start script "
                             "(Fidelity-Docker-启动.command)")
        raise ValueError(f"not in the folders Fidelity may read ({', '.join(roots())}): {p[:120]}")
    real = os.path.realpath(p)
    if not os.path.isdir(real):
        raise ValueError(f"there is no folder at {p[:160]}")
    return real


def _visible(name: str) -> bool:
    return not name.startswith(".") and name not in ("__MACOSX", "Thumbs.db", "desktop.ini")


def walk(root: str):
    """(relative path, absolute path, os.stat) of every visible file under root, in a stable order."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if _visible(d))
        for name in sorted(filenames):
            if not _visible(name):
                continue
            full = os.path.join(dirpath, name)
            try:
                st = os.stat(full)
            except OSError:
                continue
            if not os.path.isfile(full):
                continue
            yield "/" + os.path.relpath(full, root).replace(os.sep, "/"), full, st


class LocalSource:
    provider = "local"

    def __init__(self, link: str):
        self.base = folder(link)
        self.link = PREFIX + self.base
        self.root = ""                               # not a path in a cloud account
        self.label = self.link
        self.name = os.path.basename(self.base) or "local"
        self._hash: dict = {}                        # (path, size, mtime_ns) -> content hash, for this run

    def _content_hash(self, full: str, st) -> str:
        key = (full, st.st_size, st.st_mtime_ns)
        if key not in self._hash:
            self._hash[key] = R.dropbox_content_hash(full)
        return self._hash[key]

    def snapshot(self) -> dict:
        out = {}
        for rel, full, st in walk(self.base):
            out[rel] = {"rel": rel, "id": rel, "rev": str(st.st_mtime_ns), "size": st.st_size,
                        "content_hash": self._content_hash(full, st)}
        return out

    def _full(self, rel: str) -> str:
        full = os.path.realpath(os.path.join(self.base, rel.lstrip("/")))
        if not (full == self.base or full.startswith(self.base + "/")):
            raise ValueError("outside the input folder: " + rel[:120])
        return full

    def download(self, rel, entry, local_path):
        """Copy the file into the run's work folder (the input itself is only read)."""
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        tmp = local_path + ".part"
        shutil.copyfile(self._full(rel), tmp)
        os.replace(tmp, local_path)

    def local_matches(self, local_path, entry) -> bool:
        return os.path.exists(local_path) and R.dropbox_content_hash(local_path) == entry["content_hash"]

    def verify_local(self, local_path, entry) -> bool:
        return R.dropbox_content_hash(local_path) == entry["content_hash"]

    def identity(self, rel, entry) -> dict:
        st = os.stat(self._full(rel))
        return {"id": rel, "rev": str(st.st_mtime_ns), "size": st.st_size}


_HIDDEN_DIRS = {"Library", "Applications", "Public", "node_modules", "__pycache__"}


def subfolders(path: str = "") -> dict:
    """One level of this computer's folders for the page's folder chooser. Without a path: the allowed roots."""
    if not path:
        return {"path": "", "root": "", "parent": None, "folders": [{"name": r, "path": r} for r in roots()]}
    base = folder(path)
    root = next(r for r in roots() if base == r or base.startswith(r + "/"))
    out = []
    try:
        for e in os.scandir(base):
            if e.is_dir(follow_symlinks=False) and _visible(e.name) and e.name not in _HIDDEN_DIRS:
                out.append({"name": e.name, "path": os.path.join(base, e.name)})
    except PermissionError as e:
        raise ValueError(f"this folder cannot be read: {base}") from e
    out.sort(key=lambda f: f["name"].lower())
    parent = os.path.dirname(base)
    return {"path": base, "root": root, "parent": parent if is_local(parent) else "", "folders": out}


def inspect(link: str, limit: int = 20000) -> dict:
    """What a local folder holds, read before it becomes a room's input (the page's "Check")."""
    from .office import SUPPORTED
    base = folder(link)
    files = supported = size = 0
    complete = True
    for rel, _full, st in walk(base):
        files += 1
        size += st.st_size
        supported += rel.lower().endswith(SUPPORTED)
        if files >= limit:
            complete = False
            break
    return {"link": base, "name": os.path.basename(base) or base, "in_account": False, "path": None, "local": True,
            "files": files, "supported": supported, "size_mb": round(size / 1e6, 1), "complete": complete}
