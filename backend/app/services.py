"""Analytics: weak topics, recommendations, streak, heatmap.

Weak-topic model (blueprint §5 — a rule-based HEURISTIC, not a validated
score). A tag counts as weak only with enough data (>= 10 unique problems
attempted) and a high weakness score:

    weak_score = 0.40 * (1 - acceptance)
               + 0.25 * wrong_ratio          (wrong subs / all subs)
               + 0.20 * (1 - recent_acceptance)  (last 30 days)
               + 0.15 * difficulty_norm      (avg attempted rating, 800..2400)

weak = attempted >= 10 AND weak_score >= 0.50.

Recommendation scoring (blueprint §6): Score = 0.35W + 0.30D + 0.20R + 0.15P
(W weak-topic relevance, D difficulty suitability, R recent learning need,
P practice priority), every factor normalised 0–100. Every recommendation
also carries its four factors, so the frontend can render the breakdown and
generate the "why" sentence from the same numbers (premium-apply batch:
one score() for demo + landing + real app — no simplified mirror score).
Picks below MIN_SCORE_THRESHOLD (25) are dropped; showing 2 picks is fine.
"""
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from .localtime import local_day_window, to_local_date, today_local, utcnow_naive
from .models import (
    CfAccount, DailyStat, Problem, ProblemNote, ProblemPreference,
    RatingHistory, Revision, Submission, SyncJob, User, WeeklyReport,
)

INTERVALS = [1, 3, 7, 14, 30]
MIN_ATTEMPTS_FOR_WEAK = 10
WEAK_SCORE_THRESHOLD = 0.50
RECENT_DAYS = 30

# Weak-score weights (blueprint §5).
W_ACCEPTANCE = 0.40
W_WRONG = 0.25
W_RECENT = 0.20
W_DIFFICULTY = 0.15

# Minimum recommendation score (blueprint §6, premium-apply batch):
# picks below this are dropped, in the real app and in the demo alike.
# The floor of the formula is 19 (R=50, P=60, W=D=0), so 25 keeps only
# picks with a real reason behind them.
MIN_SCORE_THRESHOLD = 25


def get_cf_account(db: Session, user_id: int) -> CfAccount | None:
    return db.query(CfAccount).filter_by(user_id=user_id).first()


def _problem_key(p: Problem) -> str:
    return f"{p.contest_id}{p.index}"


def tag_stats(db: Session, user_id: int) -> list[dict]:
    """Per-tag: attempted, solved, acceptance %, avg wrong attempts, weak
    score + factor breakdown, last solve. Acceptance counts UNIQUE problems,
    never repeat submissions (blueprint §5)."""
    subs = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id)
        .all()
    )
    recent_cutoff = utcnow_naive() - timedelta(days=RECENT_DAYS)
    per_tag: dict[str, dict] = defaultdict(
        lambda: {"tag": "", "attempted": 0, "solved": 0, "wrong": 0,
                 "total_subs": 0, "recent_solved": 0, "recent_total": 0,
                 "rating_sum": 0, "rated_problems": 0,
                 "solved_problems": set(), "attempted_problems": set(),
                 "last_solve": None}
    )
    for sub, prob in subs:
        for tag in prob.tags or []:
            s = per_tag[tag]
            s["tag"] = tag
            s["total_subs"] += 1
            is_new_problem = prob.id not in s["attempted_problems"]
            s["attempted_problems"].add(prob.id)
            if is_new_problem and prob.rating is not None:
                s["rating_sum"] += prob.rating
                s["rated_problems"] += 1
            if sub.submitted_at >= recent_cutoff:
                s["recent_total"] += 1
                if sub.verdict == "OK":
                    s["recent_solved"] += 1
            if sub.verdict == "OK":
                s["solved_problems"].add(prob.id)
                if s["last_solve"] is None or sub.submitted_at > s["last_solve"]:
                    s["last_solve"] = sub.submitted_at
            else:
                s["wrong"] += 1
    out = []
    for tag, s in per_tag.items():
        attempted = len(s["attempted_problems"])
        solved = len(s["solved_problems"])
        acceptance = solved / attempted if attempted else 0.0
        avg_wrong = s["wrong"] / attempted if attempted else 0.0
        wrong_ratio = s["wrong"] / s["total_subs"] if s["total_subs"] else 0.0
        recent_acc = (s["recent_solved"] / s["recent_total"]
                      if s["recent_total"] else acceptance)
        avg_rating = (s["rating_sum"] / s["rated_problems"]
                      if s["rated_problems"] else None)
        difficulty_norm = 0.0
        if avg_rating is not None:
            difficulty_norm = max(0.0, min(1.0, (avg_rating - 800) / 1600))
        weak_score = round(
            W_ACCEPTANCE * (1 - acceptance)
            + W_WRONG * wrong_ratio
            + W_RECENT * (1 - recent_acc)
            + W_DIFFICULTY * difficulty_norm, 3)
        weak = attempted >= MIN_ATTEMPTS_FOR_WEAK and weak_score >= WEAK_SCORE_THRESHOLD
        out.append({
            "tag": tag,
            "attempted": attempted,
            "solved": solved,
            "acceptance": round(acceptance, 2),
            "avg_wrong_attempts": round(avg_wrong, 1),
            "last_solve": s["last_solve"].isoformat() if s["last_solve"] else None,
            "weak": weak,
            "weak_score": weak_score,
            "factors": {
                "acceptance": round(acceptance, 2),
                "wrong_ratio": round(wrong_ratio, 2),
                "recent_acceptance": round(recent_acc, 2),
                "avg_attempted_rating": round(avg_rating) if avg_rating else None,
            },
        })
    out.sort(key=lambda t: (t["acceptance"], -t["attempted"]))
    return out


def weak_tags(db: Session, user_id: int,
              stats: list[dict] | None = None) -> list[dict]:
    # Batch 16, L23: the dashboard already computed tag_stats — reuse
    # it instead of running the same query a third time.
    stats = stats if stats is not None else tag_stats(db, user_id)
    return [t for t in stats if t["weak"]]


def solved_problem_ids(db: Session, user_id: int) -> set[int]:
    rows = db.query(Submission.problem_id).filter(
        Submission.user_id == user_id, Submission.verdict == "OK"
    ).distinct().all()
    return {r[0] for r in rows}


def attempted_problem_ids(db: Session, user_id: int) -> set[int]:
    rows = db.query(Submission.problem_id).filter(
        Submission.user_id == user_id
    ).distinct().all()
    return {r[0] for r in rows}


