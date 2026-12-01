# -*- coding: utf-8 -*-
"""Archives in the input folder (.zip, .7z, .tar, .tar.gz): the documents inside are distilled like any others.

The WSA 02-2002 Sewerage Code came as a CD image whose five code parts sat in Content/Content.7z; the archive was
listed as "not handled" and the code was missing from the library (2026-12-01). An archive is downloaded into the
run's work folder and unpacked there (the input folder is never written), and each document inside becomes a file of
the run at "<folder of the archive>/<archive name without extension>/<path inside>". The re-check after reading and the
final source check look at the archive itself: when it changes, its documents count as changed.

Safe unpacking: no absolute paths or "..", no links, at most MAX_FILES files and MAX_BYTES unpacked bytes per archive.
A password-protected or broken archive keeps the reason "archive" with what went wrong."""
from __future__ import annotations

import hashlib
import os
import shutil

from . import run as R

ARCHIVE_EXT = (".zip", ".7z", ".tar", ".tar.gz", ".tgz")
MAX_FILES = 5000
MAX_BYTES = 8 * 1024 ** 3


def is_archive(rel: str) -> bool:
    return rel.lower().endswith(ARCHIVE_EXT)


def folder_of(rel: str) -> str:
    """Where an archive's documents appear: next to it, in a folder named like it without the extension."""
    low = rel.lower()
    for ext in sorted(ARCHIVE_EXT, key=len, reverse=True):
        if low.endswith(ext):
            return rel[: -len(ext)]
    return rel


def _safe(name: str) -> str | None:
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts) or name.startswith(("/", "\\")) or ":" in parts[0]:
        return None
    return "/".join(parts)


def unpack(path: str, dest: str) -> list:
    """Unpack the archive at `path` into `dest`; returns the files' paths inside it ("a/b.pdf"). Raises ValueError with
    a reason a person can act on (password, too large, damaged)."""
    os.makedirs(dest, exist_ok=True)
    low = path.lower()
    out, total = [], 0

    def take(name, size, write):
        nonlocal total
        rel = _safe(name)
        if rel is None:
            return
        total += size or 0
        if len(out) >= MAX_FILES or total > MAX_BYTES:
            raise ValueError("the archive holds more than this system unpacks at once (5,000 files or 8 GB)")
        target = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        write(target)
        out.append(rel)

    if low.endswith(".zip"):
        import zipfile
        try:
            with zipfile.ZipFile(path) as z:
                for i in z.infolist():
                    if i.is_dir():
                        continue
                    if i.flag_bits & 0x1:
                        raise ValueError("the archive is protected by a password")

                    def w(t, i=i):
                        with z.open(i) as s, open(t, "wb") as d:
                            shutil.copyfileobj(s, d)
                    take(i.filename, i.file_size, w)
        except zipfile.BadZipFile as e:
            raise ValueError(f"the archive is damaged: {e}") from e
    elif low.endswith(".7z"):
        import py7zr
        try:
            with py7zr.SevenZipFile(path) as z:
                if z.needs_password():
                    raise ValueError("the archive is protected by a password")
                # read into memory and written here, in batches: py7zr's own extract takes a Windows file marked as a
                # reparse point (attribute 0x400) for a symbolic link and fails on it (four of WSA 02's five parts)
                from py7zr.io import BytesIOFactory
                wanted = [(i.filename, i.uncompressed or 0) for i in z.list() if not i.is_directory and _safe(i.filename)]
                batch, size = [], 0
                for k, (name, n) in enumerate(wanted):
                    batch.append(name)
                    size += n
                    if size >= 512 * 1024 ** 2 or k == len(wanted) - 1:
                        z.reset()
                        fac = BytesIOFactory(limit=MAX_BYTES)
                        z.extract(targets=batch, factory=fac)
                        for key, prod in fac.products.items():
                            nm = next((b for b in batch if key == b or key.endswith("/" + b)), None)
                            if nm:
                                prod.seek(0)
                                data = prod.read()
                                take(nm, len(data), lambda t, data=data: open(t, "wb").write(data))
                        batch, size = [], 0
        except py7zr.exceptions.PasswordRequired as e:
            raise ValueError("the archive is protected by a password") from e
        except py7zr.exceptions.Bad7zFile as e:
            raise ValueError(f"the archive is damaged: {e}") from e
    else:
        import tarfile
        try:
            with tarfile.open(path) as t:
                for m in t.getmembers():
                    if not m.isfile():                 # no links, devices or folders
                        continue

                    def w(target, m=m):
                        with t.extractfile(m) as s, open(target, "wb") as d:
                            shutil.copyfileobj(s, d)
                    take(m.name, m.size, w)
        except tarfile.TarError as e:
            raise ValueError(f"the archive is damaged: {e}") from e
    return out


