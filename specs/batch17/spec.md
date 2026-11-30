# Batch 17 — static hero (Mobile Performance 90+)

Baseline: main = 2d7580f (SEO: og:type + og:url). No migration (alembic
stays 0010). No backend changes.
Scope: replace the animated landing hero with a fully static hero.
Decision (Khalid, 2026-11-30 19:28, "thik kore publish koro"): STATIC,
not the timed 5s pause — the pause was judged unlikely to reach 90+ on
mobile.
Evidence: Mobile Lighthouse 2026-11-30 17:27: Performance 71, TBT
2,600 ms — HeroScene (three.js + R3F demand loop) is the binding
constraint. Desktop clean profile already 93 the same evening (19:26) —
the gap is mobile script execution, not the design.
Do NOT touch: robots.txt (Agentmap decision pending with Khalid), og tags
(2d7580f), backend, n8n, custom domain, launch decision.
three / @react-three/fiber stay in package.json (unused after this batch;
removing them + lockfile churn is a later cleanup — the bundle no longer
includes them because nothing imports them).

## Frontend

- HeroBackdrop (renamed from Hero3D.tsx): static only — the soft glow +
  HeroPoster SVG, always. No canvas, no WebGL check, no pointer
  parallax, no IntersectionObserver, no visibility handling, no idle
  timer, no lazy import. No props (the poster uses CSS vars, no theme).
- HeroScene.tsx: deleted (sole three.js / @react-three consumer;
  nothing else imports three — verified repo-wide).
- TextEffect.tsx: deleted (sole consumer was the hero subtext).
- Landing.tsx, hero section only:
  - Hero copy: motion.div / motion.h1 / motion.p with rise() -> plain
    div / h1 / p, same classes. rise() helper removed (hero-only).
  - Subtext: TextEffect per-word fade-in-blur -> plain
    <p>{t.landingSub}</p> (the existing reduced-motion branch, now
    unconditional). No rotating word exists — the subtext is a static
    string; the "rotation" seen live was the per-word blur mid-animation.
  - Preview stat strip: CountUp -> plain numbers (CountUp stays —
    cards.tsx still uses it).
  - Preview settle-in: GSAP ScrollTrigger useEffect + previewRef removed;
    the preview div renders statically (gsap stays in package.json —
    cards.tsx still uses it).
  - Imports: Hero3D -> HeroBackdrop; drop CountUp, TextEffect, useRef
    (useRef only served previewRef).
  - Everything below the hero (features, showcase, how-it-works, why,
    FAQ, roadmap, CTA/footer) unchanged, including fadeUp section
    animations.
- Visual: identical still frame — HeroPoster is already the hero's first
  paint; glow, mask, badges, headline, buttons, preview identical.
  Mobile + desktop.

## Tests

- Frontend npm test + build green (tsc -b + vite build). No new tests —
  no lib behaviour changed; the hero is presentational. Verify the built
  landing chunk no longer references three (grep dist).
- i18n parity untouched (no keys added/removed).

## Verify (live, after push auto-deploys)

- Vercel deploy live + frontend 200.
- 390px cdp-shot: hero identical still frame (poster + glow, headline,
  buttons, preview full image); no console errors.
- Desktop shot: hero identical.
- Fresh clean-profile Mobile Lighthouse, warm backend, same method as
  the 17:27 run — report before/after (71 -> ?). Target 90+. If still
  below 90, report the new bottleneck honestly — do not game the metric.
- Line endings: edited files match their HEAD blob (Landing.tsx CRLF,
  HeroBackdrop LF like Hero3D was).
