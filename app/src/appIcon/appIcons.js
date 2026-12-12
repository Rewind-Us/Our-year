import AsyncStorage from '@react-native-async-storage/async-storage';
import { Platform } from 'react-native';

// 홈 화면 앱 아이콘 9가지예요(KAN-127, Figma 「앱 아이콘 캐릭터 시안 3」).
// alt는 app.json의 expo-alternate-app-icons에 넣은 이름이에요. 기본 아이콘은 null이에요.
export const APP_ICONS = [
  { key: 'default', name: '기존', alt: null, source: require('../../assets/icon.png') },
  { key: 'gray', name: '회색 배경', alt: 'Gray', source: require('../../assets/app-icons/gray.png') },
  { key: 'dark', name: '어두운 배경', alt: 'Dark', source: require('../../assets/app-icons/dark.png') },
  { key: 'rudolph', name: '루돌프', alt: 'Rudolph', source: require('../../assets/app-icons/rudolph.png') },
  { key: 'pajama', name: '잠옷', alt: 'Pajama', source: require('../../assets/app-icons/pajama.png') },
  { key: 'cocoa', name: '핫초코', alt: 'Cocoa', source: require('../../assets/app-icons/cocoa.png') },
  { key: 'camera', name: '카메라', alt: 'Camera', source: require('../../assets/app-icons/camera.png') },
  { key: 'snowman', name: '눈사람', alt: 'Snowman', source: require('../../assets/app-icons/snowman.png') },
  { key: 'text', name: '글자만', alt: 'Text', source: require('../../assets/app-icons/text.png') },
];

const STORE_KEY = 'ouryear.appIcon';

// 네이티브 모듈은 새 빌드에만 있어요. Expo Go, 웹, 예전 빌드에서는 null이라 고른 값만 기억해요.
function nativeIcons() {
  if (Platform.OS !== 'ios') return null;
  try {
    const mod = require('expo-alternate-app-icons');
    return mod.supportsAlternateIcons ? mod : null;
  } catch {
    return null;
  }
}

// 지금 홈 화면 아이콘을 알려 줘요. 기기에서 못 읽으면 마지막으로 고른 값을 써요.
export async function getAppIconKey() {
  const mod = nativeIcons();
  if (mod) {
    try {
      const alt = mod.getAppIconName();
      return APP_ICONS.find((icon) => icon.alt === alt)?.key || 'default';
    } catch {
      // 아래에서 기억한 값을 써요.
    }
  }
  try {
    return (await AsyncStorage.getItem(STORE_KEY)) || 'default';
  } catch {
    return 'default';
  }
}

// 아이콘을 바꿔요. iOS가 「아이콘을 변경했습니다」 알림을 띄워요.
export async function setAppIconKey(key) {
  const icon = APP_ICONS.find((item) => item.key === key) || APP_ICONS[0];
  const mod = nativeIcons();
  if (mod) await mod.setAlternateAppIcon(icon.alt);
  try {
    await AsyncStorage.setItem(STORE_KEY, icon.key);
  } catch {
    // 기억하지 못해도 아이콘은 바뀌었어요.
  }
  return icon.key;
}
