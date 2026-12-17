import 'react-native-url-polyfill/auto';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { createClient } from '@supabase/supabase-js';
import * as Linking from 'expo-linking';
import { DEMO_MODE, SUPABASE_ANON_KEY, SUPABASE_URL } from '../config';

const PATH = 'auth/recovery';
let recoveryClient;

function getRecoveryAuth() {
  if (DEMO_MODE || !SUPABASE_URL || !SUPABASE_ANON_KEY) throw new Error('비밀번호 재설정을 사용할 수 없는 환경이에요.');
  if (!recoveryClient) {
    recoveryClient = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
      auth: {
        storage: AsyncStorage,
        storageKey: 'ouryear.auth.recovery',
        flowType: 'pkce',
        persistSession: true,
        autoRefreshToken: false,
        detectSessionInUrl: false,
      },
    });
  }
  return recoveryClient.auth;
}

export async function sendRecoveryEmail(email) {
  if (!globalThis.crypto?.subtle?.digest || !globalThis.crypto?.getRandomValues || typeof TextEncoder === 'undefined') {
    throw new Error('이 환경에서는 비밀번호 재설정 링크를 만들 수 없어요.');
  }
  const { error } = await getRecoveryAuth().resetPasswordForEmail(email, { redirectTo: Linking.createURL(PATH) });
  if (error) throw error;
}

export function parseRecoveryLink(url) {
  if (!url) return null;
  try {
    const actual = new URL(url);
    const expected = new URL(Linking.createURL(PATH));
    if (actual.protocol !== expected.protocol || actual.host !== expected.host || actual.pathname !== expected.pathname) return null;
    return { code: actual.searchParams.get('code'), flowId: actual.searchParams.get('sb_flow_id') };
  } catch {
    return null;
  }
}

export async function exchangeRecoveryCode(code, flowId) {
  if (!code) throw new Error('다시 요청한 링크를 열어 주세요.');
  const { data, error } = await getRecoveryAuth().exchangeCodeForSession(code, flowId ? { flowId } : undefined);
  if (error || data.redirectType !== 'recovery') throw new Error('재설정 링크가 만료됐거나 이 기기에서 요청한 링크가 아니에요.');
}

export async function setRecoveryPassword(password) {
  const auth = getRecoveryAuth();
  const { error } = await auth.updateUser({ password });
  if (error) throw error;
  await auth.signOut({ scope: 'local' }).catch(() => {});
}
