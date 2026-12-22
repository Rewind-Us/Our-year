import test from 'node:test';
import assert from 'node:assert/strict';
import { hiddenShotsNote } from './shotView.js';

test('보이는 캡처가 하나도 없으면 모두 숨겼다고 알려 줘요', () => {
  assert.match(hiddenShotsNote(0), /모두 숨겨 뒀어요/);
  assert.doesNotMatch(hiddenShotsNote(3), /모두/);
  assert.match(hiddenShotsNote(3), /되돌릴 수 있어요/);
});
