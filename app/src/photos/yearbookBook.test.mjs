import assert from 'node:assert/strict';
import { test } from 'node:test';
import { albumPage, applyYearbookProposals, approvedYearbookLinks, blankYearbook, mergeYearbookRecommendations, reconcileYearbook, resolveYearbookPage, undoYearbookLink, yearbookProposals } from './yearbookBook.js';
import { createYearbookPersistence, yearbookKey } from './yearbookPersistence.js';
import { fillYearbookMonths } from './yearbookPicking.js';
import { seedYearbookTestBook, YEARBOOK_TEST_ROOM, yearbookTestRoom } from '../dev/yearbookTestRoom.js';

const year = 2026;
const date = new Date(year, 4, 12).getTime();
const own = { id: 'my-may', creationTime: date, uri: 'ph://my-may' };
const another = { id: 'my-june', creationTime: new Date(year, 5, 3).getTime(), uri: 'ph://my-june' };
const noLinks = { byId: {}, byMonth: {} };
const pair = { id: 'approved', own: { uri: 'https://test.invalid/mine', headers: { Authorization: 'fixture' } },
  friend: { uri: 'https://test.invalid/friend' }, month: 5, date };
const known = { byId: { [pair.id]: pair }, byMonth: { 5: pair } };

function fixtureStorage() {
  const storage = new Map();
  return {
    getItem: async (key) => storage.get(key) ?? null,
    setItem: async (key, value) => { storage.set(key, value); },
    getAllKeys: async () => [...storage.keys()],
    multiRemove: async (keys) => { for (const key of keys) storage.delete(key); },
  };
}

test('기기 저장에 수동 사진과 잇기 출처를 기록하고 계정마다 정리한다', async () => {
  const storage = fixtureStorage();
  const first = createYearbookPersistence(storage);
  const key = yearbookKey('user-a', year, 'room-1');
  const secondKey = yearbookKey('user-b', year, 'room-1');
  const personal = yearbookKey('user-a', year);
  const addPage = (month, photo) => (book) => ({ ...book, months: { ...book.months, [month]: albumPage(photo, 'manual') } });
  await Promise.all([first.updateYearbook(key, addPage(5, own)), first.updateYearbook(key, addPage(6, another))]);
  await first.updateYearbook(personal, addPage(5, own));
  await first.updateYearbook(secondKey, addPage(6, another));
  await first.updateYearbook(key, (book) => applyYearbookProposals(book, [pair], new Set([5])));

  const openedAgain = createYearbookPersistence(storage);
  const saved = await openedAgain.loadYearbook(key);
  assert.equal(saved.months[5].momentId, pair.id);
  assert.equal(saved.months[5].previous.assetId, own.id);
  assert.equal(saved.months[6].assetId, another.id);
  assert.ok(!(await storage.getItem(key)).includes('https://'));
  assert.ok(!(await storage.getItem(key)).includes('Authorization'));
  await openedAgain.clearYearbooks('user-a');
  assert.equal(await first.loadYearbook(key), null);
  assert.equal(await first.loadYearbook(personal), null);
  assert.equal((await first.loadYearbook(secondKey)).months[6].assetId, another.id);
});

test('삭제된 달만 다시 고를 대상으로 만들고 제한된 접근에서는 저장을 보존한다', () => {
  const book = { ...blankYearbook(), months: { 5: albumPage(own), 6: albumPage(another, 'manual') } };
  const remaining = new Map([[another.id, another]]);
  const full = reconcileYearbook(book, remaining, noLinks, { fullAccess: true, linksKnown: true });
  assert.deepEqual(Object.keys(full.months), ['6']);
  assert.equal(full.months[6].source, 'manual');
  const limited = reconcileYearbook(book, remaining, noLinks, { fullAccess: false, linksKnown: true });
  assert.equal(limited.months[5].assetId, own.id);
  assert.deepEqual(resolveYearbookPage(5, limited.months[5], noLinks, remaining), { month: 5 });
});

