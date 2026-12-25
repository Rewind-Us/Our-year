import { groupByDay } from './dayPick.js';

// 04 사진 고르기의 선택 상태예요(KAN-143). 앱이 고른 사진(auto)과 사용자가 고른 사진(mine)을 나눠 둬요.
// 한도가 찼을 때 사용자가 사진을 더하면 앱이 고른 사진이 뒤 순서부터 자리를 내줘요. 사용자가 고른 사진은 앱이 빼지 않아요.
// removed는 사용자가 뺀 사진, faded는 그중 아직 화면에 흐리게 남겨 둔 사진이에요(다시 누르면 돌아와요).
export const EMPTY_SELECTION = { auto: new Set(), mine: new Set(), removed: new Set(), faded: new Set() };

export const isSelected = ({ auto, mine }, id) => auto.has(id) || mine.has(id);
export const selectedCount = ({ auto, mine }) => auto.size + mine.size;

const without = (set, ids) => {
  const drop = new Set(ids);
  return new Set([...set].filter((id) => !drop.has(id)));
};

export const dayKey = (time) => {
  const at = new Date(time);
  return `${at.getMonth() + 1}-${at.getDate()}`;
};

// 빈자리를 ranked 순서대로 채워요. 사용자가 통째로 뺀 날은 건너뛰어요.
// 이미 냈던 날(submitted)은 다른 날을 다 쓴 뒤에, 그중에서도 냈던 사진은 맨 뒤에 골라요. 같은 사진을 다시 내면 결과도 같아서예요.
// 방마다 올릴 수 있는 장수가 정해져 있어서, 새로 올릴 사진은 uploadLimit까지만 골라요.
export function fillSelection(state, ranked, dayOf, { limit, submitted = [], uploaded = [], uploadLimit = Infinity }) {
  const kept = new Set([...state.auto, ...state.mine].map((id) => dayOf.get(id)));
  const skippedDays = new Set([...state.removed].map((id) => dayOf.get(id)).filter((day) => !kept.has(day)));
  const tried = new Set(submitted);
  const triedDays = new Set(submitted.map((id) => dayOf.get(id)).filter(Boolean));
  const usable = ranked.filter((id) => !isSelected(state, id) && !state.removed.has(id) && !skippedDays.has(dayOf.get(id)));
  const order = [
    ...usable.filter((id) => !triedDays.has(dayOf.get(id))),
    ...usable.filter((id) => triedDays.has(dayOf.get(id)) && !tried.has(id)),
    ...usable.filter((id) => tried.has(id)),
  ];
  const onServer = new Set(uploaded);
  let room = limit === null ? Infinity : limit - selectedCount(state);
  let uploads = uploadLimit - onServer.size - [...state.auto, ...state.mine].filter((id) => !onServer.has(id)).length;
  const auto = new Set(state.auto);
  for (const id of order) {
    if (room <= 0) break;
    if (!onServer.has(id)) {
      if (uploads <= 0) continue;
      uploads -= 1;
    }
    auto.add(id);
    room -= 1;
  }
  return { ...state, auto, faded: new Set() };
}

export function addPhotos(state, ids, ranked, limit) {
  const mine = new Set([...state.mine, ...ids]);
  let auto = without(state.auto, ids);
  const extra = limit === null ? 0 : Math.min(auto.size, mine.size + auto.size - limit);
  if (extra > 0) auto = without(auto, ranked.filter((id) => auto.has(id)).slice(-extra));
  return { auto, mine, removed: without(state.removed, ids), faded: without(state.faded, ids) };
}

export function removePhotos(state, ids) {
  const wasOn = ids.filter((id) => isSelected(state, id));
  return {
    auto: without(state.auto, ids),
    mine: without(state.mine, ids),
    removed: new Set([...state.removed, ...ids]),
    faded: new Set([...state.faded, ...wasOn]),
  };
}

// 사진첩에서 사라진 사진(지우거나 접근을 거둔 사진)을 선택에서 빼요.
export function keepAvailable(state, dayOf) {
  const keep = (set) => new Set([...set].filter((id) => dayOf.has(id)));
  return { auto: keep(state.auto), mine: keep(state.mine), removed: keep(state.removed), faded: keep(state.faded) };
}

const COLUMNS = 4;

function photoRows(key, photos, month) {
  const rows = [];
  for (let i = 0; i < photos.length; i += COLUMNS) {
    rows.push({ type: 'photos', key: `${key}-${i}`, month, photos: photos.slice(i, i + COLUMNS) });
  }
  return rows;
}

// 「고른 사진」 목록의 줄. 고른 사진과 방금 뺀 사진만 달별로 보여 줘요.
export function pickedRows(months, state) {
  return months.flatMap(({ month, photos }) => {
    const shown = photos.filter(({ id }) => isSelected(state, id) || state.faded.has(id));
    if (shown.length === 0) return [];
    const count = shown.filter(({ id }) => isSelected(state, id)).length;
    return [{ type: 'month', key: `m${month}`, month, count }, ...photoRows(`m${month}`, shown, month)];
  });
}

// 「전체 사진」 목록의 줄. 달, 날짜, 사진 네 장씩이에요. 보이는 줄만 그려서 사진이 많아도 느려지지 않아요.
export function libraryRows(months) {
  return months.flatMap(({ month, photos }) => [
    { type: 'month', key: `m${month}`, month, count: photos.length, ids: photos.map(({ id }) => id) },
    ...groupByDay(photos).flatMap(({ day, photos: dayPhotos }) => [
      { type: 'day', key: `d${month}-${day}`, month, day, ids: dayPhotos.map(({ id }) => id) },
      ...photoRows(`d${month}-${day}`, dayPhotos, month),
    ]),
  ]);
}
