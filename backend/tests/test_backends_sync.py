"""Sync through any storage backend (Dropbox, Google Drive, mixed) and the Google Drive adapter."""
import itertools
import re

import pytest

from app.distill import backends as B
from app.distill import dropbox_io as D
from app.distill import gdrive_io as G
from app.distill import sync as SY


# ------------------------------------------------------------------ fake backends for the sync flow
class MemStore:
    def __init__(self):
        self.files = {}

    def upload(self, path, data):
        self.files[path] = data

    def move(self, src, dst):
        moved = {k: v for k, v in self.files.items() if k == src or k.startswith(src.rstrip("/") + "/")}
        if not moved:
            raise FileNotFoundError(src)
        for k, v in moved.items():
            del self.files[k]
            self.files[dst + k[len(src):]] = v

    def delete(self, path):
        for k in [k for k in self.files if k == path or k.startswith(path.rstrip("/") + "/")]:
            del self.files[k]

    def list(self, path):
        return {k: len(v) for k, v in self.files.items() if k == path or k.startswith(path.rstrip("/") + "/")}


class FakeSource:
    provider, root, label, name = "fake", "/src", "fake:/src", "src"

    def __init__(self, docs):
        self.docs = docs                       # rel -> text
        self.change_on_identity = None

    def _entry(self, rel):
        t = self.docs[rel]
        return {"rel": rel, "id": "id" + rel, "rev": str(hash(t) & 0xffff), "size": len(t), "content_hash": "h" + str(hash(t))}

    def snapshot(self):
        return {rel: self._entry(rel) for rel in self.docs}

    def download(self, rel, entry, lp):
        import os
        os.makedirs(os.path.dirname(lp), exist_ok=True)
        v = self.docs[rel]
        open(lp, "wb").write(v if isinstance(v, bytes) else v.encode("utf-8"))

    def local_matches(self, lp, entry):
        return False

    def verify_local(self, lp, entry):
        return True

    def identity(self, rel, entry):
        if self.change_on_identity == rel:
            return {"id": entry["id"], "rev": "changed", "size": entry["size"]}
        return {k: entry[k] for k in ("id", "rev", "size")}


class FakeDest:
    provider, root, stage_root, archive_root = "fake", "/out", "/out_staging", "/out_archive"

    def __init__(self, store):
        self.store = store


@pytest.fixture()
def world(monkeypatch, tmp_path):
    src = FakeSource({"/Guide.md": "# Guide\n\nStep 1 uses 12 mm board.\n", "/Note.md": "# Note\n\nKeep 900 mm clear.\n"})
    store = MemStore()
    monkeypatch.setattr(B, "open_source", lambda link: src)
    monkeypatch.setattr(B, "open_dest", lambda link, s: FakeDest(store))
    import collections                             # tests must not depend on this machine's free disk space
    monkeypatch.setattr(SY.shutil, "disk_usage", lambda p: collections.namedtuple("u", "total used free")(1, 0, 1 << 40))

    def run(*extra):
        return SY.main(["--source-link", "x", "--dest-link", "y", "--work", str(tmp_path / "work"), *extra])
    return src, store, run


def test_publishes_then_skips_unchanged(world):
    src, store, run = world
    assert run() == 0
    assert "/out/src/Guide.md.md" in store.files and "/out/src/Note.md.md" in store.files
    assert b"12 mm board" in store.files["/out/src/Guide.md.md"]
    before = dict(store.files)
    assert run() == 0
    assert store.files == before                            # unchanged sources: nothing re-published


def test_dry_run_uploads_nothing(world):
    _, store, run = world
    assert run("--dry-run") == 0 and store.files == {}


def test_source_changed_during_the_run_stops_it(world):
    src, store, run = world
    src.change_on_identity = "/Guide.md"
    with pytest.raises(SystemExit, match="SOURCE CHANGED"):
        run()


def test_rollback_restores_the_previous_version(world, capsys):
    src, store, run = world
    run()
    src.docs["/Guide.md"] = "# Guide\n\nStep 1 uses 16 mm board.\n"
    run()
    assert b"16 mm" in store.files["/out/src/Guide.md.md"]
    stamp = re.findall(r"--rollback (\d{8}-\d{6})", capsys.readouterr().out)[-1]
    run("--rollback", stamp)
    assert b"12 mm" in store.files["/out/src/Guide.md.md"]


