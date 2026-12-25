import { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';
import { CLOTHESLINE, PIN } from '../art/drawings';
import { UPLOAD } from '../art/icons';
import Button from '../components/Button';
import Header from '../components/Header';
import Icon from '../components/Icon';
import PhotoBox from '../components/PhotoBox';
import SketchBorder from '../components/SketchBorder';
import SketchCard from '../components/SketchCard';
import Snow from '../components/Snow';
import { TARGET_YEAR } from '../config';
import { CARD_WIDTH } from '../photos/sizedSource';
import { friendPhoto, formatWhen, myPhoto, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { askReviewOnce, takeShareNudge } from '../share/recapNudge';
import { color, font, space } from '../theme';

// 07 회고 카드
// 둘 다 「맞아요」한 순간을 두 사람의 시선으로 나란히 보여 줘요.
// 순간마다 빨랫줄에 집게로 걸린 카드예요. 옆으로 넘겨서 다음 순간을 봐요.
const CARD = 300;
const GAP = 24;
export default function RecapScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { room, data, now, myName, friendName } = useLinking(roomId, { poll: true });
  // 친구가 앨범을 나갔으면 친구 사진 자리에 그 사실을 적어요(12/10 결정).
  const friendLabel = room?.partner_left ? '친구가 나갔어요' : `${friendName}의 사진`;
  const moments = data ? recapItems(data, now) : [];
  const year = TARGET_YEAR;
  // 첫 카드가 어느 폭의 화면에서든 가운데에 오도록 좌우 여백을 계산해요.
  const { width } = useWindowDimensions();
  const side = Math.max((width - CARD) / 2, space.md);

  // 회고를 처음 본 순간에 한 번만 「친구에게 보여 주기」를 권해요(KAN-132).
  const [nudge, setNudge] = useState(false);
  const hasMoments = moments.length > 0;
  useEffect(() => {
    if (!hasMoments) return undefined;
    let alive = true;
    takeShareNudge(roomId).then((show) => { if (alive && show) setNudge(true); });
    return () => { alive = false; };
  }, [hasMoments, roomId]);
  const shareFirst = () => {
    setNudge(false);
    navigation.navigate('Export', { roomId, from: 'recap', momentId: moments[0].candidate_id });
  };

  // 회고를 다 보고 나갈 때 별점을 한 번 물어요. 순간이 하나도 없으면 묻지 않아요.
  const done = () => {
    if (hasMoments) askReviewOnce();
    navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <Snow />
      <Header
        onBack={navigation.canGoBack() ? navigation.goBack : undefined}
        right={
          <Button variant="pill" label="완료" onPress={done} />
        }
      />
      <Text style={styles.eyebrow}>{year}, {moments.length}개의 순간</Text>
      <Text accessibilityRole="header" style={styles.title}>{myName} & {friendName}</Text>
      {data && !moments.length ? (
        <View style={styles.lineWrap}>
          <Text style={styles.empty}>아직 둘 다 맞다고 한 순간이 없어요</Text>
        </View>
      ) : (
        <ScrollView
          horizontal
          snapToInterval={CARD + GAP}
          decelerationRate="fast"
          contentContainerStyle={[styles.line, { paddingHorizontal: side }]}
          style={styles.lineWrap}
        >
          {moments.map((m) => (
            <View key={m.candidate_id} style={styles.slot}>
              <Svg width={CARD + 24} height={30} viewBox="0 0 324 30" style={styles.rope} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
                <Path d={CLOTHESLINE} fill="none" stroke={color.ink} strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round" />
              </Svg>
              <Svg width={18} height={34} viewBox="0 0 18 34" style={styles.pin} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
                <Path d={PIN} fill={color.primary} stroke={color.ink} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" />
                <Path d="M9 6 L9 28" stroke="#FFFFFF" strokeWidth={1.8} strokeLinecap="round" />
              </Svg>
              <SketchCard style={styles.card}>
                <View style={styles.pair}>
                  <PhotoBox uri={myPhoto(m).preview_url} width={CARD_WIDTH} style={styles.photo} />
                  <PhotoBox uri={friendPhoto(m)?.preview_url} width={CARD_WIDTH} label={friendLabel} style={styles.photo} />
                </View>
                <View style={styles.pair}>
                  <Text style={styles.caption}>{myName}의 시선</Text>
                  <Text style={styles.caption}>{friendName}의 시선</Text>
                </View>
                <View style={styles.foot}>
                  <Text style={styles.when}>{formatWhen(myPhoto(m).captured_at)}</Text>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="이 순간 공유, 저장"
                    onPress={() => navigation.navigate('Export', { roomId, from: 'recap', momentId: m.candidate_id })}
                    style={styles.share}
                  >
                    <SketchBorder corner={18} />
                    <View><Icon paths={UPLOAD} size={16} /></View>
                  </Pressable>
                </View>
              </SketchCard>
            </View>
          ))}
        </ScrollView>
      )}
      {nudge ? (
        // 작은 화면에서도 카드가 눌리지 않게 한 줄로 두고, 떠 있는 동안은 넘기기 안내를 숨겨요.
        <View style={styles.nudge}>
          <SketchBorder corner={16} />
          <Text style={styles.nudgeText}>친구에게 보여 줄까요?</Text>
          <Button variant="pill" label="공유하기" onPress={shareFirst} />
          <Pressable accessibilityRole="button" accessibilityLabel="공유 권유 닫기" hitSlop={10} onPress={() => setNudge(false)} style={styles.nudgeClose}>
            <Text style={styles.nudgeCloseLabel}>✕</Text>
          </Pressable>
        </View>
      ) : moments.length > 1 ? <Text style={styles.hint}>옆으로 넘겨서 다음 순간 보기 →</Text> : null}
      <View style={styles.footer}>
        <Button onPress={() => navigation.navigate('Yearbook', { roomId })}>
          <View style={styles.playRow}>
            <Svg width={15} height={15} viewBox="0 0 24 24"><Path d="M8 5v14l11-7z" fill={color.onPrimary} /></Svg>
            <Text style={styles.playLabel}>이어북 보기</Text>
          </View>
        </Button>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  eyebrow: { marginTop: 12, marginHorizontal: space.lg, marginBottom: 6, fontSize: 15, color: color.muted },
  title: { marginHorizontal: space.lg, marginBottom: 18, fontSize: 34, fontWeight: '800', letterSpacing: -1, color: color.text },
  lineWrap: { flex: 1 },
  line: { paddingTop: 8, gap: GAP },
  empty: { marginTop: 40, marginHorizontal: space.lg, textAlign: 'center', fontSize: 15, lineHeight: 22, color: color.muted },
  slot: { width: CARD, alignItems: 'center' },
  rope: { marginHorizontal: -12, overflow: 'visible' },
  pin: { marginTop: -22, zIndex: 2 },
  card: { width: CARD, marginTop: -10, padding: 14, gap: 12 },
  pair: { flexDirection: 'row', gap: 6 },
  photo: { flex: 1, height: 176 },
  caption: { flex: 1, fontSize: 12, color: color.muted },
  foot: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  when: { fontSize: 16, fontWeight: '800', color: color.text },
  share: { width: 36, height: 36, marginVertical: -6, marginRight: -4, borderRadius: 18, backgroundColor: color.background, alignItems: 'center', justifyContent: 'center' },
  hint: { marginTop: 8, textAlign: 'center', fontSize: 13, color: color.muted },
  nudge: { marginTop: 8, marginHorizontal: space.lg, paddingVertical: 8, paddingLeft: 16, paddingRight: 8, flexDirection: 'row', alignItems: 'center', gap: 8, borderRadius: 16, backgroundColor: color.background },
  nudgeText: { flex: 1, fontSize: 15, fontWeight: '700', color: color.text },
  nudgeClose: { width: 32, height: 32, alignItems: 'center', justifyContent: 'center' },
  nudgeCloseLabel: { fontSize: 16, color: color.muted },
  footer: { paddingHorizontal: space.lg, paddingTop: 14, paddingBottom: space.md },
  playRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  playLabel: { ...font.button, color: color.onPrimary },
});
