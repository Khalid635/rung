# Batch 15 — Cloudflare Turnstile CAPTCHA on login + register + forgot-password (spec)

**Date:** 2026-11-29 · **Baseline:** main `e167744` (Batch 14, verified DONE)
**Trigger:** Khalid decided 2026-11-29 09:40 ("Add korar babostha koro") after the
SMS-pumping reel assessment — CAPTCHA was the only genuinely new idea for Rung
(Rung sends zero SMS; rate limits already exist). Cloudflare Turnstile is free.
**Source:** code review H4 context (lockout DoS — CAPTCHA is the other half of
the fix; Batch 12 fixed H4 per-(email,IP) lockout) + Batch 14 M6 rate limits.
**This batch = ONLY the CAPTCHA on the three endpoints. Do NOT touch the Low 38
(Batch 16), the custom-domain/email-signup situation, or any launch decision.**

## Decisions

### D1 — Turnstile, managed visible widget, no new npm dependency
- Cloudflare Turnstile (free). Frontend loads the official script
  `https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit` and
  renders the managed visible widget — no `react-turnstile` (community
  wrapper) and no other new dependency. A small hand-rolled component
  (`frontend/src/components/TurnstileWidget.tsx`) follows this codebase's
  hand-rolled style (Markdown renderer, service worker, etc.).