def current_streak(db: Session, user_id: int) -> int:
    """Consecutive days (ending today or yesterday) with >= 1 accepted submission."""
    days = {
        to_local_date(r[0])
        for r in db.query(Submission.submitted_at)
        .filter(Submission.user_id == user_id, Submission.verdict == "OK")
        .all()
    }
    if not days:
        return 0
    today = today_local()
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def heatmap(db: Session, user_id: int, weeks: int | None = 26) -> list[dict]:
    """Daily accepted-submission counts (SVG heatmap).
    weeks=N limits to the last N weeks; weeks=None covers the full history,
    from the first accepted submission to today — so the heatmap total
    from the first accepted submission to today — so the heatmap
    total can EXCEED total solved: one problem accepted twice
    counts twice here (accepted submissions, not unique problems)."""
    if weeks is None:
        first = (
            db.query(func.min(Submission.submitted_at))
            .filter(Submission.user_id == user_id, Submission.verdict == "OK")
            .scalar()
        )
        start = to_local_date(first) if first is not None else today_local()
    else:
        start = today_local() - timedelta(days=weeks * 7 - 1)
    counts: dict[str, int] = defaultdict(int)
    for (ts,) in db.query(Submission.submitted_at).filter(
        Submission.user_id == user_id,
        Submission.verdict == "OK",
        Submission.submitted_at >= local_day_window(start)[0],
    ).all():
        counts[to_local_date(ts).isoformat()] += 1
    days = []
    d = start
    while d <= today_local():
        days.append({"date": d.isoformat(), "count": counts.get(d.isoformat(), 0)})
        d += timedelta(days=1)
    return days


def cumulative_solved(db: Session, user_id: int) -> list[dict]:
    """Cumulative DISTINCT solved problems over time (step function).
    One point per day a new problem was first solved, plus a 0 point the
    day before the first solve and a final point at today. Flat between
    active days — no invented values, so sparse histories stay honest."""
    rows = (
        db.query(Submission.problem_id, func.min(Submission.submitted_at))
        .filter(Submission.user_id == user_id, Submission.verdict == "OK")
        .group_by(Submission.problem_id)
        .order_by(func.min(Submission.submitted_at))
        .all()
    )
    per_day: dict[date, int] = {}
    for _pid, ts in rows:
        day = to_local_date(ts)
        per_day[day] = per_day.get(day, 0) + 1
    days = sorted(per_day)
    if not days:
        return []
    points = [{"date": (days[0] - timedelta(days=1)).isoformat(), "solved": 0}]
    total = 0
    for d in days:
        total += per_day[d]
        points.append({"date": d.isoformat(), "solved": total})
    today = today_local()
    if days[-1] != today:
        points.append({"date": today.isoformat(), "solved": total})
    return points


def recent_submissions(db: Session, user_id: int, limit: int = 10) -> list[dict]:
    rows = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id)
        .order_by(Submission.submitted_at.desc())
        .limit(limit)
        .all()
    )
    return [{
        "problem": {"contest_id": p.contest_id, "index": p.index, "name": p.name,
                    "rating": p.rating, "tags": p.tags or []},
        "verdict": s.verdict,
        "language": s.language,
        "submitted_at": s.submitted_at.isoformat(),
    } for s, p in rows]


def recommend(db: Session, user: User, problems: list[dict], limit: int = 12,
              tag: str | None = None, min_rating: int | None = None,
              max_rating: int | None = None, hide_solved: bool = True,
              stats: list[dict] | None = None) -> list[dict]:
    """Rule-based recommendations, scored 0–100 (blueprint §6):
    Score = 0.35W + 0.30D + 0.20R + 0.15P. 'later' and 'dismissed'
    problems are excluded; 'interested' ones stay in the list."""
    solved = solved_problem_ids(db, user.id) if hide_solved else set()
    solved_keys = set()
    if solved:
        for p in db.query(Problem).filter(Problem.id.in_(solved)).all():
            solved_keys.add((p.contest_id, p.index))
    attempted = attempted_problem_ids(db, user.id)
    attempted_keys = set()
    if attempted:
        for p in db.query(Problem).filter(Problem.id.in_(attempted)).all():
            attempted_keys.add((p.contest_id, p.index))
    # Batch 16, L23: weak_tags reuses the caller's precomputed stats
    # when given (the dashboard passes its own tag_stats).
    weak = {t["tag"]: t for t in weak_tags(db, user.id, stats)}
    rating = user.current_rating or 1200
    # Batch 11: an unrated user has no rating of their own -- 1200 is an
    # assumed starting point, never presented as their rating. The `why`
    # payload carries that so the frontend can say so.
    assumed = user.current_rating is None
    lo = min_rating if min_rating is not None else rating
    hi = max_rating if max_rating is not None else rating + 200
    excluded = {
        (p.contest_id, p.index)
        for p in db.query(Problem).join(
            ProblemPreference, ProblemPreference.problem_id == Problem.id).filter(
            ProblemPreference.user_id == user.id,
            ProblemPreference.state.in_(("later", "dismissed"))).all()
    }
    target = rating + 100  # difficulty sweet spot: just above current rating
    scored = []
    for p in problems:
        pr = p.get("rating")
        # Batch 16, L19: an unrated problem has no difficulty to match,
        # so it is eligible only when the user did NOT ask for an
        # explicit rating band (a band means "only this difficulty").
        if pr is None:
            if min_rating is not None or max_rating is not None:
                continue
        elif pr < lo or pr > hi:
            continue
            continue
        key = (p["contestId"], p["index"])
        if key in solved_keys or key in excluded:
            continue
        tags = p.get("tags", [])
        if tag and tag not in tags:
            continue
        # W — weak-topic relevance: the problem's weakest tag's score.
        weak_hits = [weak[t] for t in tags if t in weak]
        w = max((h["weak_score"] for h in weak_hits), default=0.0) * 100
        # D — difficulty suitability: 100 at target, 0 at ±200 away.
        # Unrated: no rating to compare against the target, so a
        # neutral difficulty instead of silently dropping the pick.
        d = 50.0 if pr is None else max(0.0, 100 - abs(pr - target) * 0.5)
        # R — recent learning need: how badly the tag went lately.
        if weak_hits:
            weakest = max(weak_hits, key=lambda h: h["weak_score"])
            r = (1 - weakest["factors"]["recent_acceptance"]) * 100
        else:
            r = 50.0
        # P — practice priority: tried-but-unsolved first.
        if key in attempted_keys:
            prio = 100.0
        else:
            prio = 60.0
        score = round(0.35 * w + 0.30 * d + 0.20 * r + 0.15 * prio)
        factors = {"w": round(w, 1), "d": round(d, 1), "r": round(r, 1),
                   "p": round(prio, 1)}
        # Structured "why" — the frontend renders the sentence in the
        # active locale (EN/BN). Never build a sentence here.
        if weak_hits:
            top = max(weak_hits, key=lambda h: h["weak_score"])
            if top["acceptance"] < 0.5:
                why = {"kind": "weak_acceptance", "tag": top["tag"],
                       "acceptance": int(top["acceptance"] * 100),
                       "problem_rating": pr, "user_rating": rating}
            else:
                why = {"kind": "weak_wrong", "tag": top["tag"],
                       "avg_wrong_attempts": top["avg_wrong_attempts"],
                       "problem_rating": pr, "user_rating": rating}
        else:
            why = {"kind": "near_rating", "user_rating": rating,
                   "problem_rating": pr}
        if assumed:
            why["assumed"] = True
        scored.append((score, {
            "contest_id": p["contestId"], "index": p["index"], "name": p["name"],
            "rating": pr, "tags": tags, "why": why, "score": score,
            "factors": factors,
            "platform": "codeforces",
        }))
    scored.sort(key=lambda x: x[0], reverse=True)
    # Minimum-score threshold: drop picks with no real reason behind them.
    scored = [item for item in scored if item[0] >= MIN_SCORE_THRESHOLD]
    return [item for _, item in scored[:limit]]