def test_provider_is_chosen_from_the_link(monkeypatch):
    monkeypatch.setattr(B, "GDriveSource", lambda link: ("gdrive", link))
    monkeypatch.setattr(B, "DropboxSource", lambda link: ("dropbox", link))
    assert B.open_source("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp")[0] == "gdrive"
    assert B.open_source("gdrive:1AbCdEfGhIjKlMnOp")[0] == "gdrive"
    assert B.open_source("/2025")[0] == "dropbox"
    assert B.open_source("https://www.dropbox.com/scl/fo/x/y?rlkey=1")[0] == "dropbox"


# ------------------------------------------------------------------ an in-memory Google Drive
class FakeDrive:
    def __init__(self):
        self.items = {}
        self.ids = (f"id{i:012d}" for i in itertools.count())

    def add(self, name, parent, mime="text/plain", **kw):
        fid = next(self.ids)
        self.items[fid] = {"id": fid, "name": name, "mimeType": mime, "parents": [parent] if parent else [],
                           "trashed": False, **kw}
        return fid

    def files(self):
        return self

    def _ex(self, value):
        return type("Req", (), {"execute": lambda s: value})()

    def list(self, q, **kw):
        parent = re.search(r"'([^']+)' in parents", q).group(1)
        name = re.search(r"name = '((?:[^'\\]|\\.)*)'", q)
        folder = "mimeType = '" + G.FOLDER + "'" in q
        res = [f for f in self.items.values() if parent in f["parents"] and not f["trashed"]
               and (not name or f["name"] == name.group(1).replace("\\'", "'"))
               and (not folder or f["mimeType"] == G.FOLDER)]
        return self._ex({"files": [dict(f) for f in res]})

    def get(self, fileId, **kw):
        return self._ex(dict(self.items[fileId]))

    def create(self, body, media_body=None, **kw):
        fid = self.add(body["name"], body["parents"][0], body.get("mimeType", "text/markdown"))
        if media_body is not None:
            self.items[fid]["content"] = media_body._fd.getvalue()
        return self._ex({"id": fid})

    def update(self, fileId, body=None, media_body=None, addParents=None, removeParents=None, **kw):
        f = self.items[fileId]
        if body:
            f.update({k: v for k, v in body.items() if k in ("name", "trashed")})
        if addParents:
            f["parents"] = [p for p in f["parents"] if p != removeParents] + [addParents]
        if media_body is not None:
            f["content"] = media_body._fd.getvalue()
        return self._ex({"id": fileId})


@pytest.fixture()
def drive():
    d = FakeDrive()
    d.root = d.add("My Drive", None, G.FOLDER)
    d.src = d.add("Standards", d.root, G.FOLDER)
    sub = d.add("Fire", d.src, G.FOLDER)
    d.add("NCC.pdf", sub, "application/pdf", md5Checksum="abc123", size="2048", version="7")
    d.add("Memo", d.src, "application/vnd.google-apps.document", version="3")
    d.add("Survey form", d.src, "application/vnd.google-apps.form", version="1")
    d.out = d.add("Distilled", d.root, G.FOLDER)
    return d


def test_folder_links_are_parsed():
    assert G.folder_id("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp?usp=sharing") == "1AbCdEfGhIjKlMnOp"
    assert G.folder_id("https://drive.google.com/drive/u/0/folders/1AbCdEfGhIjKlMnOp") == "1AbCdEfGhIjKlMnOp"
    assert G.folder_id("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOp") == "1AbCdEfGhIjKlMnOp"
    with pytest.raises(ValueError):
        G.folder_id("https://www.dropbox.com/scl/fo/x")


def test_snapshot_walks_folders_and_exports_google_files(drive):
    snap = G.snapshot(drive, drive.src)
    assert set(snap) == {"/Fire/NCC.pdf", "/Memo.docx"}                    # the form is skipped
    assert snap["/Fire/NCC.pdf"]["content_hash"] == "abc123" and snap["/Memo.docx"]["content_hash"] == "rev:3"


