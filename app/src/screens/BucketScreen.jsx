import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { deleteBucketItem, getBucket as getServerBucket, getBucketFriends, updateBucketItem } from '../api/bucket';
import { getShotCategories } from '../api/shots';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Check from '../components/Check';
import ConfirmDialog from '../components/ConfirmDialog';
import { FormMessage } from '../components/FieldGroup';
import { ARROW, CHEVRON, CLOSE } from '../art/icons';
import Icon from '../components/Icon';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import SketchCard, { SketchLine } from '../components/SketchCard';
import { DEMO_MODE, TARGET_YEAR } from '../config';
import { bucketItemMeta, friendSummaryText } from '../shots/bucketView';
import { bucketItems, FRIENDS, getBucket, oursSummary, removeBucketItem, toggleDone, toName, withRang } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color } from '../theme';

// 12 내년 버킷리스트
// 캡처에서 고른 것을 모아 보고, 했으면 체크해요. 둘 다 저장한 건 우리 버킷리스트에 바로 들어가고,
// 내 리스트에만 있는 건 친구에게 제안해요(12.5).
// 예시 모드는 shots/shotsMock.js, 실제 모드는 버킷 API(api/bucket.js, KAN-53)를 써요.
export default function BucketScreen(props) {
  return DEMO_MODE ? <DemoBucket {...props} /> : <RealBucket {...props} />;
}

function MoreButton({ navigation }) {
  return (
    <Button variant="pill" label="더 고르기" onPress={() => navigation.navigate('ShotDetail')} />
  );
}

function BucketList({ items, onToggle, onRemove }) {
  const [asking, setAsking] = useState(null);
  return (
    <SketchCard style={[styles.box, styles.first]}>
      {items.map((it, i) => (
        <View key={it.id} style={styles.itemRow}>
          {i < items.length - 1 ? <SketchLine /> : null}
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: it.done }}
            onPress={() => onToggle(it)}
            style={styles.item}
          >
            <Check on={it.done} size={26} />
            <View style={styles.itemText}>
              <Text style={[styles.itemTitle, it.done && styles.struck]}>{it.title}</Text>
              <Text style={styles.itemMeta}>{it.meta}</Text>
            </View>
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel={`${it.title} 빼기`} onPress={() => setAsking(it)} style={styles.remove}>
            <Icon paths={CLOSE} size={12} stroke="#AEAEB2" strokeWidth={3} />
          </Pressable>
        </View>
      ))}
      <ConfirmDialog
        visible={Boolean(asking)}
        title="버킷리스트에서 뺄까요?"
        body={asking ? `「${asking.title}」\n캡처와 우리 버킷리스트는 그대로예요.` : ''}
        okLabel="빼기"
        danger
        onCancel={() => setAsking(null)}
        onOk={() => {
          onRemove(asking);
          setAsking(null);
        }}
      />
    </SketchCard>
  );
}

function FriendCard({ name, onPress }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={styles.friendCard}>
      <SketchBorder corner={28} />
      <Avatar name={name} size={30} />
      <View style={styles.friendText}>
        <Text style={styles.friendTitle}>{toName(name)} 제안하기</Text>
        <Text style={styles.friendSub}>내 버킷리스트를 제안할 수 있어요</Text>
      </View>
      <Icon paths={ARROW} size={22} strokeWidth={2.4} />
    </Pressable>
  );
}

function FriendRows({ friends, onOpen }) {
  return (
    <SketchCard style={styles.box}>
      {friends.map((f, i) => (
        <Pressable key={f.key} accessibilityRole="button" onPress={() => onOpen(f)} style={styles.friendRow}>
          {i < friends.length - 1 ? <SketchLine /> : null}
          <Avatar name={f.name} size={36} />
          <View style={styles.itemText}>
            <Text style={styles.itemTitle}>{withRang(f.name)}</Text>
            <Text style={styles.friendMeta}>{f.summary}</Text>
          </View>
          <Icon paths={CHEVRON} size={16} stroke="#AEAEB2" strokeWidth={2.4} />
        </Pressable>
      ))}
    </SketchCard>
  );
}

async function loadBucket(options) {
  const [catalog, bucket, friends] = await Promise.all([
    getShotCategories(options),
    getServerBucket(options),
    getBucketFriends(options),
  ]);
  return {
    items: bucket.items.map((item) => ({ id: item.item_id, title: item.title, done: item.done, meta: bucketItemMeta(item, catalog) })),
    friends: friends.items.map((f) => ({ key: f.friend_id, id: f.friend_id, name: f.nickname || '친구', summary: friendSummaryText(f) })),
  };
}

