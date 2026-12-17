import * as AppleAuthentication from 'expo-apple-authentication';
import { useEffect, useState } from 'react';
import { StyleSheet } from 'react-native';
import { isAppleSignInAvailable } from '../auth/appleSignIn';

// Apple 가이드라인에 맞는 공식 버튼이에요. 아이폰에서만 보여요(웹, 예시 모드에서는 숨겨요).
// type: 'continue'(01 시작, 「Apple로 계속하기」), 'signIn'(01.1 로그인, 「Apple로 로그인」)
export function useAppleAvailable() {
  const [available, setAvailable] = useState(false);
  useEffect(() => {
    let active = true;
    isAppleSignInAvailable().then((ok) => { if (active) setAvailable(ok); });
    return () => { active = false; };
  }, []);
  return available;
}

export default function AppleButton({ type = 'continue', onPress, disabled = false }) {
  const available = useAppleAvailable();
  if (!available) return null;
  return (
    <AppleAuthentication.AppleAuthenticationButton
      buttonType={type === 'signIn' ? AppleAuthentication.AppleAuthenticationButtonType.SIGN_IN : AppleAuthentication.AppleAuthenticationButtonType.CONTINUE}
      buttonStyle={AppleAuthentication.AppleAuthenticationButtonStyle.WHITE_OUTLINE}
      cornerRadius={28}
      onPress={disabled ? () => {} : onPress}
      style={[styles.button, disabled && styles.disabled]}
    />
  );
}

const styles = StyleSheet.create({
  button: { width: '100%', height: 56 },
  disabled: { opacity: 0.5 },
});
