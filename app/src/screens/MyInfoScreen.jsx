import { useFocusEffect } from '@react-navigation/native';
import { Image } from 'expo-image';
import { useCallback, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { listRooms } from '../api/roomList';
import { useAuth } from '../auth/AuthProvider';
import { DEMO_MODE } from '../config';
import Avatar from '../components/Avatar';
import ConfirmDialog from '../components/ConfirmDialog';
import TabBar from '../components/TabBar';
import { getProfilePhoto } from '../profile/profilePhoto';
import { clearLinking } from '../rooms/linkingMock';
import { candidateItems, loadLinking, readLinking, recapItems } from '../rooms/linkingView';
import { getRooms } from '../rooms/roomStore';
import { color, radius, space } from '../theme';
import { comingSoon } from '../utils/comingSoon';
import { openPolicy } from '../utils/policyLinks';

// 10 내정보
// 프로필, 숫자(앨범, 같이 보낸 순간), 내 사진과 데이터 관리, 약관, 로그아웃, 탈퇴.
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

  useFocusEffect(
    useCallback(() => {
      loadStats().then(setStats).catch(() => {});
      getProfilePhoto().then(setPhoto);
    }, []),
  );

  const deleteAll = async () => {
    if (!DEMO_MODE) {
      setConfirm(null);
      comingSoon('서버에 올린 사진의 삭제는 아직 준비 중이에요.');
      return;
    }
    const rooms = await getRooms();
    await Promise.all(rooms.map((r) => clearLinking(r.id)));
    setConfirm(null);
    setStats(await loadStats());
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
      <ScrollView contentContainerStyle={styles.content}>
        <Text accessibilityRole="header" style={styles.title}>내정보</Text>
        <Pressable accessibilityRole="button" onPress={() => navigation.navigate('ProfileEdit')} style={styles.profile}>
          {photo ? <Image source={{ uri: photo }} style={styles.photo} contentFit="cover" /> : <Avatar name={name} size={56} />}
          <View style={styles.profileText}>
            <Text style={styles.name}>{name}</Text>
            <Text style={styles.sub}>프로필 사진, 닉네임 수정</Text>
          </View>
          <Text style={styles.chevron}>›</Text>
        </Pressable>

        <View style={styles.stats}>
          {[['앨범', stats.albums], ['같이 보낸 순간', stats.moments]].map(([label, value], i) => (
            <View key={label} style={[styles.stat, i > 0 && styles.statLine]}>
              <Text style={styles.statLabel}>{label}</Text>
              <Text style={styles.statValue}>{value}</Text>
            </View>
          ))}
        </View>

        <Text style={styles.section}>내 사진과 데이터</Text>
        <View style={styles.box}>
          {rows.map((r) => (
            <Pressable key={r.label} accessibilityRole="button" onPress={r.onPress} style={[styles.row, styles.rowLine]}>
              <View style={styles.rowText}>
                <Text style={styles.rowLabel}>{r.label}</Text>
                {r.sub ? <Text style={styles.rowSub}>{r.sub}</Text> : null}
              </View>
              <Text style={styles.rowValue}>{r.value} ›</Text>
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

        <Pressable accessibilityRole="button" onPress={() => setConfirm('delete')} style={styles.danger}>
          <Text style={styles.dangerText}>올린 사진 모두 삭제</Text>
        </Pressable>

        <View style={styles.links}>
          <Text accessibilityRole="link" style={styles.link} onPress={() => openPolicy('terms').catch((error) => comingSoon(error.message))}>이용약관</Text>
          <Text accessibilityRole="link" style={styles.link} onPress={() => openPolicy('privacy').catch((error) => comingSoon(error.message))}>개인정보 처리방침</Text>
          <Text accessibilityRole="link" style={styles.link} onPress={signOut}>로그아웃</Text>
          <Text accessibilityRole="link" style={styles.link} onPress={() => setConfirm('withdraw')}>탈퇴하기</Text>
        </View>
      </ScrollView>
      <TabBar navigation={navigation} current="MyInfo" />
      <ConfirmDialog
        visible={confirm !== null}
        title={confirm === 'withdraw' ? '탈퇴할까요?' : '올린 사진을 모두 삭제할까요?'}
        body="[지워지는 범위, 보관 정책 합의 후]"
        okLabel={confirm === 'withdraw' ? '탈퇴' : '모두 삭제'}
        onOk={() => {
          if (confirm === 'withdraw') {
            setConfirm(null);
            comingSoon('탈퇴는 서버 API가 생기면 붙여요.');
          } else {
            deleteAll();
          }
        }}
        onCancel={() => setConfirm(null)}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  content: { paddingHorizontal: space.lg, paddingTop: space.lg, paddingBottom: 140 },
  title: { fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  profile: { marginTop: 18, flexDirection: 'row', alignItems: 'center', gap: 14, padding: 16, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text },
  photo: { width: 56, height: 56, borderRadius: 28 },
  profileText: { flex: 1, gap: 2 },
  name: { fontSize: 18, fontWeight: '800', color: color.text },
  sub: { fontSize: 13, color: color.muted },
  chevron: { fontSize: 22, color: '#AEAEB2' },
  stats: { marginTop: 12, flexDirection: 'row', borderRadius: radius.card, backgroundColor: color.soft, paddingVertical: 16 },
  stat: { flex: 1, alignItems: 'center', gap: 4 },
  statLine: { borderLeftWidth: 1, borderLeftColor: '#D0D0D0' },
  statLabel: { fontSize: 12, color: color.muted },
  statValue: { fontSize: 20, fontWeight: '800', color: color.text },
  section: { marginTop: 26, marginBottom: 10, fontSize: 16, fontWeight: '800', color: color.text },
  box: { borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text, paddingHorizontal: 18 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 14 },
  rowLine: { borderBottomWidth: 1, borderBottomColor: color.line },
  rowText: { flex: 1, gap: 2 },
  rowLabel: { fontSize: 15, fontWeight: '600', color: color.text },
  rowSub: { fontSize: 12, color: color.muted },
  rowValue: { fontSize: 14, color: color.muted },
  danger: { marginTop: 14, height: 52, borderRadius: 26, borderWidth: 1.5, borderColor: color.text, alignItems: 'center', justifyContent: 'center' },
  dangerText: { fontSize: 15, fontWeight: '700', color: color.text },
  links: { marginTop: 22, flexDirection: 'row', flexWrap: 'wrap', gap: 16, justifyContent: 'center' },
  link: { fontSize: 13, color: color.muted, textDecorationLine: 'underline', paddingVertical: 6 },
});
