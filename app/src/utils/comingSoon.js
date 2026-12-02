import { Alert, Platform } from 'react-native';

// 아직 연결하지 않은 버튼을 누르면 안내를 띄워요.
export function comingSoon(message) {
  if (Platform.OS === 'web') {
    // eslint-disable-next-line no-alert
    window.alert(message);
    return;
  }
  Alert.alert('준비 중이에요', message);
}
