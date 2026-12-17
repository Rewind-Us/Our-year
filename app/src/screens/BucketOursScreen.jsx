import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Check from '../components/Check';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import SketchCard, { SketchLine } from '../components/SketchCard';
import Svg, { Circle, Path } from 'react-native-svg';
import { useAuth } from '../auth/AuthProvider';
import { answerProposal, getSharedBucket, markSharedDone } from '../api/bucket';
import { FormMessage } from '../components/FieldGroup';
import { DEMO_MODE } from '../config';
import { sharedItemMeta } from '../shots/bucketView';
import { fill, getBucket, oursFor, subject, updateOurs } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color } from '../theme';

// 12.7 우리 버킷리스트 (둘이 확정)
// 친구와 같이 하기로 한 것을 체크하고, 친구가 제안한 걸 받거나 미뤄요. 보내 놓고 답을 기다리는 것도 보여 줘요.
// 예시 모드는 shots/shotsMock.js, 실제 모드는 GET /bucket/shared/{friend_id}를 써요(KAN-53).
export default function BucketOursScreen(props) {
  return DEMO_MODE ? <DemoOurs {...props} /> : <RealOurs {...props} />;
}

function RealOurs({ navigation, route }) {
  const { me } = useAuth();
  const myName = me?.nickname || '나';
  const friendId = route.params?.friendId;
  const friendName = route.params?.friend || '친구';
  const load = useCallback((options) => getSharedBucket(friendId, options), [friendId]);
  const { data, error, reload, applyUpdate } = useShotQuery(load, false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const run = async (action) => {
    if (busy) return;
    setBusy(true);
    setMessage('');
    try {
      await action();
    } catch (err) {
      setMessage(err.message || '다시 시도해 주세요.');
    } finally {
      setBusy(false);
    }
  };
  const toggle = (item) => run(async () => {
    const updated = await markSharedDone(friendId, item.id, !item.done);
    applyUpdate((old) => ({ ...old, items: old.items.map((x) => (x.shared_item_id === updated.shared_item_id ? updated : x)) }));
  });
  const answer = (proposalId, response) => run(async () => {
    await answerProposal(proposalId, response === 'accepted' ? 'accept' : 'later');
    await reload();
  });

  if (!data) {
    return (
      <Screen onBack={navigation.goBack} eyebrow={`${myName} & ${friendName}`} title="우리 버킷리스트">
        <FormMessage>{error?.message}</FormMessage>
        {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : <Text style={styles.empty}>불러오는 중이에요.</Text>}
      </Screen>
    );
  }
  const items = data.items.map((it) => ({ id: it.shared_item_id, title: it.title, done: it.done_by_me, meta: sharedItemMeta(it, friendName) }));
  // 받아 줄지 정하지 않은 제안(나중에 포함)은 하나씩 보여 줘요. 제안 하나에 항목이 여럿이면 쉼표로 이어요.
  const proposals = data.incoming.map((p) => ({ id: p.proposal_id, title: p.titles.join(', '), message: p.message }));
  const waiting = data.waiting.flatMap((p) => p.titles);
  return (
    <OursView
      navigation={navigation}
      myName={myName}
      friendName={friendName}
      items={items}
      proposals={proposals}
      waiting={waiting}
      onToggle={toggle}
      onAnswer={answer}
      busy={busy}
      message={message || error?.message}
      inviteParams={{ friend: friendName, friendId }}
    />
  );
}

// 친구 쪽 내용(같이 하기로 한 것, 제안)은 예시예요(shots/shotsMock.js).
function DemoOurs({ navigation, route }) {
  const { me } = useAuth();
  const myName = me?.nickname || '나';
  const [state, setState] = useState(null);

  useFocusEffect(
    useCallback(() => {
      getBucket().then(setState);
    }, []),
  );

  if (!state) return <Screen onBack={navigation.goBack} />;
  const name = route.params?.friend;
  const { friend, items, proposal, waiting, doneTitles } = oursFor(state, name);

  const toggle = async (item) => {
    const done = doneTitles.includes(item.title) ? doneTitles.filter((t) => t !== item.title) : [...doneTitles, item.title];
    setState(await updateOurs(friend.name, { done }));
  };
  const answer = async (_id, value) => setState(await updateOurs(friend.name, { proposal: value }));
  return (
    <OursView
      navigation={navigation}
      myName={myName}
      friendName={friend.name}
      items={items.map((it) => ({ id: it.title, title: it.title, done: it.done, meta: fill(it.meta, myName) }))}
      proposals={proposal ? [{ id: 'demo', title: proposal.title }] : []}
      waiting={waiting}
      onToggle={toggle}
      onAnswer={answer}
      inviteParams={{ friend: friend.name }}
    />
  );
}

function OursView({ navigation, myName, friendName, items, proposals, waiting, onToggle, onAnswer, busy = false, message, inviteParams }) {
  const friend = { name: friendName };
  const doneCount = items.filter((i) => i.done).length;

  return (
    <Screen
      onBack={navigation.goBack}
      headerRight={
        <View style={styles.pair} accessibilityLabel={`${myName}, ${friend.name}`}>
          <View style={styles.pairFirst}><Avatar name={myName} size={32} /></View>
          <Avatar name={friend.name} size={32} />
        </View>
      }
      eyebrow={`${myName} & ${friend.name}`}
      title="우리 버킷리스트"
    >
      <View style={styles.sectionRow}>
        <Text style={styles.section}>같이 할 것</Text>
        <Text style={styles.count}>{doneCount} / {items.length} 했어요</Text>
      </View>
      {items.length ? (
        <SketchCard style={styles.box}>
          {items.map((it, i) => (
            <Pressable
              key={it.id}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: it.done, disabled: busy }}
              disabled={busy}
              onPress={() => onToggle(it)}
              style={styles.item}
            >
              {i < items.length - 1 ? <SketchLine /> : null}
              <Check on={it.done} size={26} />
              <View style={styles.itemText}>
                <Text style={[styles.itemTitle, it.done && styles.struck]}>{it.title}</Text>
                <Text style={styles.itemMeta}>{it.meta}</Text>
              </View>
            </Pressable>
          ))}
        </SketchCard>
      ) : (
        <Text style={styles.empty}>아직 같이 하기로 한 게 없어요.</Text>
      )}

      {proposals.map((proposal) => (
        <View key={proposal.id} style={styles.proposal}>
          <SketchBorder corner={28} />
          <View style={styles.proposalHead}>
            <Avatar name={friend.name} size={28} />
            <Text style={styles.proposalWho}>{subject(friend.name)} 하나 더 제안했어요</Text>
          </View>
          <Text style={styles.proposalTitle}>{proposal.title}</Text>
          {proposal.message ? <Text style={styles.itemMeta}>{proposal.message}</Text> : null}
          <View style={styles.row}>
            <Button label="다음에" variant="outline" onPress={() => onAnswer(proposal.id, 'skipped')} disabled={busy} style={styles.half} />
            <Button label="좋아요" onPress={() => onAnswer(proposal.id, 'accepted')} disabled={busy} style={styles.half} />
          </View>
        </View>
      ))}
      <FormMessage>{message}</FormMessage>

      {waiting.map((t, i) => (
        <View key={`${t}-${i}`} style={styles.waiting}>
          <SketchBorder corner={22} />
          <Svg width={20} height={20} viewBox="0 0 24 24" fill="none" stroke={color.muted} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
            <Circle cx={12} cy={12} r={9} />
            <Path d="M12 7v5l3 2" />
          </Svg>
          <View style={styles.itemText}>
            <Text style={styles.waitTitle}>{t}</Text>
            <Text style={styles.itemMeta}>내가 제안했어요, {friend.name}의 답을 기다리는 중</Text>
          </View>
        </View>
      ))}
      <Button label="내 버킷리스트 제안하기" variant="outline" onPress={() => navigation.navigate('BucketInvite', inviteParams)} style={styles.propose} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  pair: { flexDirection: 'row' },
  pairFirst: { marginRight: -8, zIndex: 1 },
  sectionRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginTop: 22, marginBottom: 10 },
  section: { fontSize: 18, fontWeight: '800', color: color.text },
  count: { fontSize: 13, color: color.muted },
  box: { paddingHorizontal: 18, paddingVertical: 4 },
  item: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 15 },
  itemText: { flex: 1, gap: 2 },
  itemTitle: { fontSize: 16, fontWeight: '700', color: color.text },
  struck: { textDecorationLine: 'line-through' },
  itemMeta: { fontSize: 12, color: color.muted },
  empty: { fontSize: 14, color: color.muted },
  proposal: { marginTop: 12, paddingVertical: 18, paddingHorizontal: 20, borderRadius: 28, backgroundColor: color.soft, gap: 6 },
  proposalHead: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 4 },
  proposalWho: { fontSize: 14, fontWeight: '700', color: color.text },
  proposalTitle: { fontSize: 18, fontWeight: '800', color: color.text },
  row: { flexDirection: 'row', gap: 10, marginTop: 10 },
  half: { flex: 1, minHeight: 48 },
  waiting: { marginTop: 12, flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, paddingHorizontal: 18, borderRadius: 22, backgroundColor: color.soft },
  propose: { marginTop: 16, minHeight: 54 },
  waitTitle: { fontSize: 15, fontWeight: '700', color: color.text },
});
