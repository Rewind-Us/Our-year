import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { FormMessage } from '../components/FieldGroup';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import { friendPhoto, confirm, formatWhen, matchLabel, myPhoto, sharedCandidates } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color, space } from '../theme';

// 06.5 후보 확인
// 후보마다 「맞아요」(same_moment), 「아니에요」(different_moment)를 골라요. 모두 「아니에요」면 방이 no_candidates가 되어 07.5로, 하나라도 맞으면 06.7로 가요.
export default function CandidatesScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, setData, myName, friendName, reload, message: loadMessage } = useLinking(roomId, { poll: true });
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const list = sharedCandidates(data);
  if (data?.server && list.length === 0) {
    const empty = data.status === 'no_candidates';
    return (
      <Screen
        onBack={navigation.goBack}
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
  const locked = busy || decidedByFriend || (data.server && cur.candidate_status === 'confirmed');
  const say = async (decision) => {
    setBusy(true);
    setMessage('');
    try {
      const result = await confirm(roomId, cur.candidate_id, decision);
      if (data.server) await reload();
      else setData(result);
    } catch (error) {
      setMessage(error.message || '답을 저장하지 못했어요.');
    } finally {
      setBusy(false);
    }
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
        <View style={styles.dots}>
          {list.map((c, k) => (
            <View key={c.candidate_id} style={[styles.dot, k === i && styles.dotOn]} />
          ))}
        </View>
      }
      eyebrow={[matchLabel(cur.match), `${i + 1} / ${list.length}`].filter(Boolean).join(', ')}
      title="같은 순간이 맞나요?"
      description={[formatWhen(photo.captured_at), cur.match ? `${cur.match.time_gap_minutes}분 차이` : ''].filter(Boolean).join(', ')}
      footer={
        <>
          <FormMessage>{message || loadMessage}</FormMessage>
          <View style={styles.answerRow}>
            <Button label="아니에요" variant={mine === 'different_moment' ? 'primary' : 'outline'} onPress={() => say('different_moment')} disabled={locked} style={styles.half} />
            <Button label="맞아요" variant={mine === 'same_moment' ? 'primary' : 'outline'} onPress={() => say('same_moment')} disabled={locked} style={styles.half} />
          </View>
          {!data.server && mine === 'different_moment' ? (
            <Text style={styles.noHint}>다른 순간이었나요? 그날 사진을 다시 골라 다시 찾을 수 있어요.</Text>
          ) : null}
          <View style={styles.navRow}>
            {!data.server && mine === 'different_moment' ? (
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
              <Pressable accessibilityRole="button" disabled={!mine && !decidedByFriend} onPress={() => setIndex(i + 1)} style={styles.navButton}>
                <Text style={[styles.navText, !mine && !decidedByFriend && styles.navOff]}>다음 후보 →</Text>
              </Pressable>
            )}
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
