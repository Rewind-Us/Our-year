import test from 'node:test';
import assert from 'node:assert/strict';
import { previewSources } from './shotPreview.js';

const options = { apiUrl: 'https://api.test', authorization: 'Bearer t', library: true };
const image = { shot_id: 's1', client_shot_id: 'ABC/L0/001', preview_url: '/shots/s1/preview' };
const text = { ...image, preview_url: null };
const server = { uri: 'https://api.test/shots/s1/preview', headers: { Authorization: 'Bearer t' } };

test('휴대폰 사진첩을 먼저 보고, 없으면 서버 이미지를 봐요', () => {
  assert.deepEqual(previewSources(image, options), [{ uri: 'ph://ABC/L0/001' }, server]);
});

test('글자만 올린 캡처는 사진첩에서만 찾아요', () => {
  assert.deepEqual(previewSources(text, options), [{ uri: 'ph://ABC/L0/001' }]);
  assert.deepEqual(previewSources(text, { ...options, library: false }), []);
});

test('웹이나 로그인 정보가 없을 때는 볼 수 있는 것만 돌려줘요', () => {
  assert.deepEqual(previewSources(image, { ...options, library: false }), [server]);
  assert.deepEqual(previewSources(image, { ...options, authorization: undefined }), [{ uri: 'ph://ABC/L0/001' }]);
});

test('목록 썸네일은 서버에 작은 크기로 달라고 해요', () => {
  const [, small] = previewSources(image, { ...options, width: 360 });
  assert.equal(small.uri, 'https://api.test/shots/s1/preview?width=360');
});

test('서버가 준 다른 주소로는 로그인 토큰을 보내지 않아요', () => {
  assert.deepEqual(previewSources({ ...image, preview_url: 'https://evil.test/x' }, { ...options, library: false }), []);
});
