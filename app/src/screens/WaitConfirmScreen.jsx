import { StyleSheet, Text, View } from 'react-native';
import { useEffect } from 'react';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Button from '../components/Button';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import SketchCard, { SketchLine } from '../components/SketchCard';
import { friendPhoto, formatWhen, myPhoto, partnerConfirmDone, recapItems, sharedCandidates } from '../rooms/linkingView';
import { nudgeFriend } from '../rooms/nudgeFriend';
import { useLinking } from '../rooms/useLinking';
import { color } from '../theme';
import { CARD_WIDTH } from '../photos/sizedSource';

// 06.7 친구 확인 대기
// 내가 「맞아요」한 순간마다 친구 응답을 보여 줘요. 친구 응답은 예시로 3초마다 하나씩 들어와요.
const LABEL = { same_moment: '맞아요', different_moment: '아니에요' };

export default function WaitConfirmScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, now, friendName, myName } = useLinking(roomId, { tickMs: 1000, poll: true });

  const stage = data?.status;
  useEffect(() => {
    if (stage === 'no_candidates') navigation.replace('Empty', { roomId });
  }, [navigation, roomId, stage]);

  const rows = sharedCandidates(data, now).filter((c) => c.viewer_confirmation === 'same_moment');
  const done = data ? partnerConfirmDone(data, now) : false;
  const count = data ? recapItems(data, now).length : 0;

  return (
    <Screen
      onBack={navigation.goBack}
      headerRight={<AlbumOptionsButton roomId={roomId} />}
      eyebrow={done ? '둘 다 확인했어요' : '내 확인은 끝났어요'}
      title={done ? `같이 보낸 순간\n${count}개가 남았어요` : `${friendName}님이\n확인하고 있어요`}
      description="둘 다 “맞아요”를 누른 순간만 회고에 담겨요."
      footer={done ? <Button label="회고 카드 보기" onPress={() => navigation.navigate('Recap', { roomId })} /> : data ? (
        <>
          {/* 기다리는 동안 할 일이에요(1.1). 친구를 한 번 더 부르거나 내 이어북을 만들어요. */}
          <Button label="친구에게 다시 알리기" variant="outline" onPress={() => nudgeFriend('confirm', myName)} />
          <Button label="기다리는 동안 이어북 만들기" variant="secondary" onPress={() =>
            navigation.navigate('Yearbook', { roomId, personalFirst: true, returnTo: 'WaitConfirm' })} />
        </>
      ) : null}
    >
      <View style={styles.above} />
      <SketchCard style={styles.list}>
        {rows.map((c, i) => {
          const fr = c.partner_confirmation === 'pending' ? null : c.partner_confirmation;
          return (
            <View key={c.candidate_id} style={styles.row}>
              {i < rows.length - 1 ? <SketchLine /> : null}
              <View style={styles.thumbs}>
                <PhotoBox uri={myPhoto(c).preview_url} width={CARD_WIDTH} radius={0} style={[styles.thumb, styles.thumbLeft]} />
                <PhotoBox uri={friendPhoto(c)?.preview_url} width={CARD_WIDTH} radius={0} style={[styles.thumb, styles.thumbRight]} />
              </View>
              <View style={styles.info}>
                <Text style={styles.when}>{formatWhen(myPhoto(c).captured_at)}</Text>
                <View style={styles.chips}>
                  <View style={[styles.chip, styles.chipOn]}>
                    <SketchBorder corner={13} />
                    <Text style={[styles.chipText, styles.chipTextOn]}>나, 맞아요</Text>
                  </View>
                  <View style={[styles.chip, fr ? styles.chipOn : styles.chipWait]}>
                    {fr ? <SketchBorder corner={13} /> : null}
                    <Text style={[styles.chipText, fr ? styles.chipTextOn : styles.chipTextWait]}>
                      {friendName}, {fr ? LABEL[fr] : '확인 중'}
                    </Text>
                  </View>
                </View>
              </View>
            </View>
          );
        })}
      </SketchCard>
      <View style={styles.below} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  above: { flexGrow: 1, minHeight: 22 },
  below: { flexGrow: 2.2 },
  list: { paddingHorizontal: 18, paddingVertical: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 14 },
  thumbs: { flexDirection: 'row', gap: 3 },
  thumb: { width: 40, height: 52 },
  thumbLeft: { borderTopLeftRadius: 10, borderBottomLeftRadius: 10, borderTopRightRadius: 4, borderBottomRightRadius: 4 },
  thumbRight: { borderTopRightRadius: 10, borderBottomRightRadius: 10, borderTopLeftRadius: 4, borderBottomLeftRadius: 4 },
  info: { flex: 1, gap: 8 },
  when: { fontSize: 15, fontWeight: '700', color: color.text },
  chips: { flexDirection: 'row', gap: 6 },
  chip: { height: 26, paddingHorizontal: 10, borderRadius: 13, justifyContent: 'center' },
  chipOn: { backgroundColor: color.text },
  chipWait: { borderWidth: 1.5, borderColor: color.dashed, borderStyle: 'dashed' },
  chipText: { fontSize: 12, fontWeight: '700' },
  chipTextOn: { color: color.onPrimary },
  chipTextWait: { color: color.muted },
});
