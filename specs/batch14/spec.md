# Batch 14 — Code-review MEDIUM fixes (spec)

**Date:** 2026-11-29 · **Baseline:** main `9524b9e` (Batch 13 + Search Console file)
**Trigger:** Khalid said "shob kaj suru koro" (start all the work), 2026-11-29 07:36.
He asked "Rung er kaj ki shesh?" just before — the answer was no (Medium 8 + Low 38
remain); this batch is the 8 Mediums. Approved by that instruction.
**Source:** `~/workspace/rung-code-review-2026-11-28.md` (review at `d3cb812`).
Verdict then: 0 Critical, 5 High (FIXED in Batch 12, live), **8 Medium**, 38 Low.
This batch = ONLY the 8 Mediums. Do NOT touch the Low 38 (next batch), do NOT redo
the Highs, do NOT touch the custom-domain/email-signup situation, the sw.js
`/compass.svg` precache (Low batch), or any launch decision.

## Decisions

### M1 — Weekly archive counts submissions; live stats count unique problems
- `backend/app/sync.py::_rebuild_daily_weekly` counts one row per *submission*
  (`per_day`/`per_week` attempted/solved, tag cells) while
  `services._week_stats` counts *unique problems*. Same week, two numbers.
- **Fix (rebuild side, not relabel):** the rebuild counts distinct problems,
  like `_week_stats` — per day: `attempted` = distinct problems attempted,
  `solved` = distinct problems with an OK; per week the same; per-tag cells
  become `[unique solved, unique attempted]`. `tag_acceptance` is computed
  from those unique counts, so the archive `acceptance` (computed in
  `weekly_report()` from the stored rows) now agrees with the live cards.
- Update the `DailyStat` column comments in `models.py` (`# accepted
  submissions` / `# all submissions` → distinct-problem wording).
- **No data migration (alembic stays 0010):** stored `daily_stats` /
  `weekly_reports` rows refresh on the user's next sync, which is when the
  rebuild runs. The live user has no stored row for the current/previous
  weeks (no submissions in Nov 2026), so no visible mismatch exists today;
  the probe verification below covers the new logic end to end.
- **Tests:** rebuild with one problem submitted 3x (2x OK, 1x WA) + a second
  problem 1x OK in the same week → `DailyStat` attempted 2 / solved 2,
  `WeeklyReport` attempted 2 / solved 2, tag cells unique-based.

### M2 — Public profile "Attempted" is submission rows, "Solved" is unique
- `services.public_profile_stats`: `solved` = distinct OK problems,
  `attempted` = `Submission` row count (for Khalid: Solved 10, Attempted 16,
  implying 62% vs the true unique 10/11 = 91%). `top_tags` in the same
  payload already uses unique counts.
- **Fix:** `attempted = len(attempted_problem_ids(db, user.id))` (helper
  already exists). No frontend change — `PublicProfile.tsx` renders
  `data.attempted` as-is.
- **Existing test update (required):** `test_public_profile.py:202`
  asserts `attempted == 3` for 3 rows over 2 distinct problems — that
  assertion encodes the old buggy behaviour; update to `== 2` with an
  M2 comment.

### M3 — All dates UTC-naive; the user is Asia/Dhaka (day boundaries up to 6h off)
- **Fix (constant, not a per-user column):** new `backend/app/localtime.py` —
  `LOCAL_TZ = timezone(timedelta(hours=6), "Asia/Dhaka")`. Dhaka has no
  daylight saving, so a fixed +6 offset is exact year-round and needs no
  tzdata on Windows or Render. Helpers: `to_local_date(ts)` (stored naive-UTC
  timestamp → Dhaka date), `today_local()`, `local_day_window(day)` →
  naive-UTC `[start, end)` covering one Dhaka calendar day. New code uses
  `datetime.now(timezone.utc)`, never `utcnow()` (L24 is a Low — do not go
  fix `utcnow` elsewhere).
- **Backend sites converted:** `services.current_streak`, `longest_streak`,
  `heatmap`, `cumulative_solved`, `contest_analysis` day bucketing +
  `rated_at` dates, `_week_stats` (query window via `local_day_window`),
  `day_submissions` (same), `weekly_report` (`today`), `settings_data`
  (week Monday), `sync._rebuild_daily_weekly` (bucket day), `main.py`
  data-export `rating_history` date (line ~1923).
- **Explicitly left alone:** revision due datetimes (instant comparisons,
  not day buckets), 30-day "recent" windows, `charts.tsx` internal UTC keys
  (review verified them correct), `_rating_history` full ISO timestamps,
  Settings export filename date.
