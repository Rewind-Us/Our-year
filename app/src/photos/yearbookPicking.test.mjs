import assert from 'node:assert/strict';
import test from 'node:test';
import { selectedGalleryPhotos } from './gallerySelection.js';
import { fillYearbookMonths, meanNimaRating, pickYearbookPhoto } from './yearbookPicking.js';

test('1,485장 전체 평가에서 한 장을 읽지 못해도 12개월 추천을 완료한다', async () => {
  const months = Array.from({ length: 12 }, () => []);
  for (let id = 0; id < 1485; id++) months[id % 12].push({ id: String(id) });
  const results = [];
  let attempted = 0;
  await fillYearbookMonths({
    confirmedMonths: new Set(),
    loadMonth: async (month) => months[month - 1],
    loadScorer: async () => async ({ id }) => {
      if (id === '743') throw Error('Unavailable photo');
      return { technical: 6, aesthetic: 7 };
    },
    pickFallback: () => assert.fail('Scorer was available'),
    onMonth: (month, result) => results.push({ month, ...result }),
    onPhotoDone: () => { attempted++; },
    isCancelled: () => false,
  });
  assert.equal(attempted, 1485);
  assert.equal(results.length, 12);
  assert.ok(results.every(({ status }) => status === 'recommended'));
});

test('한 번 누른 105장 선택은 접근 가능한 식별자와 촬영일만 넘긴다', () => {
  const photos = Array.from({ length: 108 }, (_, i) => ({
    id: String(i), uri: `ph://${i}`, creationTime: new Date(2026, i % 12, 1).getTime(),
    location: { latitude: 1, longitude: 2 },
  }));
  const ids = new Set(photos.slice(1, 106).map((photo) => photo.id));
  ids.add('revoked');
  const result = selectedGalleryPhotos(photos, ids);
  assert.equal(result.selectedCount, 105);
  assert.deepEqual(result.photos, photos.slice(1, 106).map(({ id, uri, creationTime }) => ({ id, uri, creationTime })));
  assert.deepEqual(selectedGalleryPhotos(photos, new Set()), { photos: [], selectedCount: 0 });
});

test('NIMA 확률을 1~10점 평균으로 바꾸고 잘못된 텐서를 거절한다', () => {
  const output = new Float32Array(10);
  output[1] = 0.25;
  output[5] = 0.75;
  assert.equal(meanNimaRating(output.buffer), 5);
  output[5] = 0.5;
  assert.throws(() => meanNimaRating(output.buffer), /sum/);
  assert.throws(() => meanNimaRating(new Float32Array(3).buffer), /ten/);
});

test('화질은 4점 통과에만 쓰고 미적 점수 동점은 사진 ID로 정한다', async () => {
  const scores = {
    blurred: { technical: 3.99, aesthetic: 9 },
    sharp: { technical: 7, aesthetic: 5 },
    beauty: { technical: 4, aesthetic: 7 },
    tie: { technical: 9, aesthetic: 7 },
  };
  const photos = ['blurred', 'tie', 'beauty', 'beauty', 'sharp', 'unreadable'].map((id) => ({ id }));
  const assessed = [];
  const result = await pickYearbookPhoto(photos, async ({ id }) => {
    assessed.push(id);
    if (!scores[id]) throw new Error('no local image');
    return scores[id];
  }, () => false);
  assert.deepEqual(result, { status: 'recommended', photo: { id: 'beauty' } });
  assert.equal(assessed.filter((id) => id === 'beauty').length, 1);
});

test('화질을 통과한 인물컷이 있으면 나머지 사진은 NIMA에 넘기지 않는다', async () => {
  const photos = [{ id: 'menu' }, { id: 'friend' }, { id: 'other-person' }];
  const scored = [];
  const winner = await pickYearbookPhoto(photos, async ({ id }) => {
    scored.push(id);
    return { technical: 5, aesthetic: id === 'friend' ? 7 : 5 };
  }, () => false, undefined, {
    detectPerson: async ({ id }) => id !== 'menu',
  });
  assert.deepEqual(scored, ['friend', 'other-person']);
  assert.deepEqual(winner, { status: 'recommended', photo: photos[1] });
});

