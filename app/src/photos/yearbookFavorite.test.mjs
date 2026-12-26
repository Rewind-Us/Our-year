import assert from 'node:assert/strict';
import test from 'node:test';
import { fillYearbookMonths } from './yearbookPicking.js';

const favorite = { id: 'heart' };
const ordinary = { id: 'plain' };
const score = async photo => ({ technical: 6, aesthetic: photo.id === 'plain' ? 9 : 6 });
const normal = async () => ({ category: 0, confidence: 0.99 });

async function choose(photos, overrides = {}) {
  const reads = [];
  const scored = [];
  const results = [];
  await fillYearbookMonths({
    confirmedMonths: new Set([1]),
    loadMonth: async month => month === 3 ? photos : [],
    loadScorer: async () => async photo => {
      scored.push(photo.id);
      return score(photo);
    },
    loadClassifier: async () => normal,
    rankLimit: 3,
    readFavorite: async photo => {
      reads.push(photo.id);
      return photo.id === favorite.id;
    },
    isCancelled: () => false,
    onMonth: (month, result) => results.push({ month, ...result }),
    ...overrides,
  });
  return { reads, scored, results, march: results.find(item => item.month === 3) };
}

test('즐겨찾기에서 대표사진을 찾으면 일반 사진 채점을 생략하고 캡처와 중복은 조회하지 않는다', async () => {
  const input = [ordinary, {id:'screen', mediaSubtypes:['screenshot']}, favorite, {id:'png', filename:'art.png'}, favorite];
  const { reads, scored, results, march } = await choose(input);
  assert.deepEqual(reads, ['plain', 'heart']);
  assert.deepEqual(scored, ['heart']);
  assert.equal(march.photo.id, 'heart');
  assert.deepEqual(march.candidates, [favorite]);
  assert.ok(!results.some(item => item.month === 1));
});

test('하트가 없는 달이나 하트 조회에 실패한 달은 전체 후보를 채점한다', async () => {
  for (const readFavorite of [undefined, async () => false, async () => { throw Error('denied'); }]) {
    const { march, scored } = await choose([favorite, ordinary], { readFavorite });
    assert.deepEqual(scored, ['heart', 'plain']);
    assert.equal(march.photo.id, 'plain');
  }
});

test('하트 화질 미달, 문서, 분류 실패 시 일반 후보를 한 번씩 확인한다', async () => {
  for (const reason of ['blur', 'document', 'error']) {
    const calls = [];
    const { march } = await choose([ordinary, favorite], {
      loadScorer: async () => async photo => {
        calls.push(photo.id);
        return reason === 'blur' && photo.id === 'heart' ? { technical: 2, aesthetic: 7 } : score(photo);
      },
      loadClassifier: async () => async photo => {
        if (photo.id === 'plain') return normal();
        if (reason === 'error') throw Error('classifier');
        return { category: 1, confidence: 0.99 };
      },
    });
    assert.equal(march.photo.id, 'plain');
    assert.deepEqual(calls, ['heart', 'plain']);
  }
});

test('전부 문서면 비우고, 분류가 모두 실패하면 기존 NIMA 보완을 표시한다', async () => {
  const input = [favorite, ordinary];
  const rejected = await choose(input, { loadClassifier: async () => async () => ({ category: 1, confidence: 0.99 }) });
  assert.equal(rejected.march.status, 'all_filtered');
  const failed = await choose(input, { loadClassifier: async () => async () => { throw Error('model'); } });
  assert.equal(failed.march.classifierUnavailable, true);
  assert.equal(failed.march.photo.id, 'heart');
});

test('즐겨찾기 조회 중 취소하면 다음 묶음을 읽거나 결과를 확정하지 않는다', async () => {
  let cancelled = false;
  let calls = 0;
  const outcome = await choose(Array.from({ length: 60 }, (_, id) => ({ id })), {
    readFavorite: async () => { calls++; cancelled = true; return true; },
    isCancelled: () => cancelled,
  });
  assert.equal(calls, 6);
  assert.deepEqual(outcome.scored, []);
  assert.equal(outcome.march, undefined);
});

test('같은 해라도 매달 따로 판단하고 조회하지 못한 사진은 일반 후보에 남긴다', async () => {
  const { results, scored } = await choose([], {
    loadMonth: async month => month === 3 ? [ordinary, favorite] : month === 11 ? [{id:'other'},ordinary] : [],
    readFavorite: async photo => {
      if (photo.id === 'plain') throw Error('missing');
      return photo.id === 'heart';
    },
  });
  assert.deepEqual(scored, ['heart','other','plain']);
  assert.deepEqual(results.filter(row=>row.photo).map(row=>row.photo.id), ['heart','plain']);
});
