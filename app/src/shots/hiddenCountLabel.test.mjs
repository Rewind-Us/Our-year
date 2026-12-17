import test from 'node:test';
import assert from 'node:assert/strict';
import { hiddenCountLabel } from './shotView.js';

test('전체 수를 알면 첫 페이지 수가 아니라 전체에서 되돌린 수를 뺀 값을 보여 줘요', () => {
  assert.equal(hiddenCountLabel({ total: 114, restored: 0, loadedCount: 30, hasMore: true }), '114장을 숨겨 뒀어요.');
  assert.equal(hiddenCountLabel({ total: 114, restored: 2, loadedCount: 28, hasMore: true }), '112장을 숨겨 뒀어요.');
  assert.equal(hiddenCountLabel({ total: 1, restored: 1, loadedCount: 0, hasMore: false }), undefined);
});

test('전체 수를 모르면 받은 만큼 세고 더 있으면 넘게를 붙여요', () => {
  assert.equal(hiddenCountLabel({ total: undefined, restored: 0, loadedCount: 30, hasMore: true }), '30장 넘게 숨겨 뒀어요.');
  assert.equal(hiddenCountLabel({ total: undefined, restored: 0, loadedCount: 5, hasMore: false }), '5장을 숨겨 뒀어요.');
  assert.equal(hiddenCountLabel({ total: undefined, restored: 0, loadedCount: 0, hasMore: false }), undefined);
});