test('인물컷이 화질 미달이면 사람 우선만 나머지 사진을 평가한다', async () => {
  const photos = [{ id: 'landscape' }, { id: 'blurred-person' }, { id: 'could-not-detect' }];
  const scored = [];
  const score = async ({ id }) => {
    scored.push(id);
    return { technical: id === 'landscape' ? 5 : 3.99, aesthetic: 7 };
  };
  const detectPerson = async ({ id }) => {
    if (id === 'could-not-detect') throw Error('Photo is unavailable');
    return id === 'blurred-person';
  };
  const only = await pickYearbookPhoto(photos, score, () => false, undefined, { detectPerson, peopleOnly: true });
  assert.deepEqual(only, { status: 'below_quality_threshold' });
  assert.deepEqual(scored, ['blurred-person']);
  scored.length = 0;
  const priority = await pickYearbookPhoto(photos, score, () => false, undefined, { detectPerson });
  assert.deepEqual(priority, { status: 'recommended', photo: photos[0] });
  assert.deepEqual(scored, ['blurred-person', 'landscape', 'could-not-detect']);
});

test('인물컷이 한 장도 없는 달은 사람만 모드에서 비워 둔다', async () => {
  const result = await pickYearbookPhoto([{ id: 'landscape' }],
    async () => assert.fail('Person-only mode should skip NIMA'), () => false, undefined,
    { detectPerson: async () => false, peopleOnly: true });
  assert.deepEqual(result, { status: 'no_people' });
});

test('잇기 확정 월을 조회하지 않고 실패, 화질 미달, 빈 달을 구분한다', async () => {
  const calls = [];
  const results = new Map();
  let modelLoads = 0;
  const detected = [];
  await fillYearbookMonths({
    confirmedMonths: new Set([1]),
    loadMonth: async (month) => {
      calls.push(month);
      return month <= 4 ? [{ id: String(month) }] : [];
    },
    loadScorer: async () => {
      modelLoads += 1;
      return async ({ id }) => {
        if (id === '3') throw new Error('no local image');
        return { technical: id === '2' ? 3 : 6, aesthetic: 5 };
      };
    },
    loadPersonDetector: async () => async ({ id }) => {
      detected.push(id);
      return true;
    },
    pickFallback: () => assert.fail('NIMA가 반환한 화질 미달을 다른 사진으로 채우지 않는다'),
    onMonth: (month, result) => results.set(month, result),
    isCancelled: () => false,
  });
  assert.equal(modelLoads, 1);
  assert.deepEqual(calls, [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  assert.deepEqual(detected, ['2', '3', '4']);
  assert.equal(results.get(2).status, 'below_quality_threshold');
  assert.equal(results.get(3).status, 'unavailable');
  assert.deepEqual(results.get(4), { status: 'recommended', photo: { id: '4' } });
  assert.equal(results.get(5).status, 'no_photos');
});

test('모델이 없으면 기존 규칙을 쓰고 화면이 닫히면 다음 달 조회를 멈춘다', async () => {
  const calls = [];
  let result;
  await fillYearbookMonths({
    confirmedMonths: new Set(),
    loadMonth: async (month) => {
      calls.push(month);
      return [{ id: 'legacy-choice' }];
    },
    loadScorer: async () => null,
    pickFallback: (photos) => photos[0],
    onMonth: (_month, choice) => { result = choice; },
    isCancelled: () => Boolean(result),
  });
  assert.deepEqual(calls, [1]);
  assert.deepEqual(result, { status: 'fallback', photo: { id: 'legacy-choice' } });
});

test('화질을 통과한 인물컷을 미적 점수 순으로 최대 세 장 추천한다', async () => {
  const ratings = {
    blurred: { technical: 3, aesthetic: 10 },
    scenery: { technical: 8, aesthetic: 10 },
    c: { technical: 7, aesthetic: 8 },
    a: { technical: 4, aesthetic: 8 },
    b: { technical: 5, aesthetic: 9 },
    d: { technical: 9, aesthetic: 6 },
  };
  const photos = Object.keys(ratings).map((id) => ({ id }));
  const evaluated = [];
  const result = await pickYearbookPhoto(photos, async ({ id }) => {
    evaluated.push(id);
    return ratings[id];
  }, () => false, undefined, { detectPerson: async ({ id }) => id !== 'scenery', rankLimit: 3 });
  assert.equal(result.photo.id, 'b');
  assert.deepEqual(result.candidates.map(({ id }) => id), ['b', 'a', 'c']);
  assert.ok(!evaluated.includes('scenery'));
});