def set_preference(db: Session, user_id: int, contest_id: int, index: str,
                   state: str) -> None:
    """Sets a later/dismissed/interested preference on a problem."""
    prob = db.query(Problem).filter_by(
        contest_id=contest_id, index=index, platform="codeforces").first()
    if prob is None:
        # The problem may not be in the catalog yet (never synced). Record
        # it bare so the preference still applies once it appears.
        prob = Problem(contest_id=contest_id, index=index, name="", rating=None,
                       tags=[], platform="codeforces")
        db.add(prob)
        db.flush()
    pref = db.query(ProblemPreference).filter_by(
        user_id=user_id, problem_id=prob.id).first()
    if pref is None:
        pref = ProblemPreference(user_id=user_id, problem_id=prob.id, state=state)
        db.add(pref)
    else:
        pref.state = state
    db.commit()


def list_preferences(db: Session, user_id: int) -> list[dict]:
    rows = (db.query(ProblemPreference, Problem)
            .join(Problem, ProblemPreference.problem_id == Problem.id)
            .filter(ProblemPreference.user_id == user_id)
            .order_by(ProblemPreference.updated_at.desc()).all())
    return [{
        "contest_id": p.contest_id, "index": p.index, "name": p.name,
        "rating": p.rating, "tags": p.tags or [], "state": pref.state,
    } for pref, p in rows]


def build_revision_queue(db: Session, user_id: int) -> None:
    """Seed the revision queue from history: problems solved after many wrong
    attempts, or attempted but never solved. Interval starts at 1 day."""
    per_problem: dict[int, dict] = defaultdict(lambda: {"wrong": 0, "solved": False})
    for sub in db.query(Submission).filter(Submission.user_id == user_id).all():
        p = per_problem[sub.problem_id]
        if sub.verdict == "OK":
            p["solved"] = True
        else:
            p["wrong"] += 1
    existing = {r.problem_id for r in db.query(Revision).filter(Revision.user_id == user_id).all()}
    now = utcnow_naive()
    for pid, info in per_problem.items():
        if pid in existing:
            continue
        if (info["solved"] and info["wrong"] >= 3) or (not info["solved"] and info["wrong"] >= 2):
            db.add(Revision(
                user_id=user_id, problem_id=pid, interval_days=1, interval_step=0,
                due_date=now + timedelta(days=1), wrong_attempts=info["wrong"],
            ))
    db.commit()


def review_revision(db: Session, user_id: int, revision_id: int, result: str) -> Revision | None:
    """Again/Hard/Good/Easy — move the interval along [1,3,7,14,30] days.
    Again: back to 1 day. Hard: stay near the current interval. Good: next
    interval. Easy: advance two steps. The revision is rescheduled, never
    finished — when its next due date arrives it shows up as due again."""
    rev = db.query(Revision).filter(
        Revision.id == revision_id, Revision.user_id == user_id).first()
    if rev is None:
        return None
    step = rev.interval_step
    if result == "again":
        step = 0
    elif result == "hard":
        step = step  # same interval
    elif result == "good":
        step = min(step + 1, len(INTERVALS) - 1)
    elif result == "easy":
        step = min(step + 2, len(INTERVALS) - 1)
    else:
        return None
    rev.interval_step = step
    rev.interval_days = INTERVALS[step]
    rev.last_result = result
    rev.due_date = utcnow_naive() + timedelta(days=INTERVALS[step])
    db.commit()
    return rev


def revision_list(db: Session, user_id: int, tab: str) -> list[dict]:
    now = utcnow_naive()
    q = db.query(Revision, Problem).join(Problem, Revision.problem_id == Problem.id).filter(
        Revision.user_id == user_id)
    if tab == "due":
        q = q.filter(Revision.due_date <= now).order_by(Revision.due_date.asc())
    elif tab == "upcoming":
        q = q.filter(Revision.due_date > now).order_by(Revision.due_date.asc())
    else:  # done — reviewed at least once, most recently reviewed first
        q = q.filter(Revision.last_result.isnot(None)).order_by(
            Revision.updated_at.desc())
    rows = q.all()
    return [{
        "id": r.id,
        "problem": {"contest_id": p.contest_id, "index": p.index, "name": p.name,
                    "rating": p.rating, "tags": p.tags or []},
        "interval_days": r.interval_days,
        "due_date": r.due_date.isoformat(),
        "last_result": r.last_result,
        "wrong_attempts": r.wrong_attempts,
        "done": r.last_result is not None,
    } for r, p in rows]


# ---------------------------------------------------------------------------
# Batch 2 — failure-pattern analysis.
#
# Codeforces returns `passedTestCount` per submission: how many tests
# passed before the verdict. Buckets (documented thresholds, not a
# claim about any one problem's test count):
#   early  = passed <= 2 tests   (failed on test 1-3)
#   middle = passed 3-9 tests
#   late   = passed >= 10 tests
# A per-topic "signal" is only claimed with enough wrong submissions
# (MIN_WRONG_FOR_SIGNAL); anything thinner is reported as `thin` and
# the UI shows the counts without a pattern claim. Everything here
# reports what was OBSERVED — the frontend hedges the interpretation
# ("which often means..."), never a diagnosis.
# ---------------------------------------------------------------------------