def test_store_writes_only_under_its_roots_and_trashes_on_delete(drive):
    st = G.GDriveStore(drive, {"/Distilled": drive.out})
    st.upload("/Distilled/Fire/NCC.pdf.md", b"# NCC")
    st.upload("/Distilled/Fire/NCC.pdf.md", b"# NCC v2")                 # same name: updated, not duplicated
    assert st.list("/Distilled") == {"/Distilled/Fire/NCC.pdf.md": 0}
    f = next(f for f in drive.items.values() if f["name"] == "NCC.pdf.md")
    assert f["content"] == b"# NCC v2"
    with pytest.raises(D.IronRuleViolation):
        st.upload("/Standards/evil.md", b"x")
    st.delete("/Distilled/Fire/NCC.pdf.md")
    assert f["trashed"] is True                                           # recoverable from the Drive trash


def test_move_between_roots(drive):
    stage = drive.add("Distilled_staging", drive.root, G.FOLDER)
    st = G.GDriveStore(drive, {"/Distilled": drive.out, "/Distilled_staging": stage})
    st.upload("/Distilled_staging/run1/a.md", b"a")
    st.move("/Distilled_staging/run1/a.md", "/Distilled/a.md")
    assert st.list("/Distilled") == {"/Distilled/a.md": 0} and st.list("/Distilled_staging/run1") == {}


def test_output_roots_create_siblings_and_refuse_overlap(drive):
    name, dest, stage, archive = G.output_roots(drive, drive.out, [drive.src])
    assert name == "Distilled" and drive.items[stage]["name"] == "Distilled_staging" \
        and drive.items[archive]["parents"] == [drive.root]
    inside = drive.add("out-inside-source", drive.src, G.FOLDER)
    with pytest.raises(D.IronRuleViolation, match="overlap"):
        G.output_roots(drive, inside, [drive.src])
    with pytest.raises(D.IronRuleViolation, match="overlap"):
        G.output_roots(drive, drive.src, [inside])                       # source inside the output


# ------------------------------------------------------------------ network hiccups (a real run died on one SSLEOFError)
def test_a_dropped_connection_is_retried(world, monkeypatch, capsys):
    import requests
    src, store, run = world
    monkeypatch.setattr(SY, "_BACKOFF", (0, 0, 0))
    real, fails = src.download, {"n": 0}

    def flaky(rel, entry, lp):
        if rel == "/Guide.md" and fails["n"] < 2:
            fails["n"] += 1
            raise requests.exceptions.SSLError("EOF occurred in violation of protocol")
        real(rel, entry, lp)
    src.download = flaky
    assert run() == 0
    assert "/out/src/Guide.md.md" in store.files and fails["n"] == 2
    assert "network error, retrying (1/3) download" in capsys.readouterr().out


def test_a_file_that_keeps_failing_is_reported_and_the_run_continues(world, monkeypatch, capsys):
    import json
    import requests
    src, store, run = world
    monkeypatch.setattr(SY, "_BACKOFF", (0, 0, 0))
    real = src.download

    def broken(rel, entry, lp):
        if rel == "/Guide.md":
            raise requests.exceptions.ConnectionError("connection reset")
        real(rel, entry, lp)
    src.download = broken
    assert run() == 0
    assert "/out/src/Note.md.md" in store.files and "/out/src/Guide.md.md" not in store.files
    out = capsys.readouterr().out
    assert "verification: FAIL  (error while reading the file: ConnectionError" in out
    report = json.loads(out[out.rfind("\n{") + 1:])
    guide = next(d for d in report["documents"] if d["source"] == "/Guide.md")
    assert guide["verdict"] == "FAIL" and "connection reset" in guide["error"]
    src.download = real                                     # connection back: the failed file was not
    assert run() == 0 and "/out/src/Guide.md.md" in store.files   # recorded as done, so the next run picks it up


