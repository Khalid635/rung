/* Batch 15 — Turnstile helper tests (node --test, no DOM needed). */
import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  TURNSTILE_SCRIPT_URL,
  resolveTurnstileSiteKey,
} from './turnstile.ts';

describe('resolveTurnstileSiteKey', () => {
  it('returns the key when set', () => {
    assert.equal(
      resolveTurnstileSiteKey({ VITE_TURNSTILE_SITE_KEY: '0xABC' }),
      '0xABC',
    );
  });
  it('returns null when missing', () => {
    assert.equal(resolveTurnstileSiteKey({}), null);
  });
  it('returns null for a blank key', () => {
    assert.equal(
      resolveTurnstileSiteKey({ VITE_TURNSTILE_SITE_KEY: '   ' }),
      null,
    );
  });
  it('trims surrounding whitespace', () => {
    assert.equal(
      resolveTurnstileSiteKey({ VITE_TURNSTILE_SITE_KEY: '  0xABC  ' }),
      '0xABC',
    );
  });
});

describe('TURNSTILE_SCRIPT_URL', () => {
  it('points at Cloudflare with explicit render', () => {
    assert.equal(
      TURNSTILE_SCRIPT_URL,
      'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit',
    );
  });
});
