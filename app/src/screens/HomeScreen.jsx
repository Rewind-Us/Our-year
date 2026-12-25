import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { createRoom, getRoom } from '../api/endpoints';
import { listRooms } from '../api/roomList';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import PhotoBox from '../components/PhotoBox';
import Snow from '../components/Snow';
import TabBar from '../components/TabBar';
import Svg, { Circle, Path, SvgXml } from 'react-native-svg';
import { ALBUM_BOX, HOME_ALLEY } from '../art/drawings';
import { CHEVRON } from '../art/icons';
import Icon from '../components/Icon';
import { DEMO_MODE } from '../config';
import { COVER_WIDTH } from '../photos/sizedSource';
import { clearPendingInvite, loadPendingInvite } from '../invite/pendingInvite';
import { albumStatus, getLinking } from '../rooms/linkingMock';
import { myPhoto, readLinking, recapItems } from '../rooms/linkingView';
import { shouldAskNotifications } from '../push/pushTokens';
import { addRoom, getRooms, removeRoom } from '../rooms/roomStore';
import { color, font, space } from '../theme';

// 02 홈(앨범 없음) / 08 앨범 목록
// 실제 모드는 서버에 가입한 방을, 예시 모드는 휴대폰에 저장한 방을 보여 줘요.
// 앨범이 없으면 02 빈 화면, 있으면 08 목록이에요. 앨범을 누르면 진행 단계에 맞는 화면으로 가요.
function serverAlbumStatus(room) {
  // 친구가 앨범을 나간 방은 보기만 할 수 있어요. 남은 회고 카드(내 사진만)를 앨범에서 봐요(12/10 결정).
  if (room.partner_left) {
    return { icon: 'done', meta: '친구가 나간 앨범', route: 'AlbumDetail', done: room.status === 'recap_ready' };
  }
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
        // 서버 모드도 회고가 완성된 앨범은 순간 수를 보여 줘요.
        const meta = status.done && linked ? `${moments.length}개의 순간` : status.meta;
        return { id, room, status: { ...status, meta }, names, covers: moments.map((m) => myPhoto(m).preview_url) };
      } catch (error) {
        // 서버에서 없어진 방은 목록에서 지워요.
        if (error.code === 'room_not_found' || error.code === 'not_room_member') await removeRoom(id);
        return null;
      }
    }),
  );
  return albums.filter(Boolean);
}

// 08 앨범 표지: 손그림 상자에 사진 세 장이 꽂혀 있고, 오른쪽 아래에 상태 아이콘이 있어요.
// 둘 다 「맞아요」한 사진이 있으면 사진 칸에 넣고, 없으면 회색 칸이에요.
// 사진은 그림 밖의 사진 칸(PhotoBox)으로 겹쳐 그려요. 그림 안 이미지로는 아이폰 사진첩 주소(ph://)를 못 읽어요.
const BOX = { w: 168, h: 132 };
const TONES = { tone1: '#EDEDED', tone2: '#F3F3F3', tone3: '#EBEBEB' };
// 사진 칸이 그림 안에서 차지하는 자리예요(가운데, 크기, 기울기). 왼쪽, 가운데, 오른쪽이 표지 1, 2, 3번째 사진이에요.
const SLOTS = {
  tone1: { cover: 0, cx: 43.9, cy: 57.0, w: 41.5, h: 51.5, rot: -11.5 },
  tone2: { cover: 1, cx: 83.9, cy: 38.9, w: 45.5, h: 55.5, rot: -2.1 },
  tone3: { cover: 2, cx: 123.9, cy: 55.1, w: 41.5, h: 51, rot: 10.1 },
};
const STATUS_PATHS = {
  done: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12l3 3 5-6',
  busy: 'M12 3a9 9 0 1 1-9 9',
  wait: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2',
};

function BoxLayer({ items }) {
  return (
    <View pointerEvents="none" style={styles.coverLayer}>
      <Svg viewBox={`0 0 ${BOX.w} ${BOX.h}`} width="100%" height="100%" style={styles.coverSvg}>
        {items.map(({ e, i, hollow }) => {
          const common = { stroke: e.stroke, strokeWidth: Number(e['stroke-width']), strokeLinecap: 'round', strokeLinejoin: 'round' };
          if (e.tag === 'circle') return <Circle key={i} cx={e.cx} cy={e.cy} r={e.r} fill="none" {...common} />;
          const fill = hollow ? 'none' : TONES[e.fill] || e.fill || 'none';
          return <Path key={i} d={e.d} fill={fill} {...common} />;
        })}
      </Svg>
    </View>
  );
}

