import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Avatar from '../components/Avatar';
import Button from '../components/Button';
import Header from '../components/Header';
import PhotoBox from '../components/PhotoBox';
import SketchCard from '../components/SketchCard';
import Snow from '../components/Snow';
import { TARGET_YEAR } from '../config';
import { CARD_WIDTH } from '../photos/sizedSource';
import { friendPhoto, formatWhen, myPhoto, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color } from '../theme';

// 08.5 앨범 상세
// 회고가 완성된 앨범이에요. 이어북 재생, 같이 보낸 순간 목록, 옵션(08.6)이 있어요.
export default function AlbumDetailScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { room, data, now, myName, friendName } = useLinking(roomId, { poll: true });
  const moments = data ? recapItems(data, now) : [];
  const year = TARGET_YEAR;
  const names = room ? room.members.map((m) => m.nickname).filter(Boolean) : [myName, friendName];
  // 친구가 앨범을 나갔으면 내 사진만 남아요(12/10 결정). 친구 사진 자리에 그 사실을 적어요.
  const gone = Boolean(room?.partner_left);
  const friendLabel = gone ? '친구가 나갔어요' : `${friendName}의 사진`;

  const iconButton = (label, icon, onPress) => (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={styles.icon}>
      {icon}
    </Pressable>
  );
  const shareIcon = (
    <Svg width={20} height={20} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <Path d="M12 3v12M8 7l4-4 4 4M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7" />
    </Svg>
  );

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <Snow />
      <Header
        onBack={() => navigation.reset({ index: 0, routes: [{ name: 'Home' }] })}
        right={
          <View style={styles.actions}>
            {iconButton('앨범 공유', shareIcon, () => navigation.navigate('Export', { roomId, from: 'album' }))}
            <AlbumOptionsButton roomId={roomId} style={styles.icon} />
          </View>
        }
      />
      {/* 순간이 많아도 화면 가까이에 있는 사진만 불러와요(KAN-144). */}
      <FlatList
        data={moments}
        keyExtractor={(m) => m.candidate_id}
        contentContainerStyle={styles.content}
        initialNumToRender={3}
        maxToRenderPerBatch={4}
        windowSize={5}
        ListHeaderComponent={
          <>
            <Text style={styles.eyebrow}>{year}, {moments.length}개의 순간</Text>
            <Text accessibilityRole="header" style={styles.title}>{myName} & {friendName}</Text>
            <View style={styles.members}>
              <View style={styles.avatars}>
                {names.map((n) => (
                  <View key={n} style={styles.ring}>
                    <Avatar name={n} size={30} />
                  </View>
                ))}
              </View>
              <Text style={styles.membersText}>{names.join(', ')}, {names.length}명</Text>
              {gone ? <Text style={styles.membersText}>친구가 앨범을 나갔어요</Text> : null}
            </View>

            {/* 캔버스 08.5: 03, 05, 07.5와 같은 흰 버튼(KAN-76) */}
            <Button label="이어북 만들기" variant="secondary" onPress={() => navigation.navigate('Yearbook', { roomId })} style={styles.yearbook} />

            <View style={styles.sectionRow}>
              <Text style={styles.section}>같이 보낸 순간</Text>
              <Text style={styles.sectionCount}>{moments.length}개</Text>
            </View>
          </>
        }
        renderItem={({ item: m }) => (
          <Pressable accessibilityRole="button" onPress={() => navigation.navigate('Recap', { roomId })}>
            <SketchCard style={styles.moment}>
              <View style={styles.pair}>
                <PhotoBox uri={myPhoto(m).preview_url} width={CARD_WIDTH} radius={0} style={[styles.photo, styles.photoLeft]} />
                <PhotoBox uri={friendPhoto(m)?.preview_url} width={CARD_WIDTH} radius={0} style={[styles.photo, styles.photoRight]} label={friendLabel} />
              </View>
              <View style={styles.pair}>
                <Text style={styles.caption}>{myName}의 시선</Text>
                <Text style={styles.caption}>{friendName}의 시선</Text>
              </View>
              <Text style={styles.when}>{formatWhen(myPhoto(m).captured_at)}</Text>
            </SketchCard>
          </Pressable>
        )}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  actions: { flexDirection: 'row', gap: 8 },
  icon: { width: 44, height: 44, borderRadius: 22, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  content: { paddingHorizontal: 20, paddingBottom: 28 },
  eyebrow: { fontSize: 15, color: color.muted, marginTop: 8, marginBottom: 4 },
  title: { fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  members: { flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 12 },
  avatars: { flexDirection: 'row' },
  ring: { marginRight: -8, borderRadius: 17, borderWidth: 2, borderColor: color.background },
  membersText: { marginLeft: 8, fontSize: 14, color: color.muted },
  yearbook: { marginTop: 18 },
  sectionRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginTop: 26, marginBottom: 10 },
  section: { fontSize: 20, fontWeight: '800', color: color.text },
  sectionCount: { fontSize: 14, color: color.muted },
  moment: { marginBottom: 18, paddingTop: 10, paddingHorizontal: 10, paddingBottom: 14, gap: 8 },
  pair: { flexDirection: 'row', gap: 3 },
  photo: { flex: 1, height: 200 },
  photoLeft: { borderTopLeftRadius: 18, borderBottomLeftRadius: 18, borderTopRightRadius: 4, borderBottomRightRadius: 4 },
  photoRight: { borderTopRightRadius: 18, borderBottomRightRadius: 18, borderTopLeftRadius: 4, borderBottomLeftRadius: 4 },
  caption: { flex: 1, fontSize: 12, color: color.muted },
  when: { fontSize: 16, fontWeight: '800', color: color.text },
});