from statistics import median as _median

EARLY_MAX_PASSED = 2
MID_MAX_PASSED = 9
MIN_WRONG_FOR_SIGNAL = 3
DOMINANT_STAGE_SHARE = 0.6


def _test_stage(passed: int | None) -> str | None:
    if passed is None:
        return None
    if passed <= EARLY_MAX_PASSED:
        return "early"
    if passed <= MID_MAX_PASSED:
        return "middle"
    return "late"


def _median_or_none(values: list[int]) -> float | None:
    if not values:
        return None
    return round(float(_median(values)), 1)


def _compute_failure_patterns(rows: list[dict], now: datetime | None = None) -> dict:
    """Pure computation over submission rows. Each row: verdict (str),
    passed_test_count (int|None), problem (dict with contest_id/index/
    name/rating/tags), submitted_at (datetime). Shared by the real
    endpoint (DB rows) and the demo seed (generated dicts) so the two
    can never drift apart."""
    total = len(rows)
    wrong = [r for r in rows if r["verdict"] != "OK"]
    total_wrong = len(wrong)
    with_test = sum(1 for r in rows if r.get("passed_test_count") is not None)

    verdict_counts: dict[str, int] = defaultdict(int)
    for r in rows:
        verdict_counts[r["verdict"]] += 1
    verdict_breakdown = [
        {"verdict": v, "count": c}
        for v, c in sorted(verdict_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    stages = {"early": 0, "middle": 0, "late": 0, "unknown": 0}
    for r in wrong:
        stage = _test_stage(r.get("passed_test_count"))
        stages[stage if stage else "unknown"] += 1

    per_topic: dict[str, dict] = defaultdict(
        lambda: {"wrong": 0, "verdicts": defaultdict(int), "passed": [],
                 "early": 0, "known": 0})
    for r in wrong:
        for tag in (r["problem"].get("tags") or []):
            cell = per_topic[tag]
            cell["wrong"] += 1
            cell["verdicts"][r["verdict"]] += 1
            passed = r.get("passed_test_count")
            if passed is not None:
                cell["passed"].append(passed)
                cell["known"] += 1
                if _test_stage(passed) == "early":
                    cell["early"] += 1
    topics = []
    for tag, cell in per_topic.items():
        early_share = (round(cell["early"] / cell["known"], 2)
                       if cell["known"] else None)
        late_count = sum(1 for p in cell["passed"]
                         if _test_stage(p) == "late")
        late_share = (round(late_count / cell["known"], 2)
                      if cell["known"] else None)
        if cell["wrong"] < MIN_WRONG_FOR_SIGNAL or cell["known"] < MIN_WRONG_FOR_SIGNAL:
            # Too few wrong submissions, or too few of them carry test
            # counts, to claim any pattern — counts are shown, the
            # pattern is not.
            signal = "thin"
        elif early_share is not None and early_share >= DOMINANT_STAGE_SHARE:
            signal = "early"
        elif late_share is not None and late_share >= DOMINANT_STAGE_SHARE:
            signal = "late"
        else:
            signal = "mixed"
        topics.append({
            "tag": tag,
            "wrong": cell["wrong"],
            "verdicts": dict(sorted(cell["verdicts"].items())),
            "median_passed": _median_or_none(cell["passed"]),
            "early_share": early_share,
            "late_share": late_share,
            "signal": signal,
        })
    topics.sort(key=lambda t: (-t["wrong"], t["tag"]))

    per_problem: dict[tuple, dict] = {}
    for r in rows:
        p = r["problem"]
        key = (p["contest_id"], p["index"])
        cell = per_problem.setdefault(key, {
            "problem": p, "wrong": 0, "verdicts": [],
            "passed": [], "solved": False,
            "first_attempt": None, "last_attempt": None})
        ts = r["submitted_at"]
        if cell["first_attempt"] is None or ts < cell["first_attempt"]:
            cell["first_attempt"] = ts
        if cell["last_attempt"] is None or ts > cell["last_attempt"]:
            cell["last_attempt"] = ts
        if r["verdict"] == "OK":
            cell["solved"] = True
        else:
            cell["wrong"] += 1
            cell["verdicts"].append(r["verdict"])
            if r.get("passed_test_count") is not None:
                cell["passed"].append(r["passed_test_count"])
    problems = []
    for cell in per_problem.values():
        if cell["wrong"] == 0:
            continue
        problems.append({
            "problem": cell["problem"],
            "wrong_attempts": cell["wrong"],
            "solved": cell["solved"],
            "verdicts": sorted(set(cell["verdicts"])),
            "passed_tests": sorted(cell["passed"]),
            "median_passed": _median_or_none(cell["passed"]),
            "first_attempt": cell["first_attempt"].isoformat(),
            "last_attempt": cell["last_attempt"].isoformat(),
        })
    problems.sort(key=lambda p: (-p["wrong_attempts"], p["last_attempt"]))
    problems = problems[:8]

    # Wrong attempts before the first AC, per solved problem.
    first_ok: dict[tuple, datetime] = {}
    wrong_before: dict[tuple, int] = defaultdict(int)
    solved_keys: set[tuple] = set()
    for r in sorted(rows, key=lambda r: r["submitted_at"]):
        key = (r["problem"]["contest_id"], r["problem"]["index"])
        if r["verdict"] == "OK":
            if key not in first_ok:
                first_ok[key] = r["submitted_at"]
                solved_keys.add(key)
        elif key not in first_ok:
            wrong_before[key] += 1
    buckets = {"zero": 0, "one_two": 0, "three_plus": 0}
    counts = []
    for key in solved_keys:
        n = wrong_before.get(key, 0)
        counts.append(n)
        if n == 0:
            buckets["zero"] += 1
        elif n <= 2:
            buckets["one_two"] += 1
        else:
            buckets["three_plus"] += 1

    # Recent window: wrong attempts in the last RECENT_DAYS days (same
    # 30-day convention as the weak-score recent acceptance). `now` is a
    # parameter so tests can pin the window; production passes None.
    if now is None:
        now = utcnow_naive()
    cutoff = now - timedelta(days=RECENT_DAYS)
    recent_wrong = [r for r in wrong if r["submitted_at"] >= cutoff]
    recent_counts: dict[str, int] = defaultdict(int)
    recent_topics: dict[str, int] = defaultdict(int)
    for r in recent_wrong:
        recent_counts[r["verdict"]] += 1
        for tag in (r["problem"].get("tags") or []):
            recent_topics[tag] += 1
    recent = {
        "window_days": RECENT_DAYS,
        "total_wrong": len(recent_wrong),
        "verdict_breakdown": [
            {"verdict": v, "count": c}
            for v, c in sorted(recent_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "top_topics": [
            {"tag": tag, "wrong": n}
            for tag, n in sorted(recent_topics.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        ],
    }

    return {
        "total_submissions": total,
        "total_wrong": total_wrong,
        "with_test_data": with_test,
        "without_test_data": total - with_test,
        "enough_data": total_wrong >= MIN_WRONG_FOR_SIGNAL,
        "recent": recent,
        "verdict_breakdown": verdict_breakdown,
        "test_stages": stages,
        "per_topic": topics,
        "per_problem": problems,
        "wrong_before_first_ac": {
            **buckets,
            "median": _median_or_none(counts) if counts else None,
            "solved_problems": len(solved_keys),
        },
    }


def failure_patterns(db: Session, user_id: int) -> dict:
    """Failure patterns from the user's own synced submissions."""
    rows = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id)
        .all()
    )
    dicts = [{
        "verdict": s.verdict,
        "passed_test_count": s.passed_test_count,
        "problem": {"contest_id": p.contest_id, "index": p.index,
                    "name": p.name, "rating": p.rating, "tags": p.tags or []},
        "submitted_at": s.submitted_at,
    } for s, p in rows]
    return _compute_failure_patterns(dicts)


# ---------------------------------------------------------------------------
# Batch 4 — contest post-mortem.
#
# A post-mortem is per-contest, computed live from the user's own synced
# submissions for that contest. It reports what was OBSERVED — never a
# diagnosis, never a fabricated contest. A known contest with no user
# submissions returns has_data False (e.g. Round 1138 for a user who
# did not play it); the caller decides the HTTP shape.
# ---------------------------------------------------------------------------




def _natural_index(index: str) -> tuple[str, int]:
    """Sort key for problem indexes ("A2" < "A10"): the leading letters,
    then the trailing number. Plain string sort puts "A10" before "A2"
    (Batch 16, L21)."""
    m = re.match(r"^([A-Za-z]*)(\d+)$", index or "")
    if m:
        return (m.group(1), int(m.group(2)))
    return (index or "", 0)
def _compute_postmortem(rows: list[dict], contest_id: int,
                       contest_name: str | None = None) -> dict:
    """Pure computation over submission rows for one contest. Each row:
    verdict (str), passed_test_count (int|None), problem (dict with
    contest_id/index/name/rating/tags), submitted_at (datetime). Shared
    by the real endpoint (DB rows) and the demo seed (generated dicts)
    so the two can never drift apart."""
    total = len(rows)
    if total == 0:
        return {
            "contest_id": contest_id,
            "contest_name": contest_name,
            "has_data": False,
            "attempted": 0,
            "solved": 0,
            "total_submissions": 0,
            "verdict_breakdown": [],
            "first_submission": None,
            "last_submission": None,
            "time_spent_minutes": None,
            "per_problem": [],
            "unsolved": [],
            "weak_topics": [],
            "practice_next_week": {"topics": [], "problems": []},
        }
    verdict_counts: dict[str, int] = defaultdict(int)
    for r in rows:
        verdict_counts[r["verdict"]] += 1
    verdict_breakdown = [
        {"verdict": v, "count": c}
        for v, c in sorted(verdict_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    stamps = sorted(r["submitted_at"] for r in rows)
    time_spent = None
    if len(stamps) >= 2:
        time_spent = round((stamps[-1] - stamps[0]).total_seconds() / 60, 1)
    per_problem: dict[tuple, dict] = {}
    for r in rows:
        p = r["problem"]
        key = (p["contest_id"], p["index"])
        cell = per_problem.setdefault(key, {
            "problem": p, "attempts": 0, "wrong": 0, "solved": False,
            "verdicts": set(), "first_attempt": None, "last_attempt": None,
            "first_ok": None})
        ts = r["submitted_at"]
        cell["attempts"] += 1
        cell["verdicts"].add(r["verdict"])
        if cell["first_attempt"] is None or ts < cell["first_attempt"]:
            cell["first_attempt"] = ts
        if cell["last_attempt"] is None or ts > cell["last_attempt"]:
            cell["last_attempt"] = ts
        if r["verdict"] == "OK":
            cell["solved"] = True
            if cell["first_ok"] is None or ts < cell["first_ok"]:
                cell["first_ok"] = ts
        else:
            cell["wrong"] += 1
    problems = []
    unsolved = []
    for cell in per_problem.values():
        minutes_to_solve = None
        if cell["first_ok"] is not None:
            minutes_to_solve = round(
                (cell["first_ok"] - cell["first_attempt"]).total_seconds() / 60, 1)
        problems.append({
            "problem": cell["problem"],
            "attempts": cell["attempts"],
            "wrong_attempts": cell["wrong"],
            "solved": cell["solved"],
            "first_attempt": cell["first_attempt"].isoformat(),
            "last_attempt": cell["last_attempt"].isoformat(),
            "minutes_to_solve": minutes_to_solve,
            "verdicts": sorted(cell["verdicts"]),
        })
        if not cell["solved"]:
            unsolved.append(cell["problem"])
    problems.sort(key=lambda p: _natural_index(p["problem"]["index"]))
    unsolved.sort(key=lambda p: _natural_index(p["index"]))
    # Weak topics: tags attempted on >= 2 unique problems in this
    # contest with acceptance below 50% (same bar as contest_analysis).
    tag_attempted: dict[str, set] = defaultdict(set)
    tag_solved: dict[str, set] = defaultdict(set)
    for cell in per_problem.values():
        key = (cell["problem"]["contest_id"], cell["problem"]["index"])
        for tag in (cell["problem"].get("tags") or []):
            tag_attempted[tag].add(key)
            if cell["solved"]:
                tag_solved[tag].add(key)
    weak_topics = []
    for tag in sorted(tag_attempted):
        attempted = tag_attempted[tag]
        solved = tag_solved.get(tag, set())
        if len(attempted) >= 2 and len(solved) / len(attempted) < 0.5:
            weak_topics.append({
                "tag": tag,
                "attempted": len(attempted),
                "solved": len(solved),
                "acceptance": round(len(solved) / len(attempted), 2),
            })
    weak_topics.sort(key=lambda t: (t["acceptance"], t["tag"]))
    # Practice next week: weak topics first, then tags of unsolved
    # problems (deduped, top 3); unsolved problems as the work list.
    topics: list[str] = [t["tag"] for t in weak_topics]
    for p in unsolved:
        for tag in (p.get("tags") or []):
            if tag not in topics:
                topics.append(tag)
    return {
        "contest_id": contest_id,
        "contest_name": contest_name,
        "has_data": True,
        "attempted": len(per_problem),
        "solved": sum(1 for c in per_problem.values() if c["solved"]),
        "total_submissions": total,
        "verdict_breakdown": verdict_breakdown,
        "first_submission": stamps[0].isoformat(),
        "last_submission": stamps[-1].isoformat(),
        "time_spent_minutes": time_spent,
        "per_problem": problems,
        "unsolved": unsolved,
        "weak_topics": weak_topics,
        "practice_next_week": {
            "topics": topics[:3],
            "problems": unsolved,
        },
    }


def postmortem(db: Session, user_id: int, contest_id: int,
               contest_name: str | None = None) -> dict:
    """Post-mortem for one contest from the user's own synced submissions."""
    rows = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id,
                Problem.contest_id == contest_id)
        .all()
    )
    dicts = [{
        "verdict": s.verdict,
        "passed_test_count": s.passed_test_count,
        "problem": {"contest_id": p.contest_id, "index": p.index,
                    "name": p.name, "rating": p.rating, "tags": p.tags or []},
        "submitted_at": s.submitted_at,
    } for s, p in rows]
    return _compute_postmortem(dicts, contest_id, contest_name)


def _compute_postmortem_list(rows: list[dict],
                             names: dict[int, str] | None = None) -> list[dict]:
    """Pure grouping over row dicts (same shape as _compute_postmortem):
    one entry per contest with >= 1 submission, most recently active
    first. Shared by the real endpoint (DB rows) and the demo seed."""
    by_contest: dict[int, dict] = {}
    for r in rows:
        p = r["problem"]
        cell = by_contest.setdefault(p["contest_id"], {
            "attempted": set(), "solved": set(), "submissions": 0,
            "first": None, "last": None})
        cell["attempted"].add((p["contest_id"], p["index"]))
        if r["verdict"] == "OK":
            cell["solved"].add((p["contest_id"], p["index"]))
        cell["submissions"] += 1
        ts = r["submitted_at"]
        if cell["first"] is None or ts < cell["first"]:
            cell["first"] = ts
        if cell["last"] is None or ts > cell["last"]:
            cell["last"] = ts
    names = names or {}
    out = [{
        "contest_id": cid,
        "contest_name": names.get(cid),
        "attempted": len(cell["attempted"]),
        "solved": len(cell["solved"]),
        "submissions": cell["submissions"],
        "first_activity": cell["first"].isoformat(),
        "last_activity": cell["last"].isoformat(),
    } for cid, cell in by_contest.items()]
    out.sort(key=lambda r: r["last_activity"], reverse=True)
    return out


def postmortem_list(db: Session, user_id: int,
                    names: dict[int, str] | None = None) -> list[dict]:
    """Contests with >= 1 submission, most recently active first."""
    rows = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id)
        .all()
    )
    dicts = [{
        "verdict": s.verdict,
        "passed_test_count": s.passed_test_count,
        "problem": {"contest_id": p.contest_id, "index": p.index,
                    "name": p.name, "rating": p.rating, "tags": p.tags or []},
        "submitted_at": s.submitted_at,
    } for s, p in rows]
    return _compute_postmortem_list(dicts, names)


# ---------------------------------------------------------------------------
# Phase 2 — Analytics, Calendar, Weekly Report, Problem Detail, Settings
# ---------------------------------------------------------------------------
# Phase 2 — Analytics, Calendar, Weekly Report, Problem Detail, Settings
# ---------------------------------------------------------------------------

MILESTONE_THRESHOLDS = [10, 25, 50, 100, 200]

# Difficulty buckets for the distribution chart (blueprint §9, High).
DIFFICULTY_BUCKETS = [
    # Batch 16, L20: sub-800 rated problems used to fall through to
    # "unrated". They have a rating — they get their own bucket.
    {"id": "<800", "min": 0, "max": 799},
    {"id": "800-1199", "min": 800, "max": 1199},
    {"id": "1200-1599", "min": 1200, "max": 1599},
    {"id": "1600-1999", "min": 1600, "max": 1999},
    {"id": "2000+", "min": 2000, "max": None},
]


def longest_streak(db: Session, user_id: int) -> int:
    """Longest run of consecutive days with >= 1 accepted submission."""
    days = {
        to_local_date(r[0])
        for r in db.query(Submission.submitted_at)
        .filter(Submission.user_id == user_id, Submission.verdict == "OK")
        .all()
    }
    if not days:
        return 0
    best = run = 1
    prev = min(days)
    for d in sorted(days)[1:]:
        run = run + 1 if (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return best


def difficulty_buckets(db: Session, user_id: int) -> list[dict]:
    """Solved vs attempted UNIQUE problems per rating bucket. Unrated
    problems get their own bucket so nothing is silently dropped."""
    rows = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id)
        .all()
    )
    per: dict[str, dict] = {
        b["id"]: {"attempted": set(), "solved": set()} for b in DIFFICULTY_BUCKETS
    }
    per["unrated"] = {"attempted": set(), "solved": set()}
    for sub, prob in rows:
        if prob.rating is None:
            bucket = "unrated"
        else:
            bucket = next(
                (b["id"] for b in DIFFICULTY_BUCKETS
                 if prob.rating >= b["min"] and (b["max"] is None or prob.rating <= b["max"])),
                "unrated",
            )
        per[bucket]["attempted"].add(prob.id)
        if sub.verdict == "OK":
            per[bucket]["solved"].add(prob.id)
    out = []
    for b in DIFFICULTY_BUCKETS:
        attempted = len(per[b["id"]]["attempted"])
        solved = len(per[b["id"]]["solved"])
        out.append({
            "bucket": b["id"], "attempted": attempted, "solved": solved,
            "acceptance": round(solved / attempted, 2) if attempted else 0.0,
        })
    attempted = len(per["unrated"]["attempted"])
    solved = len(per["unrated"]["solved"])
    out.append({
        "bucket": "unrated", "attempted": attempted, "solved": solved,
        "acceptance": round(solved / attempted, 2) if attempted else 0.0,
    })
    return out


