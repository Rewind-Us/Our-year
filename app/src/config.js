// 앱 설정이에요. app/.env에 적은 값을 읽어요(.env.example 참고).
// EXPO_PUBLIC_로 시작하는 값은 앱 안에 그대로 들어가요. 공개해도 되는 값만 적어요.

// 서버 주소. 휴대폰에서 내 컴퓨터의 서버에 붙을 때는 localhost 대신 컴퓨터의 내부 IP를 적어요.
// 예: EXPO_PUBLIC_API_URL=http://192.168.0.12:8000
const DEFAULT_API_URL = 'http://localhost:8000';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL || DEFAULT_API_URL).replace(/\/+$/, '');

// Supabase 프로젝트 주소와 anon(public) 키. service_role 키는 절대 적지 않아요.
export const SUPABASE_URL = (process.env.EXPO_PUBLIC_SUPABASE_URL || '').replace(/\/+$/, '');
export const SUPABASE_ANON_KEY = process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY || '';

// 예시 모드. EXPO_PUBLIC_DEMO=1이면 Supabase와 서버 대신 앱 안의 가짜 서버(src/dev/demoBackend.js)를 써요.
// 키나 서버 없이 화면을 확인할 때만 켜요.
export const DEMO_MODE = process.env.EXPO_PUBLIC_DEMO === '1';

// 가입할 때 비밀번호 최소 길이
export const PASSWORD_MIN_LENGTH = 8;

// 닉네임 최대 길이. 와이어프레임은 12자, 서버는 20자까지 받아요(미정).
export const NICKNAME_MAX_LENGTH = 12;

// 약관 버전. 서버 app/me.py의 CURRENT_POLICY_VERSION과 같아야 해요.
export const POLICY_VERSION = '2026-11';

// 한 방에서 고를 수 있는 최대 사진 수. 0이면 제한 없이 올해 사진을 몇 장이든 골라요.
// 분석 서버 부담 때문에 제한이 필요하면 숫자를 넣어요(예: 20).
export const PHOTO_MAX_COUNT = 0;
