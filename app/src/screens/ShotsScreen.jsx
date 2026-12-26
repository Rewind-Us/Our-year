import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { SvgXml } from 'react-native-svg';
import { useAuth } from '../auth/AuthProvider';
import { getBucket as getServerBucket } from '../api/bucket';
import { getAuthorizationHeaders } from '../api/client';
import { getAllShots, getShotCategories } from '../api/shots';
import { listHiddenShots } from '../api/shotsHidden';
import { SHOTS_BOX } from '../art/drawings';
import { ARROW, CHEVRON, EYE_CLOSED } from '../art/icons';
import Button from '../components/Button';
import PillButton from '../components/PillButton';
import ConfirmDialog from '../components/ConfirmDialog';
import { FormMessage } from '../components/FieldGroup';
import Icon from '../components/Icon';
import ShotImage from '../components/ShotImage';
import SketchBorder from '../components/SketchBorder';
import Snow from '../components/Snow';
import TabBar from '../components/TabBar';
import { DEMO_MODE, TARGET_YEAR } from '../config';
import { CAN_READ_SCREENSHOTS, CAN_READ_SHOT_TEXT, countScreenshots } from '../photos/screenshots';
import { startShotRetry, startShotUpload, useShotUpload } from '../shots/shotUpload';
import { ALL_HIDDEN_NOTE, HIDDEN_SHOTS_ROUTE, categoryOfShot, coverShots, pendingShots, retriableShots, shotPollMs } from '../shots/shotView';
import { bucketItems, CATEGORIES, getBucket, SAMPLE_TOTAL, SHOTS } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color } from '../theme';

// 기기 시계가 다음 해로 넘어가도 회고하는 해의 캡처를 봐요(KAN-134).
const year = TARGET_YEAR;

// 아이폰이 글자를 직접 읽는 빌드는 글자만 보내요(KAN-128). 동의 문구는 실제로 보내는 것과 같아야 해요.
const UPLOAD = CAN_READ_SHOT_TEXT ? {
  label: '올해 캡처 정리하기',
  busy: '캡처 읽는 중',
  ok: '동의하고 시작하기',
  body: `사진첩의 ${year}년 스크린샷에서 읽은 글자를 서버에 보내 관심사로 묶어요. 캡처 이미지는 보내지 않고, 읽은 글자는 분석이 끝나면 지워요. 찾은 제목과 관심사만 남아요.\n버킷리스트와 관련 없어 보이는 캡처는 숨겨 둬요.`,
} : {
  label: '올해 캡처 올리기',
  busy: '캡처 올리는 중',
  ok: '동의하고 올리기',
  body: `사진첩의 ${year}년 스크린샷을 서버에 올려 관심사로 묶어요. 버킷리스트와 관련 없어 보이는 캡처는 숨겨 둬요.`,
};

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
  const [catalog, shots, hidden, bucket, headers] = await Promise.all([
    getShotCategories(options),
    getAllShots({}, options),
    getAllShots({ hidden_only: true }, options),
    // 버킷리스트를 못 불러와도 캡처 화면은 보여 줘요.
    getServerBucket(options).catch(() => null),
    getAuthorizationHeaders().catch(() => ({})),
  ]);
  const byCategory = new Map();
  for (const shot of shots) {
    const id = categoryOfShot(catalog, shot.category_id)?.category_id;
    byCategory.set(id, [...(byCategory.get(id) ?? []), shot]);
  }
  return {
    categories: [...catalog.items].sort((a, b) => a.order - b.order)
      .map((category) => {
        const own = byCategory.get(category.category_id) ?? [];
        return { ...category, count: own.length, covers: coverShots(own) };
      }),
    authorization: headers.Authorization,
    hiddenCount: hidden.length,
    pendingCount: pendingShots(shots).length,
    pollMs: shotPollMs(shots),
    failedCount: retriableShots(shots, CAN_READ_SHOT_TEXT).length,
    visibleCount: shots.length,
    bucketCount: bucket ? bucket.items.length : null,
  };
}

const dashboardPollMs = (data) => data.pollMs;

// 목록 카드에 들어가는 작은 그림이에요(긴 변).
const COVER_WIDTH = 360;

function CategoryCard({ label, count, onPress, children }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`${label} ${count}개`} onPress={onPress} style={styles.cat}>
      <SketchBorder corner={24} />
      <View style={styles.cover}>
        {children}
        <View style={styles.coverEdge} pointerEvents="none" />
      </View>
      <View style={styles.catRow}>
        <Text style={styles.catLabel} numberOfLines={1}>{label}</Text>
        <Text style={styles.catCount}>{count}개</Text>
      </View>
    </Pressable>
  );
}

