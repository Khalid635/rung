"""Batch 11 tests -- Rung analytics truth fixes (2026-11-28).

F2: weekly-report archive rows carry `acceptance` (the frontend renders
    w.acceptance; without it every past week showed NaN%).
F4: recommend() marks the 1200 fallback with why.assumed=True for an
    unrated user, and never for a rated user.
F7: regression locks for the four walkthrough numbers that turned out
    to be misreads -- the fixture is Khalid's real record (16 subs,
    10 OK, 11 problems). If any computation ever produces 8 solved,
    avg rating 1071, a TIME_LIMIT_EXCEEDED, or greedy at 50%, these
    fail. Runs against a throwaway SQLite DB (TEST_DATABASE_URL).
"""
import os
import secrets
import sys
from datetime import date, datetime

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

from app import auth, models, services  # noqa: E402
from app.db import Base  # noqa: E402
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
        submitted_at=datetime(*when), passed_test_count=None)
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


# ---------------------------------------------------------------------------
# Fixture: Khalid's real record (CF API, 2026-11-28).
# 11 problems, 16 submissions, 10 OK.
# ---------------------------------------------------------------------------
PROBLEMS = [
    (4, "A", 800, ["brute force", "math"]),
    (20, "C", 1900, ["graphs", "shortest paths"]),
    (25, "D", 1900, ["dsu", "graphs", "trees"]),
    (50, "A", 800, ["greedy", "math"]),
    (71, "A", 800, ["strings"]),
    (158, "B", 1100, ["*special", "greedy", "implementation"]),
    (231, "A", 800, ["brute force", "greedy"]),
    (1374, "C", 1000, ["greedy", "strings"]),
    (1703, "B", 800, ["data structures", "implementation"]),
    (1729, "A", 800, ["math"]),
    (1974, "A", 800, ["greedy", "math"]),
]

# (problem key, verdict, (year, month, day))
SUBMISSIONS = [
    ("4A", "WRONG_ANSWER", (2026, 3, 23)),
    ("4A", "WRONG_ANSWER", (2026, 3, 23)),
    ("4A", "WRONG_ANSWER", (2026, 3, 23)),
    ("4A", "OK", (2026, 3, 23)),
    ("20C", "COMPILATION_ERROR", (2026, 3, 23)),
    ("25D", "RUNTIME_ERROR", (2026, 3, 23)),
    ("25D", "OK", (2026, 3, 23)),
    ("50A", "OK", (2026, 3, 23)),
    ("71A", "OK", (2026, 3, 23)),
    ("158B", "OK", (2026, 10, 26)),
    ("231A", "WRONG_ANSWER", (2026, 3, 23)),
    ("231A", "OK", (2026, 3, 23)),
    ("1374C", "OK", (2026, 10, 26)),
    ("1703B", "OK", (2025, 11, 28)),
    ("1729A", "OK", (2026, 3, 26)),
    ("1974A", "OK", (2026, 7, 23)),
]


def _his_record(db):
    user = _user(db)
    probs = {}
    for cid, idx, rating, tags in PROBLEMS:
        probs[f"{cid}{idx}"] = _prob(db, cid, idx, tags, rating)
    for n, (key, verdict, when) in enumerate(SUBMISSIONS, start=1):
        _sub(db, user, probs[key], 9000 + n, verdict, when)
    return user


# ---------------------------------------------------------------------------
# F2: weekly archive rows carry acceptance (no more NaN% on past weeks)
# ---------------------------------------------------------------------------
def test_f2_archive_rows_carry_acceptance(db):
    user = _user(db)
    _handle(db, user)
    rows = [
        (date(2026, 11, 23), 0, 0),   # empty week: guard, not a crash
        (date(2026, 10, 26), 2, 2),   # 100%
        (date(2026, 7, 20), 4, 8),    # 50%
        (date(2026, 3, 23), 3, 5),    # 60%
        (date(2025, 11, 24), 1, 1),   # 100%
    ]
    for week_start, solved, attempted in rows:
        db.add(models.WeeklyReport(user_id=user.id, week_start=week_start,
                                   solved=solved, attempted=attempted,
                                   tag_acceptance={}))
    db.commit()
    report = services.weekly_report(db, user.id)
    by_week = {r["week_start"]: r for r in report["archive"]}
    assert by_week["2026-11-23"]["acceptance"] == 0.0
    assert by_week["2026-10-26"]["acceptance"] == 1.0
    assert by_week["2026-07-20"]["acceptance"] == 0.5
    assert by_week["2026-03-23"]["acceptance"] == 0.6
    assert by_week["2025-11-24"]["acceptance"] == 1.0
    for r in report["archive"]:
        assert isinstance(r["acceptance"], float)


