import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Animated, Easing, Pressable, StyleSheet, Text, View } from 'react-native';
import { getRoom } from '../api/endpoints';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { getSubmission } from '../rooms/roomStore';
import { color, radius, space } from '../theme';

// 05 분석 상태
// 방과 사람 이름은 서버(GET /rooms/{id})에서 받아요.
// 분석 상태 API는 아직 없어서 예시 상태로 보여 줘요. 개발 중에는 위쪽 상태 표시를 눌러 상태를 바꿔 볼 수 있어요.
// 분석이 실패하면 이 화면에 머물지 않고 바로 07.5 예외 화면으로 가요.
const STATES = ['waiting', 'analyzing', 'ready', 'failed'];
const DOT = 10;

function copyFor(state, friendName, count) {
  switch (state) {
    case 'waiting':
      return { chip: '1 / 2 제출', headline: `${friendName}님이\n사진을 고르고 있어요`, sub: '둘 다 제출하면 바로 분석을 시작하고 알림으로 알려 드려요.' };
    case 'ready':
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
  const [room, setRoom] = useState(null);
  const [mine, setMine] = useState(0);
  const [state, setState] = useState('waiting');
  const [trackWidth, setTrackWidth] = useState(0);

  useFocusEffect(
    useCallback(() => {
      getRoom(roomId).then(setRoom).catch(() => {});
      getSubmission(roomId).then((s) => setMine(s?.photo_ids?.length || 0));
    }, [roomId]),
  );

  const me = room?.members.find((m) => m.is_me);
  const friend = room?.members.find((m) => !m.is_me);
  const myName = me?.nickname || '나';
  const friendName = friend?.nickname || '친구';
  const text = copyFor(state, friendName, 3);
  const friendIn = state !== 'waiting';

  const cycle = () => setState((s) => STATES[(STATES.indexOf(s) + 1) % STATES.length]);

  // 실패하면 바로 07.5 예외 화면으로 가요.
  useEffect(() => {
    if (state === 'failed') navigation.replace('Empty', { roomId, kind: 'failed' });
  }, [state, navigation, roomId]);
  const home = () => navigation.reset({ index: 0, routes: [{ name: 'Home' }] });

  const chip = (
    <Pressable
      accessibilityRole={__DEV__ ? 'button' : 'text'}
      accessibilityHint={__DEV__ ? '개발용: 눌러서 예시 상태 바꾸기' : undefined}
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
        state === 'ready' ? (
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
          {state === 'analyzing' && trackWidth > 0 ? <MovingDot width={trackWidth} /> : null}
          {state === 'ready' ? (
            <View style={[styles.node, styles.nodeOn]}>
              <Text style={[styles.nodeText, styles.nodeTextOn]}>3</Text>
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
  node: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', borderWidth: 1.5, borderColor: color.text },
  nodeOn: { backgroundColor: color.text },
  nodeText: { fontSize: 16, fontWeight: '900', color: color.text },
  nodeTextOn: { color: color.onPrimary },
});
