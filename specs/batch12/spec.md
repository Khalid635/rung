# Batch 12 — Fix the 5 HIGH findings from the full code review (2026-11-29)

Source: `~/workspace/rung-code-review-2026-11-28.md` (reviewed at
commit d3cb812, Batch 11). Verdict: 0 Critical, 5 High, 8 Medium,
38 Low. Khalid approved fixing the 5 Highs (2026-11-29 00:18).
Mediums/Lows are NOT in scope here.

## H1 — Sync worker loop dies silently on any error (sync.py:365-380)

`worker_loop` has no try/except around the loop body. One error in
`_claim_next_job` or `_run_job_sync` ends the asyncio task; `lifespan`
never checks, so syncs enqueue forever and never run, with nothing in
logs or health saying why. `recover_stale_jobs` runs only at startup
and before enqueue, never inside the loop.

Fix:
- Wrap each loop iteration in try/except: log the exception loudly
  (`logger.exception`), sleep WORKER_POLL_S, continue. Never let the
  loop exit on an error (except CancelledError, for shutdown).
- Call `recover_stale_jobs` once per iteration (own session, own
  try/except) so a job stuck `running` after a worker-thread death is
  resumed without waiting for the next enqueue.
- Add a supervisor: `supervise_worker()` runs `worker_loop()` and
  restarts it (with a backoff sleep + critical log) if it ever returns
  or raises. `lifespan` creates the supervisor task instead of the
  bare worker task, and cancels it on shutdown.

## H2 — AI hint / post-mortem calls block the event loop up to 30 s (hints.py:120, postmortem_ai.py:147, main.py:1559, 1675)

`_call_gemini` uses a synchronous `httpx.Client`, called from async
endpoints. HINT_HTTP_TIMEOUT_S is 30 s. Render is a single uvicorn
worker, so one hint stalls every request (incl. token refresh and
the sync SSE stream) for up to 30 s.

Fix:
- `hints._call_gemini` -> `async def` with `httpx.AsyncClient`;
  `unlock_hint` -> `async def`, awaited in `post_hint`.
- `postmortem_ai._call_gemini` -> `async def` with `httpx.AsyncClient`;
  `generate_analysis` -> `async def`, awaited in
  `post_postmortem_analysis`.
- `google_oauth.py` and `mailer.py` also use sync httpx but run from
  sync endpoints in the threadpool — leave them alone.
- Existing test mocks (`test_hints.py`, `test_postmortem.py`) patch
  `_call_gemini` with sync fakes — update them to async fakes.

## H3 — Google-only users can never manage 2FA or delete their account (auth.py:90-94, main.py:841-917, 1751-1787)

`verify_password` returns False when `password_hash` is None, and
every TOTP setup/enable/disable/regenerate endpoint plus
`delete_account` requires the current password. There is no
set-password endpoint; Settings dead-ends.

Fix (reuse the existing forgot-password/reset-token machinery):
- New authenticated endpoint `POST /api/v1/auth/set-password`:
  400 when the user already has a password; otherwise rate-limited
  with the forgot-password bucket (`check_forgot_allowed` /
  `record_forgot`) and issues a reset-style token via
  `_issue_reset_token` with a distinct "set a password" email
  (`mailer.send_set_password`). Returns a generic ok message.
- `mailer.send_set_password(email, url)`: same shape as
  `send_password_reset` but "set a password" copy.
- `_issue_reset_token(db, user, send_fn=...)`: optional sender so
  the forgot flow stays byte-identical.
- The existing `reset-password` endpoint already sets
  `password_hash` for any user (incl. Google-only) and revokes all
  refresh tokens — no change needed there. After setting a password
  the user signs in again with it (same as a forgot-password reset).
- Add `has_password: bool` to `/auth/me` and to
  `services.settings_data` (Settings already loads settings_data).
- Frontend Settings: when `!has_password`, show a "Set a password"
  section in the Security card (button calls `api.setPassword()`,
  shows a "check your inbox" state) and, in the Delete-account card,
  the same prompt instead of the password field. Do NOT weaken the
  Batch 9 rule: TOTP setup/enable still needs a password once one
  exists.

