import assert from 'node:assert/strict';
import test from 'node:test';
import { dayPickIds, groupByDay, spreadPick } from './dayPick.js';

test('groupByDay keeps order and splits by day', () => {
  const t = (d, h) => new Date(2026, 10, d, h).getTime();
  const days = groupByDay([
    { id: 'a', creationTime: t(14, 20) },
    { id: 'b', creationTime: t(14, 9) },
    { id: 'c', creationTime: t(3, 12) },
  ]);
  assert.deepEqual(days.map((d) => [d.day, d.photos.map((p) => p.id)]), [[14, ['a', 'b']], [3, ['c']]]);
});

test('spreadPick picks evenly and never more than asked', () => {
  const ids = Array.from({ length: 10 }, (_, i) => `p${i}`);
  assert.deepEqual(spreadPick(ids, 5), ['p0', 'p2', 'p4', 'p6', 'p8']);
  assert.deepEqual(spreadPick(ids, 20), ids);
  assert.deepEqual(spreadPick(ids, 0), []);
  assert.deepEqual(spreadPick(ids, -3), []);
});

test('dayPickIds fills only the room left under the limit', () => {
  const ids = Array.from({ length: 30 }, (_, i) => `p${i}`);
  assert.equal(dayPickIds(ids, { limit: 60, selectedCount: 50, alreadyInDay: 0 }).length, 10);
  assert.equal(dayPickIds(ids, { limit: 60, selectedCount: 50, alreadyInDay: 5 }).length, 15);
  assert.equal(dayPickIds(ids, { limit: 60, selectedCount: 0, alreadyInDay: 0 }).length, 30);
  assert.equal(dayPickIds(ids, { limit: null, selectedCount: 99, alreadyInDay: 0 }).length, 30);
  assert.equal(dayPickIds(ids, { limit: 60, selectedCount: 60, alreadyInDay: 0 }).length, 0);
});
