import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Check from '../components/Check';
import Screen from '../components/Screen';
import { useAuth } from '../auth/AuthProvider';
import { fill, getBucket, oursFor, subject, updateOurs } from '../shots/shotsMock';
import { color, radius } from '../theme';

// 12.7 우리 버킷리스트 (둘이 확정)
// 친구와 같이 하기로 한 것을 체크하고, 친구가 제안한 걸 받거나 미뤄요. 보내 놓고 답을 기다리는 것도 보여 줘요.
// 친구 쪽 내용(같이 하기로 한 것, 제안)은 예시예요(shots/shotsMock.js).
export default function BucketOursScreen({ navigation, route }) {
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
  const doneCount = items.filter((i) => i.done).length;

  const toggle = async (title) => {
    const done = doneTitles.includes(title) ? doneTitles.filter((t) => t !== title) : [...doneTitles, title];
    setState(await updateOurs(friend.name, { done }));
  };
  const answer = async (value) => setState(await updateOurs(friend.name, { proposal: value }));

  return (
    <Screen
      onBack={navigation.goBack}
      headerRight={
        <View style={styles.pair} accessibilityLabel={`${myName}, ${friend.name}`}>
          <View style={styles.pairFirst}><Avatar name={myName} size={32} /></View>
          <Avatar name={friend.name} size={32} />
        </View>
      }
      eyebrow={`${myName} & ${subject(friend.name)} 같이 골랐어요`}
      title="우리 버킷리스트"
      footer={<Button label="더 같이 하자고 보내기" variant="outline" onPress={() => navigation.navigate('BucketInvite', { friend: friend.name })} />}
    >
      <View style={styles.sectionRow}>
        <Text style={styles.section}>같이 하기로 했어요</Text>
        <Text style={styles.count}>{doneCount} / {items.length} 했어요</Text>
      </View>
      {items.length ? (
        <View style={styles.box}>
          {items.map((it, i) => (
            <Pressable
              key={it.title}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: it.done }}
              onPress={() => toggle(it.title)}
              style={[styles.item, i < items.length - 1 && styles.line]}
            >
              <Check on={it.done} size={26} />
              <View style={styles.itemText}>
                <Text style={[styles.itemTitle, it.done && styles.struck]}>{it.title}</Text>
                <Text style={styles.itemMeta}>{fill(it.meta, myName)}</Text>
              </View>
            </Pressable>
          ))}
        </View>
      ) : (
        <Text style={styles.empty}>아직 같이 하기로 한 게 없어요.</Text>
      )}

      {proposal ? (
        <View style={styles.proposal}>
          <View style={styles.proposalHead}>
            <Avatar name={friend.name} size={28} />
            <Text style={styles.proposalWho}>{subject(friend.name)} 하나 더 제안했어요</Text>
          </View>
          <Text style={styles.proposalTitle}>{proposal.title}</Text>
          {proposal.message ? <Text style={styles.proposalWhy}>“{proposal.message}”</Text> : null}
          <View style={styles.row}>
            <Button label="다음에" variant="outline" onPress={() => answer('skipped')} style={styles.half} />
            <Button label="좋아요" onPress={() => answer('accepted')} style={styles.half} />
          </View>
        </View>
      ) : null}

      {waiting.map((t) => (
        <View key={t} style={styles.waiting}>
          <Text style={styles.waitIcon}>◷</Text>
          <View style={styles.itemText}>
            <Text style={styles.waitTitle}>{t}</Text>
            <Text style={styles.itemMeta}>{friend.name}의 답을 기다리고 있어요</Text>
          </View>
        </View>
      ))}
    </Screen>
  );
}

const styles = StyleSheet.create({
  pair: { flexDirection: 'row' },
  pairFirst: { marginRight: -8, zIndex: 1 },
  sectionRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginTop: 22, marginBottom: 10 },
  section: { fontSize: 18, fontWeight: '800', color: color.text },
  count: { fontSize: 13, color: color.muted },
  box: { paddingHorizontal: 18, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text },
  item: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 15 },
  line: { borderBottomWidth: 1, borderBottomColor: color.line },
  itemText: { flex: 1, gap: 2 },
  itemTitle: { fontSize: 16, fontWeight: '700', color: color.text },
  struck: { textDecorationLine: 'line-through' },
  itemMeta: { fontSize: 12, color: color.muted },
  empty: { fontSize: 14, color: color.muted },
  proposal: { marginTop: 12, padding: 18, paddingHorizontal: 20, borderRadius: radius.card, backgroundColor: color.soft, borderWidth: 1.5, borderColor: color.text, gap: 6 },
  proposalHead: { flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 4 },
  proposalWho: { fontSize: 14, fontWeight: '700', color: color.text },
  proposalTitle: { fontSize: 18, fontWeight: '800', color: color.text },
  proposalWhy: { fontSize: 13, lineHeight: 19, color: color.subtle },
  row: { flexDirection: 'row', gap: 10, marginTop: 10 },
  half: { flex: 1, minHeight: 48 },
  waiting: { marginTop: 12, flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, paddingHorizontal: 18, borderRadius: 20, borderWidth: 1.5, borderStyle: 'dashed', borderColor: color.dashed },
  waitIcon: { fontSize: 18, color: color.muted },
  waitTitle: { fontSize: 15, fontWeight: '700', color: color.text },
});
