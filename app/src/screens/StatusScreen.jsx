import { useEffect, useRef, useState } from 'react';
import { Animated, Easing, Pressable, StyleSheet, Text, View } from 'react-native';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { candidateItems, forceStatus, roomState } from '../rooms/linkingMock';
import { useLinking } from '../rooms/useLinking';
import { color, radius, space } from '../theme';

// 05 분석 상태
// 방과 이름은 서버(GET /rooms/{id}), 분석 진행은 예시 흐름(rooms/linkingMock.js)이에요.
// 제출하고 6초 뒤 친구 제출, 12초 뒤 분석이 끝나요. 개발 중에는 위쪽 상태 표시를 눌러 단계를 바꿀 수 있어요.
// 분석이 실패하거나 후보가 없으면 바로 07.5 예외 화면으로 가요.
const DOT = 10;
const DEV_ORDER = ['awaiting_submission', 'analyzing', 'reviewing', 'analysis_failed'];

function copyFor(stage, friendName, count) {
  switch (stage) {
    case 'awaiting_submission':
      return { chip: '1 / 2 제출', headline: `${friendName}님이\n사진을 고르고 있어요`, sub: '둘 다 제출하면 바로 분석을 시작하고 알림으로 알려 드려요.' };
    case 'reviewing':
    case 'recap_ready':
      return { chip: '준비 완료', headline: `같이 보낸 순간\n${count}개를 찾았어요`, sub: '친구에게 보여 줄 사진을 고르면 바로 볼 수 있어요.' };
    default:
      return { chip: '분석 중', headline: '같이 보낸 순간을\n찾고 있어요', sub: '촬영 시각과 사진 속 장소를 맞춰 보는 중이에요.' };
  }
}

// 분석 중일 때 점이 선 위를 왔다 갔다 해요. (와이어프레임: 1.8초에 한 번 왕복)
function MovingDot({ width }) {
  const x = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const half = { duration: 900, easing: Easing.inOut(Easing.ease), useNativeDriver: true };
    const loop = Animated.loop(
      Animated.sequence([Animated.timing(x, { toValue: 1, ...half }), Animated.timing(x, { toValue: 0, ...half })]),
    );
    loop.start();
    return () => loop.stop();
  }, [x]);
  const translateX = x.interpolate({ inputRange: [0, 1], outputRange: [0, Math.max(width - DOT, 0)] });
  return <Animated.View style={[styles.dot, { transform: [{ translateX }] }]} />;
}

export default function StatusScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, setData, now, loaded, myName, friendName } = useLinking(roomId, { tickMs: 1000 });
  const [trackWidth, setTrackWidth] = useState(0);

  // 계약의 방 상태(docs/linking-api.md): awaiting_submission, analyzing, reviewing, recap_ready, no_candidates, analysis_failed
  const { status: stage, viewer_submission: mySubmission, partner_submission: friendSubmission } = roomState(data, now);
  const ready = stage === 'reviewing' || stage === 'recap_ready';
  const count = candidateItems(data, now).length;
  const text = copyFor(stage, friendName, count);
  const friendIn = friendSubmission === 'submitted';
  const mine = data?.photos?.length || 0;

  // 실패하거나 후보가 없으면 07.5로, 아직 사진을 안 냈으면 04로 가요.
  useEffect(() => {
    if (!loaded) return;
    if (stage === 'analysis_failed') navigation.replace('Empty', { roomId, kind: 'analysis_failed' });
    else if (stage === 'no_candidates') navigation.replace('Empty', { roomId, kind: 'no_candidates' });
    else if (mySubmission === 'pending') navigation.replace('Select', { roomId });
  }, [loaded, stage, mySubmission, navigation, roomId]);

  const cycle = async () => {
    const next = DEV_ORDER[(DEV_ORDER.indexOf(stage) + 1) % DEV_ORDER.length];
    setData(await forceStatus(roomId, next));
  };
  const home = () => navigation.reset({ index: 0, routes: [{ name: 'Home' }] });

  const chip = (
    <Pressable
      accessibilityRole={__DEV__ ? 'button' : 'text'}
      accessibilityHint={__DEV__ ? '개발용: 눌러서 분석 단계 바꾸기' : undefined}
      onPress={__DEV__ ? cycle : undefined}
      style={styles.chip}
    >
      <Text style={styles.chipText}>{text.chip}</Text>
    </Pressable>
  );

  return (
    <Screen
      onBack={home}
      headerRight={chip}
      eyebrow={`${myName} & ${friendName}`}
      title={text.headline}
      description={text.sub}
      footer={
        ready ? (
          <Button label="공개할 사진 고르기" onPress={() => navigation.navigate('Approve', { roomId })} />
        ) : null
      }
    >
      <View style={styles.card}>
        <View style={styles.person}>
          <Avatar name={myName} size={64} />
          <Text style={styles.name}>{myName}</Text>
          <Text style={styles.note}>{mine}장</Text>
        </View>
        <View style={styles.track} onLayout={(e) => setTrackWidth(e.nativeEvent.layout.width)}>
          <View style={[styles.line, friendIn ? styles.lineSolid : styles.lineDashed]} />
          {stage === 'analyzing' && trackWidth > 0 ? <MovingDot width={trackWidth} /> : null}
          {ready ? (
            <View style={styles.node}>
              <Text style={styles.nodeText}>{count}</Text>
            </View>
          ) : null}
        </View>
        <View style={styles.person}>
          {friendIn ? <Avatar name={friendName} size={64} /> : <Avatar dashed size={64} label={friendName.slice(0, 1)} />}
          <Text style={styles.name}>{friendName}</Text>
          <Text style={styles.note}>{friendIn ? '제출 완료' : '고르는 중'}</Text>
        </View>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  chip: { paddingHorizontal: 12, height: 32, borderRadius: 16, backgroundColor: color.soft, justifyContent: 'center' },
  chipText: { fontSize: 13, fontWeight: '700', color: color.text },
  card: {
    marginTop: space.xl,
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 26,
    paddingHorizontal: 20,
    borderRadius: radius.card,
    borderWidth: 1.5,
    borderColor: color.text,
  },
  person: { alignItems: 'center', gap: 4 },
  name: { marginTop: 6, fontSize: 14, fontWeight: '700', color: color.text },
  note: { fontSize: 12, color: color.muted },
  track: { flex: 1, height: 40, marginHorizontal: space.sm, marginBottom: 36, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  line: { position: 'absolute', left: 0, right: 0, top: 19, borderTopWidth: 1.5 },
  lineSolid: { borderColor: color.text },
  lineDashed: { borderColor: color.dashedLight, borderStyle: 'dashed' },
  dot: { position: 'absolute', left: 0, top: 15, width: DOT, height: DOT, borderRadius: DOT / 2, backgroundColor: color.text },
  node: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: color.text },
  nodeText: { fontSize: 16, fontWeight: '900', color: color.onPrimary },
});
