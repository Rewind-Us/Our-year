import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useAuth } from '../auth/AuthProvider';
import { authErrorMessage } from '../auth/authErrors';
import Button from '../components/Button';
import { Field, FieldGroup, FormMessage } from '../components/FieldGroup';
import ResendSignupEmail from '../components/ResendSignupEmail';
import Screen from '../components/Screen';
import { SvgXml } from 'react-native-svg';
import { LOGIN_DOOR } from '../art/drawings';
import { color, font, space } from '../theme';
import { useAppleSignIn } from '../auth/useAppleSignIn';
import AppleButton, { useAppleAvailable } from '../components/AppleButton';

// 01.1 기존 계정 로그인
// 로그인에 성공하면 AuthProvider가 GET /me로 첫 화면(동의, 프로필, 홈)을 정해요.
export default function LoginScreen({ navigation }) {
  const { signIn, isConfigured } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState(''); // 확인 메일을 누르지 않고 로그인한 이메일
  const [appleSignIn, appleBusy] = useAppleSignIn();
  const appleAvailable = useAppleAvailable();
  const [message, setMessage] = useState(isConfigured ? '' : 'Supabase 설정이 없어요. app/.env를 확인해 주세요.');

  const ready = email.trim().includes('@') && password.length > 0 && isConfigured;

  const submit = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setMessage('');
    setUnconfirmed('');
    try {
      await signIn(email.trim(), password);
    } catch (error) {
      setMessage(authErrorMessage(error));
      if (error.code === 'email_not_confirmed') setUnconfirmed(email.trim());
      setBusy(false);
    }
  };

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      eyebrow="다시 오셨네요."
      art={<SvgXml xml={LOGIN_DOOR} width={300} height={169} />}
      artGap={38}
      title="로그인"
      footer={
        <>
          <Button label={busy ? '로그인하는 중' : '로그인'} onPress={submit} disabled={!ready || busy} />
          <Text style={styles.signupRow}>
            처음이신가요?{' '}
            <Text accessibilityRole="link" style={styles.signupLink} onPress={() => navigation.replace('EmailSignup')}>
              가입하기
            </Text>
          </Text>
        </>
      }
    >
      <View style={styles.form}>
        {appleAvailable ? (
          <>
            <AppleButton type="signIn" onPress={appleSignIn} disabled={appleBusy || busy} />
            <View style={styles.divider}>
              <View style={styles.dividerLine} />
              <Text style={styles.dividerText}>또는 이메일로</Text>
              <View style={styles.dividerLine} />
            </View>
          </>
        ) : null}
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
            returnKeyType="next"
          />
          <Field
            label="비밀번호"
            value={password}
            onChangeText={setPassword}
            placeholder="비밀번호"
            secureTextEntry
            autoCapitalize="none"
            autoComplete="current-password"
            textContentType="password"
            returnKeyType="done"
            onSubmitEditing={submit}
          />
        </FieldGroup>
        <Pressable
          accessibilityRole="button"
          onPress={() => navigation.navigate('ResetPassword', { email: email.trim() })}
          style={styles.forgot}
        >
          <Text style={styles.forgotText}>비밀번호를 잊었어요</Text>
        </Pressable>
        <FormMessage>{message}</FormMessage>
        {unconfirmed ? <ResendSignupEmail key={unconfirmed} email={unconfirmed} /> : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  form: { marginTop: 28 },
  option: { fontSize: 15, color: color.muted },
  optionStrong: { color: color.text, fontWeight: '700' },
  divider: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 22, marginBottom: space.md },
  dividerLine: { flex: 1, height: 1, backgroundColor: color.line },
  dividerText: { fontSize: 13, color: color.muted },
  forgot: { alignSelf: 'flex-end', paddingVertical: 10, marginTop: 6 },
  forgotText: { fontSize: 13, color: color.muted, textDecorationLine: 'underline' },
  signupRow: { ...font.small, color: color.muted, textAlign: 'center', marginTop: space.sm },
  signupLink: { color: color.text, fontWeight: '700' },
});
