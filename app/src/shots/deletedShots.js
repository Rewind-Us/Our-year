import AsyncStorage from '@react-native-async-storage/async-storage';

// 앱에서 지운 캡처의 사진첩 ID예요(KAN-144). 사진첩에는 캡처가 남아 있어서, 기억해 두지 않으면 다음에 정리할 때 다시 올라가요.
// 계정마다 이 휴대폰에만 저장해요. 앱을 지웠다 다시 깔면 잊어요.
const key = (owner) => `ouryear.deletedShots.${owner}`;

export async function getDeletedShots(owner) {
  try {
    return JSON.parse(await AsyncStorage.getItem(key(owner))) ?? [];
  } catch {
    return [];
  }
}

export async function rememberDeletedShot(owner, clientShotId) {
  const ids = new Set(await getDeletedShots(owner));
  ids.add(clientShotId);
  await AsyncStorage.setItem(key(owner), JSON.stringify([...ids]));
}
