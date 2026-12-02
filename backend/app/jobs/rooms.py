# -*- coding: utf-8 -*-
"""Distillation rooms: each room has its own input, output, rules and per-file results.

A room is a saved configuration plus everything learned from running it. "Run" queues a job for the room;
the job's per-file events (see distill/events.py) are kept as one row per source file, so the page can show
every file's own state without reading logs.

File state seen by people (derived, never stored, so changing a room's threshold needs no re-run):

    pending         not distilled yet
    processing      being processed now
    ok              has a result and meets the room's threshold
    below           has a result but its accuracy is below the threshold (the threshold is about accuracy only)
    unprocessable   no result could be produced (reason says why); there is no percentage
    skipped         no longer used (2026-11-28: every file is distilled; same content or same edition holds nothing back)
    publishing      accepted, being sent to the output folder
    published       accepted and in the output folder
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import uuid

from .. import db
from ..distill import gdrive_io as G
from ..distill import scoring as SC
from . import capacity, sync_job as S

MODES = ("distill", "upload")
STATES = ("pending", "processing", "ok", "below", "unprocessable", "skipped", "publishing", "published")


class RoomError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


# ------------------------------------------------------------------ locations
def clean_location(v: str, what: str) -> dict:
    v = (v or "").strip()
    if not v:
        raise RoomError(422, f"the {what} is empty")
    from ..distill import local_io as LO
    if LO.is_local(v):                       # a folder of this computer: input only, read through a read-only mount
        if what not in ("source", "input"):
            raise RoomError(422, "the output must be a cloud folder (Dropbox or Google Drive), not a folder of this computer")
        try:
            return {"kind": "local", "link": LO.folder(v)}
        except ValueError as e:
            raise RoomError(422, str(e)) from e
    if not (S.LINK_RE.match(v) or S.PATH_RE.match(v) or G.is_gdrive(v)) or ".." in v.split("/"):
        raise RoomError(422, f"the {what} must be a Dropbox folder path (/Folder/Sub), a Dropbox shared link, a "
                             "Google Drive folder link or a folder of this computer")
    return {"kind": "gdrive" if G.is_gdrive(v) else "dropbox", "link": v}


def with_path(loc: dict | None) -> dict | None:
    """Requirements v3 S-4: a shared link is not the only record of a folder. Five failed runs came from links that
    were removed or replaced, so a Dropbox shared link to a folder in the connected account is resolved once to that
    folder's path, and runs use the path (path + account). A link to a folder outside the account (shared with us,
    not added) has no path and keeps working as a link. Resolving needs Dropbox; when it cannot be reached the
    location is kept as it is and resolved again before the next run."""
    if not loc or loc.get("kind") != "dropbox" or loc.get("path"):
        return loc
    from ..distill import dropbox_io as D
    kind, *rest = D.parse_link(loc["link"])
    if kind == "path":
        return {**loc, "path": rest[0]}
    try:
        dbx = D.client("reader")
        path = D.link_root(dbx, D.canonical(dbx, loc["link"]))
    except (Exception, SystemExit):                     # noqa: BLE001 - offline, link already dead, not ours
        return loc
    return {**loc, "path": path} if path else loc


def target(loc: dict) -> str:
    """What a run is given for a location: the account path when known, else the link."""
    return loc.get("path") or loc["link"]


def _loc(raw):
    if not raw:
        return None
    try:
        v = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None
    return v if isinstance(v, dict) and v.get("link") else None


def dest_key(loc: dict | None) -> str | None:
    """Identifies an output folder, so two runs never write the same one at once."""
    if not loc:
        return None
    return f"{loc['kind']}:{loc['link'].strip().rstrip('/').lower()}"


# ------------------------------------------------------------------ rooms
def _row(r) -> dict:
    d = dict(r)
    d["source"], d["dest"] = _loc(d.get("source")), _loc(d.get("dest"))
    d["number_guard"] = bool(d.get("number_guard"))
    d["archived"] = bool(d.get("archived"))
    return d


def get_room(room_id: str) -> dict:
    con = db.trust_rw()
    try:
        r = con.execute("SELECT * FROM room WHERE id=?", (room_id,)).fetchone()
    finally:
        con.close()
    if not r:
        raise RoomError(404, "no such distillation room")
    return _row(r)


def list_rooms(archived: bool = False) -> list:
    con = db.trust_rw()
    try:
        rows = con.execute("SELECT * FROM room WHERE COALESCE(archived,0)=? ORDER BY position, created_at",
                           (1 if archived else 0,)).fetchall()
    finally:
        con.close()
    return [_row(r) for r in rows]


DEFAULT_PREFIX = "蒸馏室"


def create_room(name: str | None, user: str, prefix: str | None = None) -> dict:
    """A new room. Without a name it is called "<prefix> N" (the page sends the word in the person's language)."""
    rid = uuid.uuid4().hex[:10]
    now = db.now()
    con = db.trust_rw()
    try:
        n = con.execute("SELECT COUNT(*) FROM room").fetchone()[0]
        used = {r[0] for r in con.execute("SELECT name FROM room").fetchall()}
        name = (name or "").strip()[:80]
        if not name:
            base = re.sub(r"\s+", " ", (prefix or "").strip())[:40] or DEFAULT_PREFIX
            k = n + 1
            while f"{base} {k}" in used:
                k += 1
            name = f"{base} {k}"
        pos = con.execute("SELECT COALESCE(MAX(position),0)+1 FROM room").fetchone()[0]
        from ..api.appsettings import defaults as _defaults
        d = _defaults()
        con.execute("INSERT INTO room(id,name,position,mode,threshold,number_guard,priority,points,archived,"
                    "created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rid, name, pos, d["mode"], float(d["threshold"]), 1 if d["number_guard"] else 0, 1, 1, 0, user, now, now))
        con.commit()
    finally:
        con.close()
    return get_room(rid)


_EDITABLE = ("name", "source", "dest", "mode", "threshold", "number_guard", "priority")


def update_room(room_id: str, fields: dict) -> dict:
    room = get_room(room_id)
    sets, vals = [], []
    for k, v in fields.items():
        if k not in _EDITABLE or v is None and k not in ("dest",):
            continue
        if k == "name":
            v = str(v).strip()[:80]
            if not v:
                raise RoomError(422, "the name cannot be empty")
        elif k in ("source", "dest"):
            new = with_path(clean_location(v if isinstance(v, str) else (v or {}).get("link", ""), k)) if v else None
            if (new or {}).get("link") != (room.get(k) or {}).get("link") and active_job(room_id):
                raise RoomError(409, "stop the current run before changing the input or output")
            v = json.dumps(new, ensure_ascii=False) if new else None
        elif k == "mode":
            if v not in MODES:
                raise RoomError(422, "mode must be distill or upload")
        elif k == "threshold":
            v = float(v)
            if not 50.0 <= v <= 100.0:
                raise RoomError(422, "the threshold must be between 50 and 100")
        elif k == "number_guard":
            v = 1 if v else 0
        elif k == "priority":
            v = int(v)
            if v not in (0, 1, 2):
                raise RoomError(422, "priority must be 0 (low), 1 (normal) or 2 (high)")
        sets.append(f"{k}=?")
        vals.append(v)
    if not sets:
        return room
    _check_overlap(fields, room)
    sets.append("updated_at=?")
    vals.append(db.now())
    con = db.trust_rw()
    try:
        con.execute(f"UPDATE room SET {','.join(sets)} WHERE id=?", (*vals, room_id))
        # a queued run follows the room's priority
        if "priority" in fields:
            con.execute("UPDATE job SET priority=? WHERE room_id=? AND status='queued'", (int(fields["priority"]), room_id))
        con.commit()
    finally:
        con.close()
    return get_room(room_id)


def source_label(loc: dict | None) -> str:
    """A short name for an input: the folder's name ("gas regulation"), else the end of its link."""
    if not loc:
        return ""
    if loc.get("path"):
        return loc["path"].rstrip("/").rsplit("/", 1)[-1] or loc["path"]
    from urllib.parse import unquote, urlparse
    link = loc.get("link") or ""
    u = urlparse(link)
    parts = [unquote(x) for x in u.path.split("/") if x]
    if u.netloc.endswith("dropbox.com") and len(parts) > 4 and parts[:2] == ["scl", "fo"]:
        return parts[-1]                                   # a sub-folder of a shared folder: its own name
    if link.startswith("/"):
        return link.rstrip("/").rsplit("/", 1)[-1] or link
    return ""


def has_results(room_id: str) -> int:
    con = db.trust_rw()
    try:
        return con.execute("SELECT COUNT(*) FROM room_file WHERE room_id=? AND outcome IS NOT NULL", (room_id,)).fetchone()[0]
    finally:
        con.close()


def switch_source(room_id: str, source, user: str) -> dict:
    """A new input for a room that already has results (2026-11-26, the owner: the old link's files stayed in the
    room, shown as published, beside the new link's files, which misleads). The room's results so far stay together
    as an archived room of their own, named after their input, with their times, accuracies and published state; the
    room itself (same name, place, output, mode and threshold) starts empty on the new input. Nothing is deleted and
    nothing in the output folder changes. Without results it is an ordinary change of input."""
    room = get_room(room_id)
    if active_job(room_id):
        raise RoomError(409, "stop the current run before changing the input or output")
    new = with_path(clean_location(source if isinstance(source, str) else (source or {}).get("link", ""), "source")) if source else None
    if not new:
        raise RoomError(422, "give the new input folder or link")
    if (new.get("link") or "") == ((room.get("source") or {}).get("link") or ""):
        return {"room": get_room(room_id), "archived": None}
    if not has_results(room_id):
        return {"room": update_room(room_id, {"source": source}), "archived": None}
    _check_overlap({"source": new["link"]}, room)
    nid = uuid.uuid4().hex[:10]
    now = db.now()
    label = source_label(room.get("source")) or _dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    con = db.trust_rw()
    try:
        con.execute("INSERT INTO room(id,name,position,source,dest,mode,threshold,number_guard,priority,points,archived,"
                    "created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,0,?,?,?)",
                    (nid, room["name"], room["position"], json.dumps(new, ensure_ascii=False),
                     json.dumps(room["dest"], ensure_ascii=False) if room.get("dest") else None, room["mode"],
                     room["threshold"], 1 if room["number_guard"] else 0, room["priority"], 1, user, now, now))
        con.execute("UPDATE room SET name=?, archived=1, archived_at=?, archived_by=?, updated_at=? WHERE id=?",
                    (f"{room['name']} · {label}"[:80], now, user, now, room_id))
        con.commit()
    finally:
        con.close()
    return {"room": get_room(nid), "archived": get_room(room_id)}


def ensure_paths(room: dict) -> dict:
    """Rooms saved before S-4 (or while Dropbox was out of reach) get their paths now, before a run uses them."""
    new = {k: with_path(room[k]) for k in ("source", "dest") if room.get(k)}
    changed = {k: v for k, v in new.items() if v != room[k]}
    if not changed:
        return room
    con = db.trust_rw()
    try:
        for k, v in changed.items():
            con.execute(f"UPDATE room SET {k}=? WHERE id=?", (json.dumps(v, ensure_ascii=False), room["id"]))
        con.commit()
    finally:
        con.close()
    return {**room, **changed}


def _check_overlap(fields: dict, room: dict):
    """The output folder must lie outside the input folder and the other way round (the iron rule; the run checks
    it again, but saying so when the room is set up is kinder)."""
    from ..distill import dropbox_io as D
    src = fields["source"] if "source" in fields else (room["source"] or {}).get("link")
    dst = fields["dest"] if "dest" in fields else (room["dest"] or {}).get("link")
    src = src if isinstance(src, str) else (src or {}).get("link")
    dst = dst if isinstance(dst, str) else (dst or {}).get("link")
    from ..distill import local_io as LO
    if src and LO.is_local(src):
        return                                  # a folder of this computer and a cloud folder never overlap
    if src and dst and src.strip().startswith("/") and dst.strip().startswith("/"):
        if D.is_under(dst, src) or D.is_under(src, dst):
            raise RoomError(422, "the output folder must be outside the input folder")


def active_job(room_id: str) -> dict | None:
    con = db.trust_rw()
    try:
        r = con.execute("SELECT * FROM job WHERE room_id=? AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 1",
                        (room_id,)).fetchone()
    finally:
        con.close()
    return dict(r) if r else None


def delete_room(room_id: str):
    get_room(room_id)
    if active_job(room_id):
        raise RoomError(409, "stop the current run first")
    # A room with results may be deleted too (owner, 2026-11-30: test rooms could only be archived). What goes: the
    # room, its file list and its local results on this machine. What stays: everything in the input and output
    # folders (published files are not touched), and the run history.
    con = db.trust_rw()
    try:
        con.execute("DELETE FROM room_file WHERE room_id=?", (room_id,))
        con.execute("DELETE FROM room WHERE id=?", (room_id,))
        con.commit()
    finally:
        con.close()
    import shutil
    shutil.rmtree(S.room_dir(room_id), ignore_errors=True)     # its own work folder only, never the shared caches


# ------------------------------------------------------------------ file state
def derive_state(row, room: dict) -> str:
    """The state a person sees for one file (see the module docstring)."""
    if row["activity"] == "processing":
        return "processing"
    if row["activity"] == "publishing":
        return "publishing"
    outcome = row["outcome"]
    if not outcome:
        return "pending"
    # No file is held back as a copy of another (the owner, 2026-11-28): every file is distilled and can be
    # published. A file an earlier version skipped as a duplicate counts as not distilled yet: the next run reads it.
    if outcome == "skipped" and row["reason"] == "duplicate":
        return "pending"
    if outcome == "skipped" and row["reason"] in ("program", "media", "unpacked"):
        return "skipped"                 # not a document: grey, not an error (owner, 2026-12-01)
    if outcome in ("unprocessable", "skipped"):
        return "unprocessable"
    if row["confirmed"]:
        return "published"
    if all_places_confirmed(row):
        return "ok"                  # a person confirmed every place in Compare & review (the owner's decision)
    if is_drawing(row) or is_picture(row):
        # A drawing (labels and dimensions of one project) or a picture the OCR engines hardly agree on has no score to
        # judge it by, and is published all the same, in the folder "_Drawings and pictures" (owner, 2026-12-01:
        # everything that can be distilled is distilled and published; the folder and a notice at the top of each file
        # say what it is, so a project's numbers are not taken for rules).
        return "ok"
    if is_scan(row):
        # A scan's figure is how often the two OCR engines agree, not an error rate (measured against a text layer, the
        # published reading is 99.7 % right where the engines agree on 89.6 %). The accuracy threshold does not apply to
        # it (owner, 2026-11-30: every file is published; the threshold is about accuracy only). Only a scan the engines
        # hardly agree on is published too (owner, 2026-12-01: everything that can be distilled is published): its file
        # says "reading: low" and starts with a notice, so no one takes it for a checked text.
        return "ok"
    return SC.decide(row["accuracy"], room["threshold"])


SCAN_AGREEMENT_FLOOR = float(os.environ.get("FIDELITY_SCAN_AGREEMENT_FLOOR", "80"))
PICTURE_AGREEMENT_MAX = float(os.environ.get("FIDELITY_PICTURE_AGREEMENT_MAX", "50"))   # under this: a picture, not text


def _parts(row) -> dict:
    try:
        p = json.loads(row["parts"]) if row["parts"] else None
    except (TypeError, ValueError):
        return {}
    return p if isinstance(p, dict) else {}


def publish_folder(row) -> str:
    """The folder of the output a result goes to besides its own path: drawings and pictures have one of their own."""
    from ..distill import accept as AC
    return AC.DRAWINGS_FOLDER if is_drawing(row) or is_picture(row) else ""


def is_drawing(row) -> bool:
    """A drawing read by the drawing route: a result with no score of any kind (nothing to compare it with)."""
    p = _parts(row)
    return row["outcome"] == "result" and bool(p) and all(v is None for v in p.values())


PICTURE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif")


def is_picture(row) -> bool:
    """A scan (an image file, or a PDF that is only pictures: a photo, a drawing as an image, a form) whose two OCR
    engines agree on under half of its words. It is published, in the folder of drawings and pictures, so a text the
    engines hardly agree on does not sit among the standards (every file is published, 2026-12-01)."""
    return is_scan(row) and (row["accuracy"] or 0) < PICTURE_AGREEMENT_MAX


def is_scan(row) -> bool:
    """A file read by OCR: its score has the engines' agreement as text and nothing else (scoring.parts_from_report)."""
    try:
        parts = json.loads(row["parts"]) if row["parts"] else None
    except (TypeError, ValueError):
        return False
    return bool(parts) and parts.get("text") is not None and all(parts.get(k) is None for k in ("numbers", "headings", "tables"))


def all_places_confirmed(row) -> bool:
    """Every place listed for the file has been confirmed by a person, and the list is the whole list. The owner:
    a file below the threshold can be confirmed place by place in Compare & review and then meets it (2026-11-29).
    Confirming only marked a place as known, so a confirmed file stayed "below" (found 2026-11-30). A list cut at
    the limit is not the whole list, and a correction rule's check still waiting keeps the file as it is."""
    try:
        found = json.loads(row["findings"]) if row["findings"] else []
        known = set(json.loads(_get(row, "known") or "[]"))
    except (TypeError, ValueError):
        return False
    if not found or len(found) >= SC.FINDINGS_LIMIT or (_get(row, "rule_checks") or 0):
        return False
    return all(i in known for i in range(len(found)))


def open_numbers(row) -> int:
    """Number differences still waiting for a person. A place someone has looked at and confirmed ("the source says
    so" / known) no longer holds the file back: before 2026-11-26 the guard counted every difference for ever, so a
    file at 99.4% stayed "below" whatever the threshold and whatever the reviewer did. A number fixed by a correction
    rule and picked for checking counts until it is checked."""
    nd = row["number_diffs"] or 0
    try:
        known = set(json.loads(_get(row, "known") or "[]"))
        if known and nd:
            found = json.loads(row["findings"]) if row["findings"] else []
            nd = max(0, nd - sum(1 for i, f in enumerate(found) if i in known and f.get("kind") == "numbers"))
    except (TypeError, ValueError):
        pass
    return nd + (_get(row, "rule_checks") or 0)


def _get(row, key):
    try:
        return row[key]
    except (IndexError, KeyError):
        return None


def _identity(room_id: str, r) -> dict:
    """The file's standard and edition (see distill/editions.py), read from the start of its result when it has one."""
    from ..distill import editions as ED
    from ..distill import run as RN
    text = ""
    if r["out_dir"]:
        base = RN.longpath(os.path.join(S.room_dir(room_id), "out", r["out_dir"]))
        try:
            files = [base] if os.path.isfile(base) else sorted(
                os.path.join(a, f) for a, _, ff in os.walk(base) for f in ff if f.lower().endswith(".md"))
            for f in files[:2]:
                with open(f, encoding="utf-8", errors="ignore") as fh:
                    text += fh.read(12000).split("---", 2)[-1][:6000]
        except OSError:
            pass
    return {**ED.identify(r["rel"], text), "out_dir": r["out_dir"] or ""}


def _editions(room_id: str, rows: list) -> list:
    """Rows with their edition worked out: identity is stored once per result (it reads the result's first pages),
    best copy and current/superseded are recomputed from the whole room every time."""
    from ..distill import editions as ED
    out, todo = [], []
    for r in rows:
        d = dict(r)
        e = json.loads(d["edition"]) if _get(r, "edition") else None
        if not e or e.get("out_dir", "") != (d["out_dir"] or "") or e.get("v") != ED.IDENTITY_VERSION:
            e = _identity(room_id, d)
            todo.append((json.dumps(e, ensure_ascii=False), room_id, d["rel"]))
        d["edition"] = e
        out.append(d)
    if todo:
        def _save():
            con = db.trust_rw()
            try:
                con.executemany("UPDATE room_file SET edition=? WHERE room_id=? AND rel=?", todo)
                con.commit()
            finally:
                con.close()
        try:
            db.trust_write(_save)
        except Exception:                                    # noqa: BLE001 - worked out again next time
            pass
    from ..distill import references as RF
    out = ED.registry(out, RF.by_number(RF.load()))
    for d in out:
        d["covered_by"] = None          # editions are information only; no file stands in for another
    return out


def editions_view(room: dict) -> dict:
    """Standards by edition: for each edition, the copy that represents it, the other copies, and its status here."""
    groups: dict = {}
    rows = _files(room["id"])
    for r in rows:
        e = r["edition"]
        if not e.get("key"):
            continue
        g = groups.setdefault(e["key"], {"designation": e["designation"], "number": e["number"], "year": e["year"],
                                         "amendment": e.get("amendment"), "consolidated": e.get("consolidated"),
                                         "status": e["status"], "superseded_by": e["superseded_by"],
                                         "called_up_by": e.get("called_up_by", ""), "newer_edition": e.get("newer_edition", ""),
                                         "best": None, "copies": []})
        item = {"rel": r["rel"], "state": derive_state(r, room), "accuracy": r["accuracy"]}
        if e.get("copy_of"):
            g["copies"].append(item)
        else:
            g["best"] = item
    out = sorted(groups.values(), key=lambda g: (g["number"], g["year"], g["amendment"] or 0, bool(g["consolidated"])))
    from ..distill import editions as ED
    from ..distill import references as RF
    code = RF.load()
    missing = ED.missing_editions(rows, RF.by_number(code))
    editions = [g for g in out if g["amendment"] is None]
    return {"editions": out, "standards": len({g["number"] for g in out}),
            "current": sum(1 for g in editions if g["status"] == "current"),
            "superseded": sum(1 for g in editions if g["status"] == "superseded"),
            "amendments": sum(1 for g in out if g["amendment"] is not None),
            "extra_copies": sum(1 for g in out for c in g["copies"] if c["state"] != "published"),
            # the same edition published more than once: the AI library holds it twice
            "published_twice": sum(1 for g in out if any(c["state"] == "published" for c in g["copies"])
                                   and g["best"] and g["best"]["state"] == "published"),
            # editions the building code calls up that this room does not hold (D-1, checked against the code itself)
            "code": code.get("code", ""), "code_note": code.get("adoption_note", ""), "missing": missing}


def _files(room_id: str) -> list:
    return _editions(room_id, _rows(room_id))


def _rows(room_id: str) -> list:
    con = db.trust_rw()
    try:
        return con.execute("SELECT rel, kind, size, activity, outcome, reason, detail, accuracy, parts, diffs, number_diffs, "
                           "confirmed, confirmed_by, confirmed_at, pages, run_id, out_dir, content_hash, single_file, n_files, "
                           "verdict, corrections, rule_checks, findings, known, edition, read_seconds, reused, download_seconds, parked, updated_at FROM room_file WHERE room_id=?", (room_id,)).fetchall()
    finally:
        con.close()


def _zero() -> dict:
    return {"total": 0, **{s: 0 for s in STATES}}


def _add(c: dict, state: str):
    c["total"] += 1
    c[state] += 1


def _finish(c: dict) -> dict:
    c["finished"] = c["total"] - c["pending"] - c["processing"]
    c["rate"] = round(100 * c["finished"] / c["total"], 1) if c["total"] else 0.0
    return c


def counts(room: dict, rows=None) -> dict:
    rows = _files(room["id"]) if rows is None else rows
    c = _zero()
    for r in rows:
        _add(c, derive_state(r, room))
    return _finish(c)


def _file_out(r, room) -> dict:
    return {"rel": r["rel"], "name": r["rel"].rsplit("/", 1)[-1], "kind": r["kind"], "size": r["size"],
            "state": derive_state(r, room), "accuracy": r["accuracy"], "diffs": r["diffs"] or 0,
            "number_diffs": r["number_diffs"] or 0, "numbers_open": open_numbers(r), "reason": r["reason"], "detail": r["detail"], "pages": r["pages"],
            "parts": json.loads(r["parts"]) if r["parts"] else None, "scan": is_scan(r), "parked": bool(_get(r, "parked")),
            "drawing": is_drawing(r), "picture": is_picture(r),
            "corrected": sum(i.get("count", 0) for i in json.loads(r["corrections"])) if r["corrections"] else 0,
            "checks": r["rule_checks"] or 0, "covered_by": _get(r, "covered_by"), "edition": _edition_out(_get(r, "edition"))}


def _edition_out(e) -> dict | None:
    if not e or not e.get("designation"):
        return None
    return {k: e.get(k) for k in ("designation", "prefix", "number", "year", "amendment", "amendment_year", "consolidated",
                                  "status", "superseded_by", "copy_of", "copies", "basis", "called_up_by", "newer_edition",
                                  "level", "cover_reason")}


def children(room: dict, path: str = "", state: str | None = None, q: str | None = None) -> dict:
    """The next level of the folder tree under `path`: sub-folders with their roll-ups, and the files directly in it.
    Roll-ups cover everything below a folder, so a collapsed folder already shows its numbers."""
    path = "/" + path.strip("/") if path.strip("/") else ""
    prefix = path + "/"
    rows = _files(room["id"])
    folders: dict = {}
    files = []
    ql = (q or "").lower()
    for r in rows:
        rel = r["rel"]
        if not rel.startswith(prefix):
            continue
        st = derive_state(r, room)
        if state and st != state:
            continue
        if ql and ql not in rel.lower():
            continue
        rest = rel[len(prefix):]
        if "/" in rest:
            name = rest.split("/", 1)[0]
            f = folders.setdefault(name, {"name": name, "path": prefix + name, "counts": _zero()})
            _add(f["counts"], st)
        else:
            files.append(_file_out(r, room))
    out = sorted(folders.values(), key=lambda f: f["name"].lower())
    for f in out:
        _finish(f["counts"])
    files.sort(key=lambda f: f["name"].lower())
    return {"path": path or "/", "folders": out, "files": files}


def find_files(room: dict, state: str | None = None, q: str | None = None, offset: int = 0, limit: int = 200) -> dict:
    """A flat list (for search and for filtering by state), paged."""
    ql = (q or "").lower()
    out = []
    for r in _files(room["id"]):
        st = derive_state(r, room)
        if state and st != state:
            continue
        if ql and ql not in r["rel"].lower():
            continue
        out.append(_file_out(r, room))
    out.sort(key=lambda f: f["rel"].lower())
    return {"total": len(out), "files": out[offset:offset + limit]}


# ------------------------------------------------------------------ running
def queue_view() -> dict:
    """What runs now and what waits, in the order the scheduler will take them."""
    con = db.trust_rw()
    try:
        running = con.execute("SELECT id, room_id, points, progress, message, created_at FROM job "
                              "WHERE kind='dropbox_sync' AND status='running' ORDER BY created_at").fetchall()
        queued = con.execute("SELECT id, room_id, points, priority, created_at FROM job WHERE kind='dropbox_sync' "
                             "AND status='queued' ORDER BY COALESCE(priority,1) DESC, created_at").fetchall()
        names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM room").fetchall()}
    finally:
        con.close()
    cap = capacity.points()
    used = sum((r["points"] or 0) for r in running)
    return {"capacity": cap, "used": used, "machine": capacity.machine(), "chosen": capacity.chosen(),
            "running": [{"job": r["id"], "room": r["room_id"], "name": names.get(r["room_id"], ""), "points": r["points"] or 0,
                         "progress": r["progress"], "message": r["message"]} for r in running],
            "queued": [{"job": r["id"], "room": r["room_id"], "name": names.get(r["room_id"], ""), "position": i + 1,
                        "points": r["points"] or 0, "priority": r["priority"] if r["priority"] is not None else 1}
                       for i, r in enumerate(queued)]}


AUTO_RESUME_MAX = 3                  # a room's run is started again by itself at most this many times ...
AUTO_RESUME_WINDOW = 6 * 3600        # ... in this many seconds (a run that keeps killing the server must not loop)


def _auto_resumes(room_id: str, since: float) -> int:
    con = db.trust_rw()
    try:
        rows = con.execute("SELECT rel FROM job WHERE room_id=? AND kind='dropbox_sync' AND created_at>=?",
                           (room_id, since)).fetchall()
    finally:
        con.close()
    n = 0
    for r in rows:
        try:
            n += bool(json.loads(r["rel"] or "{}").get("auto_resume"))
        except (ValueError, TypeError, AttributeError):
            pass
    return n


def auto_resume(room_ids) -> list:
    """After a restart (an update, the Mac starting up, a crash) the runs it interrupted carry on by themselves: what
    was done is kept, so a new run only reads what is left. The owner asked for this before distilling several GB
    overnight (2026-11-30). A room that already had AUTO_RESUME_MAX automatic restarts in AUTO_RESUME_WINDOW stays
    interrupted (it shows in the bell), and archived or already running rooms are left alone. Returns the new job ids."""
    out = []
    for rid in dict.fromkeys(r for r in room_ids if r):
        try:
            room = get_room(rid)
            if room["archived"] or active_job(rid):
                continue
            if _auto_resumes(rid, db.now() - AUTO_RESUME_WINDOW) >= AUTO_RESUME_MAX:
                print("[startup] room %s was resumed %d times in %d h: left interrupted" % (rid, AUTO_RESUME_MAX, AUTO_RESUME_WINDOW // 3600))
                continue
            out.append(submit_run(rid, auto=True))
            print("[startup] room %s: interrupted run carries on (job %s)" % (rid, out[-1]))
        except RoomError as e:
            print("[startup] room %s not resumed: %s" % (rid, e))
    return out


# ------------------------------------------------------------------ sharing the cores (owner, 2026-12-01)
def rebalance() -> dict:
    """Share the cores among the runs going now: equal parts, a paused run none. Each run follows its share within
    seconds (no new file until it is under it; with more it reads more at once, up to its readers)."""
    import json as _json
    from ..distill import control
    cap = capacity.points()
    con = db.trust_rw()
    try:
        rows = [dict(r) for r in con.execute("SELECT id, room_id, rel, paused_at FROM job WHERE status='running' "
                                             "AND room_id IS NOT NULL ORDER BY created_at")]

        def parallel(r):
            try:
                return bool(_json.loads(r["rel"] or "{}").get("parallel"))
            except ValueError:
                return False
        runs = [r for r in rows if parallel(r)]
        active = [r for r in runs if not r["paused_at"]]
        shares = {}
        if active:
            base, extra = divmod(cap, len(active))
            for i, r in enumerate(active):
                shares[r["id"]] = max(1, base + (1 if i < extra else 0))
        for r in runs:
            con.execute("UPDATE job SET points=? WHERE id=?", (shares.get(r["id"], 0), r["id"]))
        con.commit()
    finally:
        con.close()
    for r in runs:
        if r["id"] in shares:
            control.write(S.control_path(r["room_id"]), points=shares[r["id"]])
    return shares


# ------------------------------------------------------------------ cores for distilling (owner, 2026-12-01)
def set_capacity(n: int | None) -> dict:
    """The cores distilling may use. A running run follows at once: it starts no new file until it is under the new
    number (files being read are finished). Raising it takes effect for the next run (its readers are made at the
    start). None goes back to automatic."""
    capacity.choose(n)
    rebalance()
    return queue_view()


# ------------------------------------------------------------------ pause (owner, 2026-11-30)
def pause_run(room_id: str) -> dict:
    """Stop the room's run where it is; continue_run lets it go on from the same place."""
    job = active_job(room_id)
    if not job or job["status"] != "running":
        raise RoomError(409, "this room has no running run")
    if not S.pause(job["id"]):
        raise RoomError(409, "this run cannot be paused here")
    _set_paused(job["id"], db.now())
    rebalance()                                  # a paused run gives its cores back: the others go on (2026-12-01)
    _wake_queue()
    return {"paused": True}


def continue_run(room_id: str) -> dict:
    job = active_job(room_id)
    if not job or job["status"] != "running":
        raise RoomError(409, "this room has no running run")
    _set_paused(job["id"], None)
    rebalance()                                  # it shares the machine with the runs going now
    S.resume(job["id"])
    return {"paused": False}


def _wake_queue():
    from .queue import queue
    queue._wake.set()


def _set_paused(jid, at):
    con = db.trust_rw()
    try:
        con.execute("UPDATE job SET paused_at=? WHERE id=?", (at, jid))
        con.commit()
    finally:
        con.close()


def park_files(room_id: str, rels: list, on: bool) -> dict:
    """Put files aside (on) or take them up again (off). A running run reads the list within seconds: a scan stops
    between two pages, and its pages read so far are kept. A continued file is read by the running run, or by a new
    run of just the continued files when none is going."""
    get_room(room_id)
    con = db.trust_rw()
    try:
        for rel in rels:
            # a file still waiting in the queue may have no row yet: make one
            con.execute("INSERT INTO room_file(room_id, rel, parked) VALUES(?,?,?) "
                        "ON CONFLICT(room_id, rel) DO UPDATE SET parked=excluded.parked", (room_id, rel, 1 if on else 0))
        con.commit()
        parked = [r["rel"] for r in con.execute("SELECT rel FROM room_file WHERE room_id=? AND parked=1", (room_id,))]
    finally:
        con.close()
    from ..distill import control
    control.write(S.control_path(room_id), parked)
    job = None
    if not on and not active_job(room_id):
        only = "|".join(r.rsplit("/", 1)[-1] for r in rels)
        job = submit_run(room_id, only=only, now=True)
    return {"parked": parked, "job": job}


RERUN_STATES = ("below", "unprocessable", "pending")
# reasons a rerun cannot change (the file is what it is): left out of 'Rerun problem files'
FIXED_REASONS = {"unsupported", "drm", "protected", "program", "media", "archive", "unreadable", "duplicate"}


def problem_rels(room_id: str) -> list:
    """The files a rerun reads again: below the threshold, not processable, or never done. Not the ones that meet it
    or are published (owner, 2026-12-01: 'what meets the threshold is not distilled again')."""
    room = get_room(room_id)
    return sorted(r["rel"] for r in _files(room_id) if _rerunnable(r, room))


def _rerunnable(r, room) -> bool:
    st = derive_state(r, room)
    return st in RERUN_STATES and not (st == "unprocessable" and (r["reason"] or "") in FIXED_REASONS)


def submit_run(room_id: str, force: bool = False, only: str | None = None, auto: bool = False,
               now: bool = False, rels: list | None = None) -> str:
    from .queue import queue
    room = get_room(room_id)
    if room["archived"]:
        raise RoomError(409, "this room is archived; restore it first")
    if not room["source"]:
        raise RoomError(422, "choose the input folder first")
    if room["mode"] == "upload" and not room["dest"]:
        raise RoomError(422, "choose the output folder, or switch to \"distill only\"")
    if active_job(room_id):
        raise RoomError(409, "this room is already queued or running")
    room = ensure_paths(room)
    # A room's run only distills (results stay on this machine). Sending results to the output folder is a separate
    # step, accept(), so a result is never published without having been judged, and nothing is distilled twice.
    # "parallel": the queue may give the run several slots (files read at once); "unit_points" is one file's share
    p = {"source_link": target(room["source"]), "dry_run": True, "force": bool(force or only), "room_id": room_id,
         "parallel": True, "unit_points": room["points"] or 1}
    if only:                                          # read these files again (a fix to the reader), the rest stays
        p["only"] = only[:500]
    if auto:
        p["auto_resume"] = True                       # counted: see auto_resume()
    if now:
        p["now"] = True                               # a person clicked Run: it starts at once, sharing the cores
    if rels is not None:                              # rerun: these files are read again, the rest stay as they are
        if not rels:
            raise RoomError(409, "there are no files to distill again")
        lst = os.path.join(S.room_dir(room_id), f"rerun-{uuid.uuid4().hex[:8]}.json")
        os.makedirs(os.path.dirname(lst), exist_ok=True)
        with open(lst, "w", encoding="utf-8") as f:
            json.dump(sorted(set(rels)), f, ensure_ascii=False)
        p["only_list"], p["force"] = lst, True
    jid = queue.submit("dropbox_sync", json.dumps(p), "queued", room_id=room_id, priority=room["priority"],
                       points=room["points"] or 1, dest_key=None)
    con = db.trust_rw()
    try:
        con.execute("UPDATE room SET last_job_id=?, updated_at=? WHERE id=?", (jid, db.now(), room_id))
        con.commit()
    finally:
        con.close()
    return jid


def move_to_front(room_id: str):
    """Make the room's queued run the next one to start."""
    job = active_job(room_id)
    if not job or job["status"] != "queued":
        raise RoomError(409, "this room is not waiting in the queue")
    con = db.trust_rw()
    try:
        first = con.execute("SELECT MIN(created_at) FROM job WHERE status='queued'").fetchone()[0] or db.now()
        try:                                          # Run first starts it now, sharing the cores (2026-12-01)
            p = json.loads(job.get("rel") or "{}")
        except ValueError:
            p = {}
        p["now"] = True
        con.execute("UPDATE job SET priority=2, created_at=?, rel=? WHERE id=?", (first - 1, json.dumps(p), job["id"]))
        con.execute("UPDATE room SET priority=2 WHERE id=?", (room_id,))
        con.commit()
    finally:
        con.close()


def archive_blockers(room: dict) -> list:
    """Why a room cannot be archived yet. Empty means it can."""
    out = []
    if active_job(room["id"]):
        out.append("a run is queued or running")
    c = counts(room)
    if not c["total"]:
        out.append("nothing has been distilled yet")
    for key, label in (("pending", "not distilled yet"), ("processing", "being processed"),
                       ("below", "below the threshold, waiting for review"), ("unprocessable", "could not be processed")):
        if c[key]:
            out.append(f"{c[key]} file(s) {label}")
    return out


def set_archived(room_id: str, archived: bool, user: str) -> dict:
    room = get_room(room_id)
    if archived:
        blockers = archive_blockers(room)
        if blockers:
            raise RoomError(409, "cannot archive yet: " + "; ".join(blockers))
    con = db.trust_rw()
    try:
        con.execute("UPDATE room SET archived=?, archived_at=?, archived_by=?, updated_at=? WHERE id=?",
                    (1 if archived else 0, db.now() if archived else None, user if archived else None, db.now(), room_id))
        con.commit()
    finally:
        con.close()
    return get_room(room_id)


def summary(room: dict) -> dict:
    """What the collapsed header of a room shows."""
    job = None
    con = db.trust_rw()
    try:
        r = con.execute("SELECT id, status, progress, message, updated_at, paused_at, dest_key FROM job WHERE room_id=? ORDER BY created_at DESC LIMIT 1",
                        (room["id"],)).fetchone()
        if r:
            job = dict(r)
            if job["status"] == "queued":
                ahead = con.execute("SELECT COUNT(*) FROM job WHERE status='queued' AND (COALESCE(priority,1) > ? "
                                    "OR (COALESCE(priority,1) = ? AND created_at < (SELECT created_at FROM job WHERE id=?)))",
                                    (room["priority"], room["priority"], job["id"])).fetchone()[0]
                job["position"] = ahead + 1
                if job.get("dest_key"):
                    # waiting for another room that writes the same output folder: say which (2026-12-01: "12 cores
                    # free and it still waits" read as waste; two publishes into one library must not mix)
                    w = con.execute("SELECT room.name FROM job JOIN room ON room.id = job.room_id WHERE job.status='running' "
                                    "AND job.dest_key=? AND job.room_id<>? LIMIT 1", (job["dest_key"], room["id"])).fetchone()
                    if w:
                        job["waits_for"] = w[0]
    finally:
        con.close()
    if job and job["status"] == "running":
        try:                                                  # where the run is: file, stage, OCR page
            with open(S.live_path(job["id"]), encoding="utf-8") as f:
                live = json.load(f)
            job["live"] = {k: live.get(k) for k in ("file", "stage", "page", "pages", "index", "total", "started", "updated",
                                                     "scan", "v", "workers", "done", "skipped", "active", "queued", "counts",
                                                     "network_down_since", "promoting", "batch")}
        except (OSError, ValueError):
            pass
    rows = _files(room["id"])
    accs = [r["accuracy"] for r in rows if r["outcome"] == "result" and r["accuracy"] is not None]
    out = {**room, "counts": counts(room, rows), "job": job, "source_label": source_label(room.get("source")),
           "problems": sum(1 for r in rows if _rerunnable(r, room)),
           "accuracy_avg": round(sum(accs) / len(accs), 1) if accs else None}
    out["pages"] = sum((r["pages"] or 0) for r in rows if r["outcome"] == "result")
    # reading speed: only files really read (not rebuilt from the caches), per page of one reader
    read = [r for r in rows if r["outcome"] == "result" and _get(r, "read_seconds") and not _get(r, "reused") and r["pages"]]
    out["read"] = {"pages": sum(r["pages"] for r in read), "seconds": round(sum(_get(r, "read_seconds") for r in read), 1),
                   "reused": sum(1 for r in rows if _get(r, "reused")),
                   "download_seconds": round(sum(_get(r, "download_seconds") or 0 for r in rows if r["outcome"] == "result"), 1),
                   "download_bytes": sum(r["size"] or 0 for r in rows if r["outcome"] == "result" and _get(r, "download_seconds"))}
    # how long the room's runs took (overview, archive card): every finished, failed or interrupted run counts, since
    # its time was spent; a later run skips finished files, so pages are not counted twice. Publishing runs (their
    # payload names the publish plan) are counted apart: that is the upload time.
    con = db.trust_rw()
    try:
        q = ("SELECT COUNT(*), MIN(created_at), MAX(updated_at), SUM(CASE WHEN updated_at > created_at THEN "
             "updated_at - created_at ELSE 0 END) FROM job WHERE room_id=? AND kind='dropbox_sync' "
             "AND status IN ('done','error','interrupted') AND COALESCE(rel,'') {} LIKE '%\"publish_from\"%'")
        r = con.execute(q.format("NOT"), (room["id"],)).fetchone()
        p = con.execute(q.format(""), (room["id"],)).fetchone()
    finally:
        con.close()
    out["runs"] = {"count": r[0] or 0, "first": r[1], "last": r[2], "seconds": round(r[3] or 0)}
    out["publish_runs"] = {"count": p[0] or 0, "last": p[2], "seconds": round(p[3] or 0)}
    return out


# ------------------------------------------------------------------ events -> rows
_UPSERT_FILE = ("INSERT INTO room_file(room_id, rel, kind, size, activity, outcome, reason, detail, accuracy, parts, diffs, "
                "number_diffs, findings, pages, run_id, out_dir, content_hash, single_file, n_files, verdict, confirmed, updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?) "
                "ON CONFLICT(room_id, rel) DO UPDATE SET kind=excluded.kind, size=COALESCE(excluded.size, room_file.size), "
                "activity=excluded.activity, outcome=excluded.outcome, reason=excluded.reason, detail=excluded.detail, "
                "accuracy=excluded.accuracy, parts=excluded.parts, diffs=excluded.diffs, number_diffs=excluded.number_diffs, "
                "known=CASE WHEN excluded.findings = room_file.findings OR (excluded.findings IS NULL AND room_file.findings IS NULL) "
                "THEN room_file.known ELSE NULL END, "
                "findings=excluded.findings, pages=excluded.pages, run_id=excluded.run_id, "
                "out_dir=excluded.out_dir, content_hash=excluded.content_hash, single_file=excluded.single_file, "
                "n_files=excluded.n_files, verdict=excluded.verdict, confirmed=0, confirmed_by=NULL, confirmed_at=NULL, "
                "updated_at=excluded.updated_at")


def apply_event(con, room_id: str, job_id: str, ev: dict):
    t, now = ev.get("type"), ev.get("t") or db.now()
    if t == "listing":
        files = ev.get("files") or []
        for f in files:
            con.execute("INSERT INTO room_file(room_id, rel, kind, size, updated_at) VALUES(?,?,?,?,?) "
                        "ON CONFLICT(room_id, rel) DO UPDATE SET kind=excluded.kind, size=excluded.size",
                        (room_id, f["rel"], f.get("kind"), f.get("size"), now))
        have = {f["rel"] for f in files}
        # A file removed from the source goes from the list unless it has a result: one never distilled, a skipped
        # duplicate or a file that could not be read leaves nothing behind (a deleted duplicate used to stay listed).
        for (rel,) in con.execute("SELECT rel FROM room_file WHERE room_id=? AND (outcome IS NULL OR outcome<>'result')",
                                  (room_id,)).fetchall():
            if rel not in have:
                con.execute("DELETE FROM room_file WHERE room_id=? AND rel=?", (room_id, rel))
    elif t == "withdrawn":                           # taken out of the output folder (archived there)
        con.execute("UPDATE room_file SET activity=NULL, confirmed=0, updated_at=? WHERE room_id=? AND rel=?",
                    (now, room_id, ev["rel"]))
    elif t == "start":
        con.execute("UPDATE room_file SET activity='processing', updated_at=? WHERE room_id=? AND rel=?",
                    (now, room_id, ev["rel"]))
    elif t == "unchanged":
        con.execute("UPDATE room_file SET activity=NULL WHERE room_id=? AND rel=?", (room_id, ev["rel"]))
    elif t == "parked":                              # a person put the file aside: it is not being worked on
        con.execute("UPDATE room_file SET activity=NULL WHERE room_id=? AND rel=?", (room_id, ev["rel"]))
    elif t == "published":
        con.execute("UPDATE room_file SET activity=NULL, confirmed=1, confirmed_at=COALESCE(confirmed_at, ?), updated_at=? "
                    "WHERE room_id=? AND rel=?", (now, now, room_id, ev["rel"]))
    elif t == "publish_failed":
        con.execute("UPDATE room_file SET activity=NULL, detail=?, updated_at=? WHERE room_id=? AND rel=?",
                    ("could not be sent to the output folder: " + str(ev.get("error") or "")[:300], now, room_id, ev["rel"]))
    elif t == "file":
        findings = json.dumps((ev.get("findings") or [])[:200], ensure_ascii=False)
        con.execute(_UPSERT_FILE, (room_id, ev["rel"], ev.get("kind"), None, None, ev.get("outcome"), ev.get("reason") or "",
                                   ev.get("detail") or "", ev.get("accuracy"),
                                   json.dumps(ev.get("parts") or {}), ev.get("diffs") or 0, ev.get("number_diffs") or 0,
                                   findings, ev.get("pages"), job_id, ev.get("out_dir"), ev.get("content_hash"),
                                   1 if ev.get("single_file") else 0, ev.get("n_files"), ev.get("verdict"), now))
        con.execute("UPDATE room_file SET read_seconds=?, reused=?, download_seconds=? WHERE room_id=? AND rel=?",
                    (ev.get("read_seconds"), 1 if ev.get("reused") else 0, ev.get("download_seconds"), room_id, ev["rel"]))
        if ev.get("scan"):                           # a scanned file needed OCR: later runs of this room take 2 points
            con.execute("UPDATE room SET points=2 WHERE id=? AND COALESCE(points,1) < 2", (room_id,))


def end_activity(room_id: str):
    """The room's run has ended (finished, failed, cancelled or killed): files it had in hand and never finished go
    back to "not distilled yet" instead of showing as busy for ever. A room runs one job at a time, so every file
    still marked as being processed belonged to that run."""
    def _do():
        con = db.trust_rw()
        try:
            # 'publishing' too: a cancelled publish left 428 files 'accepting' for good, so accepting again found
            # none to send (2026-12-01)
            con.execute("UPDATE room_file SET activity=NULL WHERE room_id=? AND activity IN ('processing', 'publishing')",
                        (room_id,))
            con.commit()
        finally:
            con.close()
    db.trust_write(_do)


class EventReader:
    """Reads a run's event file as it grows and keeps the room's file rows up to date."""

    def __init__(self, room_id: str, job_id: str, path: str):
        self.room_id, self.job_id, self.path, self.offset = room_id, job_id, path, 0

    def poll(self) -> int:
        try:
            with open(self.path, "rb") as f:
                f.seek(self.offset)
                data = f.read()
        except OSError:
            return 0
        end = data.rfind(b"\n")
        if end < 0:
            return 0                                 # a line is still being written
        chunk, self.offset = data[:end + 1], self.offset + end + 1
        n = 0

        fresh = []

        def _do():
            fresh.clear()
            con = db.trust_rw()
            try:
                for line in chunk.decode("utf-8", "replace").splitlines():
                    if not line.strip():
                        continue
                    try:
                        ev = json.loads(line)
                        apply_event(con, self.room_id, self.job_id, ev)
                    except (ValueError, KeyError):
                        continue
                    if ev.get("type") == "file" and ev.get("outcome") == "result" and ev.get("out_dir"):
                        fresh.append(ev["rel"])
                con.commit()
            finally:
                con.close()

        db.trust_write(_do)
        # a new result: keep the distiller's own copy and apply the correction rules to it
        from . import corrections as C
        for rel in fresh:
            try:
                C.on_new_result(self.room_id, rel)
            except Exception:                        # noqa: BLE001 - a rule problem must never stop the run
                import traceback
                traceback.print_exc()
        n = chunk.count(b"\n")
        return n


# ------------------------------------------------------------------ accepting into the knowledge base
def _flagged(r: dict) -> int:
    """Places in a qualifying result a person should still look at (requirements v3 H-1): where the two readings
    disagree, where a figure differs, automatic corrections and rule checks."""
    try:
        fixes = len(json.loads(r.get("corrections") or "[]"))
    except (TypeError, ValueError):
        fixes = 0
    return int(r.get("diffs") or 0) + int(r.get("number_diffs") or 0) + fixes + int(r.get("rule_checks") or 0)


def accept_preview(room: dict) -> dict:
    """What "accept all that qualify" would do now, and which of those files still carry flagged places."""
    rows = _files(room["id"])
    c = {"ok": 0, "below": 0, "published": 0, "publishing": 0}
    risky = []
    for r in rows:
        st = derive_state(r, room)
        if st in c:
            c[st] += 1
        if st == "ok" and _flagged(r):
            risky.append((r["rel"], _flagged(r)))
    risky.sort(key=lambda x: -x[1])
    return {**c, "has_dest": bool(room["dest"]), "dest": (room["dest"] or {}).get("link"), "threshold": room["threshold"],
            "number_guard": room["number_guard"],
            "flagged": {"files": len(risky), "places": sum(n for _, n in risky),
                        "examples": [{"rel": rel, "places": n} for rel, n in risky[:5]]}}


def accept(room_id: str, user: str, rels=None, all_ok: bool = False, force: bool = False,
           checked_flagged: bool = False) -> dict:
    """Send accepted results to the output folder.

    all_ok: every file that meets the threshold. rels: these files; one below the threshold needs force=True (a person
    decides it is good enough, and the published copy says so). Returns {job, count}."""
    room = get_room(room_id)
    if not room["dest"]:
        raise RoomError(422, "choose the output folder first")
    if active_job(room_id):
        raise RoomError(409, "this room is queued or running; wait for it to finish")
    rows = {r["rel"]: r for r in _files(room_id)}
    chosen = []
    if all_ok:
        chosen = [r for r in rows.values() if derive_state(r, room) == "ok"]
        # The places a file lists (formulas drawn as pictures, a page with a few characters missing) are shown in the
        # confirmation as information. They never hold a file whose accuracy meets the threshold (owner's rule,
        # 2026-11-29): a required "I looked at them" tick before accepting NCC volumes at 100 % only confused (2026-11-30).
    for rel in rels or []:
        r = rows.get(rel)
        if r is None:
            raise RoomError(404, f"no such file in this room: {rel}")
        st = derive_state(r, room)
        if st == "ok" or (st == "below" and force):
            chosen.append(r)
        elif st == "below":
            raise RoomError(409, f"{rel} is below the threshold; confirm it to accept it anyway")
        elif st in ("published", "publishing"):
            continue
        else:
            raise RoomError(409, f"{rel} has no result to accept ({st})")
    seen, items = set(), []
    for r in chosen:
        if r["rel"] in seen:
            continue
        seen.add(r["rel"])
        if not r["out_dir"]:
            raise RoomError(409, f"{r['rel']}: its result is missing; run the room again")
        items.append({"rel": r["rel"], "folder": publish_folder(r), "out_dir": r["out_dir"], "content_hash": r["content_hash"], "accuracy": r["accuracy"],
                      "forced": derive_state(r, room) == "below", "by": user, "edition": _edition_out(r.get("edition"))})
    items, gone = _split_missing(room_id, items)
    if gone and not items:
        raise RoomError(409, f"the results of {len(gone)} file(s) are no longer on this machine; they are marked to be "
                             "distilled again: press Run again, then accept them")
    if not items:
        raise RoomError(409, "nothing to accept")
    return {**_queue_publish(room, items, user), "gone": len(gone)}


def _split_missing(room_id: str, items: list):
    """Items whose distilled result is no longer in the room's work folder (cleaned up, a copied volume) cannot be
    sent. They go back to "not distilled yet" so the next run reads them, instead of failing the whole publish."""
    from ..distill import run as RN
    ok, gone = [], []
    for it in items:
        base = RN.longpath(os.path.join(S.room_dir(room_id), "out", it["out_dir"]))
        if os.path.isfile(base) or (os.path.isdir(base) and os.listdir(base)):
            ok.append(it)
        else:
            gone.append(it)
    if gone:
        con = db.trust_rw()
        try:
            for it in gone:
                con.execute("UPDATE room_file SET outcome=NULL, out_dir=NULL, activity=NULL, updated_at=? "
                            "WHERE room_id=? AND rel=?", (db.now(), room_id, it["rel"]))
            con.commit()
        finally:
            con.close()
    return ok, gone


def restamp(room_id: str) -> dict:
    """Send the published files again with their edition lines brought up to date (a newer edition arrived, so an
    older one is now superseded), keeping who accepted each and when. Nothing is distilled again."""
    import datetime as _dt
    room = get_room(room_id)
    if not room["dest"]:
        raise RoomError(422, "choose the output folder first")
    if active_job(room_id):
        raise RoomError(409, "this room is queued or running; wait for it to finish")
    items = []
    for r in _files(room_id):
        if not r["confirmed"] or not r["out_dir"]:
            continue
        at = _dt.datetime.fromtimestamp(r["confirmed_at"]).astimezone().isoformat(timespec="seconds") if r["confirmed_at"] else None
        items.append({"rel": r["rel"], "folder": publish_folder(r), "out_dir": r["out_dir"], "content_hash": r["content_hash"], "accuracy": r["accuracy"],
                      "forced": SC.decide(r["accuracy"], room["threshold"]) == "below",
                      "by": r["confirmed_by"] or "", "at": at, "edition": _edition_out(r.get("edition"))})
    if not items:
        raise RoomError(409, "nothing is published yet")
    return _queue_publish(room, items, None)


def withdraw(room_id: str, rels: list) -> dict:
    """Take published files out of the output folder (moved to its archive, undoable)."""
    room = get_room(room_id)
    if not room["dest"]:
        raise RoomError(422, "choose the output folder first")
    if active_job(room_id):
        raise RoomError(409, "this room is queued or running; wait for it to finish")
    rows = {r["rel"]: r for r in _files(room_id)}
    items = []
    for rel in rels or []:
        r = rows.get(rel)
        if r is None:
            raise RoomError(404, f"no such file in this room: {rel}")
        if not r["confirmed"] or not r["out_dir"]:
            raise RoomError(409, f"{rel} is not published")
        items.append({"rel": rel, "folder": publish_folder(r), "out_dir": r["out_dir"], "content_hash": r["content_hash"], "withdraw": True})
    if not items:
        raise RoomError(409, "nothing to withdraw")
    return _queue_publish(room, items, None)


def reconcile_publish(room_id: str, plan_path: str, since: float, work: str | None = None) -> int:
    """Mark as published the documents of a publish plan that its run already moved into the library, by the run's
    own record (state 'promoted'). Returns how many were newly marked."""
    import glob
    from ..distill import dropbox_io as D
    try:
        with open(plan_path, encoding="utf-8") as f:
            items = json.load(f).get("items") or []
    except (OSError, ValueError):
        return 0
    by_key = {}
    for it in items:
        k = (it.get("out_dir") or "").replace("\\", "/")
        by_key[(k[len("_pending/"):] if k.startswith("_pending/") else k).lower()] = it
    promoted = set()
    folder = os.path.join(work or os.path.join(D.DATA_DIR, "work"), "publish")
    for m in glob.glob(os.path.join(folder, "publish-*.json")):
        try:
            if os.path.getmtime(m) < since:
                continue
            with open(m, encoding="utf-8") as f:
                docs = json.load(f).get("docs") or {}
        except (OSError, ValueError):
            continue
        promoted |= {k.lower() for k, d in docs.items() if d.get("state") == "promoted"}
    hits = [it for k, it in by_key.items() if k in promoted]
    if not hits:
        return 0
    con = db.trust_rw()
    n = 0
    try:
        for it in hits:
            cur = con.execute("UPDATE room_file SET activity=NULL, confirmed=1, confirmed_at=COALESCE(confirmed_at, ?), "
                              "updated_at=? WHERE room_id=? AND rel=? AND COALESCE(confirmed,0)=0",
                              (db.now(), db.now(), room_id, it.get("rel")))
            n += cur.rowcount
        con.commit()
    finally:
        con.close()
    return n


def _queue_publish(room: dict, items: list, user: str | None) -> dict:
    from .queue import queue
    room = ensure_paths(room)
    room_id = room["id"]
    plan = os.path.join(S.room_dir(room_id), f"publish-{uuid.uuid4().hex[:8]}.json")
    os.makedirs(os.path.dirname(plan), exist_ok=True)
    with open(plan, "w", encoding="utf-8") as f:
        json.dump({"items": items}, f, ensure_ascii=False)
    p = {"source_link": target(room["source"]), "dest_link": target(room["dest"]), "publish_from": plan, "room_id": room_id}
    # Publishing only uploads: it needs no OCR, so it takes no capacity points. With one point it waited behind a
    # distilling run that held all 12 points since 1.0.8, so "Accept" sat in the queue for as long as that run took
    # (owner, 2026-12-01). A second publish to the same output folder still waits (dest_key).
    jid = queue.submit("dropbox_sync", json.dumps(p), "queued", room_id=room_id, priority=room["priority"], points=0,
                       dest_key=dest_key(room["dest"]))
    now = db.now()
    con = db.trust_rw()
    try:
        for it in items:
            if user is None:                                 # a re-stamp keeps who accepted it and when
                con.execute("UPDATE room_file SET activity='publishing', updated_at=? WHERE room_id=? AND rel=?",
                            (now, room_id, it["rel"]))
            else:
                con.execute("UPDATE room_file SET activity='publishing', confirmed_by=?, confirmed_at=?, updated_at=? "
                            "WHERE room_id=? AND rel=?", (user, now, now, room_id, it["rel"]))
        con.execute("UPDATE room SET last_job_id=?, updated_at=? WHERE id=?", (jid, now, room_id))
        con.commit()
    finally:
        con.close()
    return {"job": jid, "count": len(items)}


def after_run(job: dict | None):
    """A room that is set to "upload" accepts what qualifies by itself once its distilling run has finished well."""
    if not job or not job.get("room_id"):
        return
    try:
        p = json.loads(job.get("rel") or "{}")
    except ValueError:
        return
    if p.get("publish_from"):
        return                                              # that was a publishing job
    room = get_room(job["room_id"])
    if room["mode"] == "upload" and room["dest"] and not room["archived"]:
        try:
            accept(room["id"], "automatic (room is set to upload)", all_ok=True)
        except RoomError:
            pass                                            # nothing qualified, or something is already queued


def install_hooks():
    from .queue import queue
    if after_run not in queue.after_done:
        queue.after_done.append(after_run)


# ------------------------------------------------------------------ comparing with the live copy
def _result_row(room: dict, rel: str):
    r = next((x for x in _files(room["id"]) if x["rel"] == rel), None)
    if r is None:
        raise RoomError(404, f"no such file in this room: {rel}")
    if derive_state(r, room) not in ("ok", "below", "published", "publishing") or not r["out_dir"]:
        raise RoomError(409, "this file has no result to compare")
    return r


def compare_file(room: dict, rel: str) -> dict:
    """The new result of one file against the copy now in the output folder."""
    from ..distill import accept as AC
    from ..distill import live as L
    if not room["dest"]:
        raise RoomError(422, "choose the output folder first")
    r = _result_row(room, rel)
    try:
        live = L.open_live(target(room["dest"]))
        out = L.compare(os.path.join(S.room_dir(room["id"]), "out", r["out_dir"]), AC.live_key(r["out_dir"], None, publish_folder(r)), live)
    except L.LiveError as e:
        raise RoomError(e.status, e.message)
    return {"rel": rel, "dest": room["dest"]["link"], "accuracy": r["accuracy"], "state": derive_state(r, room), **out}


def accept_impact(room: dict) -> dict:
    """Of the files that would be accepted now, how many are new to the output folder and how many replace one."""
    from ..distill import accept as AC
    from ..distill import live as L
    if not room["dest"]:
        raise RoomError(422, "choose the output folder first")
    keys = [AC.live_key(r["out_dir"], None, publish_folder(r)) for r in _files(room["id"]) if derive_state(r, room) == "ok" and r["out_dir"]]
    try:
        return L.impact(keys, L.open_live(target(room["dest"])))
    except L.LiveError as e:
        raise RoomError(e.status, e.message)
