# Batch 9 — tasks

- [ ] Spec written (specs/batch9/spec.md) — this file
- [ ] M1 backend: PasswordIn on totp_setup, password field on TotpEnableIn, verify on both
- [ ] M1 frontend: Settings setup password prompt, client.ts totpSetup/totpEnable signatures
- [ ] L1: ASGI body-size middleware (buffer + replay, 413 over cap incl. chunked)
- [ ] L2: verify_password_dummy on the existing-verified register path
- [ ] L3: generic sync job.error + server-side logging (sync.py logger)
- [ ] L4: 5 tables added to delete_account + clear_auth_cookies
- [ ] L6 backend: CSP (prod-only expansion), Referrer-Policy, COOP, Clear-Site-Data on logout, __Secure- prefix (prod-only)
- [ ] L6 frontend: vercel.json headers (CSP, Referrer-Policy, COOP)
- [ ] L5: confirmed untouched (RLS policies as-is)
- [ ] Tests: new tests/test_batch9.py (M1, L1, L2, L3, L4, L6); update F6 TOTP test
- [ ] Full backend pytest green (148 + new, 0 failed)
- [ ] Frontend build green (npm run build)
- [ ] Review: self-review the diff (no secrets, no scope creep, only batch files)
- [ ] Commit + push (askpass pattern, token never printed)
- [ ] Deploy verified: Render backend live + Vercel frontend live
- [ ] Live verification: health 200, DB-backed probes (login, TOTP setup/enable, logout CSD, headers), probe deleted, users back to 1, alembic 0010
- [ ] Report back to parent agent


## Fixes found by the full-suite run (2026-11-28, before commit)
- Full pytest first run: 162 passed, 6 skipped, 2 failed.
- F8 (`test_f8_security_headers`): the old assertion expected
  Referrer-Policy `no-referrer`; Batch 9 L6 deliberately changed it to
  `strict-origin-when-cross-origin`. Test updated to the new value.
- SSE (`test_stream_live_progress`): the first `_BodySizeLimitMiddleware`
  replayed synthetic `http.request` messages after the buffered body was
  exhausted. Starlette's BaseHTTPMiddleware then raised "Unexpected
  message received" in its StreamingResponse disconnect listener and
  cancelled the generator after the first state event. Root-caused with
  a stash bisect (passes on HEAD, passes with the middleware disabled)
  plus debug prints proving the CancelledError came from the
  BaseHTTPMiddleware task group. Fix: after the buffer is exhausted,
  `replay()` delegates to the original `receive()` (only a real
  `http.disconnect` can arrive after the body). Regression test added:
  `test_l1_body_size_middleware_keeps_sse_stream_alive` in
  `tests/test_batch9.py` (state + progress + done events).
