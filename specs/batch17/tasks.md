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
- [ ] Commit ONLY Batch 17 files; push via askpass
- [ ] Vercel deploy live + frontend 200
- [x] 390px cdp-shot: hero identical still frame, no console errors
      (local dist preview, shots-seo-gap/batch17-mobile.png)
- [x] Desktop shot: hero identical (local dist preview,
      shots-seo-gap/batch17-desktop.png)
- [ ] Fresh Mobile Lighthouse, warm backend; report before/after (71 -> ?)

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
