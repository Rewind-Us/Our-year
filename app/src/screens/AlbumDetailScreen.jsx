import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Avatar from '../components/Avatar';
import Header from '../components/Header';
import PhotoBox from '../components/PhotoBox';
import { friendPhoto, formatWhen, myPhoto, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color, radius, space } from '../theme';

// 08.5 앨범 상세
// 회고가 완성된 앨범이에요. 이어북 재생, 같이 보낸 순간 목록, 공유와 옵션(08.6)이 있어요.
export default function AlbumDetailScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { room, data, now, myName, friendName } = useLinking(roomId, { poll: true });
  const moments = data ? recapItems(data, now) : [];
  const year = new Date().getFullYear();
  const names = room ? room.members.map((m) => m.nickname).filter(Boolean) : [myName, friendName];

  const iconButton = (label, text, onPress) => (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={styles.icon}>
      <Text style={styles.iconText}>{text}</Text>
    </Pressable>
  );

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <Header
        onBack={() => navigation.reset({ index: 0, routes: [{ name: 'Home' }] })}
        right={
          <View style={styles.actions}>
            {iconButton('공유', '⤴', () => navigation.navigate('Export', { roomId, from: 'album' }))}
            {iconButton('앨범 옵션', '···', () => navigation.navigate('AlbumMenu', { roomId }))}
          </View>
        }
      />
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrow}>{year}, {moments.length}개의 순간</Text>
        <Text accessibilityRole="header" style={styles.title}>{myName} & {friendName}</Text>
        <View style={styles.members}>
          <View style={styles.avatars}>
            {names.map((n) => <Avatar key={n} name={n} size={28} />)}
          </View>
          <Text style={styles.membersText}>{names.join(', ')}, {names.length}명</Text>
        </View>

        <Pressable accessibilityRole="button" accessibilityLabel={`${year}년 이어북 만들기`} onPress={() => navigation.navigate('Yearbook', { roomId })} style={styles.yearbook}>
          <View style={styles.yearbookThumb}><Text style={styles.yearbookPlay}>▶</Text></View>
          <View style={styles.yearbookText}>
            <Text style={styles.yearbookTitle}>이어북 만들기</Text>
            <Text style={styles.yearbookSub}>올해 사진에서 달마다 한 장을 골라요</Text>
          </View>
          <Text style={styles.chevron}>›</Text>
        </Pressable>

        <View style={styles.sectionRow}>
          <Text style={styles.section}>같이 보낸 순간</Text>
          <Text style={styles.sectionCount}>{moments.length}개</Text>
        </View>
        {moments.map((m) => (
          <Pressable key={m.candidate_id} accessibilityRole="button" onPress={() => navigation.navigate('Recap', { roomId })} style={styles.moment}>
            <View style={styles.pair}>
              <PhotoBox uri={myPhoto(m).preview_url} style={styles.photo} radius={14} />
              <PhotoBox uri={friendPhoto(m)?.preview_url} style={styles.photo} radius={14} label={`${friendName}의 사진`} />
            </View>
            <View style={styles.pair}>
              <Text style={styles.caption}>{myName}의 시선</Text>
              <Text style={styles.caption}>{friendName}의 시선</Text>
            </View>
            <Text style={styles.when}>{formatWhen(myPhoto(m).captured_at)}</Text>
          </Pressable>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  actions: { flexDirection: 'row', gap: 8 },
  icon: { width: 40, height: 40, borderRadius: 20, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  iconText: { fontSize: 16, fontWeight: '800', color: color.text },
  content: { paddingHorizontal: space.lg, paddingBottom: 40 },
  eyebrow: { fontSize: 15, color: color.muted, marginTop: 8 },
  title: { fontSize: 32, fontWeight: '800', letterSpacing: -1, color: color.text },
  members: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 10 },
  avatars: { flexDirection: 'row', gap: 2 },
  membersText: { fontSize: 13, color: color.muted },
  yearbook: { marginTop: 20, flexDirection: 'row', alignItems: 'center', gap: 14, padding: 14, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text },
  yearbookThumb: { width: 52, height: 68, borderRadius: 12, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  yearbookPlay: { fontSize: 16, color: color.text },
  yearbookText: { flex: 1, gap: 2 },
  yearbookTitle: { fontSize: 16, fontWeight: '800', color: color.text },
  yearbookSub: { fontSize: 13, color: color.muted },
  chevron: { fontSize: 22, color: '#AEAEB2' },
  sectionRow: { flexDirection: 'row', alignItems: 'baseline', gap: 6, marginTop: 26, marginBottom: 10 },
  section: { fontSize: 18, fontWeight: '800', color: color.text },
  sectionCount: { fontSize: 14, color: color.muted },
  moment: { marginBottom: 16, gap: 6 },
  pair: { flexDirection: 'row', gap: 6 },
  photo: { flex: 1, height: 150 },
  caption: { flex: 1, fontSize: 12, color: color.muted },
  when: { fontSize: 15, fontWeight: '700', color: color.text },
});