- Widget options: `theme: 'auto'` (follows the app's dark/light theme),
  language auto. Site key from `import.meta.env.VITE_TURNSTILE_SITE_KEY`
  via the pure helper `resolveTurnstileSiteKey(env)` in
  `frontend/src/lib/turnstile.ts` (pure so it is testable under
  `node --test`; the component passes `import.meta.env`).

### D2 — Server-side verification, before the existing logic, no oracle
- New module `backend/app/turnstile.py`. `verify_turnstile_token(token,
  remote_ip)` POSTs form data `{secret, response: token, remoteip}` to
  `https://challenges.cloudflare.com/turnstile/v0/siteverify` with a sync
  `httpx.Client` (the three endpoints are sync `def`s running in the
  threadpool — same pattern as `mailer.py` / `google_oauth.py`), timeout 10 s.
  Secret is read from `config.TURNSTILE_SECRET_KEY` at call time (never
  bound at import — tests monkeypatch it).
- `TurnstileUnavailable` (raised when the secret is missing? NO — see D3;
  raised on any `httpx` exception) → endpoint returns generic 503
  "Verification is temporarily unavailable — try again" + loud audit log
  (`auth.turnstile_unavailable`). NEVER bypass on upstream errors.
- `success: false` → return False → endpoint returns generic 400
  "Verification failed — please try again" (no detail leak; the
  Cloudflare `error-codes` are logged server-side only via
  `audit.log("auth.turnstile_failed", detail=...)` — error codes are not
  secret). A token validated twice returns `timeout-or-duplicate` → 400.
- The secret key is NEVER logged and never appears in any response.

### D3 — Unconfigured state: verification OFF, loudly visible (not silent)
- If `TURNSTILE_SECRET_KEY` is empty, `verify_turnstile_token` returns
  True immediately (CAPTCHA off). This is a deliberate, documented
  decision, not a silent bypass:
  - The front door (login/register/forgot) must never 503 for ALL users
    because a key is missing — a misconfigured CAPTCHA degrades to
    "off, loudly visible", never to "auth down".
  - Visibility: (a) startup prints
    `[startup] TURNSTILE_SECRET_KEY is not set — CAPTCHA verification is OFF`;
    (b) `/health` gains an informational-only `"turnstile":
    {"configured": bool}` field (M8 mail-field precedent — it NEVER
    changes the status code); (c) this spec + the delivery report state
    it plainly.
  - Deploy order (in the report, first): set BOTH keys before triggering
    the deploy, so the window never opens in practice.
  - Consequence for tests: the existing suite (~45 call sites in 6 files
    post to these endpoints without a token) passes UNCHANGED — no
    churn, no conftest stub. Batch 15 tests set the secret per-test.
- The request field is OPTIONAL in the schema:
  `turnstile_token: str | None = Field(default=None, max_length=2048)`
  on `RegisterIn`, `LoginIn`, `ForgotPasswordIn`. The endpoint enforces
  presence when configured: token None/empty + secret set → 400.
  (A required field would 422 every existing test; an optional field
  that skips when None even when configured would be a bypass by
  omission — this design is neither.)
- Order per endpoint (uniform): existing read-only rate-limit CHECKS
  first → `_check_turnstile` → existing record calls → DB logic.
  - register: `check_endpoint_allowed("auth/register")` +
    `check_resend_allowed` → captcha → `record_resend` → DB lookup.
    (Failed CAPTCHA does not burn the victim's per-email resend budget.)
  - login: `check_login_allowed` → captcha → DB lookup + Argon2.
    (Failed CAPTCHA records no login failure — no lockout pollution;
    a bot cannot burn Argon2 or probe passwords without passing CAPTCHA.)
  - forgot: `check_forgot_allowed` → captcha → `record_forgot` → DB
    lookup. (Failed CAPTCHA does not burn the victim's forgot budget.)
  - `forgot_password` gains `request: Request` (it has none today) so
    the client IP can be passed as `remoteip` to siteverify.
- The three endpoints are the ONLY ones gated. NOT gated: TOTP verify
  (second factor after a CAPTCHA'd password login), Google callback
  (OAuth itself is the bot check), verify-email / resend-code /
  reset-password (out of scope for this batch; resend-code and
  reset-password already have their own per-email/per-IP buckets).

### D4 — Frontend: widget on the three forms, token per submit
- `TurnstileWidget` on the login/register form step (`AuthPage`, step
  `'form'` only — not the verify/totp code steps) and on
  `ForgotPasswordPage`. The widget is NOT rendered when no site key is
  configured — the form then submits without a token (works iff the
  backend is also unconfigured, D3). When a site key IS set, submit is
  disabled until the widget issues a token.
- Token lifecycle: the widget calls `onToken(token)` on verify,
  `onToken(null)` on expiry/error. Turnstile tokens are single-use —
  after ANY failed submit the parent calls `widgetRef.reset()` (fresh
  token for the retry; otherwise a retry would fail with
  `timeout-or-duplicate`). On success the page navigates away, so no
  reset is needed.
- Widget load failure (`error-callback` or script load error) shows a
  small error line (i18n `captchaLoadError`) and keeps submit disabled
  (fail closed in the UI).
- `api.register / api.login / api.forgotPassword` gain an optional
  `turnstileToken` argument; the body includes `turnstile_token` only
  when present (`JSON.stringify` omits `undefined`). `useAuth.login` /
  `useAuth.register` pass it through. `AuthPage` / `ForgotPasswordPage`
  hold the token state and pass it on submit.
- i18n: 2 new keys, EN + BN, parity must stay equal:
  - `captchaRequired`: EN 'Please complete the verification check.' /
    BN 'যাচাইকরণটি সম্পূর্ণ করুন।'
  - `captchaLoadError`: EN 'Could not load the verification check —
    check your connection and refresh the page.' / BN 'যাচাইকরণ লোড
    করা যায়নি — সংযোগ দেখে পেজটি রিফ্রেশ করুন।'
  (Backend 400/503 messages are English strings shown via `ApiError`,
  like every other backend message — no new keys for those.)

### D5 — CSP: Turnstile needs script + frame from challenges.cloudflare.com
- `frontend/vercel.json` CSP (applies to all routes, including the login
  page) changes `script-src 'self'` → `script-src 'self'
  https://challenges.cloudflare.com` and adds `frame-src
  https://challenges.cloudflare.com`. Everything else unchanged.
- `backend/app/main.py` CSP stays `script-src 'self'` — it only covers
  API responses; the stale comment ("the frontend has zero external
  resources") is corrected to note Turnstile is served by Vercel, not
  the API.

### D6 — Keys (test keys now, real keys by Khalid — never in code)
- Test keys, confirmed from Cloudflare docs
  (developers.cloudflare.com/turnstile/troubleshooting/testing/,
  updated 2026-11-05):
  - sitekey always passes (visible): `1x00000000000000000000AA`
  - secret always passes: `1x0000000000000000000000000000000AA`
  - secret always fails: `2x0000000000000000000000000000000AA`
  - secret "token already spent": `3x0000000000000000000000000000000AA`
  - test sitekeys generate the dummy token `XXXX.DUMMY.TOKEN.XXXX`
- Test keys go ONLY in laptop dev env files (gitignored, never
  committed): `backend/.env` → `TURNSTILE_SECRET_KEY=<test secret>`,
  `frontend/.env` → `VITE_TURNSTILE_SITE_KEY=<test sitekey>`.
  NEVER on Render/Vercel — production must never run test keys.
- Real keys (Khalid's steps, in the delivery report): Cloudflare
  dashboard → Turnstile → Add site → copy site key + secret key →
  Render env `TURNSTILE_SECRET_KEY` (declared in `render.yaml` as
  `sync: false`, value in dashboard only) + Vercel env
  `VITE_TURNSTILE_SITE_KEY` → redeploy BOTH (Vite bakes the site key
  at build time; Render needs a restart for the new env var).
- `render.yaml`: add `- key: TURNSTILE_SECRET_KEY, sync: false` and
  list it in the header comment with DATABASE_URL / SECRET_KEY.

### D7 — Config + health
- `config.py`: `TURNSTILE_SECRET_KEY = os.environ.get(
  "TURNSTILE_SECRET_KEY", "")`,
  `TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"`,
  `TURNSTILE_TIMEOUT_S = 10`.
- `/health` response gains `"turnstile": {"configured":
  bool(TURNSTILE_SECRET_KEY)}` (informational only, M8 precedent).
- `lifespan` prints the loud warning when the secret is unset (D3).

## Tests

- New `backend/tests/test_batch15.py` (same fixture pattern as
  `test_batch14.py`: throwaway SQLite DB, `ratelimit.reset()`).
  The siteverify HTTP call is stubbed per-test by monkeypatching
  `app.turnstile._siteverify` (the small function that does the POST);
  the secret is set per-test via `monkeypatch.setattr(config,
  "TURNSTILE_SECRET_KEY", "test-secret")`. No network is touched.
  Dummy token used in request bodies: `XXXX.DUMMY.TOKEN.XXXX`.
  Cover:
  - register valid token → 201; login valid token → 200 (verified
    user); forgot valid token → 200.
  - register/login/forgot invalid token → 400; register with an
    invalid token creates NO user row.
  - register/login/forgot missing token (secret SET) → 400.
  - register/login/forgot with siteverify raising
    `httpx.ConnectError` → 503 + `auth.turnstile_unavailable` in
    caplog.
  - secret UNSET → register 201 without any token (D3 documents the
    off state).
  - order: login with an invalid token + a nonexistent email → 400
    (not 401) — CAPTCHA runs before the password check.
  - M6 still works alongside CAPTCHA: register 10× with a valid token
    → 201, 11th → 429.
  - `/health` carries `turnstile.configured` true (secret set) / false
    (secret unset), status still 200.
- Frontend: new `frontend/src/lib/turnstile.test.ts` (`node --test`,
  pure functions): `resolveTurnstileSiteKey` — set / blank / missing /
  whitespace-trimmed; `TURNSTILE_SCRIPT_URL` is the official
  challenges.cloudflare.com URL. Add the file to the `test` script in
  `package.json`.
- Full backend pytest must pass. Known flakes to NOT chase:
  `test_10_heatmap_full_history` + `test_11_cumulative_solved` fail
  only 00:00–06:00 Dhaka as UTC-vs-local artefacts.
- Frontend: `npm test` + `npm run build` green; i18n parity check
  (en.ts == bn.ts key counts) after adding the 2 new keys.
- Existing tests are NOT edited (D3) — the suite must pass as-is.

## Out of scope (do not do in this batch)

- The Low 38 (Batch 16). CAPTCHA on any other endpoint (TOTP verify,
  Google callback, verify-email, resend-code, reset-password).
- Custom domain / Resend email-signup fix. Any migration (alembic stays
  0010). No launch decision.
- Do NOT create a Cloudflare account or log in as Khalid. Do NOT set
  any key on Render/Vercel (dashboard is his step).

## Live verification (mandatory — DB-backed probes, not health-only)

- Push triggers Render + Vercel auto-deploys (verify both report Live;
  if a deploy does not auto-start, report that it needs a manual
  dashboard trigger — do NOT claim live until verified).
- BEFORE real keys are set: `/health` shows
  `turnstile.configured: false`; login/register/forgot still work
  (CAPTCHA off, D3) — probe one register to confirm the 201 path is
  intact, then DELETE the probe user.
- AFTER Khalid sets real keys + redeploys both sides: `/health` shows
  `turnstile.configured: true`; negative probes — register with NO
  token → 400, register with a bogus token → 400 (delete nothing,
  no user is created on a 400); positive path (valid widget token →
  201) needs a real browser solving the widget — do it via a browser
  task if available, else note it as "needs his click-through" and do
  NOT claim the positive path is proven.
- Live users must return to 2; alembic 0010. Probe users deleted
  afterwards.
- If a deploy reports Live but probes show old behaviour, do a
  "Clear build cache & deploy" redeploy (Batches 9 and 11 pattern).
