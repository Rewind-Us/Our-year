import AsyncStorage from '@react-native-async-storage/async-storage';
import * as MediaLibrary from 'expo-media-library/legacy';

// 11 저장만 했던 올해, 12 내년 버킷리스트의 예시 흐름이에요.
// 캡처를 읽어 관심사로 묶는 분석(OCR, 자연어)과 친구 버킷리스트 맞추기는 서버와 AI가 아직 없어요.
// 그래서 캡처 목록, 관심사, 친구 쪽 응답은 아래 예시 데이터로 보여 주고,
// 내가 고른 것(내년에 해 볼래요, 했어요 표시, 같이 하자고 보낸 것)만 휴대폰에 기억해요.
// 서버 API가 생기면 이 파일만 서버 호출로 바꿔요.
const KEY = 'ouryear.bucket';

export const CATEGORIES = [
  { key: 'food', label: '음식', icon: '🍽' },
  { key: 'travel', label: '여행', icon: '📍' },
  { key: 'study', label: '공부', icon: '📖' },
  { key: 'culture', label: '문화생활', icon: '♪' },
  { key: 'hobby', label: '취미', icon: '✦' },
];

// 예시 캡처. month는 저장한 달, times는 저장한 횟수, linked는 잇기 앨범에서 찾은 관련 사진이에요.
const s = (id, cat, title, month, times = 1, linked = '') => ({ id, cat, title, month, times, linked });
export const SHOTS = [
  s('t1', 'travel', '교토 료칸 정보', 3, 3, '8월 사진에서 교토 여행을 찾았어요'),
  s('c1', 'culture', '재즈 페스티벌 라인업', 5, 2),
  s('h1', 'hobby', '클라이밍 원데이 클래스', 9),
  s('f1', 'food', '성수동 빵집', 4, 4),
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
  { id: 'b-jazz', title: '재즈 페스티벌 가기', meta: '문화생활 · 5월에 2번 저장' },
  { id: 'b-climb', title: '클라이밍 원데이 클래스', meta: '취미 · 9월에 저장' },
  { id: 'b-bread', title: '성수동 빵집 투어', meta: '음식 · 4번 저장' },
  { id: 'b-toeic', title: '토익 900 넘기기', meta: '공부 · 2월에 저장' },
  { id: 'b-jeju', title: '제주 한 달 살기', meta: '여행 · 7월에 3번 저장' },
];

