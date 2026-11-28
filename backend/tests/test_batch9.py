"""Batch 9 tests — security re-audit fixes (2026-11-28 report).

M1: TOTP setup/enable require the current password.
L1: body-size limit enforced on the actually-read body (chunked).
L2: register timing oracle — dummy Argon2 on the verified-existing path.
L3: sync job.error is a generic message; the raw exception stays server-side.
L4: delete_account covers the five missed tables + clears auth cookies.
L6: companion headers (CSP prod-only expansion, Referrer-Policy, COOP,
    Clear-Site-Data on logout) + __Secure- cookie prefix (prod-only).
L5 (RLS no-context limits) is a documented tradeoff — NOT changed, no test.
"""
import asyncio
import os
import secrets
import sys
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

os.environ["TEST_DATABASE_URL"] = "sqlite:///./test_cpcompass.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.config as config  # noqa: E402
config.DATABASE_URL = "sqlite:///./test_cpcompass.db"

import app.db as dbmod  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

dbmod.engine = create_engine(
    config.DATABASE_URL, connect_args={"check_same_thread": False})
dbmod.SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=dbmod.engine)

from app import auth, mailer, models  # noqa: E402
from app.cf import CFError  # noqa: E402
from app.config import MAX_BODY_BYTES  # noqa: E402
from app.db import Base  # noqa: E402
import app.main as mainmod  # noqa: E402
from app.main import app  # noqa: E402
import app.sync as syncmod  # noqa: E402
from app.sync import _SYNC_ERROR_MESSAGE  # noqa: E402
from app import ratelimit  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    if os.path.exists("test_cpcompass.db"):
        os.remove("test_cpcompass.db")
    Base.metadata.create_all(bind=dbmod.engine)
    ratelimit.reset()
    yield
    dbmod.engine.dispose()
    if os.path.exists("test_cpcompass.db"):
        os.remove("test_cpcompass.db")


@pytest.fixture()
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def db():
    session = dbmod.SessionLocal()
    yield session
    session.close()


ORIGIN = "http://localhost:5173"


def _user(db, email="a@test.dev", verified=True):
    u = models.User(email=email, password_hash=auth.hash_password("secret123"),
                    email_verified=verified)
    db.add(u)
    db.commit()
    return u


def _tokens(user_id):
    session = dbmod.SessionLocal()
    try:
        return auth.issue_tokens(session, user_id)
    finally:
        session.close()


def _csrf_token():
    return secrets.token_urlsafe(32)


