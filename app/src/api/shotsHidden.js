import { DEMO_MODE } from '../config';
import { ApiError, api } from './client';

// 숨긴 캡처 목록과 복구예요(docs/shots-api.md의 캡처 계약).
// 실제 모드는 client.js의 요청 함수와 오류 처리를 그대로 쓰고,
// 예시 모드에서는 아래 가짜 캡처 3장을 돌려줘요.

// GET /shots 항목 모양이에요. 예시 이름은 지어낸 가게 이름만 써요.
const mockShot = (shot_id, overrides = {}) => ({
  shot_id,
  client_shot_id: shot_id,
  saved_at: '2026-04-12T12:03:00Z',
  status: 'done',
  error_code: null,
  created_at: '2026-12-06T03:00:00Z',
  updated_at: '2026-12-06T03:02:00Z',
  target: null,
  activity: null,
  action_type: null,
  category_id: null,
  category_version: 1,
  p_skip: null,
  model_hidden: true,
  user_title: null,
  user_activity: null,
  user_restored: false,
  decision: null,
  display_title: null,
  hidden: true,
  preview_url: null,
  ...overrides,
});

let hiddenMock = [
  mockShot('mock-hidden-1', {
    target: '모래알 빵집',
    activity: '빵 맛보기',
    action_type: 'EAT',
    category_id: 'food',
    p_skip: 0.42,
    display_title: '모래알 빵집',
  }),
  mockShot('mock-hidden-2', {
    saved_at: '2026-03-08T12:03:00Z',
    target: '구름정원 카페',
    activity: '커피 마시기',
    action_type: 'EAT',
    category_id: 'food',
    p_skip: 0.47,
    display_title: '구름정원 카페',
  }),
  mockShot('mock-hidden-3', {
    saved_at: '2026-02-01T12:03:00Z',
    p_skip: 0.55,
  }),
];

// 숨긴 캡처만 한 페이지씩 받아요. 다음 페이지는 next_cursor를 그대로 보내요.
export async function listHiddenShots({ cursor } = {}) {
  if (DEMO_MODE) {
    const items = cursor ? [] : hiddenMock.filter((shot) => shot.hidden).map((shot) => ({ ...shot }));
    return { items, next_cursor: null };
  }
  const query = cursor ? `?hidden_only=true&cursor=${encodeURIComponent(cursor)}` : '?hidden_only=true';
  return api.get(`/shots${query}`);
}

// 모델이 숨긴 캡처를 되돌려요.
export async function restoreShot(shotId) {
  if (DEMO_MODE) {
    const index = hiddenMock.findIndex((shot) => shot.shot_id === shotId);
    if (index < 0) {
      throw new ApiError({ status: 404, code: 'shot_not_found', message: '캡처를 찾을 수 없어요.' });
    }
    hiddenMock[index] = {
      ...hiddenMock[index],
      user_restored: true,
      hidden: false,
      updated_at: new Date().toISOString(),
    };
    return { ...hiddenMock[index] };
  }
  return api.patch(`/shots/${encodeURIComponent(shotId)}`, { user_restored: true });
}
