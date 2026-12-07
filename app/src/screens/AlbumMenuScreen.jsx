import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import ConfirmDialog from '../components/ConfirmDialog';
import { SketchLine } from '../components/SketchCard';
import { DEMO_MODE } from '../config';
import { clearLinking } from '../rooms/linkingMock';
import { removeRoom } from '../rooms/roomStore';
import { color, space } from '../theme';

// 08.6 앨범 옵션 (앨범 상세에서 ··· 눌렀을 때)
// 서버에 나가기, 삭제 API가 아직 없어서 이 휴대폰의 앨범 목록에서만 지워요.
// 나가거나 지우면 친구 화면에서 어떻게 되는지는 정책 합의 후 정해요.
export default function AlbumMenuScreen({ navigation, route }) {
  const { roomId } = route.params;
  const [confirm, setConfirm] = useState(null);

  const remove = async () => {
    await removeRoom(roomId);
    await clearLinking(roomId);
    setConfirm(null);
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
          {item('친구에게 공개한 사진 관리', () => navigation.replace('Approve', { roomId, manage: true }), { line: DEMO_MODE })}
          {DEMO_MODE ? item('앨범에서 나가기', () => setConfirm('leave')) : null}
          {DEMO_MODE ? item('앨범 삭제', () => setConfirm('delete'), { line: false, strong: true }) : null}
        </View>
        <Pressable accessibilityRole="button" onPress={navigation.goBack} style={styles.cancel}>
          <Text style={styles.cancelText}>취소</Text>
        </Pressable>
      </SafeAreaView>
      <ConfirmDialog
        visible={confirm !== null}
        title={confirm === 'delete' ? '앨범을 삭제할까요?' : '앨범에서 나갈까요?'}
        body={confirm === 'delete' ? '[삭제하면 지워지는 범위, 보관 정책 합의 후]' : '[나가면 친구 화면에서 어떻게 되는지, 정책 합의 후]'}
        okLabel={confirm === 'delete' ? '삭제' : '나가기'}
        onOk={remove}
        onCancel={() => setConfirm(null)}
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