def contest_analysis(db: Session, user_id: int) -> list[dict]:
    """One row per rated contest, newest first. Rating change comes from
    the stored old_rating; when it is NULL (pre-Phase-2 rows) the delta is
    chained from the previous contest's rating, and the first contest
    shows no delta rather than a made-up one. 'Solved that day' counts
    shows no delta rather than a made-up one. 'Solved that day' counts
    UNIQUE problems accepted on the contest's calendar day — including
    practice submissions that day, not just contest problems — labelled
    as such, never presented as 'solved in the contest' (we don't store
    contest windows). Weak tags that day are tags attempted that day
    with acceptance below 50% (min 2 attempts)."""
    hist = (
        db.query(RatingHistory)
        .filter(RatingHistory.user_id == user_id)
        .order_by(RatingHistory.rated_at.asc())
        .all()
    )
    subs = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id)
        .all()
    )
    by_day: dict = defaultdict(lambda: {"solved": set(), "attempted": set(),
                                        "tags": defaultdict(lambda: [0, 0])})
    for sub, prob in subs:
        day = to_local_date(sub.submitted_at)
        cell = by_day[day]
        cell["attempted"].add(prob.id)
        if sub.verdict == "OK":
            cell["solved"].add(prob.id)
        for tag in prob.tags or []:
            t = cell["tags"][tag]
            t[1] += 1
            if sub.verdict == "OK":
                t[0] += 1
    out = []
    prev_rating = None
    for row in hist:
        old = row.old_rating if row.old_rating is not None else prev_rating
        delta = row.rating - old if old is not None else None
        day = by_day.get(to_local_date(row.rated_at), {"solved": set(), "attempted": set(),
                                               "tags": {}})
        weak_tags = [
            tag for tag, (s, a) in day["tags"].items()
            if a >= 2 and s / a < 0.5
        ]
        out.append({
            "contest_id": row.contest_id,
            "contest_name": row.contest_name,
            "date": to_local_date(row.rated_at).isoformat(),
            "old_rating": old,
            "new_rating": row.rating,
            "delta": delta,
            "solved_that_day": len(day["solved"]),
            "attempted_that_day": len(day["attempted"]),
            "weak_tags_that_day": sorted(weak_tags),
        })
        prev_rating = row.rating
    out.reverse()
    return out


