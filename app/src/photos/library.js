import * as MediaLibrary from 'expo-media-library/legacy';

// 아이폰 사진첩에서 사진을 불러와요. (04 사진 고르기, 07.8 이어북)
const PAGE = 500;

async function loadPhotos(createdAfter, createdBefore, maxPages, isCancelled = () => false, limit = Infinity, onProgress = () => {}) {
  const assets = [];
  let after;
  const cursors = new Set();
  for (let i = 0; i < maxPages && assets.length < limit && !isCancelled(); i += 1) {
    const page = await MediaLibrary.getAssetsAsync({
      mediaType: MediaLibrary.MediaType.photo,
      sortBy: [[MediaLibrary.SortBy.creationTime, false]],
      createdAfter,
      createdBefore,
      first: Math.min(PAGE, limit - assets.length),
      after,
    });
    assets.push(...page.assets);
    onProgress(assets.length);
    if (!page.hasNextPage || assets.length >= limit || i + 1 >= maxPages) break;
    // 부분 결과만으로 기기에 저장된 이어북 사진의 삭제 여부를 판단하지 않아요.
    if (!page.endCursor || cursors.has(page.endCursor)) throw new Error('Incomplete photo library scan');
    cursors.add(page.endCursor);
    after = page.endCursor;
  }
  return assets;
}

// 한 해 사진을 불러와 달별로 묶어요. [{ month: 12, photos: [asset, ...] }, ...] 최근 달부터.
// 끝까지 읽으려면 maxPages에 Infinity를 넣어요. onProgress에는 지금까지 읽은 장수가 와요.
export async function loadYear(year, maxPages, isCancelled, limit, onProgress) {
  const createdAfter = new Date(year, 0, 1).getTime();
  const createdBefore = new Date(year + 1, 0, 1).getTime();
  const assets = await loadPhotos(createdAfter - 1, createdBefore, maxPages, isCancelled, limit, onProgress);
  return groupYearPhotos(assets, year);
}

export async function loadMonth(year, month, isCancelled) {
  const start = new Date(year, month - 1, 1).getTime();
  const next = new Date(year, month, 1).getTime();
  return (await loadPhotos(start - 1, next, Infinity, isCancelled))
    .filter(({ creationTime }) => creationTime >= start && creationTime < next);
}

export function groupYearPhotos(assets, year) {
  const createdAfter = new Date(year, 0, 1).getTime();
  const createdBefore = new Date(year + 1, 0, 1).getTime();
  const byMonth = new Map();
  for (const asset of assets) {
    if (!(asset.creationTime >= createdAfter && asset.creationTime < createdBefore)) continue;
    const month = new Date(asset.creationTime).getMonth() + 1;
    if (!byMonth.has(month)) byMonth.set(month, []);
    byMonth.get(month).push(asset);
  }
  return [...byMonth.entries()].sort((a, b) => b[0] - a[0]).map(([month, photos]) => ({ month, photos }));
}

// 모델을 실행할 수 없는 환경에서 사용해요.
// 그 달에서 사진을 가장 많이 찍은 날(중요한 날일 가능성이 높아요)을 고르고, 그날 가운데쯤 찍은 사진 한 장.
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