## H4 — Per-account login lockout enables lockout DoS (ratelimit.py)

5 failed logins in 15 min locks the ACCOUNT for 15 min; anyone
knowing an email can lock it. The per-IP limit (20) does not stop
it because the lockout is per-account, not per-IP.

Fix:
- Replace the per-account bucket with per-(email, IP) pair buckets:
  5 failures in 15 min from one (email, IP) pair locks THAT pair
  for 15 min (429 + Retry-After). The victim can still log in from
  their own IP.
- Keep the per-IP bucket (20 failures / 15 min across accounts)
  unchanged — it still stops credential stuffing from one source.
- Log lockout events (`auth.login_locked` with ip + email) so a
  targeted lockout is visible in the audit log.
- `record_login_success(email)` clears all pair buckets for the
  email. Same numbers (5 / 900 s / 900 s / 20) — only the scoping
  changes. No CAPTCHA (none wired).
- Update the login docstring (it says "5 failures lock the account").

## H5 — Health always 200; migration failures swallowed (main.py:399-401, 83-98)

`/api/v1/health` returns ok with no DB check. `_run_migrations`
catches all exceptions and only prints them, so a deploy whose
migration failed stays "Live" and serves 500s while health passes
(the 2026-11-27 auth outage pattern).

Fix:
- `_run_migrations()`: on exception, log loudly and RE-RAISE so
  startup fails and the deploy fails visibly instead of serving
  broken code. (Tests do not run lifespan — TestClient without a
  context manager — so this does not break the suite.)
- `/health`: ping the DB (`SELECT 1` on a fresh session) and, when
  the `alembic_version` table exists, compare its version to the
  migration head (resolved lazily via ScriptDirectory, cached; if
  the head cannot be resolved, skip the version check but still do
  the DB ping). DB failure or version mismatch -> 503
  `{"status": "error", "detail": ...}`. Success keeps the existing
  200 shape `{"status": "ok", "service": "rung", "demo": true}`.
- The fix must not break the normal deploy path
  (MIGRATION_DATABASE_URL is set on Render).

## Tests (tests/test_batch12.py + updates to existing mocks)

- H1: worker survives an injected exception in the claim step and
  keeps polling; supervisor restarts a worker_loop that raises.
- H2: hint/post-mortem generation uses AsyncClient (assert no sync
  httpx.Client remains in the path; endpoint happy path still 200
  with an async mock).
- H3: Google-only user (password_hash=None, verified) can
  request a set-password link (200, token row created), complete it
  via reset-password, then enable TOTP and delete the account with
  the new password. User with a password -> 400. Unauthenticated
  -> 401.
- H4: 5 failures from IP A lock that pair (429 + Retry-After +
  `auth.login_locked` event); the same account from IP B is still
  allowed; a successful login clears the account's pairs; the
  per-IP cap (20) still enforced. Tested at the ratelimit-module
  level, because `_client_ip` ignores X-Forwarded-For outside prod
  (so HTTP-level two-IP simulation is impossible in tests). The
  existing HTTP tests (test_f2 lockout, test_audit lockout event)
  still cover the same-IP lockout end to end.
- H5: health 200 when the DB is up; 503 when the DB ping fails
  (monkeypatch mainmod.SessionLocal to raise) and when the applied
  migration is stale (alembic_version table at 0001 vs head 0010);
  `_run_migrations` re-raises on failure (monkeypatch alembic
  upgrade to raise).
- Full backend pytest stays green (baseline 179 passed / 6 skipped
  / 0 failed); frontend `npm test` 14/14 + `npm run build` green.

## Deploy + verification

- No migration expected (no schema change). Alembic stays 0010.
- Commit batch files only; push via askpass; Render auto-deploys.
- DB-backed live probes (probe-user pattern); if the deploy reports
  Live but probes show old behavior, do NOT trigger another deploy
  — report to the parent with probe evidence (parent handles the
  dashboard "Clear build cache & deploy" step).
- Live users back to 2, alembic 0010 after cleanup.
