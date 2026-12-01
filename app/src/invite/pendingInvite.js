import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Linking from 'expo-linking';

// 초대 링크로 들어왔는데 아직 가입이나 동의, 닉네임을 마치지 않은 사람을 위해
// 초대 코드를 잠시 기억해 둬요. 프로필까지 마치면 이 방으로 바로 들어가요.
const KEY = 'ouryear.pendingInvite';

export async function savePendingInvite(invite) {
  try {
    await AsyncStorage.setItem(KEY, JSON.stringify(invite));
  } catch {
    // 저장에 실패해도 초대 화면은 계속 쓸 수 있어요.
  }
}

export async function loadPendingInvite() {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export async function clearPendingInvite() {
  try {
    await AsyncStorage.removeItem(KEY);
  } catch {
    // 무시해요.
  }
}

// 친구에게 보낼 초대 링크. 개발 중(Expo Go)에는 exp://로, 설치한 앱에서는 ouryear://로 만들어져요.
export function inviteLink(code) {
  return Linking.createURL(`invite/${code}`);
}

// 초대 링크에서 코드를 꺼내요. ouryear://invite/K7Q2MX9P, exp://…/--/invite/K7Q2MX9P 모두 받아요.
export function parseInviteCode(url) {
  if (!url) return null;
  try {
    const { path, hostname } = Linking.parse(url);
    const full = [hostname, path].filter(Boolean).join('/');
    const match = full.match(/(?:^|\/)invite\/([A-Za-z0-9-]+)/);
    return match ? match[1] : null;
  } catch {
    return null;
  }
}
