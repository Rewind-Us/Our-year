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

// 알림 권한을 아직 묻지 않았으면 true예요. 예시 모드와 웹은 푸시가 없어서 false예요.
// 실제 모드에서 방을 만든 뒤, 사진을 제출한 뒤에 04.5 알림 화면을 띄울지 정해요(1.1).
export async function shouldAskNotifications() {
  if (!pushSupported()) return false;
  try {
    const permission = await Notifications.getPermissionsAsync();
    return permission.status === 'undetermined';
  } catch {
    return false;
  }
}

// 내 정보의 알림 줄에 보여 줄 상태예요. 'on' | 'off' | 'ask'(아직 안 물음) | null(지원 안 함)
export async function notificationState() {
  if (!pushSupported()) return null;
  try {
    const permission = await Notifications.getPermissionsAsync();
    if (permission.granted) return 'on';
    return permission.status === 'undetermined' ? 'ask' : 'off';
  } catch {
    return null;
  }
}

// 알림 권한을 물어요. 허용하면 토큰을 등록하고 true를 돌려줘요.
export async function requestNotifications() {
  const result = await Notifications.requestPermissionsAsync();
  if (result.granted) registerPushToken().catch(() => {});
  return result.granted;
}

// 로그아웃하기 전에 불러요. 로그인 토큰이 있어야 서버가 지워 줘요.
// 로그아웃 버튼이 멈춰 보이지 않게 서버 응답은 최대 3초만 기다려요.
// 늦은 요청은 뒤에서 계속 가고, 실패해도 다음 로그인 때 서버가 토큰 주인을 바꿔요.
const UNREGISTER_WAIT_MS = 3000;

export async function unregisterPushToken() {
  if (!pushSupported()) return;
  const token = await AsyncStorage.getItem(LAST_TOKEN_KEY).catch(() => null);
  if (!token) return;
  await AsyncStorage.removeItem(LAST_TOKEN_KEY).catch(() => {});
  const request = api.delete('/me/push-tokens', { token }).catch(() => {});
  let timer;
  const timeout = new Promise((resolve) => { timer = setTimeout(resolve, UNREGISTER_WAIT_MS); });
  await Promise.race([request, timeout]);
  clearTimeout(timer);
}
