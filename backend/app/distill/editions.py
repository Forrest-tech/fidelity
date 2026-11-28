"""Which standard, which edition, which copy (requirements v2, D-1 to D-5).

Files are not the unit people ask about. A library holds the same edition several times (a printed scan, a
searchable copy, an unlocked copy, a protected original), editions replace each other (AS/NZS 3500.1:2018 is
replaced by :2021), and amendments change a base edition. This module works out, for each file of a room:

  identity  — designation such as "AS/NZS 3500.1:2021", read from the document's own title pages first, then
              from its file name, then from its folder (a file named "AS 3500.0 Glossary" in a "2018" folder is,
              by its own title page, the 2003 edition);
  best copy — of several copies of one edition, the one to publish; the others are marked as copies of it;
  status    — current or superseded within this library, and by which edition.

"Current" means the latest edition this library holds. It is not a claim about the publisher's catalogue.
"""
from __future__ import annotations

import collections
import os
import re

_PREFIX = r"(?P<prefix>AS\s*/\s*NZS|AS[\s_-]+NZS|AS|NZS)?"
_NUMBER = r"(?P<number>\d{3,5}(?:\.\d{1,3})?)"
_YEAR = r"(?P<year>(?:19|20)\d{2})"
# in text: "AS/NZS 3500.1:2021", "AS 3500.1—1990"; in names also "AS3500.1 - 1990", "AS-NZS_3500.0-2021", "3500.1-2018"
_IN_TEXT = re.compile(r"\b(?P<prefix>AS\s*/\s*NZS|AS|NZS)\s+" + _NUMBER + r"\s*[:—–]\s*" + _YEAR + r"(?!\d)")
_IN_NAME = re.compile(r"(?:^|[\s_(])" + _PREFIX + r"[\s_-]*" + _NUMBER + r"(?:\s*[-–—:_]\s*" + _YEAR + r")?(?!\d)",
                      re.IGNORECASE)
_AMDT_NAME = re.compile(r"\bAmdt\.?\s*(?P<n>\d+)\s*[-–]\s*(?P<y>(?:19|20)\d{2})", re.IGNORECASE)
_AMDT_TEXT = re.compile(r"Amendment\s+No\.?\s*(?P<n>\d+)\s*(?:\((?P<y>(?:19|20)\d{2})\))?\s+to\s+" + _IN_TEXT.pattern,
                        re.IGNORECASE)
_CONSOLIDATED = re.compile(r"\bamended\b|amendment\s*\d*\s*(?:included|incorporated)", re.IGNORECASE)
# "(+A2)", "+A4-2020", "+A1+A2", "(+A1 & A2)": a text with those amendments merged in (the highest number counts)
_PLUS_A = re.compile(r"\+\s*A\s*(?P<n>\d{1,2})(?:\s*[-–]\s*(?P<y>(?:19|20)\d{2}))?", re.IGNORECASE)
_INCLUDED_N = re.compile(r"amendments?\s*(?P<n>\d{1,2})\s*(?:included|incorporated)", re.IGNORECASE)
# an amendment document starts with its own title; a consolidated text names earlier amendments only further on
AMENDMENT_TITLE_CHARS = 800
IDENTITY_VERSION = 2          # identities stored before this are worked out again (2026-11-28: "+A2" was not read)
_FOLDER_YEAR = re.compile(r"^(?:19|20)\d{2}$")
_UNLOCKED = re.compile(r"已解锁|解锁版|unlocked|decrypted", re.IGNORECASE)
_SCAN_NAME = re.compile(r"\bprinted\b(?!.*converted)", re.IGNORECASE)


def _prefix(p: str | None) -> str:
    p = re.sub(r"[\s_-]+", " ", (p or "").upper()).replace(" / ", "/").replace("AS NZS", "AS/NZS").replace(" ", "")
    return p.replace("AS/NZS", "AS/NZS")


