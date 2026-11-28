# Batch 10 — Login persistence fix (refresh-token grace window + refresh retry)

## Source / bug
Khalid reports (2026-11-28 23:08): login works, but he has to log in
again and again. Verified in code by the parent: the mechanism is sound
on paper (7-day `__Secure-cp_refresh` cookie, Path=/api/v1/auth,
SameSite=none, Secure; single-flight `tryRefresh` in
frontend/src/api/client.ts; boot is `api.me()` only). The weak spot is
`backend/app/auth.py` `refresh_tokens()`: rotation is one atomic
`UPDATE ... WHERE revoked_at IS NULL`, and presenting an already-rotated
(revoked, unexpired) token is treated as theft ->
`revoke_all_refresh_tokens(user)` -> whole family dies -> login page.
Zero grace. Two benign events kill the session:

1. Two tabs (or two devices) refreshing at the same time with the same
   token — the loser hits the reuse path and the family is revoked.
2. Reload during Render's ~50s cold start: the refresh POST rotates the
   token server-side, but the response (with the new cookies) is lost
   when the page reloads, so the next boot presents the old token ->
   reuse -> family revoked -> login page.

The single-flight guard is per-tab in-memory, so it cannot stop either
case. A third suspect — Chrome's "clear cookies on exit" setting — is on
Khalid's side and cannot be fixed in code; note it in the final report
as the remaining check if complaints continue after this fix.

## Backend — grace window (the core fix)
- In `refresh_tokens()`: when the atomic UPDATE hits 0 rows, re-fetch
  the row. If `revoked_at` is within `REFRESH_GRACE_SECONDS = 60` of
  now and the token is still unexpired, treat the presentation as a
  benign race, NOT theft: mint a fresh token pair (`issue_tokens`) and
  return it. Only when the token was revoked MORE than 60s ago (still
  unexpired) treat it as theft and revoke the whole family as today.
- Document the tradeoff in a code comment and in the final report: a
  stolen token is usable for at most 60s after a legitimate rotation;
  after the window, reuse still revokes the family.
- Guard (found by test_b): the grace applies only while the rotation's
  replacement token is still live. Without this, a token revoked by a
  family revoke (theft response) would also fall in the window and the
  grace would resurrect the revoked family. After a family revoke
  there is no live token, so a replay stays dead.
- Audit log: grace presentations log `auth.refresh_grace`; theft still
  logs `auth.refresh_reused`.
- No schema change — `revoked_at` already exists. NO migration
  (alembic stays 0010; verify that after deploy).

## Frontend — retry (client.ts `tryRefresh`)
- Retry the refresh once on failure — network error OR non-ok response
  — after a short delay (~1.5s), to cover the Render wake-up case.
  Keep the single-flight behavior.
- On a 403 `csrf_check_failed`, force-refetch the CSRF token
  (`ensureCsrf(true)`) and retry once, matching the retry the
  `request()` wrapper already does for regular requests.
- CSRF check (verified): the global `_csrf_protect` middleware in
  `main.py` covers every POST/PUT/PATCH/DELETE under `/api/v1`,
  including POST `/auth/refresh` — the refresh POST already carries
  `X-CSRF-Token`; the retry path stays consistent with it.

## Tests (tests/test_batch10.py)
- (a) Rotate, then present the old token within the grace window ->
  200 with fresh tokens.
- (b) Present the old token after the window (backdate `revoked_at`)
  -> 401 AND the family revoked (a fresh token from the same family
  then fails).
- (c) Two sequential refreshes with the same token inside the window
  -> both succeed.
- (d) Expired rotated token -> 401 WITHOUT family revoke (a sibling
  fresh token still works).
- (e) Frontend: `npm run build` passes.
- Full backend pytest must stay green (was 165 passed, 6 skipped,
  0 failed after Batch 9).

## Deploy + live verification
- Render auto-deploys on push. LESSON FROM BATCH 9: the first deploy
  can serve stale pre-batch code for ~20 min — verify the live code
  actually serves the new behavior after deploy; if it looks stale,
  trigger a fresh deploy with a follow-up push.
- DB-backed probes (Batch 6/8/9 pattern): insert a verified probe user
  into the live DB, log in, exercise refresh + the grace path live,
  delete the probe user, confirm live users back to 1 and alembic
  0010. Health-only checks are NOT enough. Probe-insert note: raw-SQL
  inserts must set `platform='codeforces'` (NOT NULL, Python-side-only
  default).

## Guardrails
- Commit ONLY batch files. Pre-existing dirty items
  (specs/batch4/tasks.md, specs/batch5/tasks.md and the untracked
  .github/, frontend/.claude/, .codex/, .gemini/, .github/,
  .reticle.json, .reticle/, AGENTS.md, CLAUDE.md, RETICLE.md,
  src/reticle-dev.ts) stay UNCOMMITTED.
- Push via the askpass pattern; never print the token. Line endings:
  repo blobs are mixed LF/CRLF — normalize each edited file to match
  its blob (auth.py, client.ts, test_batch9.py are LF).
- Backend security is automatic: rate limits, validation, headers, no
  secrets, no enumeration oracle.
