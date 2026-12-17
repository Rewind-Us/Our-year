import { useState } from 'react';
import { Alert, Platform } from 'react-native';
import { authErrorMessage } from './authErrors';
import { signInWithApple } from './appleSignIn';

// Apple로 계속하기: 로그인에 성공하면 AuthProvider가 GET /me로 동의, 프로필, 홈 중 첫 화면을 정해요(KAN-82).
export function useAppleSignIn() {
  const [busy, setBusy] = useState(false);
  const start = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await signInWithApple();
    } catch (error) {
      const message = authErrorMessage(error);
      if (message) {
        if (Platform.OS === 'web') window.alert(message); // eslint-disable-line no-alert
        else Alert.alert('Apple 로그인', message);
      }
    } finally {
      setBusy(false);
    }
  };
  return [start, busy];
}

