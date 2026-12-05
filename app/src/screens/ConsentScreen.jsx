import * as MediaLibrary from 'expo-media-library/legacy';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { saveConsents } from '../api/endpoints';
import { useAuth, entryRouteFor } from '../auth/AuthProvider';
import Button from '../components/Button';
import Check from '../components/Check';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import { POLICY_VERSION } from '../config';
import { color, radius, space } from '../theme';
import { openPolicy } from '../utils/policyLinks';

// 01.2 개인정보 동의, 사진 접근 권한
// 필수 동의를 서버에 저장하고(POST /me/consents), 아이폰 사진 접근 권한을 물어요.
// 사진 권한은 거절해도 다음으로 넘어가요. 사진 고르기 화면에서 다시 물어요.
const RULES = [
  '내가 고른 사진만 분석해요',
  '친구에게는 공개한 사진만 보여요',
  '사진의 위치 정보(GPS)는 읽지 않아요',
  '분석이 끝난 사진은 [보관 기간] 뒤 지워요',
  '사진 접근은 일부만 허용해도 괜찮아요',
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
          <Button label={busy ? '저장하는 중' : '동의하고 계속'} onPress={submit} disabled={busy} />
        ) : (
          <Button label="필수 항목에 동의해 주세요" disabled />
        )
      }
    >
      <View style={styles.rules}>
        {RULES.map((text, index) => (
          <View key={text} style={[styles.rule, index < RULES.length - 1 && styles.ruleLine]}>
            <Text style={styles.ruleDot}>•</Text>
            <Text style={styles.ruleText}>{text}</Text>
          </View>
        ))}
      </View>

      <View style={styles.box}>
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
      </View>
      <FormMessage>{message}</FormMessage>
    </Screen>
  );
}

const styles = StyleSheet.create({
  rules: {
    marginTop: 20,
    paddingHorizontal: 20,
    paddingVertical: 6,
    borderRadius: radius.card,
    borderWidth: 1.5,
    borderColor: color.text,
  },
  rule: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 13 },
  ruleLine: { borderBottomWidth: 1, borderBottomColor: color.line },
  ruleDot: { fontSize: 18, color: color.text, width: 12, textAlign: 'center' },
  ruleText: { flex: 1, fontSize: 15, fontWeight: '600', lineHeight: 21, color: color.text },
  box: {
    marginTop: 12,
    paddingHorizontal: 18,
    paddingTop: space.sm,
    paddingBottom: 10,
    borderRadius: radius.card,
    backgroundColor: color.soft,
    borderWidth: 1.5,
    borderColor: color.text,
  },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  allRow: { paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: '#DADADA' },
  allText: { fontSize: 16, fontWeight: '800', color: color.text },
  itemRow: { flexDirection: 'row', alignItems: 'center' },
  itemPress: { flex: 1, paddingVertical: 11 },
  itemText: { fontSize: 14, fontWeight: '600', color: color.text },
  itemTag: { color: color.muted, fontWeight: '500' },
  more: { width: 32, height: 44, alignItems: 'center', justifyContent: 'center' },
  moreIcon: { fontSize: 22, color: color.muted },
});
