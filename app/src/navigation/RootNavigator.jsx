import { createNativeStackNavigator } from '@react-navigation/native-stack';
import * as Linking from 'expo-linking';
import { useEffect, useRef } from 'react';
import { parseRecoveryLink } from '../auth/recovery';
import { useAuth } from '../auth/AuthProvider';
import BootScreen from '../screens/BootScreen';
import DevMenuScreen from '../screens/DevMenuScreen';
import PlaceholderScreen from '../screens/PlaceholderScreen';
import { parseInviteCode } from '../invite/pendingInvite';
import { usePushNavigation } from '../push/usePushNavigation';
import { navigationRef } from './navigationRef';
import { routes } from './routes';
import { tabSwitchOptions } from './tabSwitch';

const Stack = createNativeStackNavigator();

// 헤더는 화면마다 Screen 컴포넌트가 그려서 기본 헤더는 꺼요.
// 첫 화면은 로그인 상태로 정해요. 로그인 안 함 → 01 시작, 로그인함 → GET /me 결과로 동의, 프로필, 홈.
// 로그인하거나 로그아웃하면 key가 바뀌어 화면 기록이 새로 시작돼요.
export default function RootNavigator() {
  const { status, entryRoute, session } = useAuth();
  const url = Linking.useURL();
  const handledUrl = useRef(null);
  const ready = status !== 'loading' && status !== 'meError';
  const key = `${session?.user?.id ?? 'guest'}:${entryRoute}`;
  const shownKey = useRef(key);

  // 로그아웃처럼 불러오는 화면을 거치지 않고 로그인 상태가 바뀌면, key가 바뀌어도
  // NavigationContainer가 이전 화면 기록을 그대로 다시 넣어 줘요. 그래서 직접 첫 화면으로 되돌려요.
  useEffect(() => {
    if (!ready || shownKey.current === key) return;
    shownKey.current = key;
    if (navigationRef.isReady()) navigationRef.reset({ index: 0, routes: [{ name: entryRoute }] });
  }, [ready, key, entryRoute]);

  // 초대 링크로 앱이 열리면 02.5 초대 화면을 띄워요.
  useEffect(() => {
    const code = parseInviteCode(url);
    const recovery = parseRecoveryLink(url);
    if ((!code && !recovery) || !ready || handledUrl.current === url) return undefined;
    let tries = 0;
    const open = () => {
      if (navigationRef.isReady()) {
        handledUrl.current = url;
        if (recovery) navigationRef.navigate('ResetPassword', { recovery });
        else navigationRef.navigate('Invite', { code });
      } else if (tries < 20) {
        tries += 1;
        setTimeout(open, 100);
      }
    };
    open();
    return undefined;
  }, [url, ready]);

  // 알림을 누르면 그 방 화면으로 가요. 동의, 프로필을 마친 뒤에만 열어요.
  usePushNavigation(status === 'signedIn' && entryRoute === 'Home');

  if (!ready) return <BootScreen />;

  return (
    <Stack.Navigator key={key} initialRouteName={entryRoute} screenOptions={{ headerShown: false }}>
      {/* routes.js에 적힌 화면(HiddenShots 포함)을 모두 등록해요. */}
      {routes.map((route) => (
        <Stack.Screen
          key={route.name}
          name={route.name}
          component={route.component || PlaceholderScreen}
          options={({ route: current }) => ({
            title: route.title,
            presentation: route.presentation || 'card',
            ...tabSwitchOptions(current.params),
          })}
        />
      ))}
      {__DEV__ ? <Stack.Screen name="DevMenu" component={DevMenuScreen} options={{ presentation: 'modal' }} /> : null}
    </Stack.Navigator>
  );
}
