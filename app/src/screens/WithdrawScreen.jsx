import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { withdraw } from '../account/withdraw';
import { useAuth } from '../auth/AuthProvider';
import { signedInWithApple } from '../auth/appleSignIn';
import Button from '../components/Button';
import Check from '../components/Check';
import ConfirmDialog from '../components/ConfirmDialog';
import Screen from '../components/Screen';
import SketchCard, { SketchLine } from '../components/SketchCard';
import { color } from '../theme';

// 13 회원 탈퇴(안내, 확인)
// 바로 지워지는 것을 보여 주고, 확인에 체크해야 탈퇴할 수 있어요.
// 같이 만든 앨범에서는 나가기만 해요. 내 사진만 지워지고 앨범은 친구에게 남아요(12/10 대흠 결정).
const GONE = [
  { text: '계정과 로그인 정보', icon: 'M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21c0-4 4-6 8-6s8 2 8 6' },
  { text: '프로필 사진과 닉네임', icon: 'M4 5h16v14H4zM8 10h.01M4 17l5-5 4 4 3-3 4 4' },
  { text: '내가 올린 사진 전부', icon: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13' },
  { text: '같이 만든 앨범에서 나가기\n앨범은 친구에게 남아요', icon: 'M3 8h14v12H3zM7 4h14v12' },
];

export default function WithdrawScreen({ navigation }) {
  const { signOut, session } = useAuth();
  const [checked, setChecked] = useState(false);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const run = async () => {
    setAsking(false);
    setBusy(true);
    setError(null);
    try {
      await withdraw({ apple: signedInWithApple(session) });
    } catch (e) {
      setBusy(false);
      setError(e && e.status === 0 ? '인터넷 연결을 확인하고 다시 시도해 주세요' : '지금은 탈퇴하지 못했어요. 잠시 후 다시 시도해 주세요');
      return;
    }
    // 서버에서는 이미 지워졌어요. 이 휴대폰의 로그인만 지우고 13.1로 가요.
    // 여기서 실패해도 탈퇴 실패 문구를 띄우지 않고 완료 화면으로 보내요.
    try {
      await signOut({ next: 'WithdrawDone', scope: 'local' });
    } catch {
      navigation.reset({ index: 0, routes: [{ name: 'WithdrawDone' }] });
    }
  };

  return (
    <Screen
      onBack={navigation.goBack}
      eyebrow="회원 탈퇴"
      title={'탈퇴하기 전에\n확인해 주세요'}
      footer={
        <>
          <View style={styles.topLine} pointerEvents="none"><SketchLine /></View>
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked }}
            onPress={() => setChecked((v) => !v)}
            style={styles.check}
          >
            <Check on={checked} />
            <Text style={styles.checkText}>위 내용을 모두 확인했어요</Text>
          </Pressable>
          {error ? <Text style={styles.error}>{error}</Text> : null}
          <Button
            label={checked ? (busy ? '탈퇴하는 중' : '탈퇴하기') : '확인에 체크해 주세요'}
            disabled={!checked || busy}
            onPress={() => setAsking(true)}
          />
        </>
      }
    >
      <Text style={styles.section}>바로 지워지는 것</Text>
      <SketchCard corner={24} style={styles.card}>
        {GONE.map((g, i) => {
          const [main, sub] = g.text.split('\n');
          return (
            <View key={g.text} style={styles.row}>
              <Svg width={22} height={22} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round">
                <Path d={g.icon} />
              </Svg>
              <View style={styles.rowText}>
                <Text style={styles.rowMain}>{main}</Text>
                {sub ? <Text style={styles.rowSub}>{sub}</Text> : null}
              </View>
              {i < GONE.length - 1 ? <SketchLine /> : null}
            </View>
          );
        })}
      </SketchCard>
      <Text style={styles.note}>탈퇴는 되돌릴 수 없어요. 같은 이메일로 다시 가입하면 새 계정으로 시작해요.</Text>
      <ConfirmDialog
        visible={asking}
        title="정말 탈퇴할까요?"
        body="계정과 올린 사진이 모두 지워지고 되돌릴 수 없어요."
        okLabel="탈퇴"
        danger
        onOk={run}
        onCancel={() => setAsking(false)}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  section: { marginTop: 20, marginBottom: 10, fontSize: 16, fontWeight: '800', color: color.text },
  card: { paddingHorizontal: 20, paddingVertical: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 13 },
  rowText: { flex: 1, gap: 2 },
  rowMain: { fontSize: 15, fontWeight: '600', lineHeight: 21, color: color.text },
  rowSub: { fontSize: 12, color: color.muted },
  note: { marginTop: 18, marginHorizontal: 4, fontSize: 13, lineHeight: 20, color: color.subtle },
  topLine: { position: 'absolute', left: 0, right: 0, top: 0 },
  check: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingTop: 0, paddingBottom: 8 },
  checkText: { fontSize: 15, fontWeight: '600', color: color.text },
  error: { fontSize: 13, color: color.danger, paddingBottom: 4 },
});
