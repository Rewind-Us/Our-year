// 알림을 누르면 그 방의 알맞은 화면으로 가요(KAN-83, KAN-129).
// 서버 알림의 data는 { type, room_id }뿐이라, 분석 결과는 방 상태를 한 번 물어보고 정해요.
//   friend_joined      → 03 방 대기 (친구가 초대 코드로 들어왔어요, KAN-129)
//   friend_submitted   → 05 분석 상태
//   photo_times_waiting, photo_times_ready → 05를 거쳐 04 사진 고르기 (이미 냈으면 05에 남아요, KAN-143)
//   analysis_finished  → 06 공개 승인, 이미 공개 승인을 마쳤으면 06.5 후보 확인 (후보 없음이나 실패면 07.5)
//   friend_reviewed    → 위와 같아요 (친구만 확인을 마쳤을 때 와요. 같은 순간이 0개면 07.5)
//   recap_ready        → 07 회고 카드
//   friend_left        → 08.5 앨범 상세 (친구가 나가도 앨범은 남아요, KAN-99)
// 둘 다 확인을 마치면 friend_reviewed가 아니라 recap_ready가 와요(server/app/candidates.py).
// 방 상태를 못 읽으면 05로 가요. 05가 상태를 읽고 다음 화면으로 이어 줘요.
// expo 모듈 없이 node 테스트로 확인할 수 있게 불러오기 함수(loadRoom, loadCandidates)를 받아요.

// 이번 회차 후보 중 내가 공개 여부를 아직 안 정한 게 있으면 06, 다 정했으면 06.5예요. 후보를 못 읽으면 06이에요.
export function reviewingRoute(roomId, room, candidates) {
  const items = candidates && (candidates.round == null || candidates.round === room?.round) ? candidates.items || [] : null;
  if (!items || items.length === 0 || items.some((item) => item.viewer_visibility === 'pending')) {
    return { name: 'Approve', params: { roomId } };
  }
  return { name: 'Candidates', params: { roomId } };
}

export function routeForRoom(roomId, room, candidates) {
  if (room?.status === 'analysis_failed' || room?.status === 'no_candidates') {
    return { name: 'Empty', params: { roomId, kind: room.status } };
  }
  if (room?.status === 'recap_ready') return { name: 'Recap', params: { roomId } };
  if (room?.status === 'reviewing') return reviewingRoute(roomId, room, candidates);
  return { name: 'Status', params: { roomId } };
}

export async function routeForPush(data, loadRoom, loadCandidates = async () => null) {
  const roomId = data?.room_id;
  if (!roomId) return null;
  if (data.type === 'recap_ready') return { name: 'Recap', params: { roomId } };
  if (data.type === 'friend_joined') return { name: 'Room', params: { roomId } };
  if (data.type === 'friend_submitted') return { name: 'Status', params: { roomId } };
  if (data.type === 'photo_times_waiting' || data.type === 'photo_times_ready') return { name: 'Status', params: { roomId } };
  if (data.type === 'friend_left') return { name: 'AlbumDetail', params: { roomId } };
  // 친구가 공유 링크를 만들면 공유 시트에서 동의해요(KAN-89). 링크가 열려도 공유 시트로 가서 바로 복사할 수 있어요(KAN-76).
  if (data.type === 'share_requested') return { name: 'Export', params: { roomId, from: 'recap' } };
  if (data.type === 'share_ready') return { name: 'Export', params: { roomId, from: 'recap' } };
  if (data.type === 'analysis_finished' || data.type === 'friend_reviewed') {
    const room = await loadRoom(roomId).catch(() => null);
    const candidates = room?.status === 'reviewing' ? await loadCandidates(roomId).catch(() => null) : null;
    return routeForRoom(roomId, room, candidates);
  }
  return null;
}
