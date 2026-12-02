import { StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { retryAnalysis } from '../rooms/linkingMock';
import { color, radius } from '../theme';

// 07.5 예외: 후보 없음, 분석 실패
const COPY = {
  analysis_failed: {
    eyebrow: '분석 실패',
    title: '분석하지\n못했어요',
    sub: '고른 사진은 그대로 남아 있어요.',
    tips: ['다시 시도해도 사진이 두 번 올라가지 않아요', '계속 안 되면 잠시 후에 다시 열어 주세요'],
  },
  no_candidates: {
    eyebrow: '후보 없음',
    title: '같이 보낸 순간을\n찾지 못했어요',
    sub: '촬영 시각이 가깝거나 장소가 비슷한 사진이 없었어요.',
    tips: ['같은 날 함께 있었던 사진으로 다시 골라 보세요', '촬영 시각이 빠진 사진은 찾기 어려워요', '공개한 사진이 너무 적지 않은지 확인해 보세요'],
  },
};

// 와이어프레임처럼 동그라미 두 개. 왼쪽은 웃는 얼굴, 오른쪽은 시무룩한 얼굴이에요.
// 분석 실패일 때는 동그라미 테두리가 점선이에요.
function Face({ sad, dashed }) {
  return (
    <View style={[styles.face, dashed && styles.faceDashed]}>
      <View style={[styles.eye, { left: sad ? 30 : 32 }]} />
      <View style={[styles.eye, { left: sad ? 57 : 53 }]} />
      <View style={[styles.mouth, sad ? styles.frown : styles.smile, { left: sad ? 34 : 32 }]} />
    </View>
  );
}

function Faces({ dashed }) {
  return (
    <View style={styles.faces} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Face dashed={dashed} />
      <Face sad dashed={dashed} />
    </View>
  );
}

export default function EmptyScreen({ navigation, route }) {
  // kind는 계약의 방 상태예요: no_candidates, analysis_failed
  const { roomId, kind = 'no_candidates' } = route.params || {};
  const copy = COPY[kind] || COPY.no_candidates;
  const failed = kind === 'analysis_failed';

  const home = () => navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  const retry = async () => {
    await retryAnalysis(roomId);
    navigation.replace('Status', { roomId });
  };

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : home}
      eyebrow={copy.eyebrow}
      title={copy.title}
      footer={
        <View style={styles.row}>
          <Button label="앨범으로" variant="outline" onPress={home} style={styles.half} />
          {failed ? (
            <Button label="다시 시도" onPress={retry} style={styles.half} />
          ) : (
            <Button label="다시 고르기" onPress={() => navigation.replace('Select', { roomId })} style={styles.half} />
          )}
        </View>
      }
    >
      <Faces dashed={failed} />
      <View style={styles.box}>
        <Text style={styles.sub}>{copy.sub}</Text>
        {copy.tips.map((t) => (
          <View key={t} style={styles.tip}>
            <View style={styles.bullet} />
            <Text style={styles.tipText}>{t}</Text>
          </View>
        ))}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  faces: { flexDirection: 'row', justifyContent: 'center', gap: 8, paddingTop: 48, paddingBottom: 40 },
  face: { width: 96, height: 96, borderRadius: 48, borderWidth: 1.8, borderColor: color.text },
  faceDashed: { borderStyle: 'dashed' },
  eye: { position: 'absolute', top: 38, width: 6, height: 6, borderRadius: 3, backgroundColor: color.text },
  mouth: { position: 'absolute', width: 24, height: 8, borderColor: color.text },
  smile: { top: 54, borderBottomWidth: 1.8, borderLeftWidth: 1.8, borderRightWidth: 1.8, borderTopWidth: 0, borderBottomLeftRadius: 12, borderBottomRightRadius: 12, borderLeftColor: 'transparent', borderRightColor: 'transparent' },
  frown: { top: 58, borderTopWidth: 1.8, borderLeftWidth: 1.8, borderRightWidth: 1.8, borderBottomWidth: 0, borderTopLeftRadius: 12, borderTopRightRadius: 12, borderLeftColor: 'transparent', borderRightColor: 'transparent' },
  box: { padding: 20, paddingHorizontal: 22, borderRadius: radius.card, backgroundColor: color.soft, borderWidth: 1.5, borderColor: color.text, gap: 12 },
  sub: { fontSize: 14, color: color.subtle },
  tip: { flexDirection: 'row', gap: 10 },
  bullet: { width: 5, height: 5, marginTop: 9, borderRadius: 3, backgroundColor: color.text },
  tipText: { flex: 1, fontSize: 15, fontWeight: '600', lineHeight: 22, color: color.text },
  row: { flexDirection: 'row', gap: 10 },
  half: { flex: 1 },
});
