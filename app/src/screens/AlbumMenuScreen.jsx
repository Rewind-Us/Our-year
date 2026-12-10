import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import ConfirmDialog from '../components/ConfirmDialog';
import { SketchLine } from '../components/SketchCard';
import { leaveRoom } from '../api/endpoints';
import { DEMO_MODE } from '../config';
import { clearLinking } from '../rooms/linkingMock';
import { removeRoom } from '../rooms/roomStore';
import { color, space } from '../theme';
import { comingSoon } from '../utils/comingSoon';

// 08.6 앨범 옵션 (앨범 상세에서 ··· 눌렀을 때)
// 앨범에서 나가면 서버(POST /rooms/{id}/leave)가 내 사진만 지우고, 앨범은 친구에게 남아요(12/10 대흠 결정).
// 친구에게는 "친구가 앨범을 나갔어요" 알림이 가요. 마지막 사람이 나가면 앨범이 통째로 지워져요.
// 내 쪽에서는 나가기와 삭제가 같은 일이어서 「앨범에서 나가기」 하나만 둬요.
export default function AlbumMenuScreen({ navigation, route }) {
  const { roomId } = route.params;
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const leave = async () => {
    if (busy) return;
    setBusy(true);
    try {
      if (!DEMO_MODE) await leaveRoom(roomId);
    } catch (error) {
      // 친구가 먼저 나가 이미 닫혔거나(410) 없는 방(404)이면 나간 것과 같아요. 이 휴대폰에서도 지워요.
      const gone = error.status === 410 || error.status === 404;
      if (!gone) {
        setBusy(false);
        setConfirm(false);
        comingSoon(error.status === 0 ? '인터넷 연결을 확인하고 다시 시도해 주세요.' : '지금은 앨범에서 나가지 못했어요. 잠시 후 다시 시도해 주세요.');
        return;
      }
    }
    await removeRoom(roomId);
    await clearLinking(roomId);
    setConfirm(false);
    navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  };
  const item = (label, onPress, { line = true, strong = false } = {}) => (
    <Pressable accessibilityRole="menuitem" onPress={onPress} style={styles.item}>
      <Text style={[styles.itemText, strong && styles.itemStrong]}>{label}</Text>
      {line ? <SketchLine /> : null}
    </Pressable>
  );

  return (
    <View style={styles.root}>
      <Pressable accessibilityRole="button" accessibilityLabel="옵션 닫기" onPress={navigation.goBack} style={styles.backdrop} />
      <SafeAreaView edges={['bottom']} style={styles.wrap}>
        <View accessibilityRole="menu" style={styles.menu}>
          {item('친구에게 공개한 사진 관리', () => navigation.replace('Approve', { roomId, manage: true }))}
          {item('앨범에서 나가기', () => setConfirm(true), { line: false, strong: true })}
        </View>
        <Pressable accessibilityRole="button" onPress={navigation.goBack} style={styles.cancel}>
          <Text style={styles.cancelText}>취소</Text>
        </Pressable>
      </SafeAreaView>
      <ConfirmDialog
        visible={confirm}
        title="앨범에서 나갈까요?"
        body={'나가면 내가 올린 사진이 지워지고, 이 앨범을 더는 볼 수 없어요. 앨범은 친구에게 남고, 친구에게 나갔다는 알림이 가요. 되돌릴 수 없어요.'}
        okLabel={busy ? '나가는 중' : '나가기'}
        danger
        onOk={leave}
        onCancel={() => { if (!busy) setConfirm(false); }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, justifyContent: 'flex-end' },
  backdrop: { ...StyleSheet.absoluteFill, backgroundColor: color.backdrop },
  wrap: { paddingHorizontal: 8, paddingBottom: space.md, gap: 8 },
  menu: { borderRadius: 16, backgroundColor: 'rgba(250,250,250,0.98)', overflow: 'hidden' },
  item: { height: 56, alignItems: 'center', justifyContent: 'center' },
  itemText: { fontSize: 17, color: color.text },
  itemStrong: { fontWeight: '700' },
  cancel: { height: 56, borderRadius: 16, backgroundColor: color.background, alignItems: 'center', justifyContent: 'center' },
  cancelText: { fontSize: 17, fontWeight: '700', color: color.text },
});