def identify(rel: str, text: str = "") -> dict:
    """{number, prefix, year, designation, amendment, amendment_year, consolidated, basis} for one file.

    `text` is the start of the distilled document (its first pages), when there is a result; `basis` says where the
    year came from: "document" (its own pages), "name", "folder" or "" (unknown)."""
    name = os.path.splitext(rel.rsplit("/", 1)[-1])[0]
    folders = [p for p in rel.strip("/").split("/")[:-1]]
    m = _IN_NAME.search(name)
    number = m.group("number") if m else ""
    prefix = _prefix(m.group("prefix")) if m and m.group("prefix") else ""
    year, basis = (m.group("year"), "name") if m and m.group("year") else ("", "")
    amd = _AMDT_NAME.search(name)
    amendment, amendment_year = (int(amd.group("n")), amd.group("y")) if amd else (None, "")
    plus = [(int(x.group("n")), x.group("y") or "") for x in _PLUS_A.finditer(name)]
    inc = _INCLUDED_N.search(name)
    level, level_year = (max(plus) if plus else ((int(inc.group("n")), "") if inc else (0, "")))
    consolidated = bool(plus) or bool(_CONSOLIDATED.search(name))
    if consolidated and not level:
        level = 1                                      # "Amended": at least one amendment, number not stated
    if text:
        at = _AMDT_TEXT.search(text)
        # Only an amendment's own title makes a file an amendment. A consolidated text (and a full edition) lists
        # earlier amendments in its preface: "Amendment No. 2 (2017) to AS/NZS 5601.2:2013" there made the whole
        # 2013+A3 text count as Amendment 2 (2026-11-28).
        if at and (consolidated or at.start() > AMENDMENT_TITLE_CHARS):
            at = None
        if at and (not number or at.group("number") == number):
            amendment = amendment or int(at.group("n"))
            amendment_year = amendment_year or (at.group("y") or "")
            number, prefix = at.group("number"), _prefix(at.group("prefix"))
            year, basis = at.group("year"), "document"
        else:
            seen = collections.Counter((_prefix(x.group("prefix")), x.group("number"), x.group("year"))
                                       for x in _IN_TEXT.finditer(text) if not number or x.group("number") == number)
            if seen:
                (p, n, y), _ = seen.most_common(1)[0]
                number, prefix = n, p or prefix
                if amendment is None:              # an amendment's own pages name the edition it amends
                    year, basis = y, "document"
    if not year:
        fy = next((f for f in reversed(folders) if _FOLDER_YEAR.match(f)), "")
        if fy:
            year, basis = fy, "folder"
    prefix = prefix or ("AS" if number else "")
    designation = f"{prefix} {number}:{year}" if number and year else (f"{prefix} {number}" if number else "")
    return {"number": number, "prefix": prefix, "year": year, "designation": designation.strip(),
            "amendment": amendment, "amendment_year": amendment_year,
            "consolidated": consolidated, "level": level if amendment is None else 0, "level_year": level_year,
            "basis": basis, "v": IDENTITY_VERSION}


def _rank(row: dict) -> tuple:
    """Higher is a better copy to publish: already published, has a result, more accurate, a searchable copy over a
    printed scan, an unlocked copy over a protected one."""
    name = row["rel"].rsplit("/", 1)[-1]
    return (1 if row.get("confirmed") else 0,
            1 if row.get("outcome") == "result" else 0,
            row.get("accuracy") or 0.0,
            0 if _SCAN_NAME.search(name) else 1,
            1 if _UNLOCKED.search(name) else 0,
            -len(row["rel"]))


