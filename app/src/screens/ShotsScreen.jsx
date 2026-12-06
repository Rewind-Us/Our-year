import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { getAllShots, getShotCategories } from '../api/shots';
import { listHiddenShots } from '../api/shotsHidden';
import Button from '../components/Button';
import ConfirmDialog from '../components/ConfirmDialog';
import { FormMessage } from '../components/FieldGroup';
import TabBar from '../components/TabBar';
import { DEMO_MODE } from '../config';
import { CAN_READ_SCREENSHOTS, countScreenshots, readScreenshots, requestScreenshotPermission, uploadScreenshot } from '../photos/screenshots';
import { HIDDEN_SHOTS_ROUTE, categoryOfShot } from '../shots/shotView';
import { bucketItems, CATEGORIES, categoryIcon, getBucket, SAMPLE_GROUPS, SAMPLE_TOTAL, SHOTS } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color, radius } from '../theme';

const year = new Date().getFullYear();

function useScreenshotCount() {
  const [total, setTotal] = useState(null);
  useFocusEffect(useCallback(() => {
    let active = true;
    countScreenshots(year).then((count) => { if (active) setTotal(count); });
    return () => { active = false; };
  }, []));
  return [total, setTotal];
}

async function readDashboard(options) {
  const [catalog, shots, hidden] = await Promise.all([
    getShotCategories(options),
    getAllShots({}, options),
    getAllShots({ hidden_only: true }, options),
  ]);
  const counts = new Map();
  for (const shot of shots) {
    const id = categoryOfShot(catalog, shot.category_id)?.category_id;
    counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  return {
    categories: [...catalog.items].sort((a, b) => a.order - b.order)
      .map((category) => ({ ...category, count: counts.get(category.category_id) ?? 0 })),
    hiddenCount: hidden.length,
    pendingCount: shots.filter((shot) => shot.status === 'queued' || shot.status === 'analyzing').length,
    visibleCount: shots.length,
  };
}

function CategoryGrid({ categories, navigation }) {
  return (
    <View style={styles.grid}>
      {categories.map((c) => (
        <Pressable
          key={c.category_id}
          accessibilityRole="button"
          accessibilityLabel={`${c.label} ${c.count}장`}
          onPress={() => navigation.navigate('ShotCategory', { cat: c.category_id })}
          style={styles.cat}
        >
          <View style={styles.catIcon}><Text style={styles.catIconText}>{categoryIcon(c.icon_key)}</Text></View>
          <Text style={styles.catLabel}>{c.label}</Text>
          <Text style={styles.catCount}>{c.count}장</Text>
        </Pressable>
      ))}
    </View>
  );
}

function RealShots({ navigation }) {
  const [total, setTotal] = useScreenshotCount();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const transfer = useRef(null);
  const { data, error, reload } = useShotQuery(readDashboard);

  useFocusEffect(useCallback(() => () => {
    transfer.current?.abort();
    transfer.current = null;
    setBusy(false);
  }, []));

  const startUpload = async () => {
    setConfirming(false);
    if (transfer.current) return;
    const controller = new AbortController();
    const { signal } = controller;
    transfer.current = controller;
    setBusy(true);
    setNotice('');
    let sent = 0;
    let failed = 0;
    let found = false;
    try {
      if (!(await requestScreenshotPermission())) {
        if (!signal.aborted) setNotice('사진첩 접근을 허용해 주세요.');
        return;
      }
      const count = await countScreenshots(year);
      if (!signal.aborted) setTotal(count);
      const shots = await getAllShots({ include_hidden: true }, { signal });
      const knownIds = new Set(shots.map((shot) => shot.client_shot_id));
      for await (const asset of readScreenshots(year, signal)) {
        found = true;
        if (knownIds.has(asset.id)) continue;
        try {
          await uploadScreenshot(asset, signal);
          knownIds.add(asset.id);
          sent += 1;
          if (!signal.aborted) setNotice(`${sent}장 올렸어요.`);
        } catch (err) {
          if (signal.aborted) return;
          if ([0, 401, 403, 503].includes(err.status) || err.code === 'shot_count_out_of_range') throw err;
          failed += 1;
        }
      }
      if (!signal.aborted) {
        if (failed) setNotice(`${sent}장 올렸어요. ${failed}장은 다시 시도해 주세요.`);
        else if (sent) setNotice(`${sent}장 올렸어요.`);
        else setNotice(found ? '올릴 새 캡처가 없어요.' : '올해 저장한 캡처가 없어요.');
      }
    } catch (err) {
      if (!signal.aborted) {
        const reason = err.message || '캡처를 올리지 못했어요.';
        setNotice(sent ? `${sent}장 올렸어요. ${reason}` : reason);
      }
    } finally {
      if (transfer.current === controller) {
        transfer.current = null;
        setBusy(false);
        reload();
      }
    }
  };

  const openHidden = () => {
    if (navigation.getState().routeNames.includes(HIDDEN_SHOTS_ROUTE)) {
      navigation.navigate(HIDDEN_SHOTS_ROUTE);
    } else {
      setNotice('숨긴 캡처 화면은 준비 중이에요.');
    }
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text accessibilityRole="header" style={styles.title}>저장만 했던 올해</Text>
        <View style={styles.hero}>
          <Text style={styles.heroLabel}>올해 저장한 캡처</Text>
          {total !== null ? <Text style={styles.heroCount}>{total}</Text> : null}
          {CAN_READ_SCREENSHOTS ? (
            <Button label={busy ? '캡처 올리는 중' : '올해 캡처 올리기'} onPress={() => setConfirming(true)} disabled={busy} />
          ) : <Text style={styles.heroLabel}>캡처는 아이폰 앱에서 올릴 수 있어요.</Text>}
          {data?.pendingCount ? <Text accessibilityLiveRegion="polite" style={styles.heroLabel}>{data.pendingCount}장 분석 중</Text> : null}
          <FormMessage>{notice}</FormMessage>
        </View>
        {data?.visibleCount ? (
          <Button label="전체 캡처 보기" variant="text" onPress={() => navigation.navigate('ShotCategory')} />
        ) : null}
        {data?.hiddenCount ? (
          <Button label={`숨긴 캡처 ${data.hiddenCount}장 보기`} variant="text" onPress={openHidden} />
        ) : null}
        <View style={styles.sectionRow}><Text style={styles.section}>관심사</Text></View>
        <FormMessage>{error?.message}</FormMessage>
        {!data && !error ? <Text style={styles.heroLabel}>불러오는 중이에요.</Text> : null}
        {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : null}
        <CategoryGrid categories={data?.categories ?? []} navigation={navigation} />
      </ScrollView>
      <TabBar navigation={navigation} current="Shots" />
      <ConfirmDialog
        visible={confirming}
        title="올해 캡처를 분석할까요?"
        body="사진첩의 올해 스크린샷을 서버에 올려 관심사로 묶어요."
        okLabel="동의하고 올리기"
        onOk={startUpload}
        onCancel={() => setConfirming(false)}
      />
    </SafeAreaView>
  );
}

function DemoShots({ navigation }) {
  const [total] = useScreenshotCount();
  const [bucketCount, setBucketCount] = useState(0);
  const [hiddenCount, setHiddenCount] = useState(0);
  useFocusEffect(useCallback(() => {
    let active = true;
    getBucket().then((state) => { if (active) setBucketCount(bucketItems(state).length); });
    // 되돌리고 돌아오면 줄어든 수가 보이도록 화면에 들어올 때마다 다시 세요.
    listHiddenShots().then(({ items }) => { if (active) setHiddenCount(items.length); }).catch(() => {});
    return () => { active = false; };
  }, []));
  const categories = CATEGORIES.filter((c) => c.category_id !== 'other').slice(0, 4)
    .map((c) => ({ ...c, count: SHOTS.filter((s) => !s.hidden && s.category_id === c.category_id).length }));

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
        {hiddenCount ? (
          <Button label={`숨긴 캡처 ${hiddenCount}장 보기`} variant="text" onPress={() => navigation.navigate(HIDDEN_SHOTS_ROUTE)} />
        ) : null}
        <View style={styles.sectionRow}>
          <Text style={styles.section}>관심사</Text>
          <Text style={styles.sectionNote}>자동으로 묶었어요</Text>
        </View>
        <CategoryGrid categories={categories} navigation={navigation} />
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

export default function ShotsScreen(props) {
  return DEMO_MODE ? <DemoShots {...props} /> : <RealShots {...props} />;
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
