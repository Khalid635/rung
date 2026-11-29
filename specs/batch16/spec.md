# Batch 16 — code-review Low 38 (L1–L38) + mobile navbar + Lighthouse perf

Baseline: main = 8d022c0 (Batch 15, Turnstile). No migration (alembic stays 0010).
Scope: the review's Low 38 only, plus (a) sw.js precaches /compass.svg which
does not exist in public/ (Batch 13 flag), (b) mobile navbar hamburger
(Khalid, 2026-11-29 16:09), (c) Lighthouse perf fixes P1–P6 (Khalid, 16:13).
Do NOT touch: Turnstile keys, n8n, custom domain, launch decision, the
review's RLS no-context item (LEAVE AS IS).

## Backend

- L1 retrain cooldown: set `user.last_retrain_at` + commit only AFTER
  `ml.train_model(db)` succeeds (today it is set before training, so a
  failed retrain still burns the hour).
- L2 pool_pre_ping: `create_engine(..., pool_pre_ping=True)` in db.py.
- L3 rate-limit buckets: add a sweep that drops stale keys (empty pruned
  lists; pairs with no failures and expired/no lock). Run it inside each
  check function when its dict exceeds 5000 entries. The _pair_buckets
  10000 valve stays.
- L4 `_db_sets` (ml.py): wrap the user loop in try/finally so the caller's
  RLS context is always restored.
- L5 data export: dedupe the concatenated revision lists by id (a revision
  can be both due AND done, so the export lists it twice). Order kept
  due, upcoming, done.
- L6 disconnect_handle: also clear `user.current_rating` (None) on commit.
- L7 `_rating_history`: never cache on CFError and never cache an empty
  result; bound the cache to 500 entries (evict oldest, dict order).
- L8 cached post-mortem GET: when `_require_known_contest` raises 502 (CF
  down) and a cached analysis row exists, serve the row instead of the 502.
  404 (unknown contest) still raises. POST generation unchanged.
- L9 render.yaml: add FRONTEND_URL = https://rung-cp.vercel.app as a plain
  value (it is not a secret). Update the config.py comment that says prod
  must set it in Render env.
- L16 .ics: fold every line at 75 octets (RFC 5545, CRLF + space
  continuation, never split a UTF-8 sequence). Helper `_ics_fold`.
- L17 cf.py: a FAILED response raises CFError immediately (no retry — bad
  handles were retried 3x). httpx/JSON errors still retry with backoff.
  Docstring updated (it already claimed FAILED is never hammered).
- L18 rename `recent_total` -> `total_submissions` everywhere it means "all
  submission rows": main.py dashboard (both branches), seed.py
  dashboard_payload, frontend types.ts DashboardData, Dashboard.tsx,
  Compare.tsx. (seed.py's tag-stat `recent_total` is a different field and
  stays. NOTE for follow-up, not this batch: Compare side A shows total
  submission ROWS while side B shows distinct attempted problems — different
  units under one "Attempted" label; fixing that needs a new backend field.)
- L19 recommend: unrated problems (`rating is None`) are no longer silently
  dropped — but ONLY when the caller set no explicit min/max rating filter
  (an explicit band still excludes them: they match no band). They score
  with neutral difficulty d=50 and why.problem_rating=None. They compete on
  W/R/P like everything else and the MIN_SCORE_THRESHOLD still applies.
- L20 difficulty buckets: add a "<800" bucket (min 0, max 799) first; rated
  problems below 800 no longer fall into "unrated".
- L21 post-mortem sort: natural sort key for problem index (letters, then
  numeric part) so A2 < A10. Both the problems and unsolved sorts.
- L22 sync N+1: bulk-fetch the page's existing cf_submission_ids in one
  query (`...in_(page_ids)`) before the loop; membership test in-memory.
- L23 dashboard re-runs tag_stats ~3x: dashboard computes it once and
  passes it down — recommend() and weak_tags() accept an optional
  precomputed `stats` list (default: compute as today).