def test_a_file_stopped_by_a_longer_outage_is_tried_again_before_the_run_ends(world, monkeypatch, capsys):
    """2026-11-26, the Mac in Docker: Dropbox could not be reached for minutes; two files failed as 'network dropped'
    while the rest was fine. They are now tried once more at the end of the run."""
    import requests
    src, store, run = world
    monkeypatch.setattr(SY, "_BACKOFF", (0, 0, 0))
    real, calls = src.download, {"n": 0}

    def outage(rel, entry, lp):
        if rel == "/Guide.md":
            calls["n"] += 1
            if calls["n"] <= 4:                                   # the first attempt and its 3 retries all fail
                raise requests.exceptions.ConnectTimeout("Connection to content.dropboxapi.com timed out")
        real(rel, entry, lp)
    src.download = outage
    assert run() == 0
    out = capsys.readouterr().out
    assert "will try again at the end of the run" in out and "trying them once more" in out
    assert "/out/src/Guide.md.md" in store.files and calls["n"] == 5


def test_errors_that_are_not_network_errors_are_not_retried():
    calls = []

    def bad():
        calls.append(1)
        raise ValueError("bad data")
    with pytest.raises(ValueError):
        SY._retry(bad, "x")
    assert len(calls) == 1


def test_stops_cleanly_before_a_download_would_fill_the_disk(world, monkeypatch):
    import collections
    _, store, run = world
    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(SY.shutil, "disk_usage", lambda p: usage(10, 9, 1024))
    with pytest.raises(SystemExit, match="not enough free disk space"):
        run()
    assert store.files == {}


def test_sync_output_survives_stray_surrogates():
    import subprocess
    import sys
    from app.jobs import sync_job as S
    import inspect
    assert "utf-8:backslashreplace" in inspect.getsource(S.handle_sync)
    env = dict(__import__("os").environ, PYTHONIOENCODING="utf-8:backslashreplace")
    out = subprocess.run([sys.executable, "-c", "print('bad \\udcba char')"], env=env, capture_output=True)
    assert out.returncode == 0 and b"\\udcba" in out.stdout


# ------------------------------------------------------------------ per-file events (distillation rooms)
def _events(path):
    import json
    return [json.loads(l) for l in open(path, encoding="utf-8").read().splitlines() if l.strip()]


def test_events_list_every_file_then_report_each_outcome(world, tmp_path):
    _, _, run = world
    ev = str(tmp_path / "e.jsonl")
    assert run("--events", ev) == 0
    evs = _events(ev)
    listing = next(e for e in evs if e["type"] == "listing")
    assert {f["rel"] for f in listing["files"]} == {"/Guide.md", "/Note.md"}
    files = {e["rel"]: e for e in evs if e["type"] == "file"}
    assert set(files) == {"/Guide.md", "/Note.md"}
    assert all(f["outcome"] == "result" and f["accuracy"] is not None for f in files.values())
    assert [e["rel"] for e in evs if e["type"] == "start"] == ["/Guide.md", "/Note.md"]


def test_a_dry_run_needs_no_output_folder(monkeypatch, tmp_path):
    src = FakeSource({"/Guide.md": "# Guide\n\nStep 1 uses 12 mm board.\n"})
    monkeypatch.setattr(B, "open_source", lambda link: src)

    def no_dest(*a, **k):
        raise AssertionError("an output folder must not be opened")
    monkeypatch.setattr(B, "open_dest", no_dest)
    import collections
    monkeypatch.setattr(SY.shutil, "disk_usage", lambda p: collections.namedtuple("u", "total used free")(1, 0, 1 << 40))
    ev = str(tmp_path / "e.jsonl")
    assert SY.main(["--source-link", "x", "--dry-run", "--work", str(tmp_path / "w"), "--events", ev]) == 0
    assert any(e["type"] == "file" and e["outcome"] == "result" for e in _events(ev))
    with pytest.raises(SystemExit):                          # without --dry-run the output is still required
        SY.main(["--source-link", "x", "--work", str(tmp_path / "w2")])


def test_a_file_that_cannot_be_read_is_an_outcome_with_a_reason_not_a_percentage(world, monkeypatch, tmp_path):
    import requests
    src, _, run = world
    monkeypatch.setattr(SY, "_BACKOFF", (0, 0, 0))
    real = src.download

    def broken(rel, entry, lp):
        if rel == "/Guide.md":
            raise requests.exceptions.ConnectionError("connection reset")
        real(rel, entry, lp)
    src.download = broken
    ev = str(tmp_path / "e.jsonl")
    assert run("--events", ev) == 0
    bad = next(e for e in _events(ev) if e["type"] == "file" and e["rel"] == "/Guide.md")
    assert bad["outcome"] == "unprocessable" and bad["reason"] == "network" and bad["accuracy"] is None   # tried again next run


