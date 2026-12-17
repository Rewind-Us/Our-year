// 이어북 영상의 장면 순서와 길이(KAN-88).
// 표지 → 달마다 한 장면(잇기로 바꾼 달은 나와 친구 사진을 나란히) → 끝 장면.
// 영상 길이는 15~30초가 되게 달 장면 길이를 맞춰요(릴스, 스토리용).

export const VIDEO_SIZE = { width: 1080, height: 1920 };
export const COVER_SECONDS = 1.6;
export const END_SECONDS = 1.8;
const MIN_TOTAL = 15;
const MAX_TOTAL = 30;

export function videoScenes(pages, { year, title }) {
  const photos = (pages || []).filter((page) => page?.uri);
  if (!photos.length) return [];
  const body = Math.min(MAX_TOTAL, Math.max(MIN_TOTAL, photos.length * 2)) - COVER_SECONDS - END_SECONDS;
  const each = Math.round((body / photos.length) * 10) / 10;
  return [
    { key: 'cover', kind: 'cover', year, title, seconds: COVER_SECONDS },
    ...photos.map((page) => ({
      key: `month-${page.month}`,
      kind: 'page',
      month: page.month,
      uri: page.uri,
      friendUri: page.friendUri || null,
      seconds: each,
    })),
    { key: 'end', kind: 'end', year, title, seconds: END_SECONDS },
  ];
}

// 장면에 들어가는 사진 출처(불러오기를 기다릴 대상).
export function sceneSources(scene) {
  return [scene.uri, scene.friendUri].filter(Boolean);
}
