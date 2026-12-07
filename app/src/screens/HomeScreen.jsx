import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { createRoom, getRoom } from '../api/endpoints';
import { listRooms } from '../api/roomList';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import PhotoBox from '../components/PhotoBox';
import Snow from '../components/Snow';
import TabBar from '../components/TabBar';
import Svg, { Path, SvgXml } from 'react-native-svg';
import { HOME_ALLEY } from '../art/drawings';
import { DEMO_MODE } from '../config';
import { clearPendingInvite, loadPendingInvite } from '../invite/pendingInvite';
import { albumStatus, getLinking } from '../rooms/linkingMock';
import { myPhoto, readLinking, recapItems } from '../rooms/linkingView';
import { addRoom, getRooms, removeRoom } from '../rooms/roomStore';
import { color, font, space } from '../theme';

// 02 홈(앨범 없음) / 08 앨범 목록
// 실제 모드는 서버에 가입한 방을, 예시 모드는 휴대폰에 저장한 방을 보여 줘요.
// 앨범이 없으면 02 빈 화면, 있으면 08 목록이에요. 앨범을 누르면 진행 단계에 맞는 화면으로 가요.
function serverAlbumStatus(room) {
  if (room.members.length < room.capacity) return { icon: 'wait', meta: '친구를 기다리는 중', route: 'Room' };
  if (room.status === 'analysis_failed' || room.status === 'no_candidates') {
    return { route: 'Empty', params: { kind: room.status } };
  }
  if (room.members.find((member) => member.is_me)?.submission_status === 'pending') {
    return { icon: 'wait', meta: '사진 고르는 중', route: 'Select' };
  }
  if (room.status === 'awaiting_submission') return { icon: 'wait', meta: '친구가 사진을 고르는 중', route: 'Status' };
  if (room.status === 'analyzing') return { icon: 'busy', meta: '분석 중', route: 'Status' };
  if (room.status === 'recap_ready') return { icon: 'done', meta: '회고 완성', route: 'AlbumDetail', done: true };
  return { icon: 'busy', meta: '후보 확인', route: 'Status' };
}

async function loadAlbums() {
  const saved = DEMO_MODE ? await getRooms() : await listRooms();
  const now = Date.now();
  const albums = await Promise.all(
    saved.map(async (savedRoom) => {
      const { id } = savedRoom;
      try {
        const [room, data] = DEMO_MODE ? await Promise.all([getRoom(id), getLinking(id)]) : [savedRoom, null];
        const status = DEMO_MODE ? albumStatus(room, data, now) : serverAlbumStatus(room);
        const me = room.members.find((m) => m.is_me);
        const others = room.members.filter((m) => !m.is_me);
        const names = [me?.nickname, ...others.map((m) => m.nickname)].filter(Boolean);
        // 표지는 둘 다 「맞아요」 한 순간만 써요. 아직 확정 전이면 빈 자리로 둬요.
        const linked = data || (room.status === 'recap_ready' ? await readLinking(room).catch(() => null) : null);
        const moments = linked ? recapItems(linked, now) : [];
        return { id, room, status, names, covers: moments.map((m) => myPhoto(m).preview_url) };
      } catch (error) {
        // 서버에서 없어진 방은 목록에서 지워요.
        if (error.code === 'room_not_found' || error.code === 'not_room_member') await removeRoom(id);
        return null;
      }
    }),
  );
  return albums.filter(Boolean);
}

// 와이어프레임 08의 앨범 표지: 반투명 폴더에 사진 3장이 살짝 기울어져 꽂혀 있고,
// 폴더 왼쪽 아래에 사람, 오른쪽 아래에 상태 아이콘이 있어요. 사진이 없으면 회색 칸이에요.
function StatusIcon({ icon }) {
  if (icon === 'done') {
    return (
      <View style={[styles.icon, styles.iconRing]}>
        <Text style={styles.iconCheck}>✓</Text>
      </View>
    );
  }
  if (icon === 'busy') return <View style={[styles.icon, styles.iconArc]} />;
  if (icon === 'wait') {
    return (
      <View style={[styles.icon, styles.iconRing]}>
        <View style={styles.handUp} />
        <View style={styles.handSide} />
      </View>
    );
  }
  return null;
}

