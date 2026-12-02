import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Avatar from '../components/Avatar';
import Check from '../components/Check';
import Screen from '../components/Screen';
import { bucketItems, FRIENDS, getBucket, oursSummary, toggleDone, toName, withRang } from '../shots/shotsMock';
import { color, radius } from '../theme';

// 12 내년 버킷리스트
// 캡처에서 고른 것을 모아 보고, 했으면 체크해요. 친구도 저장한 게 있으면 같이 하자고 보낼 수 있어요(12.5).
// 친구 목록과 친구가 저장한 것은 예시예요(shots/shotsMock.js).
export default function BucketScreen({ navigation }) {
  const [state, setState] = useState(null);
  const year = new Date().getFullYear() + 1;

  useFocusEffect(
    useCallback(() => {
      getBucket().then(setState);
    }, []),
  );

  const items = state ? bucketItems(state) : [];
  const friend = FRIENDS[0];

  return (
    <Screen
      onBack={navigation.goBack}
      headerRight={
        <Pressable accessibilityRole="button" onPress={() => navigation.navigate('ShotDetail')} style={styles.pill}>
          <Text style={styles.pillText}>더 고르기</Text>
        </Pressable>
      }
      eyebrow="저장만 했던 것에서 골랐어요"
      title={`${year} 버킷리스트`}
    >
      <View style={[styles.box, styles.first]}>
        {items.map((it, i) => (
          <Pressable
            key={it.id}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: it.done }}
            onPress={async () => setState(await toggleDone(it.id))}
            style={[styles.item, i < items.length - 1 && styles.line]}
          >
            <Check on={it.done} size={26} />
            <View style={styles.itemText}>
              <Text style={[styles.itemTitle, it.done && styles.struck]}>{it.title}</Text>
              <Text style={styles.itemMeta}>{it.meta}</Text>
            </View>
          </Pressable>
        ))}
      </View>

      <View style={styles.friendCard}>
        <View style={styles.friendHead}>
          <Avatar name={friend.name} size={30} />
          <Text style={styles.friendTitle}>{friend.name}도 저장했어요</Text>
        </View>
        <Text style={styles.friendBody}>{friend.savedLabel}{'\n'}둘 다 저장만 해 둔 것들이에요.</Text>
        <Pressable accessibilityRole="button" onPress={() => navigation.navigate('BucketInvite', { friend: friend.name })} style={styles.friendAction}>
          <Text style={styles.friendActionText}>{toName(friend.name)} 같이 하자고 보내기</Text>
          <Text style={styles.friendActionText}>→</Text>
        </Pressable>
      </View>

      <Text style={styles.section}>우리 버킷리스트</Text>
      <View style={styles.box}>
        {FRIENDS.map((f, i) => (
          <Pressable
            key={f.name}
            accessibilityRole="button"
            onPress={() => navigation.navigate('BucketOurs', { friend: f.name })}
            style={[styles.friendRow, i < FRIENDS.length - 1 && styles.line]}
          >
            <Avatar name={f.name} size={36} />
            <View style={styles.itemText}>
              <Text style={styles.itemTitle}>{withRang(f.name)}</Text>
              <Text style={styles.friendMeta}>{state ? oursSummary(state, f.name) : ''}</Text>
            </View>
            <Text style={styles.chevron}>›</Text>
          </Pressable>
        ))}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  pill: { height: 40, paddingHorizontal: 16, borderRadius: 20, borderWidth: 1.5, borderColor: color.text, justifyContent: 'center' },
  pillText: { fontSize: 14, fontWeight: '700', color: color.text },
  first: { marginTop: 18 },
  box: { paddingHorizontal: 18, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text },
  item: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 15 },
  line: { borderBottomWidth: 1, borderBottomColor: color.line },
  itemText: { flex: 1, gap: 2 },
  itemTitle: { fontSize: 16, fontWeight: '700', color: color.text },
  struck: { textDecorationLine: 'line-through' },
  itemMeta: { fontSize: 12, color: color.muted },
  friendCard: { marginTop: 12, padding: 18, paddingHorizontal: 20, borderRadius: radius.card, backgroundColor: color.soft, borderWidth: 1.5, borderColor: color.text, gap: 14 },
  friendHead: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  friendTitle: { fontSize: 16, fontWeight: '800', color: color.text },
  friendBody: { fontSize: 14, lineHeight: 22, color: color.subtle },
  friendAction: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  friendActionText: { fontSize: 16, fontWeight: '800', color: color.text },
  section: { marginTop: 26, marginBottom: 10, fontSize: 18, fontWeight: '800', color: color.text },
  friendRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14 },
  friendMeta: { fontSize: 13, color: color.muted },
  chevron: { fontSize: 22, color: '#AEAEB2' },
});