function AlbumCover({ covers, icon }) {
  const [width, setWidth] = useState(0);
  const scale = Math.min(width / BOX.w, 1);
  const left = (width - BOX.w * scale) / 2;
  const top = (BOX.h - BOX.h * scale) / 2;
  const layers = [];
  let run = [];
  ALBUM_BOX.forEach((e, i) => {
    const slot = SLOTS[e.fill];
    const uri = slot ? covers[slot.cover] : null;
    // 가운데 사진 칸 위의 산과 해는 빈 칸일 때만 그려요.
    if (covers[1] && (e.name === 'mountain' || e.name === 'sun')) return;
    if (uri) {
      if (run.length) layers.push(<BoxLayer key={`l${i}`} items={run} />);
      run = [];
      layers.push(
        <PhotoBox
          key={`p${i}`}
          uri={uri}
          width={COVER_WIDTH}
          radius={3 * scale}
          style={[styles.coverPhoto, {
            left: left + (slot.cx - slot.w / 2) * scale,
            top: top + (slot.cy - slot.h / 2) * scale,
            width: slot.w * scale,
            height: slot.h * scale,
            transform: [{ rotate: `${slot.rot}deg` }],
          }]}
        />,
      );
      run.push({ e, i, hollow: true });
    } else {
      run.push({ e, i });
    }
  });
  if (run.length) layers.push(<BoxLayer key="last" items={run} />);
  return (
    <View
      style={styles.cover}
      onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      {width ? layers : null}
      {STATUS_PATHS[icon] ? (
        <Svg width={18} height={18} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" style={styles.status}>
          <Path d={STATUS_PATHS[icon]} />
        </Svg>
      ) : null}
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
      const ask = await shouldAskNotifications();
      setBusy(false);
      // 방을 만든 직후에 친구 입장 알림을 받을지 물어요(1.1). 이미 정했으면 바로 방으로 가요.
      if (ask) navigation.navigate('Notify', { roomId: room.id, room, after: 'room' });
      else navigation.navigate('Room', { roomId: room.id, room });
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
      {/* 1.1부터 측정용 빌드가 아니어도 이어북 입구를 보여 줘요. 친구 없이 내 사진으로 먼저 만들 수 있어요. */}
      {/* 앨범이 없을 때는 아래 「혼자 이어북 먼저 만들기」가 있어서 숨겨요. */}
      {albums?.length ? (
        <View style={styles.yearbook}>
          <Button label="내 이어북" variant="secondary" onPress={() => navigation.navigate('Yearbook')} />
        </View>
      ) : null}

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
            <Button label="혼자 이어북 먼저 만들기" variant="text" onPress={() => navigation.navigate('Yearbook')} style={styles.action} />
          </View>
          <FormMessage>{message}</FormMessage>
        </View>
      ) : (
        <ScrollView contentContainerStyle={styles.list}>
          <View style={styles.sectionRow}>
            <Text accessibilityRole="header" style={styles.section}>함께 만든 앨범</Text>
            <Icon paths={CHEVRON} size={16} stroke="#6C6C70" strokeWidth={2.6} />
          </View>
          <View style={styles.grid}>
            {albums.map((album) => (
              <Pressable
                key={album.id}
                accessibilityRole="button"
                accessibilityLabel={[album.names.join(' & '), album.status.meta].filter(Boolean).join(', ')}
                onPress={() => open(album)}
                style={styles.album}
              >
                <AlbumCover covers={album.covers} icon={album.status.icon} />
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
  yearbook: { marginTop: 12, marginHorizontal: 20 },
  title: { marginTop: 6, marginHorizontal: 20, fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  loading: { marginTop: 80 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 32, paddingBottom: 120 },
  illust: { width: 326, height: 183, marginBottom: -12 },
  emptyTitle: { marginTop: space.lg, marginBottom: space.sm, fontSize: 22, fontWeight: '800', letterSpacing: -0.5, color: color.text },
  emptyBody: { ...font.body, lineHeight: 24, color: color.muted, textAlign: 'center' },
  actions: { alignSelf: 'stretch', gap: 10, marginTop: 28 },
  action: { minHeight: 54 },
  list: { paddingHorizontal: 20, paddingTop: 22, paddingBottom: 140 },
  sectionRow: { flexDirection: 'row', alignItems: 'center', gap: 4, marginBottom: 14 },
  section: { fontSize: 20, fontWeight: '700', color: color.text },
  grid: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 16, rowGap: 22 },
  album: { width: '47%', gap: 2 },
  cover: { height: 132, marginBottom: 8 },
  coverLayer: { ...StyleSheet.absoluteFill },
  coverSvg: { overflow: 'visible' },
  coverPhoto: { position: 'absolute' },
  status: { position: 'absolute', right: 12, bottom: 10 },
  albumName: { fontSize: 15, fontWeight: '600', color: color.text },
  albumMeta: { minHeight: 18, fontSize: 13, color: '#6C6C70' },
});
