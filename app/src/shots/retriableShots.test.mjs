import test from 'node:test';
import assert from 'node:assert/strict';
import { retriableShots } from './shotView.js';

const shots = [
  { shot_id: 'image', status: 'failed', preview_url: '/shots/image/preview' },
  { shot_id: 'text', status: 'failed', preview_url: null },
  { shot_id: 'done', status: 'done', preview_url: null },
  { shot_id: 'queued', status: 'queued', preview_url: '/shots/queued/preview' },
];
const ids = (canReadText) => retriableShots(shots, canReadText).map((shot) => shot.shot_id);

test('글자를 읽는 휴대폰은 실패한 캡처를 모두 다시 분석할 수 있어요', () => {
  assert.deepEqual(ids(true), ['image', 'text']);
});

test('글자를 못 읽으면 서버에 이미지가 남은 캡처만 다시 분석해요', () => {
  assert.deepEqual(ids(false), ['image']);
});
