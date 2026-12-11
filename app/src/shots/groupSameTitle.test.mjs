import assert from 'node:assert/strict';
import test from 'node:test';
import { groupSameTitle } from './shotView.js';

const shot = (id, title, status = 'done') => ({ shot_id: id, display_title: title, status });

test('같은 제목 캡처를 한 칸으로 묶고 장수를 세요', () => {
  const cards = groupSameTitle([shot('a', '라면점빵'), shot('b', '우육미'), shot('c', '라면 점빵'), shot('d', '라면점빵')]);
  assert.deepEqual(cards.map((c) => [c.shot.shot_id, c.count]), [['a', 3], ['b', 1]]);
});

test('분석 중이거나 제목이 없는 캡처는 묶지 않아요', () => {
  const cards = groupSameTitle([shot('a', null), shot('b', null), shot('c', '반주', 'analyzing'), shot('d', '반주', 'analyzing')]);
  assert.equal(cards.length, 4);
});
