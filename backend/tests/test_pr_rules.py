"""The PR rules CI checks (docs/BASELINE.md): version raised, baseline edited or declared unchanged."""
import importlib.util
import pathlib

_p = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "check_pr_rules.py"
_spec = importlib.util.spec_from_file_location("check_pr_rules", _p)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

CODE = ["backend/app/jobs/rooms.py"]


def test_kept_when_version_raised_and_baseline_edited():
    assert R.check("1.0.38", "1.0.40", CODE + ["docs/BASELINE.md"], "") == []


def test_version_not_raised_fails_also_when_equal():
    # the mistake that started this check: 1.0.39 was merged with VERSION still at 1.0.38
    assert R.check("1.0.38", "1.0.38", ["docs/x.md"], "")
    assert R.check("1.0.38", "1.0.37", ["docs/x.md"], "")


def test_versions_compare_as_numbers_not_text():
    assert R.check("1.0.9", "1.0.10", ["docs/x.md"], "") == []
    assert R.check("1.9.0", "1.10.0", ["docs/x.md"], "") == []
    assert R.check("1.0.10", "1.0.9", ["docs/x.md"], "")


def test_bad_version_text_is_reported_not_raised():
    out = R.check("1.0.38", "1.0", ["docs/x.md"], "")
    assert out and "not a version" in out[0]


def test_program_change_needs_baseline_or_unchanged_line():
    assert any("BASELINE" in m for m in R.check("1.0.1", "1.0.2", CODE, "Fixes a crash"))
    for body in ("Baseline: unchanged", "- [x] Baseline: unchanged (restores PUB-4)", "baseline:UNCHANGED"):
        assert R.check("1.0.1", "1.0.2", CODE, body) == [], body


def test_unchanged_must_be_its_own_line_not_a_mention():
    assert R.check("1.0.1", "1.0.2", CODE, "we did not write Baseline: unchanged here") != []
    assert R.check("1.0.1", "1.0.2", CODE, "- [ ] Baseline: changed (edited docs/BASELINE.md)") != []
    # the template's two unticked boxes say nothing yet
    template = (pathlib.Path(__file__).resolve().parents[2] / ".github" / "pull_request_template.md").read_text()
    assert R.check("1.0.1", "1.0.2", CODE, template) != []
    assert R.check("1.0.1", "1.0.2", CODE, template.replace("- [ ] Baseline: unchanged", "- [x] Baseline: unchanged")) == []


def test_docs_or_tests_only_need_no_baseline():
    assert R.check("1.0.1", "1.0.2", ["backend/tests/test_x.py", "README.md"], "") == []


def test_web_and_deploy_count_as_program():
    for f in ("web/src/pages/DistillPage.tsx", "deploy/mac/run.sh"):
        assert R.check("1.0.1", "1.0.2", [f], "") != []


def test_main_exit_codes(tmp_path):
    ch, bd = tmp_path / "c.txt", tmp_path / "b.txt"
    ch.write_text("backend/app/a.py\n\n", encoding="utf-8")
    bd.write_text("Baseline: unchanged\n", encoding="utf-8")
    args = ["--changed", str(ch), "--body", str(bd)]
    assert R.main(["--base-version", "1.0.1", "--head-version", "1.0.2"] + args) == 0
    assert R.main(["--base-version", "1.0.2", "--head-version", "1.0.2"] + args) == 1
