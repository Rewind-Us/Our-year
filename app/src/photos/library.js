import * as MediaLibrary from 'expo-media-library/legacy';

// 아이폰 사진첩에서 사진을 불러와요. (04 사진 고르기, 07.8 이어북)
const PAGE = 500;

// 한 해 사진을 불러와 달별로 묶어요. [{ month: 12, photos: [asset, ...] }, ...] 최근 달부터.
export async function loadYear(year, maxPages = 6) {
  const createdAfter = new Date(year, 0, 1).getTime();
  const createdBefore = new Date(year + 1, 0, 1).getTime();
  const assets = [];
  let after;
  for (let i = 0; i < maxPages; i += 1) {
    const page = await MediaLibrary.getAssetsAsync({
      mediaType: MediaLibrary.MediaType.photo,
      sortBy: [[MediaLibrary.SortBy.creationTime, false]],
      createdAfter,
      createdBefore,
      first: PAGE,
      after,
    });
    assets.push(...page.assets);
    if (!page.hasNextPage) break;
    after = page.endCursor;
  }
  const byMonth = new Map();
  for (const asset of assets) {
    const month = new Date(asset.creationTime).getMonth() + 1;
    if (!byMonth.has(month)) byMonth.set(month, []);
    byMonth.get(month).push(asset);
  }
  return [...byMonth.entries()].sort((a, b) => b[0] - a[0]).map(([month, photos]) => ({ month, photos }));
}

// 이어북 빈 달을 채울 사진을 규칙으로 골라요.
// 그 달에서 사진을 가장 많이 찍은 날(중요한 날일 가능성이 높아요)을 고르고, 그날 가운데쯤 찍은 사진 한 장.
// 나중에 이미지 모델(ml/picking)로 바꿀 수 있게 이 함수 하나로 모아 뒀어요.
export function pickForMonth(photos) {
  if (!photos || photos.length === 0) return null;
  const byDay = new Map();
  for (const p of photos) {
    const day = new Date(p.creationTime).getDate();
    if (!byDay.has(day)) byDay.set(day, []);
    byDay.get(day).push(p);
  }
  const [, busiest] = [...byDay.entries()].sort((a, b) => b[1].length - a[1].length)[0];
  const sorted = busiest.slice().sort((a, b) => a.creationTime - b.creationTime);
  return sorted[Math.floor(sorted.length / 2)];
}
