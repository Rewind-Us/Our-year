import assert from 'node:assert/strict';
import test from 'node:test';
import { coverShots } from './shotView.js';

const shot = (id, title, status = 'done') => ({ shot_id: id, display_title: title, status });
const ids = (shots) => shots.map((s) => s.shot_id);

test('같은 제목은 한 번만, 앞에서부터 두 장을 골라요', () => {
  assert.deepEqual(ids(coverShots([shot('a', '라면점빵'), shot('b', '라면 점빵'), shot('c', '우육미'), shot('d', '반주')])), ['a', 'c']);
});

test('분석이 끝난 캡처를 먼저 보여 줘요', () => {
  assert.deepEqual(ids(coverShots([shot('a', null, 'analyzing'), shot('b', '우육미'), shot('c', '반주')])), ['b', 'c']);
  assert.deepEqual(ids(coverShots([shot('a', null, 'queued'), shot('b', '우육미')])), ['b', 'a']);
});

test('캡처가 모자라면 있는 만큼만 돌려줘요', () => {
  assert.deepEqual(coverShots([]), []);
  assert.equal(coverShots([shot('a', '우육미')]).length, 1);
});