// 관심사마다 저장한 캡처 두 장과 이름, 개수를 보여 줘요. 숨긴 캡처는 맨 뒤에 같은 카드로 두고 그림은 보여 주지 않아요.
function CategoryGrid({ categories, hidden, authorization, navigation }) {
  return (
    <View style={styles.grid}>
      {categories.map((c) => (
        <CategoryCard key={c.category_id} label={c.label} count={c.count} onPress={() => navigation.navigate('ShotCategory', { cat: c.category_id })}>
          {[0, 1].map((slot) => {
            const shot = c.covers[slot];
            const blank = <View key={slot} style={[styles.slot, slot ? styles.slotDark : null]} />;
            if (!shot) return blank;
            return <ShotImage key={shot.shot_id} shot={shot} authorization={authorization} width={COVER_WIDTH} style={styles.slot} fallback={blank} />;
          })}
        </CategoryCard>
      ))}
      {hidden ? (
        <CategoryCard label="숨긴 캡처" count={hidden} onPress={() => navigation.navigate(HIDDEN_SHOTS_ROUTE, { total: hidden })}>
          <View style={[styles.slot, styles.slotHidden]}>
            <Icon paths={EYE_CLOSED} size={30} stroke="#8C8780" strokeWidth={1.6} />
          </View>
        </CategoryCard>
      ) : null}
    </View>
  );
}

// 제목, 상자 그림, 올해 저장한 캡처 수와 「하나씩 다시 보기」
function Heading({ total, onReview }) {
  return (
    <>
      <Text style={styles.eyebrow}>사진첩에서 발견했어요.</Text>
      <Text accessibilityRole="header" style={styles.title}>저장만 했던 올해</Text>
      <View style={styles.art} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        <SvgXml xml={SHOTS_BOX} width="100%" height="100%" />
      </View>
      <View style={styles.countRow}>
        <View style={styles.countText}>
          <Text style={styles.countLabel}>올해 저장한 캡처</Text>
          <Text style={styles.count}>{total ?? '-'}<Text style={styles.countUnit}> 장</Text></Text>
        </View>
        {onReview ? <PillButton label="하나씩 다시 보기" onPress={onReview} style={styles.reviewGap} /> : null}
      </View>
    </>
  );
}

// 캡처가 모두 숨겨지면 관심사가 비어 보여서, 왜 비었는지 알려 줘요(KAN-134).
function CategoryHeading({ visible, hidden, navigation }) {
  return (
    <>
      <View style={styles.sectionRow}>
        <Text accessibilityRole="header" style={styles.section}>관심사</Text>
        {visible ? (
          <Pressable accessibilityRole="button" accessibilityLabel="전체 캡처 보기" hitSlop={12} onPress={() => navigation.navigate('ShotCategory')} style={styles.all}>
            <Text style={styles.allLabel}>전체 보기</Text>
            <Icon paths={CHEVRON} size={14} stroke={color.muted} strokeWidth={2.4} />
          </Pressable>
        ) : null}
      </View>
      {hidden && !visible ? <Text style={styles.hiddenNote}>{ALL_HIDDEN_NOTE}</Text> : null}
    </>
  );
}

function BucketCard({ count, navigation }) {
  return (
    <Pressable accessibilityRole="button" onPress={() => navigation.navigate('Bucket')} style={styles.bucket}>
      <SketchBorder corner={24} />
      <View style={styles.bucketText}>
        <Text style={styles.bucketTitle}>{year + 1} 버킷리스트</Text>
        <Text style={styles.bucketSub}>다시 해 보고 싶은 것 {count}개</Text>
      </View>
      <Icon paths={ARROW} size={24} strokeWidth={2.4} />
    </Pressable>
  );
}