def analytics(db: Session, user_id: int) -> dict:
    """Everything the Analytics page needs in one call."""
    hist = (
        db.query(RatingHistory)
        .filter(RatingHistory.user_id == user_id)
        .order_by(RatingHistory.rated_at.asc())
        .all()
    )
    peak = max((r.rating for r in hist), default=None)
    solved = len(solved_problem_ids(db, user_id))
    milestones = [
        {"threshold": th, "unlocked": solved >= th, "solved": solved}
        for th in MILESTONE_THRESHOLDS
    ]
    return {
        "peak_rating": peak,
        "current_rating": db.get(User, user_id).current_rating,
        "streak": current_streak(db, user_id),
        "longest_streak": longest_streak(db, user_id),
        "solved": solved,
        "buckets": difficulty_buckets(db, user_id),
        "tag_strengths": tag_stats(db, user_id),
        "milestones": milestones,
        "contests": contest_analysis(db, user_id),
    }


def _week_monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def calendar_month(db: Session, user_id: int, year: int, month: int) -> dict:
    """Daily solved/attempted for one calendar month, from daily_stats
    (rebuilt after every sync)."""
    from calendar import monthrange

    first = date(year, month, 1)
    last = date(year, month, monthrange(year, month)[1])
    rows = (
        db.query(DailyStat)
        .filter(DailyStat.user_id == user_id,
                DailyStat.day >= first, DailyStat.day <= last)
        .all()
    )
    days = [{"date": r.day.isoformat(), "solved": r.solved,
             "attempted": r.attempted} for r in rows]
    return {"year": year, "month": month, "days": days}


