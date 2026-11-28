/* Unit tests for selectTopicBars (Batch 11).
   Fixture is the live tag order for the real user (11 tags, backend
   order: shortest paths, graphs, greedy, math, strings, implementation,
   brute force, *special, dsu, trees, data structures). The old top-8
   slice dropped dsu/trees/data structures; this locks in that every
   tag survives. Run with `npm test` (node --test). */
import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { selectTopicBars } from './topicBars.ts';
import type { TagStrength } from '../api/types';

function tag(
  name: string,
  attempted: number,
  solved: number,
  acceptance: number,
): TagStrength {
  return {
    tag: name,
    attempted,
    solved,
    acceptance,
    avg_wrong_attempts: 0,
    last_solve: null,
    weak: false,
  };
}

// Live backend order (services.tag_stats, user 5, 2026-11-28).
const LIVE_TAGS: TagStrength[] = [
  tag('shortest paths', 1, 0, 0.0),
  tag('graphs', 2, 1, 0.5),
  tag('greedy', 5, 5, 1.0),
  tag('math', 4, 4, 1.0),
  tag('strings', 2, 2, 1.0),
  tag('implementation', 2, 2, 1.0),
  tag('brute force', 2, 2, 1.0),
  tag('*special', 1, 1, 1.0),
  tag('dsu', 1, 1, 1.0),
  tag('trees', 1, 1, 1.0),
  tag('data structures', 1, 1, 1.0),
];

describe('selectTopicBars', () => {
  it('shows every tag -- no top-8 cutoff drops dsu/trees/data structures', () => {
    const out = selectTopicBars(LIVE_TAGS);
    assert.equal(out.length, 11);
    const names = out.map((t) => t.tag);
    for (const missing of ['dsu', 'trees', 'data structures']) {
      assert.ok(names.includes(missing), `${missing} must be shown`);
    }
    // Shortest paths really is 0% (its bar is invisible, not ~100%).
    const sp = out.find((t) => t.tag === 'shortest paths');
    assert.equal(sp?.acceptance, 0);
  });

  it('orders most-attempted first, ties keep the backend order', () => {
    const out = selectTopicBars(LIVE_TAGS).map((t) => t.tag);
    assert.deepEqual(out, [
      'greedy',
      'math',
      'graphs',
      'strings',
      'implementation',
      'brute force',
      'shortest paths',
      '*special',
      'dsu',
      'trees',
      'data structures',
    ]);
  });

  it('does not mutate the input array', () => {
    const input = [...LIVE_TAGS];
    selectTopicBars(input);
    assert.deepEqual(
      input.map((t) => t.tag),
      LIVE_TAGS.map((t) => t.tag),
    );
  });

  it('empty input stays empty', () => {
    assert.deepEqual(selectTopicBars([]), []);
  });
});
