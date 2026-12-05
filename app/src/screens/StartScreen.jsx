import { StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { DEMO_MODE } from '../config';
import { color, font, space } from '../theme';
import { comingSoon } from '../utils/comingSoon';

// 01 시작 화면
export default function StartScreen({ navigation }) {
  return (
    <Screen
      scroll={false}
      headerRight={__DEV__ ? <Button label="화면 목록" variant="text" onPress={() => navigation.navigate('DevMenu')} /> : null}
      footer={
        <>
          {DEMO_MODE ? <Button label="이어북 만들기" onPress={() => navigation.navigate('Yearbook', { pickFromLibrary: true })} /> : null}
          <Text style={styles.loginRow}>
            이미 계정이 있나요?{' '}
            <Text accessibilityRole="link" style={styles.loginLink} onPress={() => navigation.navigate('Login')}>
              로그인
            </Text>
          </Text>
          <Button variant="secondary" onPress={() => comingSoon('Apple 로그인은 개발자 계정이 생기면 붙여요.')}>
            <Text style={styles.option}><Text style={styles.optionStrong}>Apple</Text>로 계속하기</Text>
          </Button>
          <Button variant="secondary" onPress={() => navigation.navigate('EmailSignup')}>
            <Text style={styles.option}><Text style={styles.optionStrong}>이메일</Text>로 가입하기</Text>
          </Button>
          <Text style={styles.terms}>계속하면 이용약관 및 개인정보 처리방침에 동의하게 돼요.</Text>
        </>
      }
    >
      <View style={styles.center}>
        <Text accessibilityRole="header" style={styles.title}>올해 우리는</Text>
        <Text style={styles.subtitle}>같은 날, 서로 다른 시선</Text>
        {DEMO_MODE ? <Text style={styles.demo}>예시 모드: 가짜 서버로 동작해요</Text> : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 10 },
  title: { fontSize: 44, fontWeight: '900', letterSpacing: -2, color: color.text },
  subtitle: { ...font.body, color: color.muted },
  demo: { ...font.caption, color: color.muted, marginTop: space.md, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 10, backgroundColor: color.soft },
  loginRow: { ...font.small, color: color.muted, textAlign: 'center', marginBottom: space.xs },
  loginLink: { color: color.text, fontWeight: '700' },
  option: { fontSize: 15, color: color.muted },
  optionStrong: { color: color.text, fontWeight: '700' },
  terms: { fontSize: 11, lineHeight: 18, color: color.muted, textAlign: 'center', marginTop: space.xs },
});
