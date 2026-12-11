import * as WebBrowser from 'expo-web-browser';
import { Linking } from 'react-native';
import { API_URL } from '../config';

// 약관과 개인정보 처리방침은 API 서버의 /terms, /privacy 웹페이지예요(KAN-70, server/app/web).
// 다른 주소에 올리면 EXPO_PUBLIC_TERMS_URL, EXPO_PUBLIC_PRIVACY_POLICY_URL로 바꿔요.
export const POLICY_URLS = {
  terms: process.env.EXPO_PUBLIC_TERMS_URL || `${API_URL}/terms`,
  privacy: process.env.EXPO_PUBLIC_PRIVACY_POLICY_URL || `${API_URL}/privacy`,
};

export async function openPolicy(type) {
  const url = POLICY_URLS[type];
  if (!url?.startsWith('https://')) throw new Error('문서 링크를 준비하고 있어요.');
  // 앱 안에서 열어요. Safari 앱으로 나가면 돌아오기 어렵고 사용자의 탭이 섞여요(KAN-122).
  try {
    await WebBrowser.openBrowserAsync(url, { presentationStyle: WebBrowser.WebBrowserPresentationStyle.PAGE_SHEET });
  } catch {
    await Linking.openURL(url);
  }
}
