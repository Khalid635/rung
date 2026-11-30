# Batch 17 — tasks

## Spec
- [x] spec.md written (static hero, Batch 17)

## Frontend
- [x] HeroBackdrop (renamed from Hero3D.tsx): static poster + glow only
- [x] HeroScene.tsx deleted (sole three.js consumer)
- [x] TextEffect.tsx deleted (sole consumer was hero subtext)
- [x] Landing.tsx hero: plain copy (rise removed), plain subtext
      (TextEffect removed), plain preview numbers (CountUp removed),
      GSAP preview effect + previewRef removed
- [x] Imports updated (HeroBackdrop, drop CountUp/TextEffect/useRef)

## Tests
- [x] Frontend npm test green (31/31)
- [x] Frontend build green (tsc + vite); dist has no three references
      (no WebGLRenderer / react-three / three.module / HeroScene in any
      dist JS chunk; three chunk gone entirely)
- [x] i18n parity untouched (no keys added/removed)

## Verify + ship
- [x] Commit ONLY Batch 17 files; push via askpass (93d15bd)
- [x] Vercel deploy live + frontend 200 (sw.js BUILD_ID = '93d15bd';
      live bundle has zero three references)
- [x] 390px cdp-shot: hero identical still frame, no console errors
      (local dist preview, shots-seo-gap/batch17-mobile.png)
- [x] Desktop shot: hero identical (local dist preview,
      shots-seo-gap/batch17-desktop.png)
- [x] Fresh Mobile Lighthouse, warm backend; report before/after (71 -> 93)

## Verification (2026-11-30, before commit)
- Frontend npm test: 31/31 passed.
- Build green (tsc -b + vite build + sw inject). 3354 modules (three
  chunk gone). Main index.js 677,472 bytes (was 688,869 live) — the
  three.js lazy chunk no longer exists.
- dist grep: zero three-related tokens (WebGLRenderer, react-three,
  three.module, HeroScene) in any dist JS.
- 390px cdp-shot (local dist preview): badges, headline (outline +
  gold), subtext fully visible (no blur), buttons, free line, preview
  stat strip 1478/138/2 days/3, dashboard image full; console errors 0.
- Desktop 1440px shot: same still frame; console errors 0.
- Line endings: Landing.tsx CRLF (matches blob), HeroBackdrop.tsx LF
  (matches old Hero3D blob), spec/tasks LF.
- Pre-existing uncommitted items untouched (specs/batch4 + batch5
  tasks.md, untracked .github/frontend dotfiles, shots-batch16 PNGs).
- git diff --check flags are CR-only on CRLF lines (pre-existing repo
  condition — verified zero real trailing spaces/tabs in all staged
  files).

## Verification (2026-11-30, after deploy)
- Commit 93d15bd, pushed 2d7580f..93d15bd main -> main. Askpass deleted.
- Deploy note: the live HTML bundle hash (index-vmRdKdUQ.js) differs
  from the local build hash (index-X4ocVcCl.js) — Vercel inlines its own
  VITE_* env values at build time, so hashes never match local. The
  live deploy is proven by sw.js BUILD_ID = '93d15bd' (0x 2d7580f) and
  by GitHub combined status: Vercel success. Do NOT poll for the local
  hash again. Vercel MCP list_deployments was 403 (team scope
  khalid-5855 needs authorize_team_access — user action, not needed
  here).
- Live bundle check: 677,492 bytes, zero three references
  (WebGLRenderer / react-three / three.module / HeroScene all 0).
- Mobile Lighthouse 2026-11-30 19:48 Dhaka (13.6.0, clean profile,
  warm backend, attempt 1 of 3 — no NO_NAVSTART): Performance 93
  (was 71), Accessibility 100, Best Practices 100, SEO 92 (same
  Agentmap cause as before — decision still pending with Khalid),
  Agentic Browsing 4/4. LCP 0.9s, TBT 320 ms (was 2,600 ms), CLS 0,
  SpeedIndex 1.8s, FCP 0.9s, Interactive 2.5s.
- Reports: laptop shots-seo-gap/lighthouse-mobile-batch17.report.json
  + .html; VM copies in ~/workspace/rung-lighthouse-seo-gap/.
