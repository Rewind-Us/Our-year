import { StyleSheet, Text, View } from 'react-native';
import Svg, { Path, SvgXml } from 'react-native-svg';
import { LOGO, START_COUPLE } from '../art/drawings';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { DEMO_MODE } from '../config';
import { YEARBOOK_TEST_ROOM } from '../dev/yearbookTestRoom';
import { color, font } from '../theme';
import { comingSoon } from '../utils/comingSoon';

// 01 시작 화면
export default function StartScreen({ navigation }) {
  return (
    <Screen
      scroll={false}
      footerStyle={styles.footer}
      backdrop={
        // 캔버스처럼 화면 전체 한가운데에서 44px 위로 올려 둬요.
        <View style={styles.center} pointerEvents="none">
          <Text style={styles.subtitle}>같은 날, 서로 다른 시선</Text>
          <View accessible accessibilityRole="header" accessibilityLabel="올해 우리는, rewind us" style={styles.logoBox}>
            <Svg width={LOGO.width} height={LOGO.height} viewBox={`0 0 ${LOGO.width} ${LOGO.height}`} style={styles.logo}>
              <Path d={LOGO.d} fill={color.ink} stroke={color.ink} strokeWidth={0.5} strokeLinejoin="round" />
            </Svg>
          </View>
          <View style={styles.couple} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
            <SvgXml xml={START_COUPLE} width={132} height={60} />
            {DEMO_MODE ? <Text style={styles.demo}>예시 모드: 가짜 서버로 동작해요</Text> : null}
          </View>
        </View>
      }
      headerRight={__DEV__ ? <Button label="화면 목록" variant="text" onPress={() => navigation.navigate('DevMenu')} /> : null}
      footer={
        <>
          {DEMO_MODE ? <Button label="이어북 만들기" onPress={() => navigation.navigate('Yearbook', { pickFromLibrary: true })} /> : null}
          {DEMO_MODE ? <Button label="KAN-87 테스트 방" variant="secondary"
            onPress={() => navigation.navigate('Yearbook', { roomId: YEARBOOK_TEST_ROOM })} /> : null}
          <Text style={styles.loginRow}>
            이미 계정이 있나요?{' '}
            <Text accessibilityRole="link" style={styles.loginLink} onPress={() => navigation.navigate('Login')}>
              로그인
            </Text>
          </Text>
          <Button variant="secondary" style={styles.option56} onPress={() => comingSoon('Apple 로그인은 개발자 계정이 생기면 붙여요.')}>
            <Text style={styles.option}><Text style={styles.optionStrong}>Apple</Text>로 계속하기</Text>
          </Button>
          <Button variant="secondary" style={styles.option56} onPress={() => navigation.navigate('EmailSignup')}>
            <Text style={styles.option}><Text style={styles.optionStrong}>이메일</Text>로 가입하기</Text>
          </Button>
          <Text style={styles.terms}>계속하면 이용약관 및 개인정보 처리방침에 동의하게 돼요.</Text>
        </>
      }
    >
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 4, transform: [{ translateY: -44 }] },
  subtitle: { fontSize: 15, lineHeight: 19, paddingHorizontal: 6, color: color.muted, backgroundColor: color.background },
  logoBox: { backgroundColor: color.background },
  logo: { overflow: 'visible' },
  couple: { marginTop: -4, transform: [{ translateY: 6 }], alignItems: 'center' },
  demo: { ...font.caption, position: 'absolute', top: 72, width: 200, textAlign: 'center', color: color.muted },
  footer: { gap: 10, paddingHorizontal: 16 },
  option56: { minHeight: 56 },
  loginRow: { ...font.small, color: color.muted, textAlign: 'center', marginBottom: 8 },
  loginLink: { color: color.text, fontWeight: '700' },
  option: { fontSize: 15, color: color.muted },
  optionStrong: { color: color.text, fontWeight: '700' },
  terms: { fontSize: 11, lineHeight: 18, color: color.muted, textAlign: 'center', marginTop: 8 },
});
