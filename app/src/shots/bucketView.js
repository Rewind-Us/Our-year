import { categoryOfShot } from './shotView.js';

// 서버 버킷 응답을 화면 문장으로 바꿔요. 서버는 문장을 보내지 않아요(docs/shots-api.md).

// 12 내 버킷 항목 한 줄 설명. 예: "문화생활, 5월에 2번 저장", 붙은 캡처가 없으면(캡처를 지웠을 때) "연결된 캡처가 없어요"
export function bucketItemMeta(item, catalog) {
  if (!item.first_saved_at || !item.saved_count) return '연결된 캡처가 없어요';
  const month = new Date(item.first_saved_at).getMonth() + 1;
  const when = item.saved_count > 1 ? `${month}월에 ${item.saved_count}번 저장` : `${month}월에 저장`;
  const label = item.category_id && catalog ? categoryOfShot(catalog, item.category_id)?.label : null;
  return label ? `${label}, ${when}` : when;
}

// 12 「우리 버킷리스트」 친구 줄 설명. 답을 기다리는 건 내가 할 일이 없어서, 다른 게 없을 때만 보여 줘요.
export function friendSummaryText(friend) {
  const parts = [];
  if (friend.agreed_count) parts.push(`같이 할 것 ${friend.agreed_count}개`);
  if (friend.incoming_proposal_count) parts.push(`새 제안 ${friend.incoming_proposal_count}개`);
  if (!parts.length && friend.waiting_count) parts.push(`답 기다림 ${friend.waiting_count}개`);
  return parts.join(', ') || '아직 없어요';
}

// 12.7 같이 할 것 한 줄 설명
export function sharedItemMeta(item, friendName) {
  const why = item.reason === 'both_saved' ? '둘 다 저장해 뒀어요' : '같이 하기로 했어요';
  return item.done_by_friend ? `${why}, ${friendName}도 했어요` : why;
}

// 12.5 제안할 수 있는 내 항목: 안 한 것 중 우리 버킷리스트에도, 기다리는 제안에도 없는 것
export function proposableItems(items, shared) {
  const key = (title) => title.toLowerCase().replace(/[\s\p{P}\p{S}]+/gu, '');
  const taken = new Set([
    ...shared.items.map((item) => key(item.title)),
    ...shared.waiting.flatMap((proposal) => proposal.titles.map(key)),
  ]);
  return items.filter((item) => !item.done && !taken.has(key(item.title)));
}
