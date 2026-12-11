export const HIDDEN_SHOTS_ROUTE = 'HiddenShots';

export function categoryOfShot(catalog, categoryId) {
  const merged = catalog.retired.find((item) => item.category_id === categoryId)?.merged_into;
  return catalog.items.find((item) => item.category_id === (merged ?? categoryId))
    ?? catalog.items.find((item) => item.category_id === 'other');
}

export function shotStatusText(shot) {
  switch (shot.status) {
    case 'queued': return '분석 대기 중';
    case 'analyzing': return '분석 중';
    case 'failed': return '분석에 실패했어요.';
    default: return '';
  }
}

export const shotTitle = (shot) => shot.display_title ?? '제목 없는 캡처';

// 제목 비교용: 띄어쓰기, 대소문자, 문장부호 차이는 같은 곳으로 봐요.
const titleKey = (title) => String(title).toLowerCase().replace(/[\s.,·・\-_'"!?()[\]]/g, '');

// 분석이 끝나 제목이 있는 캡처 중 제목이 같은 것을 한 칸으로 묶어요. 순서는 처음 나온 캡처 기준이에요.
// 분석 중이거나 제목이 없는 캡처는 묶지 않아요.
export function groupSameTitle(shots) {
  const cards = [];
  const byKey = new Map();
  for (const shot of shots) {
    const key = shot.display_title && !shot.status?.match(/queued|analyzing|failed/) ? titleKey(shot.display_title) : '';
    const found = key ? byKey.get(key) : null;
    if (found) {
      found.count += 1;
      continue;
    }
    const card = { shot, count: 1 };
    cards.push(card);
    if (key) byKey.set(key, card);
  }
  return cards;
}
export const savedMonth = (shot) => new Date(shot.saved_at).getMonth() + 1;

// 머리말 숫자예요. 목록은 30장씩 받아서, 캡처 탭이 알려 준 전체 수에서 되돌린 수를 빼요.
// 전체 수를 모르면 받은 만큼만 세고, 더 있으면 「넘게」를 붙여요.
export function hiddenCountLabel({ total, restored, loadedCount, hasMore }) {
  if (Number.isFinite(total)) {
    const left = Math.max(total - restored, loadedCount);
    return left > 0 ? `${left}장을 숨겨 뒀어요.` : undefined;
  }
  if (loadedCount <= 0) return undefined;
  return hasMore ? `${loadedCount}장 넘게 숨겨 뒀어요.` : `${loadedCount}장을 숨겨 뒀어요.`;
}
