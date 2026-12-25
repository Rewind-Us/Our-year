import test from 'node:test';
import assert from 'node:assert/strict';
import { sizedSource } from './sizedSource.js';

test('서버 사진에만 크기를 붙이고 토큰을 그대로 보내요', () => {
  assert.deepEqual(sizedSource('https://api.example/p/preview', 'Bearer t', 480), {
    uri: 'https://api.example/p/preview?width=480', headers: { Authorization: 'Bearer t' },
  });
  assert.deepEqual(sizedSource('https://api.example/p/preview', 'Bearer t'), {
    uri: 'https://api.example/p/preview', headers: { Authorization: 'Bearer t' },
  });
});

test('휴대폰 사진 주소는 바꾸지 않고, 사진이 없으면 null이에요', () => {
  assert.deepEqual(sizedSource('ph://ABC/L0/001', undefined, 480), { uri: 'ph://ABC/L0/001' });
  assert.equal(sizedSource(undefined, undefined, 480), null);
});
