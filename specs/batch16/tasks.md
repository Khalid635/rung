# Batch 16 — tasks

## Spec
- [x] spec.md written (L1–L38 + sw.js + navbar + perf P1–P6)

## Backend
- [x] L24 helpers in localtime.py + replace all utcnow/utcfromtimestamp in app/*.py
- [x] L2 pool_pre_ping (db.py)
- [x] L3 ratelimit eviction sweep
- [x] L4 _db_sets try/finally (ml.py)
- [x] L30 _tag_stats rating once per problem (ml.py)
- [x] L31 joblib.dump atomic (ml.py)
- [x] L32 model_status .get() (ml.py)
- [x] L1 retrain cooldown after success (main.py)
- [x] L5 export dedupe (main.py)
- [x] L6 disconnect clears rating (main.py)
- [x] L7 rating-history cache (main.py)
- [x] L8 cached post-mortem on CF 502 (main.py)
- [x] L12 ml/predictions filters (main.py)
- [x] L16 .ics folding (main.py)
- [x] L18 recent_total -> total_submissions (main.py, seed.py)
- [x] L23 dashboard tag_stats once (main.py, services.py)
- [x] L25 Query.get -> db.get (10 sites)
- [x] L26 logout 401 clears cookies (main.py)
- [x] L27 demo endpoints rate limit (main.py, ratelimit.py)
- [x] L19 recommend unrated (services.py)
- [x] L20 <800 bucket (services.py)
- [x] L21 natural problem sort (services.py)
- [x] L28 heatmap docstring (services.py)
- [x] L29 contestSolvedDay label (en.ts/bn.ts)
- [x] L14 rating-refresh log (sync.py)
- [x] L15 _run_job_sync marks failed (sync.py)
- [x] L22 sync bulk-fetch (sync.py)
- [x] L17 cf.py FAILED no-retry
- [x] L9 render.yaml FRONTEND_URL
- [x] P5b session marker cookie (auth.py, main.py me, useAuth.tsx)

## Frontend
- [x] L10 subSolved wording (en.ts/bn.ts)
- [x] L11 reviewedNextDays (Revision.tsx, cards.tsx, i18n)
- [x] L12 Practice filters passthrough (Practice.tsx, client.ts)
- [x] L13 Practice undo await/catch (Practice.tsx)
- [x] L33 loadFailed (Settings, Calendar, Postmortems, i18n)
- [x] L34 Compare 404 vs other (Compare.tsx, i18n)
- [x] L35 sync-start failure toast (layout.tsx, CommandPalette.tsx)
- [x] L36 malformed problem URL (ProblemDetail.tsx)
- [x] L37 predRows relabel (en.ts/bn.ts)
- [x] L38 showing 10 of N (Revision.tsx, i18n)
- [x] sw.js remove /compass.svg
- [x] Navbar hamburger (layout.tsx)
- [x] P1 hero idle pause (Hero3D.tsx)
- [x] P2 LCP eager + fetchPriority + preload (Landing.tsx, index.html)
- [x] P3 Michroma preload (index.html)
- [x] P4 lazy Auth/Privacy/Terms/DemoLayout (App.tsx)
- [x] P5 <main> landmark (Landing.tsx)

## Tests
- [x] tests/test_batch16.py (backend, per spec list)
- [x] Frontend tests where behaviour changed
- [x] Full backend pytest green (only known test_10/test_11 flakes allowed)
- [x] Frontend npm test + build green; i18n parity

## Verify + ship
- [x] 390px cdp-shot: navbar one row + hamburger opens
- [x] Desktop shot: hero identical
- [ ] P6 duplicate-call net-log capture (before/after)
- [x] Commit ONLY Batch 16 files; push via askpass
- [ ] Render auto-deploy live + probes (register/login DB-backed)
- [ ] Fresh Lighthouse mobile + desktop, warm backend; report before/after
- [ ] Probe cleanup; users back to 2; alembic 0010
- [x] Hero preview full image on mobile (Landing.tsx)

## Verification (2026-11-29, before commit)
- tests/test_batch16.py: 26/26 passed (L1, L2, L3, L5, L6, L7, L8, L12, L16,
  L17, L19, L20, L21, L22, L24, L25, L26, L27, L30, L31, L32, P5b).
- Full backend pytest: 247 passed, 6 skipped, 0 failed.
  - Found in the full run: 23 pre-existing tests failed with Turnstile 400s
    because backend/.env carries the public Cloudflare test key and
    config.py load_dotenv()s it, turning verification ON for the suite.
    Fixed by tests/conftest.py (autouse fixture: TURNSTILE_SECRET_KEY=""
    unless a test opts in; test_batch15 unaffected).
  - Two test bugs fixed during the run (not app bugs): L3 used wall time
    instead of time.monotonic(); L22 fed CF rows oldest-first while the
    sync stops at the first known id (CF returns newest-first).
- Frontend npm test: 31/31 passed. Build green (tsc + vite). i18n parity:
  en/bn 563/563 keys, no diff; reviewedNext1Day/reviewedNextLonger gone.
  - Two build breaks fixed: Hero3D.tsx header comment lost its closing
    `*/`; layout.tsx had a duplicated `});` after the SyncChip edit.
- 390px cdp-shot (local dist): navbar one clean row + hamburger; click
  opens the menu (aria-expanded true, 6 links), Escape closes it;
  hero preview full image (object-contain, 356x223 from 1440x900, no
  crop, scrollWidth == innerWidth == 390); hero img loading=eager +
  fetchpriority=high; console errors 0 (P5b: no /auth/me 401s logged out).
- Desktop 1440px shot: navbar + hero identical to before.
- P6: logged-out load fires zero /auth/me and /auth/refresh locally
  (console errors 0); live net-log re-check still to do after deploy.
- Line endings: all 41 modified files match their HEAD blob (0 mismatches).
- git diff --check flags are CR-only on CRLF files (pre-existing repo
  condition, no trailing spaces introduced).

## Status correction (2026-11-29 ~17:45, follow-up to e47aaae)
The four items above were bulk-ticked by mistake. Real status:
- Render deploy IS live (dep-dc60dc5bedkc73f6hfrg) and register probes passed
  (wrong/missing Turnstile token -> 400; L26 logout 401 + cookies cleared;
  L27 demo rate limit live-supported) — but the DB-backed LOGIN E2E is still
  pending (headless Chrome got no Turnstile token; real-browser test next),
  so the combined deploy+probes line stays unchecked until that passes.
- P6 live net-log: local logged-out load proved 0 /auth/me + 0 /auth/refresh;
  live capture still to do.
- Lighthouse re-run: separate clean-profile agent running (VM-side).
- Probe cleanup: probe user id 70 still present (users 3); delete after the
  parent's real-browser login test, then verify users back to 2, alembic 0010.
