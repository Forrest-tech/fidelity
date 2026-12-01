"""Auth and role enforcement on /api/v1 (spec section 8, Phase 1 done-when)."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.auth.models import Role, User
from app.auth.schemas import UserCreate
from app.auth.users import UserManager
from app.main import app
from app.migrate import upgrade
from app.orm import SessionLocal
from fastapi_users.db import SQLAlchemyUserDatabase

PW = "correct-horse-battery"


async def _mk(email, role):
    async with SessionLocal() as s:
        await UserManager(SQLAlchemyUserDatabase(s, User)).create(
            UserCreate(email=email, password=PW, role=role, is_verified=True))


@pytest.fixture(scope="module")
def users():
    upgrade()
    for r in Role:
        asyncio.run(_mk("%s@example.com" % r.value, r))


def client():
    # no `with`: do not run the app's startup (instance lock, worker threads)
    return TestClient(app)


def login(role):
    c = client()
    r = c.post("/api/v1/auth/login", data={"username": "%s@example.com" % role, "password": PW})
    assert r.status_code in (200, 204), r.text
    return c


def test_unauthenticated_requests_refused(users):
    c = client()
    for path in ("/api/v1/sources", "/api/v1/files", "/api/v1/stats", "/api/v1/me", "/api/v1/users/me"):
        assert c.get(path).status_code == 401, path


def test_legacy_unversioned_api_is_off_by_default(users):
    assert client().get("/api/sources").status_code in (404, 405)


def test_wrong_password_refused(users):
    r = client().post("/api/v1/auth/login", data={"username": "admin@example.com", "password": "nope-nope-nope"})
    assert r.status_code == 400


def test_login_sets_httponly_cookie(users):
    r = client().post("/api/v1/auth/login", data={"username": "viewer@example.com", "password": PW})
    assert "httponly" in r.headers["set-cookie"].lower()


def test_me_returns_role(users):
    assert login("reviewer").get("/api/v1/me").json()["role"] == "reviewer"


def test_viewer_can_read_but_not_mutate(users):
    c = login("viewer")
    assert c.get("/api/v1/sources").status_code == 200
    assert c.post("/api/v1/sources", json={}).status_code == 403
    assert c.delete("/api/v1/sources/x").status_code == 403


def test_reviewer_passes_role_gate(users):
    # an invalid body yields 422 (validation), i.e. the role gate was passed
    assert login("reviewer").post("/api/v1/sources", json={}).status_code != 403


def test_user_management_is_admin_only(users):
    body = {"email": "new@example.com", "password": PW, "role": "viewer"}
    assert login("reviewer").post("/api/v1/users/register", json=body).status_code == 403
    assert login("admin").post("/api/v1/users/register", json=body).status_code == 201


def test_weak_password_rejected(users):
    body = {"email": "weak@example.com", "password": "short", "role": "viewer"}
    assert login("admin").post("/api/v1/users/register", json=body).status_code == 400


def test_login_rate_limited_and_audited(users):
    import asyncio as _a
    from sqlalchemy import select, func
    from app.auth import guard
    from app.auth.models import AuditLog
    guard.reset()
    c = client()
    bad = {"username": "admin@example.com", "password": "wrong-wrong-wrong"}
    codes = [c.post("/api/v1/auth/login", data=bad).status_code for _ in range(6)]
    assert codes[:5] == [400] * 5 and codes[5] == 429
    good = {"username": "admin@example.com", "password": PW}
    assert c.post("/api/v1/auth/login", data=good).status_code == 429  # locked out even with right password
    guard.reset()

    async def count():
        async with SessionLocal() as s:
            return (await s.execute(select(func.count()).select_from(AuditLog).where(AuditLog.action == "login_failed"))).scalar()
    assert _a.run(count()) >= 5


def test_mutations_are_audited(users):
    import asyncio as _a
    from sqlalchemy import select
    from app.auth import guard
    from app.auth.models import AuditLog
    guard.reset()
    login("viewer").post("/api/v1/sources", json={})

    async def rows():
        async with SessionLocal() as s:
            return (await s.execute(select(AuditLog).where(AuditLog.target == "/api/v1/sources"))).scalars().all()
    r = _a.run(rows())
    assert r and r[-1].action == "POST 403" and r[-1].user_id is not None


def test_a_session_in_use_is_renewed_and_an_old_or_forged_one_is_not(users, monkeypatch):
    """Owner, 2026-11-30: the session ran out 8 hours after sign-in while the page was in use."""
    import time
    from fastapi_users.jwt import decode_jwt, generate_jwt
    from app.auth import users as AU
    c = login("admin")
    tok = c.cookies.get("fidelity_session")
    assert AU.renew_session(tok) is None                                  # just issued: nothing to renew yet
    data = decode_jwt(tok, AU.SECRET, ["fastapi-users:auth"])
    old = generate_jwt({k: v for k, v in data.items() if k != "exp"}, AU.SECRET, 3600)   # one hour left
    c.cookies.clear()
    c.cookies.set("fidelity_session", old)
    r = c.get("/api/v1/me")
    assert r.status_code == 200
    fresh = r.cookies.get("fidelity_session")
    assert fresh and decode_jwt(fresh, AU.SECRET, ["fastapi-users:auth"])["exp"] > time.time() + AU.SESSION_SECONDS - 60
    assert AU.renew_session(generate_jwt(dict(data), "not-the-secret", 3600)) is None     # forged
    expired = generate_jwt({k: v for k, v in data.items() if k != "exp"}, AU.SECRET, -10)
    c2 = client()
    c2.cookies.set("fidelity_session", expired)
    r = c2.get("/api/v1/me")
    assert r.status_code == 401 and "fidelity_session" not in r.cookies                    # never brought back
