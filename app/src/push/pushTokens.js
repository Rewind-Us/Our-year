import AsyncStorage from '@react-native-async-storage/async-storage';
import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';
import { api } from '../api/client';
import { DEMO_MODE } from '../config';

// 푸시 토큰 등록과 해제예요(KAN-83, 서버 계약은 server/app/push.py).
//   POST   /me/push-tokens  { token, platform: 'ios' }  알림을 허용했을 때, 로그인할 때마다
//   DELETE /me/push-tokens  { token }                   로그아웃할 때
// 예시 모드와 웹에서는 아무것도 하지 않아요. 알림 권한이 없으면 토큰을 받지 않아요.
// 이 휴대폰이 마지막으로 등록한 토큰을 저장해 두고, 로그아웃할 때 그 토큰을 지워요.
const LAST_TOKEN_KEY = 'ouryear.pushToken';

const projectId = Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId;

function pushSupported() {
  return !DEMO_MODE && Platform.OS === 'ios';
}

// 알림 권한이 있으면 토큰을 받아 서버에 등록해요. 등록한 토큰을 돌려주고, 못 했으면 null이에요.
export async function registerPushToken() {
  if (!pushSupported()) return null;
  const permission = await Notifications.getPermissionsAsync();
  if (!permission.granted) return null;
  // 시뮬레이터처럼 토큰을 받을 수 없는 기기에서는 여기서 오류가 나요. 부르는 쪽에서 무시해요.
  const { data: token } = await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined);
  if (!token) return null;
  await api.post('/me/push-tokens', { token, platform: 'ios' });
  await AsyncStorage.setItem(LAST_TOKEN_KEY, token).catch(() => {});
  return token;
}

// 로그아웃하기 전에 불러요. 로그인 토큰이 있어야 서버가 지워 줘요.
export async function unregisterPushToken() {
  if (!pushSupported()) return;
  const token = await AsyncStorage.getItem(LAST_TOKEN_KEY).catch(() => null);
  if (!token) return;
  try {
    await api.delete('/me/push-tokens', { token });
  } finally {
    await AsyncStorage.removeItem(LAST_TOKEN_KEY).catch(() => {});
  }
}
