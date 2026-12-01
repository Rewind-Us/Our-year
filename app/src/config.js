// 서버 주소예요. app/.env의 EXPO_PUBLIC_API_URL로 바꿔요.
// 휴대폰에서 내 컴퓨터의 서버에 붙을 때는 localhost 대신 컴퓨터의 내부 IP를 적어요.
// 예: EXPO_PUBLIC_API_URL=http://192.168.0.12:8000
const DEFAULT_API_URL = 'http://localhost:8000';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL || DEFAULT_API_URL).replace(/\/+$/, '');
