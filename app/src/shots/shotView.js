export const HIDDEN_SHOTS_ROUTE = 'HiddenShots';

export function categoryOfShot(catalog, categoryId) {
  const merged = catalog.retired.find((item) => item.category_id === categoryId)?.merged_into;
  return catalog.items.find((item) => item.category_id === (merged ?? categoryId))
    ?? catalog.items.find((item) => item.category_id === 'other');
}

// 보이는 캡처가 하나도 없을 때(분석 중인 것도 세요) 캡처 화면에 보여 줄 안내예요.
export const ALL_HIDDEN_NOTE = '담을 만한 캡처가 없어 모두 숨겨 뒀어요.';

export function shotStatusText(shot) {
  switch (shot.status) {
    case 'queued': return '분석 대기 중';
    case 'analyzing': return '분석 중';
    case 'failed': return '분석에 실패했어요.';
    default: return '';
  }
}

const isPending = (shot) => shot.status === 'queued' || shot.status === 'analyzing';
export const pendingShots = (shots) => shots.filter(isPending);

// 목록을 몇 ms 뒤에 다시 받을지예요. 분석 중인 캡처가 없으면 0(다시 받지 않음)이에요(KAN-144).
// 캡처가 많으면 한 번에 여러 쪽을 받아야 해서 덜 자주 물어봐요.
export function shotPollMs(shots) {
  if (!shots.some(isPending)) return 0;
  return shots.length > 300 ? 15000 : 5000;
}

// 한 번에 다시 분석할 수 있는 캡처예요(KAN-141). 서버에 이미지가 없는 캡처는 휴대폰이 글자를 다시 읽을 수 있을 때만 돼요.
export function retriableShots(shots, canReadText) {
  return shots.filter((shot) => shot.status === 'failed' && Boolean(shot.preview_url || canReadText));
}

const PAIRS = { '[': ']', '(': ')', '<': '>', '「': '」', '『': '』', '"': '"', "'": "'", '“': '”', '‘': '’', '{': '}' };
const CLOSERS = Object.fromEntries(Object.entries(PAIRS).map(([open, close]) => [close, open]));

// OCR 제목에서 짝이 없는 괄호, 따옴표와 앞뒤 문장부호를 떼요(KAN-122). 예: 「[Pokemon Christmas Tree」 → 「Pokemon Christmas Tree」
export function cleanTitle(text) {
  let title = String(text ?? '').replace(/\s+/g, ' ').trim();
  for (let i = 0; i < 4 && title; i += 1) {
    const before = title;
    const first = title[0];
    if (PAIRS[first] && !title.slice(1).includes(PAIRS[first])) title = title.slice(1).trim();
    const last = title[title.length - 1];
    if (last && CLOSERS[last] && !title.slice(0, -1).includes(CLOSERS[last])) title = title.slice(0, -1).trim();
    title = title.replace(/^[\s.,:;·\-_|~*#]+/, '').replace(/[\s,:;·\-_|~*#]+$/, '');
    if (title === before) break;
  }
  return title;
}

// 글자(한글, 영문, 숫자)가 두 개 이상인 제목만 후보로 보여 줘요. 「Q.」 같은 조각은 빼요.
export function usableTitle(text) {
  const title = cleanTitle(text);
  return (title.match(/[0-9A-Za-z\uAC00-\uD7A3]/g) ?? []).length >= 2 ? title : '';
}

export function titleCandidates(shot) {
  const seen = new Set();
  const out = [];
  for (const raw of shot.title_candidates ?? []) {
    const title = usableTitle(raw);
    if (title && !seen.has(title)) {
      seen.add(title);
      out.push(title);
    }
  }
  return out;
}

export const shotTitle = (shot) => cleanTitle(shot.display_title) || '제목 없는 캡처';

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

// 관심사 카드에 보여 줄 캡처예요. 같은 제목은 한 번만, 분석이 끝난 것부터 골라요.
export function coverShots(shots, limit = 2) {
  const cards = groupSameTitle(shots).map((card) => card.shot);
  const ready = cards.filter((shot) => shot.status === 'done');
  return [...ready, ...cards.filter((shot) => shot.status !== 'done')].slice(0, limit);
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