test('잇기 교체, 유지, 되돌리기와 공개 철회가 같은 달을 올바르게 반영한다', () => {
  const book = { ...blankYearbook(), months: { 5: albumPage(own, 'manual') } };
  assert.equal(yearbookProposals(book, noLinks).length, 0);
  assert.deepEqual(yearbookProposals(book, known), [pair]);
  const declined = applyYearbookProposals(book, [pair], new Set());
  assert.equal(yearbookProposals(declined, known).length, 0);
  const revised = applyYearbookProposals(book, [pair], new Set([5]));
  assert.equal(resolveYearbookPage(5, revised.months[5], known).friendUri, pair.friend);
  const photos = new Map([[own.id, own]]);
  assert.equal(undoYearbookLink(revised, 5).months[5].source, 'manual');
  const revoked = reconcileYearbook(revised, photos, noLinks, { fullAccess: true, linksKnown: true });
  assert.deepEqual(revoked.months[5], book.months[5]);
  const offline = reconcileYearbook(revised, photos, noLinks, { fullAccess: true, linksKnown: false });
  assert.equal(offline.months[5].momentId, pair.id);
  assert.equal(resolveYearbookPage(5, offline.months[5], noLinks, photos).uri, own.uri);
});

test('해당 연도에 실제 공개된 후보에서 월별 한 쌍을 고른다', () => {
  const moment = (id, date, score, gap) => ({ candidate_id: id, match: { kind: 'same_scene', score, time_gap_minutes: gap },
    own: { captured_at: date, preview_url: 'ph://own' } });
  const rank = [moment('close', date, undefined, 1), moment('highest', date, 0.87, 5), moment('low', date, 0.70, 2),
    moment('last-year', new Date(year - 1, 4, 1).getTime(), 1, 0)];
  const result = approvedYearbookLinks(rank, year, (item) => item.own, () => null);
  assert.equal(result.byMonth[5].id, 'highest');
  assert.equal(result.byId['last-year'], undefined);
});

test('manual May survives cold reopen and June rescore, including a stale May result', async () => {
  const storage = fixtureStorage();
  const key = yearbookKey('owner', year);
  const store = createYearbookPersistence(storage);
  const oldMay = { ...own, id: 'old-may' };
  const newJune = { ...another, id: 'new-june' };
  const baseline = await store.updateYearbook(key, b => ({ ...b, months: { 5: albumPage(oldMay), 6: albumPage(another) } }));
  await store.updateYearbook(key, b => ({ ...b, months: { ...b.months, 5: albumPage(own, 'manual') } }));
  const reopened = createYearbookPersistence(storage);
  const index = new Map([own, another, oldMay, newJune].map(p => [p.id, p]));
  const read = async () => reconcileYearbook(await reopened.loadYearbook(key), index, noLinks, { fullAccess: true, linksKnown: true });
  const check = b => {
    const page = resolveYearbookPage(5, b.months[5], noLinks, index);
    assert.deepEqual([page.assetId, page.uri, page.source], [own.id, own.uri, 'manual']);
  };
  check(await read());
  await reopened.updateYearbook(key, current => mergeYearbookRecommendations(current, baseline,
    { 5: albumPage(oldMay), 6: albumPage(newJune) }, true));
  const after = await read();
  check(after);
  assert.equal(after.months[6].assetId, newJune.id);
});

test('테스트 방에서 11월만 바꾸고 재실행한 뒤 원래 사진으로 복구한다', async () => {
  const fixture = yearbookTestRoom(year, [
    ['sample-original-nov', 'sample-own-nov', 'sample-friend-nov'],
    ['sample-original-dec', 'sample-own-dec', 'sample-friend-dec'],
  ]);
  const me = (item) => item.photos.find((photo) => photo.user_id === item.viewer_id);
  const friend = (item) => item.photos.find((photo) => photo.user_id !== item.viewer_id);
  const approved = approvedYearbookLinks(fixture.data.recap, year, me, friend);
  const storage = fixtureStorage();
  const key = yearbookKey('kan-87-local-test', year, YEARBOOK_TEST_ROOM);
  const first = createYearbookPersistence(storage);
  const seed = (book) => seedYearbookTestBook(book, fixture, approved);
  const start = await first.updateYearbook(key, seed);
  assert.deepEqual(yearbookProposals(start, approved).map((proposal) => proposal.month), [11, 12]);
  await first.updateYearbook(key, (book) => applyYearbookProposals(book, yearbookProposals(book, approved), new Set([11])));
  const second = createYearbookPersistence(storage);
  const reopened = await second.updateYearbook(key, seed);
  assert.equal(resolveYearbookPage(11, reopened.months[11], approved, fixture.sources).friendUri, 'sample-friend-nov');
  assert.equal(resolveYearbookPage(12, reopened.months[12], approved, fixture.sources).uri, 'sample-original-dec');
  assert.deepEqual(yearbookProposals(reopened, approved), []);
  await second.updateYearbook(key, (book) => undoYearbookLink(book, 11));
  const reopenedAgain = await createYearbookPersistence(storage).updateYearbook(key, seed);
  assert.equal(resolveYearbookPage(11, reopenedAgain.months[11], approved, fixture.sources).uri, 'sample-original-nov');
  assert.deepEqual(reopenedAgain.months[12], fixture.original[12]);
});

