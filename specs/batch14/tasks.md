# Batch 14 — tasks

**Baseline:** main `9524b9e` · **Alembic:** stays 0010 (no migration) · **Scope:** the 8 Mediums only

## Spec + setup
- [x] Read the code-review report (M1–M8 with file:line evidence)
- [x] Read the code behind each Medium (sync.py, services.py, ml.py, main.py, ratelimit.py, Auth.tsx, Calendar.tsx, Postmortem.tsx, Practice.tsx, cards.tsx, i18n)
- [x] Write `specs/batch14/spec.md` (this file's sibling) + `specs/batch14/tasks.md`
- [ ] Verify laptop repo is at `9524b9e` with only the known pre-existing uncommitted items

## M1 — weekly archive counts unique problems
- [ ] `sync.py::_rebuild_daily_weekly`: per-day/per-week/tag counts use distinct problem ids
- [ ] `models.py`: update `DailyStat` column comments to distinct-problem wording
- [ ] Tests: rebuild uniqueness (1 problem 3x → attempted 1 / solved 1; tags unique)

## M2 — public profile attempted is distinct problems
- [ ] `services.public_profile_stats`: `attempted = len(attempted_problem_ids(...))`
- [ ] Update `test_public_profile.py:202` (`attempted == 3` → `== 2`, M2 comment)

## M3 — Asia/Dhaka day boundaries
- [ ] New `backend/app/localtime.py`: `LOCAL_TZ` (+6 fixed), `to_local_date`, `today_local`, `local_day_window`
- [ ] `services.py`: current_streak, longest_streak, heatmap, cumulative_solved, contest_analysis day bucketing + rated_at dates, _week_stats, day_submissions, weekly_report, settings_data
- [ ] `sync.py`: rebuild bucket day via `to_local_date`
- [ ] `main.py`: data-export rating_history date via `to_local_date`
- [ ] `Calendar.tsx`: local-date helper replaces `toISOString().slice(0, 10)` (3 sites)
- [ ] Update `test_mandatory.py` test_10/test_11 last-date assertions to `today_local()`
- [ ] Tests: 02:00 Dhaka submission → Dhaka date; `local_day_window` round-trip

## M4 — post-mortem time-span relabel
- [ ] `en.ts` / `bn.ts`: `postmortemTimeSpent` → span wording; new `postmortemTimeSpan` key
- [ ] `Postmortem.tsx`: null → span label + value '—' (never "0 min ...")
- [ ] i18n parity check (550/550)

## M5 — Google TOTP pre_token via router state
- [ ] `Auth.tsx` `GoogleCallbackPage`: `navigate('/login', { state: { preToken } })`; drop `sessionStorage` writes
- [ ] `Auth.tsx` login page: read `useLocation().state?.preToken` on mount; drop `sessionStorage` reads
- [ ] Verify no `cp_google_pre_token` / `cp_google_totp` string remains in `Auth.tsx`

## M6 — rate limits: register per-IP, sync cooldown, handle-start
- [ ] `ratelimit.ENDPOINT_LIMITS`: `"auth/register": (10, 3600)`, `"auth/handle/start": (10, 3600)`
- [ ] `main.py register`: `request: Request`, IP-bucket check first
- [ ] `main.py handle_start`: per-user bucket check first (before CF call)
- [ ] `sync.py sync_cooldown_remaining(db, user_id)` (60 s from latest done/failed job `updated_at`); `start_sync` raises 429 + Retry-After
- [ ] Tests: register 11th-from-one-IP → 429; handle/start 11th → 429; cooldown 429 then allowed

## M7 — disclose the assumed 1200 in the probability
- [ ] `main.py ml_predictions`: response += `"rating_assumed": user.current_rating is None`; demo endpoint += `False`
- [ ] `cards.tsx ProblemCard`: render `t.predAssumed` note whenever `why?.assumed`
- [ ] `en.ts` / `bn.ts`: new `predAssumed` key
- [ ] Tests: `rating_assumed` true (unrated) / false (rated)

## M8 — log mail failures; surface mail health
- [ ] `main.py forgot_password`: capture `_issue_reset_token` return; on False `audit.log("auth.mail_failed", detail="forgot-password")` (response stays generic)
- [ ] `main.py set_password`: log `detail="set-password"` before its 503
- [ ] `main.py register`: log `detail="verification-code"` in its 503 path
- [ ] `main.py /health`: informational-only `"mail": {"configured", "last_failure_at"}` (module-level tracker); NEVER changes the status code
- [ ] Tests: `auth.mail_failed` in caplog on failed send; `/health` carries `mail` with status 200

## Tests + review
- [ ] New `backend/tests/test_batch14.py` (all 8 Mediums, fixture pattern from test_batch11.py)
- [ ] Full backend pytest green (note the known 00:00–06:00 Dhaka flakes if they appear)
- [ ] Frontend `npm test` + `npm run build` green
- [ ] Self-review the diff (only batch14 files + the two noted test updates; no Low fixes smuggled in)

## Commit + deploy + live verify
- [ ] Commit `Batch 14: code-review Medium fixes (M1-M8)` (batch files only) + push via askpass pattern
- [ ] Wait for Render deploy Live; clear-cache redeploy if probes show stale code
- [ ] Live probes (see spec): M1/M3 rebuild + calendar, M2 public profile, M6 register/handle/sync limits, M7 rating_assumed, M8 mail health flip; M4/M5 bundle-string checks
- [ ] Delete all probe users + probe rows; confirm live users back to 2, alembic 0010
- [ ] Report back: commit, deploy id, test counts, per-fix live probe results
