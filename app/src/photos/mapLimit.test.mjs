//   node --test src/photos/mapLimit.test.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import { mapLimit } from './mapLimit.js';

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test('keeps input order and never runs more than the limit at once', async () => {
  let running = 0;
  let peak = 0;
  const out = await mapLimit([30, 5, 20, 1, 10, 2], 3, async (ms, index) => {
    running += 1;
    peak = Math.max(peak, running);
    await wait(ms);
    running -= 1;
    return index;
  });
  assert.deepEqual(out, [0, 1, 2, 3, 4, 5]);
  assert.equal(peak, 3);
});

test('stops starting new work after a failure and throws the first error', async () => {
  const started = [];
  await assert.rejects(
    mapLimit([1, 2, 3, 4, 5, 6], 2, async (n) => {
      started.push(n);
      await wait(5);
      if (n === 2) throw new Error('upload failed');
      return n;
    }),
    /upload failed/,
  );
  assert.ok(started.length < 6);
});

test('empty list', async () => {
  assert.deepEqual(await mapLimit([], 4, async () => 1), []);
});