function AlbumCover({ covers, names, icon }) {
  return (
    <View style={styles.cover} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <View style={styles.back} />
      <PhotoBox uri={covers[0]} radius={6} style={[styles.card, styles.cardLeft]} />
      <PhotoBox uri={covers[2]} radius={6} style={[styles.card, styles.cardRight]} />
      <PhotoBox uri={covers[1]} radius={6} style={[styles.card, styles.cardMid]} />
      <View style={styles.tab} />
      <View style={styles.front}>
        <View style={styles.people}>
          {names.slice(0, 3).map((n) => (
            <View key={n} style={styles.personRing}>
              <Avatar name={n} size={24} />
            </View>
          ))}
        </View>
        <StatusIcon icon={icon} />
      </View>
    </View>
  );
}

export default function HomeScreen({ navigation }) {
  const [albums, setAlbums] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const refreshAlbums = useCallback(async (active = () => true) => {
    setMessage('');
    try {
      const results = await loadAlbums();
      if (active()) setAlbums(results);
    } catch (error) {
      if (active()) setMessage(error.message || '앨범 목록을 불러오지 못했어요.');
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      let active = true;
      refreshAlbums(() => active);
      // 초대 링크를 연 뒤 기존 계정으로 로그인하면 프로필 화면을 거치지 않고 홈으로 와요.
      // 그때 기억해 둔 초대가 있으면 초대 화면을 다시 열어 그 방으로 들어갈 수 있게 해요.
      loadPendingInvite().then(async (invite) => {
        if (!invite?.code) return;
        await clearPendingInvite();
        navigation.navigate('Invite', { code: invite.code });
      });
      return () => { active = false; };
    }, [navigation, refreshAlbums]),
  );

  const newRoom = async () => {
    if (busy) return;
    setBusy(true);
    setMessage('');
    try {
      const room = await createRoom();
      await addRoom(room);
      setBusy(false);
      navigation.navigate('Room', { roomId: room.id, room });
    } catch (error) {
      setMessage(error.message || '방을 만들지 못했어요. 다시 시도해 주세요.');
      setBusy(false);
    }
  };

  const open = (album) => navigation.navigate(album.status.route, { roomId: album.id, ...(album.status.params || {}) });

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <Snow />
      <View style={styles.top}>
        {__DEV__ ? <Button label="화면 목록" variant="text" onPress={() => navigation.navigate('DevMenu')} /> : null}
        <Pressable accessibilityRole="button" accessibilityLabel="새 앨범" onPress={() => navigation.navigate('JoinCode')} style={styles.plus}>
          <Svg width={18} height={18} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={2.4} strokeLinecap="round">
            <Path d="M11.9 5.3 C11.9 5.7 11.8 7.1 11.8 7.9 C11.8 8.8 11.7 9.6 11.8 10.4 C11.8 11.3 12.3 12.3 12.3 13.2 C12.3 14.2 12.1 15.2 12.0 16.2 C12.0 17.1 11.9 18.5 11.9 19.0" />
            <Path d="M5.0 11.8 C5.4 11.9 6.7 12.1 7.6 12.2 C8.5 12.2 9.3 12.1 10.3 12.0 C11.3 11.9 12.7 11.7 13.7 11.8 C14.6 11.8 15.4 12.1 16.2 12.1 C17.1 12.2 18.3 12.0 18.7 12.0" />
          </Svg>
        </Pressable>
      </View>
      <Text accessibilityRole="header" style={styles.title}>앨범</Text>

      {albums === null && message ? (
        <View style={styles.empty}>
          <FormMessage>{message}</FormMessage>
          <Button label="다시 불러오기" onPress={() => refreshAlbums()} />
        </View>
      ) : albums === null ? (
        <ActivityIndicator style={styles.loading} color={color.text} />
      ) : albums.length === 0 ? (
        <View style={styles.empty}>
          <View style={styles.illust} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
            <SvgXml xml={HOME_ALLEY} width={326} height={183} />
          </View>
          <Text style={styles.emptyTitle}>아직 앨범이 없어요</Text>
          <Text style={styles.emptyBody}>친구와 방을 만들고 같이 보낸 날 사진을 고르면{'\n'}첫 앨범이 생겨요.</Text>
          <View style={styles.actions}>
            <Button label={busy ? '방을 만드는 중' : '새 방 만들기'} onPress={newRoom} disabled={busy} style={styles.action} />
            <Button label="초대 코드로 참여" variant="secondary" onPress={() => navigation.navigate('JoinCode', { focusCode: true })} style={styles.action} />
          </View>
          <FormMessage>{message}</FormMessage>
        </View>
      ) : (
        <ScrollView contentContainerStyle={styles.list}>
          <Text accessibilityRole="header" style={styles.section}>함께 만든 앨범 ›</Text>
          <View style={styles.grid}>
            {albums.map((album) => (
              <Pressable
                key={album.id}
                accessibilityRole="button"
                accessibilityLabel={[album.names.join(' & '), album.status.meta].filter(Boolean).join(', ')}
                onPress={() => open(album)}
                style={styles.album}
              >
                <AlbumCover covers={album.covers} names={album.names} icon={album.status.icon} />
                <Text style={styles.albumName} numberOfLines={1}>{album.names.join(' & ') || '새 앨범'}</Text>
                <Text style={styles.albumMeta} numberOfLines={1}>{album.status.meta}</Text>
              </Pressable>
            ))}
          </View>
        </ScrollView>
      )}

      <TabBar navigation={navigation} current="Home" />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  top: { flexDirection: 'row', justifyContent: 'flex-end', alignItems: 'center', gap: 10, paddingTop: space.md, paddingHorizontal: 20 },
  plus: { width: 44, height: 44, borderRadius: 22, backgroundColor: '#F2F2F7', alignItems: 'center', justifyContent: 'center' },
  title: { marginTop: 6, marginHorizontal: 20, fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  loading: { marginTop: 80 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 32, paddingBottom: 120 },
  illust: { width: 326, height: 183, marginBottom: -12 },
  emptyTitle: { marginTop: space.lg, marginBottom: space.sm, fontSize: 22, fontWeight: '800', letterSpacing: -0.5, color: color.text },
  emptyBody: { ...font.body, lineHeight: 24, color: color.muted, textAlign: 'center' },
  actions: { alignSelf: 'stretch', gap: 10, marginTop: 28 },
  action: { minHeight: 54 },
  list: { paddingHorizontal: 20, paddingTop: 22, paddingBottom: 140 },
  section: { fontSize: 20, fontWeight: '700', color: color.text, marginBottom: 14 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 16, rowGap: 22 },
  album: { width: '47%', gap: 2 },
  cover: { height: 132, marginBottom: 8 },
  back: { position: 'absolute', left: 8, right: 8, top: 20, height: 70, borderRadius: 12, backgroundColor: '#E9E9EE' },
  card: { position: 'absolute', borderWidth: 2.5, borderColor: '#FFFFFF', shadowColor: '#000', shadowOpacity: 0.1, shadowRadius: 3, shadowOffset: { width: 0, height: 1 } },
  cardLeft: { left: 10, top: 30, width: 46, height: 56, transform: [{ rotate: '-10deg' }] },
  cardRight: { right: 10, top: 26, width: 46, height: 56, transform: [{ rotate: '9deg' }] },
  cardMid: { left: '50%', top: 4, width: 50, height: 60, marginLeft: -25 },
  tab: { position: 'absolute', left: 0, width: '44%', bottom: 82, height: 14, borderTopLeftRadius: 10, borderTopRightRadius: 10, backgroundColor: 'rgba(246,246,248,0.82)' },
  front: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    height: 82,
    borderTopRightRadius: 14,
    borderBottomLeftRadius: 14,
    borderBottomRightRadius: 14,
    backgroundColor: 'rgba(246,246,248,0.82)',
    flexDirection: 'row',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    paddingVertical: 10,
    paddingHorizontal: 12,
    shadowColor: '#000',
    shadowOpacity: 0.06,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 6 },
  },
  people: { flexDirection: 'row' },
  personRing: { marginRight: -6, borderRadius: 14, borderWidth: 2, borderColor: '#F6F6F8' },
  icon: { width: 18, height: 18, borderRadius: 9, alignItems: 'center', justifyContent: 'center', marginBottom: 3 },
  iconRing: { borderWidth: 2, borderColor: color.text },
  iconCheck: { fontSize: 9, fontWeight: '900', color: color.text, marginTop: -1 },
  iconArc: { borderWidth: 2, borderColor: color.text, borderLeftColor: 'transparent', transform: [{ rotate: '45deg' }] },
  handUp: { position: 'absolute', left: 6, top: 2.5, width: 2, height: 5, borderRadius: 1, backgroundColor: color.text },
  handSide: { position: 'absolute', left: 6.5, top: 6.5, width: 4, height: 2, borderRadius: 1, backgroundColor: color.text },
  albumName: { fontSize: 15, fontWeight: '600', color: color.text },
  albumMeta: { minHeight: 18, fontSize: 13, color: '#6C6C70' },
});
