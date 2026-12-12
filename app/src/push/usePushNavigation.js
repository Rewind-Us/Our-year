import * as Notifications from 'expo-notifications';
import { useEffect, useRef } from 'react';
import { Platform } from 'react-native';
import { getRoom } from '../api/endpoints';
import { getCandidates } from '../api/linking';
import { DEMO_MODE } from '../config';
import { navigationRef } from '../navigation/navigationRef';
import { routeForPush } from './pushRoutes';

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
    const target = await routeForPush(response.notification.request.content.data, getRoom, getCandidates);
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
