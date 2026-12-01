# -*- coding: utf-8 -*-
"""TOC-driven structure: match bookmarks to heading rows, cut chapter chunks,
render Markdown with page markers. Content is never paraphrased: every output
character comes from the PDF text layer (only whitespace/markup is added)."""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field

from .triage import scan_instructions
from .pdf_extract import Row, Table, clean_text, UNREADABLE_RE, formula_span

UNREADABLE_MARK = "⚠️[formula/symbols not readable in source text layer — check source page]"

CLAUSE_ID = r"(?:[A-J]\d{1,2}[GPDVOF]\d{1,2}|S\d{1,2}C\d{1,2}[a-z]?|H\d{1,2}[GPDVOF]\d{1,2})"
CLAUSE_ID_RE = re.compile(r"\b(" + CLAUSE_ID + r")\b")
STATE_RE = r"(?:ACT|NSW|NT|QLD|SA|TAS|VIC|WA)"
# Australian/NZ Standards number their clauses 1.2, 5.3.3.3, and appendix clauses A2.1 / B3.2.1. Only a heading that
# starts with such a number and goes on with a title counts (body text has decimals like "1.5 m" everywhere).
# A clause added by an amendment carries a letter: 1.8.11A, 6.10.1.14A (AS/NZS 5601.1:2013 Amendment 2).
AS_CLAUSE_RE = re.compile(r"^((?:\d{1,2}|[A-Z]\d{1,2})(?:\.\d{1,3}){1,4}[A-Z]?)\.?\s+(?=[A-Z(])")


