import AsyncStorage from '@react-native-async-storage/async-storage';
import { MAX_CANDIDATES } from '../config';

// 잇기 05~07 단계의 예시 흐름이에요.
// 서버에 사진 제출, 분석 결과, 공개 승인, 후보 확인 API가 아직 없어서 휴대폰 안에서 흉내 내요.
// 이름과 값은 docs/linking-api.md 계약과 같아요. 서버 API가 생기면 함수 몸통만 서버 호출로 바꾸고 화면은 그대로 써요.
// - 내가 고른 사진은 실제 사진(기기 사진 주소)을 써요. 친구 사진은 자리표시(preview_url: null)예요.
// - 제출하고 6초 뒤 친구 제출, 12초 뒤 분석이 끝나요. 친구는 모든 후보를 공개해요.
// - 내가 모든 후보에 답하면 친구는 3초마다 하나씩 same_moment로 답해요.

const KEY = (roomId) => `ouryear.linking.${roomId}`;
const FRIEND_SUBMIT_MS = 6000;
const ANALYSIS_DONE_MS = 12000;
const FRIEND_ANSWER_MS = 3000;
export const VIEWER_ID = 'me';
export const PARTNER_ID = 'friend';

// match.kind 코드와 화면 문구. 모르는 코드면 문구를 생략해요(계약: 값이 늘어날 수 있음).
const MATCH_KINDS = ['photo_of_each_other', 'together_in_photo'];
const MATCH_LABEL = {
  same_scene: '같은 장면',
  photo_of_each_other: '서로 찍어 준 사진',
  together_in_photo: '함께 나온 사진',
};
export const matchLabel = (match) => (match && MATCH_LABEL[match.kind]) || '';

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

const toIso = (ms) => (ms ? new Date(ms).toISOString() : null);
const dayKey = (iso) => (iso ? iso.slice(0, 10) : 'unknown');

// 같은 날 찍은 사진을 하나의 "순간" 후보로 봐요. 사진이 많은 날부터 최대 24개(MAX_CANDIDATES), 최근 순.
function buildCandidates(photos, round) {
  const byDay = new Map();
  for (const p of photos) {
    const key = dayKey(p.captured_at);
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(p);
  }
  return [...byDay.values()]
    .sort((a, b) => b.length - a.length)
    .slice(0, MAX_CANDIDATES)
    .map((group, i) => {
      const photo = group[Math.floor(group.length / 2)];
      return {
        candidate_id: `cand-${round}-${i + 1}`,
        event_date: dayKey(photo.captured_at),
        match: { kind: MATCH_KINDS[i % MATCH_KINDS.length], time_gap_minutes: (i * 2 + 2) % 7 || 1 },
        viewer_owned_photos: [photo],
        viewer_visibility: 'pending',
        viewer_confirmation: 'pending',
      };
    })
    .sort((a, b) => (b.event_date > a.event_date ? 1 : -1));
}

// POST /rooms/{id}/photos + POST /rooms/{id}/submit
// 다시 고르기 뒤에 제출하면 round가 늘고 새 후보를 만들어요.
export async function submitPhotos(roomId, assets) {
  const prev = await load(roomId);
  const round = prev ? (prev.round || 1) + (prev.submitted_at ? 1 : 0) : 1;
  const photos = assets.map((a) => ({
    photo_id: a.id,
    captured_at: toIso(a.creationTime),
    preview_url: a.uri,
  }));
  return save(roomId, {
    round,
    photos,
    submitted_at: Date.now(),
    job_failed: false,
    candidates: buildCandidates(photos, round),
    viewer_done_at: null,
  });
}

export const getLinking = (roomId) => load(roomId);

// 친구 답(예시): 내가 모든 후보에 답한 뒤, 내가 same_moment로 답한 후보에 3초마다 하나씩 same_moment
function partnerConfirmation(data, candidate, now) {
  if (!data.viewer_done_at || candidate.viewer_confirmation !== 'same_moment') return 'pending';
  const order = data.candidates.filter((c) => c.viewer_confirmation === 'same_moment').indexOf(candidate);
  return now - data.viewer_done_at >= FRIEND_ANSWER_MS * (order + 1) ? 'same_moment' : 'pending';
}

