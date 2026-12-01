import 'react-native-url-polyfill/auto';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { createClient } from '@supabase/supabase-js';
import { DEMO_MODE, SUPABASE_ANON_KEY, SUPABASE_URL } from '../config';
import { demoSupabase } from '../dev/demoBackend';

// 가입과 로그인은 앱이 Supabase Auth로 직접 해요. 서버는 비밀번호를 받지 않아요.
// 로그인 상태는 AsyncStorage에 저장해서 앱을 껐다 켜도 유지돼요.
export const isSupabaseConfigured = DEMO_MODE || Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);

export const supabase = DEMO_MODE
  ? demoSupabase
  : isSupabaseConfigured
  ? createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
      auth: {
        storage: AsyncStorage,
        autoRefreshToken: true,
        persistSession: true,
        detectSessionInUrl: false,
      },
    })
  : null;
