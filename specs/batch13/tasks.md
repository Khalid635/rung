# Batch 13 — tasks

- [x] Spec written (this file + spec.md)
- [x] sitemap.xml created (/, /privacy, /terms; rung-cp host; lastmod 2026-11-29)
- [x] robots.txt created (Allow all + sitemap line)
- [x] index.html: canonical link + FAQ JSON-LD block (CRLF preserved)
- [x] lib/seo.ts: CANONICAL_BASE, canonicalFor, route titles, buildFaqJsonLd, useSeoHead
- [x] App.tsx: wire useSeoHead in AppRoutes
- [x] Showcase PNGs converted to WebP (Pillow q85), verified (valid/dims/pixel-diff)
- [x] Landing.tsx refs .png -> .webp (SHOW_TABS, hero img, comments)
- [x] PNGs deleted from repo (no live reference remains)
- [x] Alt-text audit re-checked (expect: no change needed)
- [x] lib/seo.test.ts added + package.json test script updated
- [x] Frontend tests green; frontend build green; dist contains sitemap/robots/webp + canonical/JSON-LD in dist/index.html
- [x] Full backend pytest green modulo 2 known flakes
- [x] Commit batch files ONLY; push via askpass
- [x] Vercel deploy confirmed; live verification (sitemap 200, robots 200, canonical + JSON-LD in served HTML, webp 200s; old png URL returns the SPA index.html fallback, not the image — expected, see spec note)
- [x] Report to parent (commit, deploy, live results, size savings, Search Console follow-up)
