/* Saved views parsing tests (node --test, no React/DOM needed). */
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  isSavedView,
  parseSavedViews,
  parseSavedViewsJson,
  type SavedView,
} from './savedViews.ts';

const valid: SavedView = {
  id: '1',
  name: 'Easy DP',
  tag: 'dp',
  minRating: '800',
  maxRating: '1200',
  hideSolved: true,
};

describe('isSavedView', () => {
  it('accepts a complete view', () => {
    assert.equal(isSavedView(valid), true);
  });

  it('rejects missing fields and wrong-typed fields', () => {
    assert.equal(isSavedView({ ...valid, name: undefined }), false);
    assert.equal(isSavedView({ ...valid, tag: 42 }), false);
    assert.equal(isSavedView({ ...valid, minRating: 800 }), false);
    assert.equal(isSavedView({ ...valid, maxRating: null }), false);
    assert.equal(isSavedView({ ...valid, hideSolved: 'yes' }), false);
    assert.equal(isSavedView(null), false);
    assert.equal(isSavedView('a view'), false);
  });
});

describe('parseSavedViews', () => {
  it('keeps valid views and drops invalid entries', () => {
    assert.deepEqual(
      parseSavedViews([valid, { ...valid, id: 7 }, { id: '2' }]),
      [valid],
    );
  });

  it('returns [] for non-array values', () => {
    assert.deepEqual(parseSavedViews({ id: '1' }), []);
    assert.deepEqual(parseSavedViews('not an array'), []);
    assert.deepEqual(parseSavedViews(null), []);
  });
});

describe('parseSavedViewsJson', () => {
  it('parses a stored array, keeping only valid views', () => {
    assert.deepEqual(
      parseSavedViewsJson(JSON.stringify([valid, { ...valid, name: 3 }])),
      [valid],
    );
  });

  it('returns [] for corrupted JSON, empty input and non-array JSON', () => {
    assert.deepEqual(parseSavedViewsJson('{not json'), []);
    assert.deepEqual(parseSavedViewsJson(''), []);
    assert.deepEqual(parseSavedViewsJson(null), []);
    assert.deepEqual(parseSavedViewsJson('{"id":"1"}'), []);
  });
});
