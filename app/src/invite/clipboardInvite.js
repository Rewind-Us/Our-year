import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Clipboard from 'expo-clipboard';
import { Platform } from 'react-native';
import { extractInviteCode, previewInvite } from '../api/endpoints';
import { DEMO_MODE } from '../config';

// 앱이 없던 친구가 초대 웹 페이지에서 「코드 복사하고 앱 설치하기」를 누르고 앱을 깔았을 때,
// 링크를 다시 누르지 않아도 초대가 이어지게 해요(1.1). 가입 마지막 단계(01.5)에서 한 번만 클립보드를 봐요.
// 클립보드를 읽으면 iOS가 「붙여넣기 허용」을 물을 수 있어서, 초대 문구로 보일 때만 코드를 꺼내고 이 휴대폰에서 한 번만 확인해요.
const CHECKED_KEY = 'ouryear.clipboardInviteChecked';

// 초대 웹 페이지가 복사하는 문구와 방 화면 「링크 공유」 문구 둘 다 「초대」와 코드가 들어 있어요.
export function inviteCodeInText(text) {
  if (!text || !/초대|\/i\/|invite\//.test(text)) return null;
  const code = extractInviteCode(text);
  return code.length === 8 ? code : null;
}

// 클립보드에 유효한 초대 코드가 있으면 { code, room_id, owner_nickname }를, 아니면 null을 돌려줘요.
export async function inviteFromClipboard() {
  if (DEMO_MODE || Platform.OS === 'web') return null;
  try {
    if (await AsyncStorage.getItem(CHECKED_KEY)) return null;
    await AsyncStorage.setItem(CHECKED_KEY, '1');
    if (!(await Clipboard.hasStringAsync())) return null;
    const code = inviteCodeInText(await Clipboard.getStringAsync());
    if (!code) return null;
    const preview = await previewInvite(code);
    return { code, room_id: preview.room_id, owner_nickname: preview.owner_nickname };
  } catch {
    // 코드가 틀렸거나 방이 사라졌으면 초대 없이 계속해요.
    return null;
  }
}
