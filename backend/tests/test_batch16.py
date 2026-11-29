"""Batch 16 tests — code-review Low 38 + sw.js precache + perf (2026-11-29).

Covers, per Low number in specs/batch16/spec.md:
- L1 failed retrain stamps no cooldown; L2 pool_pre_ping; L3 stale
  rate-limit buckets evicted; L5 export dedupes revisions; L6 disconnect
  clears current_rating; L7 rating-history cache never stores failed/empty
  and is bounded; L8 cached post-mortem survives a CF outage; L12 Practice
  filters reach the recommender; L16 .ics folding at 75 octets; L17 CF
  FAILED responses are never retried; L19 unrated problems stay eligible;
  L20 sub-800 difficulty bucket; L21 natural problem-index sort; L22 sync
  bulk-fetches known submissions; L24 no deprecated datetime calls;
  L25 no legacy Query.get(); L26 logout clears cookies on the 401 path;
  L27 demo endpoints rate-limited; L30 _tag_stats counts each problem once;
  L31 model writes are atomic (no .tmp left behind); L32 model_status
  tolerates missing evaluation keys; P5b the session marker cookie.
Runs against a throwaway SQLite DB (TEST_DATABASE_URL). No network is
touched except the stubbed CF client in L17.
"""
import asyncio
import os
import re
import secrets
import sys
import time
from datetime import datetime, timedelta, timezone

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

from app import auth, models, ratelimit  # noqa: E402
import app.cf as cfmod  # noqa: E402
from app import ml as mlmod  # noqa: E402
from app import services  # noqa: E402
from app import sync as syncmod  # noqa: E402
from app.cf import CFError  # noqa: E402
from app.db import Base  # noqa: E402
from app.localtime import utcnow_naive  # noqa: E402
import app.main as mainmod  # noqa: E402
from app.main import app  # noqa: E402

_APP_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")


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


def _csrf_token():
    return secrets.token_urlsafe(32)


