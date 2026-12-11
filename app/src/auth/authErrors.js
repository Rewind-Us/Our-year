// Supabase 로그인 오류를 화면 문구로 바꿔요.
const MESSAGES = {
  invalid_credentials: '이메일이나 비밀번호가 맞지 않아요.',
  email_not_confirmed: '메일함에서 인증 링크를 먼저 눌러 주세요.',
  user_already_exists: '이미 가입한 이메일이에요. 로그인해 주세요.',
  email_exists: '이미 가입한 이메일이에요. 로그인해 주세요.',
  weak_password: '비밀번호가 너무 쉬워요. 다른 비밀번호를 써 주세요.',
  email_address_invalid: '이메일 주소를 다시 확인해 주세요.',
  validation_failed: '이메일 주소를 다시 확인해 주세요.',
  over_email_send_rate_limit: '잠시 후에 다시 시도해 주세요.',
  over_request_rate_limit: '잠시 후에 다시 시도해 주세요.',
  signup_disabled: '지금은 가입할 수 없어요.',
  apple_canceled: '',
  provider_disabled: 'Apple 로그인을 지금은 쓸 수 없어요. 이메일로 가입해 주세요.',
};

export function authErrorMessage(error) {
  if (!error) return '';
  if (error.code && error.code in MESSAGES) return MESSAGES[error.code];
  if (error.name === 'AuthRetryableFetchError' || error.status === 0) {
    return '인터넷 연결을 확인해 주세요.';
  }
  return '잠시 후에 다시 시도해 주세요.';
}
