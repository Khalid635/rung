# Batch 9 — Security re-audit fixes (M1 + L1-L4 + L6; L5 left as documented tradeoff)

## Source
Re-audit report `~/workspace/rung-security-re-audit-2026-11-28.md` (305 lines).
Verdict: NO Critical, NO High — 1 Medium, 6 Low, all NEW, 0 regressions.
Every prior fix (F1-F10, H1-H10, N1-N4, Batch 7 RLS) spot-checked HELD.
Fix every item below EXCEPT L5, which is a documented tradeoff — leave
the RLS policies untouched and say so in the final report.

## M1 (Medium) — TOTP setup/enable require the password
- Backend: `totp_setup` takes `PasswordIn` and verifies the password
  (401 "Wrong password") before issuing a secret; `TotpEnableIn` gains
  a `password` field and `totp_enable` verifies it before the code
  check. Same pattern as `totp_disable` / `totp_regenerate_codes`.
  Google-only users have no password, so they cannot enable 2FA —
  same as disable today; the "set password" follow-up stays open.
- Frontend: Settings 2FA setup asks for the current password first
  (reuse `passwordConfirmLabel` + the regen/disable input pattern);
  the password is held in React state only for the setup -> enable
  flow and cleared after enable / on cancel. `client.ts`:
  `totpSetup(password)`, `totpEnable(code, password)`.
- Update the existing test `test_f6_totp_setup_login_and_backup_codes`
  (test_security.py) to the new API.

## L1 (Low) — Body-size limit enforced on the actually-read body
- Replace the Content-Length-only `@app.middleware("http")`
  `_body_size_limit` with a pure-ASGI middleware that buffers the
  request body (bounded by MAX_BODY_BYTES = 1 MiB), answers 413
  before the app ever runs when the total exceeds the cap — covering
  chunked bodies with no Content-Length — and replays the buffered
  body downstream. A declared Content-Length over the cap still 413s
  early without reading. No endpoint streams request bodies (JSON API
  only), so buffering is safe.
- Test: chunked body > 1 MiB -> 413; chunked small body -> passes;
  declared Content-Length > 1 MiB -> 413 (existing behaviour).

## L2 (Low) — Register timing oracle (residual F7)
- The existing-verified-email path runs `verify_password_dummy`
  (the existing F7 dummy-hash helper) before returning, so both
  paths pay one Argon2 operation. New-email path unchanged (real
  hash + mailer call).
- Test: monkeypatch the dummy helper with a recording wrapper,
  register with an existing verified email, assert it was called
  once and the response stays the neutral 201; assert a new email
  does NOT call it.

## L3 (Low) — sync `job.error` sanitized
- `sync.py`: both failure branches store the generic message
  "Sync failed — please retry" in `job.error`; the full exception
  goes to the server log only (new module logger, `logger.exception`).
  The fixed "No Codeforces handle connected" message is already safe
  and stays.
- Test: monkeypatch `cf.user_status` to raise an Exception carrying
  a SQL-like string; run `run_sync` directly; assert `job.error` is
  exactly the generic message and contains none of the exception
  text; assert `GET /api/v1/sync/status` returns the generic message.

## L4 (Low) — `delete_account` completes the delete list + clears cookies
- Add `PasswordResetToken`, `AiHint`, `HintUsage`,
  `PostmortemAnalysis`, `PostmortemUsage` to the explicit delete
  list (defence in depth — Postgres CASCADE already covers them,
  SQLite does not enforce it). Add `response: Response` and call
  `clear_auth_cookies(response)` before returning.
- Test: user with rows in all five tables; DELETE /auth/account;
  assert 200, zero rows remain in all five tables, user gone,
  Set-Cookie deletions present.

## L5 (Low) — RLS no-context limits: NOT CHANGED
- Documented tradeoff (migration 0010 docstring, 5 no-context
  exceptions). No live exploit found. Policies stay as-is.

## L6 (Low) — Companion headers + `__Secure-` prefix
- Backend `_security_headers`: CSP ->
  "script-src 'self'; object-src 'none'; base-uri 'none';
  frame-ancestors 'none'" in PROD only (dev keeps
  "frame-ancestors 'none'" so /docs + /redoc, which load CDN
  scripts, keep working); Referrer-Policy ->
  "strict-origin-when-cross-origin"; COOP ->
  "same-origin-allow-popups"; Permissions-Policy unchanged
  (already camera/microphone/geolocation).
- Logout + logout-all responses add
  Clear-Site-Data: "cookies", "storage", "cache".
- Cookie names: `__Secure-cp_access` / `__Secure-cp_refresh` /
  `__Secure-cp_csrf` when COOKIE_SECURE (prod); plain names in dev
  (a `__Secure-` cookie without Secure is rejected by browsers, and
  dev is plain HTTP). All references go through the `auth.py`
  constants, so the frontend and existing tests need no changes.
- Frontend `vercel.json`: same CSP expansion, Referrer-Policy ->
  strict-origin-when-cross-origin, add COOP
  same-origin-allow-popups (Permissions-Policy + HSTS + XFO +
  nosniff already there).
- Verify after deploy: landing loads, login flow works (CSP
  script-src 'self' is safe: zero external resources, self-hosted
  fonts, same-origin service worker).

## Tests
- New `backend/tests/test_batch9.py` covering M1, L1, L2, L3, L4, L6.
- Update `test_security.py` F6 TOTP test to the new API.
- Full backend pytest: expect 148 + new tests, 0 failed (6 skipped
  as before). Run in small chunks with bounded waits.

## No migration
No schema change; alembic stays 0010.

## Verify live
- Push -> Render auto-deploys backend + Vercel auto-deploys
  frontend. Health 200. DB-backed probes: insert a probe user
  directly into the live DB as verified, probe login + TOTP
  setup/enable with password + logout Clear-Site-Data + headers on
  both hosts, delete the probe, confirm users back to 1, alembic
  0010.

## Out of scope
- L5 RLS policies. Resend custom-domain fix (blocked — separate
  thread; note: Khalid picked rung.tech 2026-11-28 22:25, claim in
  progress in the parent chat, NOT this batch). Stale docstring
  main.py:1246-1247 + useAuth.tsx comment (not security findings).
