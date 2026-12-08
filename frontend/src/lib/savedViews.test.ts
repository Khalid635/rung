import { describe, expect, it } from 'vitest';

import {
  MAX_SAVED_VIEWS,
  parseSavedViews,
  serializeSavedViews,
  upsertSavedView,
  type SavedView,
} from './savedViews.ts';

const view = (overrides: Partial<SavedView> = {}): SavedView => ({
  id: 'all',
  label: 'All',
  filters: {},
  sort: 'newest',
  ...overrides,
});

describe('parseSavedViews', () => {
  it('returns [] for null, undefined, and junk', () => {
    expect(parseSavedViews(null)).toEqual([]);
    expect(parseSavedViews(undefined)).toEqual([]);
    expect(parseSavedViews('nope')).toEqual([]);
    expect(parseSavedViews({ version: 99, views: [] })).toEqual([]);
  });

  it('parses the versioned storage shape', () => {
    expect(parseSavedViews({ version: 1, views: [view()] })).toEqual([view()]);
  });

  it('parses the legacy bare-array shape', () => {
    expect(parseSavedViews([view({ id: 'x' })])).toEqual([view({ id: 'x' })]);
  });

  it('drops invalid entries instead of throwing', () => {
    expect(parseSavedViews([{ id: '', label: 'x', filters: {}, sort: 'newest' }])).toEqual(
      [],
    );
    expect(parseSavedViews({ version: 1, views: 'not-an-array' })).toEqual([]);
  });

  it('rejects unknown keys and wrong value types', () => {
    expect(parseSavedViews([view({ extra: 1 } as never)])).toEqual([]);
    expect(parseSavedViews([view({ filters: 'x' } as never)])).toEqual([]);
  });
});

describe('serializeSavedViews / upsertSavedView', () => {
  it('round-trips through the versioned shape', () => {
    const stored = serializeSavedViews([view()]);
    expect(stored).toEqual({ version: 1, views: [view()] });
    expect(parseSavedViews(stored)).toEqual([view()]);
  });

  it('replaces a view with the same id and caps the list', () => {
    const views = Array.from({ length: MAX_SAVED_VIEWS }, (_, i) => view({ id: `v${i}` }));
    const replaced = upsertSavedView(views, view({ id: 'v0', label: 'Updated' }));
    expect(replaced).toHaveLength(MAX_SAVED_VIEWS);
    expect(replaced.find((item) => item.id === 'v0')?.label).toBe('Updated');
    const overflow = upsertSavedView(replaced, view({ id: 'new' }));
    expect(overflow).toHaveLength(MAX_SAVED_VIEWS);
    expect(overflow.some((item) => item.id === 'new')).toBe(true);
  });
});
