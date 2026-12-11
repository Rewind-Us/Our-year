import assert from 'node:assert/strict';
import test from 'node:test';
import { isScreenshot, withoutScreenshots } from './screenshotFilter.js';

test('iOS screenshot 표시가 있는 사진만 캡처로 본다', () => {
  assert.equal(isScreenshot({ mediaSubtypes: ['screenshot'] }), true);
  assert.equal(isScreenshot({ mediaSubtypes: ['hdr', 'screenshot'] }), true);
  assert.equal(isScreenshot({ mediaSubtypes: ['livePhoto'] }), false);
  assert.equal(isScreenshot({ mediaSubtypes: [] }), false);
  assert.equal(isScreenshot({}), false);
});

test('이어북 자동 추천 후보에서 캡처를 빼고, 캡처만 있던 달은 비운다', () => {
  const months = [
    { month: 12, photos: [{ id: 'a', mediaSubtypes: ['screenshot'] }, { id: 'b', mediaSubtypes: [] }] },
    { month: 4, photos: [{ id: 'c', mediaSubtypes: ['screenshot'] }] },
  ];
  assert.deepEqual(withoutScreenshots(months), [{ month: 12, photos: [{ id: 'b', mediaSubtypes: [] }] }]);
});
