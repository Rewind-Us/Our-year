import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { useAuth } from '../auth/AuthProvider';
import { authErrorMessage } from '../auth/authErrors';
import Button from './Button';
import { FormMessage } from './FieldGroup';

// 메일 서버가 1분에 한 통만 보내요.
const WAIT_SECONDS = 60;

// 가입 확인 메일을 다시 보내는 버튼이에요. justSent면 방금 보낸 메일이 있으니 1분 뒤부터 누를 수 있어요.
export default function ResendSignupEmail({ email, justSent = false }) {
  const { resendSignupEmail } = useAuth();
  const [left, setLeft] = useState(justSent ? WAIT_SECONDS : 0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (left <= 0) return undefined;
    const timer = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(timer);
  }, [left]);

  const send = async () => {
    setBusy(true);
    setMessage('');
    try {
      await resendSignupEmail(email);
      setLeft(WAIT_SECONDS);
      setMessage('메일을 다시 보냈어요. 스팸함도 확인해 주세요.');
    } catch (error) {
      setMessage(authErrorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View>
      <FormMessage>{message}</FormMessage>
      <Button
        label={busy ? '보내는 중' : left > 0 ? `확인 메일 다시 받기 (${left}초 뒤)` : '확인 메일 다시 받기'}
        variant="text"
        disabled={busy || left > 0}
        onPress={send}
      />
    </View>
  );
}
