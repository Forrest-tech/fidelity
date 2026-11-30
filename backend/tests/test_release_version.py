"""The release number the owner reads at the bottom of the overview (2026-11-30)."""
import re

from fastapi.testclient import TestClient

from app import version
from app.main import app


def test_release_is_a_semantic_version_and_is_served_by_health():
    v = version.release()
    assert re.fullmatch(r"\d+\.\d+\.\d+", v) and tuple(map(int, v.split("."))) >= (1, 0, 1)
    body = TestClient(app).get("/api/v1/health").json()
    assert body["version"] == v and body["commit"]