def _anon_headers():
    csrf = _csrf_token()
    return {"Cookie": f"cp_csrf={csrf}", "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _tokens(user_id):
    session = dbmod.SessionLocal()
    try:
        return auth.issue_tokens(session, user_id)
    finally:
        session.close()


def _auth_headers(user_id):
    tokens = _tokens(user_id)
    csrf = _csrf_token()
    cookie = (f"cp_access={tokens['access_token']}; "
              f"cp_refresh={tokens['refresh_token']}; cp_csrf={csrf}")
    return {"Cookie": cookie, "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _refresh_headers(refresh_token):
    csrf = _csrf_token()
    return {"Cookie": f"cp_refresh={refresh_token}; cp_csrf={csrf}",
            "X-CSRF-Token": csrf, "Origin": ORIGIN}


def _user(db, email="a@test.dev", rating=None):
    u = models.User(email=email, password_hash=auth.hash_password("secret123"),
                    email_verified=True)
    if rating is not None:
        u.current_rating = rating
    db.add(u)
    db.commit()
    return u


def _prob(db, contest_id, index, rating, tags=None, name="P"):
    p = models.Problem(contest_id=contest_id, index=index, name=name,
                       rating=rating, tags=tags or ["dp"])
    db.add(p)
    db.commit()
    return p


def _set_cookies(response):
    return "; ".join(response.headers.get_list("set-cookie")).lower()



# ---------------------------------------------------------------------------
# L1 — failed retrain stamps no cooldown
# ---------------------------------------------------------------------------
def test_l1_failed_retrain_stamps_no_cooldown(client, db, monkeypatch):
    monkeypatch.setattr(mainmod, "_last_retrain_finished_at", None)

    def _boom(db_):
        raise RuntimeError("training blew up")

    monkeypatch.setattr("app.main.ml.train_model", _boom)
    user = _user(db)
    headers = _auth_headers(user.id)
    r1 = client.post("/api/v1/ml/retrain", headers=headers)
    assert r1.status_code == 500, r1.text
    db.refresh(user)
    assert user.last_retrain_at is None
    # A second attempt must still reach training (500), not 429: no
    # cooldown was stamped by the failed run.
    r2 = client.post("/api/v1/ml/retrain", headers=headers)
    assert r2.status_code == 500, r2.text


# ---------------------------------------------------------------------------
# L2 — pool_pre_ping on the engine (source check: the test engine is a
# throwaway sqlite one, so the shipped setting is asserted, not the pool)
# ---------------------------------------------------------------------------
def test_l2_pool_pre_ping_configured():
    src = open(os.path.join(_APP_DIR, "db.py"), encoding="utf-8").read()
    assert "pool_pre_ping=True" in src


# ---------------------------------------------------------------------------
# L3 — stale in-memory rate-limit buckets are evicted
# ---------------------------------------------------------------------------
def test_l3_stale_rate_limit_buckets_evicted():
    now = time.monotonic()  # buckets are keyed on monotonic time
    stale = now - 10 * 3600
    for i in range(5100):
        ratelimit._ip_failures[f"203.0.113.{i}"] = [stale]
    ratelimit.check_login_allowed("198.51.100.1", "x@test.dev")
    assert len(ratelimit._ip_failures) <= 10


# ---------------------------------------------------------------------------
# L5 — export dedupes a revision that is both due and done
# ---------------------------------------------------------------------------
def test_l5_export_dedupes_revision_in_due_and_done(client, db):
    user = _user(db)
    p = _prob(db, 1730, "A", 1200, ["dp"], name="Planar Reflections")
    rev = models.Revision(user_id=user.id, problem_id=p.id, interval_days=1,
                          interval_step=0,
                          due_date=utcnow_naive() - timedelta(days=1),
                          last_result="good")
    db.add(rev)
    db.commit()
    r = client.get("/api/v1/export", headers=_auth_headers(user.id))
    assert r.status_code == 200, r.text
    ids = [row["id"] for row in r.json()["revisions"]]
    assert ids.count(rev.id) == 1


# ---------------------------------------------------------------------------
# L6 — disconnecting the handle clears the stale rating
# ---------------------------------------------------------------------------
def test_l6_disconnect_handle_clears_current_rating(client, db):
    user = _user(db, rating=1500)
    db.add(models.CfAccount(user_id=user.id, handle="khalid",
                            handle_norm="khalid"))
    db.commit()
    r = client.delete("/api/v1/settings/handle",
                      headers=_auth_headers(user.id))
    assert r.status_code == 200, r.text
    db.refresh(user)
    assert user.current_rating is None


# ---------------------------------------------------------------------------
# L7 — rating-history cache: never stores failed/empty, bounded at 500
# ---------------------------------------------------------------------------
def test_l7_rating_history_never_caches_failures_or_empty(monkeypatch):
    mainmod._rating_cache.clear()

    async def _boom(handle):
        raise CFError("down")

    monkeypatch.setattr(mainmod.cf, "user_rating", _boom)
    assert asyncio.run(mainmod._rating_history("h-down")) == []
    assert "h-down" not in mainmod._rating_cache

    async def _empty(handle):
        return []

    monkeypatch.setattr(mainmod.cf, "user_rating", _empty)
    assert asyncio.run(mainmod._rating_history("h-new")) == []
    assert "h-new" not in mainmod._rating_cache

    async def _rows(handle):
        return [{"contestName": "Round #1", "newRating": 1500,
                 "ratingUpdateTimeSeconds": 1700000000}]

    monkeypatch.setattr(mainmod.cf, "user_rating", _rows)
    hist = asyncio.run(mainmod._rating_history("h-ok"))
    assert len(hist) == 1 and hist[0]["rating"] == 1500
    assert "h-ok" in mainmod._rating_cache

    # Bound: fill to exactly 500 entries; the next insert evicts the
    # oldest (h-ok, inserted first) instead of growing past the bound.
    for i in range(499):
        mainmod._rating_cache[f"fill-{i}"] = (time.monotonic(), [])
    assert len(mainmod._rating_cache) == 500
    asyncio.run(mainmod._rating_history("h-new2"))
    assert len(mainmod._rating_cache) == 500
    assert "h-ok" not in mainmod._rating_cache
    assert "h-new2" in mainmod._rating_cache
    mainmod._rating_cache.clear()


# ---------------------------------------------------------------------------
# L8 — cached post-mortem survives a CF outage; 502 only when CF is down
# AND the user has no local record; 404 when CF answers and it is unknown
# ---------------------------------------------------------------------------
def _cf_down(monkeypatch):
    async def _boom():
        raise CFError("Codeforces is down")

    monkeypatch.setattr(mainmod.cf, "contest_list", _boom)


def test_l8_cached_postmortem_survives_cf_outage(client, db, monkeypatch):
    _cf_down(monkeypatch)
    user = _user(db)
    db.add(models.CfAccount(user_id=user.id, handle="khalid",
                            handle_norm="khalid"))
    db.add(models.RatingHistory(user_id=user.id, contest_id=1234,
                                contest_name="Round #1234", rating=1500,
                                old_rating=1400, rated_at=utcnow_naive()))
    db.commit()
    r = client.get("/api/v1/postmortems/1234", headers=_auth_headers(user.id))
    assert r.status_code == 200, r.text
    assert r.json().get("contest_name") == "Round #1234"


def test_l8_unknown_contest_cf_down_is_502(client, db, monkeypatch):
    _cf_down(monkeypatch)
    user = _user(db)
    db.add(models.CfAccount(user_id=user.id, handle="khalid",
                            handle_norm="khalid"))
    db.commit()
    r = client.get("/api/v1/postmortems/9999", headers=_auth_headers(user.id))
    assert r.status_code == 502, r.text


def test_l8_unknown_contest_cf_up_is_404(client, db, monkeypatch):
    async def _empty():
        return []

    monkeypatch.setattr(mainmod.cf, "contest_list", _empty)
    user = _user(db)
    db.add(models.CfAccount(user_id=user.id, handle="khalid",
                            handle_norm="khalid"))
    db.commit()
    r = client.get("/api/v1/postmortems/9999", headers=_auth_headers(user.id))
    assert r.status_code == 404, r.text


# ---------------------------------------------------------------------------
# L12 — Practice filters reach the recommender (not just the top-24
# unfiltered picks)
# ---------------------------------------------------------------------------
def _cf_problems():
    return [
        {"contestId": 1730, "index": "A", "name": "P1", "rating": 1200,
         "tags": ["greedy"]},
        {"contestId": 1730, "index": "B", "name": "P2", "rating": 1300,
         "tags": ["math"]},
        {"contestId": 1730, "index": "C", "name": "P3", "rating": 1400,
         "tags": ["greedy", "dp"]},
        {"contestId": 1730, "index": "D", "name": "P4", "tags": ["greedy"]},
        {"contestId": 1730, "index": "E", "name": "P5", "rating": 1500,
         "tags": ["greedy"]},
    ]


def test_l12_predictions_filters_reach_recommender(client, db, monkeypatch):
    user = _user(db, rating=1200)
    db.add(models.CfAccount(user_id=user.id, handle="khalid",
                            handle_norm="khalid"))
    db.commit()

    async def _problems():
        return _cf_problems()

    monkeypatch.setattr(mainmod.cf, "problemset", _problems)
    monkeypatch.setattr(
        mainmod.ml, "predict_for_user",
        lambda db_, user_, recs_, handle=None: {"predictions": [],
                                                "model": "stub"})
    headers = _auth_headers(user.id)

    def _keys(query=""):
        r = client.get(f"/api/v1/ml/predictions{query}", headers=headers)
        assert r.status_code == 200, r.text
        return {(rec["contest_id"], rec["index"])
                for rec in r.json()["recommendations"]}

    # No filter: default band 1200-1400 + the unrated problem.
    assert _keys() == {(1730, "A"), (1730, "B"), (1730, "C"), (1730, "D")}
    # Tag filter keeps only greedy problems.
    assert _keys("?tag=greedy") == {(1730, "A"), (1730, "C"), (1730, "D")}
    # An explicit rating band drops the unrated problem (and >1400).
    assert _keys("?min_rating=1000") == {(1730, "A"), (1730, "B"),
                                         (1730, "C")}
    assert _keys("?max_rating=1300") == {(1730, "A"), (1730, "B")}


# ---------------------------------------------------------------------------
# L16 — .ics lines fold at 75 octets, never splitting a multi-byte char
# ---------------------------------------------------------------------------
def test_l16_ics_fold_ascii_and_multibyte():
    line = "SUMMARY:" + "x" * 100
    parts = mainmod._ics_fold(line)
    assert len(parts) > 1
    for part in parts:
        assert len(part.encode("utf-8")) <= 75
    assert all(p.startswith(" ") for p in parts[1:])
    assert parts[0] + "".join(p[1:] for p in parts[1:]) == line
    mb = "SUMMARY:" + "é" * 40
    parts = mainmod._ics_fold(mb)
    assert len(parts) > 1
    for part in parts:
        assert len(part.encode("utf-8")) <= 75
        part.encode("utf-8").decode("utf-8")  # no split character
    assert parts[0] + "".join(p[1:] for p in parts[1:]) == mb
    assert mainmod._ics_fold("SHORT") == ["SHORT"]


def test_l16_ics_export_folds_long_lines(client, db, monkeypatch):
    start = int(datetime(2026, 11, 28, 18, 0, tzinfo=timezone.utc).timestamp())
    long_name = "Codeforces Round #" + "9" * 90  # 108 chars

    async def _list():
        return [{"id": 7, "name": long_name, "phase": "BEFORE",
                 "startTimeSeconds": start, "durationSeconds": 7200}]

    monkeypatch.setattr(mainmod.cf, "contest_list", _list)
    u = _user(db)
    r = client.get("/api/v1/calendar/export.ics", headers=_auth_headers(u.id))
    assert r.status_code == 200, r.text
    for line in r.text.splitlines():
        assert len(line.encode("utf-8")) <= 75, line


# ---------------------------------------------------------------------------
# L17 — a FAILED Codeforces response is raised at once, never retried
# ---------------------------------------------------------------------------
class _FailedResp:
    def json(self):
        return {"status": "FAILED", "comment": "handle: not found"}


class _CountingAsyncClient:
    calls = 0

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, params=None):
        type(self).calls += 1
        return _FailedResp()


def test_l17_failed_response_never_retried(monkeypatch):
    monkeypatch.setattr(cfmod, "CF_MIN_INTERVAL_S", 0)
    monkeypatch.setattr(httpx, "AsyncClient", _CountingAsyncClient)
    _CountingAsyncClient.calls = 0
    with pytest.raises(CFError):
        asyncio.run(cfmod.cf.user_status("no-such-handle"))
    assert _CountingAsyncClient.calls == 1


# ---------------------------------------------------------------------------
# L19 — unrated problems stay eligible when no rating band is asked for
# ---------------------------------------------------------------------------
def test_l19_recommend_keeps_unrated_without_band(db):
    user = _user(db, rating=1200)
    problems = _cf_problems()
    keys = {(r["contest_id"], r["index"])
            for r in services.recommend(db, user, problems)}
    assert (1730, "D") in keys  # unrated, no band: eligible
    assert (1730, "E") not in keys  # above the default 1200-1400 band
    keys_band = {(r["contest_id"], r["index"]) for r in services.recommend(
        db, user, problems, min_rating=1000)}
    assert (1730, "D") not in keys_band  # explicit band excludes unrated
    assert (1730, "A") in keys_band


# ---------------------------------------------------------------------------
# L20 — sub-800 rated problems get their own bucket, not "unrated"
# ---------------------------------------------------------------------------
def test_l20_sub800_bucket_and_unrated_bucket(db):
    user = _user(db)
    p_low = _prob(db, 1730, "A", 500, ["greedy"])
    p_unr = _prob(db, 1730, "B", None, ["math"])
    now = utcnow_naive()
    for cf_id, prob in ((201, p_low), (202, p_unr)):
        db.add(models.Submission(cf_submission_id=cf_id, user_id=user.id,
                                 problem_id=prob.id, verdict="OK",
                                 submitted_at=now))
    db.commit()
    buckets = services.difficulty_buckets(db, user.id)
    by_id = {b["bucket"]: b for b in buckets}
    assert buckets[0]["bucket"] == "<800"  # first, before 800-1199
    assert by_id["<800"]["attempted"] == 1
    assert by_id["<800"]["solved"] == 1
    assert by_id["unrated"]["attempted"] == 1
    assert by_id["unrated"]["solved"] == 1


# ---------------------------------------------------------------------------
# L21 — problem indexes sort naturally ("A2" before "A10")
# ---------------------------------------------------------------------------
def test_l21_natural_index_sort():
    assert sorted(["A10", "A2", "B1", "A"],
                  key=services._natural_index) == ["A", "A2", "A10", "B1"]
    assert sorted(["10", "2", "1"], key=services._natural_index) == [
        "1", "2", "10"]


# ---------------------------------------------------------------------------
# L22 — sync bulk-fetches known submissions (pre-seeded + new, no dup)
# ---------------------------------------------------------------------------
def test_l22_sync_bulk_fetch_no_duplicates(db, monkeypatch):
    user = _user(db)
    db.add(models.CfAccount(user_id=user.id, handle="tourist",
                            handle_norm="tourist"))
    p = _prob(db, 1730, "A", 1200, ["dp"], name="Planar Reflections")
    db.add(models.Submission(cf_submission_id=111, user_id=user.id,
                             problem_id=p.id, verdict="OK",
                             submitted_at=datetime(2024, 11, 14, 22, 13, 20),
                             language="C++17"))
    db.commit()

    def _sub(cf_id, ts):
        return {"id": cf_id, "verdict": "OK", "creationTimeSeconds": ts,
                "programmingLanguage": "C++17",
                "problem": {"contestId": 1730, "index": "A",
                            "name": "Planar Reflections", "rating": 1200,
                            "tags": ["dp"]}}

    async def fake_status(handle, start_from=1, count=1000):
        if start_from == 1:
            # CF returns newest-first: the new row comes before the
            # already-known one, or the loop stops at the known id.
            return [_sub(112, 1700000001), _sub(111, 1700000000)]
        return []

    async def fake_rating(handle):
        return []

    monkeypatch.setattr(syncmod.cf, "user_status", fake_status)
    monkeypatch.setattr(syncmod.cf, "user_rating", fake_rating)
    job = syncmod.enqueue_sync(db, user.id)
    asyncio.run(syncmod.run_sync(db, user, job))
    assert db.query(models.Submission).count() == 2
    assert db.query(models.Submission).filter_by(
        cf_submission_id=112).count() == 1
    assert job.status == "done"


# ---------------------------------------------------------------------------
# L24 — no deprecated datetime.utcnow()/utcfromtimestamp() calls left
# ---------------------------------------------------------------------------
def test_l24_no_deprecated_datetime_calls():
    bad = []
    for fname in sorted(os.listdir(_APP_DIR)):
        if not fname.endswith(".py"):
            continue
        path = os.path.join(_APP_DIR, fname)
        for i, line in enumerate(open(path, encoding="utf-8"), 1):
            if ("datetime.utcnow()" in line
                    or "datetime.utcfromtimestamp(" in line):
                bad.append(f"{fname}:{i}")
    assert bad == []


# ---------------------------------------------------------------------------
# L25 — no legacy Query.get() left in app code
# ---------------------------------------------------------------------------
def test_l25_no_legacy_query_get():
    pat = re.compile(r"\.query\([^)]*\)\.get\(")
    bad = []
    for fname in sorted(os.listdir(_APP_DIR)):
        if not fname.endswith(".py"):
            continue
        path = os.path.join(_APP_DIR, fname)
        for i, line in enumerate(open(path, encoding="utf-8"), 1):
            if pat.search(line):
                bad.append(f"{fname}:{i}")
    assert bad == []


# ---------------------------------------------------------------------------
# L26 — logout clears cookies on the 401 path too, and on success
# ---------------------------------------------------------------------------
def test_l26_logout_401_still_clears_cookies(client):
    r = client.post("/api/v1/auth/logout",
                    headers=_refresh_headers("bogus-token"))
    assert r.status_code == 401, r.text
    cookies = _set_cookies(r)
    assert "cp_access=" in cookies
    assert "cp_refresh=" in cookies
    assert "cp_session=" in cookies
    assert "max-age=0" in cookies


def test_l26_logout_success_clears_cookies(client, db):
    user = _user(db)
    tokens = _tokens(user.id)
    r = client.post("/api/v1/auth/logout",
                    headers=_refresh_headers(tokens["refresh_token"]))
    assert r.status_code == 200, r.text
    cookies = _set_cookies(r)
    assert "cp_access=" in cookies
    assert "cp_session=" in cookies
    assert "max-age=0" in cookies


# ---------------------------------------------------------------------------
# L27 — demo endpoints are rate-limited per IP (100/hour)
# ---------------------------------------------------------------------------
def test_l27_demo_endpoints_rate_limited(client):
    for i in range(100):
        r = client.get("/api/v1/demo/dashboard")
        assert r.status_code == 200, (i, r.text)
    r = client.get("/api/v1/demo/dashboard")
    assert r.status_code == 429, r.text
    assert r.headers.get("Retry-After") is not None


# ---------------------------------------------------------------------------
# L30 — _tag_stats counts each problem's rating once (same definition as
# services.tag_stats): two rows for one 1000-rated problem + one 1400-rated
# problem must average 1200, not (1000+1000+1400)/3.
# ---------------------------------------------------------------------------
def test_l30_tag_stats_rating_sum_counts_problem_once():
    now = utcnow_naive()
    rows = [
        {"tags": ["greedy"], "problem_key": (1, "A"), "problem_rating": 1000,
         "submitted_at": now, "verdict": "OK"},
        {"tags": ["greedy"], "problem_key": (1, "A"), "problem_rating": 1000,
         "submitted_at": now, "verdict": "OK"},
        {"tags": ["greedy"], "problem_key": (2, "B"), "problem_rating": 1400,
         "submitted_at": now, "verdict": "OK"},
    ]
    out = mlmod._tag_stats(rows, now=now)
    # acceptance 1.0, no wrong, recent 1.0 -> weak_score is only the
    # difficulty term: W_DIFFICULTY * (1200-800)/1600.
    assert out["greedy"]["weak_score"] == round(mlmod.W_DIFFICULTY * 0.25, 3)


# ---------------------------------------------------------------------------
# L31 — model writes are atomic: train leaves the artifact and no .tmp
# ---------------------------------------------------------------------------
def test_l31_train_writes_atomically_no_tmp_left(tmp_path, monkeypatch):
    model_path = str(tmp_path / "ml_model.joblib")
    monkeypatch.setattr(mlmod, "MODEL_PATH", model_path)
    report = mlmod.train_model(None)
    assert "evaluation" in report
    assert os.path.exists(model_path)
    assert not os.path.exists(model_path + ".tmp")
    assert mlmod._load_artifact() is not None


# ---------------------------------------------------------------------------
# L32 — model_status tolerates an artifact whose evaluation lacks keys
# ---------------------------------------------------------------------------
def test_l32_model_status_missing_evaluation_keys_no_crash(monkeypatch):
    fake = {"metadata": {
        "model_type": "random_forest", "trained_at": "2026-11-29T00:00:00",
        "n_rows": 10, "n_solved": 5, "demo_rows": 10, "real_rows": 0,
        "sources": {}, "features": ["x"], "shipped": "random_forest",
        "ship_reason": "x", "bias_note": "y", "evaluation": {}}}
    monkeypatch.setattr(mlmod, "_load_artifact", lambda: fake)
    status = mlmod.model_status()
    assert status["trained"] is True
    assert status["evaluation"] == {"baseline": None, "random_forest": None,
                                    "logreg": None, "hist_gb": None,
                                    "calibration": None, "by_time": None}


# ---------------------------------------------------------------------------
# P5b — login and /auth/me plant the readable session marker; logout
# clears it (logout clearing is asserted in the L26 tests above)
# ---------------------------------------------------------------------------
def test_p5b_login_and_me_plant_session_marker(client, db, monkeypatch):
    monkeypatch.setattr(config, "TURNSTILE_SECRET_KEY", "")
    _user(db, email="p5b@test.dev")
    r = client.post("/api/v1/auth/login",
                    json={"email": "p5b@test.dev", "password": "secret123"},
                    headers=_anon_headers())
    assert r.status_code == 200, r.text
    assert "cp_session=1" in _set_cookies(r)
    u2 = _user(db, email="p5b2@test.dev")
    r2 = client.get("/api/v1/auth/me", headers=_auth_headers(u2.id))
    assert r2.status_code == 200, r2.text
    assert "cp_session=1" in _set_cookies(r2)

