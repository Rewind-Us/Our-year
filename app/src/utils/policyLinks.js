import { Linking } from 'react-native';

const POLICY_URLS = {
  terms: process.env.EXPO_PUBLIC_TERMS_URL,
  privacy: process.env.EXPO_PUBLIC_PRIVACY_POLICY_URL,
};

export async function openPolicy(type) {
  const url = POLICY_URLS[type];
  if (!url?.startsWith('https://')) throw new Error('문서 링크를 준비하고 있어요.');
  await Linking.openURL(url);
}
