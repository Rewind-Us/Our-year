import { useFocusEffect } from '@react-navigation/native';
import { Image } from 'expo-image';
import { useCallback, useState } from 'react';
import { Alert, AppState, Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { deleteMyPhotos } from '../api/endpoints';
import { listRooms } from '../api/roomList';
import { useAuth } from '../auth/AuthProvider';
import { DEMO_MODE } from '../config';
import { CHEVRON } from '../art/icons';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import ConfirmDialog from '../components/ConfirmDialog';
import Icon from '../components/Icon';
import SketchBorder from '../components/SketchBorder';
import SketchCard, { SketchLine } from '../components/SketchCard';
import Snow from '../components/Snow';
import TabBar from '../components/TabBar';
import { getProfilePhoto } from '../profile/profilePhoto';
import { notificationState, requestNotifications } from '../push/pushTokens';
import { forgetSubmittedPhotos } from '../photos/submittedPhotos';
import { clearLinking } from '../rooms/linkingMock';
import { candidateItems, loadLinking, readLinking, recapItems } from '../rooms/linkingView';
import { getRooms } from '../rooms/roomStore';
import { color } from '../theme';
import { showNotice } from '../utils/notice';
import { openPolicy } from '../utils/policyLinks';

// 10 내 정보
// 프로필, 숫자(앨범, 같이 보낸 순간), 앱 아이콘(10.3), 알림(1.1), 내 사진과 데이터 관리, 약관, 로그아웃, 탈퇴(13 회원 탈퇴 화면으로).
// 올린 사진 수와 「올린 사진 관리」는 뺐어요. 친구에게 보이지 않고, 앨범에서 보면 돼요.
// 숫자는 이 휴대폰에 기억한 앨범 기준이에요(서버 API 없음).
async function loadStats() {
  const rooms = await (DEMO_MODE ? getRooms() : listRooms());
  const now = Date.now();
  let shown = 0;
  let moments = 0;
  let firstRoom = null;
  // 앨범마다 따로 불러요. 한 앨범이 실패해도 나머지 숫자는 보여 줘요.
  const loaded = await Promise.all(
    rooms.map((r) => (DEMO_MODE ? loadLinking(r.id).then((result) => result.data) : readLinking(r)).catch(() => null)),
  );
  for (const [k, r] of rooms.entries()) {
    const d = loaded[k];
    if (!d) continue;
    // 친구에게 보이는 건 후보에 들어간 사진 중 공개한 것뿐이에요.
    const own = candidateItems(d, now).filter((c) => c.viewer_visibility === 'approved').length;
    shown += own;
    const decided = candidateItems(d, now).some((c) => c.viewer_visibility !== 'pending');
    if (!firstRoom && decided) firstRoom = r.id;
    moments += recapItems(d, now).length;
  }
  return { albums: rooms.length, shown, moments, firstRoom };
}

export default function MyInfoScreen({ navigation }) {
  const { me, signOut } = useAuth();
  // 불러오기 전이나 실패했을 때는 0 대신 「-」를 보여 줘요. 0이면 앨범이 없는 것처럼 보여요.
  const [stats, setStats] = useState({ albums: null, shown: null, moments: null });
  const [photo, setPhoto] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [deleting, setDeleting] = useState(false);
  // 알림 상태예요. null이면 푸시를 못 쓰는 곳(예시 모드, 웹)이라 줄을 숨겨요.
  const [notify, setNotify] = useState(null);

  useFocusEffect(
    useCallback(() => {
      loadStats().then(setStats).catch(() => {});
      getProfilePhoto().then(setPhoto);
      notificationState().then(setNotify);
      // 설정 앱에서 알림을 켜고 돌아왔을 때도 상태를 다시 읽어요.
      const sub = AppState.addEventListener('change', (state) => {
        if (state === 'active') notificationState().then(setNotify);
      });
      return () => sub.remove();
    }, []),
  );

  // 아직 안 물었으면 권한 창을 띄우고, 꺼 두었으면 설정 앱으로 보내요. iOS는 한 번 거절하면 앱에서 다시 물을 수 없어요.
  const openNotify = async () => {
    if (notify === 'ask') {
      await requestNotifications().catch(() => {});
      notificationState().then(setNotify);
    } else {
      Linking.openSettings().catch(() => {});
    }
  };

  // 내가 앨범에 올린 사진만 지워요. 앨범과 친구 사진은 남아요. 캡처는 그대로예요(KAN-52).
  const deleteAll = async () => {
    if (deleting) return;
    setDeleting(true);
    try {
      if (DEMO_MODE) {
        const rooms = await getRooms();
        await Promise.all(rooms.map((r) => clearLinking(r.id)));
      } else {
        await deleteMyPhotos();
      }
      await forgetSubmittedPhotos();
      setConfirm(null);
      setStats(await loadStats().catch(() => stats));
      Alert.alert('사진을 지웠어요', '앨범에 올린 내 사진을 모두 지웠어요.');
    } catch (error) {
      setConfirm(null);
      Alert.alert('사진을 지우지 못했어요', error?.message || '잠시 후 다시 시도해 주세요.');
    } finally {
      setDeleting(false);
    }
  };

  const name = me?.nickname || '나';
  const rows = [
    {
      label: '친구에게 공개한 사진',
      value: stats.shown === null ? '-' : `${stats.shown}장`,
      onPress: () => (stats.firstRoom ? navigation.navigate('Approve', { roomId: stats.firstRoom, manage: true }) : showNotice('아직 공개한 사진이 없어요.')),
    },
  ];

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <Snow />
      <ScrollView contentContainerStyle={styles.content}>
        <Text accessibilityRole="header" style={styles.title}>내 정보</Text>
        <Pressable accessibilityRole="button" onPress={() => navigation.navigate('ProfileEdit')} style={styles.profile}>
          <SketchBorder corner={24} />
          {photo ? <Image source={{ uri: photo }} style={styles.photo} contentFit="cover" /> : <Avatar name={name} size={56} />}
          <View style={styles.profileText}>
            <Text style={styles.name}>{name}</Text>
            <Text style={styles.sub}>프로필 사진, 닉네임 수정</Text>
          </View>
          <Icon paths={CHEVRON} size={18} strokeWidth={2.4} />
        </Pressable>

        <View style={styles.stats}>
          {[['앨범', stats.albums], ['같이 보낸 순간', stats.moments]].map(([label, value]) => (
            <SketchCard key={label} corner={24} style={styles.stat}>
              <Text style={styles.statLabel}>{label}</Text>
              <Text style={styles.statValue}>{value ?? '-'}</Text>
            </SketchCard>
          ))}
        </View>

        <Text style={styles.section}>앱 설정</Text>
        <View>
          <View style={styles.topLine} pointerEvents="none"><SketchLine /></View>
          <Pressable accessibilityRole="button" onPress={() => navigation.navigate('IconSettings')} style={styles.row}>
            <View style={styles.rowText}>
              <Text style={styles.rowLabel}>앱 아이콘</Text>
            </View>
            <Icon paths={CHEVRON} size={14} stroke={color.muted} strokeWidth={2.4} />
            <SketchLine />
          </Pressable>
          {notify ? (
            <Pressable accessibilityRole="button" onPress={openNotify} style={styles.row}>
              <View style={styles.rowText}>
                <Text style={styles.rowLabel}>알림</Text>
                <Text style={styles.rowSub}>친구가 들어오거나 사진을 다 고르면 알려 드려요</Text>
              </View>
              <View style={styles.rowRight}>
                <Text style={styles.rowValue}>{notify === 'on' ? '켜짐' : notify === 'ask' ? '알림 켜기' : '꺼짐'}</Text>
                <Icon paths={CHEVRON} size={14} stroke={color.muted} strokeWidth={2.4} />
              </View>
              <SketchLine />
            </Pressable>
          ) : null}
        </View>

        <Text style={styles.section}>내 사진과 데이터</Text>
        <View>
          <View style={styles.topLine} pointerEvents="none"><SketchLine /></View>
          {rows.map((r) => (
            <Pressable key={r.label} accessibilityRole="button" onPress={r.onPress} style={styles.row}>
              <View style={styles.rowText}>
                <Text style={styles.rowLabel}>{r.label}</Text>
                {r.sub ? <Text style={styles.rowSub}>{r.sub}</Text> : null}
              </View>
              <View style={styles.rowRight}>
                <Text style={styles.rowValue}>{r.value}</Text>
                <Icon paths={CHEVRON} size={14} stroke={color.muted} strokeWidth={2.4} />
              </View>
              <SketchLine />
            </Pressable>
          ))}
          <View style={styles.row}>
            <View style={styles.rowText}>
              <Text style={styles.rowLabel}>사진 보관</Text>
              <Text style={styles.rowSub}>앨범 사진은 앨범을 나가면, 캡처까지 모든 사진은 탈퇴하면 지워요</Text>
            </View>
          </View>
        </View>

        <Button variant="outline" label="올린 사진 모두 삭제" onPress={() => setConfirm('delete')} style={styles.danger} />

        <View style={styles.spacer} />

        <View style={styles.links}>
          <Text accessibilityRole="link" style={[styles.link, styles.underline]} onPress={() => openPolicy('terms').catch((error) => showNotice(error.message))}>이용약관</Text>
          <Text accessibilityRole="link" style={[styles.link, styles.underline]} onPress={() => openPolicy('privacy').catch((error) => showNotice(error.message))}>개인정보 처리방침</Text>
          <Text accessibilityRole="link" style={[styles.link, styles.underline]} onPress={() => signOut()}>로그아웃</Text>
          <Text accessibilityRole="button" style={styles.link} onPress={() => navigation.navigate('Withdraw')}>탈퇴하기</Text>
        </View>
      </ScrollView>
      <TabBar navigation={navigation} current="MyInfo" />
      <ConfirmDialog
        visible={confirm !== null}
        title="올린 사진을 모두 삭제할까요?"
        body={'모든 앨범에 올린 내 사진을 지워요. 되돌릴 수 없어요.\n앨범과 친구 사진은 그대로 남아요. 같은 순간으로 확인한 카드에는 친구 사진만 남고, 아직 확인 중이던 앨범은 사진 고르기로 돌아가요.\n캡처는 지우지 않아요.'}
        okLabel={deleting ? '지우는 중…' : '모두 삭제'}
        danger
        onOk={deleteAll}
        onCancel={() => setConfirm(null)}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  // 내용이 짧아도 위에 몰리지 않게 화면 높이만큼 늘리고, 약관과 로그아웃은 탭 바 바로 위로 내려요.
  content: { flexGrow: 1, paddingHorizontal: 20, paddingTop: 40, paddingBottom: 120 },
  title: { fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  profile: { marginTop: 24, flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 16, paddingHorizontal: 18, borderRadius: 24, backgroundColor: color.background },
  photo: { width: 56, height: 56, borderRadius: 28 },
  profileText: { flex: 1, gap: 2 },
  name: { fontSize: 18, fontWeight: '800', color: color.text },
  sub: { fontSize: 13, color: color.muted },
  stats: { marginTop: 14, flexDirection: 'row', gap: 10 },
  stat: { flex: 1, gap: 6, paddingVertical: 22, paddingHorizontal: 20 },
  statLabel: { fontSize: 13, color: color.subtle },
  statValue: { fontSize: 28, fontWeight: '800', color: color.text },
  section: { marginTop: 40, marginBottom: 12, fontSize: 18, fontWeight: '800', color: color.text },
  topLine: { position: 'absolute', left: 0, right: 0, top: 0 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 18 },
  rowText: { flex: 1, gap: 2 },
  rowLabel: { fontSize: 15, fontWeight: '600', color: color.text },
  rowSub: { fontSize: 12, color: color.muted },
  rowRight: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  rowValue: { fontSize: 14, color: color.muted },
  danger: { marginTop: 20, minHeight: 54 },
  spacer: { flex: 1, minHeight: 32 },
  links: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 16, rowGap: 4, justifyContent: 'center' },
  link: { fontSize: 13, color: color.muted, paddingVertical: 8 },
  underline: { textDecorationLine: 'underline' },
});
