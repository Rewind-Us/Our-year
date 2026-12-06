import { useState } from 'react';
import { FlatList, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getAllShots, getShotCategories } from '../api/shots';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Header from '../components/Header';
import { DEMO_MODE } from '../config';
import { categoryOfShot, savedMonth, shotStatusText, shotTitle } from '../shots/shotView';
import { CATEGORY_RESPONSE, getMockShots } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color } from '../theme';

async function loadCategoryView(options) {
  if (DEMO_MODE) return { catalog: CATEGORY_RESPONSE, shots: await getMockShots() };
  const [catalog, shots] = await Promise.all([getShotCategories(options), getAllShots({}, options)]);
  return { catalog, shots };
}

export default function ShotCategoryScreen({ navigation, route }) {
  const [cat, setCat] = useState(route.params?.cat ?? null);
  const { data, error, reload } = useShotQuery(loadCategoryView, !DEMO_MODE);
  const catalog = data?.catalog ?? { items: [], retired: [] };
  const current = cat === null ? null : categoryOfShot(catalog, cat);
  const categories = data ? [...catalog.items].sort((a, b) => a.order - b.order) : [];
  const shots = (data?.shots ?? []).filter((shot) => (
    !current || categoryOfShot(catalog, shot.category_id)?.category_id === current.category_id
  ));
  const ids = shots.map((shot) => shot.shot_id);
  const open = (id) => navigation.navigate('ShotDetail', { id, ids, cat: current?.category_id });

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <Header
        onBack={navigation.goBack}
        right={ids.length ? <Button label="하나씩 보기" variant="text" onPress={() => open(ids[0])} /> : null}
      />
      <View style={styles.head}>
        <Text accessibilityRole="header" style={styles.title}>{current?.label ?? '전체 캡처'}</Text>
        {data ? <Text style={styles.eyebrow}>{shots.length}장</Text> : null}
        <FormMessage>{error?.message}</FormMessage>
        {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : null}
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} accessibilityRole="tablist" contentContainerStyle={styles.tabs} style={styles.tabsWrap}>
        {data ? [{ category_id: null, label: '전체' }, ...categories].map((category) => {
          const selected = category.category_id === (current?.category_id ?? null);
          return (
            <Pressable key={category.category_id ?? 'all'} accessibilityRole="tab" accessibilityState={{ selected }} onPress={() => setCat(category.category_id)} style={[styles.tab, selected && styles.tabOn]}>
              <Text style={[styles.tabText, selected && styles.tabTextOn]}>{category.label}</Text>
            </Pressable>
          );
        }) : null}
      </ScrollView>
      <FlatList
        data={shots}
        keyExtractor={(shot) => shot.shot_id}
        numColumns={2}
        contentContainerStyle={styles.list}
        columnWrapperStyle={styles.row}
        ListEmptyComponent={!error ? <Text style={styles.eyebrow}>{data ? '아직 캡처가 없어요.' : '캡처를 불러오는 중이에요.'}</Text> : null}
        renderItem={({ item }) => (
          <Pressable accessibilityRole="button" onPress={() => open(item.shot_id)} style={styles.card}>
            <View style={styles.thumb} accessible={false}>
              <View style={[styles.bar, { width: '60%', height: 10 }]} />
              <View style={[styles.bar, { width: '85%' }]} />
              <View style={styles.block} />
            </View>
            <Text style={styles.cardTitle} numberOfLines={2}>{shotTitle(item)}</Text>
            <Text style={styles.cardWhen}>{shotStatusText(item) || `${savedMonth(item)}월에 저장`}</Text>
          </Pressable>
        )}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  head: { paddingHorizontal: 24 },
  eyebrow: { marginTop: 4, fontSize: 15, color: color.muted },
  title: { marginTop: 4, fontSize: 34, fontWeight: '800', letterSpacing: -1, color: color.text },
  tabsWrap: { flexGrow: 0 },
  tabs: { gap: 8, paddingHorizontal: 24, paddingVertical: 16 },
  tab: { height: 36, paddingHorizontal: 16, borderRadius: 18, backgroundColor: color.soft, justifyContent: 'center' },
  tabOn: { backgroundColor: color.text },
  tabText: { fontSize: 14, fontWeight: '700', color: color.text },
  tabTextOn: { color: color.onPrimary },
  list: { paddingHorizontal: 24, paddingBottom: 40 },
  row: { gap: 10, marginBottom: 14 },
  card: { flex: 1, maxWidth: '50%', gap: 4, borderRadius: 16, padding: 10, borderWidth: 1, borderColor: color.line },
  thumb: { height: 80, borderRadius: 12, backgroundColor: color.soft, padding: 12, gap: 6 },
  bar: { height: 7, borderRadius: 4, backgroundColor: '#E2E2E6' },
  block: { flex: 1, borderRadius: 6, backgroundColor: '#E8E8EC' },
  cardTitle: { fontSize: 14, fontWeight: '700', color: color.text },
  cardWhen: { fontSize: 12, color: color.muted },
});
