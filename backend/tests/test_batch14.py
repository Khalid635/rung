"""Batch 14 tests — code-review Medium fixes M1–M8 (2026-11-29).

M1: weekly archive counts DISTINCT problems (like _week_stats), and days
    are Asia/Dhaka dates — a 02:00 Dhaka submission (20:00 UTC the
    previous day) lands on the Dhaka date.
M2: public profile "attempted" is distinct problems, via the endpoint.
M3: local_day_window round-trip + streak/heatmap on Dhaka days.
M6: register per-IP limit (11th from one IP -> 429), handle/start
    per-user limit (11th -> 429), sync cooldown 429 then allowed.
M7: /ml/predictions carries rating_assumed (true unrated / false rated).
M8: a failed mail send logs auth.mail_failed; /health carries an
    informational mail field and still returns 200.
Runs against a throwaway SQLite DB (TEST_DATABASE_URL). CF calls are
monkeypatched — no network is touched.
"""
import logging
import os
import secrets
import sys
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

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

from app import auth, models, ratelimit, services, sync as sync_engine  # noqa: E402
from app import localtime  # noqa: E402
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


ORIGIN = "http://localhost:5173"


def _user(db, email="a@test.dev", current_rating=None):
    u = models.User(email=email, password_hash=auth.hash_password("secret123"),
                    email_verified=True, current_rating=current_rating)
    db.add(u)
    db.commit()
    return u


def _handle(db, user, handle="Khalid_Bin_Masud"):
    db.add(models.CfAccount(user_id=user.id, handle=handle,
                            handle_norm=handle.lower()))
    db.commit()


def _prob(db, cid, idx, tags, rating):
    p = models.Problem(contest_id=cid, index=idx, name=f"{cid}{idx}",
                       rating=rating, tags=tags, platform="codeforces")
    db.add(p)
    db.commit()
    return p


def _sub(db, user, prob, cf_id, verdict, when):
    s = models.Submission(
        cf_submission_id=cf_id, user_id=user.id, problem_id=prob.id,
        verdict=verdict, language="C++17",
        submitted_at=datetime(*when) if isinstance(when, tuple) else when,
        passed_test_count=None)
    db.add(s)
    db.commit()
    return s


