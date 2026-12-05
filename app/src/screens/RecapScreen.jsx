import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import Button from '../components/Button';
import Header from '../components/Header';
import PhotoBox from '../components/PhotoBox';
import { friendPhoto, formatWhen, myPhoto, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color, radius, space } from '../theme';

// 07 회고 카드
// 둘 다 「맞아요」한 순간을 두 사람의 시선으로 나란히 보여 줘요.
export default function RecapScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, now, myName, friendName } = useLinking(roomId, { poll: true });
  const moments = data ? recapItems(data, now) : [];
  const year = new Date().getFullYear();

  const done = () => navigation.reset({ index: 0, routes: [{ name: 'Home' }] });

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <Header
        onBack={navigation.canGoBack() ? navigation.goBack : undefined}
        right={<Button label="완료" variant="outline" onPress={done} style={styles.done} />}
      />
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrow}>{year}, {moments.length}개의 순간</Text>
        <Text accessibilityRole="header" style={styles.title}>{myName} & {friendName}</Text>
        {moments.map((m) => (
          <View key={m.candidate_id} style={styles.card}>
            <View style={styles.pair}>
              <PhotoBox uri={myPhoto(m).preview_url} style={styles.photo} />
              <PhotoBox uri={friendPhoto(m)?.preview_url} label={`${friendName}의 사진`} style={styles.photo} />
            </View>
            <View style={styles.pair}>
              <Text style={styles.caption}>{myName}의 시선</Text>
              <Text style={styles.caption}>{friendName}의 시선</Text>
            </View>
            <View style={styles.foot}>
              <Text style={styles.when}>{formatWhen(myPhoto(m).captured_at)}</Text>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="이 순간 공유, 저장"
                onPress={() => navigation.navigate('Export', { roomId, from: 'recap', momentId: m.candidate_id })}
                style={styles.share}
              >
                <Text style={styles.shareIcon}>⤴</Text>
              </Pressable>
            </View>
          </View>
        ))}
      </ScrollView>
      <View style={styles.footer}>
        <Button label="이어북 만들기" onPress={() => navigation.navigate('Yearbook', { roomId })} />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  done: { minHeight: 40, paddingHorizontal: 16 },
  content: { paddingHorizontal: space.lg, paddingBottom: space.lg, gap: 12 },
  eyebrow: { fontSize: 15, color: color.muted, marginTop: 12 },
  title: { fontSize: 34, fontWeight: '800', letterSpacing: -1, color: color.text, marginBottom: 6 },
  card: { padding: 14, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text, gap: 12 },
  pair: { flexDirection: 'row', gap: 6 },
  photo: { flex: 1, height: 190 },
  caption: { flex: 1, fontSize: 12, color: color.muted },
  foot: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  when: { fontSize: 16, fontWeight: '800', color: color.text },
  share: { width: 36, height: 36, borderRadius: 18, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center' },
  shareIcon: { fontSize: 16, color: color.text },
  footer: { paddingHorizontal: space.lg, paddingTop: 14, paddingBottom: space.md },
});