def _choose(out: list[dict]):
    """Which file of each edition is published, and why each other one is not (2026-11-28, the owner: "已跳过 ·
    同版本已用" — by what rule, and can it be trusted?).

    Within one edition of one standard (same number and year) the content decides first, the copy second:
      - the text with the most amendments merged in is the edition's text ("+A4" over "+A2", whichever was
        published first; before this an earlier-published "+A2" kept the newer "+A4" out of the library);
      - of several such texts (scan / searchable, protected / unlocked) the best copy (_rank) is published, the others
        are "copy";
      - a text with fewer amendments merged in is "older_consolidation" of it;
      - an amendment document the edition's text already includes is "amendment_included"; a later one (not yet in
        any text) is published on its own, best copy first.
    copy_of names the file that stands for it; cover_reason says why."""
    fam: dict = collections.defaultdict(list)
    for r in out:
        e = r["edition"]
        if e.get("key"):
            fam[(e["number"], e.get("year") or "")].append(r)
    for members in fam.values():
        texts = [r for r in members if r["edition"].get("amendment") is None]
        amds = [r for r in members if r["edition"].get("amendment") is not None]
        top = max((r["edition"].get("level") or 0 for r in texts), default=0)
        best = max((r for r in texts if (r["edition"].get("level") or 0) == top), key=_rank) if texts else None
        for r in texts:
            e = r["edition"]
            e["copy_of"] = None if r is best else best["rel"]
            e["cover_reason"] = "" if r is best else ("copy" if (e.get("level") or 0) == top else "older_consolidation")
        by_n: dict = collections.defaultdict(list)
        for r in amds:
            by_n[r["edition"]["amendment"]].append(r)
        for n, same in by_n.items():
            if best is not None and n <= top:
                for r in same:
                    r["edition"]["copy_of"], r["edition"]["cover_reason"] = best["rel"], "amendment_included"
                continue
            first = max(same, key=_rank)
            for r in same:
                r["edition"]["copy_of"] = None if r is first else first["rel"]
                r["edition"]["cover_reason"] = "" if r is first else "copy"
        for r in members:
            r["edition"]["copies"] = sum(1 for x in members if x is r or x["edition"].get("copy_of") == r["rel"]) \
                if not r["edition"].get("copy_of") else 1


def registry(rows: list[dict], code: dict | None = None) -> list[dict]:
    """Each row gets `edition`: {…identity, key, status, superseded_by, copy_of, copies}.

    key       — one edition (or one amendment, or one consolidated text) of one standard;
    copy_of   — set on every copy except the best one: the rel of the copy that represents the edition;
    status    — "current" or "superseded" within this library ("" when the file names no standard);
    superseded_by — designation of the latest edition this library holds of the same standard."""
    out = [dict(r) for r in rows]
    groups: dict = collections.defaultdict(list)
    latest: dict = {}
    for r in out:
        e = dict(r.get("edition") or {})
        if not e.get("number"):
            r["edition"] = {**e, "key": "", "status": "", "superseded_by": "", "copy_of": None, "copies": 1}
            continue
        kind = (f"amendment {e['amendment']}" if e.get("amendment") is not None
                else f"with amendments to {e.get('level')}" if e.get("level") else "edition")
        e["key"] = f"{e['number']}:{e['year']}:{kind}"
        r["edition"] = e
        groups[e["key"]].append(r)
        if e.get("year") and kind != "amendment" and (e["number"] not in latest or e["year"] > latest[e["number"]]["year"]):
            latest[e["number"]] = e
    # a name says "AS 3500.1-2015" where the standard has been joint (AS/NZS) since an earlier edition: take the
    # joint prefix another file of the same standard states outright, in its pages or its name, for that year or earlier
    joint = collections.defaultdict(list)
    for r in out:
        e = r["edition"]
        if e.get("basis") in ("document", "name") and e.get("prefix") == "AS/NZS" and e.get("year"):
            joint[e["number"]].append(e["year"])
    for r in out:
        e = r["edition"]
        if e.get("key") and e.get("basis") != "document" and e.get("prefix") == "AS" and e.get("year")                 and any(y <= e["year"] for y in joint.get(e["number"], [])):
            e["prefix"] = "AS/NZS"
            e["designation"] = f"AS/NZS {e['number']}:{e['year']}"
    for n, top in latest.items():
        latest[n] = next(r["edition"] for r in out if r["edition"].get("key") == top["key"])
    _choose(out)
    refs = code or {}
    for r in out:
        e = r["edition"]
        if not e.get("key"):
            continue
        top = latest.get(e["number"])
        newer = bool(top and e.get("year") and top["year"] > e["year"])
        e["status"] = "superseded" if newer else "current"
        e["superseded_by"] = top["designation"] if newer else ""
        # what the building code calls up (references.py): the authority, not "newest in this library"
        called = refs.get(e["number"], [])
        e["called_up_by"] = ", ".join(c["clauses"][:6]) + (" …" if len(c["clauses"]) > 6 else "")             if (c := next((c for c in called if c["year"] == e.get("year")), None)) else ""
        code_top = max(called, key=lambda c: c["year"]) if called else None
        # only on the library's newest edition: older ones already point to it
        e["newer_edition"] = (code_top["designation"]
                              if code_top and not newer and e.get("year") and code_top["year"] > e["year"] else "")
    return out


