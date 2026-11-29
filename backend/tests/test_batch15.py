"""Batch 15 tests — Cloudflare Turnstile CAPTCHA on login, register
and forgot-password (2026-11-29).

Design under test (spec D2/D3):
- The token is verified against Cloudflare siteverify BEFORE any DB
  lookup or Argon2 work. Invalid token -> 400, missing token (when
  configured) -> 400, Cloudflare down -> 503 (fail closed).
- Until TURNSTILE_SECRET_KEY is set, verification is OFF and the three
  endpoints work as before (loudly visible via /health
  turnstile.configured=false) -- so the existing suite needs no token.
Runs against a throwaway SQLite DB (TEST_DATABASE_URL). The siteverify
HTTP call is stubbed per-test -- no network is touched.
"""
import logging
import os
import sys

import httpx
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

from app import auth, models, ratelimit, turnstile  # noqa: E402
from app.db import Base  # noqa: E402
import app.main as mainmod  # noqa: E402
from app.main import app  # noqa: E402

DUMMY_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"  # Cloudflare test-sitekey token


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


def _anon_headers():
    import secrets
    csrf = secrets.token_urlsafe(32)
    return {"Cookie": f"cp_csrf={csrf}", "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _user(db, email="a@test.dev"):
    u = models.User(email=email, password_hash=auth.hash_password("secret123"),
                    email_verified=True)
    db.add(u)
    db.commit()
    return u


def _configure(monkeypatch, success=True):
    """Secret set + siteverify stubbed. success=False makes Cloudflare
    answer success:false (invalid token)."""
    monkeypatch.setattr(config, "TURNSTILE_SECRET_KEY", "test-secret")
    monkeypatch.setattr(
        turnstile, "_siteverify",
        lambda token, secret, remote_ip=None: {"success": success})


def _siteverify_down(monkeypatch):
    monkeypatch.setattr(config, "TURNSTILE_SECRET_KEY", "test-secret")

    def _raise(token, secret, remote_ip=None):
        raise httpx.ConnectError(
            "connection failed",
            request=httpx.Request("POST", "https://example.com"))
    monkeypatch.setattr(turnstile, "_siteverify", _raise)


# ---------------------------------------------------------------------------
# Valid token passes on all three endpoints
# ---------------------------------------------------------------------------
def test_register_valid_token_returns_201(client, db, monkeypatch):
    _configure(monkeypatch)
    r = client.post("/api/v1/auth/register",
                    json={"email": "b15@test.dev", "password": "secret123",
                          "turnstile_token": DUMMY_TOKEN},
                    headers=_anon_headers())
    assert r.status_code == 201, r.text


def test_login_valid_token_returns_200(client, db, monkeypatch):
    _configure(monkeypatch)
    _user(db, email="b15login@test.dev")
    r = client.post("/api/v1/auth/login",
                    json={"email": "b15login@test.dev", "password": "secret123",
                          "turnstile_token": DUMMY_TOKEN},
                    headers=_anon_headers())
    assert r.status_code == 200, r.text


def test_forgot_valid_token_returns_200(client, db, monkeypatch):
    _configure(monkeypatch)
    _user(db, email="b15forgot@test.dev")
    r = client.post("/api/v1/auth/forgot-password",
                    json={"email": "b15forgot@test.dev",
                          "turnstile_token": DUMMY_TOKEN},
                    headers=_anon_headers())
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# Invalid / missing token -> 400, and nothing happens server-side
# ---------------------------------------------------------------------------
def test_register_invalid_token_400_and_no_user_created(client, db, monkeypatch):
    _configure(monkeypatch, success=False)
    r = client.post("/api/v1/auth/register",
                    json={"email": "b15bad@test.dev", "password": "secret123",
                          "turnstile_token": "bogus-token"},
                    headers=_anon_headers())
    assert r.status_code == 400, r.text
    assert db.query(models.User).filter_by(email="b15bad@test.dev").first() is None


def test_login_invalid_token_400(client, db, monkeypatch):
    _configure(monkeypatch, success=False)
    _user(db, email="b15badlogin@test.dev")
    r = client.post("/api/v1/auth/login",
                    json={"email": "b15badlogin@test.dev",
                          "password": "secret123",
                          "turnstile_token": "bogus-token"},
                    headers=_anon_headers())
    assert r.status_code == 400, r.text


def test_forgot_invalid_token_400_and_no_mail_sent(client, db, monkeypatch):
    _configure(monkeypatch, success=False)
    _user(db, email="b15badforgot@test.dev")
    calls = []
    monkeypatch.setattr(mainmod.mailer, "send_password_reset",
                        lambda email, url: calls.append(email) or True)
    r = client.post("/api/v1/auth/forgot-password",
                    json={"email": "b15badforgot@test.dev",
                          "turnstile_token": "bogus-token"},
                    headers=_anon_headers())
    assert r.status_code == 400, r.text
    assert calls == []  # no reset token issued, no mail attempted
    user = db.query(models.User).filter_by(
        email="b15badforgot@test.dev").first()
    assert db.query(models.PasswordResetToken).filter_by(
        user_id=user.id).first() is None


def test_missing_token_400_when_configured(client, db, monkeypatch):
    _configure(monkeypatch)
    r = client.post("/api/v1/auth/register",
                    json={"email": "b15notoken@test.dev",
                          "password": "secret123"},
                    headers=_anon_headers())
    assert r.status_code == 400, r.text


def test_login_invalid_token_beats_password_check(client, db, monkeypatch):
    # CAPTCHA runs before the DB lookup: an invalid token + an unknown
    # email answers 400, never 401 -- no oracle, no Argon2 burn.
    _configure(monkeypatch, success=False)
    r = client.post("/api/v1/auth/login",
                    json={"email": "nobody@test.dev", "password": "whatever",
                          "turnstile_token": "bogus-token"},
                    headers=_anon_headers())
    assert r.status_code == 400, r.text


# ---------------------------------------------------------------------------
# Cloudflare down -> 503 (fail closed), logged loudly
# ---------------------------------------------------------------------------
def test_register_cloudflare_down_503(client, db, monkeypatch, caplog):
    _siteverify_down(monkeypatch)
    with caplog.at_level(logging.INFO):
        r = client.post("/api/v1/auth/register",
                        json={"email": "b15down@test.dev",
                              "password": "secret123",
                              "turnstile_token": DUMMY_TOKEN},
                        headers=_anon_headers())
    assert r.status_code == 503, r.text
    assert "auth.turnstile_unavailable" in caplog.text


def test_login_cloudflare_down_503(client, db, monkeypatch):
    _siteverify_down(monkeypatch)
    _user(db, email="b15downlogin@test.dev")
    r = client.post("/api/v1/auth/login",
                    json={"email": "b15downlogin@test.dev",
                          "password": "secret123",
                          "turnstile_token": DUMMY_TOKEN},
                    headers=_anon_headers())
    assert r.status_code == 503, r.text


def test_forgot_cloudflare_down_503(client, db, monkeypatch):
    _siteverify_down(monkeypatch)
    _user(db, email="b15downforgot@test.dev")
    r = client.post("/api/v1/auth/forgot-password",
                    json={"email": "b15downforgot@test.dev",
                          "turnstile_token": DUMMY_TOKEN},
                    headers=_anon_headers())
    assert r.status_code == 503, r.text


# ---------------------------------------------------------------------------
# Unconfigured: verification OFF (D3) -- existing behaviour, visible
# ---------------------------------------------------------------------------
def test_secret_unset_register_works_without_token(client, db, monkeypatch):
    monkeypatch.setattr(config, "TURNSTILE_SECRET_KEY", "")
    r = client.post("/api/v1/auth/register",
                    json={"email": "b15off@test.dev", "password": "secret123"},
                    headers=_anon_headers())
    assert r.status_code == 201, r.text


def test_health_reports_turnstile_configured(client, db, monkeypatch):
    monkeypatch.setattr(config, "TURNSTILE_SECRET_KEY", "")
    h0 = client.get("/api/v1/health")
    assert h0.status_code == 200
    assert h0.json()["turnstile"]["configured"] is False
    monkeypatch.setattr(config, "TURNSTILE_SECRET_KEY", "test-secret")
    h1 = client.get("/api/v1/health")
    assert h1.status_code == 200
    assert h1.json()["turnstile"]["configured"] is True


# ---------------------------------------------------------------------------
# M6 register limit still works alongside CAPTCHA
# ---------------------------------------------------------------------------
def test_m6_register_limit_with_valid_token(client, db, monkeypatch):
    _configure(monkeypatch)
    for i in range(10):
        r = client.post("/api/v1/auth/register",
                        json={"email": f"b15-m6-{i}@test.dev",
                              "password": "secret123",
                              "turnstile_token": DUMMY_TOKEN},
                        headers=_anon_headers())
        assert r.status_code == 201, r.text
    r = client.post("/api/v1/auth/register",
                    json={"email": "b15-m6-10@test.dev", "password": "secret123",
                          "turnstile_token": DUMMY_TOKEN},
                    headers=_anon_headers())
    assert r.status_code == 429
    assert r.headers.get("Retry-After") is not None
