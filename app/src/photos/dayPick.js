// 사진 고르기를 날짜부터 할 수 있게 하는 도우미예요(1.1).
// 친구와 같이 있던 날을 통째로 고르면, 한도를 넘을 때는 그날 사진을 시간 순서대로 골고루 골라요.

// 사진을 찍은 날짜별로 묶어요. 들어온 순서(최근 사진 먼저)를 그대로 지켜요.
export function groupByDay(photos) {
  const days = [];
  let current = null;
  for (const photo of photos) {
    const day = new Date(photo.creationTime).getDate();
    if (!current || current.day !== day) {
      current = { day, photos: [] };
      days.push(current);
    }
    current.photos.push(photo);
  }
  return days;
}

// ids에서 n장을 앞뒤 고르게 뽑아요. n이 전체보다 크면 전부, 0 이하면 하나도 안 골라요.
export function spreadPick(ids, n) {
  if (n >= ids.length) return ids.slice();
  if (n <= 0) return [];
  const picked = [];
  for (let i = 0; i < n; i += 1) picked.push(ids[Math.floor((i * ids.length) / n)]);
  return picked;
}

// 하루 묶음을 눌렀을 때 그날에서 고를 사진이에요. limit이 null이면 한도가 없어요.
// selectedCount는 지금 전체에서 고른 장수, alreadyInDay는 그중 이 날에 있는 장수예요.
export function dayPickIds(ids, { limit, selectedCount, alreadyInDay }) {
  if (limit === null) return ids.slice();
  return spreadPick(ids, limit - (selectedCount - alreadyInDay));
}
