// 앱 설정이에요. app/.env에 적은 값을 읽어요(.env.example 참고).
// EXPO_PUBLIC_로 시작하는 값은 앱 안에 그대로 들어가요. 공개해도 되는 값만 적어요.

// 서버 주소. 휴대폰에서 내 컴퓨터의 서버에 붙을 때는 localhost 대신 컴퓨터의 내부 IP를 적어요.
// 예: EXPO_PUBLIC_API_URL=http://192.168.0.12:8000
const DEFAULT_API_URL = 'http://localhost:8000';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL || DEFAULT_API_URL).replace(/\/+$/, '');

// 초대 링크 주소 앞부분. 비어 있으면 서버 주소(API_URL)를 써요.
// 초대 안내 페이지를 맥미니(Tailscale Funnel)에서 열 때 그 주소를 적어요. 예: https://맥미니이름.ts.net
export const INVITE_URL = (process.env.EXPO_PUBLIC_INVITE_URL || API_URL).replace(/\/+$/, '');

// Supabase 프로젝트 주소와 anon(public) 키. service_role 키는 절대 적지 않아요.
export const SUPABASE_URL = (process.env.EXPO_PUBLIC_SUPABASE_URL || '').replace(/\/+$/, '');
export const SUPABASE_ANON_KEY = process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY || '';

// 예시 모드. EXPO_PUBLIC_DEMO=1이면 Supabase와 서버 대신 앱 안의 가짜 서버(src/dev/demoBackend.js)를 써요.
// 키나 서버 없이 화면을 확인할 때만 켜요.
export const DEMO_MODE = process.env.EXPO_PUBLIC_DEMO === '1';

// 이어북 속도 측정(KAN-75). EXPO_PUBLIC_YEARBOOK_TIMING=1로 만든 빌드에서만 측정 버튼이 보여요. 홈의 「내 이어북」은 1.1부터 늘 보여요.
// 실제 사용자용 빌드에서는 켜지 않아요.
export const YEARBOOK_TIMING = process.env.EXPO_PUBLIC_YEARBOOK_TIMING === '1';

// 가입할 때 비밀번호 최소 길이
export const PASSWORD_MIN_LENGTH = 8;

// 닉네임 최대 길이. 와이어프레임은 12자, 서버는 20자까지 받아요(미정).
export const NICKNAME_MAX_LENGTH = 12;

// 약관 버전. 서버 app/me.py의 CURRENT_POLICY_VERSION과 같아야 해요.
export const POLICY_VERSION = '2026-11';

// 한 방에서 고를 수 있는 최대 사진 수. 서버 PHOTO_LIMIT(기본 60)와 같아야 해요(KAN-42). 0이면 제한 없이 골라요.
export const PHOTO_MAX_COUNT = 60;

// 한 방에 올릴 수 있는 사진 수. 서버 PHOTO_UPLOAD_LIMIT(기본 120)와 같아야 해요. 다시 고를 때 앱이 새 사진을 이만큼까지만 골라요(KAN-143).
export const PHOTO_UPLOAD_MAX_COUNT = 120;

// 사진을 고르는 연도. 서버 TARGET_YEAR(기본 2026)와 같아야 해요. 서버는 이 해 밖에서 찍은 사진을 분석하지 않아요(KAN-42).
export const TARGET_YEAR = 2026;

// 한 회차 후보(같이 보낸 순간) 최대 수. 서버 MAX_CANDIDATES와 같아요. 예시 흐름(rooms/linkingMock.js)이 써요.
export const MAX_CANDIDATES = 24;
