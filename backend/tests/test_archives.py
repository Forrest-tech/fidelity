"""Archives in the input folder (2026-12-01: WSA 02-2002's five code parts sat in Content/Content.7z)."""
import io
import os
import tarfile
import zipfile

import pytest

from app.distill import archives as A


def _pdf(text):
    import pymupdf
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), text)
    return d.tobytes()


def test_a_7z_is_unpacked_with_its_folders(tmp_path):
    import py7zr
    arc = tmp_path / "Content.7z"
    with py7zr.SevenZipFile(arc, "w") as z:
        for n in range(3):
            z.writestr(_pdf(f"WSA 02 Part {n}"), f"WSA02_2002_Part{n}_2_3.pdf")
        z.writestr(b"readme", "docs/ReadMe.txt")
    names = A.unpack(str(arc), str(tmp_path / "out"))
    assert sorted(names) == ["WSA02_2002_Part0_2_3.pdf", "WSA02_2002_Part1_2_3.pdf", "WSA02_2002_Part2_2_3.pdf", "docs/ReadMe.txt"]
    assert (tmp_path / "out" / "docs" / "ReadMe.txt").read_bytes() == b"readme"


def test_unsafe_names_never_leave_the_folder(tmp_path):
    arc = tmp_path / "evil.zip"
    with zipfile.ZipFile(arc, "w") as z:
        z.writestr("../outside.txt", "x")
        z.writestr("/abs.txt", "x")
        z.writestr("ok/inside.txt", "y")
    assert A.unpack(str(arc), str(tmp_path / "out")) == ["ok/inside.txt"]
    assert not (tmp_path / "outside.txt").exists()


def test_a_tar_skips_links(tmp_path):
    arc = tmp_path / "a.tar.gz"
    with tarfile.open(arc, "w:gz") as t:
        data = b"hello"
        i = tarfile.TarInfo("doc.txt"); i.size = len(data); t.addfile(i, io.BytesIO(data))
        link = tarfile.TarInfo("link.txt"); link.type = tarfile.SYMTYPE; link.linkname = "/etc/passwd"; t.addfile(link)
    assert A.unpack(str(arc), str(tmp_path / "out")) == ["doc.txt"]


def test_a_password_or_a_damaged_archive_says_so(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"PK\x03\x04 broken")
    with pytest.raises(ValueError, match="damaged"):
        A.unpack(str(bad), str(tmp_path / "o1"))
    import py7zr
    locked = tmp_path / "locked.7z"
    with py7zr.SevenZipFile(locked, "w", password="secret", header_encryption=True) as z:
        z.writestr(b"x", "a.pdf")
    with pytest.raises(ValueError, match="password"):
        A.unpack(str(locked), str(tmp_path / "o2"))


def test_too_much_unpacked_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "MAX_BYTES", 10)
    arc = tmp_path / "big.zip"
    with zipfile.ZipFile(arc, "w") as z:
        z.writestr("a.txt", "x" * 100)
    with pytest.raises(ValueError, match="more than"):
        A.unpack(str(arc), str(tmp_path / "o"))


def test_the_documents_of_an_archive_are_listed_next_to_it(tmp_path):
    import py7zr
    blob = tmp_path / "src.7z"
    with py7zr.SevenZipFile(blob, "w") as z:
        z.writestr(_pdf("Part 1"), "WSA02_Part1.pdf")
        z.writestr(b"MZ", "setup.exe")

    class Inner:
        def download(self, rel, entry, lp):
            os.makedirs(os.path.dirname(lp), exist_ok=True)
            open(lp, "wb").write(blob.read_bytes())

        def local_matches(self, lp, entry):
            return False

        def identity(self, rel, entry):
            return {"id": "id1", "rev": "r1", "size": 9}

        def snapshot(self):
            return {"/WSA/Content/Content.7z": {"id": "id1", "rev": "r1", "size": 9, "content_hash": "h"}}
    src = A.ArchiveSource(Inner(), str(tmp_path / "work"), (".pdf", ".txt"), log=lambda *_: None)
    listing = src.expand(Inner().snapshot(), lambda fn, what: fn())
    member = "/WSA/Content/Content/WSA02_Part1.pdf"
    assert set(listing) == {"/WSA/Content/Content.7z", member}                       # the .exe is no document
    e = listing[member]
    assert e["archive"] == "/WSA/Content/Content.7z" and src.status("/WSA/Content/Content.7z")["count"] == 2
    lp = str(tmp_path / "dl" / "x.pdf")
    src.download(member, e, lp)
    assert src.verify_local(lp, e) and src.local_matches(lp, e)
    assert src.identity(member, e) == {"id": e["id"], "rev": "r1", "size": e["size"]}   # archive unchanged
    src.inner.identity = lambda rel, entry: {"id": "id1", "rev": "r2", "size": 10}
    assert src.identity(member, e)["rev"] == "r2"                                     # the archive changed
