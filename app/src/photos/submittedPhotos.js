import AsyncStorage from '@react-native-async-storage/async-storage';

// 방마다 내가 올린 사진과 낸 사진의 ID를 휴대폰에 기억해요(KAN-143).
// 후보가 없어서 다시 고를 때 앱이 지난번과 다른 날을 골라 주려고 써요. 회원 탈퇴, 앨범 나가기, 올린 사진 모두 삭제에서 지워요.
const PREFIX = 'ouryear.submittedPhotos.';
const KEY = (roomId) => `${PREFIX}${roomId}`;

export async function loadSubmittedPhotos(roomId) {
  try {
    const saved = JSON.parse(await AsyncStorage.getItem(KEY(roomId)));
    return { submitted: saved?.submitted ?? [], uploaded: saved?.uploaded ?? [] };
  } catch {
    return { submitted: [], uploaded: [] };
  }
}

export async function rememberPhotos(roomId, { submitted = [], uploaded = [] }) {
  const saved = await loadSubmittedPhotos(roomId);
  const next = {
    submitted: [...new Set([...saved.submitted, ...submitted])],
    uploaded: [...new Set([...saved.uploaded, ...uploaded])],
  };
  try {
    await AsyncStorage.setItem(KEY(roomId), JSON.stringify(next));
  } catch {
    // 기억하지 못해도 제출은 그대로 돼요.
  }
}

// roomId를 안 주면 모든 방의 기억을 지워요.
export async function forgetSubmittedPhotos(roomId) {
  try {
    const keys = roomId ? [KEY(roomId)] : (await AsyncStorage.getAllKeys()).filter((key) => key.startsWith(PREFIX));
    if (keys.length) await AsyncStorage.multiRemove(keys);
  } catch {
    // 남아 있어도 앱이 고르는 순서만 달라져요.
  }
}