def test_unchanged_files_are_reported_as_unchanged(world, tmp_path):
    _, _, run = world
    assert run() == 0
    ev = str(tmp_path / "e2.jsonl")
    assert run("--events", ev) == 0
    assert {e["rel"] for e in _events(ev) if e["type"] == "unchanged"} == {"/Guide.md", "/Note.md"}


def test_a_room_folder_remembers_results_of_any_quality_so_a_stopped_run_carries_on(world, monkeypatch, tmp_path):
    import requests
    src, store, run = world
    monkeypatch.setattr(SY, "_BACKOFF", (0, 0, 0))
    room = str(tmp_path / "room")
    real = src.download

    def broken(rel, entry, lp):
        if rel == "/Guide.md":
            raise requests.exceptions.ConnectionError("connection reset")
        real(rel, entry, lp)
    src.download = broken
    ev1 = str(tmp_path / "e1.jsonl")
    assert run("--dry-run", "--room-dir", room, "--events", ev1) == 0
    assert {e["rel"] for e in _events(ev1) if e["type"] == "file" and e["outcome"] == "result"} == {"/Note.md"}
    src.download = real                                    # the connection is back
    ev2 = str(tmp_path / "e2.jsonl")
    assert run("--dry-run", "--room-dir", room, "--events", ev2) == 0
    evs = _events(ev2)
    assert {e["rel"] for e in evs if e["type"] == "unchanged"} == {"/Note.md"}      # done before: not redone
    assert {e["rel"] for e in evs if e["type"] == "file" and e["outcome"] == "result"} == {"/Guide.md"}
    assert store.files == {}                               # distill-only: nothing was published


def test_force_redoes_everything_in_a_room(world, tmp_path):
    _, _, run = world
    room = str(tmp_path / "room")
    assert run("--dry-run", "--room-dir", room) == 0
    ev = str(tmp_path / "e.jsonl")
    assert run("--dry-run", "--room-dir", room, "--force", "--events", ev) == 0
    assert {e["rel"] for e in _events(ev) if e["type"] == "file"} == {"/Guide.md", "/Note.md"}


def test_a_dropbox_folder_keeps_the_letter_case_its_owner_gave_it():
    """Dropbox paths are compared lower-case, but the output folder is named after the source as written."""
    from types import SimpleNamespace
    from app.distill import dropbox_io as D

    class Dbx:
        def __init__(self, name=None, fail=False):
            self.name, self.fail = name, fail

        def files_get_metadata(self, path):
            if self.fail:
                raise RuntimeError("offline")
            return SimpleNamespace(name=self.name)
    assert D.display_name(Dbx("AS 3500"), "/as 3500") == "AS 3500"
    assert D.display_name(Dbx("AS 3500"), "/library/as 3500/") == "AS 3500"
    assert D.display_name(Dbx(fail=True), "/as 3500") == "as 3500"           # offline: the run still works
    assert D.display_name(Dbx("Other"), "/as 3500") == "as 3500"             # never a different folder's name


def test_older_downloaded_copies_are_removed_before_a_run_stops_for_disk_space(tmp_path, monkeypatch):
    """A real run stopped with 1.4 GB free while 1.2 GB were old downloaded copies: those go first, oldest first,
    never a file the run still needs, and the run stops only if that is not enough."""
    import collections
    import os
    usage = collections.namedtuple("usage", "total used free")
    work = tmp_path / "work"
    paths = {}
    for i, name in enumerate(("old.pdf", "mid.pdf", "needed.pdf", "new.pdf")):
        p = work / "src" / "AS 3500" / "2003" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 100)
        os.utime(p, (1000 + i, 1000 + i))
        paths[name] = p
    base = 50                                                     # free bytes besides the cached copies
    free = lambda p: usage(1, 0, base + 400 - sum(x.stat().st_size for x in paths.values() if x.exists()))  # noqa: E731
    monkeypatch.setattr(SY.shutil, "disk_usage", free)
    monkeypatch.setattr(SY, "MIN_FREE", 200)
    SY._check_space(str(work), 0, keep=[str(paths["needed.pdf"])])   # needs 200: two oldest copies go
    assert not paths["old.pdf"].exists() and not paths["mid.pdf"].exists()
    assert paths["needed.pdf"].exists() and paths["new.pdf"].exists()
    with pytest.raises(SystemExit, match="not enough free disk space"):
        SY._check_space(str(work), 100, keep=[str(paths["needed.pdf"])])   # needs 500: the needed copy stays
    assert paths["needed.pdf"].exists() and not paths["new.pdf"].exists()


