import { api } from './client';

const shotPath = (shotId) => `/shots/${encodeURIComponent(shotId)}`;

export const getShotCategories = (options) => api.get('/shots/categories', options);

export function getShots(filters = {}, options) {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(filters)) {
    if (value !== undefined && value !== null) query.set(name, String(value));
  }
  const search = query.toString();
  return api.get(search ? `/shots?${search}` : '/shots', options);
}

export async function getAllShots(filters, options) {
  const items = new Map();
  let cursor;
  do {
    const page = await getShots({ ...filters, limit: 100, cursor }, options);
    for (const shot of page.items) items.set(shot.shot_id, shot);
    cursor = page.next_cursor;
  } while (cursor);
  return [...items.values()];
}

export const uploadShot = (form, options) => api.post('/shots', form, options);
// 아이폰이 읽은 글자만 보내요. 이미지는 보내지 않아요(KAN-128).
export const uploadShotText = (body, options) => api.post('/shots/text', body, options);
export const getShot = (shotId, options) => api.get(shotPath(shotId), options);
export const updateShot = (shotId, patch, options) => api.patch(shotPath(shotId), patch, options);
export const deleteShot = (shotId, options) => api.delete(shotPath(shotId), undefined, options);
// 글자만 올린 캡처는 서버에 글자가 남아 있지 않아서 ocr을 다시 보내요.
export const retryShot = (shotId, ocr, options) => (
  api.post(`${shotPath(shotId)}/analysis/retry`, ocr ? { ocr } : undefined, options)
);
