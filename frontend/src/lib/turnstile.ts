/* Cloudflare Turnstile helpers (Batch 15). Pure functions -- no DOM,
   no import.meta -- so they run under `node --test`. */

/** Official Turnstile JS API (explicit render mode). */
export const TURNSTILE_SCRIPT_URL =
  'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

/** The site key the widget renders with, or null when unconfigured.
 * Trims whitespace so a pasted key with a stray space still works.
 * The caller passes `import.meta.env`; tests pass a plain object. */
export function resolveTurnstileSiteKey(
  env: Record<string, string | undefined>,
): string | null {
  const key = env.VITE_TURNSTILE_SITE_KEY?.trim();
  return key ? key : null;
}