def test_two_files_with_the_same_content_are_both_distilled_and_published(world):
    """2026-11-28, the owner: every file we are given is distilled, also a copy under another name."""
    src, store, run = world
    src.docs["/copy/Guide again.md"] = src.docs["/Guide.md"]
    assert run() == 0
    assert "/out/src/Guide.md.md" in store.files and "/out/src/copy/Guide again.md.md" in store.files
    assert b"12 mm board" in store.files["/out/src/copy/Guide again.md.md"]


def test_an_offline_source_check_is_put_off_and_reading_goes_on(world, monkeypatch, capsys):
    """2026-11-30: offline for 17 minutes, the re-check of a finished file waited for the network inside the run's main
    loop, so every reader sat idle. Now the check is tried quickly, put off to the end of the run, and the other
    files are read meanwhile; at the end it is checked again and the file is published."""
    import requests
    src, store, run = world
    monkeypatch.setattr(SY, "NET_PAUSE", 0)
    monkeypatch.setattr(SY.time, "sleep", lambda s: None)
    waited = []
    monkeypatch.setattr(SY, "_wait_for_network", lambda what: waited.append(what) or True)
    real, calls = src.identity, {"n": 0}

    def offline(rel, entry):
        if rel == "/Guide.md":
            calls["n"] += 1
            if calls["n"] <= 3:                                    # the quick tries all fail
                raise requests.exceptions.ConnectionError("Network is unreachable")
        return real(rel, entry)
    src.identity = offline
    assert run() == 0
    out = capsys.readouterr().out
    assert "will re-check again at the end of the run" in out
    assert waited == []                                            # the main loop never waited for the network
    assert out.index("[/Note.md]") < out.rindex("[/Guide.md]")     # the other file went on meanwhile
    assert "/out/src/Guide.md.md" in store.files and "/out/src/Note.md.md" in store.files


def test_the_live_state_says_while_the_run_waits_for_the_network(tmp_path):
    from app.distill import pipeline as P
    live = P.LiveState(str(tmp_path / "live.json"), 2)
    live.network(True)
    assert live.s["network_down_since"] > 0
    first = live.s["network_down_since"]
    live.network(True)
    assert live.s["network_down_since"] == first                    # the first moment is kept
    live.network(False)
    assert "network_down_since" not in live.s


def test_files_put_off_are_taken_up_as_soon_as_the_network_is_back(world, monkeypatch, capsys):
    """Owner, 2026-11-30: a file put off while offline must not wait for the end of a 7-hour run. Here the other
    file's download is held until the put-off file has been checked again, so that happens mid-run or never."""
    import threading
    import requests
    src, store, run = world
    monkeypatch.setattr(SY, "NET_PROBE_EVERY", 0)
    monkeypatch.setattr(SY, "_network_reachable", lambda: True)
    monkeypatch.setattr(SY, "_try_quickly", lambda fn, what: fn())          # no pauses in the test
    rechecked = threading.Event()
    real_identity, real_download, calls = src.identity, src.download, {"n": 0}

    def identity(rel, entry):
        if rel == "/Guide.md":
            calls["n"] += 1
            if calls["n"] == 1:
                raise requests.exceptions.ConnectionError("Network is unreachable")
            rechecked.set()
        return real_identity(rel, entry)

    def download(rel, entry, lp):
        if rel == "/Note.md":
            assert rechecked.wait(20), "the put-off file was not taken up while the run went on"
        real_download(rel, entry, lp)
    src.identity, src.download = identity, download
    assert run() == 0
    out = capsys.readouterr().out
    assert "the network is back: taking up 1 file(s)" in out and "trying them once more" not in out
    assert "/out/src/Guide.md.md" in store.files and "/out/src/Note.md.md" in store.files