function candidateStatus(c) {
  if (c.viewer_visibility === 'declined') return { candidate_status: 'excluded', exclusion_reason: 'not_shared' };
  if (c.viewer_visibility !== 'approved') return { candidate_status: 'awaiting_visibility', exclusion_reason: null };
  if (c.viewer_confirmation === 'different_moment' || c.partner_confirmation === 'different_moment') {
    return { candidate_status: 'excluded', exclusion_reason: 'different_moment' };
  }
  if (c.viewer_confirmation === 'same_moment' && c.partner_confirmation === 'same_moment') {
    return { candidate_status: 'confirmed', exclusion_reason: null };
  }
  return { candidate_status: 'awaiting_confirmation', exclusion_reason: null };
}

// GET /rooms/{id}/candidates 응답의 items
export function candidateItems(data, now = Date.now()) {
  if (!data?.candidates) return [];
  return data.candidates.map((c) => {
    const withPartner = {
      ...c,
      partner_visibility: 'approved',
      partner_confirmation: partnerConfirmation(data, c, now),
    };
    const status = candidateStatus(withPartner);
    const shared = withPartner.viewer_visibility === 'approved';
    return {
      ...withPartner,
      ...status,
      photos: shared
        ? [
            { user_id: VIEWER_ID, ...c.viewer_owned_photos[0] },
            { user_id: PARTNER_ID, photo_id: `${c.candidate_id}-friend`, captured_at: c.viewer_owned_photos[0].captured_at, preview_url: null },
          ]
        : [],
    };
  });
}

// 내 사진 한 장(후보, 회고 항목 공통)
export const myPhoto = (item) => item.photos?.find((p) => p.user_id === VIEWER_ID) || item.viewer_owned_photos?.[0] || {};

// 같은 순간 확인 화면에 보일 후보: 두 사람 모두 공개한 후보
export const sharedCandidates = (data, now) =>
  candidateItems(data, now).filter((c) => c.viewer_visibility === 'approved' && c.partner_visibility === 'approved');

// GET /rooms/{id} 의 status와 제출 상태
export function roomState(data, now = Date.now()) {
  if (!data || !data.submitted_at) return { status: 'awaiting_submission', viewer_submission: 'pending', partner_submission: 'submitted' };
  const t = now - data.submitted_at;
  const submitted = { viewer_submission: 'submitted' };
  if (t < FRIEND_SUBMIT_MS) return { status: 'awaiting_submission', ...submitted, partner_submission: 'pending' };
  const both = { ...submitted, partner_submission: 'submitted' };
  if (data.job_failed) return { status: 'analysis_failed', ...both };
  if (t < ANALYSIS_DONE_MS) return { status: 'analyzing', ...both };
  const items = candidateItems(data, now);
  if (items.length === 0) return { status: 'no_candidates', ...both };
  const open = items.some((c) => c.candidate_status === 'awaiting_visibility' || c.candidate_status === 'awaiting_confirmation');
  if (open) return { status: 'reviewing', ...both };
  return { status: items.some((c) => c.candidate_status === 'confirmed') ? 'recap_ready' : 'no_candidates', ...both };
}

// 개발용: 방 상태를 바로 바꿔요.
export async function forceStatus(roomId, status) {
  const data = await load(roomId);
  if (!data) return null;
  const now = Date.now();
  const at = { awaiting_submission: now, analyzing: now - FRIEND_SUBMIT_MS, reviewing: now - ANALYSIS_DONE_MS }[status];
  return save(roomId, { ...data, job_failed: status === 'analysis_failed', submitted_at: at ?? data.submitted_at });
}

// POST /rooms/{id}/analysis/retry: 같은 사진으로 분석을 다시 해요.
export async function retryAnalysis(roomId) {
  const data = await load(roomId);
  if (!data) return null;
  return save(roomId, { ...data, job_failed: false, submitted_at: Date.now() - FRIEND_SUBMIT_MS });
}

