import { Alert, Platform } from 'react-native';

// 짧은 안내 창(오류, 아직 볼 것이 없을 때). "준비 중" 같은 미완성 표시는 쓰지 않아요(KAN-95).
export function showNotice(message) {
  if (Platform.OS === 'web') {
    // eslint-disable-next-line no-alert
    window.alert(message);
    return;
  }
  Alert.alert(message);
}
