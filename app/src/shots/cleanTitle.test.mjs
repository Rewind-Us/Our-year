import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanTitle, titleCandidates } from './shotView.js';

test('짝 없는 괄호와 앞뒤 문장부호를 떼요', () => {
  assert.equal(cleanTitle('[Pokemon Christmas Tree'), 'Pokemon Christmas Tree');
  assert.equal(cleanTitle('라면점빵)'), '라면점빵');
  assert.equal(cleanTitle('[링크스페셜데이_Page 14] 뮤지컬<레베카>'), '[링크스페셜데이_Page 14] 뮤지컬<레베카>');
  assert.equal(cleanTitle('  - 오규원 · '), '오규원');
  assert.equal(cleanTitle(null), '');
});

test('글자가 두 개 미만인 후보는 빼고 겹치면 하나만 남겨요', () => {
  assert.deepEqual(
    titleCandidates({ title_candidates: ['[Pokemon Christmas Tree', 'Pokemon Christmas Tree', '이농식기', 'Q.'] }),
    ['Pokemon Christmas Tree', '이농식기'],
  );
});