def day_submissions(db: Session, user_id: int, day: date) -> list[dict]:
    """All submissions on one calendar day, newest first."""
    start, end = local_day_window(day)
    rows = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id,
                Submission.submitted_at >= start, Submission.submitted_at < end)
        .order_by(Submission.submitted_at.desc())
        .all()
    )
    return [{
        "problem": {"contest_id": p.contest_id, "index": p.index, "name": p.name,
                    "rating": p.rating, "tags": p.tags or []},
        "verdict": s.verdict,
        "language": s.language,
        "submitted_at": s.submitted_at.isoformat(),
    } for s, p in rows]


def _week_stats(db: Session, user_id: int, monday: date) -> dict:
    """Solved/attempted UNIQUE problems + per-tag acceptance for one week."""
    start = local_day_window(monday)[0]
    end = local_day_window(monday + timedelta(days=7))[0]
    rows = (
        db.query(Submission, Problem)
        .join(Problem, Submission.problem_id == Problem.id)
        .filter(Submission.user_id == user_id,
                Submission.submitted_at >= start, Submission.submitted_at < end)
        .all()
    )
    attempted: set = set()
    solved: set = set()
    per_tag: dict[str, list] = defaultdict(lambda: [0, 0])  # [solved_unique, attempted_unique]
    tag_attempted: dict[str, set] = defaultdict(set)
    tag_solved: dict[str, set] = defaultdict(set)
    for sub, prob in rows:
        attempted.add(prob.id)
        if sub.verdict == "OK":
            solved.add(prob.id)
        for tag in prob.tags or []:
            tag_attempted[tag].add(prob.id)
            if sub.verdict == "OK":
                tag_solved[tag].add(prob.id)
    for tag in tag_attempted:
        per_tag[tag] = [len(tag_solved[tag]), len(tag_attempted[tag])]
    tag_acc = {
        tag: {"solved": s, "attempted": a,
              "acceptance": round(s / a, 2) if a else 0.0}
        for tag, (s, a) in per_tag.items()
    }
    return {
        "week_start": monday.isoformat(),
        "solved": len(solved),
        "attempted": len(attempted),
        "acceptance": round(len(solved) / len(attempted), 2) if attempted else 0.0,
        "tag_acceptance": tag_acc,
    }