function RealShots({ navigation }) {
  const [counted] = useScreenshotCount();
  const [confirming, setConfirming] = useState(false);
  const { session } = useAuth();
  const owner = session?.user?.id ?? null;
  const upload = useShotUpload(owner);
  const { busy, notice } = upload;
  const total = upload.total ?? counted;
  // 분석 중인 캡처가 있을 때만 다시 불러요(KAN-144). 올리는 동안은 업로드와 겹쳐 느려져서 쉬고, 끝나면 poll이 바뀌며 한 번 새로 불러요.
  const { data, error, reload } = useShotQuery(readDashboard, !busy && dashboardPollMs);

  const startUpload = () => {
    setConfirming(false);
    startShotUpload(year, owner);
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <Snow />
      <ScrollView contentContainerStyle={styles.content}>
        <Heading total={total} onReview={data?.visibleCount ? () => navigation.navigate('ShotDetail') : null} />
        <View style={styles.upload}>
          {CAN_READ_SCREENSHOTS ? (
            <Button label={busy ? UPLOAD.busy : UPLOAD.label} onPress={() => setConfirming(true)} disabled={busy} />
          ) : <Text style={styles.heroLabel}>캡처는 아이폰 앱에서 올릴 수 있어요.</Text>}
          {/* 올린 결과와 분석 중인 수를 한 줄로 보여 줘요. */}
          {notice || data?.pendingCount ? (
            <Text accessibilityLiveRegion="polite" style={styles.status}>
              {[notice, data?.pendingCount ? `${data.pendingCount}장${notice ? '은' : ''} 분석 중이에요.` : ''].filter(Boolean).join(' ')}
            </Text>
          ) : null}
          {data?.failedCount && !busy ? (
            <Button
              label={`분석하지 못한 캡처 ${data.failedCount}장 다시 분석`}
              variant="text"
              onPress={() => startShotRetry(owner)}
            />
          ) : null}
        </View>
        <CategoryHeading visible={data?.visibleCount} hidden={data?.hiddenCount} navigation={navigation} />
        <FormMessage>{error?.message}</FormMessage>
        {!data && !error ? <Text style={styles.heroLabel}>불러오는 중이에요.</Text> : null}
        {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : null}
        <CategoryGrid categories={data?.categories ?? []} hidden={data?.hiddenCount} authorization={data?.authorization} navigation={navigation} />
        {data && data.bucketCount !== null ? <BucketCard count={data.bucketCount} navigation={navigation} /> : null}
      </ScrollView>
      <TabBar navigation={navigation} current="Shots" />
      <ConfirmDialog
        visible={confirming}
        title={`${year}년 캡처를 분석할까요?`}
        body={UPLOAD.body}
        okLabel={UPLOAD.ok}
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
  const categories = CATEGORIES.map((c) => {
    const own = SHOTS.filter((s) => !s.hidden && s.category_id === c.category_id);
    return { ...c, count: own.length, covers: coverShots(own) };
  });

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <Snow />
      <ScrollView contentContainerStyle={styles.content}>
        <Heading total={total ?? SAMPLE_TOTAL} onReview={() => navigation.navigate('ShotDetail')} />
        <CategoryHeading visible={SHOTS.filter((s) => !s.hidden).length} hidden={hiddenCount} navigation={navigation} />
        <CategoryGrid categories={categories} hidden={hiddenCount} navigation={navigation} />
        <BucketCard count={bucketCount} navigation={navigation} />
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
  title: { fontSize: 30, fontWeight: '800', letterSpacing: -1, lineHeight: 39, color: color.text, marginBottom: 6 },
  art: { width: '100%', aspectRatio: 800 / 450, marginTop: -26, marginBottom: -22 },
  countRow: { flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', gap: 12 },
  countText: { gap: 4 },
  countLabel: { fontSize: 14, color: color.subtle },
  count: { fontSize: 64, fontWeight: '700', letterSpacing: -2.5, lineHeight: 68, color: color.text },
  countUnit: { fontSize: 22, fontWeight: '500', letterSpacing: 0 },
  reviewGap: { marginBottom: 8 },
  upload: { marginTop: 16, gap: 6 },
  heroLabel: { fontSize: 14, color: color.subtle },
  status: { fontSize: 14, lineHeight: 20, color: color.subtle, textAlign: 'center' },
  hiddenNote: { marginBottom: 12, fontSize: 13, lineHeight: 18, color: color.subtle },
  sectionRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginTop: 26, marginBottom: 12 },
  section: { fontSize: 20, fontWeight: '800', color: color.text },
  all: { flexDirection: 'row', alignItems: 'center', gap: 2 },
  allLabel: { fontSize: 14, fontWeight: '700', color: color.text },
  // 두 칸씩 놓아요. 카드가 홀수면 마지막 칸은 비워 둬요.
  grid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', rowGap: 10 },
  cat: { width: '48.5%', padding: 9, paddingBottom: 13, gap: 10, borderRadius: 24, backgroundColor: color.background },
  cover: { height: 88, borderRadius: 17, overflow: 'hidden', flexDirection: 'row', gap: 2 },
  coverEdge: { position: 'absolute', left: 0, right: 0, top: 0, bottom: 0, borderRadius: 17, borderWidth: 1, borderColor: 'rgba(30,26,23,0.16)' },
  slot: { flex: 1, backgroundColor: '#E8E8ED' },
  slotDark: { backgroundColor: '#DADBE0' },
  slotHidden: { alignItems: 'center', justifyContent: 'center', backgroundColor: '#F7F6F4' },
  catRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', gap: 6, paddingHorizontal: 8 },
  catLabel: { flexShrink: 1, fontSize: 16, fontWeight: '800', letterSpacing: -0.3, color: color.text },
  catCount: { fontSize: 13, color: color.muted },
  bucket: { marginTop: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 18, paddingHorizontal: 22, borderRadius: 24, backgroundColor: color.soft },
  bucketText: { gap: 2 },
  bucketTitle: { fontSize: 17, fontWeight: '800', color: color.text },
  bucketSub: { fontSize: 13, color: color.muted },
});
