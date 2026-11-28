/* SEO helpers — Batch 13.
 *
 * Canonical host is https://rung-cp.vercel.app. Two production domains serve
 * the same site (rung-cp + cp-compass-phi); every page canonicalises to rung-cp.
 */
import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';

export const CANONICAL_BASE = 'https://rung-cp.vercel.app';

export const DEFAULT_TITLE = 'Rung — Codeforces Practice Planner';
export const DEFAULT_DESCRIPTION =
  'Rung — your Codeforces data tells you what to practice today, which topic is weak, and what to revise.';

/** Routes listed in public/sitemap.xml (content pages only). */
export const SITEMAP_ROUTES = ['/', '/privacy', '/terms'] as const;

export function canonicalFor(pathname: string): string {
  let p = pathname.split(/[?#]/)[0] || '/';
  if (!p.startsWith('/')) p = '/' + p;
  if (p.length > 1 && p.endsWith('/')) p = p.slice(0, -1);
  return CANONICAL_BASE + p;
}

const TITLES: Record<string, string> = {
  '/': DEFAULT_TITLE,
  '/privacy': 'Privacy — Rung',
  '/terms': 'Terms — Rung',
  '/login': 'Log in — Rung',
  '/register': 'Create account — Rung',
  '/demo': 'Demo — Rung',
  '/app': 'Dashboard — Rung',
  '/app/practice': 'Practice — Rung',
  '/app/revision': 'Revision — Rung',
  '/app/analytics': 'Analytics — Rung',
  '/app/calendar': 'Calendar — Rung',
  '/app/reports/weekly': 'Weekly report — Rung',
  '/app/postmortems': 'Post-mortems — Rung',
  '/app/compare': 'Compare — Rung',
  '/app/settings': 'Settings — Rung',
};

const DESCRIPTIONS: Record<string, string> = {
  '/privacy':
    'How Rung handles your data: what is stored, what comes from the public Codeforces API, and how to export or delete everything.',
  '/terms': 'Terms of use for Rung, the Codeforces practice planner.',
};

function sanitizeHandle(handle: string): string {
  let decoded = handle;
  try {
    decoded = decodeURIComponent(handle);
  } catch {
    decoded = handle;
  }
  return decoded.replace(/[^A-Za-z0-9_.-]/g, '').slice(0, 32) || 'profile';
}

export function pageTitle(pathname: string): string {
  const p = pathname.split(/[?#]/)[0] || '/';
  if (TITLES[p]) return TITLES[p];
  const m = p.match(/^\/u\/([^/]+)$/);
  if (m) return `${sanitizeHandle(m[1])} — Rung`;
  if (p.startsWith('/app/postmortems/')) return 'Post-mortem — Rung';
  if (p.startsWith('/app/problems/')) return 'Problem — Rung';
  if (p.startsWith('/demo/')) return 'Demo — Rung';
  return DEFAULT_TITLE;
}

export function pageDescription(pathname: string): string {
  const p = pathname.split(/[?#]/)[0] || '/';
  return DESCRIPTIONS[p] ?? DEFAULT_DESCRIPTION;
}

export interface FaqPair {
  q: string;
  a: string;
}

export function buildFaqJsonLd(faq: FaqPair[]): Record<string, unknown> {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: faq.map(({ q, a }) => ({
      '@type': 'Question',
      name: q,
      acceptedAnswer: { '@type': 'Answer', text: a },
    })),
  };
}

/** Keeps <title>, the canonical link and the meta description in sync with the route. */
export function useSeoHead(): void {
  const { pathname } = useLocation();
  useEffect(() => {
    document.title = pageTitle(pathname);
    let link = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (!link) {
      link = document.createElement('link');
      link.rel = 'canonical';
      document.head.appendChild(link);
    }
    link.href = canonicalFor(pathname);
    const meta = document.querySelector<HTMLMetaElement>('meta[name="description"]');
    if (meta) meta.content = pageDescription(pathname);
  }, [pathname]);
}
