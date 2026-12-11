import assert from 'node:assert/strict';
import { test } from 'node:test';
import { tabReset, tabSwitchOptions } from './tabSwitch.js';

test('탭으로 연 화면은 애니메이션 없이 바뀐다', () => {
  const state = tabReset('Shots');
  assert.equal(state.index, 0);
  assert.equal(state.routes[0].name, 'Shots');
  assert.deepEqual(tabSwitchOptions(state.routes[0].params), { animation: 'none' });
});

test('다른 길로 연 화면은 원래 애니메이션을 쓴다', () => {
  assert.deepEqual(tabSwitchOptions(undefined), {});
  assert.deepEqual(tabSwitchOptions({ roomId: 'r1' }), {});
});