def weekly_report(db: Session, user_id: int) -> dict:
    """Current week's report, computed live from submissions (always fresh),
    plus the previous week for movement and the stored archive."""
    today = today_local()
    monday = _week_monday(today)
    prev_monday = monday - timedelta(days=7)
    current = _week_stats(db, user_id, monday)
    previous = _week_stats(db, user_id, prev_monday)
    # Weak-topic movement: acceptance this week vs last week, for tags the
    # weighted model already flags as weak (min sample applies there).
    weak = {t["tag"]: t for t in weak_tags(db, user_id)}
    movement = []
    for tag in sorted(weak):
        cur = current["tag_acceptance"].get(tag)
        prv = previous["tag_acceptance"].get(tag)
        movement.append({
            "tag": tag,
            "this_week": cur["acceptance"] if cur else None,
            "last_week": prv["acceptance"] if prv else None,
            "delta": (round(cur["acceptance"] - prv["acceptance"], 2)
                      if cur and prv else None),
            "weak_score": weak[tag]["weak_score"],
        })
    movement.sort(key=lambda m: (m["delta"] is None, m["delta"] if m["delta"] is not None else 0))
    # Next week's focus: the weakest tags first.
    focus = [t["tag"] for t in sorted(weak.values(), key=lambda t: -t["weak_score"])[:3]]
    top_tags = sorted(
        current["tag_acceptance"].items(),
        key=lambda kv: -kv[1]["attempted"],
    )[:5]
    archive = [
        {"week_start": r.week_start.isoformat(), "solved": r.solved,
         "attempted": r.attempted,
         "acceptance": round(r.solved / r.attempted, 2) if r.attempted else 0.0,
         "tag_acceptance": r.tag_acceptance or {}}
        for r in db.query(WeeklyReport).filter(WeeklyReport.user_id == user_id)
        .order_by(WeeklyReport.week_start.desc()).limit(8).all()
    ]
    return {
        "current": current,
        "previous": previous,
        "weak_movement": movement,
        "focus": focus,
        "top_tags": [{"tag": tag, **vals} for tag, vals in top_tags],
        "archive": archive,
    }


def problem_detail(db: Session, user_id: int, contest_id: int, index: str) -> dict | None:
    """Problem + the user's history on it. Returns None only when the
    problem is not in the catalog at all (the caller may then try the
    public CF problemset as a fallback)."""
    prob = db.query(Problem).filter_by(
        contest_id=contest_id, index=index, platform="codeforces").first()
    if prob is None:
        return None
    subs = (
        db.query(Submission)
        .filter(Submission.user_id == user_id, Submission.problem_id == prob.id)
        .order_by(Submission.submitted_at.desc())
        .all()
    )
    solved = any(s.verdict == "OK" for s in subs)
    rev = db.query(Revision).filter_by(user_id=user_id, problem_id=prob.id).first()
    note = db.query(ProblemNote).filter_by(user_id=user_id, problem_id=prob.id).first()
    pref = db.query(ProblemPreference).filter_by(
        user_id=user_id, problem_id=prob.id).first()
    return {
        "problem": {"contest_id": prob.contest_id, "index": prob.index,
                    "name": prob.name, "rating": prob.rating, "tags": prob.tags or []},
        "attempts": len(subs),
        "wrong_attempts": sum(1 for s in subs if s.verdict != "OK"),
        "solved": solved,
        "first_attempt": subs[-1].submitted_at.isoformat() if subs else None,
        "last_attempt": subs[0].submitted_at.isoformat() if subs else None,
        "submissions": [{
            "verdict": s.verdict, "language": s.language,
            "submitted_at": s.submitted_at.isoformat(),
            "time_consumed": s.time_consumed, "memory_consumed": s.memory_consumed,
            # Batch 2: tests passed before the verdict (None if unknown).
            "passed_test_count": s.passed_test_count,
        } for s in subs],
        "revision": ({
            "id": rev.id, "interval_days": rev.interval_days,
            "due_date": rev.due_date.isoformat(), "last_result": rev.last_result,
        } if rev else None),
        "note": {"body": note.body if note else "",
                 "updated_at": note.updated_at.isoformat() if note else None},
        "preference": pref.state if pref else None,
    }


def save_note(db: Session, user_id: int, contest_id: int, index: str,
              body: str) -> dict | None:
    """Upserts a personal note on a problem. Returns None when the problem
    is not in the catalog."""
    prob = db.query(Problem).filter_by(
        contest_id=contest_id, index=index, platform="codeforces").first()
    if prob is None:
        return None
    note = db.query(ProblemNote).filter_by(user_id=user_id, problem_id=prob.id).first()
    if note is None:
        note = ProblemNote(user_id=user_id, problem_id=prob.id, body=body)
        db.add(note)
    else:
        note.body = body
    db.commit()
    return {"body": note.body, "updated_at": note.updated_at.isoformat()}


def settings_data(db: Session, user: User) -> dict:
    """Settings page payload, including this week's goal progress."""
    account = get_cf_account(db, user.id)
    monday = _week_monday(today_local())
    week = _week_stats(db, user.id, monday)
    return {
        "email": user.email,
        "email_verified": bool(user.email_verified),
        "totp_enabled": bool(user.totp_enabled),
        "has_password": user.password_hash is not None,
        "cf_handle": account.handle if account else None,
        "rank": account.rank if account else None,
        "current_rating": user.current_rating,
        "weekly_goal": user.weekly_goal if user.weekly_goal is not None else 5,
        "public_profile": bool(user.public_profile),
        "solved_this_week": week["solved"],
        "week_start": monday.isoformat(),
    }


def public_profile_stats(db: Session, user: User) -> dict:
    """Public profile payload (batch 5). Only aggregate stats - never
    email, user id, or submission-level data. Callers must check
    user.public_profile first; this function does not check it."""
    account = get_cf_account(db, user.id)
    tags = sorted(tag_stats(db, user.id),
                  key=lambda t: t["solved"], reverse=True)[:5]
    latest = (db.query(SyncJob).filter(SyncJob.user_id == user.id,
                                       SyncJob.last_synced_at.isnot(None))
              .order_by(SyncJob.last_synced_at.desc()).first())
    return {
        "handle": account.handle if account else None,
        "rank": account.rank if account else None,
        "current_rating": user.current_rating,
        "solved": len(solved_problem_ids(db, user.id)),
        # Batch 14, M2: distinct problems, like "solved" above —
        # submission rows would imply a much lower acceptance.
        "attempted": len(attempted_problem_ids(db, user.id)),
        "current_streak": current_streak(db, user.id),
        "top_tags": [{"tag": t["tag"], "solved": t["solved"],
                      "attempted": t["attempted"],
                      "acceptance": t["acceptance"]} for t in tags],
        "last_synced_at": (latest.last_synced_at.isoformat()
                           if latest else None),
    }
