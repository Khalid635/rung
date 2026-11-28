# Batch 13 — Landing-page SEO (spec)

**Date:** 2026-11-29 · **Baseline:** main `5b3ec0e` (Batch 12 done + live)
**Trigger:** Khalid shared the "20 SEO Fixes for a Vibe-Coded Site" image
(2026-11-29 00:46) and asked how it would look on Rung; the list was vetted
against the live code before this batch. Approved 00:47.

## Already present — do NOT redo

- `<title>` ("Rung — Codeforces Practice Planner"), meta description, OG tags
  (`og:title`, `og:description`, `og:image` → `og.png`, `twitter:card`) — all
  in `frontend/index.html`.
- FAQ content (6 Q&As) on the landing page, `frontend/src/pages/Landing.tsx`
  via i18n keys `faqQ1..Q6` / `faqA1..A6` (EN + BN both exist).

## Decisions

### 1. sitemap.xml — `frontend/public/sitemap.xml`
- Lists exactly three URLs, canonical host `https://rung-cp.vercel.app`:
  `/`, `/privacy`, `/terms`. `lastmod` 2026-11-29 (static, set at deploy time).
- EXCLUDED on purpose:
  - `/u/*` — public profiles are opt-in; the sitemap must NOT enumerate
    handles (privacy). Profiles are discoverable via the app, not the sitemap.
  - `/demo` — an app shell, not a content page.
  - `/login`, `/register`, `/auth/*` — utility pages, not indexable content.

### 2. robots.txt — `frontend/public/robots.txt`
- `User-agent: *`, `Allow: /`, plus `Sitemap: https://rung-cp.vercel.app/sitemap.xml`.
- Nothing is currently blocked; do not block `/app` (behind auth anyway).
- NOTE: `frontend/vercel.json` rewrites `/(.*)` → `/index.html`, but Vercel
  serves a matching static file from `dist/` before rewrites, so
  `/sitemap.xml` and `/robots.txt` are served directly. Verify live (200).

### 3. Canonical tags — `frontend/index.html` + new `frontend/src/lib/seo.ts`
- Canonical host is `https://rung-cp.vercel.app`. This matters because TWO
  production domains serve the same site (`rung-cp.vercel.app` and
  `cp-compass-phi.vercel.app`); every page canonicalises to rung-cp.
- Static: `<link rel="canonical" href="https://rung-cp.vercel.app/" />` in
  `index.html` (covers `/` and the no-JS case).
- Dynamic: `useSeoHead()` hook in `seo.ts`, called from `AppRoutes`
  (`frontend/src/App.tsx`), updates on every pathname change:
  - `document.title` from a small per-route map (landing default,
    Privacy/Terms/Login/Register, `/u/:handle` → `{handle} — Rung`,
    fallback = default title).
  - `<link rel="canonical">` (created if missing) = base + pathname,
    query string and hash stripped.
  - meta description updated for the content pages only.
- No `dangerouslySetInnerHTML` anywhere (codebase invariant from the
  2026-11-28 code review).

### 4. FAQ JSON-LD — static block in `frontend/index.html`
- `<script type="application/ld+json">` with a `FAQPage` object holding the
  SAME six Q&As as `en.ts` `faqQ1..Q6` / `faqA1..A6`.
- Static (not JS-injected) on purpose: it must be present in the served HTML
  so `curl` and no-JS crawlers see it, and so the live check is a plain GET.
- EN only. BN limitation: the visible FAQ follows the UI language
  (`?lang=bn` or saved preference), but Googlebot crawls with the default
  locale (EN — see `frontend/src/i18n/index.tsx`, EN default), so the
  JSON-LD matches the crawler-visible content. A BN JSON-LD is out of scope.
- Drift guard: a node test parses `en.ts` FAQ entries AND the JSON-LD block
  in `index.html` and asserts they are identical. If FAQ copy changes, the
  test fails until the `index.html` block is updated to match.

### 5. Showcase images PNG → WebP — `frontend/public/`
- Convert the four showcase PNGs (`showcase-dashboard-v2`,
  `showcase-analytics-v2`, `showcase-practice-v2`, `showcase-revision-v2`)
  with Pillow (lossy, quality 85, method 6). No `cwebp` on the laptop.
- Verify per file: valid WebP (Pillow open + verify), identical dimensions,
  pixel-diff stats (max/mean abs diff vs the PNG) reported.
- Update all live references in `frontend/src/pages/Landing.tsx`
  (SHOW_TABS srcs, hero `<img>`, plus the two comments naming the `.png`
  files). The lightbox derives from SHOW_TABS, so it follows automatically.
- Delete the PNGs from the repo afterwards (no live reference may remain).
- `og.png` stays PNG (OG images are fine as PNG). `logo-512.png` untouched.
- References in `specs/` and `shots-premium-apply/` are historical records —
  do NOT touch them.

### 6. Alt text — audit only, no code change expected
- Audit result (2026-11-29): every `<img>` in `frontend/src` already has a
  meaningful `alt` — hero + showcase + lightbox images use the i18n caption
  strings; the two `layout.tsx` logo images are decorative with `alt=""`
  + `aria-hidden` (correct). Record the audit; change nothing unless the
  re-check finds a gap.

## Out of scope (do NOT attempt)
- SSR (SPA + login-gated app), Forbes backlink (not a code fix), breadcrumbs
  (dashboard app), "remove AI content" (no AI articles on Rung).
- Search Console submission — needs Khalid's Google account in the browser;
  manual follow-up for the parent, not this batch.
- Pre-existing oddity NOT fixed here: `frontend/public/sw.js` precaches
  `/compass.svg`, which does not exist in `public/` (not an SEO file; leave
  it — flag it in the report).

## Files (planned)
- NEW: `frontend/public/sitemap.xml`, `frontend/public/robots.txt`,
  `frontend/src/lib/seo.ts`, `frontend/src/lib/seo.test.ts`
- EDIT: `frontend/index.html` (canonical + JSON-LD, CRLF preserved),
  `frontend/src/App.tsx` (wire `useSeoHead`, LF),
  `frontend/src/pages/Landing.tsx` (`.png` → `.webp` refs, CRLF preserved),
  `frontend/package.json` (add `seo.test.ts` to the `test` script, LF)
- DELETE: `frontend/public/showcase-{dashboard,analytics,practice,revision}-v2.png`
- NO backend changes. Full backend pytest must stay green modulo the two
  known 00:00–06:00 Dhaka UTC flakes (`test_10_heatmap_full_history`,
  `test_11_cumulative_solved`) — do not chase them.

## Verification
1. `npm test` (frontend, now 3 files) green; `npm run build` green;
   `dist/` contains `sitemap.xml`, `robots.txt`, the 4 `.webp` files, and
   `dist/index.html` contains the canonical link + JSON-LD block.
2. Full backend pytest green modulo the 2 known flakes.
3. Push (askpass) → Vercel auto-deploy → live checks on
   `https://rung-cp.vercel.app`: `/sitemap.xml` 200 + valid XML,
   `/robots.txt` 200 + sitemap line, served HTML contains canonical +
   JSON-LD, the 4 `.webp` URLs 200, and the old `.png` URLs 404.
   If the deploy looks stale, do NOT redeploy — report to the parent.