- **Frontend:** `Calendar.tsx` — replace `new Date().toISOString().slice(0, 10)`
  (UTC date, wrong 00:00–05:59 Dhaka) with a local-date helper
  (`getFullYear/getMonth/getDate`, padded) at the selected-day init, the
  streak-days cursor loop, and the `todayIso` const. The grid itself is
  already local.
- **Existing test update (required):** `test_mandatory.py` test_10/test_11
  assert the last heatmap/cumulative date equals `datetime.utcnow().date()`.
  Under Dhaka dates that fails deterministically 00:00–06:00 Dhaka every day.
  Update both assertions to `today_local()`.

### M4 — Post-mortem "time spent" is first-to-last submission span, labelled "X min in contest"
- `services._compute_postmortem` computes `time_spent_minutes` as last − first
  submission (includes idle time, can exceed the contest). `Postmortem.tsx`
  labels it "X min in contest", and renders "0 min in contest" when the
  value is null while the value shows "—".
- **Fix (relabel, not recompute):** EN `postmortemTimeSpent: (m) => \`${m} min span\``,
  BN `\`${m} মিনিটের স্প্যান\``; new key `postmortemTimeSpan` —
  EN `'First–last submission span'`, BN `'প্রথম–শেষ সাবমিশন স্প্যান'`.
  `Postmortem.tsx`: label = non-null ? `postmortemTimeSpent(m)` :
  `postmortemTimeSpan`; value = non-null ? `${m}` : `'—'`. Backend value
  unchanged. i18n parity must stay equal (550/550 after the 2 new keys:
  `postmortemTimeSpan` + `predAssumed` below).

### M5 — Google TOTP `pre_token` in `sessionStorage`
- `Auth.tsx` `GoogleCallbackPage` writes `cp_google_pre_token` /
  `cp_google_totp` to `sessionStorage`; the login page reads them back.
  This contradicts the app's own HttpOnly-only token design (`auth.py`
  docstring: the pre-token "does not persist across reloads").
- **Fix (report's first option):** `navigate('/login', { replace: true,
  state: { preToken: res.pre_token } })`; the login page reads
  `useLocation().state?.preToken` once on mount and opens the TOTP step.
  Remove both `sessionStorage` uses. No persistence across reload — that is
  the documented design, not a regression.

### M6 — No per-IP rate limit on register; no rate limit on sync or handle-start
- Register is limited only per-email (resend bucket); mass registration with
  distinct emails burns Argon2 + DB rows + Resend quota. `POST /sync` has no
  cooldown — one user looping syncs starves the single serial worker.
  `/auth/handle/start` has no limit and calls CF per attempt.
- **Fix:** add to `ratelimit.ENDPOINT_LIMITS` — `"auth/register": (10, 3600)`
  keyed by client IP, `"auth/handle/start": (10, 3600)` keyed by user id.
  Register takes `request: Request` and checks the IP bucket FIRST (before
  the DB lookup, like the existing per-email check — no oracle).
  `handle_start` checks its bucket FIRST (before the CF call).
  Sync cooldown: new `sync.sync_cooldown_remaining(db, user_id)` — seconds
  until the user may start another sync, from the latest done/failed job's
  `updated_at` (60 s); `start_sync` raises 429 + `Retry-After` before
  `enqueue_sync` when > 0. The existing pending/running → 409 stays.

### M7 — ML silently assumes rating 1200 for unrated users in the probability
- `ml.py:232` (`fallback_rating`), `ml.py:822` (`predict_for_user`),
  `services.py:269` (`recommend`) all use 1200 for unrated users. Batch 11
  added the `why.assumed` *display* flag, but only the `near_rating` "why"
  sentence uses it — the solvability probability on Practice cards shows no
  disclosure at all.
- **Fix (disclosure route, the report's first option — no model change):**
  `GET /api/v1/ml/predictions` returns `"rating_assumed":
  user.current_rating is None` (demo endpoint: `False`).
  `ProblemCard` (`cards.tsx`) renders a muted note under the "why" sentence
  whenever `why?.assumed`: new key `predAssumed` — EN `'Picks assume a
  starting rating of 1200 — no rated contests yet'`, BN `'পিকগুলো ১২০০ রেটিং
  ধরে সাজানো — এখনো রেটেড কনটেস্ট খেলোনি'`. Training keeps the 1200
  fallback; it is now disclosed wherever the probability is shown.

