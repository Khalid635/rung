"""Batch 12 tests — the 5 HIGH findings from the full code review.

H1: the sync worker loop survives errors, and the supervisor restarts
    it if it ever exits.
H2: AI hint / post-mortem calls are async — no sync httpx.Client in
    the path, so one hint cannot stall the event loop.
H3: Google-only users can set a password (via the reset-token
    machinery), then enable 2FA and delete the account.
H4: the login lockout is per (account, IP) pair, not per account —
    an attacker cannot lock the real user out from another address.
H5: /health returns 503 when the DB is down or the applied migration
    is stale; a migration failure is fatal at startup.

Runs against a throwaway SQLite DB (TEST_DATABASE_URL). No network
is touched — Gemini is monkeypatched where needed.
"""
import asyncio
import inspect
import logging
import os
import re
import secrets
import sys
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text as sa_text
from sqlalchemy.exc import SQLAlchemyError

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

from app import auth, hints, models, postmortem_ai, ratelimit  # noqa: E402
from app import sync as sync_engine  # noqa: E402
from app.db import Base  # noqa: E402
import app.main as mainmod  # noqa: E402
from app.main import app  # noqa: E402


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


def _user(db, email="a@test.dev", verified=True, password="secret123"):
    u = models.User(email=email,
                    password_hash=(auth.hash_password(password)
                                   if password is not None else None),
                    email_verified=verified, current_rating=1400)
    db.add(u)
    db.commit()
    return u


def _google_only_user(db, email="g@test.dev"):
    """A user who signed in with Google: no password hash at all."""
    return _user(db, email=email, password=None)


def _tokens(user_id):
    session = dbmod.SessionLocal()
    try:
        return auth.issue_tokens(session, user_id)
    finally:
        session.close()


ORIGIN = "http://localhost:5173"


def _csrf_token():
    return secrets.token_urlsafe(32)


