import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { categoryOf, decide, getBucket, savedMonth, SHOTS } from '../shots/shotsMock';
import { color, radius } from '../theme';

// 11.5 관심사 다시 보기
// 캡처를 하나씩 보면서 「내년에 해 볼래요」(12 버킷리스트에 더해요), 「이미 했어요」, 「지난 관심」 중 하나를 골라요.
// 관심사에서 들어오면 그 관심사만, 11에서 들어오면 전체를 봐요. 끝까지 보면 12 버킷리스트로 가요.
const DONE_TEXT = { next_year: '버킷리스트에 넣었어요', done: '이미 했어요', past: '지난 관심으로 넘겼어요' };

export default function ShotDetailScreen({ navigation, route }) {
  const { cat, id } = route.params || {};
  const list = cat ? SHOTS.filter((s) => categoryOf(s.category_id).category_id === cat) : SHOTS;
  const start = Math.max(0, list.findIndex((s) => s.shot_id === id));
  const [index, setIndex] = useState(start);
  const [decisions, setDecisions] = useState({});

  useEffect(() => {
    getBucket().then((st) => setDecisions(st.decisions));
  }, []);

  const shot = list[index];
  const catLabel = categoryOf(shot.category_id).label;
  const past = decisions[shot.shot_id];

  const choose = async (choice) => {
    const st = await decide(shot, choice);
    setDecisions(st.decisions);
    if (index + 1 < list.length) setIndex(index + 1);
    else navigation.replace('Bucket');
  };

  return (
    <Screen
      onBack={navigation.goBack}
      headerRight={<Text style={styles.pos}>{index + 1} / {list.length}</Text>}
      eyebrow={`${savedMonth(shot)}월에 저장했어요, ${shot.saved_count}번`}
      title={shot.title}
      footer={
        <>
          <Button label="내년에 해 볼래요" onPress={() => choose('next_year')} />
          <View style={styles.row}>
            <Button label="이미 했어요" variant="outline" onPress={() => choose('done')} style={styles.half} />
            <Button label="지난 관심" variant="outline" onPress={() => choose('past')} style={styles.half} />
          </View>
        </>
      }
    >
      <View style={styles.frame}>
        <View style={styles.shot} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          <View style={[styles.bar, styles.barTitle]} />
          <View style={[styles.bar, { width: '85%' }]} />
          <View style={[styles.bar, { width: '75%' }]} />
          <View style={styles.block} />
        </View>
        <View style={styles.badge}><Text style={styles.badgeText}>{catLabel}</Text></View>
      </View>
      {shot.linked ? (
        <View style={styles.note}>
          <Text style={styles.noteIcon}>✓</Text>
          <Text style={styles.noteText}>{shot.linked}</Text>
        </View>
      ) : null}
      {past ? <Text style={styles.past}>지난번에 고른 것: {DONE_TEXT[past]}</Text> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  pos: { fontSize: 14, fontWeight: '700', color: color.text },
  frame: { marginTop: 18, padding: 12, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text },
  shot: { height: 300, borderRadius: 18, backgroundColor: color.soft, padding: 22, gap: 10 },
  bar: { height: 10, borderRadius: 5, backgroundColor: '#E8E8E8' },
  barTitle: { width: '60%', height: 14, backgroundColor: '#E2E2E2' },
  block: { flex: 1, marginTop: 6, borderRadius: 12, backgroundColor: '#EAEAEA' },
  badge: { position: 'absolute', left: 24, top: 24, height: 28, paddingHorizontal: 12, borderRadius: 14, borderWidth: 1.5, borderColor: color.text, backgroundColor: color.background, justifyContent: 'center' },
  badgeText: { fontSize: 12, fontWeight: '800', color: color.text },
  note: { marginTop: 12, flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 12, paddingHorizontal: 16, borderRadius: 18, backgroundColor: color.soft },
  noteIcon: { fontSize: 15, fontWeight: '900', color: color.text },
  noteText: { flex: 1, fontSize: 14, fontWeight: '600', color: color.text },
  past: { marginTop: 12, fontSize: 13, color: color.muted, textAlign: 'center' },
  row: { flexDirection: 'row', gap: 10 },
  half: { flex: 1, minHeight: 54 },
});
