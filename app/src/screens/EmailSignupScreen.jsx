import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useAuth } from '../auth/AuthProvider';
import { authErrorMessage } from '../auth/authErrors';
import Button from '../components/Button';
import { Field, FieldGroup, FormMessage } from '../components/FieldGroup';
import ResendSignupEmail from '../components/ResendSignupEmail';
import Screen from '../components/Screen';
import { PASSWORD_MIN_LENGTH } from '../config';
import { SvgXml } from 'react-native-svg';
import { LIVING_ROOM, SIGNUP_MAILBOX } from '../art/drawings';
import { color, font, space } from '../theme';

// 01.3 이메일 가입
// 가입하면 바로 로그인돼요. Supabase에서 이메일 인증을 켜 두었으면 메일 인증 후 로그인해요.
export default function EmailSignupScreen({ navigation }) {
  const { signUp, isConfigured } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(isConfigured ? '' : 'Supabase 설정이 없어요. app/.env를 확인해 주세요.');
  const [sentTo, setSentTo] = useState('');

  const mismatch = confirm.length > 0 && password !== confirm;
  const tooShort = password.length > 0 && password.length < PASSWORD_MIN_LENGTH;
  const ready =
    isConfigured && email.trim().includes('@') && password.length >= PASSWORD_MIN_LENGTH && confirm === password;

  const submit = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setMessage('');
    try {
      const { needsEmailConfirm } = await signUp(email.trim(), password);
      if (needsEmailConfirm) {
        setSentTo(email.trim());
        setBusy(false);
      }
      // 바로 로그인되면 AuthProvider가 동의 화면으로 보내요.
    } catch (error) {
      setMessage(authErrorMessage(error));
      setBusy(false);
    }
  };

  if (sentTo) {
    return (
      <Screen
        onBack={navigation.canGoBack() ? navigation.goBack : undefined}
        eyebrow="거의 다 됐어요."
        title={'메일함을\n확인해 주세요'}
        description={`${sentTo}로 보낸\n인증 링크를 누른 뒤 로그인해 주세요.`}
        art={<SvgXml xml={LIVING_ROOM} width={300} height={169} />}
        footer={
          <>
            <Button label="로그인하러 가기" onPress={() => navigation.replace('Login')} />
            <ResendSignupEmail email={sentTo} justSent />
          </>
        }
      />
    );
  }

  let hint = '';
  if (tooShort) hint = `비밀번호는 ${PASSWORD_MIN_LENGTH}자 이상이에요.`;
  else if (mismatch) hint = '비밀번호가 서로 달라요.';

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      eyebrow="처음 오셨네요."
      art={<SvgXml xml={SIGNUP_MAILBOX} width={300} height={169} />}
      artGap={91}
      title="이메일로 가입하기"
      footer={
        <>
          <Button
            label={busy ? '가입하는 중' : ready ? '다음' : '이메일과 비밀번호를 입력해 주세요'}
            onPress={submit}
            disabled={!ready || busy}
          />
          <Text style={styles.loginRow}>
            이미 계정이 있나요?{' '}
            <Text accessibilityRole="link" style={styles.loginLink} onPress={() => navigation.replace('Login')}>
              로그인
            </Text>
          </Text>
        </>
      }
    >
      <View style={styles.form}>
        <FieldGroup>
          <Field
            label="이메일"
            value={email}
            onChangeText={setEmail}
            placeholder="haru@example.com"
            keyboardType="email-address"
            autoCapitalize="none"
            autoComplete="email"
            textContentType="emailAddress"
          />
          <Field
            label="비밀번호"
            value={password}
            onChangeText={setPassword}
            placeholder={`${PASSWORD_MIN_LENGTH}자 이상`}
            secureTextEntry
            autoCapitalize="none"
            autoComplete="new-password"
            textContentType="newPassword"
          />
          <Field
            label="비밀번호 확인"
            value={confirm}
            onChangeText={setConfirm}
            placeholder="한 번 더 입력"
            secureTextEntry
            autoCapitalize="none"
            autoComplete="new-password"
            textContentType="newPassword"
            onSubmitEditing={submit}
          />
        </FieldGroup>
        <FormMessage>{message || hint}</FormMessage>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  form: { marginTop: space.lg },
  loginRow: { ...font.body, fontSize: 14, color: color.muted, textAlign: 'center', marginTop: space.xs },
  loginLink: { color: color.text, fontWeight: '700' },
});
