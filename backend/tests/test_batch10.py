"""Batch 10 tests — login persistence fix (2026-11-28).

Backend: refresh_tokens() grace window — a token rotated within
REFRESH_GRACE_SECONDS (60) is a benign race, not theft; reuse after
the window still revokes the whole family. Frontend: tryRefresh
retries once after a delay + a 403 CSRF force-refetch retry — covered
by the frontend build check (no frontend test harness exists).
"""
import hashlib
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

from app import auth, models  # noqa: E402
from app.db import Base  # noqa: E402
import app.main as mainmod  # noqa: E402
from app.main import app  # noqa: E402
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


def _refresh_headers(refresh_token):
    csrf = _csrf_token()
    return {"Cookie": f"{auth.REFRESH_COOKIE}={refresh_token}; "
            f"{auth.CSRF_COOKIE}={csrf}",
            "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _post_refresh(client, refresh_token):
    return client.post("/api/v1/auth/refresh",
                       headers=_refresh_headers(refresh_token))


def _cookie_from_response(res, name):
    for header in res.headers.get_list("set-cookie"):
        if header.startswith(name + "="):
            return header.split(";", 1)[0].split("=", 1)[1]
    return None


def _token_row(db, raw):
    db.expire_all()
    token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return db.query(models.RefreshToken).filter_by(
        token_hash=token_hash).first()


# ---------------------------------------------------------------------------
# (a) Grace window: old token replayed right after rotation -> 200
# ---------------------------------------------------------------------------
def test_a_grace_window_replays_old_token(client, db):
    user = _user(db)
    t0 = _tokens(user.id)["refresh_token"]
    r1 = _post_refresh(client, t0)
    assert r1.status_code == 200
    t1 = _cookie_from_response(r1, auth.REFRESH_COOKIE)
    assert t1 and t1 != t0
    # Present the OLD token again within the window -> 200, fresh pair.
    r2 = _post_refresh(client, t0)
    assert r2.status_code == 200
    t2 = _cookie_from_response(r2, auth.REFRESH_COOKIE)
    assert t2 and t2 not in (t0, t1)
    # The sibling token from the first rotation was NOT killed.
    r3 = _post_refresh(client, t1)
    assert r3.status_code == 200


# ---------------------------------------------------------------------------
# (b) After the window: old token -> 401 AND the family is revoked
# ---------------------------------------------------------------------------
def test_b_post_window_reuse_revokes_family(client, db):
    user = _user(db)
    t0 = _tokens(user.id)["refresh_token"]
    r1 = _post_refresh(client, t0)
    assert r1.status_code == 200
    t1 = _cookie_from_response(r1, auth.REFRESH_COOKIE)
    assert t1 and t1 != t0
    # Age the rotation past the grace window.
    row = _token_row(db, t0)
    assert row is not None and row.revoked_at is not None
    row.revoked_at = datetime.utcnow() - timedelta(
        seconds=auth.REFRESH_GRACE_SECONDS + 60)
    db.commit()
    # Replay after the window -> 401 (theft path).
    r2 = _post_refresh(client, t0)
    assert r2.status_code == 401
    # The whole family is revoked: the fresh sibling fails too.
    r3 = _post_refresh(client, t1)
    assert r3.status_code == 401


# ---------------------------------------------------------------------------
# (c) Two sequential refreshes with the same token inside the window
# ---------------------------------------------------------------------------
def test_c_two_sequential_refreshes_in_window(client, db):
    user = _user(db)
    t0 = _tokens(user.id)["refresh_token"]
    r1 = _post_refresh(client, t0)
    assert r1.status_code == 200
    seen = {_cookie_from_response(r1, auth.REFRESH_COOKIE)}
    for _ in range(2):
        r = _post_refresh(client, t0)
        assert r.status_code == 200
        fresh = _cookie_from_response(r, auth.REFRESH_COOKIE)
        assert fresh and fresh not in seen
        seen.add(fresh)


# ---------------------------------------------------------------------------
# (d) Expired rotated token -> 401 WITHOUT family revoke
# ---------------------------------------------------------------------------
def test_d_expired_rotated_token_no_family_revoke(client, db):
    user = _user(db)
    t0 = _tokens(user.id)["refresh_token"]
    r1 = _post_refresh(client, t0)
    assert r1.status_code == 200
    t1 = _cookie_from_response(r1, auth.REFRESH_COOKIE)
    assert t1 and t1 != t0
    # Expire the old token (it stays revoked, but past expiry).
    row = _token_row(db, t0)
    assert row is not None
    row.expires_at = datetime.utcnow() - timedelta(hours=1)
    db.commit()
    r2 = _post_refresh(client, t0)
    assert r2.status_code == 401
    # Family intact: the sibling still refreshes.
    r3 = _post_refresh(client, t1)
    assert r3.status_code == 200


# ---------------------------------------------------------------------------
# (e) Grace window is 60s and the constant is importable
# ---------------------------------------------------------------------------
def test_e_grace_window_is_sixty_seconds():
    assert auth.REFRESH_GRACE_SECONDS == 60
