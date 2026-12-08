import { StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { color } from '../theme';

// 13.1 탈퇴 완료
// 탈퇴하면 로그아웃된 상태로 이 화면이 먼저 보여요. 「처음으로」는 01 시작 화면이에요.
const CHECK = 'M4.8 12.3 C5.3 12.7 6.5 14.0 7.4 14.7 C8.3 15.4 9.3 16.7 10.1 16.7 C10.8 16.7 11.2 15.5 11.9 14.7 C12.6 13.9 13.5 12.7 14.3 11.8 C15.2 11.0 16.3 10.3 17.1 9.5 C17.9 8.7 18.9 7.4 19.2 7.0';

export default function WithdrawDoneScreen({ navigation }) {
  return (
    <Screen
      scroll={false}
      footer={<Button label="처음으로" onPress={() => navigation.reset({ index: 0, routes: [{ name: 'Start' }] })} />}
    >
      <View style={styles.center}>
        <View style={styles.badge}>
          <Svg width={30} height={30} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round">
            <Path d={CHECK} />
          </Svg>
        </View>
        <Text accessibilityRole="header" style={styles.title}>탈퇴했어요</Text>
        <Text style={styles.body}>{'계정과 올린 사진을 모두 지웠어요.\n그동안 함께해 줘서 고마워요.'}</Text>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 16 },
  badge: { width: 72, height: 72, borderRadius: 36, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  title: { marginTop: 8, fontSize: 30, fontWeight: '800', letterSpacing: -1, color: color.text },
  body: { fontSize: 15, lineHeight: 23, color: color.subtle, textAlign: 'center' },
});
