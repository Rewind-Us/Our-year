import { useFocusEffect } from '@react-navigation/native';
import { Image } from 'expo-image';
import { useCallback, useState } from 'react';
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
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
import { clearLinking } from '../rooms/linkingMock';
import { candidateItems, loadLinking, readLinking, recapItems } from '../rooms/linkingView';
import { getRooms } from '../rooms/roomStore';
import { color } from '../theme';
import { comingSoon } from '../utils/comingSoon';
import { openPolicy } from '../utils/policyLinks';

// 10 내 정보
// 프로필, 숫자(앨범, 같이 보낸 순간), 내 사진과 데이터 관리, 약관, 로그아웃, 탈퇴(13 회원 탈퇴 화면으로).
// 올린 사진 수와 「올린 사진 관리」는 뺐어요. 친구에게 보이지 않고, 앨범에서 보면 돼요.
// 숫자는 이 휴대폰에 기억한 앨범 기준이에요(서버 API 없음).
async function loadStats() {
  const rooms = await (DEMO_MODE ? getRooms() : listRooms());
  const now = Date.now();
  let shown = 0;
  let moments = 0;
  let firstRoom = null;
  for (const r of rooms) {
    const d = await (DEMO_MODE ? loadLinking(r.id).then((result) => result.data) : readLinking(r)).catch(() => null);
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
  const [stats, setStats] = useState({ albums: 0, shown: 0, moments: 0 });
  const [photo, setPhoto] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [deleting, setDeleting] = useState(false);

  useFocusEffect(
    useCallback(() => {
      loadStats().then(setStats).catch(() => {});
      getProfilePhoto().then(setPhoto);
    }, []),
  );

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
      value: `${stats.shown}장`,
      onPress: () => (stats.firstRoom ? navigation.navigate('Approve', { roomId: stats.firstRoom, manage: true }) : comingSoon('아직 공개한 사진이 없어요.')),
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
              <Text style={styles.statValue}>{value}</Text>
            </SketchCard>
          ))}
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
              <Text style={styles.rowLabel}>사진 보관 기간</Text>
              <Text style={styles.rowSub}>분석이 끝난 사진은 이 기간 뒤 자동으로 지워요</Text>
            </View>
            <Text style={styles.rowValue}>[합의 후]</Text>
          </View>
        </View>

        <Button variant="outline" label="올린 사진 모두 삭제" onPress={() => setConfirm('delete')} style={styles.danger} />

        <View style={styles.links}>
          <Text accessibilityRole="link" style={[styles.link, styles.underline]} onPress={() => openPolicy('terms').catch((error) => comingSoon(error.message))}>이용약관</Text>
          <Text accessibilityRole="link" style={[styles.link, styles.underline]} onPress={() => openPolicy('privacy').catch((error) => comingSoon(error.message))}>개인정보 처리방침</Text>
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
  content: { paddingHorizontal: 20, paddingTop: 40, paddingBottom: 140 },
  title: { fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  profile: { marginTop: 18, flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 16, paddingHorizontal: 18, borderRadius: 24, backgroundColor: color.background },
  photo: { width: 56, height: 56, borderRadius: 28 },
  profileText: { flex: 1, gap: 2 },
  name: { fontSize: 18, fontWeight: '800', color: color.text },
  sub: { fontSize: 13, color: color.muted },
  stats: { marginTop: 12, flexDirection: 'row', gap: 10 },
  stat: { flex: 1, gap: 4, paddingVertical: 16, paddingHorizontal: 18 },
  statLabel: { fontSize: 12, color: color.subtle },
  statValue: { fontSize: 22, fontWeight: '800', color: color.text },
  section: { marginTop: 24, marginBottom: 10, fontSize: 18, fontWeight: '800', color: color.text },
  topLine: { position: 'absolute', left: 0, right: 0, top: 0 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 15 },
  rowText: { flex: 1, gap: 2 },
  rowLabel: { fontSize: 15, fontWeight: '600', color: color.text },
  rowSub: { fontSize: 12, color: color.muted },
  rowRight: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  rowValue: { fontSize: 14, color: color.muted },
  danger: { marginTop: 12, minHeight: 54 },
  links: { marginTop: 20, flexDirection: 'row', flexWrap: 'wrap', columnGap: 16, rowGap: 4, justifyContent: 'center' },
  link: { fontSize: 13, color: color.muted, paddingVertical: 8 },
  underline: { textDecorationLine: 'underline' },
});
