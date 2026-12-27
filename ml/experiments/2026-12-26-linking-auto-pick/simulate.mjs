// 두 사람의 가상 1년 사진첩을 만들어, 따로 고른 60장이 얼마나 겹치는지 규칙끼리 비교해요.
// 앱의 app/src/photos/autoPick.js와 photoSelection.js를 그대로 불러와요. 실제 사진은 쓰지 않아요.
// 시각 맞추기는 서버의 server/app/time_match.py를 파이썬으로 불러요(python3 필요, 설치할 것은 없어요).
// 실행: node ml/experiments/2026-12-26-linking-auto-pick/simulate.mjs [시나리오마다 몇 쌍, 기본 40]
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { rankByMinutes, rankPhotos } from '../../../app/src/photos/autoPick.js';
import { EMPTY_SELECTION, dayKey, fillSelection, isSelected, removePhotos } from '../../../app/src/photos/photoSelection.js';

const MIN = 60000;
const DAY = 1440 * MIN;
const YEAR = new Date(2026, 0, 1).getTime();
const LIMIT = 60;

// ---------- 난수 ----------
let seed = 1;
function rand() {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}
const normal = () => Math.sqrt(-2 * Math.log(rand() + 1e-12)) * Math.cos(2 * Math.PI * rand());
function poisson(mean) {
  if (mean > 50) return Math.max(0, Math.round(mean + Math.sqrt(mean) * normal()));
  let n = -1;
  for (let p = 1; p > Math.exp(-mean); n += 1) p *= rand();
  return n;
}
// 금토일에 몰린 정도(weekend)를 정해 하루를 뽑아요.
function randomDay(weekend) {
  for (;;) {
    const day = Math.floor(rand() * 358);
    const isWeekend = [0, 5, 6].includes(new Date(YEAR + day * DAY).getDay());
    if (rand() < (isWeekend ? (weekend * 4) / 3 : 1 - weekend)) return day;
  }
}

// ---------- 사진첩 ----------
let nextId = 0;
let nextPlace = 0;
const shoot = (person, time, place = 0) => person.photos.push({ id: `p${(nextId += 1)}`, creationTime: time, place });

// 자리를 1~여러 곳 옮겨 다니는 외출 한 번. 같이 있던 외출이면 place에 자리 번호를 남겨 정답으로 써요.
// sameMoments는 두 사람이 같은 때(음식이 나왔을 때 등)에 셔터를 누르는 정도예요.
function outing(day, people, { together = false, sameMoments, places = 1 + poisson(1.3), uniformStart }) {
  let time = YEAR + day * DAY + (uniformStart ? (9 + rand() * 11) * 60 : (rand() < 0.6 ? 17 : 11) * 60 + rand() * 150) * MIN;
  const mood = people.map((p) => p.rate * Math.exp(0.6 * normal()));
  for (let i = 0; i < places; i += 1) {
    const length = (40 + rand() * 80) * MIN;
    const place = (nextPlace += 1);
    const fun = Math.exp(0.7 * normal());
    const peaks = [rand(), rand()];
    people.forEach((person, k) => {
      for (let n = poisson(mood[k] * fun * 3); n > 0; n -= 1) {
        const x = rand() < sameMoments ? peaks[rand() < 0.6 ? 0 : 1] + 0.04 * normal() : rand();
        const at = time + Math.min(1, Math.max(0, x)) * length;
        const burst = rand() < 0.12 ? 2 + Math.floor(rand() * 10) : 1;
        for (let j = 0; j < burst; j += 1) shoot(person, at + j * 1500, together ? place : 0);
      }
    });
    time += length + (5 + rand() * 25) * MIN;
  }
}

