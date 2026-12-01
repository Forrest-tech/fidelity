"""Listing the input folder with several folders at a time (2026-12-01: 1,615 files in about a thousand folders took
6.3 minutes one folder after the other, at the start and again at the end of a run)."""
import datetime
import threading
import time

import dropbox
import pytest

from app.distill import dropbox_io as D


def _file(name, i):
    return dropbox.files.FileMetadata(name=name, id=f"id:{i}", rev=f"015a{i:06d}", size=i, content_hash=f"{i:064d}",
                                      server_modified=datetime.datetime(2026, 1, 1))


def _folder(name):
    return dropbox.files.FolderMetadata(name=name, id="id:f" + name)


class FakeDbx:
    """A tree of 40 folders with 3 files each; the root and one folder come in two pages. Every call takes 20 ms."""

    def __init__(self):
        self.calls, self.inflight, self.peak, self.lock = 0, 0, 0, threading.Lock()
        self.tree = {"": [_folder(f"d{i}") for i in range(40)] + [_file("top.pdf", 0)]}
        for i in range(40):
            self.tree[f"/d{i}"] = [_file(f"a{i}.pdf", i + 1), _file(f"b{i}.pdf", i + 100), _file(f"c{i}.pdf", i + 200)]
        self.tree["/d3"].append(_folder("deep"))
        self.tree["/d3/deep"] = [_file("deep.pdf", 999)]

    def _call(self, entries, cursor=None):
        with self.lock:
            self.calls += 1
            self.inflight += 1
            self.peak = max(self.peak, self.inflight)
        time.sleep(0.02)
        with self.lock:
            self.inflight -= 1
        return entries

    def files_list_folder(self, path, shared_link=None):
        entries = self.tree[path]
        if path == "" and len(entries) > 10:                           # the root comes in two pages
            self._call(entries)
            return type("R", (), {"entries": entries[:10], "has_more": True, "cursor": "root"})()
        self._call(entries)
        return type("R", (), {"entries": entries, "has_more": False, "cursor": None})()

    def files_list_folder_continue(self, cursor):
        self._call([])
        return type("R", (), {"entries": self.tree[""][10:], "has_more": False, "cursor": None})()


def test_the_parallel_listing_finds_exactly_what_the_sequential_one_finds_and_is_faster(monkeypatch):
    link = "https://www.dropbox.com/scl/fo/abc/def?rlkey=k"
    seq_dbx = FakeDbx()
    t = time.time()
    sequential = {f["rel"]: f for f in D.list_shared_folder(seq_dbx, link)}
    t_seq = time.time() - t
    monkeypatch.setattr(D, "LIST_THREADS", 8)
    par_dbx = FakeDbx()
    t = time.time()
    parallel = D.snapshot(par_dbx, link)
    t_par = time.time() - t
    assert parallel == dict(sorted(sequential.items())) and len(parallel) == 1 + 40 * 3 + 1
    assert par_dbx.calls == seq_dbx.calls                              # the same questions are asked, no more
    assert par_dbx.peak > 1 and t_par < t_seq / 2                       # several folders at once


def test_an_error_in_one_folder_stops_the_listing_as_before(monkeypatch):
    class Boom(FakeDbx):
        def files_list_folder(self, path, shared_link=None):
            if path == "/d7":
                raise RuntimeError("folder gone")
            return super().files_list_folder(path, shared_link)
    with pytest.raises(RuntimeError, match="folder gone"):
        D.snapshot(Boom(), "https://www.dropbox.com/scl/fo/abc/def?rlkey=k")
