import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Animated, Easing, Pressable, StyleSheet, Text, View } from 'react-native';
import { getRoom } from '../api/endpoints';
import { getAnalysisJob, getCandidates } from '../api/linking';
import { FormMessage } from '../components/FieldGroup';
import { DEMO_MODE } from '../config';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Screen from '../components/Screen';
import { candidateItems, forceStatus, roomState } from '../rooms/linkingMock';
import { nudgeFriend } from '../rooms/nudgeFriend';
import { useLinking } from '../rooms/useLinking';
import { color } from '../theme';

// 05 분석 상태
// 분석이 실패하거나 후보가 없으면 바로 07.5 예외 화면으로 가요.
const DOT = 10;
const POLL_MS = 3000;
const DEV_ORDER = ['awaiting_submission', 'analyzing', 'reviewing', 'analysis_failed'];

function copyFor(stage, friendName, count, job) {
  switch (stage) {
    case 'awaiting_submission':
      return { chip: '1 / 2 제출', headline: `${friendName}님이\n사진을 고르고 있어요`, sub: '둘 다 제출하면 바로 분석을 시작해요.' };
    case 'reviewing':
    case 'recap_ready':
      return { chip: '준비 완료', headline: count == null ? '같이 보낸 순간을 찾았어요' : `같이 보낸 순간\n${count}개를 찾았어요`, sub: '친구에게 보여 줄 사진을 고르면 바로 볼 수 있어요.' };
    default:
      if (!stage) return { chip: '확인 중', headline: '분석 상태를 확인하고 있어요' };
      if (job?.status === 'queued') return { chip: '분석 대기', headline: '분석 순서를 기다리고 있어요' };
      return { chip: '분석 중', headline: '같이 보낸 순간을\n찾고 있어요', sub: job?.progress ? `${job.progress.done}/${job.progress.total} 처리했어요.` : '촬영 시각과 사진 속 장소를 맞춰 보는 중이에요.' };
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

export default function StatusScreen(props) {
  return DEMO_MODE ? <DemoStatusScreen {...props} /> : <ServerStatusScreen {...props} />;
}

function ServerStatusScreen({ navigation, route }) {
  const { roomId, count } = route.params;
  const [snapshot, setSnapshot] = useState(null);
  const [message, setMessage] = useState('');
  const found = useRef(null);

  useFocusEffect(useCallback(() => {
    const controller = new AbortController();
    let timer;
    const refresh = async () => {
      try {
        const room = await getRoom(roomId, { signal: controller.signal });
        if (controller.signal.aborted) return;
        const knownCount = () => (found.current?.round === room.round ? found.current.count : undefined);
        setSnapshot({ room, job: null, found: knownCount() });
        // 분석이 끝났으면 찾은 순간 수를 한 번 불러와 「같이 보낸 순간 N개」와 가운데 숫자로 보여 줘요(KAN-129).
        if ((room.status === 'reviewing' || room.status === 'recap_ready') && found.current?.round !== room.round) {
          // 개수를 못 읽어도 숫자 없는 문장으로 보여 주면 돼서 오류를 띄우지 않아요.
          const list = await getCandidates(roomId, { signal: controller.signal }).catch(() => null);
          if (controller.signal.aborted) return;
          if (list?.round === room.round) found.current = { round: room.round, count: list.items.length };
          setSnapshot({ room, job: null, found: knownCount() });
        }
        if (room.status === 'analyzing' && room.job_id) {
          const job = await getAnalysisJob(room.job_id, { signal: controller.signal });
          if (controller.signal.aborted) return;
          setSnapshot({ room, job });
        }
        setMessage('');
      } catch (error) {
        if (controller.signal.aborted) return;
        setMessage(error.message || '분석 상태를 불러오지 못했어요.');
        if (error.status === 403 || error.status === 404) return;
      }
      timer = setTimeout(refresh, POLL_MS);
    };
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [roomId]));

  const room = snapshot?.room;
  const me = room?.members.find((member) => member.is_me);
  const friend = room?.members.find((member) => !member.is_me);
  return (
    <StatusView
      navigation={navigation}
      roomId={roomId}
      stage={room?.status}
      mySubmission={me?.submission_status}
      friendSubmission={friend?.submission_status}
      myName={me?.nickname || '나'}
      friendName={friend?.nickname || '친구'}
      mine={count}
      count={snapshot?.found}
      job={snapshot?.job}
      loaded={Boolean(room)}
      message={message}
    />
  );
}

function DemoStatusScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, setData, now, loaded, myName, friendName } = useLinking(roomId, { tickMs: 1000 });
  const { status: stage, viewer_submission: mySubmission, partner_submission: friendSubmission } = roomState(data, now);
  const cycle = async () => {
    const next = DEV_ORDER[(DEV_ORDER.indexOf(stage) + 1) % DEV_ORDER.length];
    setData(await forceStatus(roomId, next));
  };
  return (
    <StatusView
      navigation={navigation}
      roomId={roomId}
      stage={stage}
      mySubmission={mySubmission}
      friendSubmission={friendSubmission}
      myName={myName}
      friendName={friendName}
      mine={data?.photos?.length || 0}
      count={candidateItems(data, now).length}
      loaded={loaded}
      cycle={__DEV__ ? cycle : undefined}
    />
  );
}

function StatusView({ navigation, roomId, stage, mySubmission, friendSubmission, myName, friendName, mine, count, loaded, job, message, cycle }) {
  const [trackWidth, setTrackWidth] = useState(0);
  const ready = stage === 'reviewing' || stage === 'recap_ready';
  const text = copyFor(stage, friendName, count, job);
  const friendIn = friendSubmission === 'submitted';

  // 실패하거나 후보가 없으면 07.5로, 아직 사진을 안 냈으면 04로 가요.
  useEffect(() => {
    if (!loaded) return;
    if (stage === 'analysis_failed') navigation.replace('Empty', { roomId, kind: 'analysis_failed' });
    else if (stage === 'no_candidates') navigation.replace('Empty', { roomId, kind: 'no_candidates' });
    else if (mySubmission === 'pending') navigation.replace('Select', { roomId });
  }, [loaded, stage, mySubmission, navigation, roomId]);

  const home = () => navigation.reset({ index: 0, routes: [{ name: 'Home' }] });

  const chip = (
    <Pressable
      accessibilityRole={cycle ? 'button' : 'text'}
      accessibilityHint={cycle ? '개발용: 눌러서 분석 단계 바꾸기' : undefined}
      onPress={cycle}
      style={styles.chip}
    >
      <Text style={styles.chipText}>{text.chip}</Text>
    </Pressable>
  );

  return (
    <Screen
      onBack={home}
      headerRight={<>{chip}{loaded ? <AlbumOptionsButton roomId={roomId} canManage={false} /> : null}</>}
      eyebrow={`${myName} & ${friendName}`}
      title={text.headline}
      description={text.sub}
      scroll={false}
      footer={
        ready ? (
          <Button
            label={stage === 'recap_ready' && !DEMO_MODE ? '회고 카드 보기' : '공개할 사진 고르기'}
            onPress={() => navigation.navigate(stage === 'recap_ready' && !DEMO_MODE ? 'Recap' : 'Approve', { roomId })}
          />
        ) : loaded ? (
          <>
            {/* 친구가 아직 사진을 안 골랐으면 한 번 더 부를 수 있어요(1.1). */}
            {stage === 'awaiting_submission' && !friendIn ? (
              <Button label="친구에게 다시 알리기" variant="outline" onPress={() => nudgeFriend('submit', myName)} />
            ) : null}
            <Button label="기다리는 동안 이어북 만들기" variant="secondary" onPress={() =>
              navigation.navigate('Yearbook', { roomId, personalFirst: true, returnTo: 'Status' })} />
          </>
        ) : null
      }
    >
      <FormMessage>{message}</FormMessage>
      <View style={styles.above} />
      <View style={styles.card}>
        <View style={styles.person}>
          <Avatar name={myName} size={88} />
          <View style={styles.label}>
            <Text style={styles.name}>{myName}</Text>
            <Text style={styles.note}>{mine != null ? `${mine}장` : mySubmission === 'submitted' ? '제출 완료' : ''}</Text>
          </View>
        </View>
        <View style={styles.track} onLayout={(e) => setTrackWidth(e.nativeEvent.layout.width)}>
          <View style={[styles.line, friendIn ? styles.lineSolid : styles.lineDashed]} />
          {stage === 'analyzing' && trackWidth > 0 ? <MovingDot width={trackWidth} /> : null}
          {ready && count != null ? (
            <View style={styles.node}>
              <Text style={styles.nodeText}>{count}</Text>
            </View>
          ) : null}
        </View>
        <View style={styles.person}>
          {friendIn ? <Avatar name={friendName} size={88} /> : <Avatar dashed size={88} label={friendName.slice(0, 1)} />}
          <View style={styles.label}>
            <Text style={styles.name}>{friendName}</Text>
            <Text style={styles.note}>{friendIn ? '제출 완료' : '고르는 중'}</Text>
          </View>
        </View>
      </View>
      <View style={styles.below} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  chip: { paddingHorizontal: 14, height: 32, borderRadius: 16, justifyContent: 'center' },
  chipText: { fontSize: 13, fontWeight: '700', color: color.text },
  // 위아래 빈자리를 1 : 2.2로 나눠 두 사람을 가운데보다 조금 위에 둬요.
  above: { flex: 1 },
  below: { flex: 2.2 },
  card: { flexDirection: 'row', alignItems: 'center', paddingTop: 36, paddingBottom: 28, paddingHorizontal: 20 },
  person: { alignItems: 'center', gap: 10 },
  label: { alignItems: 'center' },
  name: { fontSize: 15, fontWeight: '700', color: color.text },
  note: { fontSize: 12, color: color.muted },
  track: { flex: 1, height: 60, marginHorizontal: 6, marginBottom: 44, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  line: { position: 'absolute', left: 0, right: 0, top: 29, borderTopWidth: 1.5 },
  lineSolid: { borderColor: color.text },
  lineDashed: { borderColor: color.dashedLight, borderStyle: 'dashed' },
  dot: { position: 'absolute', left: 0, top: 25, width: DOT, height: DOT, borderRadius: DOT / 2, backgroundColor: color.text },
  node: { width: 60, height: 60, borderRadius: 30, alignItems: 'center', justifyContent: 'center', backgroundColor: color.text },
  nodeText: { fontSize: 24, fontWeight: '900', color: color.onPrimary },
});
