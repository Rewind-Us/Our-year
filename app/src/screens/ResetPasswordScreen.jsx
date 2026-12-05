import { useEffect, useRef, useState } from 'react';
import { exchangeRecoveryCode, sendRecoveryEmail, setRecoveryPassword } from '../auth/recovery';
import { authErrorMessage } from '../auth/authErrors';
import Button from '../components/Button';
import { Field, FieldGroup, FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import { PASSWORD_MIN_LENGTH } from '../config';

export default function ResetPasswordScreen({ navigation, route }) {
  const recovery = route.params?.recovery;
  const [email, setEmail] = useState(route.params?.email || '');
  const [password, setPassword] = useState('');
  const [repeat, setRepeat] = useState('');
  const [verified, setVerified] = useState(false);
  const [sent, setSent] = useState(false);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(Boolean(recovery));
  const [message, setMessage] = useState('');
  const exchange = useRef(null);

  useEffect(() => {
    if (!recovery) return undefined;
    let active = true;
    if (exchange.current?.code !== recovery.code || !exchange.current) {
      exchange.current = { code: recovery.code, task: exchangeRecoveryCode(recovery.code, recovery.flowId) };
    }
    setVerified(false);
    setBusy(true);
    setMessage('');
    exchange.current.task.then(() => {
      if (active) setVerified(true);
    }).catch((error) => {
      if (active) setMessage(error.message);
    }).finally(() => {
      if (active) setBusy(false);
    });
    return () => { active = false; };
  }, [recovery]);

  const canSend = email.trim().includes('@');
  const canSave = verified && password.length >= PASSWORD_MIN_LENGTH && password === repeat;
  const submit = async () => {
    if (busy || (recovery ? !canSave : !canSend)) return;
    setBusy(true);
    setMessage('');
    try {
      if (recovery) {
        await setRecoveryPassword(password);
        setSaved(true);
      } else {
        await sendRecoveryEmail(email.trim());
        setSent(true);
      }
    } catch (error) {
      setMessage(error.code ? authErrorMessage(error) : error.message);
    } finally {
      setBusy(false);
    }
  };

  const back = () => navigation.canGoBack() ? navigation.goBack() : navigation.replace('Login');
  const title = saved ? '비밀번호를 바꿨어요' : sent ? '이메일을 확인해 주세요' : recovery ? '새 비밀번호를 입력해 주세요' : '비밀번호 재설정';
  return (
    <Screen
      title={title}
      onBack={back}
      description={sent ? '가입한 이메일이면 링크를 보내요. 요청한 기기에서 링크를 열어 주세요.' : undefined}
      footer={saved || sent ? <Button label="돌아가기" onPress={back} /> : (
        <Button label={busy ? '처리 중' : recovery ? '비밀번호 변경' : '재설정 링크 받기'}
          onPress={submit} disabled={busy || (recovery ? !canSave : !canSend)} />
      )}
    >
      {!sent && !saved && !recovery ? (
        <FieldGroup><Field label="이메일" value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" /></FieldGroup>
      ) : null}
      {verified && !saved ? (
        <FieldGroup>
          <Field label={`새 비밀번호 (${PASSWORD_MIN_LENGTH}자 이상)`} value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
          <Field label="새 비밀번호 확인" value={repeat} onChangeText={setRepeat} secureTextEntry autoComplete="new-password" />
        </FieldGroup>
      ) : null}
      <FormMessage>{message}</FormMessage>
      {recovery && !verified && !busy ? <Button label="새 링크 요청" onPress={() => navigation.replace('ResetPassword')} /> : null}
    </Screen>
  );
}
