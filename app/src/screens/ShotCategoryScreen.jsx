import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Header from '../components/Header';
import { SafeAreaView } from 'react-native-safe-area-context';
import { CATEGORIES, categoryOf, savedMonth, SHOTS } from '../shots/shotsMock';
import { color } from '../theme';

// 11.2 관심사별 모아 보기
// 위 탭으로 관심사를 바꾸고, 캡처를 누르면 11.5에서 그 캡처부터 하나씩 봐요.
const HEIGHTS = [72, 96, 60, 84];

export default function ShotCategoryScreen({ navigation, route }) {
  const [cat, setCat] = useState(route.params?.cat || CATEGORIES[0].category_id);
  const current = categoryOf(cat);
  // 목록에 없는 분류의 캡처는 기타로 보여 줘요.
  const shots = SHOTS.filter((s) => categoryOf(s.category_id).category_id === current.category_id);
  const columns = [shots.filter((_, i) => i % 2 === 0), shots.filter((_, i) => i % 2 === 1)];

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <Header
        onBack={navigation.goBack}
        right={
          <Pressable accessibilityRole="button" onPress={() => navigation.navigate('ShotDetail', { cat: current.category_id })} style={styles.pill}>
            <Text style={styles.pillText}>하나씩 보기</Text>
          </Pressable>
        }
      />
      <View style={styles.head}>
        <Text style={styles.eyebrow}>관심사, {shots.length}장</Text>
        <Text accessibilityRole="header" style={styles.title}>{current.label}</Text>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} accessibilityRole="tablist" contentContainerStyle={styles.tabs} style={styles.tabsWrap}>
        {CATEGORIES.map((c) => {
          const on = c.category_id === current.category_id;
          return (
            <Pressable key={c.category_id} accessibilityRole="tab" accessibilityState={{ selected: on }} onPress={() => setCat(c.category_id)} style={[styles.tab, on && styles.tabOn]}>
              <Text style={[styles.tabText, on && styles.tabTextOn]}>{c.label}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      <ScrollView contentContainerStyle={styles.list}>
        <View style={styles.columns}>
          {columns.map((col, ci) => (
            <View key={ci} style={styles.column}>
              {col.map((s, i) => (
                <Pressable
                  key={s.shot_id}
                  accessibilityRole="button"
                  accessibilityLabel={`${s.title} 캡처`}
                  onPress={() => navigation.navigate('ShotDetail', { cat: current.category_id, id: s.shot_id })}
                  style={styles.card}
                >
                  <View style={[styles.thumb, { height: HEIGHTS[(i * 2 + ci) % 4] + 40 }]}>
                    <View style={[styles.bar, { width: '60%', height: 10 }]} />
                    <View style={[styles.bar, { width: '85%' }]} />
                    <View style={[styles.bar, { width: '70%' }]} />
                    <View style={styles.block} />
                  </View>
                  <Text style={styles.cardTitle} numberOfLines={2}>{s.title}</Text>
                  <Text style={styles.cardWhen}>{savedMonth(s)}월{s.saved_count > 1 ? `, ${s.saved_count}번` : ''}</Text>
                </Pressable>
              ))}
            </View>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  pill: { height: 40, paddingHorizontal: 16, borderRadius: 20, borderWidth: 1.5, borderColor: color.text, justifyContent: 'center' },
  pillText: { fontSize: 14, fontWeight: '700', color: color.text },
  head: { paddingHorizontal: 24 },
  eyebrow: { marginTop: 4, fontSize: 15, color: color.muted },
  title: { marginTop: 4, fontSize: 34, fontWeight: '800', letterSpacing: -1, color: color.text },
  tabsWrap: { flexGrow: 0 },
  tabs: { gap: 8, paddingHorizontal: 24, paddingVertical: 16 },
  tab: { height: 36, paddingHorizontal: 16, borderRadius: 18, backgroundColor: '#F2F2F7', justifyContent: 'center' },
  tabOn: { backgroundColor: color.text },
  tabText: { fontSize: 14, fontWeight: '700', color: color.text },
  tabTextOn: { color: color.onPrimary },
  list: { paddingHorizontal: 24, paddingBottom: 40 },
  columns: { flexDirection: 'row', gap: 10 },
  column: { flex: 1, gap: 14 },
  card: { gap: 4 },
  thumb: { borderRadius: 16, backgroundColor: '#F2F2F7', padding: 12, gap: 6 },
  bar: { height: 7, borderRadius: 4, backgroundColor: '#E2E2E6' },
  block: { flex: 1, marginTop: 4, borderRadius: 10, backgroundColor: '#E8E8EC' },
  cardTitle: { marginTop: 4, fontSize: 14, fontWeight: '700', color: color.text },
  cardWhen: { fontSize: 12, color: color.muted },
});
