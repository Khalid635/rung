/* Batch 13 — SEO helper tests (node --test, no DOM needed). */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, it } from 'node:test';
import { fileURLToPath } from 'node:url';
import {
  CANONICAL_BASE,
  SITEMAP_ROUTES,
  buildFaqJsonLd,
  canonicalFor,
  pageDescription,
  pageTitle,
} from './seo.ts';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');

describe('canonicalFor', () => {
  it('returns the canonical host for the landing page', () => {
    assert.equal(canonicalFor('/'), `${CANONICAL_BASE}/`);
  });
  it('strips trailing slashes', () => {
    assert.equal(canonicalFor('/privacy/'), `${CANONICAL_BASE}/privacy`);
  });
  it('keeps public profile paths with the handle', () => {
    assert.equal(canonicalFor('/u/Khalid_Bin_Masud'), `${CANONICAL_BASE}/u/Khalid_Bin_Masud`);
  });
  it('strips query strings and hashes', () => {
    assert.equal(canonicalFor('/privacy?lang=bn#faq'), `${CANONICAL_BASE}/privacy`);
  });
});

describe('pageTitle', () => {
  it('maps known routes', () => {
    assert.equal(pageTitle('/privacy'), 'Privacy — Rung');
    assert.equal(pageTitle('/app/practice'), 'Practice — Rung');
  });
  it('uses the handle for public profiles', () => {
    assert.equal(pageTitle('/u/Khalid_Bin_Masud'), 'Khalid_Bin_Masud — Rung');
  });
  it('sanitises hostile handles', () => {
    assert.ok(!/[<>]/.test(pageTitle('/u/evil<script>')));
  });
  it('falls back to the default title', () => {
    assert.equal(pageTitle('/nope'), 'Rung — Codeforces Practice Planner');
  });
});

describe('pageDescription', () => {
  it('overrides content pages and defaults elsewhere', () => {
    assert.match(pageDescription('/privacy'), /public Codeforces API/);
    assert.equal(pageDescription('/login'), pageDescription('/'));
  });
});

describe('buildFaqJsonLd', () => {
  it('builds a valid FAQPage object', () => {
    const ld = buildFaqJsonLd([{ q: 'Q?', a: 'A.' }]);
    assert.equal(ld['@type'], 'FAQPage');
    const entities = ld.mainEntity as { '@type': string; name: string }[];
    assert.equal(entities.length, 1);
    assert.equal(entities[0].name, 'Q?');
  });
});

describe('FAQ JSON-LD drift guard', () => {
  it('index.html JSON-LD matches the EN FAQ in en.ts exactly', () => {
    const html = readFileSync(path.join(root, 'index.html'), 'utf-8');
    const m = html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/);
    assert.ok(m, 'no JSON-LD block in index.html');
    const served = JSON.parse(m[1]);
    const en = readFileSync(path.join(root, 'src', 'i18n', 'en.ts'), 'utf-8');
    const qs = [...en.matchAll(/faqQ(\d):\s*'((?:[^'\\]|\\.)*)'/gs)].map(
      (x) => [Number(x[1]), x[2]] as const,
    );
    const as = [...en.matchAll(/faqA(\d):\s*'((?:[^'\\]|\\.)*)'/gs)].map(
      (x) => [Number(x[1]), x[2]] as const,
    );
    assert.equal(qs.length, 6);
    assert.equal(as.length, 6);
    const faq = [1, 2, 3, 4, 5, 6].map((i) => ({
      q: qs.find(([n]) => n === i)![1],
      a: as.find(([n]) => n === i)![1],
    }));
    assert.deepEqual(served, buildFaqJsonLd(faq));
  });
  it('sitemap routes are the three content pages', () => {
    assert.deepEqual([...SITEMAP_ROUTES], ['/', '/privacy', '/terms']);
  });
});
