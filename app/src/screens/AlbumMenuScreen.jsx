import { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import ConfirmDialog from '../components/ConfirmDialog';
import { SketchLine } from '../components/SketchCard';
import { leaveRoom } from '../api/endpoints';
import { DEMO_MODE } from '../config';
import { forgetSubmittedPhotos } from '../photos/submittedPhotos';
import { clearLinking } from '../rooms/linkingMock';
import { removeRoom } from '../rooms/roomStore';
import { color, space } from '../theme';
import { showNotice } from '../utils/notice';

// 08.6 앨범 옵션 (앨범 상세나 회고가 나오기 전 진행 화면에서 ··· 눌렀을 때, KAN-134)
// 앨범에서 나가면 서버(POST /rooms/{id}/leave)가 내 사진만 지우고, 앨범은 친구에게 남아요(12/10 대흠 결정).
// 친구에게는 "친구가 앨범을 나갔어요" 알림이 가요. 마지막 사람이 나가면 앨범이 통째로 지워져요.
// 내 쪽에서는 나가기와 삭제가 같은 일이어서 「앨범에서 나가기」 하나만 둬요.
// 친구 신고하기(KAN-131, 심사 가이드라인 1.2): 팀 메일로 신고를 받아요. 친구를 차단하려면 앨범에서 나가요.
const REPORT_EMAIL = 'rewindus.team@gmail.com';

export default function AlbumMenuScreen({ navigation, route }) {
  const { roomId, canManage = true, alone = false } = route.params;
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState(false);
  const sendReport = async () => {
    setReport(false);
    const subject = encodeURIComponent(`[신고] 앨범 ${roomId}`);
    const body = encodeURIComponent('어떤 사진이나 내용이 문제인지 적어 주세요. 확인 후 24시간 안에 지우거나 이용을 제한해요.\n\n');
    try {
      await Linking.openURL(`mailto:${REPORT_EMAIL}?subject=${subject}&body=${body}`);
    } catch {
      showNotice(`메일 앱을 열 수 없어요. ${REPORT_EMAIL}로 보내 주세요.`);
    }
  };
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
        showNotice(error.status === 0 ? '인터넷 연결을 확인하고 다시 시도해 주세요.' : '지금은 앨범에서 나가지 못했어요. 잠시 후 다시 시도해 주세요.');
        return;
      }
    }
    await removeRoom(roomId);
    await clearLinking(roomId);
    await forgetSubmittedPhotos(roomId);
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
          {canManage ? item('친구에게 공개한 사진 관리', () => navigation.replace('Approve', { roomId, manage: true })) : null}
          {alone ? null : item('친구 신고하기', () => setReport(true))}
          {item('앨범에서 나가기', () => setConfirm(true), { line: false, strong: true })}
        </View>
        <Pressable accessibilityRole="button" onPress={navigation.goBack} style={styles.cancel}>
          <Text style={styles.cancelText}>취소</Text>
        </Pressable>
      </SafeAreaView>
      <ConfirmDialog
        visible={confirm}
        title="앨범에서 나갈까요?"
        body={alone ? '아직 친구가 들어오지 않아서, 나가면 이 앨범과 초대 코드가 지워져요. 되돌릴 수 없어요.' : '나가면 내가 올린 사진이 지워지고, 이 앨범을 더는 볼 수 없어요. 앨범은 친구에게 남고, 친구에게 나갔다는 알림이 가요. 되돌릴 수 없어요.'}
        okLabel={busy ? '나가는 중' : '나가기'}
        danger
        onOk={leave}
        onCancel={() => { if (!busy) setConfirm(false); }}
      />
      <ConfirmDialog
        visible={report}
        title="친구를 신고할까요?"
        body={'불편한 사진이나 내용을 메일로 알려 주세요. 확인 후 24시간 안에 지우거나 이용을 제한해요. 더 이상 함께하고 싶지 않으면 앨범에서 나가면 돼요. 나가면 서로의 사진을 더는 볼 수 없어요.'}
        okLabel="메일로 신고"
        onOk={sendReport}
        onCancel={() => setReport(false)}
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
