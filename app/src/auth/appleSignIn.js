import AsyncStorage from '@react-native-async-storage/async-storage';
import * as AppleAuthentication from 'expo-apple-authentication';
import { CryptoDigestAlgorithm, digestStringAsync, getRandomBytes } from 'expo-crypto';
import { Platform } from 'react-native';
import { DEMO_MODE } from '../config';
import { supabase } from './supabase';

// Apple 로그인 (KAN-82)
// Apple이 준 identityToken을 Supabase에 넘겨 로그인해요. 비밀번호는 없어요.
// nonce: 원래 값은 Supabase에, SHA-256 값은 Apple에 보내서 토큰을 다른 앱이 재사용하지 못하게 해요.
// Apple은 이름을 처음 가입할 때만 줘서, 프로필 화면(01.5)의 닉네임 기본값으로 쓰려고 휴대폰에 잠깐 기억해요.

const NAME_KEY = 'ouryear.appleName';
export const APPLE_CANCELED = 'apple_canceled';

export async function isAppleSignInAvailable() {
  if (Platform.OS !== 'ios' || DEMO_MODE) return false;
  try {
    return await AppleAuthentication.isAvailableAsync();
  } catch {
    return false;
  }
}

function randomNonce() {
  return Array.from(getRandomBytes(32), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

function canceled(error) {
  return error?.code === 'ERR_REQUEST_CANCELED' || error?.code === 'ERR_CANCELED';
}

async function rememberName(fullName) {
  const name = fullName ? AppleAuthentication.formatFullName(fullName, 'default').trim() : '';
  if (!name) return;
  try {
    await AsyncStorage.setItem(NAME_KEY, name);
  } catch {
    // 이름을 못 기억해도 로그인은 계속해요.
  }
}

// 닉네임 기본값을 한 번만 꺼내요. 꺼내면 지워요.
export async function takeAppleName() {
  try {
    const name = await AsyncStorage.getItem(NAME_KEY);
    if (name) await AsyncStorage.removeItem(NAME_KEY);
    return name || '';
  } catch {
    return '';
  }
}

export async function signInWithApple() {
  const nonce = randomNonce();
  let credential;
  try {
    credential = await AppleAuthentication.signInAsync({
      requestedScopes: [
        AppleAuthentication.AppleAuthenticationScope.FULL_NAME,
        AppleAuthentication.AppleAuthenticationScope.EMAIL,
      ],
      nonce: await digestStringAsync(CryptoDigestAlgorithm.SHA256, nonce),
    });
  } catch (error) {
    if (canceled(error)) {
      const err = new Error(APPLE_CANCELED);
      err.code = APPLE_CANCELED;
      throw err;
    }
    throw error;
  }
  if (!credential.identityToken) throw new Error('Apple 로그인 정보를 받지 못했어요.');
  await rememberName(credential.fullName);
  const { error } = await supabase.auth.signInWithIdToken({ provider: 'apple', token: credential.identityToken, nonce });
  if (error) throw error;
}

// 탈퇴할 때 Apple 연결을 끊으려면 새 authorizationCode가 필요해요(5분만 유효). 서버가 이 코드로 토큰을 취소해요.
// 사용자가 취소하면 null을 돌려주고, 탈퇴는 코드 없이 계속해요(서버가 no_code로 기록해요).
export async function appleAuthorizationCode() {
  try {
    const credential = await AppleAuthentication.signInAsync({ requestedScopes: [] });
    return credential.authorizationCode || null;
  } catch (error) {
    if (canceled(error)) return null;
    throw error;
  }
}

export function signedInWithApple(session) {
  const providers = session?.user?.app_metadata?.providers ?? [session?.user?.app_metadata?.provider];
  return providers.includes('apple');
}
