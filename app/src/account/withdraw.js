import AsyncStorage from '@react-native-async-storage/async-storage';
import { deleteMe } from '../api/endpoints';
import { appleAuthorizationCode } from '../auth/appleSignIn';

// 13 회원 탈퇴
// 서버(DELETE /me)가 들어간 방마다 나가기(내 사진만 지움, 앨범은 친구에게 남음), 닉네임, 동의, 푸시 토큰, 로그인 계정을 지워요.
// 성공하면 이 휴대폰에 기억한 것(방 목록, 프로필 사진, 예시 데이터, 버킷리스트)도 모두 지워요.
// 사진 저장소나 로그인 계정을 못 지우면 서버가 503을 줘요. 그때는 다시 시도하면 남은 단계만 해요.
// Apple로 가입했으면 Apple 확인 창을 한 번 더 띄워 받은 코드로 서버가 Apple 연결도 끊어요(KAN-82).
// 사용자가 창을 닫으면 코드 없이 탈퇴해요.
export async function withdraw({ apple = false } = {}) {
  let code = null;
  if (apple) {
    try {
      code = await appleAuthorizationCode();
    } catch {
      // Apple 창을 못 띄워도 탈퇴는 계속해요. 서버가 no_code로 기록해요.
    }
  }
  const result = await deleteMe(code ? { apple_authorization_code: code } : {});
  try {
    const keys = await AsyncStorage.getAllKeys();
    await AsyncStorage.multiRemove(keys.filter((k) => k.startsWith('ouryear.')));
  } catch {
    // 휴대폰 정리에 실패해도 서버 계정은 이미 지워졌어요.
  }
  return result;
}
