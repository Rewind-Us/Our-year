import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Check from '../components/Check';
import { CLOSE } from '../art/icons';
import Icon from '../components/Icon';
import SketchBorder from '../components/SketchBorder';
import { SketchLine } from '../components/SketchCard';
import { getBucket as getServerBucket, getSharedBucket, proposeBucket } from '../api/bucket';
import { FormMessage } from '../components/FieldGroup';
import { DEMO_MODE } from '../config';
import { proposableItems } from '../shots/bucketView';
import { bucketItems, friendByName, getBucket, sendToFriend, toName } from '../shots/shotsMock';
import { color, radius, space } from '../theme';

// 12.5 친구에게 제안하기 (12 위에 뜨는 시트)
// 내 리스트에만 있는 것 중에서 같이 하고 싶은 걸 골라 한마디와 함께 제안해요.
// 둘 다 저장한 건 이미 우리 버킷리스트에 들어가 있어서 목록에서 빼고 아래에 알려 줘요.
// 같은 앱을 쓰는 친구에게만 보내요. 예시 모드는 친구 답을 기다리는 상태로 휴대폰에 기억하고,
// 실제 모드는 POST /bucket/proposals로 보내요. 친구가 받아 주면 우리 버킷리스트에 들어가요.
export default function BucketInviteScreen({ navigation, route }) {
  const friendId = route.params?.friendId;
  const name = route.params?.friend;
  const friend = DEMO_MODE ? friendByName(name) : { name: name || '친구', message: '' };
  const [items, setItems] = useState([]);
  const [on, setOn] = useState([]);
  const [msg, setMsg] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    if (!DEMO_MODE) {
      Promise.all([getServerBucket(), getSharedBucket(friendId)])
        .then(([bucket, shared]) => {
          if (!active) return;
          setItems(proposableItems(bucket.items, shared).map((it) => ({ id: it.item_id, title: it.title })));
        })
        .catch((err) => { if (active) setError(err.message || '버킷리스트를 불러오지 못했어요.'); });
      return () => { active = false; };
    }
    getBucket().then((st) => {
      if (!active) return;
      const mine = bucketItems(st).filter((it) => !it.done && !friend.saved.includes(it.title));
      setItems(mine);
      // 예시 한마디가 있는 친구는 첫 항목을 미리 골라 둬요.
      setOn(friend.message && mine.length ? [mine[0].id] : []);
      setMsg(friend.message || '');
    });
    return () => { active = false; };
    // 예시 친구는 이름으로 정해져요. 실제 친구는 ID로 정해져요.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [friendId, name]);

  const toggle = (id) => {
    setSent(false);
    setOn((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  };
  const chosen = items.filter((it) => on.includes(it.id));

  const send = async () => {
    if (!chosen.length || busy) return;
    setBusy(true);
    setError('');
    try {
      if (DEMO_MODE) await sendToFriend(friend.name, chosen.map((it) => it.title));
      else {
        await proposeBucket({ friend_id: friendId, item_ids: chosen.map((it) => it.id), message: msg.trim() || null });
        setItems((cur) => cur.filter((it) => !on.includes(it.id)));
        setOn([]);
      }
      setSent(true);
    } catch (err) {
      setError(err.message || '보내지 못했어요. 다시 시도해 주세요.');
    } finally {
      setBusy(false);
    }
  };
  const close = () => navigation.goBack();

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.root}>
      <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} style={styles.backdrop} />
      <SafeAreaView edges={['bottom']} style={styles.sheet}>
        <View style={styles.grabber} />
        <View style={styles.titleRow}>
          <View style={styles.titleLeft}>
            <Avatar name={friend.name} size={34} />
            <Text accessibilityRole="header" style={styles.title}>{toName(friend.name)} 제안하기</Text>
          </View>
          <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} hitSlop={6} style={styles.close}>
            <Icon paths={CLOSE} size={14} stroke={color.muted} strokeWidth={2.4} />
          </Pressable>
        </View>

        {/* 고를 게 많으면 이 부분만 스크롤하고, 아래 보내기 버튼은 늘 보이게 둬요. */}
        <ScrollView style={styles.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <Text style={styles.hint}>내 리스트에만 있는 것 중에서 골라요</Text>

          <View style={styles.list}>
            <SketchBorder corner={20} />
            {items.map((it, i) => {
              const checked = on.includes(it.id);
              return (
                <Pressable
                  key={it.id}
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked }}
                  onPress={() => toggle(it.id)}
                  style={styles.item}
                >
                  {i < items.length - 1 ? <SketchLine /> : null}
                  <Check on={checked} size={24} />
                  <Text style={styles.itemTitle} numberOfLines={1}>{it.title}</Text>
                </Pressable>
              );
            })}
          </View>

          {!items.length ? <Text style={styles.empty}>제안할 수 있는 게 없어요.</Text> : null}
          <FormMessage>{error}</FormMessage>
          <Text style={styles.label} nativeID="bucketMsg">한마디</Text>
          <TextInput
            accessibilityLabelledBy="bucketMsg"
            accessibilityLabel="한마디"
            value={msg}
            onChangeText={setMsg}
            multiline
            maxLength={80}
            placeholder="같이 하자고 한마디 남겨요"
            placeholderTextColor="#AEAEB2"
            style={styles.input}
          />
        </ScrollView>

        <Button label={chosen.length ? `${chosen.length}개 보내기` : '하나 이상 골라 주세요'} onPress={send} disabled={!chosen.length || busy} style={styles.send} />
        {sent ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`${toName(friend.name)} 보냈어요. 우리 버킷리스트 보기`}
            accessibilityLiveRegion="polite"
            onPress={() => navigation.replace('BucketOurs', { friend: friend.name, friendId })}
            style={styles.toast}
          >
            <Text style={styles.toastText}>✓ {toName(friend.name)} 보냈어요</Text>
          </Pressable>
        ) : null}
      </SafeAreaView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { ...StyleSheet.absoluteFill, backgroundColor: color.backdrop },
  sheet: { maxHeight: '92%', backgroundColor: color.background, borderTopLeftRadius: radius.card, borderTopRightRadius: radius.card, paddingHorizontal: 20, paddingTop: 10, paddingBottom: space.lg },
  body: { flexGrow: 0, flexShrink: 1 },
  grabber: { alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: '#D1D1D6' },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14, marginBottom: 14 },
  title: { fontSize: 22, fontWeight: '800', color: color.text },
  close: { width: 32, height: 32, borderRadius: 16, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  titleLeft: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  hint: { fontSize: 14, color: color.muted },
  list: { marginTop: 12, paddingHorizontal: 14, borderRadius: 20, backgroundColor: '#F2F2F7' },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12 },
  itemTitle: { flex: 1, fontSize: 15, fontWeight: '600', color: color.text },
  empty: { marginTop: 10, fontSize: 13, color: color.muted },
  label: { marginTop: 14, marginBottom: 6, fontSize: 13, fontWeight: '600', color: color.muted },
  input: { minHeight: 60, padding: 14, paddingTop: 12, borderRadius: 16, backgroundColor: '#F2F2F7', fontSize: 15, color: color.text, textAlignVertical: 'top' },
  send: { marginTop: 16, minHeight: 54 },
  toast: { marginTop: 10, alignSelf: 'center', paddingVertical: 10, paddingHorizontal: 16, borderRadius: 20, backgroundColor: color.text },
  toastText: { fontSize: 13, fontWeight: '700', color: color.onPrimary },
});
