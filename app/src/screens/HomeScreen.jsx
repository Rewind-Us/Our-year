import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { createRoom } from '../api/endpoints';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import { clearPendingInvite, loadPendingInvite } from '../invite/pendingInvite';
import { getActiveRoom, setActiveRoom } from '../rooms/roomStore';
import { color, font, space } from '../theme';
import { comingSoon } from '../utils/comingSoon';

// 02 홈 (앨범 없음)
// 서버에 아직 앨범 목록이 없어서 빈 화면을 보여 줘요.
// 만들어 둔 방이 있으면 「진행 중인 방」으로 다시 들어갈 수 있어요(와이어프레임에는 없는 임시 버튼).
export default function HomeScreen({ navigation }) {
  const [activeRoom, setActive] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  useFocusEffect(
    useCallback(() => {
      getActiveRoom().then(setActive);
      // 초대 링크를 연 뒤 기존 계정으로 로그인하면 프로필 화면을 거치지 않고 홈으로 와요.
      // 그때 기억해 둔 초대가 있으면 초대 화면을 다시 열어 그 방으로 들어갈 수 있게 해요.
      loadPendingInvite().then(async (invite) => {
        if (!invite?.code) return;
        await clearPendingInvite();
        navigation.navigate('Invite', { code: invite.code });
      });
    }, [navigation]),
  );

  const newRoom = async () => {
    if (busy) return;
    setBusy(true);
    setMessage('');
    try {
      const room = await createRoom();
      await setActiveRoom(room);
      setBusy(false);
      navigation.navigate('Room', { roomId: room.id, room });
    } catch (error) {
      setMessage(error.message || '방을 만들지 못했어요. 다시 시도해 주세요.');
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.top}>
        {__DEV__ ? <Button label="화면 목록" variant="text" onPress={() => navigation.navigate('DevMenu')} /> : null}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="새 앨범"
          onPress={() => navigation.navigate('JoinCode')}
          style={styles.plus}
        >
          <Text style={styles.plusText}>＋</Text>
        </Pressable>
      </View>
      <Text accessibilityRole="header" style={styles.title}>앨범</Text>

      <View style={styles.empty}>
        <View style={styles.illust} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          <View style={styles.illustBack} />
          <View style={styles.illustPhoto} />
          <View style={styles.illustFolder} />
        </View>
        <Text style={styles.emptyTitle}>아직 앨범이 없어요</Text>
        <Text style={styles.emptyBody}>친구와 방을 만들고 같이 보낸 날 사진을 고르면{'\n'}첫 앨범이 생겨요.</Text>
        <View style={styles.actions}>
          <Button label={busy ? '방을 만드는 중' : '새 방 만들기'} onPress={newRoom} disabled={busy} style={styles.action} />
          <Button label="초대 코드로 참여" variant="secondary" onPress={() => navigation.navigate('JoinCode', { focusCode: true })} style={styles.action} />
          {activeRoom ? (
            <Button
              label="진행 중인 방으로 돌아가기"
              variant="text"
              onPress={() => navigation.navigate('Room', { roomId: activeRoom.id })}
            />
          ) : null}
        </View>
        <FormMessage>{message}</FormMessage>
      </View>

      <View style={styles.tabBar}>
        <Pressable accessibilityRole="tab" accessibilityState={{ selected: true }} style={[styles.tab, styles.tabOn]}>
          <Text style={styles.tabIcon}>▢</Text>
          <Text style={[styles.tabText, styles.tabTextOn]}>앨범</Text>
        </Pressable>
        <Pressable accessibilityRole="tab" onPress={() => comingSoon('캡처 모아 보기는 다음 단계에서 만들어요.')} style={styles.tab}>
          <Text style={styles.tabIcon}>⌗</Text>
          <Text style={styles.tabText}>캡처</Text>
        </Pressable>
        <Pressable accessibilityRole="tab" onPress={() => comingSoon('내정보는 다음 단계에서 만들어요.')} style={styles.tab}>
          <Text style={styles.tabIcon}>◯</Text>
          <Text style={styles.tabText}>내정보</Text>
        </Pressable>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  top: { flexDirection: 'row', justifyContent: 'flex-end', alignItems: 'center', gap: 10, paddingTop: space.md, paddingHorizontal: 20 },
  plus: { width: 44, height: 44, borderRadius: 22, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  plusText: { fontSize: 20, fontWeight: '700', color: color.text },
  title: { marginTop: 6, marginHorizontal: 20, fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 32, paddingBottom: 120 },
  illust: { width: 150, height: 124 },
  illustBack: { position: 'absolute', left: 10, right: 10, top: 16, height: 66, borderRadius: 12, backgroundColor: '#E9E9EE' },
  illustPhoto: {
    position: 'absolute',
    left: 51,
    top: 2,
    width: 48,
    height: 58,
    borderRadius: 6,
    borderWidth: 2,
    borderStyle: 'dashed',
    borderColor: '#C7C7CC',
    backgroundColor: color.background,
  },
  illustFolder: { position: 'absolute', left: 0, right: 0, bottom: 0, height: 76, borderRadius: 14, backgroundColor: '#F6F6F8' },
  emptyTitle: { marginTop: space.lg, marginBottom: space.sm, fontSize: 22, fontWeight: '800', letterSpacing: -0.5, color: color.text },
  emptyBody: { ...font.body, lineHeight: 24, color: color.muted, textAlign: 'center' },
  actions: { alignSelf: 'stretch', gap: 10, marginTop: 28 },
  action: { minHeight: 54 },
  tabBar: {
    position: 'absolute',
    bottom: 26,
    alignSelf: 'center',
    flexDirection: 'row',
    gap: 2,
    padding: 5,
    borderRadius: 34,
    backgroundColor: 'rgba(250,250,252,0.96)',
    shadowColor: '#000',
    shadowOpacity: 0.1,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 8 },
    elevation: 6,
  },
  tab: { width: 84, height: 54, borderRadius: 27, alignItems: 'center', justifyContent: 'center', gap: 2 },
  tabOn: { backgroundColor: '#E9E9EE' },
  tabIcon: { fontSize: 18, color: color.text },
  tabText: { fontSize: 11, fontWeight: '500', color: color.text },
  tabTextOn: { fontWeight: '700' },
});
