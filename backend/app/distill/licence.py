"""Who a standards PDF is licensed to, read from the vendor's own watermark (requirement IR-5, D-6).

Standards Australia / SAI Global PDFs stamp every page with a line such as
  "Licensed to <person> on 19 July 2011. Personal use licence only. Storage, distribution or use on network prohibited."
  "Accessed by <organisation> on 07 Jun 2017 (Document currency not guaranteed when printed)"
That line is the primary evidence of the licence a copy was sold under. It is read here so that:
  - the licence inventory is produced from the files themselves, not from memory;
  - copies licensed to someone else, or under terms that forbid network storage or AI use, can be held back;
  - the licensee's name (personal data) is not copied into the published Markdown.
"""
from __future__ import annotations

import collections
import re

_LICENSED = re.compile(r"Licensed to\s+(?P<who>.+?)\s+on\s+(?P<date>\d{1,2}\s+\w+\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})\.?\s*(?P<terms>[^\n]{0,160})",
                       re.IGNORECASE)
_ACCESSED = re.compile(r"Accessed by\s+(?P<who>.+?)\s+on\s+(?P<date>\d{1,2}\s+\w{3,9}\s+\d{4})", re.IGNORECASE)
_TERMS_END = re.compile(r"(?<=prohibited)|(?<=only)|(?<=\))", re.IGNORECASE)

# what a stamp's own words say about the copy (kinds are ordered from most to least restrictive)
KIND_PERSONAL = "personal"        # "Personal use licence only" / "1 user personal user licence"
KIND_COMMITTEE = "committee"      # "For Committee WS-014 use only"
KIND_ORGANISATION = "organisation"  # "Accessed by <organisation>" (an organisation's subscription)
KIND_OTHER = "other"


def _kind(stamp_type: str, terms: str) -> str:
    t = terms.lower()
    if "personal" in t or "1 user" in t:
        return KIND_PERSONAL
    if "committee" in t:
        return KIND_COMMITTEE
    if stamp_type == "accessed":
        return KIND_ORGANISATION
    return KIND_OTHER


def stamps(text: str) -> list[dict]:
    """Every licence stamp in the text, most frequent first: {type, who, date, terms, kind, network_prohibited, count}."""
    seen: collections.Counter = collections.Counter()
    info: dict = {}
    for m in _LICENSED.finditer(text):
        terms = _TERMS_END.split(m.group("terms"))[0].strip(" .")
        k = ("licensed", m.group("who").strip(), m.group("date"), terms)
        seen[k] += 1
        info[k] = m.group("terms")
    for m in _ACCESSED.finditer(text):
        k = ("accessed", m.group("who").strip(), m.group("date"), "")
        seen[k] += 1
        info[k] = ""
    out = []
    for (typ, who, date, terms), n in seen.most_common():
        out.append({"type": typ, "who": who, "date": date, "terms": terms, "kind": _kind(typ, terms),
                    "network_prohibited": "network prohibited" in info[(typ, who, date, terms)].lower(), "count": n})
    return out


def holder(text: str) -> dict | None:
    """The stamp a document carries on most pages, or None when it has none."""
    s = stamps(text)
    return s[0] if s else None


# A whole line that is only a vendor stamp: removed from the text wherever it is printed (along the page edge too) and
# recorded instead (owner's rule: licence marks are recorded, never block publishing). The licensee is personal data.
_STAMP_LINE = re.compile(
    r"^\s*(?:Purchased By\s*:\s*[^.\n]{1,80}\.\s*)?Licensed to\s+.{2,120}?\s+on\s+\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\.?"
    r"[^\n]{0,260}?(?:prohibited|use only)\.?\s*(?:\(\d{5,}\)\.?)?"
    r"\s*(?:Get permission to copy from or network this publication\s+\S+)?\s*$"
    r"|^\s*Accessed by\s+.{3,90}?\s+on\s+\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}"
    r"(?:\s*\[[A-Z ]+\]|\s*\(Document currency not guaranteed when printed\))?\s*$"
    r"|^\s*Licensee:\s*[^\n]{1,80}$"
    # scans: "Copyrighted material distributed by SAI Global and licensed to <org> on 05/16/2023 00:18:50." (OCR'd,
    # so letters may be misread: "materjal", "to.UNSW.c.LIBRARY.on.")
    r"|^\s*Copyrighted\s*mat\w*\s*distributed\s*by\b[^\n]{0,160}?licensed[^\n]{0,120}?\d{1,2}/\d{1,2}/\d{4}[\d:. ]*$"
    # along the page edge of library copies (AS 2304-2011, 2026-11-30): "Copyrighted material licensed by SAI Global
    # <licensee>. Accessed on 2020-02-14." and "Reproduction,distribution,storage or use on a network is prohibited."
    r"|^\s*Copyrighted\s*material\s*licensed\s*by\b[^\n]{0,160}?Accessed\s*on\s*\d{4}-\d{2}-\d{2}\.?\s*$"
    r"|^\s*Reproduction\s*,?\s*distribution\s*,?\s*storage\s*or\s*use\s*on\s*a\s*network\s*is\s*prohibited\.?\s*$",
    re.IGNORECASE)        # the vendor's cover page: "Licensee: <name>"
# The vendor's notice on a copy past its licence period, drawn over every page on a full-page panel
EXPIRED_RE = re.compile(r"^\s*This document has expired\.?(?:\s*To access the current docum\w*[^\n]{0,120})?\s*$", re.IGNORECASE)


def is_stamp_line(text: str) -> bool:
    """True for a line that is nothing but a vendor licence stamp or the "document has expired" notice."""
    return bool(text) and bool(_STAMP_LINE.match(text) or EXPIRED_RE.match(text))


def summary(page_texts: list[str]) -> dict | None:
    """What the copy's licence marks say, without the licensee's name: the main stamp (kind, date, terms, pages) and
    on how many pages the vendor's "document has expired" notice is drawn. None when there is no mark."""
    stamp_pages = sum(1 for t in page_texts if _LICENSED.search(t) or _ACCESSED.search(t))
    expired_pages = sum(1 for t in page_texts if re.search(r"This document has expired", t, re.IGNORECASE))
    main = holder("\n".join(page_texts))
    if not main and not expired_pages:
        return None
    out = {"stamp_pages": stamp_pages, "expired_notice_pages": expired_pages}
    if main:
        out.update(kind=main["kind"], date=main["date"], terms=main["terms"][:160])
    return out


def note(s: dict | None) -> str:
    """One line for the result's front matter."""
    if not s:
        return ""
    parts = []
    if s.get("date"):
        parts.append(f"vendor licence stamp ({s.get('kind')}, {s['date']}) on {s['stamp_pages']} page(s), licensee withheld")
    if s.get("expired_notice_pages"):
        parts.append(f"vendor notice 'This document has expired' drawn over {s['expired_notice_pages']} page(s)")
    return "; ".join(parts) + "; recorded only (owner's rule)"


def redact(text: str) -> str:
    """The text with each stamp's licensee replaced by a placeholder, keeping the rest of the line."""
    text = _LICENSED.sub(lambda m: m.group(0).replace(m.group("who"), "[licensee]", 1), text)
    return _ACCESSED.sub(lambda m: m.group(0).replace(m.group("who"), "[licensee]", 1), text)
