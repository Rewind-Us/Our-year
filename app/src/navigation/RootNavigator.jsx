import { createNativeStackNavigator } from '@react-navigation/native-stack';
import * as Linking from 'expo-linking';
import { useEffect, useRef } from 'react';
import LinkingDemoApp from '../../demo/LinkingDemoApp';
import { useAuth } from '../auth/AuthProvider';
import BootScreen from '../screens/BootScreen';
import DevMenuScreen from '../screens/DevMenuScreen';
import PlaceholderScreen from '../screens/PlaceholderScreen';
import { parseInviteCode } from '../invite/pendingInvite';
import { navigationRef } from './navigationRef';
import { routes } from './routes';

const Stack = createNativeStackNavigator();

// 헤더는 화면마다 Screen 컴포넌트가 그려서 기본 헤더는 꺼요.
// 첫 화면은 로그인 상태로 정해요. 로그인 안 함 → 01 시작, 로그인함 → GET /me 결과로 동의, 프로필, 홈.
// 로그인하거나 로그아웃하면 key가 바뀌어 화면 기록이 새로 시작돼요.
export default function RootNavigator() {
  const { status, entryRoute, session } = useAuth();
  const url = Linking.useURL();
  const handledUrl = useRef(null);
  const ready = status !== 'loading' && status !== 'meError';

  // 초대 링크로 앱이 열리면 02.5 초대 화면을 띄워요.
  useEffect(() => {
    const code = parseInviteCode(url);
    if (!code || !ready || handledUrl.current === url) return undefined;
    let tries = 0;
    const open = () => {
      if (navigationRef.isReady()) {
        handledUrl.current = url;
        navigationRef.navigate('Invite', { code });
      } else if (tries < 20) {
        tries += 1;
        setTimeout(open, 100);
      }
    };
    open();
    return undefined;
  }, [url, ready]);

  if (!ready) return <BootScreen />;

  const key = `${session?.user?.id ?? 'guest'}:${entryRoute}`;
  return (
    <Stack.Navigator key={key} initialRouteName={entryRoute} screenOptions={{ headerShown: false }}>
      {routes.map((route) => (
        <Stack.Screen
          key={route.name}
          name={route.name}
          component={route.component || PlaceholderScreen}
          options={{ title: route.title, presentation: route.presentation || 'card' }}
        />
      ))}
      {__DEV__ ? <Stack.Screen name="DevMenu" component={DevMenuScreen} options={{ presentation: 'modal' }} /> : null}
      {__DEV__ ? (
        <Stack.Screen name="LegacyDemo" component={LinkingDemoApp} options={{ headerShown: true, title: '예전 웹 체험판' }} />
      ) : null}
    </Stack.Navigator>
  );
}
