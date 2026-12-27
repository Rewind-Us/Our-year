import test from 'node:test';
import assert from 'node:assert/strict';
import { shotPollMs } from './shotView.js';

const done = (count) => Array.from({ length: count }, () => ({ status: 'done' }));

test('분석 중인 캡처가 없으면 다시 받지 않아요', () => {
  assert.equal(shotPollMs([]), 0);
  assert.equal(shotPollMs([...done(2), { status: 'failed' }]), 0);
});

test('분석 중이면 5초, 캡처가 300장을 넘으면 15초마다 받아요', () => {
  assert.equal(shotPollMs([{ status: 'queued' }]), 5000);
  assert.equal(shotPollMs([...done(299), { status: 'analyzing' }]), 5000);
  assert.equal(shotPollMs([...done(300), { status: 'analyzing' }]), 15000);
});