### M8 — Forgot-password swallows mail failure
- `main.py` `forgot_password` ignores `_issue_reset_token`'s return: when
  Resend is down the user sees "sent" but no email arrives. A plain 503
  would create an enumeration oracle during an outage, so the fix is
  logging + observability, NOT a different status code.
- **Fix:** `forgot_password` captures the return and on `False` calls
  `audit.log("auth.mail_failed", email=..., detail="forgot-password")`;
  same log in `set_password` before its 503 (detail `"set-password"`) and
  in `register`'s 503 path (detail `"verification-code"`). Responses stay
  generic. `/health` gains an **informational-only** `"mail"` field —
  `{"configured": bool(RESEND_API_KEY), "last_failure_at": iso | null}`,
  tracked module-level in `main.py` — it NEVER changes the status code:
  `render.yaml` health-checks `/api/v1/health`, so a mail outage must not
  mark the service unhealthy.

## Tests

- New `backend/tests/test_batch14.py` (same self-contained fixture pattern as
  `test_batch11.py`: throwaway SQLite DB, `ratelimit.reset()` in the fixture).
  Cover: M1 rebuild uniqueness + a 02:00-Dhaka submission bucketed to the
  Dhaka date (M3 boundary); M2 attempted-is-distinct via the endpoint;
  M3 `local_day_window` round-trip + streak/heatmap boundary;
  M6 register 11th-from-one-IP → 429 while another IP still passes,
  handle/start 11th → 429, sync cooldown 429 then allowed after the window;
  M7 `rating_assumed` true for unrated / false for rated;
  M8 `auth.mail_failed` in caplog on a failed send + `/health` carries the
  `mail` field with status still 200.
- Update `test_public_profile.py:202` (M2) and `test_mandatory.py` test_10/11
  (M3) as noted above.
- Full backend pytest must pass. Known flakes to NOT chase:
  `test_10_heatmap_full_history` + `test_11_cumulative_solved` fail only
  00:00–06:00 Dhaka as UTC-vs-local artefacts — after the M3 test update
  they should pass at all hours; if they still fail only in that window,
  note it, do not chase.
- Frontend: `npm test` + `npm run build` green; i18n parity check
  (en.ts == bn.ts key counts) after adding `predAssumed` +
  `postmortemTimeSpan`.

## Out of scope (do not do in this batch)

- The Low 38 (next batch). `sw.js` precaching `/compass.svg`.
- Custom domain / Resend email-signup fix (blocked on Khalid's domain call).
- Any per-user timezone column / migration (M3 uses the constant — see above).
- No migration in this batch: alembic stays 0010.
- No launch decision.

## Live verification (mandatory — DB-backed probes, not health-only)

- Probe users created via register/login, deleted afterwards. Live users must
  return to 2 (`khalidmasud22@gmail.com`, `khalidbinmasud222@gmail.com`),
  alembic 0010.
- M1/M3: probe user + Submission rows inserted directly in Neon (direct host,
  owner creds via the laptop `.env.production`; RLS context via
  `set_config('app.current_user_id', ...)` as in Batch 11) incl. one problem
  3x and one submission at 02:00 Dhaka (20:00 UTC prev day); run the rebuild
  (laptop Python against the live DB, same code path as sync); GET weekly
  report + calendar month and assert unique counts + Dhaka-day bucketing.
- M2: same probe user, public profile opted in + `CfAccount` row inserted
  directly; GET `/u/<handle>` → attempted == distinct problems.
- M6: register 11x from one IP → 11th 429 (delete the 10 probe users after);
  handle/start 11x → 429 (limit checked before the CF call);
  sync cooldown — probe user + `CfAccount` row + done `SyncJob` with
  `updated_at = now` → POST `/sync` → 429; backdate the job 61 s → 202.
- M7: unrated probe user (+ `CfAccount` row) → GET `/ml/predictions` →
  `rating_assumed: true` and recs carry `why.assumed`.
- M8: GET `/health` (note `mail.last_failure_at` null) → POST forgot-password
  for an existing probe user (mail fails on the Resend test domain) →
  GET `/health` again → `last_failure_at` set, status still 200.
- M4/M5 are frontend-only: verify from the deployed bundle (served JS must
  contain the new strings; `cp_google_pre_token` must be ABSENT from the
  new bundle). Full E2E for M5 needs a Google TOTP account — note as a
  limitation, do not attempt with Khalid's account.
- If a deploy reports Live but probes show old behaviour, do a
  "Clear build cache & deploy" redeploy (Batches 9 and 11 pattern).