- L24 utcnow deprecation: stored timestamps stay NAIVE UTC (schema and
  every comparison depend on it — a full aware-datetime migration is out
  of scope for a Low batch). Add `utcnow_naive()` /
  `utcfromtimestamp_naive(ts)` to localtime.py
  (`datetime.now(timezone.utc).replace(tzinfo=None)` /
  `datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)`) and
  replace every `datetime.utcnow()` / `datetime.utcfromtimestamp()` in
  backend/app/*.py with them. Do NOT touch localtime.py's own
  timezone-aware code. models._now() uses the helper too.
- L25 Query.get: all 10 sites `db.query(X).get(id)` -> `db.get(X, id)`
  (auth.py:314, main.py:819,966,1001,1344,1947, services.py:1051,
  sync.py:261,381,382).
- L26 logout 401: clear the auth cookies on the error path too. Raising
  HTTPException would discard the injected Response's cookies, so the
  endpoint returns `{"detail": ...}` with `response.status_code = 401`
  after `clear_auth_cookies(response)` instead of raising.
- L27 demo endpoints: per-IP bucket like public profiles — new
  ENDPOINT_LIMITS entry "demo": (100, 3600); every demo handler takes
  `request: Request` and calls
  `check_endpoint_allowed("demo", _client_ip(request))` first.
- L30 `_tag_stats` (ml.py): rating_sum / rated count a problem's rating
  ONCE per unique problem_key per tag (services.tag_stats already does
  this — one shared definition, per unique problem). ml.py gains a
  per-tag `rated_seen` set.
- L28 heatmap docstring: counts each ACCEPTED submission, so the total can
  exceed unique solved (a problem AC'd twice counts twice). Docstring only.
- L29 contest "solved that day": the field counts unique problems accepted
  on the contest's calendar day INCLUDING practice submissions. The UI label
  (contestSolvedDay) must say that plainly instead of implying "solved in
  the contest". Field name stays.
- L31 joblib.dump atomic: dump to a temp file in the same dir, os.replace.
- L32 model_status: `ev[...]` -> `ev.get(...)` for baseline, random_forest,
  logreg, hist_gb, calibration (by_time already uses .get).

## Frontend

- L10 Dashboard "Total solved" sub-label: subSolved "accepted submissions"
  -> "unique problems" (BN: "টি আলাদা সমস্যা").
- L11 revision "next due": the review endpoint already returns
  interval_days — Revision.tsx stores it per revision id and passes
  `nextIntervalDays` to RevisionCard, which renders
  `reviewedNextDays(n)` ("next due in N days" / BN "পরের Due N দিন পর")
  instead of the always-wrong reviewedNextLonger. "again" is 1 day via the
  same key. reviewedNext1Day/reviewedNextLonger keys stay (fallback only).
- L12 Practice solvability: /ml/predictions accepts the same tag /
  min_rating / max_rating filters as /recommendations and passes them to
  services.recommend, so predictions cover exactly the filtered list
  shown. Frontend mlPredictions(limit, filters) sends the active filters.
  Demo path unchanged.
- L13 Practice undo: undoAction awaits the API call; state update +
  invalidate + "Undone" toast only on success; on failure toast
  somethingWrong and leave the state alone.
- L33 wrong error copy: new generic key loadFailed ("Could not load this
  page" / BN "পেজটি লোড করা যায়নি") used by Settings, Calendar,
  Postmortems (pages that never touch CF). cfNoResponse stays where the
  page does touch CF (Analytics, Dashboard, Postmortem, Practice,
  WeeklyReport).
- L34 Compare: distinguish 404 from other errors — 404 keeps
  compareNotPublic + profilePrivateHint; any other error shows new key
  compareLoadError ("Could not load this profile" / BN "প্রোফাইলটি লোড
  করা যায়নি") + cfRetryAuto. ApiError.status is the discriminator.
- L35 sync-start failure toast: SyncChip mutation onError toasts
  syncFailed(message); CommandPalette "Sync now" toasts on failure too.
  (Both already have the success path; only the silent-failure path is new.)
- L36 malformed problem URL: /problems/abc/… or /problems/0/… renders the
  not-found EmptyState (t.notFoundTitle / t.notFoundText) instead of the
  eternal skeleton. Guard: `Number.isInteger(cid) && cid > 0 && idx !== ''`,
  checked before the isPending branch.
- L37 ML status: predRows "(N) attempts" -> "(N) problems attempted"
  (BN: "Nটি সমস্যা চেষ্টা").
- L38 upcoming revisions: when more than 10, show
  `showingUpcoming(10, total)` ("Showing 10 of N upcoming revisions" /
  BN "Nটির মধ্যে 10টি আসন্ন রিভিশন দেখানো হচ্ছে") under the list.
- New i18n keys (EN + BN + dict.ts, parity kept): reviewedNextDays,
  loadFailed, compareLoadError, showingUpcoming, openMenu, closeMenu.
- sw.js: remove '/compass.svg' from PRECACHE_URLS and from the fetch
  branch (the file does not exist in public/; the precache addAll fails
  the install when it 404s... in practice the SPA fallback serves
  index.html for it, so it cached the wrong bytes — either way it must go).

## Mobile navbar hamburger (Khalid 16:09)

- File: frontend/src/components/layout.tsx, LandingHeader only (the app
  shell nav is separate and untouched).
- Today: nav links are already `hidden md:flex`, but the actions row
  (GitHub, language, theme, Log in, Demo) is always visible and wraps to
  two rows on a phone.
- Fix: actions row becomes `hidden md:flex`; a hamburger button
  (`md:hidden`, real <button>, aria-expanded, aria-controls=
  "landing-mobile-menu", aria-label openMenu/closeMenu, Menu/X icon)
  sits beside the logo on mobile. When open, a full-width panel
  (`w-full md:hidden`) under the header shows: nav anchors (Features /
  Demo / FAQ), GitHub link, LanguageToggle, theme button, Log in, Demo —
  same components/behaviour as desktop, only the presentation changes.
- Closes on navigation (every link/button onClick) and on Escape.
  Desktop layout byte-identical. Hero clamp untouched.

## Lighthouse perf P1–P6 (audit 2026-11-29: mobile 51–53, desktop 38)

- P1 hero loop (biggest win): HeroScene already uses frameloop="demand"
  + IntersectionObserver pause + reduced-motion poster, BUT while the hero
  is visible the Compass useFrame re-invalidates every frame forever
  (the dial drifts continuously) — Lighthouse never sees a quiet window
  (TBT 98.6s, Interactive 155s). Fix in Hero3D.tsx: idle pause — after
  8s with no pointer activity over the hero while visible, set
  pausedRef=true and stop invalidating (render once and stop; the last
  frame stays). Pointer movement over the hero resumes for another 8s.
  document hidden -> paused; visible -> one kick frame + restart timer.
  Off-screen (existing IO) and reduced-motion (existing poster) unchanged.
  The visual must look identical: the drift is ±0.04 rad, the still frame
  keeps the last pose.
- P2 desktop LCP: hero preview img (Landing.tsx, showcase-dashboard-v2)
  loading="lazy" -> loading="eager" + fetchPriority="high" (React 19),
  plus <link rel="preload" as="image" href="/showcase-dashboard-v2.webp"
  fetchpriority="high"> in index.html. Showcase tab image stays lazy.
  Target desktop LCP 4.0s -> ~2s.
- P3 mobile CLS 0.198: preload Michroma in index.html
  (<link rel="preload" href="/fonts/Michroma.woff2" as="font"
  type="font/woff2" crossorigin>). font-display: swap stays. Target CLS
  ~0.02–0.05.
- P4 code splitting: app pages are ALREADY React.lazy and HeroScene is
  ALREADY lazy (Hero3D). Remaining: lazy-load Auth pages, Privacy, Terms,
  DemoLayout in App.tsx. Landing stays eager (entry route).
- P5 <main> landmark: wrap the landing content between header and footer
  in <main> (Landing.tsx). A11y 98 -> 100.
- P5b skip /auth/me when logged out: backend sets a readable session
  marker cookie `cp_session=1` (NOT HttpOnly, value "1", no token
  material) in set_auth_cookies and clears it in clear_auth_cookies; the
  /auth/me 200 path also plants it. AuthProvider boot skips api.me()
  when the marker is absent (user null, loading false immediately).
  CONSEQUENCE (flag to Khalid): sessions created BEFORE this deploy have
  no marker — their first visit after deploy shows logged-out and needs
  one fresh login, after which the marker exists. Only 2 users, both his.
- P6 duplicate calls (/auth/me x2, /auth/refresh x3 on one landing load):
  investigate with a headless net-log capture against live BEFORE the fix;
  the marker fix (P5b) removes the whole cascade for logged-out visitors
  regardless of cause, so fix only if a real duplicate-call bug is found
  beyond the boot 401 -> tryRefresh (2 attempts) chain.

## Do NOT chase (audit's own list)

Render free cold start, llms-txt / ard-schema / valid-source-maps,
third-party-cookie finding, http/1.1 (proxy artifact).

## Tests

- tests/test_batch16.py: L1 (failed retrain keeps old last_retrain_at),
  L3 (stale bucket keys evicted), L5 (export dedupes a due+done revision),
  L6 (disconnect clears rating), L7 (CFError result not cached; cache
  bounded), L8 (cached post-mortem served on CF 502; 404 still 404),
  L12 (predictions honour tag filter), L16 (folding incl. multibyte),
  L17 (FAILED not retried — bad handle errors once), L19 (unrated problem
  recommended when no rating filter; excluded with explicit band), L20
  (<800 bucket), L21 (A2 < A10), L22 (no per-row SELECT — count queries),
  L24 (no datetime.utcnow/utcfromtimestamp left in app code), L25
  (db.get paths — covered by existing tests), L26 (logout 401 clears
  cookies), L27 (demo 429 after 100/IP/hour), L30 (rating counted once
  per problem), L31 (atomic dump — temp file replaced), L32 (missing
  evaluation keys -> None, no KeyError), P5b (marker cookie set/cleared;
  me 200 plants it).
- Frontend: npm test + build green; i18n parity kept. New/adjusted tests
  where behaviour changed (reviewedNextDays rendering is covered by the
  existing card flow; add a small test for the natural-sort helper if it
  lands in lib/).
- Full backend pytest green (ignore only the known 00:00–06:00 Dhaka
  test_10/test_11 flakes). Frontend npm test + build green.

## Verify (live, after push auto-deploys)

- Render deploy live + frontend 200 + health 200.
- DB-backed probes (register/login) — health-only is not enough.
- 390px mobile screenshot via cdp-shot (true 390px, NOT --window-size):
  navbar is one clean row + hamburger; menu opens with all actions.
- Desktop screenshot: hero looks identical (still frame).
- Fresh clean-profile Lighthouse run, mobile + desktop, warm backend,
  same method as the audit — report before/after.
- Probe users cleaned up; live users back to 2; alembic 0010.

## Hero preview full image on mobile (Khalid 16:19)

- Measured live (true-390px): the hero preview dashboard screenshot
  (Landing.tsx ~line 390) is cropped 14px on each side on mobile
  (displayed 356x240 from a 1440x900 image, object-fit cover). The page
  itself does NOT overflow (scrollWidth = innerWidth = 390); showcase tab
  images are already full (0px cut).
- Fix, mobile only (below sm): `h-auto w-full object-contain` so the whole
  image shows. Desktop keeps `sm:h-[340px] sm:object-cover sm:object-top`
  exactly as designed (top-strip crop stays).
- Verify with a true-390px cdp-shot: full dashboard visible, nothing cut
  on either side.
