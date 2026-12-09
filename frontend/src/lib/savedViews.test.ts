/* Unit tests for the saved-views parser (issue #5).
   Run with the project's own toolchain — Node 24 strips types, no
   extra runner needed: 'npm test' (node --test src/lib/savedViews.test.ts). */
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';

import {
  isSavedView,
  parseSavedViews,
  parseSavedViewsJson,
  type SavedView,
} from './savedViews.ts';

const view = (overrides: Partial<SavedView> = {}): SavedView => ({
  id: '1',
  name: 'Hard DP',
  tag: 'dp',
  minRating: '1200',
  maxRating: '1600',
  hideSolved: true,
  ...overrides,
});

describe('isSavedView', () => {
  it('accepts a view with the shape the app saves', () => {
    assert.equal(isSavedView(view()), true);
  });

  it('rejects a view with a missing or mistyped field', () => {
    assert.equal(isSavedView({ ...view(), hideSolved: 'yes' }), false);
    assert.equal(isSavedView({ ...view(), minRating: 1200 }), false);
    assert.equal(isSavedView({ name: 'x' }), false);
    assert.equal(isSavedView(null), false);
    assert.equal(isSavedView('nope'), false);
  });

  it('rejects a view with an empty id', () => {
    assert.equal(isSavedView(view({ id: '' })), false);
  });

  it('accepts a view with extra keys', () => {
    assert.equal(isSavedView({ ...view(), extra: 1 }), true);
  });
});

describe('parseSavedViews', () => {
  it('returns [] for null, undefined, and non-arrays', () => {
    assert.deepEqual(parseSavedViews(null), []);
    assert.deepEqual(parseSavedViews(undefined), []);
    assert.deepEqual(parseSavedViews('nope'), []);
    assert.deepEqual(parseSavedViews({ views: [] }), []);
  });

  it('keeps valid entries and drops malformed ones', () => {
    const bad = { ...view(), id: 'bad', hideSolved: 'yes' };
    assert.deepEqual(parseSavedViews([view(), bad, view({ id: '2' })]), [
      view(),
      view({ id: '2' }),
    ]);
  });

  it('returns [] for an array of only malformed entries', () => {
    assert.deepEqual(parseSavedViews([{ id: 1 }]), []);
  });
});

describe('parseSavedViewsJson', () => {
  it('returns [] for null and for invalid JSON', () => {
    assert.deepEqual(parseSavedViewsJson(null), []);
    assert.deepEqual(parseSavedViewsJson('{not json'), []);
  });

  it('parses a stored array of views', () => {
    assert.deepEqual(parseSavedViewsJson(JSON.stringify([view()])), [view()]);
  });

  it('drops malformed entries from a stored array', () => {
    const stored = JSON.stringify([view(), { id: 'bad' }]);
    assert.deepEqual(parseSavedViewsJson(stored), [view()]);
  });
});
