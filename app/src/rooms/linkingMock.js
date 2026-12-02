import AsyncStorage from '@react-native-async-storage/async-storage';

// 잇기 05~07 단계의 예시 흐름이에요.
// 서버에 사진 제출, 분석 결과, 공개 승인, 후보 확인 API가 아직 없어서 휴대폰 안에서 흉내 내요.
// - 내가 고른 사진은 실제 사진(기기 사진 주소)을 써요. 친구 사진은 자리표시예요.
// - 제출하고 6초 뒤 친구 제출, 12초 뒤 분석이 끝나요.
// - 내가 확인을 마치면 친구는 3초마다 하나씩 「맞아요」로 답해요.
// 서버 API가 생기면 이 파일의 함수를 서버 호출로 바꾸면 화면은 그대로 써요.

const KEY = (roomId) => `ouryear.linking.${roomId}`;
const FRIEND_SUBMIT_MS = 6000;
const ANALYSIS_DONE_MS = 12000;
const FRIEND_ANSWER_MS = 3000;
const KINDS = ['서로 찍어 준 사진', '함께 나온 사진'];

async function load(roomId) {
  try {
    const raw = await AsyncStorage.getItem(KEY(roomId));
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

async function save(roomId, data) {
  try {
    await AsyncStorage.setItem(KEY(roomId), JSON.stringify(data));
  } catch {
    // 무시해요.
  }
  return data;
}

// 같은 날 찍은 사진을 하나의 "순간" 후보로 봐요. 사진이 많은 날부터 최대 3개.
function buildCandidates(photos) {
  const byDay = new Map();
  for (const p of photos) {
    const d = new Date(p.time);
    const key = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(p);
  }
  return [...byDay.values()]
    .sort((a, b) => b.length - a.length)
    .slice(0, 3)
    .map((group, i) => {
      const photo = group[Math.floor(group.length / 2)];
      return {
        id: `c${i + 1}`,
        kind: KINDS[i % KINDS.length],
        photo_id: photo.id,
        uri: photo.uri,
        time: photo.time,
        gap_min: (i * 2 + 2) % 7 || 1,
      };
    })
    .sort((a, b) => b.time - a.time);
}

export async function submitPhotos(roomId, assets) {
  const photos = assets.map((a) => ({ id: a.id, uri: a.uri, time: a.creationTime }));
  return save(roomId, {
    all_no: false,
    photos,
    submitted_at: Date.now(),
    failed: false,
    public: Object.fromEntries(photos.map((p) => [p.id, true])),
    approved_at: null,
    candidates: buildCandidates(photos),
    answers: {},
    confirmed_at: null,
  });
}

export const getLinking = (roomId) => load(roomId);

// 분석 단계: selecting(제출 전), waiting(친구 제출 대기), analyzing, ready, none(후보 없음), failed
export function analysisStage(data, now = Date.now()) {
  if (!data || !data.submitted_at) return 'selecting';
  if (data.failed) return 'failed';
  if (data.all_no) return 'none';
  const t = now - data.submitted_at;
  if (t < FRIEND_SUBMIT_MS) return 'waiting';
  if (t < ANALYSIS_DONE_MS) return 'analyzing';
  return data.candidates.length > 0 ? 'ready' : 'none';
}

// 개발용: 분석 단계를 바로 바꿔요.
export async function forceStage(roomId, stage) {
  const data = await load(roomId);
  if (!data) return null;
  const now = Date.now();
  const at = { waiting: now, analyzing: now - FRIEND_SUBMIT_MS, ready: now - ANALYSIS_DONE_MS }[stage];
  return save(roomId, { ...data, failed: stage === 'failed', submitted_at: at ?? data.submitted_at });
}

// 07.5 「다시 시도」: 분석을 처음부터 다시 해요. 사진은 그대로예요.
export async function retryAnalysis(roomId) {
  const data = await load(roomId);
  if (!data) return null;
  return save(roomId, { ...data, failed: false, submitted_at: Date.now() - FRIEND_SUBMIT_MS });
}

export async function setPublic(roomId, publicMap) {
  const data = await load(roomId);
  return save(roomId, { ...data, public: publicMap, approved_at: Date.now() });
}

// 공개한 사진으로 만든 후보만 보여 줘요.
export function visibleCandidates(data) {
  if (!data) return [];
  return data.candidates.filter((c) => data.public[c.photo_id]);
}

export async function answer(roomId, candidateId, value) {
  const data = await load(roomId);
  return save(roomId, { ...data, answers: { ...data.answers, [candidateId]: value } });
}

// 후보를 전부 「아니에요」 했을 때. 회고는 둘 다 「맞아요」 한 순간만 담으니 둘 다 07.5 후보 없음이 돼요.
// 앨범에서 다시 열어도 07.5로 가고, 「다시 고르기」로 새로 제출하면 처음부터 다시 해요.
export async function rejectAll(roomId) {
  const data = await load(roomId);
  return save(roomId, { ...data, all_no: true, confirmed_at: data.confirmed_at || Date.now() });
}

export async function finishConfirm(roomId) {
  const data = await load(roomId);
  return save(roomId, { ...data, confirmed_at: data.confirmed_at || Date.now() });
}

// 친구 응답 (예시): 내가 확인을 마친 뒤 3초마다 하나씩 「맞아요」
export function friendAnswer(data, index, now = Date.now()) {
  if (!data?.confirmed_at) return null;
  return now - data.confirmed_at >= FRIEND_ANSWER_MS * (index + 1) ? 'yes' : null;
}

// 회고에 담기는 순간: 둘 다 「맞아요」
export function recapMoments(data, now = Date.now()) {
  return visibleCandidates(data).filter((c, i) => data.answers[c.id] === 'yes' && friendAnswer(data, i, now) === 'yes');
}

export function allFriendAnswered(data, now = Date.now()) {
  const list = visibleCandidates(data).filter((c) => data.answers[c.id] === 'yes');
  return list.every((_, i) => friendAnswer(data, i, now) !== null);
}

export async function clearLinking(roomId) {
  try {
    await AsyncStorage.removeItem(KEY(roomId));
  } catch {
    // 무시해요.
  }
}

// 앨범 목록에서 쓸 상태와 이동할 화면
// icon은 앨범 카드 오른쪽 아래 상태 아이콘이에요(와이어프레임 08). wait 대기, busy 진행 중, done 완성
export function albumStatus(room, data, now = Date.now()) {
  if (room && room.members.length < room.capacity) return { icon: 'wait', label: '친구 대기', meta: '친구를 기다리는 중', route: 'Room' };
  const stage = analysisStage(data, now);
  if (stage === 'selecting') return { icon: 'wait', label: '사진 고르는 중', meta: '사진 고르는 중', route: 'Select' };
  if (stage === 'waiting' || stage === 'analyzing') return { icon: 'busy', label: '분석 중', meta: '분석 중', route: 'Status' };
  // 분석 실패, 후보 없음은 앨범 목록에서 따로 알리지 않고 다른 앨범과 똑같이 보여 줘요. 누르면 07.5로 가요.
  if (stage === 'failed') return { icon: null, label: '', meta: '', route: 'Empty', params: { kind: 'failed' } };
  if (stage === 'none') return { icon: null, label: '', meta: '', route: 'Empty', params: { kind: 'none' } };
  if (!data.confirmed_at) return { icon: 'busy', label: '후보 확인', meta: '같은 순간을 확인해 주세요', route: 'Status' };
  const moments = recapMoments(data, now);
  if (!allFriendAnswered(data, now)) return { icon: 'wait', label: '친구 확인 중', meta: '친구가 확인하고 있어요', route: 'WaitConfirm' };
  return { icon: 'done', label: '회고 완성', meta: `${moments.length}개의 순간`, route: 'AlbumDetail', done: true };
}

// 날짜 표시: 11월 14일 오후 2:30
export function formatWhen(time) {
  const d = new Date(time);
  const h = d.getHours();
  const ampm = h < 12 ? '오전' : '오후';
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${d.getMonth() + 1}월 ${d.getDate()}일 ${ampm} ${h12}:${String(d.getMinutes()).padStart(2, '0')}`;
}
