"""Static checks on the Mac/Docker shell scripts the owner double-clicks.

2026-11-29: the start script stopped with "BRANCH?: unbound variable" on a new Mac mini. macOS ships bash 3.2,
which (under `set -u`) reads the bytes of a full-width character written right after `$NAME` as part of the
variable name. Every variable followed by non-ASCII text must be written as `${NAME}`.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
SCRIPTS = sorted(p for p in DEPLOY.rglob("*") if p.suffix in {".command", ".sh"})
UNBRACED_BEFORE_NON_ASCII = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*(?=[^\x00-\x7f])")


def test_scripts_found():
    assert any(p.name == "Fidelity-Docker-启动.command" for p in SCRIPTS)


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: str(p.relative_to(DEPLOY)))
def test_no_unbraced_variable_before_non_ascii(script: Path):
    bad = [
        f"{script.name}:{n}: {line.strip()}"
        for n, line in enumerate(script.read_text(encoding="utf-8").splitlines(), 1)
        if not line.lstrip().startswith("#") and UNBRACED_BEFORE_NON_ASCII.search(line)
    ]
    assert not bad, "write ${NAME} before non-ASCII text:\n" + "\n".join(bad)


def test_pattern_catches_the_2026_11_29_bug():
    assert UNBRACED_BEFORE_NON_ASCII.search('echo "当前在分支 $BRANCH，切换到 main"')
    assert not UNBRACED_BEFORE_NON_ASCII.search('echo "当前在分支 ${BRANCH}，切换到 main"')
    assert not UNBRACED_BEFORE_NON_ASCII.search('echo "version: $OLD → x"')


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not installed")
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: str(p.relative_to(DEPLOY)))
def test_bash_syntax(script: Path):
    first = script.read_text(encoding="utf-8").splitlines()[0]
    if "bash" not in first and "sh" not in first:
        pytest.skip("not a shell script")
    r = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
