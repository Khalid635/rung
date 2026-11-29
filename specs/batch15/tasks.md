# Batch 15 — tasks

Baseline: main `e167744`. Commit ONLY Batch 15 files (pre-existing
uncommitted items in the laptop tree stay untouched).

## Spec + setup
- [x] Read review report, Batch 14 spec, relevant code (main.py,
      auth.py, ratelimit.py, config.py, Auth.tsx, client.ts, useAuth,
      vercel.json, render.yaml, test_batch14.py).
- [x] Confirm Cloudflare test keys from official docs.
- [x] Write specs/batch15/spec.md + tasks.md (this file).
- [x] Check laptop HEAD is still `e167744` before building. (verified 15:40)

## Backend
- [x] `backend/app/config.py`: add `TURNSTILE_SECRET_KEY`,
      `TURNSTILE_VERIFY_URL`, `TURNSTILE_TIMEOUT_S`.
- [x] New `backend/app/turnstile.py`: `TurnstileUnavailable`,
      `_siteverify(token, secret, remote_ip)` (sync httpx POST),
      `verify_turnstile_token(token, remote_ip)` (D3 off-when-unset,
      False on success:false, raise on httpx errors; audit logs).
- [x] `backend/app/main.py`:
  - [x] Import `turnstile` module + `TURNSTILE_SECRET_KEY`.
  - [x] `_check_turnstile(token, request)` helper (400 / 503 mapping).
  - [x] Add `turnstile_token: str | None = None` (max_length 2048)
        to `RegisterIn`, `LoginIn`, `ForgotPasswordIn`.
  - [x] `register`: rate-limit checks → `_check_turnstile` →
        `record_resend` → DB logic.
  - [x] `login`: `check_login_allowed` → `_check_turnstile` → DB logic.
  - [x] `forgot_password`: add `request: Request`; `check_forgot_allowed`
        → `_check_turnstile` → `record_forgot` → DB logic.
  - [x] `/health`: add `"turnstile": {"configured": bool(...)}`.
  - [x] `lifespan`: loud warning when secret unset.
  - [x] Fix stale CSP comment (Turnstile served by Vercel, not the API).
- [x] `render.yaml`: add `TURNSTILE_SECRET_KEY` (`sync: false`) + header
      comment.

## Frontend
- [x] New `frontend/src/lib/turnstile.ts`: `resolveTurnstileSiteKey(env)`,
      `TURNSTILE_SCRIPT_URL`.
- [x] New `frontend/src/components/TurnstileWidget.tsx`: script load
      (deduped), explicit render, onToken/onError, imperative `reset()`,
      renders nothing without a site key.
- [x] `frontend/src/api/client.ts`: optional `turnstileToken` on
      `register` / `login` / `forgotPassword`.
- [x] `frontend/src/hooks/useAuth.tsx`: pass-through on `login` /
      `register`.
- [x] `frontend/src/pages/Auth.tsx`: widget + token state + disabled
      submit + reset-on-error on `AuthPage` (form step only) and
      `ForgotPasswordPage`.
- [x] `frontend/src/i18n/en.ts` + `bn.ts`: `captchaRequired`,
      `captchaLoadError` (parity check after).
- [x] `frontend/vercel.json`: CSP `script-src` + `frame-src` for
      `https://challenges.cloudflare.com`.
- [x] `frontend/src/lib/turnstile.test.ts` + add to `test` script in
      `package.json`.

## Tests
- [x] New `backend/tests/test_batch15.py` (all cases in spec.md).
- [x] Full backend pytest green (ignore only the known 00:00–06:00
      test_10/test_11 flakes).
- [x] Frontend `npm test` + `npm run build` green; i18n parity equal.

## Dev env (laptop only, gitignored, never committed)
- [x] `backend/.env`: `TURNSTILE_SECRET_KEY=<test secret>`.
- [x] `frontend/.env`: `VITE_TURNSTILE_SITE_KEY=<test sitekey>`.
- [x] Dev smoke: backend + frontend dev servers, widget renders with
      the test key, login with a real dummy token against Cloudflare
      test siteverify → 200.


## Results (2026-11-29 ~16:10, before commit)
- Backend `tests/test_batch15.py`: **14/14 pass** (first run 13/14 — the
  health test caught a real bug: main.py had bound TURNSTILE_SECRET_KEY
  at import time, so monkeypatching config did nothing; fixed with
  `turnstile.is_configured()` read at call time, re-run 14/14).
- Full backend pytest: **221 passed, 6 skipped, 0 failed** (273s).
  The 2 known 00:00-06:00 flakes did not fail (run at ~16:00).
- Frontend `npm test`: **31/31 pass** (5 new Turnstile tests).
  `npm run build` green (tsc + vite; first build failed — the 2 new
  i18n keys also had to be added to the `Dict` type in
  `frontend/src/i18n/dict.ts`; fixed, build green).
- i18n parity: **559/559**, both new keys in EN + BN.
- Dev smoke (real Cloudflare test siteverify, throwaway SQLite DB):
  health `turnstile.configured: true`; register dummy token -> 201;
  login dummy token -> 200; forgot dummy token -> 200. NOTE: the
  "always passes" test secret accepts ANY token value (bogus token
  also returned 201 in the smoke) — that is Cloudflare's test-secret
  behaviour, not a code hole; the invalid-token -> 400 path is proven
  by the mocked unit tests. Smoke DB + server cleaned up after.
- Built bundle contains `challenges.cloudflare.com` (index chunk).
- Live DB check 2026-11-29 ~16:05 (DIRECT Neon host): users = 2
  (both his), alembic 0010 — Batch 14 cleanup confirmed done.

## Commit + push + deploy check
- [x] `git status` — ONLY Batch 15 files staged (18 files, +1033/-27; pre-existing items untouched).
- [x] Commit "Batch 15: Cloudflare Turnstile CAPTCHA (login/register/forgot-password)" — **b3cd463**, 18 files.
- [x] Push via askpass pattern (GITHUB_TOKEN from HKCU via winreg;
      throwaway askpass .bat deleted after; never printed the token) — e167744..b3cd463, origin/main.
- [x] Check Render deploys (auto-deploy expected) + Vercel deploy;
      verify deploy Live + frontend 200 + health 200 with
      `turnstile.configured: false` (no real keys yet).
      Render **dep-dc5vg6etlv9c739qi5k0 LIVE** (auto-deploy on push);
      health 200 `turnstile.configured: false`; frontend 200;
      sw.js `BUILD_ID = 'b3cd463'` (Vercel deployed the new frontend).
      NOTE: health `mail.last_failure_at` reset to null on the
      restart (in-memory value, expected — not a defect).
- [x] Live probe (no keys yet): one register → 201, delete probe user,
      users back to 2, alembic 0010.
      Register probe (no token) → **503** "Could not send the
      verification email" — NOT 201: the CAPTCHA gate passed (no 400)
      and the request reached the mail step, where the known Resend
      test-domain gap refused the non-owner address (same as Batch 14).
      Probe user id=67 deleted; **users back to 2, alembic 0010**
      (cleanup PASS, DIRECT host).
- [x] Report: what was built, tests, deploy status, and the EXACT key
      steps Khalid must do (Cloudflare dashboard → Render secret +
      Vercel site key → redeploy both). Do NOT claim live-protecting
      until real keys are set and live-probed.
      (Report delivered to parent 2026-11-29 ~16:20.)