// 예시 친구(와이어프레임 12, 12.5, 12.7 그대로).
// saved는 친구도 저장해 둔 것, agreed는 이미 같이 하기로 한 것, waiting은 보내 놓고 답을 기다리는 것,
// proposal은 친구가 제안한 것, status는 12 화면의 한 줄 설명이에요. {me}는 내 닉네임으로 바뀌어요.
export const FRIENDS = [
  {
    name: '지수',
    saved: ['재즈 페스티벌 가기', '교토 여행'],
    savedLabel: '재즈 페스티벌, 교토 여행',
    message: '내년에 재즈 페스티벌이랑 교토 여행 같이 가자!',
    agreed: [
      { title: '재즈 페스티벌 가기', meta: '둘 다 저장만 해 뒀던 것' },
      { title: '교토 여행', meta: '둘 다 저장만 해 뒀던 것' },
      { title: '서로 포트폴리오 봐 주기', meta: '{me} AI 기업 취업, 지수는 개발자 인턴' },
    ],
    waiting: ['클라이밍 원데이 클래스'],
    proposal: null,
    status: '3개 같이 하기로 · 지수가 답했어요',
  },
  {
    name: '민호',
    saved: [],
    agreed: [],
    waiting: ['제주 한 달 살기', '성수동 빵집 투어'],
    proposal: null,
    status: '2개 보냈어요 · 답을 기다리는 중',
  },
  {
    name: '서연',
    saved: [],
    agreed: [{ title: '필름 카메라 출사', meta: '둘 다 취미로 저장한 것' }],
    waiting: [],
    proposal: { title: '한강 러닝 같이 하기', message: '봄 되면 한강에서 같이 뛰자!' },
    status: '1개 같이 하기로 · 서연이가 하나 제안했어요',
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
// "지수에게", "서연이에게"
export const toName = (name) => josa(name, '이에게', '에게');
// "지수랑", "서연이랑"
export const withRang = (name) => josa(name, '이랑', '랑');
// 예시 문장의 {me}를 "하루는"처럼 바꿔요.
export const fill = (text, me) => (text || '').replace('{me}', josa(me || '나', '은', '는'));

export const friendByName = (name) => FRIENDS.find((f) => f.name === name) || FRIENDS[0];

const empty = () => ({ decisions: {}, added: [], done: [], sent: {}, ours: {} });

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
  return [...FIRST_BUCKET, ...extra].map((b) => ({ ...b, done: state.done.includes(b.id) }));
}

const catLabel = (key) => CATEGORIES.find((c) => c.key === key)?.label || '';

// 11.5에서 캡처 하나를 정해요. bucket(내년에 해 볼래요), done(이미 했어요), pass(지난 관심)
export const decide = (shot, choice) =>
  update((st) => {
    const decisions = { ...st.decisions, [shot.id]: choice };
    const added = st.added.filter((a) => a.id !== `s-${shot.id}`);
    if (choice === 'bucket') {
      const when = shot.times > 1 ? `${shot.month}월에 ${shot.times}번 저장` : `${shot.month}월에 저장`;
      added.push({ id: `s-${shot.id}`, title: shot.title, meta: `${catLabel(shot.cat)} · ${when}` });
    }
    return { ...st, decisions, added };
  });

export const toggleDone = (id) =>
  update((st) => ({ ...st, done: st.done.includes(id) ? st.done.filter((x) => x !== id) : [...st.done, id] }));

// 12.5 같이 하자고 보내기. 보낸 것은 친구 답을 기다리는 상태가 돼요.
export const sendToFriend = (name, titles) =>
  update((st) => ({ ...st, sent: { ...st.sent, [name]: [...new Set([...(st.sent[name] || []), ...titles])] } }));

// 12.7 우리 버킷리스트의 내 쪽 상태(했어요 표시, 제안 수락이나 다음에)
export const updateOurs = (name, patch) =>
  update((st) => ({ ...st, ours: { ...st.ours, [name]: { done: [], proposal: null, ...(st.ours[name] || {}), ...patch } } }));

export function oursFor(state, name) {
  const friend = friendByName(name);
  const mine = { done: [], proposal: null, ...(state.ours[name] || {}) };
  const items = [...friend.agreed];
  if (friend.proposal && mine.proposal === 'accepted') items.push({ title: friend.proposal.title, meta: `${subject(friend.name)} 제안했어요` });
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

// 12 화면의 「우리 버킷리스트」 한 줄 설명. 아무것도 안 했으면 와이어프레임 문구 그대로예요.
export function oursSummary(state, name) {
  const friend = friendByName(name);
  if (!state.sent[name] && !state.ours[name]) return friend.status;
  const { items, proposal, waiting } = oursFor(state, name);
  if (items.length && proposal) return `${items.length}개 같이 하기로 · ${subject(friend.name)} 하나 제안했어요`;
  if (items.length && waiting.length) return `${items.length}개 같이 하기로 · ${waiting.length}개 답을 기다리는 중`;
  if (items.length) return `${items.length}개 같이 하기로`;
  if (waiting.length) return `${waiting.length}개 보냈어요 · 답을 기다리는 중`;
  return '아직 보낸 게 없어요';
}

// 올해 찍은 스크린샷 수. 사진첩을 못 읽으면 null이에요.
export async function countScreenshots(year) {
  try {
    const perm = await MediaLibrary.getPermissionsAsync();
    if (!perm.granted) return null;
    const albums = await MediaLibrary.getAlbumsAsync({ includeSmartAlbums: true });
    const album = albums.find((a) => ['Screenshots', '스크린샷'].includes(a.title));
    if (!album) return null;
    const page = await MediaLibrary.getAssetsAsync({
      album,
      mediaType: MediaLibrary.MediaType.photo,
      createdAfter: new Date(year, 0, 1).getTime(),
      createdBefore: new Date(year + 1, 0, 1).getTime(),
      first: 1,
    });
    return page.totalCount;
  } catch {
    return null;
  }
}