def test_a_paused_file_is_left_out_and_the_others_are_done(world, tmp_path, capsys):
    """Owner, 2026-11-30: a file a person paused waits; the run does the others and ends."""
    from app.distill import control
    import os
    src, store, run = world
    p = str(tmp_path / "control.json")
    control.write(p, ["/Guide.md"])
    try:
        assert run("--control", p) == 0
    finally:
        os.environ.pop(control.ENV, None)
    out = capsys.readouterr().out
    assert "paused by a person: put aside until it is continued  [/Guide.md]" in out
    assert "/out/src/Note.md.md" in store.files and "/out/src/Guide.md.md" not in store.files


def test_programs_in_the_input_are_listed_as_not_documents(world, capsys):
    """2026-12-01: a CD image's installer files were listed as red errors."""
    src, store, run = world
    src.docs["/WSA/setup.exe"] = "MZ"
    src.docs["/WSA/Content.7z"] = "7z"
    assert run() == 0
    out = capsys.readouterr().out
    assert "skip (not a document: program): /WSA/setup.exe" in out
    assert "skip (archive not opened: the archive is damaged" in out and "/WSA/Content.7z" in out



def test_the_documents_in_an_archive_are_distilled_next_to_it(world, capsys):
    """2026-12-01: WSA 02-2002's code parts were inside Content/Content.7z and missing from the library."""
    import io
    import zipfile
    src, store, run = world
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Part1.md", "# Part 1\n\nGravity sewers: minimum grade 1 in 150.\n")
        z.writestr("setup.exe", "MZ")
    src.docs["/WSA/Content/Content.zip"] = buf.getvalue()
    assert run() == 0
    out = capsys.readouterr().out
    assert "archive opened: 1 document(s) in /WSA/Content/Content/  [/WSA/Content/Content.zip]" in out
    assert "/out/src/WSA/Content/Content/Part1.md.md" in store.files
    assert "1 in 150" in store.files["/out/src/WSA/Content/Content/Part1.md.md"].decode("utf-8")


def test_a_file_that_could_not_be_read_is_looked_at_again_and_a_good_result_is_not():
    """2026-12-01: AS 4070-1992 kept its old reason because its unchanged content was skipped."""
    from types import SimpleNamespace
    from app.distill import run as R
    a = SimpleNamespace(force=False, dry_run=True)
    rl = SimpleNamespace(docs={"/bad.pdf": {"content_hash": "h1", "pipeline": R.PIPELINE_VERSION, "verdict": "SKIP"},
                               "/good.pdf": {"content_hash": "h2", "pipeline": R.PIPELINE_VERSION, "verdict": "PASS"}})
    assert SY._skip(a, None, rl, "/bad.pdf", "h1") is False
    assert SY._skip(a, None, rl, "/good.pdf", "h2") is True


def test_a_rerun_reads_the_listed_files_again_and_leaves_the_rest(world, tmp_path, capsys):
    """Owner, 2026-12-01: rerun what is not good; what meets the threshold is not distilled again."""
    import json
    src, store, run = world
    assert run() == 0
    capsys.readouterr()
    lst = tmp_path / "rerun.json"
    lst.write_text(json.dumps(["/Guide.md"]))
    assert run("--only-list", str(lst)) == 0
    out = capsys.readouterr().out
    assert "[/Guide.md]" in out and "[/Note.md]" not in out           # read again although unchanged; the other not


def test_a_distill_only_run_does_not_list_the_input_folder_again_at_the_end(world):
    """Owner, 2026-12-01: each file is checked right after it is read; listing the whole folder again took minutes."""
    src, store, run = world
    calls = []
    real = src.snapshot
    src.snapshot = lambda: calls.append(1) or real()
    assert run("--dry-run") == 0
    assert len(calls) == 1                                             # the listing at the start only
