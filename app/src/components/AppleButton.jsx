import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { isAppleSignInAvailable } from '../auth/appleSignIn';
import { color, font } from '../theme';
import Button from './Button';

// Apple 로그인 버튼이에요. 아이폰에서만 보여요(웹, 예시 모드에서는 숨겨요).
// Apple 가이드라인의 직접 만든 버튼 규칙을 따라요: Apple 로고와 「Apple로 계속하기」 문구, 흰 바탕에 검은 글자와 테두리.
// 테두리와 높이는 아래 「이메일로 가입하기」와 같은 손그림 버튼이에요.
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

const APPLE_LOGO = 'M788.1 340.9c-5.8 4.5-108.2 62.2-108.2 190.5 0 148.4 130.3 200.9 134.2 202.2-.6 3.2-20.7 71.9-68.7 141.9-42.8 61.6-87.5 123.1-155.5 123.1s-85.5-39.5-164-39.5c-76.5 0-103.7 40.8-165.9 40.8s-105.6-57-155.5-127C46.7 790.7 0 663 0 541.8c0-194.4 126.4-297.5 250.8-297.5 66.1 0 121.2 43.4 162.7 43.4 39.5 0 101.1-46 176.3-46 28.5 0 130.9 2.6 198.3 99.2zm-234-181.5c31.1-36.9 53.1-88.1 53.1-139.3 0-7.1-.6-14.3-1.9-20.1-50.6 1.9-110.8 33.7-147.1 75.8-28.5 32.4-55.1 83.6-55.1 135.5 0 7.8 1.3 15.6 1.9 18.1 3.2.6 8.4 1.3 13.6 1.3 45.4 0 102.5-30.4 135.5-71.3z';

export default function AppleButton({ type = 'continue', onPress, disabled = false }) {
  const available = useAppleAvailable();
  if (!available) return null;
  const label = type === 'signIn' ? 'Apple로 로그인' : 'Apple로 계속하기';
  return (
    <Button variant="secondary" style={styles.button} onPress={onPress} disabled={disabled} accessibilityLabel={label}>
      <View style={styles.row}>
        <Svg width={15} height={18} viewBox="0 0 814 1000" accessibilityElementsHidden importantForAccessibility="no">
          <Path d={APPLE_LOGO} fill={color.text} />
        </Svg>
        <Text style={styles.label}>{label}</Text>
      </View>
    </Button>
  );
}

const styles = StyleSheet.create({
  button: { minHeight: 56 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  label: { ...font.button, color: color.text },
});
