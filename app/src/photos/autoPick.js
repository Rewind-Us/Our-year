import { cameraPhotos } from './screenshotFilter.js';

// 04 사진 고르기에서 잇기에 낼 사진을 앱이 먼저 골라요(KAN-143).
// 두 사람이 시각 맞추기에 동의하면 서버가 겹친 시각을 알려 주고(server/app/time_match.py), 그 시각의 사진을 골라요.
//   photoMinutes(보낼 시각) → 서버 → rankByMinutes(겹친 시각의 사진)
// 시각을 보내지 않으면 rankPhotos가 내 사진만 보고 골라요. 이때는 서로 무엇을 골랐는지 몰라요. 그런데 서버는 두 사람 사진의 시각이 30분 안에서 겹칠 때만 비교해요.
// 그래서 친구 휴대폰에서도 같은 답이 나올 만한 기준만 써요. 가상 사진첩으로 고른 값이에요(docs/engineering/linking.md).
//   1. 2시간 넘게 비면 끊어서 외출로 나눠요. 서버가 사진을 나누는 기준과 같아요.
//   2. 외출은 여러 때에 걸쳐 찍었을수록, 금토일일수록, 그 달에서 앞선 외출일수록 먼저예요.
//   3. 한 외출에 몰지 않고 여러 외출에 나눠 줘요. 한 장 고를 때마다 그 외출의 다음 순서가 뒤로 가요.
//   4. 외출 안에서는 13시나 19시에 가까운 사진부터 골라요. 약속한 시각이 같으면 따로 골라도 같은 자리 사진이 겹쳐요.
const MINUTE = 60 * 1000;
const OUTING_GAP = 120 * MINUTE; // 서버 linking_v1/config.json의 event_gap_min
const SLOT = 5 * MINUTE; // 연사와 한꺼번에 저장한 사진은 5분에 한 장으로 봐요.
const MEET_HOURS = [19, 13];
const WEEKEND = new Set([5, 6, 0]);
const WEEKEND_WEIGHT = 1.6;
const SIZE_POWER = 0.25;
const NEXT_PHOTO = 0.7;
const MONTH_BONUS = 0.5;

function splitOutings(photos) {
  const outings = [];
  for (const photo of photos) {
    const last = outings.at(-1);
    if (last && photo.creationTime - last.at(-1).creationTime <= OUTING_GAP) last.push(photo);
    else outings.push([photo]);
  }
  return outings;
}

// 5분마다 가운데 한 장만 남겨요.
function onePerSlot(photos) {
  const slots = new Map();
  for (const photo of photos) {
    const key = Math.floor(photo.creationTime / SLOT);
    if (!slots.has(key)) slots.set(key, []);
    slots.get(key).push(photo);
  }
  return [...slots.values()].map((group) => group[Math.floor(group.length / 2)]);
}

function hoursFromMeeting({ creationTime }) {
  const at = new Date(creationTime);
  const hour = at.getHours() + at.getMinutes() / 60;
  return Math.min(...MEET_HOURS.map((meet) => Math.abs(hour - meet)));
}

const minuteOf = ({ creationTime }) => Math.floor(creationTime / MINUTE);
const MAX_MINUTES = 20000; // 서버 photo_times.py의 MAX_MINUTES

const timedPhotos = (photos) => cameraPhotos(photos)
  .filter(({ creationTime }) => Number.isFinite(creationTime) && creationTime > 0)
  .sort((a, b) => a.creationTime - b.creationTime);

// 서버로 보낼 찍은 시각(1970년부터 센 분)이에요. 사진 ID나 위치는 넣지 않아요.
export function photoMinutes(photos) {
  return [...new Set(timedPhotos(photos).map(minuteOf))].slice(-MAX_MINUTES);
}

// 서버가 돌려준 시각 순서대로 그때 찍은 사진 ID를 늘어놓아요. 같은 1분에 여러 장이면 가운데 한 장이에요.
export function rankByMinutes(photos, minutes) {
  const byMinute = new Map();
  for (const photo of timedPhotos(photos)) {
    const key = minuteOf(photo);
    if (!byMinute.has(key)) byMinute.set(key, []);
    byMinute.get(key).push(photo);
  }
  return minutes.flatMap((minute) => {
    const group = byMinute.get(minute);
    return group ? [group[Math.floor(group.length / 2)].id] : [];
  });
}

// 시각을 맞추지 않을 때, 한 해 사진을 먼저 낼 순서로 늘어놓은 사진 ID예요. 화면 캡처, 저장한 그림, 촬영 시각이 없는 사진은 빼요.
export function rankPhotos(photos) {
  const outings = splitOutings(timedPhotos(photos)).map((group) => {
    const start = new Date(group[0].creationTime);
    const picks = onePerSlot(group).sort((a, b) => hoursFromMeeting(a) - hoursFromMeeting(b) || a.creationTime - b.creationTime);
    const weight = picks.length ** SIZE_POWER * (WEEKEND.has(start.getDay()) ? WEEKEND_WEIGHT : 1);
    return { month: start.getMonth(), picks, weight };
  }).sort((a, b) => b.weight - a.weight || b.picks[0].creationTime - a.picks[0].creationTime);

  const seenInMonth = new Map();
  const ranked = [];
  for (const { month, picks, weight } of outings) {
    const place = (seenInMonth.get(month) ?? 0) + 1;
    seenInMonth.set(month, place);
    const first = weight * (1 + MONTH_BONUS / place);
    picks.forEach((photo, i) => ranked.push({ photo, score: first * NEXT_PHOTO ** i }));
  }
  return ranked
    .sort((a, b) => b.score - a.score || b.photo.creationTime - a.photo.creationTime)
    .map(({ photo }) => photo.id);
}
