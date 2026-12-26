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
    loadClassifier: async () => async ({ id }) => {
      detected.push(id);
      return { category: 0, confidence: 0.8 };
    },
    pickFallback: () => assert.fail('NIMA가 반환한 화질 미달을 다른 사진으로 채우지 않는다'),
    onMonth: (month, result) => results.set(month, result),
    isCancelled: () => false,
  });
  assert.equal(modelLoads, 1);
  assert.deepEqual(calls, [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  assert.deepEqual(detected, ['4']);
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

test('화질과 분류를 통과한 사진을 미적 점수 순으로 최대 세 장 추천한다', async () => {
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
  }, () => false, undefined, { classify: async ({ id }) => ({ category: id === 'scenery' ? 4 : 0, confidence: 0.8 }), rankLimit: 3 });
  assert.equal(result.photo.id, 'b');
  assert.deepEqual(result.candidates.map(({ id }) => id), ['b', 'a', 'c']);
  assert.ok(evaluated.includes('scenery'));
});

test('스크린샷과 저장 이미지를 채점 전에 빼고 상위 통과 후보에서 멈춘다', async () => {
  const photos = [{id:'capture',mediaSubtypes:['screenshot']},{id:'saved',filename:'a.PNG'},
    ...['a','b','c','d'].map(id=>({id}))];
  const scored = [], checked = [];
  const result = await pickYearbookPhoto(photos, async ({id}) => {
    scored.push(id);
    return {technical:4, aesthetic:7};
  }, () => false, undefined, {classify:async ({id}) => {
    checked.push(id);
    return {category:id==='a'?1:4,confidence:id==='c'?.4899:.49};
  }});
  assert.deepEqual(scored,['a','b','c','d']);
  assert.deepEqual(checked,['a','b','c']);
  assert.equal(result.photo.id,'c');
});

test('모두 제외되면 비우고, 분류에 실패하면 차순위나 NIMA 순위로 보완한다', async () => {
  const run = classify => pickYearbookPhoto([{id:'a'},{id:'b'}],async()=>({technical:5,aesthetic:6}),
    ()=>false,undefined,{classify});
  assert.equal((await run(async()=>({category:6,confidence:.45}))).status,'all_filtered');
  assert.deepEqual(await run(async()=>({category:0,confidence:NaN})),
    {status:'recommended',photo:{id:'a'},classifierUnavailable:true});
  const partly = await run(async ({id})=>{
    if (id==='b') throw Error('model');
    return {category:1,confidence:.9};
  });
  assert.deepEqual(partly,{status:'recommended',photo:{id:'b'},classifierUnavailable:true});
  assert.equal((await run(async ({id})=>{
    if (id==='a') throw Error('read');
    return {category:0,confidence:.7};
  })).photo.id,'b');
});

test('분류 중 취소하면 후보를 확정하지 않는다', async () => {
  let stopped=false;
  const result=await pickYearbookPhoto([{id:'a'}],async()=>({technical:5,aesthetic:7}),()=>stopped,
    undefined,{classify:async()=>{stopped=true;return {category:0,confidence:.9};}});
  assert.equal(result,null);
});

test('분류 모델을 불러오지 못하면 NIMA 단독 사용을 표시한다', async () => {
  let result;
  await fillYearbookMonths({confirmedMonths:new Set(),loadMonth:async()=>[{id:'a'}],
    loadScorer:async()=>async()=>({technical:5,aesthetic:7}),loadClassifier:async()=>null,
    onMonth:(_,r)=>{result=r;},isCancelled:()=>!!result});
  assert.equal(result.photo.id,'a');
  assert.equal(result.classifierUnavailable,true);
});
