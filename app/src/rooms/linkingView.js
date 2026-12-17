import { getAuthorizationHeaders } from '../api/client';
import { getRoom } from '../api/endpoints';
import { getCandidates, getRecap, updateConfirmation, updateVisibility } from '../api/linking';
import { API_URL, DEMO_MODE } from '../config';
import * as demo from './linkingMock';

export { formatWhen, matchLabel } from './linkingMock';

const HAS_CANDIDATES = ['reviewing', 'recap_ready', 'no_candidates'];

export async function readLinking(room, options) {
  if (DEMO_MODE) return demo.getLinking(room.id);
  if (!HAS_CANDIDATES.includes(room.status)) return { server: true, status: room.status, candidates: [], recap: [] };
  const [candidates, recap, headers] = await Promise.all([
    getCandidates(room.id, options),
    room.status === 'recap_ready' ? getRecap(room.id, options).catch((error) => {
      if (error.code === 'recap_not_ready') return null;
      throw error;
    }) : null,
    getAuthorizationHeaders(),
  ]);
  const attachPhotos = (item) => {
    const addSource = (photo) => {
      const path = `/rooms/${room.id}/photos/${photo.photo_id}/preview`;
      return { ...photo, preview_url: headers.Authorization ? { uri: API_URL + path, headers } : null };
    };
    return {
      ...item,
      viewer_id: room.viewer_id,
      viewer_owned_photos: (item.viewer_owned_photos || []).map(addSource),
      photos: item.photos.map(addSource),
    };
  };
  return {
    server: true,
    status: room.status,
    candidates: candidates.round === room.round ? candidates.items.map(attachPhotos) : [],
    recap: recap?.round === room.round ? recap.items.map(attachPhotos) : [],
  };
}

export const candidateItems = (data, now) => data?.server ? data.candidates : demo.candidateItems(data, now);
export const recapItems = (data, now) => data?.server ? data.recap : demo.recapItems(data, now);
export const sharedCandidates = (data, now) => candidateItems(data, now)
  .filter((candidate) => candidate.viewer_visibility === 'approved' && candidate.partner_visibility === 'approved');
export const myPhoto = (item) => item.viewer_id
  ? item.photos.find((photo) => photo.user_id === item.viewer_id) || item.viewer_owned_photos[0] || {}
  : demo.myPhoto(item);
export const friendPhoto = (item) => item.viewer_id ? item.photos.find((photo) => photo.user_id !== item.viewer_id) : null;
export const partnerConfirmDone = (data, now) => data?.server ? data.status === 'recap_ready' : demo.partnerConfirmDone(data, now);

export async function loadLinking(roomId, options) {
  const room = await getRoom(roomId, options);
  return { room, data: await readLinking(room, options) };
}

export const saveVisibility = (roomId, items) =>
  DEMO_MODE ? demo.saveVisibility(roomId, items) : updateVisibility(roomId, items);

export const confirm = (roomId, candidateId, decision) =>
  DEMO_MODE ? demo.confirm(roomId, candidateId, decision) : updateConfirmation(roomId, candidateId, decision);
