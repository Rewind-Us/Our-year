import { Image } from 'expo-image';
import { useEffect, useMemo, useState } from 'react';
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
import { CAN_READ_SCREENSHOTS } from '../photos/screenshots';
import { categoryOfShot, groupSameTitle, savedMonth, shotPollMs, shotStatusText, shotTitle } from '../shots/shotView';
import { previewSources } from '../shots/shotPreview';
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

const categoryPollMs = (data) => shotPollMs(data.shots);

// 썸네일을 한꺼번에 많이 부르면 서버가 잠깐 바빠서(503) 실패할 수 있어요. 조금 기다렸다가 다시 불러요.
const RETRY_DELAYS_MS = [1500, 4000, 10000];

// 진짜 캡처 그림을 보여 줘요. 사진첩에 없으면 서버 그림을 써요. 예시 모드이거나 끝내 그림을 못 받으면 캡처 모양 자리표시를 그려요.
function Thumb({ shot, index, authorization }) {
  const [step, setStep] = useState(0); // 그림을 찾는 곳(사진첩, 서버) 순서
  const [attempt, setAttempt] = useState(0);
  const [waiting, setWaiting] = useState(false);
  const failed = attempt > RETRY_DELAYS_MS.length;
  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setTimeout(() => {
      setWaiting(false);
      setAttempt((n) => n + 1);
    }, RETRY_DELAYS_MS[attempt] ?? 0);
    return () => clearTimeout(timer);
  }, [waiting, attempt]);
  const sources = useMemo(() => (DEMO_MODE ? [] : previewSources(shot, {
    apiUrl: API_URL, authorization, library: CAN_READ_SCREENSHOTS, width: THUMB_WIDTH,
  })), [shot, authorization]);
  const found = sources[step];
  const source = found && attempt ? { ...found, uri: `${found.uri}&try=${attempt}` } : found;
  const onError = () => {
    if (!found?.headers) setStep(step + 1); // 사진첩에 없는 캡처는 기다려도 없으니 바로 다음 곳을 봐요.
    else if (attempt < RETRY_DELAYS_MS.length) setWaiting(true);
    else setAttempt(RETRY_DELAYS_MS.length + 1);
  };
  if (source && !failed) {
    return (
      <View style={[styles.thumb, styles.thumbImageWrap]} accessible={false}>
        {waiting ? null : (
          <Image
            key={`${step}-${attempt}`}
            source={source}
            cachePolicy="memory"
            contentFit="cover"
            contentPosition="top"
            recyclingKey={`${shot.shot_id}-${step}-${attempt}`}
            onError={onError}
            style={styles.thumbImage}
          />
        )}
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
  const { data, error, reload } = useShotQuery(loadCategoryView, !DEMO_MODE && categoryPollMs);
  const catalog = data?.catalog ?? { items: [], retired: [] };
  const current = cat === null ? null : categoryOfShot(catalog, cat);
  const categories = data ? [...catalog.items].sort((a, b) => a.order - b.order) : [];
  const shots = (data?.shots ?? []).filter((shot) => (
    !current || categoryOfShot(catalog, shot.category_id)?.category_id === current.category_id
  ));
  const ids = shots.map((shot) => shot.shot_id);
  // 같은 곳을 여러 번 캡처했으면 한 칸으로 묶고 「2장」처럼 보여 줘요. 하나씩 보기에서는 모두 넘겨 볼 수 있어요.
  const cards = groupSameTitle(shots);
  const open = (id) => navigation.navigate('ShotDetail', { id, ids, cat: current?.category_id });

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <Snow />
      <Header
        onBack={navigation.goBack}
        right={ids.length ? (
          <Button variant="pill" label="하나씩 보기" onPress={() => open(ids[0])} />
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
        data={cards}
        keyExtractor={(card) => card.shot.shot_id}
        numColumns={3}
        contentContainerStyle={styles.list}
        columnWrapperStyle={styles.row}
        ListEmptyComponent={!error ? <Text style={styles.eyebrow}>{data ? '아직 캡처가 없어요.' : '캡처를 불러오는 중이에요.'}</Text> : null}
        renderItem={({ item: { shot: item, count }, index }) => (
          <Pressable accessibilityRole="button" accessibilityLabel={`${shotTitle(item)} 캡처${count > 1 ? ` ${count}장` : ''}`} onPress={() => open(item.shot_id)} style={styles.card}>
            <View>
              <Thumb shot={item} index={index} authorization={data?.authorization} />
              {count > 1 ? (
                <View style={styles.count} pointerEvents="none">
                  <Text style={styles.countText}>{count}장</Text>
                </View>
              ) : null}
            </View>
            <View style={styles.cardText}>
              {/* 제목은 두 줄 자리를 늘 잡아서, 한 줄짜리와 두 줄짜리 칸의 날짜 줄이 어긋나지 않게 해요. */}
              <Text style={styles.cardTitle} numberOfLines={2}>{shotTitle(item)}</Text>
              <Text style={styles.cardWhen} numberOfLines={1}>{shotStatusText(item) || `${savedMonth(item)}월에 저장`}</Text>
            </View>
          </Pressable>
        )}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  head: { paddingHorizontal: 20 },
  eyebrow: { marginTop: 8, marginBottom: 4, fontSize: 15, color: color.muted },
  title: { fontSize: 34, fontWeight: '800', letterSpacing: -0.8, color: color.text },
  // 아래 목록이 길어도 칩 줄이 눌려 잘리지 않게 해요(KAN-144).
  tabsWrap: { flexGrow: 0, flexShrink: 0 },
  // 손그림 테두리가 칩 바깥으로 조금 나와서 위아래 여백을 넉넉히 둬요(아래가 잘려 보였어요).
  tabs: { gap: 6, paddingHorizontal: 20, paddingTop: 14, paddingBottom: 10, alignItems: 'center' },
  tab: { minHeight: 34, paddingHorizontal: 14, borderRadius: 17, backgroundColor: color.soft, justifyContent: 'center' },
  tabOn: { backgroundColor: color.text },
  tabText: { fontSize: 14, fontWeight: '700', color: color.text },
  tabTextOn: { color: color.onPrimary },
  list: { paddingHorizontal: 20, paddingTop: 14, paddingBottom: 56 },
  row: { gap: 8, marginBottom: 14 },
  card: { flex: 1, maxWidth: '33.3%', gap: 6 },
  thumb: { height: 196, borderRadius: 14, paddingVertical: 10, paddingHorizontal: 8, gap: 6 },
  thumbImageWrap: { padding: 0, overflow: 'hidden', backgroundColor: '#EFEFF4' },
  thumbImage: { flex: 1 },
  bar: { height: 5, borderRadius: 3, backgroundColor: '#D1D1D6' },
  block: { borderRadius: 8, backgroundColor: '#E0E0E5' },
  cardText: { gap: 1 },
  cardTitle: { fontSize: 12, fontWeight: '600', lineHeight: 16, minHeight: 32, color: color.text },
  count: { position: 'absolute', right: 6, top: 6, paddingHorizontal: 7, paddingVertical: 2, borderRadius: 9, backgroundColor: 'rgba(28,28,30,0.72)' },
  countText: { fontSize: 11, fontWeight: '700', color: '#FFFFFF' },
  cardWhen: { fontSize: 11, color: color.muted },
});
