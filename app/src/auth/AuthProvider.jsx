import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { api, setTokenProvider } from '../api/client';
import { registerPushToken, unregisterPushToken } from '../push/pushTokens';
import { isSupabaseConfigured, supabase } from './supabase';

// 로그인 상태를 앱 전체에 알려 줘요.
//
// status
//   loading   저장된 로그인을 불러오거나 GET /me를 기다리는 중
//   signedOut 로그인 안 함
//   signedIn  로그인했고 GET /me 결과(me)가 있음
//   meError   로그인은 했지만 서버에서 내 정보를 못 받음 (다시 시도, 로그아웃)
//
// entryRoute는 로그인할 때 한 번 정하는 첫 화면이에요. 동의 → 프로필 → 홈 순서로 정해요.
const AuthContext = createContext(null);

export function entryRouteFor(me) {
  if (!me) return 'Start';
  if (me.needs_consent) return 'Consent';
  if (me.needs_profile) return 'Profile';
  return 'Home';
}

export function AuthProvider({ children }) {
  const [status, setStatus] = useState('loading');
  const [session, setSession] = useState(null);
  const [me, setMe] = useState(null);
  const [meError, setMeError] = useState(null);
  const [entryRoute, setEntryRoute] = useState('Start');
  const sessionRef = useRef(null);
  const loadedUserRef = useRef(null);
  // 로그아웃한 뒤 보여 줄 첫 화면이에요. 탈퇴하면 13.1 탈퇴 완료를 보여 줘요.
  const signedOutRouteRef = useRef('Start');

  // 서버 호출 함수가 로그인 토큰을 붙일 수 있게 등록해요.
  // onAuthStateChange 안에서 Supabase를 다시 부르면 멈출 수 있어서 저장해 둔 세션을 읽어요.
  useEffect(() => {
    setTokenProvider(async () => sessionRef.current?.access_token ?? null);
  }, []);

  const loadMe = useCallback(async () => {
    setStatus('loading');
    setMeError(null);
    try {
      const data = await api.get('/me');
      setMe(data);
      setEntryRoute(entryRouteFor(data));
      setStatus('signedIn');
      // 토큰이 바뀔 수 있어서 로그인할 때마다 다시 등록해요. 실패해도 로그인은 그대로예요.
      registerPushToken().catch(() => {});
      return data;
    } catch (error) {
      setMeError(error);
      setStatus('meError');
      return null;
    }
  }, []);

  useEffect(() => {
    if (!isSupabaseConfigured) {
      setStatus('signedOut');
      return undefined;
    }
    const { data } = supabase.auth.onAuthStateChange((event, nextSession) => {
      sessionRef.current = nextSession;
      setSession(nextSession);

      if (!nextSession) {
        loadedUserRef.current = null;
        setMe(null);
        setMeError(null);
        setEntryRoute(signedOutRouteRef.current);
        signedOutRouteRef.current = 'Start';
        setStatus('signedOut');
        return;
      }
      // 토큰만 새로 받은 경우나 같은 사용자의 이벤트는 화면을 바꾸지 않아요.
      if (loadedUserRef.current === nextSession.user.id) return;
      loadedUserRef.current = nextSession.user.id;
      // 콜백이 끝난 뒤에 서버를 불러요.
      setTimeout(() => loadMe(), 0);
    });
    return () => data.subscription.unsubscribe();
  }, [loadMe]);

  const signIn = useCallback(async (email, password) => {
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw error;
  }, []);

  // 이메일 인증이 켜져 있으면 세션 없이 돌아와요. 그때는 needsEmailConfirm이 true예요.
  const signUp = useCallback(async (email, password) => {
    const { data, error } = await supabase.auth.signUp({ email, password });
    if (error) throw error;
    // 이미 가입한 이메일이면 Supabase가 오류 대신 빈 identities를 돌려줘요.
    if (data.user && Array.isArray(data.user.identities) && data.user.identities.length === 0) {
      const exists = new Error('user_already_exists');
      exists.code = 'user_already_exists';
      throw exists;
    }
    return { needsEmailConfirm: !data.session };
  }, []);

  // 가입 확인 메일을 다시 보내요(KAN-144). 너무 자주 부르면 Supabase가 over_email_send_rate_limit으로 막아요.
  const resendSignupEmail = useCallback(async (email) => {
    const { error } = await supabase.auth.resend({ type: 'signup', email });
    if (error) throw error;
  }, []);

  // next는 로그아웃한 뒤 보여 줄 화면이에요. 탈퇴한 뒤에는 서버에 계정이 없어서 이 휴대폰의 로그인만 지워요(local).
  const signOut = useCallback(async ({ next = 'Start', scope } = {}) => {
    signedOutRouteRef.current = next;
    // 이 휴대폰이 알림을 더 받지 않게 로그인 토큰이 있을 때 먼저 지워요. 탈퇴한 뒤에는 서버가 이미 지웠어요.
    if (scope !== 'local') await unregisterPushToken().catch(() => {});
    if (supabase) await supabase.auth.signOut(scope ? { scope } : undefined);
  }, []);

  const value = useMemo(
    () => ({
      status,
      session,
      me,
      meError,
      entryRoute,
      isConfigured: isSupabaseConfigured,
      signIn,
      signUp,
      resendSignupEmail,
      signOut,
      reloadMe: loadMe,
      setMe,
    }),
    [status, session, me, meError, entryRoute, signIn, signUp, resendSignupEmail, signOut, loadMe],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth는 AuthProvider 안에서만 써요.');
  return value;
}
