import { albumPage, reconcileYearbook } from '../photos/yearbookBook.js';

export const YEARBOOK_TEST_ROOM = 'kan-87-yearbook-fixture';

// 테스트 사진은 앱에 넣지 않고(출시 앱 용량, KAN-95) 공개 저장소에서 받아요. 예시 모드에서만 써요.
const TEST_IMAGE_BASE = 'https://raw.githubusercontent.com/Rewind-Us/Our-year/develop/app/assets/yearbook/test-room/';
export const YEARBOOK_TEST_IMAGES = [
  ['04-bus-window-portrait.jpg', '05-last-coffee-square.jpg', '06-two-mugs-wide.jpg'],
  ['13-tangerine-square.jpg', '17-winter-lights-wide.jpg', '18-first-snow-portrait.jpg'],
].map((names) => names.map((name) => TEST_IMAGE_BASE + name));

export const YEARBOOK_TEST_SCENARIOS = [
  { id: 'matched', label: '잇기 결과 있음', status: 'recap_ready' },
  { id: 'waiting', label: '친구 미제출', status: 'awaiting_submission' },
  { id: 'empty', label: '매칭 0건', status: 'no_candidates' },
];

export function yearbookTestRoom(year, images, { scenario = 'matched', revokedMonth } = {}) {
  const { status } = YEARBOOK_TEST_SCENARIOS.find(({ id }) => id === scenario);
  const months = [11, 12];
  const sources = new Map();
  const original = {};
  const pairs = months.map((month, index) => {
    const date = new Date(year, month - 1, 8, 12).getTime();
    const photo = { id: `test-original-${month}`, creationTime: date, uri: images[index][0] };
    sources.set(photo.id, photo);
    original[month] = albumPage(photo, 'manual');
    return {
      candidate_id: `test-pair-${month}`,
      viewer_id: 'test-me',
      viewer_owned_photos: [],
      match: { kind: 'same_scene', time_gap_minutes: 1 },
      photos: [
        { user_id: 'test-me', captured_at: date + 86_400_000, preview_url: images[index][1] },
        { user_id: 'test-friend', captured_at: date + 86_460_000, preview_url: images[index][2] },
      ],
    };
  });
  const recap = scenario === 'matched' ? pairs.filter((_, index) => months[index] !== revokedMonth) : [];
  return { months, sources, original, data: { server: true, status, candidates: recap, recap } };
}

export function seedYearbookTestBook(book, fixture, links) {
  return reconcileYearbook(
    { ...book, months: { ...fixture.original, ...book.months } },
    fixture.sources,
    links,
    { fullAccess: true, linksKnown: true },
  );
}