function makePair({ meets, trips, solo, soloTrips, rate, sameMoments }, uniformStart) {
  const people = [0, 1].map(() => ({ rate: rate * Math.exp(0.5 * normal()), photos: [] }));
  const opts = { sameMoments, uniformStart };
  for (let i = 0; i < meets; i += 1) outing(randomDay(0.65), people, { ...opts, together: true });
  for (let i = 0; i < trips; i += 1) {
    const day = randomDay(0.6);
    for (let k = 0; k < 3; k += 1) outing(day + k, people, { ...opts, together: true, places: 6 });
  }
  for (const person of people) {
    for (let i = 0; i < solo; i += 1) outing(randomDay(0.55), [person], opts);
    for (let i = 0; i < soloTrips; i += 1) {
      const day = randomDay(0.55);
      for (let k = 0; k < 4; k += 1) outing(day + k, [person], { ...opts, places: 6 });
    }
    // 이틀에 하루는 일상 사진 몇 장, 한 해 30번은 메신저 사진을 한꺼번에 저장해요.
    for (let day = 0; day < 362; day += 1) {
      if (rand() < 0.5) for (let n = 1 + poisson(1); n > 0; n -= 1) shoot(person, YEAR + day * DAY + (8 + rand() * 14) * 60 * MIN);
    }
    for (let i = 0; i < 30; i += 1) {
      const at = YEAR + rand() * 362 * DAY;
      for (let n = 3 + poisson(12); n > 0; n -= 1) shoot(person, at + n * 3000);
    }
    person.photos.sort((a, b) => a.creationTime - b.creationTime);
  }
  return people.map((p) => p.photos);
}

// ---------- 채점: 서버 pipeline.make_pools와 같은 시각 규칙 ----------
function splitEvents(photos) {
  const events = [];
  for (const photo of photos) {
    const last = events.at(-1);
    if (last && photo.creationTime - last.at(-1).creationTime <= 120 * MIN) last.push(photo);
    else events.push([photo]);
  }
  return events;
}

// 시각이 겹쳐 비교되는 묶음에 같은 자리 사진이 둘 다 있으면, 한 쌍마다 q의 확률로 모델이 잇는다고 봐요.
function judge(a, b, q = 0.5) {
  const tolerance = 30 * MIN;
  const missed = new Map();
  for (const x of splitEvents(a)) {
    for (const y of splitEvents(b)) {
      if (x[0].creationTime - tolerance > y.at(-1).creationTime || y[0].creationTime - tolerance > x.at(-1).creationTime) continue;
      for (const p of x) {
        if (!p.place) continue;
        const pairs = y.filter((other) => other.place === p.place).length;
        const day = dayKey(p.creationTime);
        if (pairs) missed.set(day, (missed.get(day) ?? 1) * (1 - q) ** Math.min(pairs, 400));
      }
    }
  }
  const all = [...missed.values()];
  return { days: all.reduce((sum, m) => sum + 1 - m, 0), none: all.reduce((product, m) => product * m, 1) };
}

// ---------- 고르는 규칙 ----------
const autoPick = (photos, corrections = 0) => {
  const days = new Map(photos.map((p) => [p.id, dayKey(p.creationTime)]));
  const together = new Set(photos.filter((p) => p.place).map((p) => days.get(p.id)));
  const ranked = rankPhotos(photos);
  let state = fillSelection(EMPTY_SELECTION, ranked, days, { limit: LIMIT });
  for (let i = 0; i < corrections; i += 1) {
    state = removePhotos(state, [...state.auto].filter((id) => !together.has(days.get(id))));
    state = fillSelection(state, ranked, days, { limit: LIMIT });
  }
  return photos.filter(({ id }) => isSelected(state, id));
};
// 12/13 제안: 달마다 사진이 가장 많은 날에서 5장
function busiestDayPerMonth(photos) {
  const byDay = Map.groupBy(photos, (p) => dayKey(p.creationTime));
  const best = new Map();
  for (const day of byDay.values()) {
    const month = new Date(day[0].creationTime).getMonth();
    if (day.length > (best.get(month)?.length ?? 0)) best.set(month, day);
  }
  return [...best.values()].flatMap((day) => day.filter((_, i) => Math.floor((i * 5) / day.length) !== Math.floor(((i - 1) * 5) / day.length)))
    .sort((a, b) => a.creationTime - b.creationTime);
}
// 시각 맞추기: 서버의 진짜 규칙(server/app/time_match.py)을 파이썬으로 한 번에 불러요. 시나리오마다 한 번만 불러서 빨라요.
const SERVER = fileURLToPath(new URL('../../../server', import.meta.url));
const MATCH = `
import json, sys
sys.path.insert(0, sys.argv[1])
from app import time_match
pairs = json.load(sys.stdin)
out = []
for window in (10, 30):
    time_match.WINDOW_MIN = window
    out.append([[time_match.match_minutes(a, b), time_match.match_minutes(b, a)] for a, b in pairs])
print(json.dumps(out))
`;
const minuteOf = ({ creationTime }) => Math.floor(creationTime / 60000);
function matchAll(all) {
  const input = JSON.stringify(all.map((pair) => pair.map((photos) => photos.map(minuteOf))));
  const run = spawnSync('python3', ['-c', MATCH, SERVER], { input, maxBuffer: 1 << 30, encoding: 'utf8' });
  if (run.status !== 0) throw new Error(run.stderr);
  return JSON.parse(run.stdout);
}
const byMinutes = (photos, minutes) => {
  const picked = new Set(rankByMinutes(photos, minutes).slice(0, LIMIT));
  return photos.filter(({ id }) => picked.has(id));
};

