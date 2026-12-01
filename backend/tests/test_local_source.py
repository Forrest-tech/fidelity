"""A folder of this computer as a room's input (owner, 2026-12-01): read only, only under the allowed roots, and a
real run through the sync reads it and publishes to the output."""
import collections
import os

import pytest

from app.distill import backends as B
from app.distill import local_io as LO
from app.distill import sync as SY
from app.jobs import rooms as R

from test_backends_sync import FakeDest, MemStore


@pytest.fixture()
def home(tmp_path, monkeypatch):
    root = tmp_path / "Users" / "forrest"
    code = root / "Documents" / "Code"
    (code / "sub").mkdir(parents=True)
    (code / "Guide.md").write_text("# Guide\n\nStep 1 uses 12 mm board.\n", encoding="utf-8")
    (code / "sub" / "Note.md").write_text("# Note\n\nKeep 900 mm clear.\n", encoding="utf-8")
    (code / ".DS_Store").write_bytes(b"\0junk")
    (code / ".git").mkdir()
    (code / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.setenv("FIDELITY_LOCAL_ROOTS", str(root))
    return root, code


def test_only_folders_under_the_allowed_roots_are_local(home, tmp_path):
    root, code = home
    assert LO.is_local(str(code)) and LO.is_local("local:" + str(code))
    assert not LO.is_local(str(tmp_path / "elsewhere"))               # outside the roots
    assert not LO.is_local(str(code) + "/../../../../elsewhere")       # no climbing out
    assert not LO.is_local("/2025") and not LO.is_local("https://www.dropbox.com/scl/fo/x")
    with pytest.raises(ValueError, match="no folder"):
        LO.folder(str(root / "Documents" / "Missing"))


def test_a_link_out_of_the_folder_is_refused(home, tmp_path):
    _, code = home
    os.symlink(tmp_path / "elsewhere", code / "escape")              # a link inside the input pointing outside
    src = LO.LocalSource(str(code))
    assert "/escape" not in "".join(src.snapshot())                    # not followed when listing
    with pytest.raises(ValueError, match="outside"):
        src.download("/escape/x", {}, str(tmp_path / "x"))


def test_snapshot_lists_visible_files_with_dropbox_content_hashes(home):
    _, code = home
    snap = LO.LocalSource(str(code)).snapshot()
    assert set(snap) == {"/Guide.md", "/sub/Note.md"}                 # hidden files and folders are left out
    e = snap["/Guide.md"]
    from app.distill import run as RR
    assert e["content_hash"] == RR.dropbox_content_hash(str(code / "Guide.md")) and e["size"] > 0


def test_check_reports_what_the_folder_holds(home):
    _, code = home
    info = LO.inspect(str(code))
    assert info["local"] and info["files"] == 2 and info["supported"] == 2 and info["link"] == str(code)


def test_a_room_takes_a_local_input_but_never_a_local_output(home):
    _, code = home
    assert R.clean_location(str(code), "source") == {"kind": "local", "link": str(code)}
    with pytest.raises(R.RoomError, match="cloud folder"):
        R.clean_location(str(code), "dest")
    with pytest.raises(SystemExit):
        B.open_dest(str(code), None)


def test_a_run_reads_the_local_folder_and_never_changes_it(home, tmp_path, monkeypatch):
    _, code = home
    before = {p: os.stat(p).st_mtime_ns for p in code.rglob("*")}
    store = MemStore()
    monkeypatch.setattr(B, "open_dest", lambda link, s: FakeDest(store))
    monkeypatch.setattr(SY.shutil, "disk_usage", lambda p: collections.namedtuple("u", "total used free")(1, 0, 1 << 40))
    assert SY.main(["--source-link", str(code), "--dest-link", "y", "--work", str(tmp_path / "work")]) == 0
    assert any(k.endswith("/Guide.md.md") for k in store.files) and any(k.endswith("/Note.md.md") for k in store.files)
    assert {p: os.stat(p).st_mtime_ns for p in code.rglob("*")} == before   # the input is untouched
    published = dict(store.files)
    assert SY.main(["--source-link", str(code), "--dest-link", "y", "--work", str(tmp_path / "work")]) == 0
    assert store.files == published                                         # unchanged files: skipped


def test_the_chooser_lists_one_level_of_visible_folders_and_never_leaves_the_roots(home, tmp_path):
    root, code = home
    (root / "Library").mkdir()                                       # system folders are not offered
    top = LO.subfolders("")
    assert [f["path"] for f in top["folders"]] == [str(root.resolve())]
    one = LO.subfolders(str(root))
    assert [f["name"] for f in one["folders"]] == ["Documents"] and one["parent"] == ""
    inner = LO.subfolders(str(code))
    assert [f["name"] for f in inner["folders"]] == ["sub"] and inner["parent"] == str((code.parent).resolve())
    with pytest.raises(ValueError):
        LO.subfolders(str(tmp_path / "elsewhere"))


def test_nothing_shared_is_said_plainly_not_as_a_bad_path(monkeypatch, tmp_path):
    """2026-12-01: started without the start script, the container shared an empty folder and every path was refused
    with a message about the home folder. The page must say that nothing is shared."""
    monkeypatch.setenv("FIDELITY_LOCAL_ROOTS", str(tmp_path / "missing"))
    assert not LO.available()
    with pytest.raises(ValueError, match="no folder of this computer is shared"):
        LO.folder("/Users/forrest/Documents")


def test_links_of_drives_that_cannot_be_read_yet_are_named():
    from app.distill import live as L
    assert L.unsupported_drive("https://netorg-my.sharepoint.com/personal/a/_layouts/15/onedrive.aspx?id=x") == "OneDrive / SharePoint"
    assert L.unsupported_drive("https://1drv.ms/f/s!abc") == "OneDrive"
    assert L.unsupported_drive("https://www.dropbox.com/scl/fo/x/y?rlkey=k") is None
    with pytest.raises(L.LiveError) as e:
        L.inspect_link("https://netorg-my.sharepoint.com/personal/a/b")
    assert e.value.code == "drive_unsupported" and "This Mac" in e.value.message


def test_a_google_drive_link_is_checked_like_a_dropbox_link(monkeypatch):
    from app.distill import gdrive_io as G
    from app.distill import live as L

    class Files:
        def get(self, **kw):
            return type("R", (), {"execute": lambda s: {"id": kw["fileId"], "name": "Standards"}})()

    class Svc:
        def files(self):
            return Files()
    monkeypatch.setattr(G, "service", lambda role: Svc())
    monkeypatch.setattr(G, "snapshot", lambda svc, fid: {"/a.pdf": {"size": 1_000_000}, "/b.txt": {"size": 500_000}})
    out = L.inspect_gdrive("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp")
    assert out["name"] == "Standards" and out["files"] == 2 and out["supported"] >= 1 and out["size_mb"] == 1.5
    monkeypatch.setattr(G, "service", lambda role: (_ for _ in ()).throw(RuntimeError("not connected")))
    with pytest.raises(L.LiveError) as e:
        L.inspect_gdrive("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp")
    assert e.value.code == "not_connected"
