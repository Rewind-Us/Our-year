import AsyncStorage from '@react-native-async-storage/async-storage';
import { categoryOfShot, savedMonth } from './shotView';

// 11 저장만 했던 올해, 12 내년 버킷리스트의 예시 흐름이에요.
// 예시 모드의 캡처와 버킷리스트예요. 사용자 결정과 수정은 기기에 저장해요.
const KEY = 'ouryear.bucket';

// GET /shots/categories 응답 모양(docs/shots-api.md). 분류 목록은 아직 정하지 않았고, 서버가 주는 목록을 그대로 그려요.
// 화면은 이 목록을 코드에 적지 않고 이 응답에서만 읽어요. 서버가 생기면 이 값 대신 응답을 받아요.
export const CATEGORY_RESPONSE = {
  category_version: 1,
  items: [
    { category_id: 'food', label: '음식', icon_key: 'food', order: 1 },
    { category_id: 'travel', label: '여행', icon_key: 'travel', order: 2 },
    { category_id: 'study', label: '공부', icon_key: 'study', order: 3 },
    { category_id: 'culture', label: '문화생활', icon_key: 'culture', order: 4 },
    { category_id: 'hobby', label: '취미', icon_key: 'hobby', order: 5 },
    { category_id: 'shopping', label: '쇼핑', icon_key: 'shopping', order: 6 },
    { category_id: 'other', label: '기타', icon_key: 'other', order: 99 },
  ],
  retired: [],
};
export const CATEGORIES = [...CATEGORY_RESPONSE.items].sort((a, b) => a.order - b.order);

// icon_key를 아이콘으로 바꿔요. 모르는 키는 기본 아이콘이에요.
const ICONS = { food: '🍽', travel: '📍', study: '📖', culture: '♪', hobby: '✦', shopping: '🛍' };
export const categoryIcon = (iconKey) => ICONS[iconKey] || '•';

// 없어진 키는 retired의 merged_into로, 모르는 키는 other로 봐요.
export const categoryOf = (categoryId) => categoryOfShot(CATEGORY_RESPONSE, categoryId);

// 예시 캡처. GET /shots 의 items 모양이에요. linked(잇기 앨범에서 찾은 관련 사진)는 아직 계약에 없는 예시 전용 값이에요.
// candidates는 모델이 고른 제목 후보 예시예요(계약의 title_candidates, KAN-59).
const s = (shot_id, category_id, title, month, saved_count = 1, linked = '', candidates = []) => ({
  shot_id,
  category_id,
  client_shot_id: shot_id,
  target: title,
  activity: null,
  action_type: null,
  category_version: CATEGORY_RESPONSE.category_version,
  status: 'done',
  error_code: null,
  p_skip: 0.1,
  model_hidden: false,
  title_candidates: [title, ...candidates.filter((c) => c !== title)].slice(0, 3),
  hidden: false,
  user_title: null,
  user_activity: null,
  user_restored: false,
  display_title: title,
  preview_url: null,
  saved_at: `2026-${String(month).padStart(2, '0')}-15T21:00:00+09:00`,
  saved_count,
  decision: null,
  linked,
});
export const SHOTS = [
  s('t1', 'travel', '교토 료칸 정보', 3, 3, '8월 사진에서 교토 여행을 찾았어요'),
  s('c1', 'culture', '재즈 페스티벌 라인업', 5, 2, '', ['서울재즈페스티벌', '올림픽공원 88잔디마당']),
  s('h1', 'hobby', '클라이밍 원데이 클래스', 9),
  s('f1', 'food', '성수동 빵집', 4, 4, '', ['소금빵', '성수동 빵지순례 코스']),
  s('t2', 'travel', '제주 한 달 살기', 7, 3),
  s('s1', 'study', '토익 단어장', 2),
  s('f2', 'food', '을지로 노포', 2),
  s('t3', 'travel', '부산 야경 명소', 6),
  s('c2', 'culture', '뮤지컬 티켓 오픈', 4),
  s('f3', 'food', '비건 브런치', 6),
  s('s2', 'study', '엑셀 단축키', 3),
  s('t4', 'travel', '도쿄 전시', 10),
  s('h2', 'hobby', '필름 카메라', 6),
  s('f4', 'food', '디저트 카페', 8),
  s('c3', 'culture', '밴드 단독 공연', 7),
  s('s3', 'study', '파이썬 강의', 6),
  s('t5', 'travel', '강릉 카페', 8),
  s('f5', 'food', '파스타 레시피', 1),
  s('h3', 'hobby', '뜨개질 도안', 11),
  s('s4', 'study', '발표 자료 팁', 9),
  s('c4', 'culture', '연말 콘서트', 11),
  s('t6', 'travel', '오사카 맛집', 3),
  s('f6', 'food', '연남동 라멘', 5),
  s('h4', 'hobby', '러닝 코스', 4),
];