class ArchiveSource:
    """The input folder with its archives opened: the documents inside are listed as files of their own."""

    def __init__(self, inner, work: str, supported: tuple, log=print):
        self.inner, self.work, self.supported, self.log = inner, work, supported, log
        self.opened = {}          # archive rel -> {"key": (id, rev), "members": {rel: entry}, "count": n} or {"error": ...}

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def _open(self, rel, entry, retry):
        key = (entry.get("id"), entry.get("rev"), entry.get("content_hash"))
        have = self.opened.get(rel)
        if have and have.get("key") == key:
            return have
        tag = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16]
        base = os.path.join(self.work, "archives", tag)
        lp = os.path.join(base, "archive" + os.path.splitext(rel)[1].lower())
        os.makedirs(base, exist_ok=True)
        if not (os.path.exists(lp) and self.inner.local_matches(lp, entry)):
            self.log(f"  download archive ({(entry.get('size') or 0) / 1e6:.1f} MB)  [{rel.rsplit('/', 1)[-1]}]")
            retry(lambda: self.inner.download(rel, entry, lp), "download")
        files = os.path.join(base, "files")
        shutil.rmtree(files, ignore_errors=True)
        try:
            names = unpack(lp, files)
        except ValueError as e:
            self.opened[rel] = {"key": key, "error": str(e)}
            return self.opened[rel]
        members = {}
        for name in names:
            if not name.lower().endswith(self.supported) or is_archive(name):
                continue
            p = os.path.join(files, *name.split("/"))
            members[f"{folder_of(rel)}/{name}"] = {
                "id": f"{entry.get('id')}#{name}", "rev": entry.get("rev"), "size": os.path.getsize(p),
                "content_hash": R.dropbox_content_hash(p), "archive": rel, "local": p}
        self.log(f"  unpacked {len(names)} file(s), {len(members)} document(s)  [{rel.rsplit('/', 1)[-1]}]")
        self.opened[rel] = {"key": key, "members": members, "count": len(names), "entry": entry}
        return self.opened[rel]

    def expand(self, listing: dict, retry) -> dict:
        """The listing with the documents of every archive added (the archives themselves stay listed)."""
        out = dict(listing)
        for rel, entry in listing.items():
            if is_archive(rel):
                out.update(self._open(rel, entry, retry).get("members") or {})
        return out

    def snapshot(self):
        from .sync import _retry
        return self.expand(self.inner.snapshot(), _retry)

    def download(self, rel, entry, lp):
        if entry.get("local"):
            os.makedirs(os.path.dirname(lp), exist_ok=True)
            shutil.copyfile(entry["local"], lp)
            return
        return self.inner.download(rel, entry, lp)

    def local_matches(self, lp, entry):
        if entry.get("local"):
            return os.path.exists(lp) and R.dropbox_content_hash(lp) == entry["content_hash"]
        return self.inner.local_matches(lp, entry)

    def verify_local(self, lp, entry):
        if entry.get("local"):
            return R.dropbox_content_hash(lp) == entry["content_hash"]
        return self.inner.verify_local(lp, entry)

    def identity(self, rel, entry):
        if not entry.get("archive"):
            return self.inner.identity(rel, entry)
        arch = entry["archive"]
        now = self.inner.identity(arch, self.opened.get(arch, {}).get("entry") or {})
        was = self.opened.get(arch, {}).get("key") or (None, None, None)
        if (now.get("id"), now.get("rev")) == was[:2]:
            return {"id": entry["id"], "rev": entry["rev"], "size": entry["size"]}
        return now                                   # the archive changed: so did the documents in it

    def status(self, rel) -> dict | None:
        """For the listing: what became of an archive."""
        return self.opened.get(rel)
