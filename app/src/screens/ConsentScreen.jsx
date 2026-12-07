import * as MediaLibrary from 'expo-media-library/legacy';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { saveConsents } from '../api/endpoints';
import { useAuth, entryRouteFor } from '../auth/AuthProvider';
import Button from '../components/Button';
import Check from '../components/Check';
import SketchCard, { SketchLine } from '../components/SketchCard';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import { POLICY_VERSION } from '../config';
import { color, space } from '../theme';
import { openPolicy } from '../utils/policyLinks';

// 01.2 개인정보 동의, 사진 접근 권한
// 필수 동의를 서버에 저장하고(POST /me/consents), 아이폰 사진 접근 권한을 물어요.
// 사진 권한은 거절해도 다음으로 넘어가요. 사진 고르기 화면에서 다시 물어요.
const RULES = [
  { text: '내가 고른 사진만 분석해요', icon: 'M4 5h16v14H4zM8 14l3-3 3 3 2-2 4 4' },
  { text: '친구에게는 공개한 사진만 보여요', icon: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z' },
  { text: '사진의 위치 정보(GPS)는 읽지 않아요', icon: 'M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11zM4 4l16 16' },
  { text: '분석이 끝난 사진은 [보관 기간] 뒤 지워요', icon: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13' },
  { text: '사진 접근은 일부만 허용해도 괜찮아요', icon: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12l3 3 5-6' },
];

const ITEMS = [
  { type: 'terms', label: '이용약관' },
  { type: 'privacy', label: '개인정보 수집, 이용' },
];

export default function ConsentScreen({ navigation }) {
  const { setMe } = useAuth();
  const [on, setOn] = useState({ terms: false, privacy: false });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const all = ITEMS.every((item) => on[item.type]);
  const toggle = (type) => setOn((prev) => ({ ...prev, [type]: !prev[type] }));
  const toggleAll = () => setOn({ terms: !all, privacy: !all });

  const submit = async () => {
    if (!all || busy) return;
    setBusy(true);
    setMessage('');
    try {
      const me = await saveConsents(
        ITEMS.map((item) => ({ type: item.type, policy_version: POLICY_VERSION, agreed: true })),
      );
      setMe(me);
      try {
        await MediaLibrary.requestPermissionsAsync(false, ['photo']);
      } catch {
        // 권한 창을 못 띄워도 다음으로 넘어가요.
      }
      const next = entryRouteFor(me);
      navigation.reset({ index: 0, routes: [{ name: next === 'Consent' ? 'Profile' : next }] });
    } catch (error) {
      setMessage(error.message || '저장하지 못했어요. 다시 시도해 주세요.');
      setBusy(false);
    }
  };

  return (
    <Screen
      eyebrow="시작하기 전에"
      title="사진은 이렇게 다뤄요"
      footer={
        all ? (
          <>
            <Button label={busy ? '저장하는 중' : '동의하고 계속'} onPress={submit} disabled={busy} />
            <Text style={styles.next}>다음에 아이폰 사진 접근 창이 떠요</Text>
          </>
        ) : (
          <Button label="필수 항목에 동의해 주세요" disabled />
        )
      }
    >
      <SketchCard style={styles.rules}>
        {RULES.map((rule, index) => (
          <View key={rule.text} style={styles.rule}>
            <Svg width={22} height={22} viewBox="0 0 24 24">
              <Path d={rule.icon} fill="none" stroke={color.text} strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" />
            </Svg>
            <Text style={styles.ruleText}>{rule.text}</Text>
            {index < RULES.length - 1 ? <SketchLine /> : null}
          </View>
        ))}
      </SketchCard>

      <SketchCard style={styles.box}>
        <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: all }} onPress={toggleAll} style={[styles.row, styles.allRow]}>
          <Check on={all} />
          <Text style={styles.allText}>전체 동의</Text>
        </Pressable>
        {ITEMS.map((item) => (
          <View key={item.type} style={styles.itemRow}>
            <Pressable
              accessibilityRole="checkbox"
              accessibilityState={{ checked: on[item.type] }}
              onPress={() => toggle(item.type)}
              style={[styles.row, styles.itemPress]}
            >
              <Check on={on[item.type]} />
              <Text style={styles.itemText}>
                <Text style={styles.itemTag}>[필수]</Text> {item.label}
              </Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`${item.label} 자세히`}
              onPress={() => openPolicy(item.type).catch((error) => setMessage(error.message))}
              style={styles.more}
            >
              <Text style={styles.moreIcon}>›</Text>
            </Pressable>
          </View>
        ))}
      </SketchCard>
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  rules: { marginTop: 20, paddingHorizontal: 20, paddingVertical: 6 },
  rule: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 13 },
  ruleText: { flex: 1, fontSize: 15, fontWeight: '600', lineHeight: 21, color: color.text },
  box: { marginTop: 12, paddingHorizontal: 18, paddingTop: space.sm, paddingBottom: 10 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  allRow: { paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: '#DADADA' },
  allText: { fontSize: 16, fontWeight: '800', color: color.text },
  itemRow: { flexDirection: 'row', alignItems: 'center' },
  itemPress: { flex: 1, paddingVertical: 11 },
  itemText: { fontSize: 14, fontWeight: '600', color: color.text },
  itemTag: { color: color.muted, fontWeight: '500' },
  more: { width: 32, height: 44, alignItems: 'center', justifyContent: 'center' },
  moreIcon: { fontSize: 22, color: color.muted },
  next: { marginTop: 10, textAlign: 'center', fontSize: 12, color: color.muted },
});
