# Batch 11 — Rung analytics truth fixes (2026-11-28)

Khalid asked for a full comparison of the live Rung app against his
Codeforces profile and approved fixing every mismatch. A browser
walkthrough (23:15-23:20) reported 9 mismatches. Each was traced to
code + live data before fixing anything.

## Ground truth (CF API + live Neon DB, user 5, read-only)

16 submissions, 10 OK, 10 distinct solved, 11 attempted. Solved
ratings: 800x7, 1000, 1100, 1900 -> avg 960.0, max 1900. Verdicts:
OK 10, WRONG_ANSWER 4, COMPILATION_ERROR 1, RUNTIME_ERROR 1 (no
TIME_LIMIT_EXCEEDED). Per-tag solved/attempted: greedy 5/5, math 4/4,
graphs 1/2, strings 2/2, implementation 2/2, brute force 2/2, shortest
paths 0/1, *special 1/1, dsu 1/1, trees 1/1, data structures 1/1.
Buckets: 800-1199 9/9, 1600-1999 1/2. Weekly archive: 2026-10-26
2/2, 2026-07-20 4/8, 2026-03-23 3/5, 2025-11-24 1/1. Rating history:
0 rows (unrated). settings_data returns cleanly for user 5.

## Verdicts: 5 real bugs, 4 walkthrough misreads

REAL (fixed here):
- F1 TopicRadar drops tags. `charts.tsx:162` sorts by attempted desc
  and slices the top 8 -> dsu/trees/data structures (attempted=1)
  never render. The backend `tag_stats` is correct (11 tags).
- F2 Weekly archive shows NaN%. `services.weekly_report()` archive
  rows carry no `acceptance` field, but `WeeklyReport.tsx:223`
  renders `Math.round(w.acceptance * 100)`. The demo payload DOES
  include acceptance -- the frontend was written against the demo
  shape; the real endpoint never added it.
- F3 Settings looks blank while loading. `settings_data` is healthy
  (proven live); the page shows two bare skeletons with no feedback
  while the query is pending. The walkthrough ran 23:15-23:20 while
  the pre-Batch-10 refresh bug was live (Batch 10 landed 23:28 and
  fixed the refresh path). Fix: ColdStartBanner feedback in the
  pending state, same 1.5s pattern as the Dashboard.
- F4 "Near your rating of 1200" for an unrated user.
  `services.recommend()` line 269 silently uses 1200 when
  `user.current_rating` is None and bakes it into the `why` payload;
  the frontend renders it as his rating. Fix: `why.assumed = True`
  on fallback + an "assumed starting rating" sentence.
- F5 "Score 77" vs "~81% chance" confusion. ProblemCard and the
  Dashboard today-plan show BOTH the recommendation match score
  (`recScore`, "Score 77/100") and the ML solve chance
  (`predSolvable`, "~81% chance you solve this"). `predict_for_user`
  loads the saved artifact and never retrains per call, so the two
  numbers are different metrics, not a drift. Fix: relabel the match
  score ("Match 77/100") so it cannot be read as a chance.
- F6 Analytics contest list truncated at 8 (`Analytics.tsx:467`
  `.slice(0, 8)`; the demo has 14 contests). Show all.

MISREADS (no app bug; locked in by regression tests, not by UI churn):
- M1 "Total solved 8" / M2 "Avg rating solved 1071": no code path
  and no data source produces 8 or 1071. Every solved-count path
  (dashboard stats, analytics.solved, milestones, buckets, heatmap,
  cumulative) computes 10; avg solved rating is 960.0. Demo data
  gives 138 solved / avg 1076.8 -- also neither number.
- M3 "TIME_LIMIT_EXCEEDED 1": live verdicts are OK 10 / WA 4 / CE 1
  / RE 1; `_compute_failure_patterns` counts verdicts raw, no
  mapping. (Demo seed DOES contain TLE -- 45 of them.)
- M6/M7 non-determinism + "Weak topics greedy 50%": the Analytics
  page renders the same sections deterministically; the only
  data-dependent lines are the weak-tags line (real user has NO weak
  tag; demo has dp) and the contest cards (real user has 0 rating
  history; demo has 14). The user's own screenshot was pixel-proven
  to show a 0% shortest-paths bar (no bar pixels), not ~100%.
  Greedy acceptance is 1.0 everywhere (live tag_stats + DB).

## Files changed

- backend/app/services.py -- F2 archive `acceptance`; F4 `why.assumed`.
- frontend/src/lib/topicBars.ts (new) + topicBars.test.ts (new) -- F1.
- frontend/src/components/charts.tsx -- F1 (use selectTopicBars,
  dynamic bar height).
- frontend/src/pages/Analytics.tsx -- F6 (drop the .slice(0, 8)).
- frontend/src/pages/Settings.tsx -- F3 (ColdStartBanner while pending).
- frontend/src/i18n/dict.ts, en.ts, bn.ts, index.tsx -- F4 assumed
  sentence; F5 recScore -> "Match".
- frontend/package.json -- test script runs both lib test files.
- backend/tests/test_batch11.py (new) -- F2, F4, F7 regression locks.
- specs/batch11/spec.md, tasks.md -- this batch.

NOT touched (Batch 10 files): backend/app/auth.py,
backend/tests/test_batch6.py, backend/tests/test_security.py,
frontend/src/api/client.ts, specs/batch10/, backend/tests/test_batch10.py.

## Verification

- Backend: `pytest tests/test_batch11.py` green, then full suite.
- Frontend: `npm test` (score + topicBars) green, `npm run build` green.
- Live (after push/deploy): DB-backed probes as a throwaway probe
  user (created, exercised, deleted; live users stay at baseline 2):
  weekly-report archive rows carry `acceptance`; recommendations for
  an unrated probe carry `why.assumed`; frontend bundle contains the
  new "Match" / "assumed starting rating" strings and the new build id.
  Stale-deploy lesson: verify the live code serves the new behavior,
  not just deploy status.
