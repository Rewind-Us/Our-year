import AsyncStorage from '@react-native-async-storage/async-storage';
import * as StoreReview from 'expo-store-review';

// 회고가 처음 나온 순간에 공유를 한 번만 권하고, 별점도 한 번만 물어요(KAN-132).
// 방마다 공유 권유는 한 번, 별점 요청은 이 휴대폰에서 한 번이에요. iOS도 1년에 3번까지만 창을 띄워요.
const nudgeKey = (roomId) => `ouryear.recapNudge.${roomId}`;
const REVIEW_KEY = 'ouryear.reviewAsked';

export async function takeShareNudge(roomId) {
  try {
    if (await AsyncStorage.getItem(nudgeKey(roomId))) return false;
    await AsyncStorage.setItem(nudgeKey(roomId), '1');
    return true;
  } catch {
    return false;
  }
}

export async function askReviewOnce() {
  try {
    if (await AsyncStorage.getItem(REVIEW_KEY)) return;
    if (!(await StoreReview.hasAction())) return;
    await AsyncStorage.setItem(REVIEW_KEY, '1');
    await StoreReview.requestReview();
  } catch {
    // 별점 창은 없어도 되는 기능이라 실패해도 조용히 넘어가요.
  }
}
