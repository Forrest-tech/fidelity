"""docs/BASELINE.md is the system's agreed behaviour; every test a line names must exist (OPS-4), so renaming or
deleting a test cannot leave a line silently unproven."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASELINE = ROOT / "docs" / "BASELINE.md"
PY = re.compile(r"`(test_[a-z0-9_]+\.py)::(test_[a-z0-9_]+)`")
TSX = re.compile(r"`([a-z0-9-]+\.test\.tsx) › \"([^\"]+)\"`")
ROW = re.compile(r"^\| ([A-Z]+-\d+) \|", re.MULTILINE)


def _text():
    return BASELINE.read_text(encoding="utf-8")


def _section(text, name):
    """The rows of the behaviour tables, without the "Replaced" history."""
    return text.split("## Replaced")[0] if name == "current" else text.split("## Replaced")[1]


def test_every_named_test_exists():
    text = _text()
    missing = []
    for f, name in PY.findall(text):
        p = ROOT / "backend" / "tests" / f
        if not p.exists() or not re.search(rf"def {name}\b", p.read_text(encoding="utf-8")):
            missing.append(f"{f}::{name}")
    for f, title in TSX.findall(text):
        p = ROOT / "web" / "src" / "test" / f
        if not p.exists() or title not in p.read_text(encoding="utf-8"):
            missing.append(f'{f} › "{title}"')
    assert not missing, "tests named in docs/BASELINE.md that do not exist:\n" + "\n".join(missing)
    assert len(PY.findall(text)) > 60 and TSX.findall(text)          # the patterns still match the file's format


def test_every_line_has_a_proof_or_says_it_has_none():
    for row in _section(_text(), "current").splitlines():
        if ROW.match(row):
            assert PY.search(row) or TSX.search(row) or "(no test" in row, row


def test_ids_are_unique_and_replaced_rows_name_a_current_id():
    current = ROW.findall(_section(_text(), "current"))
    assert len(current) == len(set(current)), "an ID is used twice"
    for row in _section(_text(), "replaced").splitlines():
        cells = [c.strip() for c in row.strip("|").split("|")]
        if len(cells) == 4 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", cells[0]):
            assert cells[1] in current, row


def test_a_missing_test_would_be_caught(tmp_path):
    # the check itself: a name that is not in the file must not match
    p = ROOT / "backend" / "tests" / "test_pr_rules.py"
    assert re.search(r"def test_version_not_raised_fails_also_when_equal\b", p.read_text())
    assert not re.search(r"def test_version_not_raised\b", p.read_text())


# Wordings the owner replaced that also stood in CLAUDE.md's standing rules (2026-12-02: rules 8 and 12 still said
# drawings are not published and low scans wait for a person, after the baseline had changed). CLAUDE.md wins over the
# baseline, so a stale rule there misleads every new agent. When a "Replaced" row changes something CLAUDE.md states,
# add the old wording here.
STALE_IN_CLAUDE = (
    "but not published to the library",
    "They show in grey",
    "waits for a person",
)


def test_claude_md_does_not_keep_wordings_the_baseline_replaced():
    rules = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    kept = [p for p in STALE_IN_CLAUDE if p in rules]
    assert not kept, f"CLAUDE.md still says {kept}: update the rule to match docs/BASELINE.md (or the baseline)"


def test_baseline_ids_named_in_claude_md_exist():
    current = set(ROW.findall(_section(_text(), "current")))
    named = set(re.findall(r"BASELINE ([A-Z]+-\d+)", (ROOT / "CLAUDE.md").read_text(encoding="utf-8")))
    assert named and named <= current, f"CLAUDE.md names baseline lines that do not exist: {named - current}"