def _anon_headers():
    csrf = _csrf_token()
    return {"Cookie": f"cp_csrf={csrf}", "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _auth_headers(user_id):
    tokens = _tokens(user_id)
    csrf = _csrf_token()
    cookie = (f"cp_access={tokens['access_token']}; "
              f"cp_refresh={tokens['refresh_token']}; cp_csrf={csrf}")
    return {"Cookie": cookie, "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _problem(db, contest_id=1360, index="E", name="Polygon", rating=1400):
    p = models.Problem(contest_id=contest_id, index=index, name=name,
                       rating=rating, tags=["implementation", "math"])
    db.add(p)
    db.commit()
    return p


def _submission(db, user_id, problem_id, verdict="WRONG_ANSWER",
                passed=2):
    s = models.Submission(cf_submission_id=1000 + problem_id,
                          user_id=user_id, problem_id=problem_id,
                          verdict=verdict, language="C++17",
                          submitted_at=datetime.utcnow(),
                          passed_test_count=passed)
    db.add(s)
    db.commit()
    return s


# ---------------------------------------------------------------------------
# H1 — sync worker loop survives errors; supervisor restarts it
# ---------------------------------------------------------------------------

def test_h1_worker_survives_claim_exception(monkeypatch):
    """One failing claim must not kill the loop: it logs, sleeps and
    retries, and recover_stale_jobs still runs once per iteration."""
    calls = {"claims": 0, "recovered": 0}

    def flaky_claim(session):
        calls["claims"] += 1
        if calls["claims"] == 1:
            raise RuntimeError("db blip")
        return None

    def fake_recover(session):
        calls["recovered"] += 1

    monkeypatch.setattr(sync_engine, "_claim_next_job", flaky_claim)
    monkeypatch.setattr(sync_engine, "recover_stale_jobs", fake_recover)

    async def run():
        await asyncio.wait_for(sync_engine.worker_loop(), timeout=5)

    # TimeoutError means the loop was STILL ALIVE after 5s — it did
    # not die on the first iteration's RuntimeError.
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(run())
    assert calls["claims"] >= 2, calls
    assert calls["recovered"] >= 2, calls


def test_h1_worker_survives_job_thread_failure(monkeypatch):
    """A job whose thread dies must not kill the loop either."""

    class FakeJob:
        id = 1
        user_id = 1

    state = {"claims": 0, "runs": 0}

    def claim_once(session):
        state["claims"] += 1
        return FakeJob() if state["claims"] == 1 else None

    def boom(job_id, user_id):
        state["runs"] += 1
        raise RuntimeError("thread died")

    monkeypatch.setattr(sync_engine, "_claim_next_job", claim_once)
    monkeypatch.setattr(sync_engine, "recover_stale_jobs",
                        lambda session: None)
    monkeypatch.setattr(sync_engine, "_run_job_sync", boom)

    async def run():
        await asyncio.wait_for(sync_engine.worker_loop(), timeout=5)

    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(run())
    assert state["runs"] == 1, state
    assert state["claims"] >= 2, state


def test_h1_supervisor_restarts_exited_loop(monkeypatch):
    """If worker_loop ever exits, the supervisor starts it again."""
    calls = {"n": 0}

    async def dying_loop():
        calls["n"] += 1
        return None

    monkeypatch.setattr(sync_engine, "worker_loop", dying_loop)

    async def run():
        await asyncio.wait_for(sync_engine.supervise_worker(), timeout=7)

    # TimeoutError means the supervisor kept running (restarting the
    # dead loop) for the whole window instead of exiting with it.
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(run())
    assert calls["n"] >= 2, calls


# ---------------------------------------------------------------------------
# H2 — AI calls are async (no sync httpx.Client in the path)
# ---------------------------------------------------------------------------

def test_h2_hint_path_is_async():
    assert inspect.iscoroutinefunction(hints.unlock_hint)
    assert inspect.iscoroutinefunction(hints._call_gemini)
    src = inspect.getsource(hints._call_gemini)
    assert "AsyncClient" in src
    assert "httpx.Client(" not in src


def test_h2_postmortem_path_is_async():
    assert inspect.iscoroutinefunction(postmortem_ai.generate_analysis)
    assert inspect.iscoroutinefunction(postmortem_ai._call_gemini)
    src = inspect.getsource(postmortem_ai._call_gemini)
    assert "AsyncClient" in src
    assert "httpx.Client(" not in src


def test_h2_hint_endpoint_awaits_async_call(client, db, monkeypatch):
    """The endpoint works with an async fake — i.e. it really awaits
    the coroutine instead of calling a sync client."""
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.5-flash")
    monkeypatch.setattr(config, "HINT_DAILY_LIMIT", 10)
    u = _user(db)
    _problem(db)
    _submission(db, u.id, 1)

    async def fake(prompt):
        return "Look at the constraints first."

    monkeypatch.setattr(hints, "_call_gemini", fake)
    r = client.post("/api/v1/problems/1360/E/hints",
                    json={"step": 1, "lang": "en"},
                    headers=_auth_headers(u.id))
    assert r.status_code == 200
    assert r.json()["text"] == "Look at the constraints first."


# ---------------------------------------------------------------------------
# H3 — Google-only users: set a password, then 2FA / delete
# ---------------------------------------------------------------------------

def _set_password_link(client, monkeypatch, user_id):
    """Calls set-password with a capturing mailer; returns the raw
    reset token from the link."""
    captured = {}

    def fake_send(email, reset_url):
        captured["reset_url"] = reset_url
        return True

    monkeypatch.setattr("app.main.mailer.send_set_password", fake_send)
    r = client.post("/api/v1/auth/set-password",
                    headers=_auth_headers(user_id))
    assert r.status_code == 200, r.text
    m = re.search(r"token=([A-Za-z0-9_\-]+)", captured["reset_url"])
    assert m, captured
    return m.group(1)


def test_h3_set_password_sends_link_for_google_only_user(client, db,
                                                         monkeypatch):
    u = _google_only_user(db)
    token = _set_password_link(client, monkeypatch, u.id)
    assert token
    # A reset-token row was created for the user.
    assert db.query(models.PasswordResetToken).count() == 1
    # /me reports the missing password, so the frontend can offer it.
    r = client.get("/api/v1/auth/me", headers=_auth_headers(u.id))
    assert r.status_code == 200
    assert r.json()["has_password"] is False


def test_h3_password_user_cannot_use_set_password(client, db):
    u = _user(db)
    r = client.post("/api/v1/auth/set-password",
                    headers=_auth_headers(u.id))
    assert r.status_code == 400


def test_h3_set_password_requires_auth(client):
    r = client.post("/api/v1/auth/set-password",
                    headers=_anon_headers())
    assert r.status_code == 401


def test_h3_set_password_rate_limited(client, db, monkeypatch):
    u = _google_only_user(db)
    monkeypatch.setattr("app.main.mailer.send_set_password",
                        lambda email, reset_url: True)
    r = client.post("/api/v1/auth/set-password",
                    headers=_auth_headers(u.id))
    assert r.status_code == 200
    r = client.post("/api/v1/auth/set-password",
                    headers=_auth_headers(u.id))
    assert r.status_code == 429


def test_h3_full_flow_set_password_then_totp_and_delete(client, db,
                                                        monkeypatch):
    """Google-only -> set password -> login with it -> TOTP setup and
    enable -> delete account. The dead-end from the review is gone."""
    import pyotp

    u = _google_only_user(db)
    token = _set_password_link(client, monkeypatch, u.id)
    # Complete the link: the account now has a password.
    r = client.post("/api/v1/auth/reset-password",
                    json={"token": token, "new_password": "newsecret123"},
                    headers=_anon_headers())
    assert r.status_code == 200, r.text
    # The new password logs in.
    r = client.post("/api/v1/auth/login",
                    json={"email": "g@test.dev", "password": "newsecret123"},
                    headers=_anon_headers())
    assert r.status_code == 200, r.text
    r = client.get("/api/v1/auth/me", headers=_auth_headers(u.id))
    assert r.json()["has_password"] is True
    # TOTP setup now accepts the password (Batch 9's rule still holds:
    # setup needs a password — this account finally has one).
    h = _auth_headers(u.id)
    r = client.post("/api/v1/auth/2fa/setup",
                    json={"password": "newsecret123"}, headers=h)
    assert r.status_code == 200, r.text
    secret = r.json()["secret"]
    code = pyotp.TOTP(secret).now()
    r = client.post("/api/v1/auth/2fa/enable",
                    json={"code": code, "password": "newsecret123"},
                    headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["backup_codes"]
    # And the account can now be deleted with that password.
    r = client.request("DELETE", "/api/v1/auth/account",
                       json={"password": "newsecret123"}, headers=h)
    assert r.status_code == 200, r.text
    assert db.query(models.User).count() == 0


# ---------------------------------------------------------------------------
# H4 — lockout is per (account, IP) pair, not per account
# ---------------------------------------------------------------------------

def test_h4_lockout_is_per_pair_not_per_account():
    """Five failures from the attacker's IP lock that pair only — the
    same account from the victim's own IP still signs in, and a
    successful login clears the account's pairs."""
    victim_ip = "198.51.100.7"
    attacker_ip = "203.0.113.9"
    for _ in range(5):
        ratelimit.record_login_failure(attacker_ip, "a@test.dev")
    # The attacker's pair is locked...
    with pytest.raises(Exception) as exc:
        ratelimit.check_login_allowed(attacker_ip, "a@test.dev")
    assert exc.value.status_code == 429
    assert "Retry-After" in exc.value.headers
    # ...but the same account from another IP is unaffected.
    ratelimit.check_login_allowed(victim_ip, "a@test.dev")
    # A successful login clears every pair for the account.
    ratelimit.record_login_success("a@test.dev")
    ratelimit.check_login_allowed(attacker_ip, "a@test.dev")


def test_h4_lockout_is_audit_logged(caplog):
    caplog.set_level(logging.INFO, logger="cpcompass.audit")
    for _ in range(5):
        ratelimit.record_login_failure("203.0.113.9", "a@test.dev")
    locked = [r for r in caplog.records
              if "auth.login_locked" in r.getMessage()]
    assert locked, "no auth.login_locked event on lockout"
    assert "203.0.113.9" in locked[0].getMessage()


def test_h4_per_ip_cap_still_enforced():
    """The per-IP budget still stops credential stuffing across many
    accounts from one source."""
    for i in range(20):
        ratelimit.record_login_failure("203.0.113.9", f"victim{i}@test.dev")
    with pytest.raises(Exception) as exc:
        ratelimit.check_login_allowed("203.0.113.9", "fresh@test.dev")
    assert exc.value.status_code == 429


# ---------------------------------------------------------------------------
# H5 — health checks the DB + migrations; migration failure is fatal
# ---------------------------------------------------------------------------

def test_h5_health_200_when_db_ok(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_h5_health_503_when_db_down(client, monkeypatch):
    # Health resolves SessionLocal fresh from app.db at call time
    # (Batch 12, H5 fix for the WinError 32 test cascade) — so the
    # patch goes on dbmod, not on mainmod's import-time binding.
    def broken():
        raise SQLAlchemyError("connection refused")

    monkeypatch.setattr(dbmod, "SessionLocal", broken)
    r = client.get("/api/v1/health")
    assert r.status_code == 503
    assert r.json()["status"] == "error"


def test_h5_health_503_when_migration_stale(client, db):
    db.execute(sa_text(
        "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
    db.execute(sa_text("INSERT INTO alembic_version VALUES ('0001')"))
    db.commit()
    r = client.get("/api/v1/health")
    assert r.status_code == 503
    assert "0001" in r.json()["detail"]


def test_h5_migration_failure_is_fatal(monkeypatch):
    """_run_migrations must raise instead of printing and continuing —
    a failed migration used to leave the app serving a stale schema
    behind a healthy-looking health check."""
    import alembic.command

    def boom(cfg, rev):
        raise RuntimeError("bad migration")

    monkeypatch.setattr(alembic.command, "upgrade", boom)
    with pytest.raises(RuntimeError, match="bad migration"):
        mainmod._run_migrations()
