import test from 'node:test';
import assert from 'node:assert/strict';
import { nextCandidateIndex } from './nextCandidate.js';

const list = (...done) => done.map((value, index) => ({ candidate_id: `c${index}`, done: value }));
const next = (items, id) => nextCandidateIndex(items, id, (item) => item.done);

test('이미 답한 후보는 건너뛰고 뒤에서 먼저 찾아요', () => {
  assert.equal(next(list(true, true, false), 'c0'), 2);
  assert.equal(next(list(false, true, true), 'c1'), 0);
});

test('모두 답했으면 넘어가지 않아요', () => {
  assert.equal(next(list(true, true), 'c1'), null);
  assert.equal(next(list(false), 'c0'), null);
});

test('답한 후보가 목록에서 빠졌으면 처음부터 찾아요', () => {
  assert.equal(next(list(true, false), 'gone'), 1);
});