def _auth_headers(user_id):
    tokens = _tokens(user_id)
    csrf = _csrf_token()
    cookie = (f"{auth.ACCESS_COOKIE}={tokens['access_token']}; "
              f"{auth.REFRESH_COOKIE}={tokens['refresh_token']}; "
              f"{auth.CSRF_COOKIE}={csrf}")
    return {"Cookie": cookie, "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _anon_headers():
    csrf = _csrf_token()
    return {"Cookie": f"{auth.CSRF_COOKIE}={csrf}",
            "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _refresh_headers(refresh_token):
    csrf = _csrf_token()
    return {"Cookie": f"{auth.REFRESH_COOKIE}={refresh_token}; "
            f"{auth.CSRF_COOKIE}={csrf}",
            "X-CSRF-Token": csrf, "Origin": ORIGIN}


# ---------------------------------------------------------------------------
# M1 — TOTP setup/enable require the password
# ---------------------------------------------------------------------------
def test_m1_setup_requires_password(client, db):
    user = _user(db)
    headers = _auth_headers(user.id)
    # No body at all -> 422 (password is required).
    res = client.post("/api/v1/auth/2fa/setup", headers=headers)
    assert res.status_code == 422
    # Wrong password -> 401, and no secret is issued.
    res = client.post("/api/v1/auth/2fa/setup",
                      json={"password": "wrong-password"}, headers=headers)
    assert res.status_code == 401
    assert db.query(models.TotpSecret).filter_by(user_id=user.id).first() is None
    # Right password -> 200 with a fresh secret.
    res = client.post("/api/v1/auth/2fa/setup",
                      json={"password": "secret123"}, headers=headers)
    assert res.status_code == 200
    assert res.json()["secret"]
    assert res.json()["otpauth_uri"].startswith("otpauth://totp/")


def test_m1_enable_requires_password(client, db):
    import pyotp

    user = _user(db)
    headers = _auth_headers(user.id)
    res = client.post("/api/v1/auth/2fa/setup",
                      json={"password": "secret123"}, headers=headers)
    secret = res.json()["secret"]
    # Right code + wrong password -> 401, 2FA stays off.
    code = pyotp.TOTP(secret).now()
    res = client.post("/api/v1/auth/2fa/enable",
                      json={"code": code, "password": "wrong-password"},
                      headers=headers)
    assert res.status_code == 401
    assert not db.query(models.User).get(user.id).totp_enabled
    # Right password + wrong code -> 400.
    res = client.post("/api/v1/auth/2fa/enable",
                      json={"code": "000000", "password": "secret123"},
                      headers=headers)
    assert res.status_code == 400
    # No password at all -> 422.
    res = client.post("/api/v1/auth/2fa/enable",
                      json={"code": pyotp.TOTP(secret).now()}, headers=headers)
    assert res.status_code == 422
    # Right code + right password -> 200 with 10 backup codes.
    res = client.post("/api/v1/auth/2fa/enable",
                      json={"code": pyotp.TOTP(secret).now(),
                            "password": "secret123"}, headers=headers)
    assert res.status_code == 200
    assert len(res.json()["backup_codes"]) == 10
    # The endpoint runs in its own session — refresh the test session's
    # cached copy before asserting the new flag.
    db.refresh(user)
    assert user.totp_enabled


def test_m1_setup_when_already_enabled_is_400(client, db):
    user = _user(db)
    user.totp_enabled = True
    db.commit()
    res = client.post("/api/v1/auth/2fa/setup",
                      json={"password": "secret123"},
                      headers=_auth_headers(user.id))
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# L1 — body-size limit on the actually-read body (chunked)
# ---------------------------------------------------------------------------
def test_l1_chunked_body_over_limit_returns_413(client):
    def gen():
        for _ in range(20):
            yield b"x" * 65536  # 20 x 64 KiB = 1.25 MiB, chunked (no length)

    res = client.post("/api/v1/auth/register", content=gen(),
                      headers={**_anon_headers(),
                               "Content-Type": "application/json"})
    assert res.status_code == 413
    assert res.json()["detail"] == "Request body too large"


def test_l1_chunked_small_body_passes(client, monkeypatch):
    monkeypatch.setattr("app.main.mailer.send_verification_code",
                        lambda email, code: True)

    def gen():
        body = b'{"email": "chunk@test.dev", "password": "secret123"}'
        yield body[:20]
        yield body[20:]

    res = client.post("/api/v1/auth/register", content=gen(),
                      headers={**_anon_headers(),
                               "Content-Type": "application/json"})
    assert res.status_code == 201


def test_l1_declared_length_over_limit_returns_413(client):
    res = client.post("/api/v1/auth/register",
                      content=b"x" * (MAX_BODY_BYTES + 1),
                      headers=_anon_headers())
    assert res.status_code == 413


def test_l1_body_just_under_limit_passes(client, monkeypatch):
    monkeypatch.setattr("app.main.mailer.send_verification_code",
                        lambda email, code: True)
    # A register body padded to just under the cap must reach the app
    # (it fails validation there — 422 — instead of 413).
    pad = "x" * (MAX_BODY_BYTES - 200)
    res = client.post("/api/v1/auth/register",
                      content=('{"email": "pad@test.dev", "password": "'
                               + pad + '"}').encode(),
                      headers=_anon_headers())
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# L2 — register timing oracle (dummy Argon2 on the verified-existing path)
# ---------------------------------------------------------------------------
def test_l2_register_existing_verified_runs_dummy_hash(client, db, monkeypatch):
    calls = []
    orig = mainmod.verify_password_dummy

    def recording(password):
        calls.append(password)
        return orig(password)

    monkeypatch.setattr(mainmod, "verify_password_dummy", recording)
    _user(db, email="exists@test.dev", verified=True)
    res = client.post("/api/v1/auth/register",
                      json={"email": "exists@test.dev", "password": "secret123"},
                      headers=_anon_headers())
    assert res.status_code == 201
    assert res.json()["verification_required"] is True
    assert len(calls) == 1


def test_l2_register_new_email_does_not_call_dummy(client, db, monkeypatch):
    calls = []
    orig = mainmod.verify_password_dummy

    def recording(password):
        calls.append(password)
        return orig(password)

    monkeypatch.setattr(mainmod, "verify_password_dummy", recording)
    monkeypatch.setattr("app.main.mailer.send_verification_code",
                        lambda email, code: True)
    res = client.post("/api/v1/auth/register",
                      json={"email": "brand-new@test.dev", "password": "secret123"},
                      headers=_anon_headers())
    assert res.status_code == 201
    assert calls == []


# ---------------------------------------------------------------------------
# L3 — sync job.error is generic; the raw exception stays server-side
# ---------------------------------------------------------------------------
def test_l3_sync_error_is_generic(client, db, monkeypatch):
    user = _user(db)
    db.add(models.CfAccount(user_id=user.id, handle="khalid",
                            handle_norm="khalid"))
    db.commit()
    job = models.SyncJob(user_id=user.id, status="pending")
    db.add(job)
    db.commit()

    async def boom(*args, **kwargs):
        raise Exception("boom SELECT * FROM users WHERE password_hash='x'")

    monkeypatch.setattr(syncmod.cf, "user_status", boom)
    asyncio.run(syncmod.run_sync(db, user, job))
    assert job.status == "failed"
    assert job.error == _SYNC_ERROR_MESSAGE
    assert "SELECT" not in job.error
    res = client.get("/api/v1/sync/status", headers=_auth_headers(user.id))
    assert res.status_code == 200
    assert res.json()["error"] == _SYNC_ERROR_MESSAGE


def test_l3_sync_cferror_is_generic_too(client, db, monkeypatch):
    user = _user(db)
    db.add(models.CfAccount(user_id=user.id, handle="khalid",
                            handle_norm="khalid"))
    db.commit()
    job = models.SyncJob(user_id=user.id, status="pending")
    db.add(job)
    db.commit()

    async def cf_boom(*args, **kwargs):
        raise CFError("CF API blew up: SELECT * FROM submissions -- x")

    monkeypatch.setattr(syncmod.cf, "user_status", cf_boom)
    asyncio.run(syncmod.run_sync(db, user, job))
    assert job.status == "failed"
    assert job.error == _SYNC_ERROR_MESSAGE
    assert "SELECT" not in job.error


# ---------------------------------------------------------------------------
# L4 — delete_account covers the five missed tables + clears cookies
# ---------------------------------------------------------------------------
def test_l4_delete_account_removes_all_rows_and_clears_cookies(client, db):
    user = _user(db)
    prob = models.Problem(contest_id=1, index="A", name="P", rating=800,
                          tags=[])
    db.add(prob)
    db.commit()
    db.add(models.PasswordResetToken(
        user_id=user.id, token_hash="tok",
        expires_at=datetime.utcnow() + timedelta(hours=1)))
    db.add(models.AiHint(user_id=user.id, problem_id=prob.id, step=1,
                         lang="en", text="hint"))
    db.add(models.HintUsage(user_id=user.id))
    db.add(models.PostmortemAnalysis(user_id=user.id, contest_id=1,
                                     lang="en", text="pm", model="m"))
    db.add(models.PostmortemUsage(user_id=user.id, contest_id=1))
    db.commit()
    res = client.request("DELETE", "/api/v1/auth/account",
                         json={"password": "secret123"},
                         headers=_auth_headers(user.id))
    assert res.status_code == 200
    assert res.json() == {"ok": True}
    assert db.query(models.User).filter_by(id=user.id).first() is None
    for model in (models.PasswordResetToken, models.AiHint,
                  models.HintUsage, models.PostmortemAnalysis,
                  models.PostmortemUsage):
        assert db.query(model).filter_by(user_id=user.id).count() == 0
    set_cookie = res.headers.get_list("set-cookie")
    assert any(c.startswith(f"{auth.ACCESS_COOKIE}=") and "Max-Age=0" in c
               for c in set_cookie)
    assert any(c.startswith(f"{auth.REFRESH_COOKIE}=") and "Max-Age=0" in c
               for c in set_cookie)
    assert any(c.startswith(f"{auth.CSRF_COOKIE}=") and "Max-Age=0" in c
               for c in set_cookie)


# ---------------------------------------------------------------------------
# L6 — companion headers + __Secure- prefix
# ---------------------------------------------------------------------------
def test_l6_security_headers_dev(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert res.headers["cross-origin-opener-policy"] == "same-origin-allow-popups"
    assert res.headers["permissions-policy"] == \
        "camera=(), microphone=(), geolocation=()"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["x-content-type-options"] == "nosniff"
    # Dev keeps the narrow CSP so /docs (CDN scripts) keeps working.
    assert res.headers["content-security-policy"] == "frame-ancestors 'none'"


def test_l6_csp_expands_in_prod(client, monkeypatch):
    monkeypatch.setattr(mainmod, "IS_PROD", True)
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers["content-security-policy"] == (
        "script-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'")


def test_l6_cookie_prefix_is_prod_only(monkeypatch):
    # Dev (plain HTTP): plain names — a __Secure- cookie without Secure
    # would be rejected by browsers.
    assert auth._cookie_name("cp_access") == "cp_access"
    assert auth.ACCESS_COOKIE == "cp_access"
    assert auth.REFRESH_COOKIE == "cp_refresh"
    assert auth.CSRF_COOKIE == "cp_csrf"
    # Prod (Secure set): the prefix applies.
    monkeypatch.setattr(auth, "COOKIE_SECURE", True)
    assert auth._cookie_name("cp_access") == "__Secure-cp_access"
    assert auth._cookie_name("cp_refresh") == "__Secure-cp_refresh"
    assert auth._cookie_name("cp_csrf") == "__Secure-cp_csrf"


def test_l6_logout_sets_clear_site_data(client, db):
    user = _user(db)
    tokens = _tokens(user.id)
    res = client.post("/api/v1/auth/logout",
                      headers=_refresh_headers(tokens["refresh_token"]))
    assert res.status_code == 200
    assert res.headers["clear-site-data"] == '"cookies", "storage", "cache"'
    res = client.post("/api/v1/auth/logout-all",
                      headers=_auth_headers(user.id))
    assert res.status_code == 200
    assert res.headers["clear-site-data"] == '"cookies", "storage", "cache"'


def test_l1_body_size_middleware_keeps_sse_stream_alive(client, db, monkeypatch):
    """Regression: the Batch 9 body-size middleware must not break the SSE
    sync stream. An early version replayed synthetic http.request messages
    after the buffered body was exhausted; Starlette's BaseHTTPMiddleware
    then raised 'Unexpected message received' in its StreamingResponse
    disconnect listener and cancelled the generator after the first state
    event (no progress events ever arrived)."""
    import threading
    import time
    monkeypatch.setattr(mainmod, "SSE_POLL_S", 0.05)
    user = _user(db)
    job = models.SyncJob(user_id=user.id, status="running", total_synced=0)
    db.add(job)
    db.commit()
    results = {}

    def _get():
        results["r"] = client.get("/api/v1/sync/stream",
                                  headers=_auth_headers(user.id))

    t = threading.Thread(target=_get, daemon=True)
    t.start()
    time.sleep(0.3)
    s = dbmod.SessionLocal()
    j = s.query(models.SyncJob).get(job.id)
    j.total_synced = 5
    s.commit()
    time.sleep(0.3)
    j = s.query(models.SyncJob).get(job.id)
    j.status = "done"
    j.total_synced = 7
    s.commit()
    s.close()
    t.join(timeout=15)
    assert not t.is_alive()
    body = results["r"].text
    assert "event: state" in body
    assert "event: progress" in body
    assert "event: done" in body
