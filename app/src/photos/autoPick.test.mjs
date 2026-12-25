import assert from 'node:assert/strict';
import test from 'node:test';
import { photoMinutes, rankByMinutes, rankPhotos } from './autoPick.js';

const at = (month, day, hour, minute = 0, second = 0) => new Date(2026, month - 1, day, hour, minute, second).getTime();
const photo = (id, creationTime, extra) => ({ id, creationTime, ...extra });
const outing = (name, month, day, from, count, every = 10) =>
  Array.from({ length: count }, (_, i) => photo(`${name}${i}`, at(month, day, from, i * every)));

test('60장이 한 외출이나 최근 사진에 몰리지 않아요', () => {
  const year = [];
  for (let month = 1; month <= 12; month += 1) {
    year.push(...outing(`${month}a`, month, 7, 18, 12), ...outing(`${month}b`, month, 21, 12, 12));
  }
  year.push(...outing('여행', 12, 12, 9, 60, 5));
  const picked = rankPhotos(year).slice(0, 60);
  const byId = new Map(year.map((p) => [p.id, new Date(p.creationTime)]));
  assert.equal(new Set(picked.map((id) => byId.get(id).getMonth())).size, 12);
  assert.ok(picked.filter((id) => id.startsWith('여행')).length <= 6);
});

test('연사는 한 장으로 세고 화면 캡처, 저장한 그림, 시각 없는 사진은 빼요', () => {
  const burst = Array.from({ length: 30 }, (_, i) => photo(`b${i}`, at(5, 2, 19, 0, i)));
  const ranked = rankPhotos([
    ...burst,
    photo('shot', at(5, 2, 19, 30), { mediaSubtypes: ['screenshot'] }),
    photo('saved', at(5, 2, 19, 30), { filename: 'a.PNG' }),
    photo('none', 0),
    photo('missing', undefined),
    photo('camera', at(5, 2, 19, 40), { filename: 'IMG_1.HEIC' }),
  ]);
  assert.equal(ranked.length, 2);
  assert.ok(ranked.includes('camera'));
});

test('같은 저녁에 있던 두 사람이 찍은 때가 달라도 첫 장은 서로 가까운 시각이에요', () => {
  const mine = [17, 18, 19, 20, 21].flatMap((h) => outing(`m${h}`, 6, 13, h, 3, 9));
  const friend = [18, 19, 22].flatMap((h) => outing(`f${h}`, 6, 13, h, 2, 13));
  const time = new Map([...mine, ...friend].map((p) => [p.id, p.creationTime]));
  assert.ok(Math.abs(time.get(rankPhotos(mine)[0]) - time.get(rankPhotos(friend)[0])) <= 30 * 60 * 1000);
});

test('들어온 순서가 달라도 같은 결과를 내요', () => {
  const photos = [...outing('a', 3, 7, 12, 8), ...outing('b', 3, 10, 18, 8), ...outing('c', 4, 4, 18, 8)];
  assert.deepEqual(rankPhotos([...photos].reverse()), rankPhotos(photos));
  assert.deepEqual(rankPhotos([]), []);
});

test('보낼 시각은 카메라 사진의 분만, 겹치지 않게 보내요', () => {
  const minute = at(5, 3, 19, 10) / 60000;
  const photos = [
    photo('b', at(5, 3, 19, 10, 40)), photo('a', at(5, 3, 19, 10, 5)), photo('c', at(5, 3, 19, 12)),
    photo('캡처', at(5, 3, 20), { mediaSubtypes: ['screenshot'] }), photo('시각 없음', 0),
  ];
  assert.deepEqual(photoMinutes(photos), [minute, minute + 2]);
});

test('겹친 시각 순서대로 사진을 한 장씩 골라요', () => {
  const minute = at(5, 3, 19, 10) / 60000;
  const photos = [
    photo('a', at(5, 3, 19, 10, 5)), photo('b', at(5, 3, 19, 10, 20)), photo('c', at(5, 3, 19, 10, 40)),
    photo('d', at(6, 7, 13)), photo('e', at(8, 1, 9)),
  ];
  assert.deepEqual(rankByMinutes(photos, [at(6, 7, 13) / 60000, minute, minute + 99]), ['d', 'b']);
  assert.deepEqual(rankByMinutes(photos, []), []);
});
