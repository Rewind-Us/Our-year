import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Check from '../components/Check';
import { bucketItems, friendByName, getBucket, sendToFriend, toName } from '../shots/shotsMock';
import { color, radius, space } from '../theme';

// 12.5 같이 하자고 보내기 (12 위에 뜨는 시트)
// 내 버킷리스트에서 같이 하고 싶은 걸 골라 한마디와 함께 보내요.
// 같은 앱을 쓰는 친구에게만 보내요. 지금은 친구 답을 기다리는 상태로 휴대폰에 기억하고(예시),
// 서버가 생기면 친구에게 알림이 가고 친구가 항목마다 「좋아요」를 누르면 우리 버킷리스트에 들어가요.
export default function BucketInviteScreen({ navigation, route }) {
  const friend = friendByName(route.params?.friend);
  const [items, setItems] = useState([]);
  const [on, setOn] = useState([]);
  const [msg, setMsg] = useState('');
  const [sent, setSent] = useState(false);

  useEffect(() => {
    getBucket().then((st) => {
      // 친구도 저장한 것을 위에 두고 미리 골라 둬요. 그 아래에 아직 안 한 내 버킷리스트를 이어요.
      const both = friend.saved.map((title) => ({ id: `f-${title}`, title, both: true }));
      const mine = bucketItems(st)
        .filter((it) => !it.done && !friend.saved.includes(it.title))
        .map((it) => ({ ...it, both: false }));
      setItems([...both, ...mine]);
      setOn(both.map((it) => it.id));
      setMsg(friend.message || '내년에 이거 같이 하자!');
    });
  }, [friend]);

  const toggle = (id) => {
    setSent(false);
    setOn((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  };
  const chosen = items.filter((it) => on.includes(it.id));

  const send = async () => {
    if (!chosen.length) return;
    await sendToFriend(friend.name, chosen.map((it) => it.title));
    setSent(true);
  };
  const close = () => navigation.goBack();

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.root}>
      <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} style={styles.backdrop} />
      <SafeAreaView edges={['bottom']} style={styles.sheet}>
        <View style={styles.grabber} />
        <View style={styles.titleRow}>
          <Text accessibilityRole="header" style={styles.title}>같이 하자고 보내기</Text>
          <Pressable accessibilityRole="button" accessibilityLabel="닫기" onPress={close} style={styles.close}>
            <Text style={styles.closeText}>×</Text>
          </Pressable>
        </View>

        {/* 고를 게 많으면 이 부분만 스크롤하고, 아래 보내기 버튼은 늘 보이게 둬요. */}
        <ScrollView style={styles.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <View style={styles.to}>
            <Avatar name={friend.name} size={40} />
            <View style={styles.toText}>
              <Text style={styles.toTitle}>{toName(friend.name)} 보내요</Text>
              <Text style={styles.toSub}>같이 하고 싶은 걸 골라 주세요</Text>
            </View>
          </View>

          <View style={styles.list}>
            {items.map((it, i) => {
              const checked = on.includes(it.id);
              return (
                <Pressable
                  key={it.id}
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked }}
                  onPress={() => toggle(it.id)}
                  style={[styles.item, i < items.length - 1 && styles.line]}
                >
                  <Check on={checked} size={24} />
                  <Text style={styles.itemTitle} numberOfLines={1}>{it.title}</Text>
                  {it.both ? <Text style={styles.both}>{friend.name}도 저장</Text> : null}
                </Pressable>
              );
            })}
          </View>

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

        <Button label={chosen.length ? `${chosen.length}개 보내기` : '하나 이상 골라 주세요'} onPress={send} disabled={!chosen.length} style={styles.send} />
        {sent ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`${toName(friend.name)} 보냈어요. 우리 버킷리스트 보기`}
            accessibilityLiveRegion="polite"
            onPress={() => navigation.replace('BucketOurs', { friend: friend.name })}
            style={styles.toast}
          >
            <Text style={styles.toastText}>✓ {toName(friend.name)} 보냈어요 ›</Text>
          </Pressable>
        ) : null}
      </SafeAreaView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { ...StyleSheet.absoluteFillObject, backgroundColor: color.backdrop },
  sheet: { maxHeight: '92%', backgroundColor: color.background, borderTopLeftRadius: radius.card, borderTopRightRadius: radius.card, paddingHorizontal: 20, paddingTop: 10, paddingBottom: space.lg },
  body: { flexGrow: 0, flexShrink: 1 },
  grabber: { alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: '#D1D1D6' },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 14, marginBottom: 14 },
  title: { fontSize: 22, fontWeight: '800', color: color.text },
  close: { width: 32, height: 32, borderRadius: 16, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  closeText: { fontSize: 20, lineHeight: 22, color: color.muted },
  to: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, borderRadius: 20, backgroundColor: '#F2F2F7' },
  toText: { gap: 2 },
  toTitle: { fontSize: 16, fontWeight: '700', color: color.text },
  toSub: { fontSize: 13, color: color.muted },
  list: { marginTop: 12, paddingHorizontal: 16, borderRadius: 20, backgroundColor: '#F2F2F7' },
  item: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 13 },
  line: { borderBottomWidth: 1, borderBottomColor: '#E0E0E5' },
  itemTitle: { flex: 1, fontSize: 15, fontWeight: '600', color: color.text },
  both: { fontSize: 11, fontWeight: '700', color: color.text, backgroundColor: color.background, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10, overflow: 'hidden' },
  label: { marginTop: 14, marginBottom: 6, fontSize: 13, fontWeight: '600', color: color.muted },
  input: { minHeight: 60, padding: 14, paddingTop: 12, borderRadius: 16, backgroundColor: '#F2F2F7', fontSize: 15, color: color.text, textAlignVertical: 'top' },
  send: { marginTop: 14 },
  toast: { marginTop: 10, alignSelf: 'center', paddingVertical: 10, paddingHorizontal: 16, borderRadius: 20, backgroundColor: color.text },
  toastText: { fontSize: 13, fontWeight: '700', color: color.onPrimary },
});