def test_f2_archive_acceptance_via_endpoint(client, db):
    user = _user(db)
    _handle(db, user)
    db.add(models.WeeklyReport(user_id=user.id, week_start=date(2026, 10, 26),
                               solved=2, attempted=2, tag_acceptance={}))
    db.add(models.WeeklyReport(user_id=user.id, week_start=date(2026, 7, 20),
                               solved=4, attempted=8, tag_acceptance={}))
    db.commit()
    res = client.get("/api/v1/reports/weekly", headers=_auth_headers(user.id))
    assert res.status_code == 200
    by_week = {r["week_start"]: r for r in res.json()["archive"]}
    assert by_week["2026-10-26"]["acceptance"] == 1.0
    assert by_week["2026-07-20"]["acceptance"] == 0.5


# ---------------------------------------------------------------------------
# F4: the 1200 fallback is labelled as assumed for unrated users only
# ---------------------------------------------------------------------------
def _rec_problems(ratings):
    return [{"contestId": 1730, "index": chr(65 + i), "name": f"P{i}",
             "rating": r, "tags": ["greedy"]}
            for i, r in enumerate(ratings)]


def test_f4_unrated_user_why_is_marked_assumed(db):
    user = _user(db, current_rating=None)
    recs = services.recommend(db, user, _rec_problems([1200, 1300, 1400]),
                              limit=3)
    assert len(recs) == 3
    for rec in recs:
        assert rec["why"].get("assumed") is True
        assert rec["why"]["user_rating"] == 1200


def test_f4_rated_user_why_is_not_assumed(db):
    user = _user(db, current_rating=1500)
    recs = services.recommend(db, user, _rec_problems([1500, 1600, 1700]),
                              limit=3)
    assert len(recs) == 3
    for rec in recs:
        assert rec["why"].get("assumed") is None
        assert rec["why"]["user_rating"] == 1500


# ---------------------------------------------------------------------------
# F7: regression locks -- the walkthrough's 8 / 1071 / TLE 1 / greedy 50%
# were misreads; the computations below are the truth.
# ---------------------------------------------------------------------------
def test_f7_total_solved_is_ten_not_eight(db):
    user = _his_record(db)
    assert len(services.solved_problem_ids(db, user.id)) == 10
    assert services.analytics(db, user.id)["solved"] == 10


def test_f7_avg_solved_rating_is_960_not_1071(db):
    user = _his_record(db)
    solved_ids = services.solved_problem_ids(db, user.id)
    ratings = [p.rating for p in db.query(models.Problem)
               .filter(models.Problem.id.in_(solved_ids)).all()]
    assert len(ratings) == 10
    assert sum(ratings) / len(ratings) == 960


def test_f7_verdicts_have_runtime_error_not_tle(db):
    user = _his_record(db)
    breakdown = {b["verdict"]: b["count"]
                 for b in services.failure_patterns(db, user.id)["verdict_breakdown"]}
    assert breakdown == {"OK": 10, "WRONG_ANSWER": 4,
                         "COMPILATION_ERROR": 1, "RUNTIME_ERROR": 1}
    assert "TIME_LIMIT_EXCEEDED" not in breakdown


def test_f7_greedy_is_100_and_all_tags_present(db):
    user = _his_record(db)
    stats = {t["tag"]: t for t in services.tag_stats(db, user.id)}
    assert len(stats) == 11
    assert stats["greedy"]["attempted"] == 5
    assert stats["greedy"]["solved"] == 5
    assert stats["greedy"]["acceptance"] == 1.0
    assert stats["shortest paths"]["acceptance"] == 0.0
    for tag in ("dsu", "trees", "data structures"):
        assert stats[tag]["acceptance"] == 1.0


def test_f7_difficulty_buckets_total_ten(db):
    user = _his_record(db)
    buckets = {b["bucket"]: b for b in services.difficulty_buckets(db, user.id)}
    assert buckets["800-1199"]["solved"] == 9
    assert buckets["800-1199"]["attempted"] == 9
    assert buckets["1600-1999"]["solved"] == 1
    assert buckets["1600-1999"]["attempted"] == 2
    assert sum(b["solved"] for b in buckets.values()) == 10
