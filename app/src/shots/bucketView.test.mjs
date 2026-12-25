import assert from 'node:assert/strict';
import test from 'node:test';
import { bucketItemMeta, friendSummaryText, proposableItems, sharedItemMeta } from './bucketView.js';

const catalog = {
  items: [
    { category_id: 'culture', label: '문화생활', order: 4 },
    { category_id: 'other', label: '기타', order: 99 },
  ],
  retired: [{ category_id: 'concert', merged_into: 'culture' }],
};

test('버킷 항목 설명은 분류, 처음 저장한 달, 저장 횟수로 만든다', () => {
  const item = { category_id: 'concert', first_saved_at: '2026-05-10T03:00:00Z', saved_count: 2 };
  assert.equal(bucketItemMeta(item, catalog), '문화생활, 5월에 2번 저장');
  assert.equal(bucketItemMeta({ ...item, saved_count: 1, category_id: null }, catalog), '5월에 저장');
  assert.equal(bucketItemMeta({ first_saved_at: null, saved_count: 0 }, catalog), '연결된 캡처가 없어요');
});

test('친구 줄은 같이 할 것과 새 제안을 먼저, 없으면 기다리는 수를 보여 준다', () => {
  assert.equal(friendSummaryText({ agreed_count: 3, incoming_proposal_count: 1, waiting_count: 2 }), '같이 할 것 3개, 새 제안 1개');
  assert.equal(friendSummaryText({ agreed_count: 0, incoming_proposal_count: 0, waiting_count: 2 }), '답 기다림 2개');
  assert.equal(friendSummaryText({ agreed_count: 0, incoming_proposal_count: 0, waiting_count: 0 }), '아직 없어요');
});

test('우리 버킷 항목 설명에 친구가 했는지 붙인다', () => {
  assert.equal(sharedItemMeta({ reason: 'both_saved', done_by_friend: true }, '지수'), '둘 다 저장해 뒀어요, 지수도 했어요');
  assert.equal(sharedItemMeta({ reason: 'proposed', done_by_friend: false }, '지수'), '같이 하기로 했어요');
});

test('제안할 항목에서 한 것, 이미 같이 하는 것, 기다리는 것을 뺀다', () => {
  const items = [
    { item_id: '1', title: '재즈 페스티벌 가기', done: false },
    { item_id: '2', title: '클라이밍', done: false },
    { item_id: '3', title: '빵집 투어', done: true },
    { item_id: '4', title: '한강 러닝', done: false },
  ];
  const shared = { items: [{ title: '재즈페스티벌 가기!' }], waiting: [{ titles: ['클라이밍'] }] };
  assert.deepEqual(proposableItems(items, shared).map((item) => item.item_id), ['4']);
});