def missing_editions(rows: list[dict], code: dict | None) -> list[dict]:
    """Editions the building code calls up, of standards this room holds, that the room does not hold."""
    held = {(r["edition"].get("number"), r["edition"].get("year")) for r in rows if r["edition"].get("key")}
    numbers = {n for n, _ in held}
    out = []
    for n in sorted(numbers):
        for c in (code or {}).get(n, []):
            if (n, c["year"]) not in held:
                out.append({"designation": c["designation"], "title": c.get("title", ""), "clauses": c["clauses"]})
    return out


def stamp_lines(edition: dict | None) -> list[str]:
    """Front-matter lines that tell a reader (and the AI) which edition a file is and whether it is in force here."""
    if not edition or not edition.get("designation"):
        return []
    q = lambda s: '"' + str(s).replace('"', '\\"') + '"'       # noqa: E731
    lines = [f"edition: {q(edition['designation'])}"]
    if edition.get("number") and edition.get("year"):           # the old name parser left ids like "AS 3500.1-"
        lines += [f"std_id: {q((edition.get('prefix', '') + ' ' + edition['number']).strip())}",
                  f"std_year: {q(edition['year'])}"]
    if edition.get("amendment") is not None:
        lines.append(f"amends: {q(edition['designation'])}")
        lines.append(f"amendment: {edition['amendment']}" + (f" ({edition['amendment_year']})" if edition.get("amendment_year") else ""))
    if edition.get("status"):
        lines.append(f"edition_status: {'superseded' if edition['status'] == 'superseded' else 'published'}")
    if edition.get("superseded_by"):
        lines.append(f"superseded_by: {q(edition['superseded_by'])}")
    if edition.get("called_up_by"):
        lines.append(f"called_up_by: {q(CODE + ' ' + edition['called_up_by'])}")
    if edition.get("newer_edition"):
        lines.append(f"newer_edition: {q(edition['newer_edition'] + ' (called up by ' + CODE + '; not held in this library)')}")
    return lines


CODE = "NCC 2025"


BANNER_MARK = "<!-- fidelity:edition -->"


def banner(edition: dict | None) -> str:
    """One line at the top of the body for a superseded edition, so an answer from it says so."""
    if not edition or edition.get("status") != "superseded" or not edition.get("superseded_by"):
        return ""
    what = edition["designation"] + (f" Amendment {edition['amendment']}" if edition.get("amendment") is not None else "")
    if edition.get("called_up_by"):                     # replaced here, yet the code still relies on it
        return (f"{BANNER_MARK}\n> ⚠️ **Older edition.** {what} has been replaced by {edition['superseded_by']} in this "
                f"library, but {CODE} still calls up this edition for {edition['called_up_by']}.\n")
    return (f"{BANNER_MARK}\n> ⚠️ **Superseded edition.** {what} has been replaced by {edition['superseded_by']} "
            f"(the latest edition in this library). Use it only for work under the older edition.\n")