// 예시 숫자(사진첩을 못 읽을 때). 와이어프레임 값 그대로예요.
export const SAMPLE_TOTAL = 702;
export const SAMPLE_GROUPS = 48;

// 내 버킷리스트 첫 예시(와이어프레임 12). 캡처에서 「내년에 해 볼래요」를 누르면 여기에 더해져요.
const FIRST_BUCKET = [
  { id: 'b-jazz', title: '재즈 페스티벌 가기', meta: '문화생활, 5월에 2번 저장' },
  { id: 'b-climb', title: '클라이밍 원데이 클래스', meta: '취미, 9월에 저장' },
  { id: 'b-bread', title: '성수동 빵집 투어', meta: '음식, 4월에 4번 저장' },
  { id: 'b-toeic', title: '토익 900 넘기기', meta: '공부, 2월에 저장' },
  { id: 'b-jeju', title: '제주 한 달 살기', meta: '여행, 7월에 3번 저장' },
];

// 예시 친구(최종 디자인 12, 12.5, 12.7 그대로).
// 둘 다 저장해 둔 것(saved)은 자동으로 우리 버킷리스트(agreed)에 들어가요(계약의 reason: both_saved).
// 내 리스트에만 있는 건 12.5에서 제안하고, waiting은 제안해 놓고 답을 기다리는 것,
// proposal은 친구 리스트에만 있던 걸 친구가 제안한 것이에요. {name}은 내 닉네임으로 바뀌어요.
export const FRIENDS = [
  {
    name: '지수',
    saved: ['재즈 페스티벌 가기', '성수동 빵집 투어'],
    message: '내년에 클라이밍 같이 해 볼래?',
    agreed: [
      { title: '재즈 페스티벌 가기', meta: '{name} 2번, 지수 1번 저장' },
      { title: '성수동 빵집 투어', meta: '{name} 4번, 지수 2번 저장' },
    ],
    waiting: ['클라이밍 원데이 클래스'],
    proposal: { title: '연말 재즈바 가기' },
  },
  {
    name: '민호',
    saved: ['제주 한 달 살기'],
    agreed: [{ title: '제주 한 달 살기', meta: '{name} 3번, 민호 1번 저장' }],
    waiting: ['토익 900 넘기기', '성수동 빵집 투어'],
    proposal: null,
  },
  {
    name: '서연',
    saved: ['클라이밍 원데이 클래스', '토익 900 넘기기', '제주 한 달 살기'],
    agreed: [
      { title: '클라이밍 원데이 클래스', meta: '{name} 1번, 서연 2번 저장' },
      { title: '토익 900 넘기기', meta: '{name} 1번, 서연 1번 저장' },
      { title: '제주 한 달 살기', meta: '{name} 3번, 서연 1번 저장' },
    ],
    waiting: [],
    proposal: { title: '한강 러닝 같이 하기' },
  },
];

// 이름 끝 받침에 맞춰 조사를 붙여요. 받침이 있으면 앞 것, 없으면 뒤 것이에요.
function hasBatchim(name) {
  const code = name.charCodeAt(name.length - 1) - 0xac00;
  return code >= 0 && code <= 11171 && code % 28 !== 0;
}
export const josa = (name, withBatchim, without) => `${name}${hasBatchim(name) ? withBatchim : without}`;
// "지수가", "서연이가"
export const subject = (name) => josa(name, '이가', '가');
// "지수에게", "권유철에게". 성까지 붙은 이름이 많아 「이에게」는 쓰지 않아요.
export const toName = (name) => `${name}에게`;
// "지수랑", "서연이랑"
export const withRang = (name) => josa(name, '이랑', '랑');
// 예시 문장의 {me}를 "하루는"처럼 바꿔요.
export const fill = (text, me) => (text || '').replace('{me}', josa(me || '나', '은', '는')).replace('{name}', me || '나');

export const friendByName = (name) => FRIENDS.find((f) => f.name === name) || FRIENDS[0];

const empty = () => ({ edits: {}, decisions: {}, added: [], done: [], removed: [], deletedShots: [], sent: {}, ours: {} });

export async function getBucket() {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? { ...empty(), ...JSON.parse(raw) } : empty();
  } catch {
    return empty();
  }
}

async function save(next) {
  try {
    await AsyncStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // 저장에 실패해도 화면은 계속 써요.
  }
  return next;
}

async function update(fn) {
  return save(fn(await getBucket()));
}