const RULES = {
  '최근 60장': (photos) => photos.slice(-LIMIT),
  '달마다 가장 많이 찍은 날 5장': busiestDayPerMonth,
  '혼자 고르기': (photos) => autoPick(photos),
  '혼자 고르고 친구 없던 날 한 번 빼고 채움': (photos) => autoPick(photos, 1),
  '시각 맞추기 ±10분': (photos, matched) => byMinutes(photos, matched[0]),
  '시각 맞추기 ±30분 (앱)': (photos, matched) => byMinutes(photos, matched[1]),
};

const base = { trips: 0, solo: 50, soloTrips: 2, rate: 1.5, sameMoments: 0.5 };
const SCENARIOS = {
  '한 달에 한 번 보는 친구': { ...base, meets: 12 },
  '한 달에 한 번, 사진을 많이 찍음': { ...base, meets: 12, solo: 70, soloTrips: 3, rate: 5 },
  '한 달에 한 번, 찍는 때가 제각각': { ...base, meets: 12, sameMoments: 0 },
  '한 달에 한 번, 조금만 찍음': { ...base, meets: 12, rate: 0.5, sameMoments: 0 },
  '한 달에 한 번, 아주 조금 찍음': { ...base, meets: 12, rate: 0.25, sameMoments: 0 },
  '한 달에 두 번 + 여행 1번': { ...base, meets: 24, trips: 1, solo: 40, rate: 2.5 },
  '일주일에 한 번 + 여행 2번': { ...base, meets: 48, trips: 2, solo: 20, soloTrips: 1, rate: 2.5 },
  '한 해에 여섯 번': { ...base, meets: 6, solo: 60, rate: 2 },
};

const pairs = Number(process.argv[2]) || 40;
for (const uniformStart of [false, true]) {
  console.log(`\n### 외출 시작 시각: ${uniformStart ? '9~20시 고르게' : '점심과 저녁'}\n`);
  console.log(`| 두 사람 | 둘 다 찍은 날 | ${Object.keys(RULES).join(' | ')} | ±30분 60장 중 친구와 있을 때 |\n| --- | --- | ${Object.keys(RULES).map(() => '---').join(' | ')} | --- |`);
  for (const [name, scenario] of Object.entries(SCENARIOS)) {
    const total = Object.fromEntries(Object.keys(RULES).map((rule) => [rule, { days: 0, none: 0 }]));
    let possible = 0;
    let withFriend = 0;
    const all = Array.from({ length: pairs }, (_, i) => {
      seed = 9000 + i;
      return makePair(scenario, uniformStart);
    });
    const [near, wide] = matchAll(all);
    for (const [i, [a, b]] of all.entries()) {
      possible += judge(a, b, 1).days / pairs;
      for (const [rule, pick] of Object.entries(RULES)) {
        const result = judge(pick(a, [near[i][0], wide[i][0]]), pick(b, [near[i][1], wide[i][1]]));
        total[rule].days += result.days / pairs;
        total[rule].none += result.none / pairs;
      }
    }
    for (const [i, [a]] of all.entries()) withFriend += byMinutes(a, wide[i][0]).filter((p) => p.place).length / pairs;
    const cells = Object.values(total).map(({ days, none }) => `${days.toFixed(1)}일 (0개 ${Math.round(none * 100)}%)`);
    console.log(`| ${name} | ${possible.toFixed(1)}일 | ${cells.join(' | ')} | ${withFriend.toFixed(0)}장 |`);
  }
}