def _auth_headers(user_id):
    session = dbmod.SessionLocal()
    try:
        tokens = auth.issue_tokens(session, user_id)
    finally:
        session.close()
    csrf = secrets.token_urlsafe(32)
    cookie = (f"cp_access={tokens['access_token']}; "
              f"cp_refresh={tokens['refresh_token']}; cp_csrf={csrf}")
    return {"Cookie": cookie, "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _anon_headers():
    csrf = secrets.token_urlsafe(32)
    return {"Cookie": f"cp_csrf={csrf}", "X-CSRF-Token": csrf, "Origin": ORIGIN}


# ---------------------------------------------------------------------------
# M1: rebuild counts distinct problems; M3: Dhaka day bucketing
# ---------------------------------------------------------------------------
def test_m1_rebuild_counts_distinct_problems_and_dhaka_days(db):
    user = _user(db)
    p1 = _prob(db, 4, "A", ["greedy"], 800)
    p2 = _prob(db, 50, "A", ["math"], 800)
    # P1 three times: two OK + one WA. The first is 20:00 UTC = 02:00
    # Dhaka the next day, so it must land on the Dhaka date (M3).
    _sub(db, user, p1, 9101, "OK", datetime(2026, 3, 23, 20, 0))
    _sub(db, user, p1, 9102, "OK", datetime(2026, 3, 23, 10, 0))
    _sub(db, user, p1, 9103, "WRONG_ANSWER", datetime(2026, 3, 23, 11, 0))
    _sub(db, user, p2, 9104, "OK", datetime(2026, 3, 23, 10, 30))
    sync_engine._rebuild_daily_weekly(db, user.id)
    days = {r.day: r for r in
            db.query(models.DailyStat).filter_by(user_id=user.id).all()}
    assert days[date(2026, 3, 24)].attempted == 1  # only P1, on its Dhaka day
    assert days[date(2026, 3, 24)].solved == 1
    assert days[date(2026, 3, 23)].attempted == 2  # P1 + P2, not 3 rows
    assert days[date(2026, 3, 23)].solved == 2
    weeks = {r.week_start: r for r in
             db.query(models.WeeklyReport).filter_by(user_id=user.id).all()}
    monday = date(2026, 3, 23) - timedelta(days=date(2026, 3, 23).weekday())
    assert weeks[monday].attempted == 2
    assert weeks[monday].solved == 2
    assert weeks[monday].tag_acceptance == {"greedy": 1.0, "math": 1.0}


# ---------------------------------------------------------------------------
# M2: public profile attempted is distinct problems
# ---------------------------------------------------------------------------
def test_m2_public_profile_attempted_is_distinct(client, db):
    user = _user(db)
    _handle(db, user)
    p1 = _prob(db, 231, "A", ["implementation", "math"], 800)
    p2 = _prob(db, 231, "B", ["dp"], 1000)
    _sub(db, user, p1, 9201, "OK", datetime.utcnow() - timedelta(days=1))
    _sub(db, user, p1, 9202, "WRONG_ANSWER", datetime.utcnow())
    _sub(db, user, p2, 9203, "OK", datetime.utcnow())
    db.add(models.SyncJob(user_id=user.id, status="done", total_synced=3,
                          last_synced_at=datetime.utcnow()))
    db.commit()
    client.post("/api/v1/settings/public-profile", json={"public": True},
                headers=_auth_headers(user.id))
    r = client.get("/api/v1/u/khalid_bin_masud")
    assert r.status_code == 200
    body = r.json()
    assert body["solved"] == 2
    assert body["attempted"] == 2  # 3 rows, 2 distinct problems


# ---------------------------------------------------------------------------
# M3: Dhaka day boundaries
# ---------------------------------------------------------------------------
def test_m3_local_day_window_round_trip():
    start, end = localtime.local_day_window(date(2026, 3, 24))
    assert start == datetime(2026, 3, 23, 18, 0)
    assert end == datetime(2026, 3, 24, 18, 0)
    # 18:00 UTC is midnight Dhaka; 17:59 UTC is still the previous day.
    assert localtime.to_local_date(datetime(2026, 3, 23, 20, 0)) == date(2026, 3, 24)
    assert localtime.to_local_date(datetime(2026, 3, 23, 17, 59)) == date(2026, 3, 23)
    assert localtime.to_local_date(datetime(2026, 3, 23, 18, 0)) == date(2026, 3, 24)
    now = datetime.now(timezone.utc)
    assert localtime.today_local() == now.astimezone(
        timezone(timedelta(hours=6))).date()


def test_m3_streak_and_heatmap_use_dhaka_day(db):
    user = _user(db)
    p = _prob(db, 4, "A", ["implementation"], 800)
    # 02:00 Dhaka today = 20:00 UTC yesterday (naive stored value).
    when = (datetime.combine(localtime.today_local(), datetime.min.time())
            + timedelta(hours=2) - timedelta(hours=6))
    _sub(db, user, p, 9301, "OK", when)
    assert services.current_streak(db, user.id) == 1
    full = services.heatmap(db, user.id, weeks=None)
    assert full[-1]["date"] == localtime.today_local().isoformat()
    assert sum(d["count"] for d in full) == 1


# ---------------------------------------------------------------------------
# M6: register per-IP, handle/start per-user, sync cooldown
# ---------------------------------------------------------------------------
def test_m6_register_per_ip_limit(client, db):
    for i in range(10):
        r = client.post("/api/v1/auth/register",
                        json={"email": f"m6-{i}@test.dev",
                              "password": "secret123"},
                        headers=_anon_headers())
        assert r.status_code == 201, r.text
    r = client.post("/api/v1/auth/register",
                    json={"email": "m6-10@test.dev", "password": "secret123"},
                    headers=_anon_headers())
    assert r.status_code == 429
    assert r.headers.get("Retry-After") is not None


async def _fake_verify_handle(handle):
    return {"handle": handle}


def test_m6_handle_start_per_user_limit(client, db, monkeypatch):
    user = _user(db)
    _handle(db, user)
    monkeypatch.setattr(mainmod.cf, "verify_handle", _fake_verify_handle)
    for _ in range(10):
        r = client.post("/api/v1/auth/handle/start",
                        json={"handle": "SomeHandle"},
                        headers=_auth_headers(user.id))
        assert r.status_code == 200, r.text
    r = client.post("/api/v1/auth/handle/start",
                    json={"handle": "SomeHandle"},
                    headers=_auth_headers(user.id))
    assert r.status_code == 429


def test_m6_sync_cooldown_then_allowed(client, db):
    user = _user(db)
    _handle(db, user)
    job = models.SyncJob(user_id=user.id, status="done", total_synced=3,
                         last_synced_at=datetime.utcnow())
    db.add(job)
    db.commit()
    r = client.post("/api/v1/sync", headers=_auth_headers(user.id))
    assert r.status_code == 429
    assert r.headers.get("Retry-After") is not None
    # Backdate the finished job past the 60 s window (raw SQL: the ORM
    # onupdate would stamp updated_at back to now on a normal update).
    db.execute(text("UPDATE sync_jobs SET updated_at = :t WHERE id = :id"),
               {"t": datetime.utcnow() - timedelta(seconds=61), "id": job.id})
    db.commit()
    r = client.post("/api/v1/sync", headers=_auth_headers(user.id))
    assert r.status_code == 202, r.text


# ---------------------------------------------------------------------------
# M7: rating_assumed on /ml/predictions
# ---------------------------------------------------------------------------
def _fake_problemset_for(ratings):
    async def _fake():
        return [{"contestId": 1730, "index": chr(65 + i), "name": f"P{i}",
                 "rating": r, "tags": ["greedy"]}
                for i, r in enumerate(ratings)]
    return _fake


def _fake_predict(db, user, recs, handle=None):
    return {"predictions": [
        {"contest_id": r["contest_id"], "index": r["index"],
         "probability": 0.5} for r in recs],
        "model": {"name": "test"}}


def test_m7_rating_assumed_true_for_unrated(client, db, monkeypatch):
    user = _user(db, current_rating=None)
    _handle(db, user)
    monkeypatch.setattr(mainmod.cf, "problemset", _fake_problemset_for([1200, 1300, 1400]))
    monkeypatch.setattr(mainmod.ml, "predict_for_user", _fake_predict)
    r = client.get("/api/v1/ml/predictions", headers=_auth_headers(user.id))
    assert r.status_code == 200, r.text
    assert r.json()["rating_assumed"] is True


def test_m7_rating_assumed_false_for_rated(client, db, monkeypatch):
    user = _user(db, current_rating=1500)
    _handle(db, user)
    monkeypatch.setattr(mainmod.cf, "problemset", _fake_problemset_for([1500, 1600, 1700]))
    monkeypatch.setattr(mainmod.ml, "predict_for_user", _fake_predict)
    r = client.get("/api/v1/ml/predictions", headers=_auth_headers(user.id))
    assert r.status_code == 200, r.text
    assert r.json()["rating_assumed"] is False


# ---------------------------------------------------------------------------
# M8: mail failure is logged; /health reports it, still 200
# ---------------------------------------------------------------------------
def test_m8_mail_failure_logged_and_health_reports_it(client, db, caplog, monkeypatch):
    mainmod._MAIL_LAST_FAILURE_AT = None
    user = _user(db)
    monkeypatch.setattr(mainmod.mailer, "send_password_reset",
                        lambda email, url: False)
    h0 = client.get("/api/v1/health")
    assert h0.status_code == 200
    assert h0.json()["mail"]["last_failure_at"] is None
    with caplog.at_level(logging.INFO):
        r = client.post("/api/v1/auth/forgot-password",
                        json={"email": user.email},
                        headers=_anon_headers())
    assert r.status_code == 200  # response stays generic, no oracle
    assert "auth.mail_failed" in caplog.text
    assert "forgot-password" in caplog.text
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["mail"]["last_failure_at"] is not None
