import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getShotCategories } from '../api/shots';
import { FormMessage } from '../components/FieldGroup';
import { DEMO_MODE } from '../config';
import TabBar from '../components/TabBar';
import { bucketItems, CATEGORIES, categoryIcon, countScreenshots, getBucket, SAMPLE_GROUPS, SAMPLE_TOTAL, SHOTS } from '../shots/shotsMock';
import { color, radius } from '../theme';

// 11 저장만 했던 올해
// 올해 캡처 수는 사진첩에서 세고 실제 모드의 관심사 이름은 서버에서 받아요.
export default function ShotsScreen({ navigation }) {
  const year = new Date().getFullYear();
  const [total, setTotal] = useState(null);
  const [bucketCount, setBucketCount] = useState(0);
  const [catalog, setCatalog] = useState([]);
  const [message, setMessage] = useState('');

  useFocusEffect(
    useCallback(() => {
      let active = true;
      countScreenshots(year).then((count) => { if (active) setTotal(count); });
      if (DEMO_MODE) {
        getBucket().then((state) => { if (active) setBucketCount(bucketItems(state).length); });
      } else {
        setMessage('');
        getShotCategories()
          .then((result) => { if (active) setCatalog(result.items); })
          .catch((error) => { if (active) setMessage(error.message || '관심사를 불러오지 못했어요.'); });
      }
      return () => { active = false; };
    }, [year]),
  );

  const cats = DEMO_MODE ? CATEGORIES.filter((c) => c.category_id !== 'other')
    .slice(0, 4)
    .map((c) => ({ ...c, count: SHOTS.filter((s) => s.category_id === c.category_id).length }))
    : [...catalog].sort((a, b) => a.order - b.order);

  if (!DEMO_MODE) {
    return (
      <SafeAreaView style={styles.safe} edges={['top']}>
        <ScrollView contentContainerStyle={styles.content}>
          <Text accessibilityRole="header" style={styles.title}>저장만 했던 올해</Text>
          <View style={styles.hero}>
            <Text style={styles.heroLabel}>올해 저장한 캡처</Text>
            <Text style={styles.heroCount}>{total ?? '–'}</Text>
            <Text style={styles.heroLabel}>캡처 분류 결과를 보는 기능은 준비 중이에요.</Text>
          </View>
          <View style={styles.sectionRow}><Text style={styles.section}>관심사</Text></View>
          <FormMessage>{message}</FormMessage>
          <View style={styles.grid}>
            {cats.map((category) => (
              <View key={category.category_id} style={styles.cat}>
                <View style={styles.catIcon}><Text style={styles.catIconText}>{categoryIcon(category.icon_key)}</Text></View>
                <Text style={styles.catLabel}>{category.label}</Text>
              </View>
            ))}
          </View>
        </ScrollView>
        <TabBar navigation={navigation} current="Shots" />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrow}>사진첩에서 발견했어요.</Text>
        <Text accessibilityRole="header" style={styles.title}>올해 저장만 한 것들,{'\n'}다시 볼까요?</Text>

        <Pressable accessibilityRole="button" onPress={() => navigation.navigate('ShotDetail')} style={styles.hero}>
          <Text style={styles.heroLabel}>올해 저장한 캡처</Text>
          <Text style={styles.heroCount}>{total ?? SAMPLE_TOTAL}</Text>
          <Text style={styles.heroLabel}>관심사 {SAMPLE_GROUPS}개로 묶었어요.</Text>
          <Text style={styles.heroAction}>하나씩 다시 보기  →</Text>
        </Pressable>

        <View style={styles.sectionRow}>
          <Text style={styles.section}>관심사</Text>
          <Text style={styles.sectionNote}>자동으로 묶었어요</Text>
        </View>
        <View style={styles.grid}>
          {cats.map((c) => (
            <Pressable
              key={c.category_id}
              accessibilityRole="button"
              accessibilityLabel={`${c.label} ${c.count}개`}
              onPress={() => navigation.navigate('ShotCategory', { cat: c.category_id })}
              style={styles.cat}
            >
              <View style={styles.catIcon}><Text style={styles.catIconText}>{categoryIcon(c.icon_key)}</Text></View>
              <Text style={styles.catLabel}>{c.label}</Text>
              <Text style={styles.catCount}>{c.count}개</Text>
            </Pressable>
          ))}
        </View>

        <Pressable accessibilityRole="button" onPress={() => navigation.navigate('Bucket')} style={styles.bucket}>
          <View style={styles.bucketText}>
            <Text style={styles.bucketTitle}>{year + 1} 버킷리스트</Text>
            <Text style={styles.bucketSub}>다시 해 보고 싶은 것 {bucketCount}개</Text>
          </View>
          <Text style={styles.bucketArrow}>→</Text>
        </Pressable>
      </ScrollView>
      <TabBar navigation={navigation} current="Shots" />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  content: { paddingHorizontal: 20, paddingTop: 40, paddingBottom: 130 },
  eyebrow: { fontSize: 15, color: color.muted, marginBottom: 6 },
  title: { fontSize: 30, fontWeight: '800', letterSpacing: -1, lineHeight: 39, color: color.text, marginBottom: 20 },
  hero: { padding: 20, paddingHorizontal: 22, borderRadius: radius.card, backgroundColor: color.soft, borderWidth: 1.5, borderColor: color.text, gap: 4 },
  heroLabel: { fontSize: 14, color: color.subtle },
  heroCount: { fontSize: 64, fontWeight: '900', letterSpacing: -2, lineHeight: 70, color: color.text },
  heroAction: { marginTop: 8, alignSelf: 'flex-end', fontSize: 16, fontWeight: '800', color: color.text },
  sectionRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginTop: 26, marginBottom: 12 },
  section: { fontSize: 20, fontWeight: '800', color: color.text },
  sectionNote: { fontSize: 13, color: color.muted },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  cat: { width: '48.4%', padding: 12, paddingBottom: 14, borderRadius: 24, borderWidth: 1.5, borderColor: color.text, gap: 2 },
  catIcon: { height: 76, borderRadius: 16, backgroundColor: color.soft, alignItems: 'center', justifyContent: 'center', marginBottom: 8 },
  catIconText: { fontSize: 26, color: color.text },
  catLabel: { paddingHorizontal: 4, fontSize: 16, fontWeight: '800', color: color.text },
  catCount: { paddingHorizontal: 4, fontSize: 13, color: color.muted },
  bucket: { marginTop: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 18, paddingHorizontal: 22, borderRadius: 24, backgroundColor: color.text },
  bucketText: { gap: 2 },
  bucketTitle: { fontSize: 17, fontWeight: '800', color: color.onPrimary },
  bucketSub: { fontSize: 13, color: '#D0D0D0' },
  bucketArrow: { fontSize: 22, fontWeight: '800', color: color.onPrimary },
});
