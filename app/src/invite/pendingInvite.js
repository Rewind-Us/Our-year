import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Linking from 'expo-linking';
import { INVITE_URL } from '../config';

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

// 친구에게 보낼 초대 링크(KAN-90). 초대 주소(INVITE_URL, 기본은 서버 주소)가 https면 https://주소/i/코드로 만들어요.
// 앱이 있으면 아이폰이 바로 앱으로 열고(유니버설 링크), 없으면 서버의 초대 안내 페이지가 열려요.
// 서버 주소가 https가 아닐 때(로컬 개발)는 예전처럼 ouryear://, exp:// 링크를 만들어요.
export function inviteLink(code) {
  if (INVITE_URL.startsWith('https://')) return `${INVITE_URL}/i/${encodeURIComponent(code)}`;
  return Linking.createURL(`invite/${code}`);
}

// 초대 링크에서 코드를 꺼내요.
// https://서버/i/K7Q2-MX9P, ouryear://invite/K7Q2MX9P, exp://…/--/invite/K7Q2MX9P 모두 받아요.
export function parseInviteCode(url) {
  if (!url) return null;
  try {
    const { path, hostname, scheme } = Linking.parse(url);
    if (scheme === 'https' || scheme === 'http') {
      const web = (path || '').match(/^\/?i\/([A-Za-z0-9-]+)\/?$/);
      return web ? web[1] : null;
    }
    const full = [hostname, path].filter(Boolean).join('/');
    const match = full.match(/(?:^|\/)invite\/([A-Za-z0-9-]+)/);
    return match ? match[1] : null;
  } catch {
    return null;
  }
}