def key(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", clean_text(s).lower())


def display_title(raw: str) -> str:
    parts = [p.strip() for p in clean_text(raw).replace("\t", "\u0001").split("\u0001")]
    parts = [re.sub(r"\s+", " ", p) for p in parts if p.strip()]
    return " ".join(parts)


@dataclass
class TocEntry:
    level: int
    title: str
    page: int
    seq: int
    row: Row | None = None

    @property
    def clause_id(self):
        m = re.match(r"^(?:" + STATE_RE + r" )?(" + CLAUSE_ID + r")\b", self.title)
        if m:
            return m.group(1)
        m = AS_CLAUSE_RE.match(self.title)      # an Australian Standard's numbered clause: "5.3.3.3 Communication…"
        return m.group(1) if m else None


def normalize_toc(toc):
    # a bookmark that points to no page of this document (a CD menu's links to other files: "MAIN MENU", "Part 0:
    # Glossary ...", page -1) is no heading of it; counted, a one-page WSA 02 file scored 77.8 % (2026-12-01)
    entries = [TocEntry(lv, display_title(t), p, i) for i, (lv, t, p) in enumerate(toc) if display_title(t) and p and p >= 1]
    # drop wrapper levels that hold a single entry (e.g. a document-title bookmark)
    while entries:
        top = min(e.level for e in entries)
        tops = [e for e in entries if e.level == top]
        if len(tops) == 1 and len(entries) > 1:
            entries = [e for e in entries if e is not tops[0]]
            continue
        break
    if entries:
        top = min(e.level for e in entries)
        for e in entries:
            e.level = e.level - top + 1
    return entries


def toc_is_usable(entries, page_count):
    if len(entries) < max(5, page_count / 40):
        return False
    back = sum(1 for a, b in zip(entries, entries[1:]) if b.page < a.page)
    return back <= len(entries) * 0.02


_FALLBACK_HEAD = re.compile(
    r"^(Section [A-Z]\b|Part [A-Z]\d+\b|Specification \d+\b|Schedule \d+\b|" + CLAUSE_ID + r"\b)")


_AS_SECTION = re.compile(r"^(?:SECTION|Section|APPENDIX|Appendix)\s+(\d{1,2}|[A-Z])\b(?=\s+\S)")
_AS_BARE_APPENDIX = re.compile(r"^(?:APPENDIX|Appendix)\s+[A-Z]$")


def fallback_toc(pages):
    """No usable bookmarks: bold rows that look like NCC headings, or else like an Australian Standard's."""
    out = _fallback_ncc(pages)
    return out if len(out) >= 5 else (_fallback_as(pages) or out)


def _fallback_as(pages):
    """`Section 5 Installation of …` / `Appendix A …` (level 1), `5.3 …` (2), `5.3.3 …` and deeper (3). Used only
    when the NCC patterns find almost nothing, and only when at least two numbered sections are found."""
    found = []
    for pg in pages:
        rows = [it for it in pg.items if isinstance(it, Row)]
        for i, it in enumerate(rows):
            if not (it.all_bold and len(it.text) < 160):
                continue
            t = it.text.strip()
            if _AS_BARE_APPENDIX.match(t) and i + 1 < len(rows) and rows[i + 1].all_bold:
                # "Appendix A" with its title on the next line: fold that row into the heading, as bookmarks do
                it.spans = it.spans + [type(it.spans[0])(" ", False, False, 0)] + rows[i + 1].spans
                rows[i + 1].kind = "consumed"
                lv = 1
            elif _AS_SECTION.match(t):
                lv = 1
            elif (m := AS_CLAUSE_RE.match(t)) and len(t) > len(m.group(1)) + 2:
                lv = 2 if m.group(1).count(".") == 1 else 3
            else:
                continue
            found.append((lv, it, pg.number))
    if sum(1 for lv, _, _ in found if lv == 1) < 2:
        return []
    out = []
    for lv, it, page in found:
        e = TocEntry(lv, it.text, page, len(out), row=it)
        it.kind, it.toc = "heading", e
        out.append(e)
    return out


def _fallback_ncc(pages):
    """Bold rows that look like NCC headings."""
    out = []
    cur_code = None
    for pg in pages:
        for it in pg.items:
            if isinstance(it, Row) and it.all_bold and len(it.text) < 160:
                m = _FALLBACK_HEAD.match(it.text)
                if not m:
                    continue
                t = m.group(1)
                if len(it.text.strip()) < len(t) + 3:
                    continue          # bare ID (running header), not a titled heading
                lv = 1 if t.startswith("Section") else 2 if t.split()[0] in ("Part", "Specification", "Schedule") else 3
                e = TocEntry(lv, it.text, pg.number, len(out), row=it)
                it.kind, it.toc = "heading", e
                out.append(e)
                # excerpts may omit Part title pages: when the clause prefix changes
                # without a Part heading, start a new part there (named from the ID only)
                pm = re.match(r"^Part ([A-Z]\d+)", t) or re.match(r"^Specification (\d+)", t)
                if lv == 2 and pm:
                    cur_code = pm.group(1) if t.startswith("Part") else "S" + pm.group(1)
                elif lv == 3:
                    cm = re.match(r"^([A-J]\d{1,2})[GPDVOF]\d", t) or re.match(r"^(S\d{1,2})C\d", t)
                    code = cm.group(1) if cm else None
                    if code and code != cur_code:
                        label = f"Specification {code[1:]}" if code.startswith("S") else f"Part {code}"
                        it.part_break = TocEntry(2, label, pg.number, len(out))
                        cur_code = code
    return out


_NUMBERED_TITLE = re.compile(r"^(?:\d+(?:\.\d+)*|[A-Z]\d+(?:\.\d+)*)[A-Z]?[.)]?\s")
# a licence stamp printed in the margin ("Accessed by ... [AVAILABLE SUPERSEDED]") is sometimes
# glued in front of the first row of the text beside it
_MARGIN_STAMP = re.compile(
    r"^(?:Accessed by .{3,90}? on \d{1,2} \w{3} \d{4}(?: \[[A-Z ]+\]| \(Document currency not guaranteed when printed\))?"
    r"|Licensed to .{3,70}? on \d{1,2} \w{3} \d{4}\.(?: For Committee [\w-]+ use only)?"
    r"|[A-Z]\d{1,2}(?= \d))", re.I)


def _split_row(pages, rows, i, nkey, first_row_of_page):
    """Split rows[i] after its first `nkey` alphanumeric characters into two rows, so a heading
    that is printed run-in ("1.1 SCOPE This Standard sets out...") can be separated from the
    body text that follows it on the same line. Returns True when it split."""
    r = rows[i]
    n = 0
    for si, sp in enumerate(r.spans):
        for ci, ch in enumerate(sp.text):
            n += len(key(ch))
            if n < nkey:
                continue
            if n > nkey:                      # a ligature straddles the boundary: leave the row alone
                return False
            head_sp = type(sp)(sp.text[:ci + 1], sp.italic, sp.bold, sp.size)
            rest_sp = type(sp)(sp.text[ci + 1:].lstrip(), sp.italic, sp.bold, sp.size)
            body = Row(r.page, r.bbox, ([rest_sp] if rest_sp.text else []) + r.spans[si + 1:], r.box, "row")
            if not body.text:
                return False
            r.spans = r.spans[:si] + [head_sp]
            items = pages[r.page - 1].items
            at = next(k for k, it in enumerate(items) if it is r)
            items.insert(at + 1, body)
            rows.insert(i + 1, body)
            for pg_no, idx in first_row_of_page.items():
                if idx > i:
                    first_row_of_page[pg_no] = idx + 1
            return True
    return False


def printed_on_page(pages, e) -> bool:
    """Is a bookmark's title printed on the page it points to (or the next one)? Export tools add bookmarks of their
    own ("Slide 3", "Drawing View12", "Sheet1", "SALES PAGE 1") that are no text of the document (2026-12-01:
    brochures with text and numbers at 100 % scored 78-82 % for 'missing' headings like these)."""
    tk = key(e.title)
    if not tk:
        return False
    for p in (e.page, e.page + 1):
        if 1 <= p <= len(pages):
            txt = key(" ".join(it.text for it in pages[p - 1].items if isinstance(it, Row)))
            if tk in txt:
                return True
    return False


# "Chapter 11" printed over the title, while the outline says "11. Title" (Rheem Hot Water Manual, 2026-12-01: five of
# its six chapters were reported as missing headings, text and numbers at 100 %)
_LABEL_WORD = re.compile(r"^(?:chapter|section|part)(?=\d)", re.I)


def match_headings(pages, entries):
    """Attach each TOC entry to the row that prints it. Returns unmatched entries."""
    rows = [it for pg in pages for it in pg.items if isinstance(it, Row)]
    first_row_of_page = {}
    for i, r in enumerate(rows):
        first_row_of_page.setdefault(r.page, i)
    pos = 0
    unmatched = []
    for e in entries:
        if e.row is not None:
            continue
        tk = key(e.title)
        if not tk:
            unmatched.append(e)
            continue
        start = max(pos, first_row_of_page.get(max(1, e.page - 1), pos))
        numbered = bool(_NUMBERED_TITLE.match(e.title)) and len(tk) >= 4
        found = None
        # Reading order is not always the contents order (two-column pages list the left column
        # first), so when nothing is found ahead of the cursor, search the page again from its top.
        page_top = first_row_of_page.get(max(1, e.page - 1), pos)
        for start in ([start] + ([page_top] if page_top < start else [])):
            for i in itertools.count(start):      # rows may grow while we split run-in headings
                if i >= len(rows):
                    break
                r = rows[i]
                if r.page > e.page + 1:
                    break
                if r.kind == "heading" or (r.box is not None and not r.all_bold):
                    continue
                rk = key(r.text)
                labelled = False
                if tk[:1].isdigit():                   # the row starts with a label word the outline leaves out
                    m_label = _LABEL_WORD.match(rk)
                    if m_label and len(rk) > len(m_label.group(0)):
                        rk, labelled = rk[m_label.end():], True
                if numbered and r.kind == "row" and not labelled:
                    ms = _MARGIN_STAMP.match(r.text)
                    sk = key(ms.group(0)) if ms else ""
                    if sk and rk[len(sk):].startswith(tk) and _split_row(pages, rows, i, len(sk), first_row_of_page):
                        continue                  # the stamp is its own row now; the heading row is next
                # a one-letter typo in the bookmark ("admiztures") must not lose the heading
                near = (numbered and len(tk) >= 10 and len(rk) >= len(tk) and not rk.startswith(tk)
                        and sum(x != y for x, y in zip(rk, tk)) <= 1)
                if not rk or not (rk.startswith(tk) or near or (len(rk) >= 4 and tk.startswith(rk))
                                  or (labelled and tk.startswith(rk))):      # "Chapter 11" alone is the number "11"
                    continue
                if near and len(rk) == len(tk):
                    found = (i, i)
                    break
                if numbered and r.kind == "row" and not labelled and len(rk) > len(tk) and (rk.startswith(tk) or near):
                    # run-in heading: only accept it when it is the first words of the row
                    if _split_row(pages, rows, i, len(tk), first_row_of_page):
                        found = (i, i)
                        break
                # merge wrapped heading rows
                acc, j = rk, i
                while len(acc) < len(tk) and j + 1 < len(rows) and tk.startswith(acc) and j - i < 3:
                    j += 1
                    acc += key(rows[j].text)
                if acc == tk or (acc.startswith(tk) and len(tk) >= 0.8 * len(acc)) or (tk.startswith(acc) and len(acc) >= (0.8 if r.all_bold and len(acc) >= 30 else 0.9) * len(tk)):
                    found = (i, j)
                    break
            order = None
            if not found:
                # two-column headings: "Specification 44" left, title wrapped on the right,
                # so the rows interleave by height — try the orders of 2-3 adjacent bold rows
                for i in range(start, len(rows)):
                    if rows[i].page > e.page + 1:
                        break
                    for w in (2, 3, 4):   # 4: "(normative)" + "Appendix H" + a title wrapped over two lines
                        win = rows[i:i + w]
                        if len(win) < w or any(x.page != win[0].page or x.kind != "row" for x in win):
                            continue
                        # a bold title may be split by a short plain line such as "(informative)"
                        if not any(x.all_bold for x in win) or any(not x.all_bold and len(x.text) > 14 for x in win):
                            continue
                        for perm in itertools.permutations(range(w)):
                            if "".join(key(win[p].text) for p in perm) == tk:
                                found, order = (i, i + w - 1), [i + p for p in perm]
                                break
                        if found:
                            break
                    if found:
                        break
            if found:
                break
        if not found:
            unmatched.append(e)
            continue
        i, j = found
        order = order or list(range(i, j + 1))
        head = rows[order[0]]
        for k in order[1:]:                       # fold continuation rows into the heading
            head.spans = head.spans + [type(head.spans[0])(" ", False, False, 0)] + rows[k].spans
            rows[k].kind = "consumed"
        head.kind = "heading"
        e.row = head
        head.toc = e
        pos = j + 1
    return unmatched


# ---------------------------------------------------------------- chunks

@dataclass
class Chunk:
    l1: TocEntry | None
    l2: TocEntry | None
    items: list = field(default_factory=list)   # (page, label, item)
    seq: int = 0

    @property
    def title(self):
        if self.l2 is not None and self.l1 is not None:
            return f"{self.l1.title} — {self.l2.title}"
        if self.l1 is not None:
            return self.l1.title + (" (introduction)" if self.intro else "")
        if self.l2 is not None:
            return self.l2.title
        return "Front matter"

    intro: bool = False

    @property
    def pages(self):
        ps = [p for p, _, _ in self.items]
        return (min(ps), max(ps)) if ps else (None, None)


def build_chunks(pages, max_chars=120_000):
    chunks: list[Chunk] = []
    cur = Chunk(None, None)
    l1 = None
    for pg in pages:
        if not pg.items:
            cur.items.append((pg.number, pg.label, None))     # keep empty pages accounted for
            continue
        for it in pg.items:
            if isinstance(it, Row) and it.kind == "consumed":
                continue
            if isinstance(it, Row) and it.kind == "heading" and it.toc.level <= 2:
                if cur.items:
                    chunks.append(cur)
                if it.toc.level == 1:
                    l1 = it.toc
                    cur = Chunk(l1, None, intro=True)
                else:
                    cur = Chunk(l1, it.toc)
            elif isinstance(it, Row) and getattr(it, "part_break", None) is not None:
                if cur.items:
                    chunks.append(cur)
                cur = Chunk(l1, it.part_break)
            cur.items.append((pg.number, pg.label, it))
    if cur.items:
        chunks.append(cur)
    # drop "introduction" flag where the L1 node has no children at all
    for i, c in enumerate(chunks):
        if c.intro and not (i + 1 < len(chunks) and chunks[i + 1].l1 is c.l1 and chunks[i + 1].l2 is not None):
            c.intro = False
    # split oversized chunks at clause headings
    out = []
    for c in chunks:
        out.extend(_split(c, max_chars))
    for i, c in enumerate(out, 1):
        c.seq = i
    return out


def _item_len(it):
    if it is None:
        return 0
    if isinstance(it, Table):
        return sum(len(x or "") for r in it.rows for x in r)
    return len(it.text)


def _split(c, max_chars):
    total = sum(_item_len(it) for _, _, it in c.items)
    has_clauses = any(isinstance(it, Row) and it.kind == "heading" and it.toc.level >= 3 for _, _, it in c.items)
    if not has_clauses:
        max_chars = max_chars // 3        # glossaries / long lists: smaller files, named by letter range
    if total <= max_chars:
        return [c]
    def cut(items, is_boundary):
        parts, cur, size = [], [], 0
        prev_page = None
        for rec in items:
            if cur and size > max_chars * 0.6 and is_boundary(rec, prev_page):
                parts.append(cur)
                cur, size = [], 0
            cur.append(rec)
            size += _item_len(rec[2])
            prev_page = rec[0]
        if cur:
            parts.append(cur)
        return parts

    clause = lambda rec, _p: isinstance(rec[2], Row) and rec[2].kind == "heading" and rec[2].toc.level >= 3
    new_page = lambda rec, p: p is not None and rec[0] != p      # no clause headings (e.g. glossary)
    parts = []
    for part in cut(c.items, clause):
        big = sum(_item_len(r[2]) for r in part) > max_chars
        parts.extend(cut(part, new_page) if big else [part])
    out = []
    for n, items in enumerate(parts, 1):
        k = Chunk(c.l1, c.l2, items, intro=c.intro)
        k.part = (n, len(parts))
        out.append(k)
    return out


def merge_chunks(chunks: list[Chunk], max_chars: int) -> list[Chunk]:
    """Plan C2 (2026-11-23): fewer, larger files. Consecutive chunks of the same Section (or Schedule) are joined while
    the joined text stays within `max_chars`, so an AI reads one file of related clauses instead of listing a folder
    and fetching several small ones. A clause is never cut (chunks are joined whole), page markers stay in the text,
    and front matter, a chunk without a Section, and an oversized part stay as they are. The joined chunk keeps the
    first chunk's heading; `merged` holds the chunks it was made from (for its name)."""
    out: list[Chunk] = []
    size = 0
    for c in chunks:
        n = sum(_item_len(it) for _, _, it in c.items)
        prev = out[-1] if out else None
        joinable = (prev is not None and c.l1 is not None and prev.l1 is c.l1 and (c.l2 is not None or c.intro)
                    and (prev.l2 is not None or prev.intro) and not getattr(c, "part", None)
                    and not getattr(prev, "part", None) and size + n <= max_chars)
        if joinable:
            if not getattr(prev, "merged", None):
                first = prev
                prev = Chunk(first.l1, first.l2, list(first.items), intro=first.intro)
                prev.merged = [first]
                out[-1] = prev
            prev.items.extend(c.items)
            prev.merged.append(c)
            size += n
        else:
            out.append(c)
            size = n
    for i, c in enumerate(out, 1):
        c.seq = i
    return out


# ---------------------------------------------------------------- markdown

_MARKER = re.compile(r"^(\((?:\d{1,3}|[a-z]{1,2}|[ivxl]{1,6}|[A-Z]{1,2})\)|•|▪|◦)\s*")
_MD_ESC = re.compile(r"([*_`\\])")


def _esc(s: str) -> str:
    return _MD_ESC.sub(r"\\\1", s)


def row_md(r: Row) -> str:
    out, buf, cur_it = [], [], None

    def flush():
        if not buf:
            return
        t = "".join(buf)
        if cur_it and t.strip():
            lead = t[: len(t) - len(t.lstrip())]
            trail = t[len(t.rstrip()):]
            out.append(f"{lead}*{_esc(t.strip())}*{trail}")
        else:
            out.append(_esc(t))
        buf.clear()

    fs = formula_span([s.text for s in r.spans])
    for idx, s in enumerate(r.spans):
        if fs and fs[0] <= idx <= fs[1]:           # formula with lost operators: one marker, no junk
            if idx == fs[0]:
                flush()
                out.append(" " + UNREADABLE_MARK + " ")
            continue
        it = s.italic and bool(s.text.strip())
        if s.text.strip() and it != cur_it:
            flush()
            cur_it = it
        buf.append(s.text)
    flush()
    txt = re.sub(r"[ ]{2,}", " ", "".join(out)).strip()
    txt = re.sub(r"\*\s*\*", " ", txt) if txt.count("*") % 2 else txt
    return txt


def _page_tag(page, label):
    """Internal page tag (rewritten into library unit markers by `_to_units`)."""
    if label and label != str(page):
        return f"[p.{page} · printed {label}]"
    return f"[p.{page}]"


_TAG_RE = re.compile(r"^\[p\.(\d+)(?: · printed ([^\]]+))?\]$", re.M)


def unit_open(page, chars, flags, printed=None):
    """Library unit marker: <!-- unit: p0002 | src: p.2 | chars: 1460 | flags: - -->"""
    pr = f" | printed: {printed}" if printed else ""
    return f"<!-- unit: p{page:04d} | src: p.{page}{pr} | chars: {chars} | flags: {flags or '-'} -->"


UNIT_CLOSE = "<!-- /unit -->"


def _to_units(md: str) -> str:
    """Wrap each page section (started by an internal [p.N] tag) in a unit marker pair."""
    tags = list(_TAG_RE.finditer(md))
    if not tags:
        return md
    out = [md[:tags[0].start()]]
    for i, m in enumerate(tags):
        end = tags[i + 1].start() if i + 1 < len(tags) else len(md)
        body = md[m.end():end].strip("\n")
        fl = (["unreadable_formula"] if UNREADABLE_MARK in body else []) + (["instruction_like"] if scan_instructions(body) else [])
        flags = ",".join(fl) if fl else "-"
        head = unit_open(int(m.group(1)), len(body), flags, m.group(2))
        out.append(head + "\n\n" + body + "\n\n" + UNIT_CLOSE + "\n\n")
    return "".join(out)


_SLASH_TAIL = re.compile(r"\d+(?:/\d+)+$")
_NUM_FRAGMENT = re.compile(r"\d{1,3}(?=\s|$)")


def _join_wrapped_numbers(c: str) -> str:
    """A slash number that wrapped inside a narrow cell ("120/120/1" + "20") is written joined
    ("120/120/120"). Only that case: lines of a cell that stack separate values ("50", "40",
    "40"...) are left as they are, because joining them would invent numbers."""
    lines = c.split("\n")
    out = [lines[0]]
    for ln in lines[1:]:
        if _SLASH_TAIL.search(out[-1]) and _NUM_FRAGMENT.match(ln) and "/" not in ln.split(" ")[0]:
            out[-1] += ln
        else:
            out.append(ln)
    return "\n".join(out)


def table_grid(t: Table):
    def _cell(c):
        if UNREADABLE_RE.search(c):               # keep readable text around the formula
            fixed = []
            for ln in c.split("\n"):
                bad = [m.start() for m in UNREADABLE_RE.finditer(ln)]
                fixed.append(ln if not bad else ln[:bad[0]] + " " + UNREADABLE_MARK + " " + ln[bad[-1] + 1:])
            c = "\n".join(fixed)
        return _join_wrapped_numbers(c).replace("\n", " ").strip()
    rows = [[_cell(c) if c is not None else None for c in r] for r in t.rows]
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        return [], []
    ncol = max(len(r) for r in rows)
    rows = [r + [None] * (ncol - len(r)) for r in rows]
    notes = []
    # full-width note rows (one text cell, rest merged) become notes below the table
    body = []
    for r in rows:
        filled = [c for c in r if c]
        if len(filled) == 1 and r[0] and all(c is None for c in r[1:]) and len(r[0]) > 60:
            notes.append(r[0])
        else:
            body.append(r)
    if not body:
        return [], notes
    hdr_n = 1
    if len(body) > 2 and any(c is None for c in body[0][1:]):
        hdr_n = 2
    hdr = [list(r) for r in body[:hdr_n]]
    for r in hdr:                                   # horizontal spans in header
        for j in range(1, ncol):
            if r[j] is None:
                r[j] = r[j - 1]
    if hdr_n == 2:
        for j in range(ncol):
            if not hdr[1][j]:
                hdr[1][j] = None
    head = []
    for j in range(ncol):
        vals = []
        for r in hdr:
            v = r[j]
            if v and v not in vals:
                vals.append(v)
        head.append(" — ".join(vals))
    grid = [head] + [[c or "" for c in r] for r in body[hdr_n:]]
    return grid, notes


def table_md(t: Table):
    grid, notes = table_grid(t)
    if not grid:
        return "", notes
    ncol = len(grid[0])
    cell = lambda c: (c or "").replace("|", "\\|")
    lines = ["| " + " | ".join(cell(h) for h in grid[0]) + " |", "|" + "---|" * ncol]
    for r in grid[1:]:
        lines.append("| " + " | ".join(cell(c) for c in r) + " |")
    return "\n".join(lines), notes


def render_chunk(c: Chunk) -> str:
    out: list[str] = []
    para: list[str] = []
    para_box = None
    prev_row: Row | None = None
    last_page = None

    def flush():
        nonlocal para, para_box
        if para:
            text = " ".join(para)
            # one italic term broken by a line wrap: "*Performance* *Requirements*" -> "*Performance Requirements*"
            text = re.sub(r"(?<=\w)\* \*(?=\w)", " ", text)
            if para_box is not None:
                out.append("> " + text)
                out.append(">")
            else:
                out.append(text)
                out.append("")
        para, para_box = [], None

    def end_quote():
        if out and out[-1] == ">":
            out[-1] = ""

    for page, label, it in c.items:
        if page != last_page:
            flush()
            end_quote()
            out.append(_page_tag(page, label))
            out.append("")
            last_page = page
            prev_row = None
            if it is None:
                out.append("*(no text on this page)*")
                out.append("")
        if it is None:
            continue
        if isinstance(it, Table):
            flush()
            end_quote()
            md, notes = table_md(it)
            if md:
                out.append(md)
                out.append("")
            for n in notes:
                out.append(_esc(n))
                out.append("")
            prev_row = None
            continue
        r: Row = it
        if r.kind == "heading":
            flush()
            end_quote()
            lv = min(r.toc.level, 4)
            out.append("#" * lv + " " + _esc(r.text) + f" · p.{page}")
            out.append("")
            prev_row = None
            continue
        text = row_md(r)
        if not text:
            continue
        if r.box != para_box and para:
            flush()
        if para_box is None and r.box is None and out and out[-1] == ">":
            end_quote()
        m = _MARKER.match(r.text)
        gap = (r.bbox[1] - prev_row.bbox[3]) if prev_row is not None else 99
        short_bold = r.all_bold and len(r.text) < 90
        new_para = (not para or m is not None or gap > 4.5 or short_bold
                    or (prev_row is not None and prev_row.all_bold and not r.all_bold))
        if new_para:
            flush()
            if r.box is None and out and out[-1] == ">":
                end_quote()
            if m and m.group(1) in "•▪◦":
                text = "- " + text[len(m.group(0)):].lstrip() if text.startswith(m.group(1)) else text
            if short_bold:
                text = f"**{text.replace('**', '')}**" if "*" not in text else text
                if r.box is not None and r.text.lower().startswith("explanatory information"):
                    text += " *(informative — not mandatory)*"
            para_box = r.box
            para.append(text)
        else:
            if para and para[-1].endswith("-") and not para[-1].endswith(" -"):
                para[-1] = para[-1] + text
            else:
                para.append(text)
        prev_row = r
    flush()
    end_quote()
    md = "\n".join(out)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return _to_units(md).strip() + "\n"
