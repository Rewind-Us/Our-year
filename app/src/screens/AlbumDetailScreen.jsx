import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Svg, { Circle } from 'react-native-svg';
import { CHEVRON } from '../art/icons';
import Avatar from '../components/Avatar';
import Header from '../components/Header';
import Icon from '../components/Icon';
import PhotoBox from '../components/PhotoBox';
import SketchBorder from '../components/SketchBorder';
import SketchCard from '../components/SketchCard';
import Snow from '../components/Snow';
import { friendPhoto, formatWhen, myPhoto, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color } from '../theme';

// 08.5 앨범 상세
// 회고가 완성된 앨범이에요. 이어북 재생, 같이 보낸 순간 목록, 옵션(08.6)이 있어요.
export default function AlbumDetailScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { room, data, now, myName, friendName } = useLinking(roomId, { poll: true });
  const moments = data ? recapItems(data, now) : [];
  const year = new Date().getFullYear();
  const names = room ? room.members.map((m) => m.nickname).filter(Boolean) : [myName, friendName];
  // 친구가 앨범을 나갔으면 내 사진만 남아요(12/10 결정). 친구 사진 자리에 그 사실을 적어요.
  const gone = Boolean(room?.partner_left);
  const friendLabel = gone ? '친구가 나갔어요' : `${friendName}의 사진`;

  const iconButton = (label, icon, onPress) => (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={styles.icon}>
      {icon}
    </Pressable>
  );
  const more = (
    <Svg width={20} height={20} viewBox="0 0 24 24" fill={color.text}>
      <Circle cx={5} cy={12} r={1.8} />
      <Circle cx={12} cy={12} r={1.8} />
      <Circle cx={19} cy={12} r={1.8} />
    </Svg>
  );

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <Snow />
      <Header
        onBack={() => navigation.reset({ index: 0, routes: [{ name: 'Home' }] })}
        right={
          <View style={styles.actions}>
            {iconButton('앨범 옵션', more, () => navigation.navigate('AlbumMenu', { roomId }))}
          </View>
        }
      />
      <ScrollView contentContainerStyle={styles.content}>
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

        <Pressable accessibilityRole="button" accessibilityLabel={`${year}년 이어북 만들기`} onPress={() => navigation.navigate('Yearbook', { roomId })} style={styles.yearbook}>
          <SketchBorder corner={22} />
          <View style={styles.yearbookText}>
            <Text style={styles.yearbookTitle}>이어북 만들기</Text>
            <Text style={styles.yearbookSub}>올해 사진에서 달마다 한 장을 골라요</Text>
          </View>
          <Icon paths={CHEVRON} size={14} stroke="#AEAEB2" strokeWidth={2.6} style={styles.chevron} />
        </Pressable>

        <View style={styles.sectionRow}>
          <Text style={styles.section}>같이 보낸 순간</Text>
          <Text style={styles.sectionCount}>{moments.length}개</Text>
        </View>
        {moments.map((m) => (
          <Pressable key={m.candidate_id} accessibilityRole="button" onPress={() => navigation.navigate('Recap', { roomId })}>
            <SketchCard style={styles.moment}>
              <View style={styles.pair}>
                <PhotoBox uri={myPhoto(m).preview_url} radius={0} style={[styles.photo, styles.photoLeft]} />
                <PhotoBox uri={friendPhoto(m)?.preview_url} radius={0} style={[styles.photo, styles.photoRight]} label={friendLabel} />
              </View>
              <View style={styles.pair}>
                <Text style={styles.caption}>{myName}의 시선</Text>
                <Text style={styles.caption}>{friendName}의 시선</Text>
              </View>
              <Text style={styles.when}>{formatWhen(myPhoto(m).captured_at)}</Text>
            </SketchCard>
          </Pressable>
        ))}
      </ScrollView>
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
  yearbook: { marginTop: 18, flexDirection: 'row', alignItems: 'center', gap: 14, padding: 12, borderRadius: 22, backgroundColor: color.soft },
  yearbookText: { flex: 1, gap: 4 },
  yearbookTitle: { fontSize: 17, fontWeight: '800', color: color.text },
  yearbookSub: { fontSize: 14, color: color.muted },
  chevron: { marginRight: 4 },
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