// 내 버킷리스트 = 첫 예시 + 캡처에서 고른 것
export function bucketItems(state) {
  const extra = state.added.filter((a) => !FIRST_BUCKET.some((b) => b.title === a.title));
  return [...FIRST_BUCKET, ...extra].filter((b) => !state.removed.includes(b.id)).map((b) => ({ ...b, done: state.done.includes(b.id) }));
}


// 11.5에서 캡처 하나를 정해요. PATCH /shots/{shot_id} decision: next_year(내년에 해 볼래요), done(이미 했어요), past(지난 관심)
export const decide = (shot, decision) =>
  update((st) => {
    const decisions = { ...st.decisions, [shot.shot_id]: decision };
    const added = st.added.filter((a) => a.id !== `s-${shot.shot_id}`);
    const removed = st.removed.filter((id) => id !== `s-${shot.shot_id}`); // 뺐던 것도 다시 고르면 담겨요.
    if (decision === 'next_year') {
      const month = savedMonth(shot);
      const when = shot.saved_count > 1 ? `${month}월에 ${shot.saved_count}번 저장` : `${month}월에 저장`;
      added.push({ id: `s-${shot.shot_id}`, title: shot.display_title ?? '제목 없는 캡처', meta: `${categoryOf(shot.category_id).label}, ${when}` });
    }
    return { ...st, decisions, added, removed };
  });

export const toggleDone = (id) =>
  update((st) => ({ ...st, done: st.done.includes(id) ? st.done.filter((x) => x !== id) : [...st.done, id] }));

export const removeBucketItem = (id) =>
  update((st) => ({ ...st, removed: [...new Set([...st.removed, id])] }));

// 12.5 친구에게 제안하기. 보낸 것은 친구 답을 기다리는 상태가 돼요.
export const sendToFriend = (name, titles) =>
  update((st) => ({ ...st, sent: { ...st.sent, [name]: [...new Set([...(st.sent[name] || []), ...titles])] } }));

// 12.7 우리 버킷리스트의 내 쪽 상태(했어요 표시, 제안 수락이나 다음에)
export const updateOurs = (name, patch) =>
  update((st) => ({ ...st, ours: { ...st.ours, [name]: { done: [], proposal: null, ...(st.ours[name] || {}), ...patch } } }));

export function oursFor(state, name) {
  const friend = friendByName(name);
  const mine = { done: [], proposal: null, ...(state.ours[name] || {}) };
  const items = [...friend.agreed];
  if (friend.proposal && mine.proposal === 'accepted') items.push({ title: friend.proposal.title, meta: `${subject(friend.name)} 제안해서 같이 하기로 했어요` });
  const agreedTitles = items.map((i) => i.title);
  const waiting = [...new Set([...friend.waiting, ...(state.sent[name] || [])])].filter((t) => !agreedTitles.includes(t));
  return {
    friend,
    items: items.map((i) => ({ ...i, done: mine.done.includes(i.title) })),
    proposal: friend.proposal && !mine.proposal ? friend.proposal : null,
    waiting,
    doneTitles: mine.done,
  };
}

// 12 화면의 「우리 버킷리스트」 한 줄 설명. 숫자만 짧게 보여 줘요.
export function oursSummary(state, name) {
  // 답을 기다리는 건 내가 할 일이 없어서, 같이 할 것이 없을 때만 보여 줘요.
  const { items, proposal, waiting } = oursFor(state, name);
  const parts = [];
  if (items.length) parts.push(`같이 할 것 ${items.length}개`);
  if (proposal) parts.push('새 제안 1개');
  if (!parts.length && waiting.length) parts.push(`답 기다림 ${waiting.length}개`);
  return parts.join(', ') || '아직 없어요';
}

function withMockEdits(base, state) {
  const shotId = base.shot_id;
  const shot = { ...base, ...state.edits[shotId], decision: state.decisions[shotId] ?? null };
  return { ...shot, display_title: shot.user_title || shot.target || shot.activity || null };
}

export async function getMockShots() {
  const state = await getBucket();
  return SHOTS.map((shot) => withMockEdits(shot, state)).filter((shot) => !shot.hidden && !state.deletedShots.includes(shot.shot_id));
}

export const deleteMockShot = (shotId) =>
  update((st) => ({ ...st, deletedShots: [...new Set([...st.deletedShots, shotId])] }));

export async function getMockShot(shotId) {
  const base = SHOTS.find((shot) => shot.shot_id === shotId);
  return base ? withMockEdits(base, await getBucket()) : null;
}

export async function editMockShot(shotId, patch) {
  await update((state) => ({ ...state, edits: { ...state.edits, [shotId]: { ...state.edits[shotId], ...patch } } }));
  return getMockShot(shotId);
}
