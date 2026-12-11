import { Image } from 'expo-image';
import { useState } from 'react';
import { FlatList, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getAuthorizationHeaders } from '../api/client';
import { getAllShots, getShotCategories } from '../api/shots';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Header from '../components/Header';
import SketchBorder from '../components/SketchBorder';
import Snow from '../components/Snow';
import { API_URL, DEMO_MODE } from '../config';
import { categoryOfShot, savedMonth, shotStatusText, shotTitle } from '../shots/shotView';
import { CATEGORY_RESPONSE, getMockShots } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color } from '../theme';

const TONES = ['#F2F2F7', '#EFEFF4', '#F4F4F8', '#EDEDF2'];
const HEIGHTS = [72, 96, 60, 84];

// 목록 썸네일 크기(긴 변). 서버가 원본(긴 변 2560px) 대신 줄여서 보내요(KAN-106).
const THUMB_WIDTH = 360;

async function loadCategoryView(options) {
  if (DEMO_MODE) return { catalog: CATEGORY_RESPONSE, shots: await getMockShots() };
  const [catalog, shots, headers] = await Promise.all([
    getShotCategories(options), getAllShots({}, options), getAuthorizationHeaders(),
  ]);
  return { catalog, shots, authorization: headers.Authorization };
}

function thumbSource(shot, authorization) {
  const path = `/shots/${encodeURIComponent(shot.shot_id)}/preview`;
  if (!authorization || shot.preview_url !== path) return null;
  return { uri: `${API_URL}${path}?width=${THUMB_WIDTH}`, headers: { Authorization: authorization } };
}

// 진짜 캡처 그림을 보여 줘요. 예시 모드이거나 그림을 못 받으면 캡처 모양 자리표시를 그려요.
function Thumb({ shot, index, authorization }) {
  const [failed, setFailed] = useState(false);
  const source = thumbSource(shot, authorization);
  if (source && !failed) {
    return (
      <View style={[styles.thumb, styles.thumbImageWrap]} accessible={false}>
        <Image source={source} cachePolicy="memory" contentFit="cover" contentPosition="top" recyclingKey={shot.shot_id} onError={() => setFailed(true)} style={styles.thumbImage} />
      </View>
    );
  }
  return (
    <View style={[styles.thumb, { backgroundColor: TONES[index % 4] }]} accessible={false}>
      <View style={[styles.bar, { width: '40%', height: 4 }]} />
      <View style={[styles.block, { height: HEIGHTS[index % 4] }]}><SketchBorder corner={9} /></View>
      <View style={[styles.bar, { width: '86%' }]} />
      <View style={[styles.bar, { width: '62%' }]} />
    </View>
  );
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
      <Snow />
      <Header
        onBack={navigation.goBack}
        right={ids.length ? (
          <Pressable accessibilityRole="button" onPress={() => open(ids[0])} style={styles.one}>
            <Text style={styles.oneText}>하나씩 보기</Text>
          </Pressable>
        ) : null}
      />
      <View style={styles.head}>
        <Text style={styles.eyebrow}>{data ? `${current ? '관심사, ' : ''}${shots.length}장` : ' '}</Text>
        <Text accessibilityRole="header" style={styles.title}>{current?.label ?? '전체 캡처'}</Text>
        <FormMessage>{error?.message}</FormMessage>
        {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : null}
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} accessibilityRole="tablist" contentContainerStyle={styles.tabs} style={styles.tabsWrap}>
        {data ? [{ category_id: null, label: '전체' }, ...categories].map((category) => {
          const selected = category.category_id === (current?.category_id ?? null);
          return (
            <Pressable key={category.category_id ?? 'all'} accessibilityRole="tab" accessibilityState={{ selected }} onPress={() => setCat(category.category_id)} style={[styles.tab, selected && styles.tabOn]}>
              <SketchBorder corner={16} />
              <Text style={[styles.tabText, selected && styles.tabTextOn]}>{category.label}</Text>
            </Pressable>
          );
        }) : null}
      </ScrollView>
      <FlatList
        data={shots}
        keyExtractor={(shot) => shot.shot_id}
        numColumns={3}
        contentContainerStyle={styles.list}
        columnWrapperStyle={styles.row}
        ListEmptyComponent={!error ? <Text style={styles.eyebrow}>{data ? '아직 캡처가 없어요.' : '캡처를 불러오는 중이에요.'}</Text> : null}
        renderItem={({ item, index }) => (
          <Pressable accessibilityRole="button" accessibilityLabel={`${shotTitle(item)} 캡처`} onPress={() => open(item.shot_id)} style={styles.card}>
            <Thumb shot={item} index={index} authorization={data?.authorization} />
            <View style={styles.cardText}>
              <Text style={styles.cardTitle} numberOfLines={2}>{shotTitle(item)}</Text>
              <Text style={styles.cardWhen}>{shotStatusText(item) || `${savedMonth(item)}월에 저장`}</Text>
            </View>
          </Pressable>
        )}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  one: { height: 36, paddingHorizontal: 14, borderRadius: 18, backgroundColor: color.soft, justifyContent: 'center' },
  oneText: { fontSize: 14, fontWeight: '700', color: color.text },
  head: { paddingHorizontal: 20 },
  eyebrow: { marginTop: 8, marginBottom: 4, fontSize: 15, color: color.muted },
  title: { fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  tabsWrap: { flexGrow: 0 },
  // 손그림 테두리가 칩 바깥으로 조금 나와서 위아래 여백을 넉넉히 둬요(아래가 잘려 보였어요).
  tabs: { gap: 6, paddingHorizontal: 20, paddingTop: 14, paddingBottom: 10, alignItems: 'center' },
  tab: { height: 34, paddingHorizontal: 14, borderRadius: 17, backgroundColor: color.soft, justifyContent: 'center' },
  tabOn: { backgroundColor: color.text },
  tabText: { fontSize: 14, fontWeight: '700', color: color.text },
  tabTextOn: { color: color.onPrimary },
  list: { paddingHorizontal: 20, paddingTop: 14, paddingBottom: 40 },
  row: { gap: 8, marginBottom: 14 },
  card: { flex: 1, maxWidth: '33.3%', gap: 6 },
  thumb: { height: 196, borderRadius: 14, paddingVertical: 10, paddingHorizontal: 8, gap: 6 },
  thumbImageWrap: { padding: 0, overflow: 'hidden', backgroundColor: '#EFEFF4' },
  thumbImage: { flex: 1 },
  bar: { height: 5, borderRadius: 3, backgroundColor: '#D1D1D6' },
  block: { borderRadius: 8, backgroundColor: '#E0E0E5' },
  cardText: { gap: 1 },
  cardTitle: { fontSize: 12, fontWeight: '600', lineHeight: 16, color: color.text },
  cardWhen: { fontSize: 11, color: color.muted },
});
