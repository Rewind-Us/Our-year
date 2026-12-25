import assert from 'node:assert/strict';
import test from 'node:test';
import {
  EMPTY_SELECTION, addPhotos, dayKey, fillSelection, isSelected, keepAvailable, libraryRows, pickedRows, removePhotos, selectedCount,
} from './photoSelection.js';

// 하루에 두 장씩 10일. p0, p1은 1일, p2, p3은 2일...
const photos = Array.from({ length: 20 }, (_, i) => ({ id: `p${i}`, creationTime: new Date(2026, 4, 1 + Math.floor(i / 2), 12, i % 2).getTime() }));
const ranked = photos.map(({ id }) => id);
const dayOf = new Map(photos.map((p) => [p.id, dayKey(p.creationTime)]));
const fill = (state, options) => fillSelection(state, ranked, dayOf, { limit: 6, ...options });
const ids = (set) => [...set].sort();

test('한도만큼 순서대로 채워요', () => {
  assert.deepEqual(ids(fill(EMPTY_SELECTION).auto), ['p0', 'p1', 'p2', 'p3', 'p4', 'p5']);
  assert.equal(selectedCount(fill(EMPTY_SELECTION, { limit: null })), 20);
});

test('한도가 찬 뒤 사진을 더하면 앱이 고른 뒤 순서 사진이 빠지고 내가 고른 사진은 남아요', () => {
  let state = addPhotos(fill(EMPTY_SELECTION), ['p10', 'p11'], ranked, 6);
  assert.deepEqual(ids(state.auto), ['p0', 'p1', 'p2', 'p3']);
  assert.equal(selectedCount(state), 6);
  state = addPhotos(state, ['p12', 'p13', 'p14', 'p15', 'p16'], ranked, 6);
  assert.equal(state.auto.size, 0);
  assert.equal(selectedCount(state), 7); // 내가 고른 것만으로 넘치면 화면이 몇 장을 빼야 하는지 알려 줘요.
});

test('통째로 뺀 날은 다시 채울 때 고르지 않고, 다시 누르면 돌아와요', () => {
  const removed = removePhotos(fill(EMPTY_SELECTION), ['p0', 'p1', 'p2']);
  assert.deepEqual(ids(removed.faded), ['p0', 'p1', 'p2']);
  const refilled = fill(removed);
  assert.equal(selectedCount(refilled), 6);
  assert.ok(!['p0', 'p1', 'p2'].some((id) => isSelected(refilled, id)));
  assert.equal(refilled.faded.size, 0);
  assert.ok(isSelected(addPhotos(removed, ['p0'], ranked, 6), 'p0'));
});

test('다시 고를 때 이미 낸 날은 뒤로 미루고, 방에 올릴 수 있는 장수를 넘기지 않아요', () => {
  const first = ids(fill(EMPTY_SELECTION).auto);
  const second = fill(EMPTY_SELECTION, { submitted: first, uploaded: first, uploadLimit: 12 });
  assert.ok(first.every((id) => !isSelected(second, id)));
  const both = [...first, ...second.auto];
  const third = fill(EMPTY_SELECTION, { submitted: both, uploaded: both, uploadLimit: 12 });
  assert.equal(selectedCount(third), 6);
  assert.ok([...third.auto].every((id) => both.includes(id)));
});

test('사진첩에서 사라진 사진은 선택에서 빼요', () => {
  const left = new Map([...dayOf].filter(([id]) => id !== 'p0'));
  assert.equal(selectedCount(keepAvailable(fill(EMPTY_SELECTION), left)), 5);
});

test('고른 사진 줄은 고른 장수만 세고, 방금 뺀 사진도 자리에 남겨요', () => {
  const months = [{ month: 5, photos }];
  const rows = pickedRows(months, removePhotos(fill(EMPTY_SELECTION), ['p0']));
  assert.deepEqual(rows.map((r) => r.photos?.length ?? r.count), [5, 4, 2]);
  assert.deepEqual(pickedRows(months, EMPTY_SELECTION), []);
});

test('전체 사진 줄은 달, 날짜, 네 장씩이고 key가 겹치지 않아요', () => {
  const day = Array.from({ length: 6 }, (_, i) => ({ id: `d${i}`, creationTime: new Date(2026, 5, 3, 12, i).getTime() }));
  const rows = libraryRows([{ month: 6, photos: day }, { month: 5, photos }]);
  assert.deepEqual(rows.slice(0, 4).map((r) => r.type), ['month', 'day', 'photos', 'photos']);
  assert.equal(new Set(rows.map((r) => r.key)).size, rows.length);
});

test('냈던 날만 남으면 그날의 안 냈던 사진부터 골라요', () => {
  const state = fill(EMPTY_SELECTION, { limit: 20 - 1, submitted: ['p0', 'p2', 'p4', 'p6', 'p8', 'p10', 'p12', 'p14', 'p16', 'p18'] });
  assert.equal(isSelected(state, 'p18'), false);
  assert.equal(isSelected(state, 'p19'), true);
});
