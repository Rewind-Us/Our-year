import { api } from './client';

// 서버 API를 한곳에 모았어요. 응답 모양은 server/README.md를 따라요.

// 내 정보
export const getMe = () => api.get('/me');
export const saveConsents = (items) => api.post('/me/consents', { items });
export const updateProfile = (fields) => api.patch('/me', fields);
// 회원 탈퇴. 방마다 나가면서 내 사진만 지우고(앨범은 친구에게 남음) 내 정보와 로그인 계정을 모두 지워요(KAN-99).
// Apple 가입자는 apple_authorization_code를 같이 보내 Apple 연결을 끊어요(KAN-82).
export const deleteMe = (body = {}) => api.delete('/me', body);

// 방과 초대
export const createRoom = () => api.post('/rooms', {});
export const getRoom = (roomId, options) => api.get(`/rooms/${roomId}`, options);
export const previewInvite = (code) => api.get(`/invites/${encodeURIComponent(code)}`, { auth: false });
export const joinRoom = (roomId, inviteCode) => api.post(`/rooms/${roomId}/join`, { invite_code: inviteCode });
// 앨범 나가기. 내 사진만 지워지고 앨범은 친구에게 남아요. 마지막 사람이 나가면 방이 지워져요(KAN-99, 12/10 결정).
export const leaveRoom = (roomId) => api.post(`/rooms/${roomId}/leave`, {});
// 올린 사진 모두 삭제. 내가 모든 앨범에 올린 사진만 지우고 앨범에는 남아요(KAN-52, 12/10 결정).
export const deleteMyPhotos = () => api.delete('/me/photos', {});

// 초대 코드만 알 때 방에 들어가요. 미리보기로 방 ID를 찾은 뒤 참여해요.
export async function joinRoomByCode(code) {
  const preview = await previewInvite(code);
  return joinRoom(preview.room_id, code);
}

// 초대 코드 입력값을 서버가 받는 모양으로 정리해요. 소문자, 하이픈, 공백은 서버도 받아요.
export function cleanInviteCode(raw) {
  return (raw || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
}

// 붙여넣은 글에서 초대 코드만 꺼내요. "초대 코드: K7Q2-MX9P" 같은 공유 메시지 전체를 붙여넣어도 돼요.
export function extractInviteCode(text) {
  const raw = text || '';
  const link = raw.match(/invite\/([A-Za-z0-9]{4}-?[A-Za-z0-9]{4})/);
  const labeled = raw.match(/코드[^A-Za-z0-9]*([A-Za-z0-9]{4}-?[A-Za-z0-9]{4})/);
  const any = raw.match(/\b([A-Za-z0-9]{4}-?[A-Za-z0-9]{4})\b/);
  const found = (link || labeled || any || [])[1];
  return cleanInviteCode(found || raw).slice(0, 8);
}

// 회고 공유 링크(KAN-78, KAN-89). 계약은 docs/share-api.md예요.
// 만들기를 다시 부르면 새 링크 대신 같은 링크에 내 동의를 더해 돌려줘요.
export const getShareLink = (roomId) => api.get(`/rooms/${roomId}/share-links`);
export const createShareLink = (roomId) => api.post(`/rooms/${roomId}/share-links`, {});
export const revokeShareLink = (roomId, linkId) => api.delete(`/rooms/${roomId}/share-links/${linkId}`, {});
