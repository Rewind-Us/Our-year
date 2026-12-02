import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import { answer, finishConfirm, formatWhen, rejectAll, visibleCandidates } from '../rooms/linkingMock';
import { useLinking } from '../rooms/useLinking';
import { color, space } from '../theme';

// 06.5 후보 확인
// 후보마다 「맞아요」, 「아니에요」를 골라요. 모두 「아니에요」면 07.5(후보 없음), 하나라도 맞으면 06.7로 가요.
// 친구 사진은 서버 API가 없어서 자리표시예요.
export default function CandidatesScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, setData, myName, friendName } = useLinking(roomId);
  const [index, setIndex] = useState(0);

  const list = visibleCandidates(data);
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
  if (!data) return <Screen onBack={navigation.goBack} />;

  const i = Math.min(index, list.length - 1);
  const cur = list[i];
  const mine = data.answers[cur.id];
  const last = i === list.length - 1;
  const allNo = list.every((c) => data.answers[c.id] === 'no');
  const allAnswered = list.every((c) => data.answers[c.id]);

  const say = async (value) => setData(await answer(roomId, cur.id, value));

  const finish = async () => {
    if (allNo) {
      await rejectAll(roomId);
      navigation.replace('Empty', { roomId, kind: 'none' });
      return;
    }
    setData(await finishConfirm(roomId));
    navigation.navigate('WaitConfirm', { roomId });
  };

  return (
    <Screen
      onBack={navigation.goBack}
      headerRight={
        <View style={styles.dots}>
          {list.map((c, k) => (
            <View key={c.id} style={[styles.dot, k === i && styles.dotOn]} />
          ))}
        </View>
      }
      eyebrow={`${cur.kind} · ${i + 1} / ${list.length}`}
      title="같은 순간이 맞나요?"
      description={`${formatWhen(cur.time)} · ${cur.gap_min}분 차이`}
      footer={
        <>
          <View style={styles.answerRow}>
            <Button label="아니에요" variant={mine === 'no' ? 'primary' : 'outline'} onPress={() => say('no')} style={styles.half} />
            <Button label="맞아요" variant={mine === 'yes' ? 'primary' : 'outline'} onPress={() => say('yes')} style={styles.half} />
          </View>
          {mine === 'no' ? (
            <Text style={styles.noHint}>다른 순간이었나요? 그날 사진을 다시 골라 다시 찾을 수 있어요.</Text>
          ) : null}
          <View style={styles.navRow}>
            {mine === 'no' ? (
              <Pressable accessibilityRole="button" onPress={() => navigation.navigate('Select', { roomId })} style={styles.navButton}>
                <Text style={styles.navText}>↻ 사진 다시 고르기</Text>
              </Pressable>
            ) : (
              <View />
            )}
            {last ? (
              <Pressable accessibilityRole="button" disabled={!allAnswered} onPress={finish} style={styles.navButton}>
                <Text style={[styles.navText, !allAnswered && styles.navOff]}>확인 마치기 →</Text>
              </Pressable>
            ) : (
              <Pressable accessibilityRole="button" disabled={!mine} onPress={() => setIndex(i + 1)} style={styles.navButton}>
                <Text style={[styles.navText, !mine && styles.navOff]}>다음 후보 →</Text>
              </Pressable>
            )}
          </View>
        </>
      }
    >
      <View style={styles.pair}>
        <View style={styles.side}>
          <PhotoBox uri={cur.uri} radius={22} style={styles.photo} />
          <View style={styles.who}>
            <Avatar name={myName} size={26} />
            <Text style={styles.whoText}>{myName}의 시선</Text>
          </View>
        </View>
        <View style={styles.side}>
          <PhotoBox label={`${friendName}의 사진`} radius={22} style={styles.photo} />
          <View style={styles.who}>
            <Avatar name={friendName} size={26} />
            <Text style={styles.whoText}>{friendName}의 시선</Text>
          </View>
        </View>
      </View>
      <Text style={styles.friend}>{friendName} 응답 · 아직 안 함</Text>
    </Screen>
  );
}

const styles = StyleSheet.create({
  dots: { flexDirection: 'row', gap: 6 },
  dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: '#D1D1D1' },
  dotOn: { width: 24, backgroundColor: color.text },
  pair: { flexDirection: 'row', gap: 8, marginTop: space.lg },
  side: { flex: 1, gap: 10 },
  photo: { height: 270 },
  who: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  whoText: { fontSize: 14, fontWeight: '700', color: color.text },
  friend: { marginTop: 14, fontSize: 13, color: color.muted },
  answerRow: { flexDirection: 'row', gap: 10 },
  half: { flex: 1 },
  noHint: { fontSize: 13, lineHeight: 19, color: color.muted, textAlign: 'center' },
  navRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  navButton: { paddingVertical: 12 },
  navText: { fontSize: 15, fontWeight: '700', color: color.text },
  navOff: { color: color.muted },
});
