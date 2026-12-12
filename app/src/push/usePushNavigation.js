import * as Notifications from 'expo-notifications';
import { useEffect, useRef } from 'react';
import { Platform } from 'react-native';
import { getRoom } from '../api/endpoints';
import { DEMO_MODE } from '../config';
import { navigationRef } from '../navigation/navigationRef';

// 알림을 누르면 그 방의 알맞은 화면으로 가요(KAN-83).
// 서버 알림의 data는 { type, room_id }뿐이라, 분석 결과는 방 상태를 한 번 물어보고 정해요.
//   friend_submitted   → 05 분석 상태
//   analysis_finished  → 06 공개 승인 (후보 없음이나 실패면 07.5)
//   friend_reviewed    → 06 공개 승인 (친구만 확인을 마쳤을 때 와요. 같은 순간이 0개면 07.5)
//   recap_ready        → 07 회고 카드
//   friend_left        → 08.5 앨범 상세 (친구가 나가도 앨범은 남아요, KAN-99)
// 둘 다 확인을 마치면 friend_reviewed가 아니라 recap_ready가 와요(server/app/candidates.py).
// 방 상태를 못 읽으면 05로 가요. 05가 상태를 읽고 다음 화면으로 이어 줘요.
export function routeForRoom(roomId, room) {
  if (room?.status === 'analysis_failed' || room?.status === 'no_candidates') {
    return { name: 'Empty', params: { roomId, kind: room.status } };
  }
  if (room?.status === 'recap_ready') return { name: 'Recap', params: { roomId } };
  if (room?.status === 'reviewing') return { name: 'Approve', params: { roomId } };
  return { name: 'Status', params: { roomId } };
}

export async function routeForPush(data, loadRoom = getRoom) {
  const roomId = data?.room_id;
  if (!roomId) return null;
  if (data.type === 'recap_ready') return { name: 'Recap', params: { roomId } };
  if (data.type === 'friend_submitted') return { name: 'Status', params: { roomId } };
  if (data.type === 'friend_left') return { name: 'AlbumDetail', params: { roomId } };
  // 친구가 공유 링크를 만들면 공유 시트에서 동의해요(KAN-89). 링크가 열려도 공유 시트로 가서 바로 복사할 수 있어요(KAN-76).
  if (data.type === 'share_requested') return { name: 'Export', params: { roomId, from: 'recap' } };
  if (data.type === 'share_ready') return { name: 'Export', params: { roomId, from: 'recap' } };
  if (data.type === 'analysis_finished' || data.type === 'friend_reviewed') {
    const room = await loadRoom(roomId).catch(() => null);
    return routeForRoom(roomId, room);
  }
  return null;
}

// 앱이 켜져 있을 때도 알림을 배너로 보여 줘요. 소리와 배지는 쓰지 않아요.
if (!DEMO_MODE && Platform.OS !== 'web') {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: false,
      shouldSetBadge: false,
    }),
  });
}

// ready는 로그인하고 첫 화면이 그려진 뒤에 true예요. 그 전에 누른 알림은 기다렸다가 열어요.
export function usePushNavigation(ready) {
  const pending = useRef(null);
  const handled = useRef(null);
  // 리스너는 처음 한 번만 달아서, 최신 ready를 ref로 읽어요.
  const readyRef = useRef(ready);
  readyRef.current = ready;

  const open = async (response) => {
    const id = response?.notification?.request?.identifier;
    if (!id || handled.current === id) return;
    if (!readyRef.current || !navigationRef.isReady()) {
      pending.current = response;
      return;
    }
    handled.current = id;
    pending.current = null;
    // 방 상태는 로그인한 뒤에 물어봐요.
    const target = await routeForPush(response.notification.request.content.data);
    if (target && navigationRef.isReady()) navigationRef.navigate(target.name, target.params);
  };

  useEffect(() => {
    if (DEMO_MODE || Platform.OS === 'web') return undefined;
    // 앱이 꺼져 있을 때 알림을 눌러 켠 경우예요.
    Notifications.getLastNotificationResponseAsync().then(open).catch(() => {});
    const subscription = Notifications.addNotificationResponseReceivedListener(open);
    return () => subscription.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (ready && pending.current) open(pending.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);
}
