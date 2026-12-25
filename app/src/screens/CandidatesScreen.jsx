import { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { FormMessage } from '../components/FieldGroup';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import { friendPhoto, confirm, formatWhen, matchLabel, myPhoto, sharedCandidates } from '../rooms/linkingView';
import { nextCandidateIndex } from '../rooms/nextCandidate';
import { useLinking } from '../rooms/useLinking';
import { color, space } from '../theme';

// 06.5 후보 확인
// 후보마다 「맞아요」(same_moment), 「아니에요」(different_moment)를 골라요. 모두 「아니에요」면 방이 no_candidates가 되어 07.5로, 하나라도 맞으면 06.7로 가요.
// 답하면 아직 답하지 않은 다음 후보로 저절로 넘어가요(KAN-144).
// 후보는 1~MAX_CANDIDATES(24)개까지 와요. 위에 「3 / 24」, 달 칩으로 그 달 첫 후보로 건너뛰고, 「‹ 이전」으로 돌아가 답을 바꿀 수 있어요(KAN-56).
const ADVANCE_MS = 350;

export default function CandidatesScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, setData, myName, friendName, reload, message: loadMessage } = useLinking(roomId, { poll: true });
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  // 지금 보는 후보의 달 칩이 화면 밖에 있으면 칩 줄을 그쪽으로 옮겨요.
  const chipsRef = useRef(null);
  const chipX = useRef({});
  const [shownMonth, setShownMonth] = useState(null);
  useEffect(() => {
    const x = chipX.current[shownMonth];
    if (x !== undefined) chipsRef.current?.scrollTo({ x: Math.max(0, x - 24), animated: true });
  }, [shownMonth]);

  const list = sharedCandidates(data);
  if (data?.server && list.length === 0) {
    const empty = data.status === 'no_candidates';
    return (
      <Screen
        onBack={navigation.goBack}
        headerRight={<AlbumOptionsButton roomId={roomId} />}
        title={empty ? '남은 후보가 없어요' : '친구의 공개 승인을 기다려요'}
        description={empty ? undefined : '두 사람 모두 공개한 후보가 생기면 여기서 보여 드려요.'}
        footer={empty ? <Button label="사진 다시 고르기" onPress={() => navigation.replace('Empty', { roomId })} /> : null}
      />
    );
  }
  if (data && list.length === 0) {
    return (
      <Screen
        onBack={navigation.goBack}
        title={'공개한 사진에서\n후보를 찾지 못했어요'}
        description="공개할 사진을 더 골라 보세요."
        footer={<Button label="공개할 사진 다시 고르기" onPress={navigation.goBack} />}
      />
    );
  }
  if (!data) return <Screen onBack={navigation.goBack} title={loadMessage || '후보를 불러오는 중이에요'} />;

  const i = Math.min(index, list.length - 1);
  const cur = list[i];
  const answered = cur.viewer_confirmation;
  const mine = answered === 'pending' ? null : answered;
  const photo = myPhoto(cur);
  const last = i === list.length - 1;
  const allNo = list.every((c) => c.viewer_confirmation === 'different_moment');
  const allAnswered = list.every((c) => c.viewer_confirmation !== 'pending' || (data?.server && c.partner_confirmation === 'different_moment'));

  const decidedByFriend = data.server && cur.partner_confirmation === 'different_moment';
  // 내가 답했거나, 친구가 「아니에요」라 내 답이 필요 없는 후보는 답한 것으로 세요.
  const isDone = (c) => c.viewer_confirmation !== 'pending' || (data.server && c.partner_confirmation === 'different_moment');
  const monthOf = (c) => Number(String(c.event_date).slice(5, 7));
  // 달 칩: 후보 순서(최근 달부터) 그대로 묶어요. 「11월 1/2」는 그 달 후보 2개 중 1개에 답했다는 뜻이에요.
  const months = [];
  list.forEach((c, k) => {
    const m = monthOf(c);
    let g = months.find((x) => x.month === m);
    if (!g) {
      g = { month: m, first: k, total: 0, done: 0 };
      months.push(g);
    }
    g.total += 1;
    if (isDone(c)) g.done += 1;
  });
  const curMonth = monthOf(cur);
  if (curMonth !== shownMonth) setShownMonth(curMonth);
  const left = list.filter((c) => !isDone(c)).length;
  const single = list.length === 1;

  const locked = busy || decidedByFriend || (data.server && cur.candidate_status === 'confirmed');
  const say = async (decision) => {
    setBusy(true);
    setMessage('');
    try {
      const result = await confirm(roomId, cur.candidate_id, decision);
      const fresh = data.server ? await reload() : result;
      if (!data.server) setData(result);
      // 고른 답이 칠해진 걸 잠깐 보여 준 뒤 다음 후보로 넘어가요. 잇따라 눌러도 다음 후보에 답하지 않게 그동안 버튼을 잠가요(KAN-144).
      const next = nextCandidateIndex(sharedCandidates(fresh ?? data), cur.candidate_id, isDone);
      if (next !== null) {
        await new Promise((resolve) => setTimeout(resolve, ADVANCE_MS));
        setIndex(next);
      }
    } catch (error) {
      setMessage(error.message || '답을 저장하지 못했어요.');
    } finally {
      setBusy(false);
    }
  };

  // 내가 고른 답은 후보가 잠겨도(둘 다 답해서 확정) 칠한 채로 둬서, 무엇을 골랐는지 보이게 해요.
  const answerButton = (label, decision) => {
    const chosen = mine === decision;
    return (
      <Button
        label={label}
        variant={chosen ? 'primary' : 'outline'}
        onPress={() => {
          if (!locked && !chosen) say(decision);
        }}
        disabled={locked && !chosen}
        accessibilityLabel={chosen ? `${label}, 내가 고른 답` : label}
        style={styles.half}
      />
    );
  };

  // 마지막 답을 보내면 서버가 상태를 정해요. 확인을 마쳤다는 요청은 따로 없어요.
  const finish = () => {
    if (data.server && data.status === 'recap_ready') navigation.replace('Recap', { roomId });
    else if (data.server ? data.status === 'no_candidates' : allNo) navigation.replace('Empty', { roomId, kind: 'no_candidates' });
    else navigation.navigate('WaitConfirm', { roomId });
  };

  return (
    <Screen
      onBack={navigation.goBack}
      headerRight={
        <>
          <View style={styles.counter} accessibilityLabel={`후보 ${list.length}개 중 ${i + 1}번째`}>
            <Text style={styles.counterText}>{i + 1} / {list.length}</Text>
          </View>
          <AlbumOptionsButton roomId={roomId} />
        </>
      }
      top={
        months.length > 1 ? (
          <ScrollView ref={chipsRef} horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips} style={styles.chipsWrap}>
            {months.map((g) => {
              const on = g.month === curMonth;
              return (
                <Pressable
                  key={g.month}
                  accessibilityRole="button"
                  accessibilityState={{ selected: on }}
                  accessibilityLabel={`${g.month}월 후보 ${g.total}개 중 ${g.done}개 답함`}
                  onPress={() => setIndex(g.first)}
                  onLayout={(e) => {
                    chipX.current[g.month] = e.nativeEvent.layout.x;
                  }}
                  style={[styles.chip, on && styles.chipOn]}
                >
                  <Text style={[styles.chipText, on && styles.chipTextOn]}>{g.month}월 {g.done}/{g.total}</Text>
                </Pressable>
              );
            })}
          </ScrollView>
        ) : null
      }
      eyebrow={[`${curMonth}월`, matchLabel(cur.match)].filter(Boolean).join(', ')}
      title="같은 순간이 맞나요?"
      description={[formatWhen(photo.captured_at), cur.match ? `${cur.match.time_gap_minutes}분 차이` : ''].filter(Boolean).join(', ')}
      footer={
        <>
          <FormMessage>{message || loadMessage}</FormMessage>
          <View style={styles.answerRow}>
            {answerButton('아니에요', 'different_moment')}
            {answerButton('맞아요', 'same_moment')}
          </View>
          {!data.server && mine === 'different_moment' ? (
            <Text style={styles.noHint}>다른 순간이었나요? 그날 사진을 다시 골라 다시 찾을 수 있어요.</Text>
          ) : null}
          {!data.server && mine === 'different_moment' ? (
            <Pressable accessibilityRole="button" onPress={() => navigation.navigate('Select', { roomId })} style={styles.reselect}>
              <Text style={styles.reselectText}>↻ 사진 다시 고르기</Text>
            </Pressable>
          ) : null}
          <View style={styles.navRow}>
            <View style={styles.navSide}>
              {i > 0 ? (
                <Pressable accessibilityRole="button" onPress={() => setIndex(i - 1)} style={styles.navButton}>
                  <Text style={styles.navText}>‹ 이전</Text>
                </Pressable>
              ) : null}
            </View>
            {allAnswered && !last ? (
              <Pressable accessibilityRole="button" onPress={finish} style={styles.navButton}>
                <Text style={styles.navText}>확인 마치기</Text>
              </Pressable>
            ) : <Text style={styles.left}>{left > 0 ? `남은 후보 ${left}개` : '다 답했어요'}</Text>}
            <View style={[styles.navSide, styles.navRight]}>
              {last || single ? (
                <Pressable accessibilityRole="button" disabled={!allAnswered} onPress={finish} style={styles.navButton}>
                  <Text style={[styles.navText, !allAnswered && styles.navOff]}>확인 마치기 →</Text>
                </Pressable>
              ) : (
                <Pressable accessibilityRole="button" disabled={!mine && !decidedByFriend} onPress={() => setIndex(i + 1)} style={styles.navButton}>
                  <Text style={[styles.navText, !mine && !decidedByFriend && styles.navOff]}>다음 →</Text>
                </Pressable>
              )}
            </View>
          </View>
        </>
      }
    >
      <View style={styles.pair}>
        <View style={styles.side}>
          <PhotoBox uri={photo.preview_url} radius={22} style={styles.photo} />
          <View style={styles.who}>
            <Avatar name={myName} size={26} />
            <Text style={styles.whoText}>{myName}의 시선</Text>
          </View>
        </View>
        <View style={styles.side}>
          <PhotoBox uri={friendPhoto(cur)?.preview_url} label={`${friendName}의 사진`} radius={22} style={styles.photo} />
          <View style={styles.who}>
            <Avatar name={friendName} size={26} />
            <Text style={styles.whoText}>{friendName}의 시선</Text>
          </View>
        </View>
      </View>
      <Text style={styles.friend}>{friendName} 응답, {cur.partner_confirmation === 'same_moment' ? '맞아요' : cur.partner_confirmation === 'different_moment' ? '아니에요' : '아직 안 함'}</Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  counter: { minHeight: 30, paddingHorizontal: 12, borderRadius: 15, backgroundColor: color.soft, justifyContent: 'center' },
  counterText: { fontSize: 13, fontWeight: '700', color: color.text },
  chipsWrap: { flexGrow: 0, marginHorizontal: -space.lg, marginBottom: 12 },
  chips: { gap: 8, paddingHorizontal: space.lg },
  chip: { minHeight: 34, paddingHorizontal: 14, borderRadius: 17, backgroundColor: color.soft, justifyContent: 'center' },
  chipOn: { backgroundColor: color.text },
  chipText: { fontSize: 14, fontWeight: '700', color: color.text },
  chipTextOn: { color: color.onPrimary },
  pair: { flexDirection: 'row', gap: 8, marginTop: space.lg },
  side: { flex: 1, gap: 10 },
  photo: { height: 270 },
  who: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  whoText: { fontSize: 14, fontWeight: '700', color: color.text },
  friend: { marginTop: 14, fontSize: 13, color: color.muted },
  answerRow: { flexDirection: 'row', gap: 10 },
  half: { flex: 1 },
  noHint: { fontSize: 13, lineHeight: 19, color: color.muted, textAlign: 'center' },
  reselect: { alignSelf: 'center', paddingVertical: 6 },
  reselectText: { fontSize: 14, fontWeight: '700', color: color.text },
  navRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  navSide: { flex: 1 },
  navRight: { alignItems: 'flex-end' },
  left: { fontSize: 13, color: color.muted },
  navButton: { paddingVertical: 12 },
  navText: { fontSize: 15, fontWeight: '700', color: color.text },
  navOff: { color: color.muted },
});