// PUT /rooms/{id}/visibility  items: [{candidate_id, approved}]
// 확인이 끝난 후보도 거둘 수 있어요. 거두면 회고에서 빠져요.
export async function saveVisibility(roomId, items) {
  const data = await load(roomId);
  const byId = new Map(items.map((it) => [it.candidate_id, it.approved]));
  const candidates = data.candidates.map((c) =>
    byId.has(c.candidate_id) ? { ...c, viewer_visibility: byId.get(c.candidate_id) ? 'approved' : 'declined' } : c,
  );
  return save(roomId, { ...data, candidates });
}

// PUT /rooms/{id}/candidates/{candidate_id}/confirmation  decision: same_moment | different_moment
// 공개한 후보에 모두 답하면 그때부터 친구 답을 흉내 내요.
export async function confirm(roomId, candidateId, decision) {
  const data = await load(roomId);
  const candidates = data.candidates.map((c) => (c.candidate_id === candidateId ? { ...c, viewer_confirmation: decision } : c));
  const shared = candidates.filter((c) => c.viewer_visibility === 'approved');
  const allAnswered = shared.length > 0 && shared.every((c) => c.viewer_confirmation !== 'pending');
  const viewer_done_at = allAnswered ? data.viewer_done_at || Date.now() : null;
  return save(roomId, { ...data, candidates, viewer_done_at });
}

// GET /rooms/{id}/recap 의 items: 두 사람 모두 same_moment인 후보
export function recapItems(data, now = Date.now()) {
  return candidateItems(data, now)
    .filter((c) => c.candidate_status === 'confirmed')
    .map(({ candidate_id, event_date, match, photos }) => ({ candidate_id, event_date, match, photos }));
}

// 내가 확인할 것이 남았는지(서버에 저장하지 않고 후보 목록에서 계산)
export const viewerConfirmDone = (data, now) => {
  const list = sharedCandidates(data, now);
  return list.length > 0 && list.every((c) => c.viewer_confirmation !== 'pending');
};
// 친구 확인이 끝났는지
export const partnerConfirmDone = (data, now) =>
  sharedCandidates(data, now)
    .filter((c) => c.viewer_confirmation === 'same_moment')
    .every((c) => c.partner_confirmation !== 'pending');

// 휴대폰에 저장한 예시 데이터 지우기(앨범 나가기, 탈퇴). 서버 API가 아니에요.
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
  const { status, viewer_submission } = roomState(data, now);
  if (viewer_submission === 'pending') return { icon: 'wait', label: '사진 고르는 중', meta: '사진 고르는 중', route: 'Select' };
  if (status === 'awaiting_submission' || status === 'analyzing') return { icon: 'busy', label: '분석 중', meta: '분석 중', route: 'Status' };
  // 분석 실패, 후보 없음은 앨범 목록에서 따로 알리지 않고 다른 앨범과 똑같이 보여 줘요. 누르면 07.5로 가요.
  if (status === 'analysis_failed') return { icon: null, label: '', meta: '', route: 'Empty', params: { kind: 'analysis_failed' } };
  if (status === 'no_candidates') return { icon: null, label: '', meta: '', route: 'Empty', params: { kind: 'no_candidates' } };
  if (!viewerConfirmDone(data, now)) return { icon: 'busy', label: '후보 확인', meta: '같은 순간을 확인해 주세요', route: 'Status' };
  if (!partnerConfirmDone(data, now)) return { icon: 'wait', label: '친구 확인 중', meta: '친구가 확인하고 있어요', route: 'WaitConfirm' };
  const moments = recapItems(data, now);
  return { icon: 'done', label: '회고 완성', meta: `${moments.length}개의 순간`, route: 'AlbumDetail', done: true };
}

// 날짜 표시: 11월 14일 오후 2:30 (ISO 문자열이나 밀리초)
export function formatWhen(time) {
  if (!time) return '시각 모름';
  const d = new Date(time);
  const h = d.getHours();
  const ampm = h < 12 ? '오전' : '오후';
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${d.getMonth() + 1}월 ${d.getDate()}일 ${ampm} ${h12}:${String(d.getMinutes()).padStart(2, '0')}`;
}