function RealBucket({ navigation }) {
  const year = TARGET_YEAR + 1;
  const { data, error, reload, applyUpdate } = useShotQuery(loadBucket, false);
  const [message, setMessage] = useState('');

  const toggle = async (it) => {
    setMessage('');
    try {
      const updated = await updateBucketItem(it.id, { done: !it.done });
      applyUpdate((old) => ({ ...old, items: old.items.map((x) => (x.id === it.id ? { ...x, done: updated.done } : x)) }));
    } catch (err) {
      setMessage(err.message || '다시 시도해 주세요.');
    }
  };
  const remove = async (it) => {
    setMessage('');
    try {
      await deleteBucketItem(it.id);
      applyUpdate((old) => ({ ...old, items: old.items.filter((x) => x.id !== it.id) }));
    } catch (err) {
      setMessage(err.message || '다시 시도해 주세요.');
    }
  };
  const first = data?.friends[0];

  return (
    <Screen onBack={navigation.goBack} headerRight={<MoreButton navigation={navigation} />} eyebrow="저장만 했던 것에서 골랐어요" title={`${year} 버킷리스트`}>
      {!data && !error ? <Text style={[styles.empty, styles.first]}>불러오는 중이에요.</Text> : null}
      <FormMessage>{message || error?.message}</FormMessage>
      {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : null}
      {data?.items.length ? <BucketList items={data.items} onToggle={toggle} onRemove={remove} /> : null}
      {data && !data.items.length ? (
        <Text style={[styles.empty, styles.first]}>캡처에서 「내년에 해 볼래요」를 누르면 여기에 모여요.</Text>
      ) : null}

      {first ? (
        <FriendCard name={first.name} onPress={() => navigation.navigate('BucketInvite', { friend: first.name, friendId: first.id })} />
      ) : null}

      <Text style={styles.section}>우리 버킷리스트</Text>
      {data?.friends.length ? (
        <FriendRows friends={data.friends} onOpen={(f) => navigation.navigate('BucketOurs', { friend: f.name, friendId: f.id })} />
      ) : null}
      {data && !data.friends.length ? (
        <Text style={styles.empty}>잇기 앨범을 같이 만든 친구가 생기면 버킷리스트를 맞춰 볼 수 있어요.</Text>
      ) : null}
    </Screen>
  );
}

// 친구 목록과 친구가 저장한 것은 예시예요(shots/shotsMock.js).
function DemoBucket({ navigation }) {
  const [state, setState] = useState(null);
  const year = TARGET_YEAR + 1;

  useFocusEffect(
    useCallback(() => {
      getBucket().then(setState);
    }, []),
  );

  const items = state ? bucketItems(state) : [];
  const friend = FRIENDS[0];

  return (
    <Screen onBack={navigation.goBack} headerRight={<MoreButton navigation={navigation} />} eyebrow="저장만 했던 것에서 골랐어요" title={`${year} 버킷리스트`}>
      <BucketList items={items} onToggle={async (it) => setState(await toggleDone(it.id))} onRemove={async (it) => setState(await removeBucketItem(it.id))} />
      <FriendCard name={friend.name} onPress={() => navigation.navigate('BucketInvite', { friend: friend.name })} />

      <Text style={styles.section}>우리 버킷리스트</Text>
      <FriendRows
        friends={FRIENDS.map((f) => ({ key: f.name, name: f.name, summary: state ? oursSummary(state, f.name) : '' }))}
        onOpen={(f) => navigation.navigate('BucketOurs', { friend: f.name })}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  first: { marginTop: 18 },
  box: { paddingHorizontal: 18, paddingVertical: 4 },
  itemRow: { flexDirection: 'row', alignItems: 'center' },
  item: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 15 },
  remove: { width: 44, height: 44, marginRight: -14, alignItems: 'center', justifyContent: 'center' },
  itemText: { flex: 1, gap: 2 },
  itemTitle: { fontSize: 16, fontWeight: '700', color: color.text },
  struck: { textDecorationLine: 'line-through' },
  itemMeta: { fontSize: 12, color: color.muted },
  friendCard: { marginTop: 12, paddingVertical: 18, paddingHorizontal: 20, borderRadius: 28, backgroundColor: color.soft, flexDirection: 'row', alignItems: 'center', gap: 10 },
  friendText: { flex: 1, gap: 2 },
  friendTitle: { fontSize: 16, fontWeight: '800', color: color.text },
  friendSub: { fontSize: 13, color: color.muted },
  section: { marginTop: 26, marginBottom: 10, fontSize: 18, fontWeight: '800', color: color.text },
  friendRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14 },
  friendMeta: { fontSize: 13, color: color.muted },
  empty: { fontSize: 14, lineHeight: 21, color: color.muted },
});
