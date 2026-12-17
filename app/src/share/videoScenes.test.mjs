import assert from 'node:assert/strict';
import test from 'node:test';
import { sceneSources, videoScenes } from './videoScenes.js';

const pages = (count) => Array.from({ length: count }, (_, i) => ({ month: i + 1, uri: `file:///${i}.jpg` }));
const total = (scenes) => scenes.reduce((sum, s) => sum + s.seconds, 0);

test('표지, 달마다 한 장면, 끝 장면', () => {
  const scenes = videoScenes(pages(12), { year: 2026, title: '민지의 올해' });
  assert.equal(scenes.length, 14);
  assert.equal(scenes[0].kind, 'cover');
  assert.equal(scenes.at(-1).kind, 'end');
  assert.ok(total(scenes) >= 15 && total(scenes) <= 30.5);
});

test('사진이 적어도 15초 가까이, 사진 없는 달은 건너뛰어요', () => {
  const scenes = videoScenes([...pages(2), { month: 5 }], { year: 2026, title: 't' });
  assert.equal(scenes.length, 4);
  assert.ok(total(scenes) >= 14.9);
});

test('사진이 하나도 없으면 영상이 없어요', () => {
  assert.deepEqual(videoScenes([], { year: 2026, title: 't' }), []);
});

test('잇기로 바꾼 달은 두 사진을 기다려요', () => {
  const [, scene] = videoScenes([{ month: 3, uri: 'a', friendUri: { uri: 'b' } }], { year: 2026, title: 't' });
  assert.equal(sceneSources(scene).length, 2);
});