test('친구 미제출과 매칭 0건 각각에서 제안이 없고 두 달의 개인 사진이 유지된다', () => {
  const photos = [['my-nov', 'linked-my-nov', 'friend-nov'], ['my-dec', 'linked-my-dec', 'friend-dec']];
  for (const [scenario, status] of [['waiting', 'awaiting_submission'], ['empty', 'no_candidates']]) {
    const fixture = yearbookTestRoom(year, photos, { scenario });
    assert.equal(fixture.data.status, status);
    const links = approvedYearbookLinks(fixture.data.recap, year,
      (item) => item.photos[0], (item) => item.photos[1]);
    const book = seedYearbookTestBook(blankYearbook(), fixture, links);
    assert.deepEqual(yearbookProposals(book, links), []);
    assert.equal(resolveYearbookPage(11, book.months[11], links, fixture.sources).uri, 'my-nov');
    assert.equal(resolveYearbookPage(12, book.months[12], links, fixture.sources).uri, 'my-dec');
  }
});

test('공개 철회가 저장된 11월을 복원하고 12월을 유지한다', async () => {
  const photos = [['my-nov', 'linked-my-nov', 'friend-nov'], ['my-dec', 'linked-my-dec', 'friend-dec']];
  const fixture = yearbookTestRoom(year, photos);
  const revoked = yearbookTestRoom(year, photos, { revokedMonth: 11 });
  const approvals = ({ data }) => approvedYearbookLinks(data.recap, year,
    (item) => item.photos[0], (item) => item.photos[1]);
  const links = approvals(fixture);
  const reduced = approvals(revoked);
  const storage = fixtureStorage();
  const key = yearbookKey('test-viewer', year, YEARBOOK_TEST_ROOM);
  const store = createYearbookPersistence(storage);
  await store.updateYearbook(key, (current) => seedYearbookTestBook(current, fixture, links));
  const linked = await store.updateYearbook(key, (book) => applyYearbookProposals(book,
    yearbookProposals(book, links), new Set([11])));
  const reopened = createYearbookPersistence(storage);
  const after = await reopened.updateYearbook(key, (book) => seedYearbookTestBook(book, revoked, reduced));
  assert.equal(resolveYearbookPage(11, after.months[11], reduced, fixture.sources).uri, 'my-nov');
  assert.deepEqual(after.months[12], fixture.original[12]);
  assert.deepEqual(yearbookProposals(after, reduced), []);
});

test('삭제된 원본이 있던 달만 다시 추천하고 나머지 사진은 저장 그대로 유지한다', async () => {
  const yearPhotos = Array.from({ length: 12 }, (_, index) => ({
    id: `original-${index + 1}`, creationTime: new Date(year, index, 5).getTime(),
  }));
  const replacement = { id: 'may-replacement', creationTime: date };
  const current = {
    ...blankYearbook(),
    months: Object.fromEntries(yearPhotos.map((photo, index) => [index + 1, albumPage(photo, 'manual')])),
  };
  const available = new Map([...yearPhotos.filter((photo) => photo.id !== 'original-5'), replacement]
    .map((photo) => [photo.id, photo]));
  const saved = reconcileYearbook(current, available, noLinks, { fullAccess: true, linksKnown: true });
  const loaded = [];
  const newPages = {};
  await fillYearbookMonths({
    confirmedMonths: new Set(Object.keys(saved.months).map(Number)),
    loadMonth: async (month) => { loaded.push(month); return [replacement]; },
    loadScorer: async () => async () => ({ technical: 5, aesthetic: 9 }),
    rankLimit: 3,
    onMonth: (month, result) => { newPages[month] = albumPage(result.photo, 'auto', result.candidates); },
    isCancelled: () => false,
  });
  const updated = mergeYearbookRecommendations(saved, saved, newPages, false);
  assert.deepEqual(loaded, [5]);
  assert.deepEqual(updated.months[5].candidates, ['may-replacement']);
  for (const month of Object.keys(saved.months)) {
    assert.deepEqual(updated.months[month], current.months[month]);
  }
});
