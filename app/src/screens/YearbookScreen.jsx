import * as Clipboard from 'expo-clipboard';
import * as MediaLibrary from 'expo-media-library/legacy';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AppState, Linking, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { UPLOAD } from '../art/icons';
import Button from '../components/Button';
import Icon from '../components/Icon';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import SketchPill from '../components/SketchPill';
import YearbookGallery from '../components/YearbookGallery';
import { groupYearPhotos, loadYear, pickForMonth } from '../photos/library';
import { useYearbookScorer } from '../photos/nimaForYearbook';
import { fillYearbookMonths } from '../photos/yearbookPicking';
import { useYearbookPerformance, yearbookPerformanceLine, yearbookTimingSources } from '../photos/yearbookPerformance';
import { yearbookPhotos } from '../photos/yearbookPhotos';
import { myPhoto, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color, font } from '../theme';

// 07.8 이어북 (각자 버전)
// 이어북은 두 사람이 같이 보는 게 아니라 각자 하나씩 가져요. 그래서 제목에는 내 이름만 넣어요.
// 달마다 한 장씩, 열두 달을 이어서 보여 줘요.
// 1순위: 이 방에서 둘 다 「맞아요」한 순간 / 2순위: 그 달 내 앨범에서 자동으로 고른 사진 / 없으면 빈 달
// 내 앨범 사진은 휴대폰 안에서만 고르고 서버로 보내지 않아요.
const FRAME_MS = 2500;
const TIMING_TARGETS = [
  { label: '100장', count: 100 },
  { label: '500장', count: 500 },
  { label: '1,000장', count: 1000 },
];
const CUSTOM_TIMING_TARGET = { label: '직접 선택', minCount: 401 };
const seconds = (ms) => (ms / 1000).toFixed(2);
const emptyMessages = {
  pending: '이 달의 사진을 고르는 중이에요',
  no_photos: '이 달은 사진이 없어요',
  below_quality_threshold: '이 달에 화질 기준을 통과한 사진이 없어요',
  unavailable: '이 달은 사진을 확인할 수 없어요',
  no_permission: '사진 접근을 허용하면 이 달을 채울 수 있어요',
};

export default function YearbookScreen({ navigation, route }) {
  const { roomId } = route.params ?? {};
  const { data, now, loaded, myName, friendName } = useLinking(roomId, { poll: true });
  const { loadScorer, loadPersonDetector, modelView } = useYearbookScorer();
  const year = new Date().getFullYear();
  const [album, setAlbum] = useState({});
  const [emptyStatus, setEmptyStatus] = useState('pending');
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [scan, setScan] = useState(0);
  const [canAskAgain, setCanAskAgain] = useState(true);
  const [limited, setLimited] = useState(false);
  const [selection, setSelection] = useState(null);
  const [photosDone, setPhotosDone] = useState(0);
  const opensGallery = route.params?.pickFromLibrary && Platform.OS === 'ios' && !yearbookPhotos;
  const [picking, setPicking] = useState(Boolean(opensGallery));
  const [pickerError, setPickerError] = useState('');

  const [timingEnabled, setTimingEnabled] = useState(false);
  const [measurement, setMeasurement] = useState(null);
  const [measurements, setMeasurements] = useState({});
  const pendingTiming = useRef(null);
  const choosingPhotos = useRef(false);
  const canMeasure = typeof yearbookPhotos?.pickerClockMs === 'function';
  const isMeasuring = Boolean(measurement && measurement.phase !== 'error');
  useYearbookPerformance(yearbookPhotos, isMeasuring, pendingTiming);

  const failMeasurement = useCallback((timing, message) => {
    if (!timing || pendingTiming.current !== timing) return;
    pendingTiming.current = null;
    setMeasurement({ phase: 'error', message });
  }, []);

  const completeMeasurement = useCallback((timing) => {
    if (pendingTiming.current !== timing || timing.elapsedMs === undefined || timing.completeMs === undefined) return;
    pendingTiming.current = null;
    setMeasurement(null);
    setMeasurements((previous) => ({ ...previous, [timing.target]: { ...timing } }));
  }, []);

  const linked = useMemo(() => {
    const months = {};
    for (const moment of data ? recapItems(data, now) : []) {
      const capturedAt = myPhoto(moment).captured_at;
      if (!capturedAt) continue;
      const date = new Date(capturedAt);
      if (date.getFullYear() !== year) continue;
      const month = date.getMonth() + 1;
      if (!months[month]) months[month] = moment;
    }
    return months;
  }, [data, now, year]);
  const confirmedKey = Object.keys(linked).join(',');

  useEffect(() => {
    if (!loaded || picking) return undefined;
    let alive = true;
    const confirmedMonths = new Set(confirmedKey ? confirmedKey.split(',').map(Number) : []);
    setAlbum({});
    setPhotosDone(0);
    setEmptyStatus('pending');
    setLimited(false);
    setIndex(0);
    const timing = selection?.timing;
    (async () => {
      if (confirmedMonths.size === 12) {
        failMeasurement(timing, '모든 달에 이미 잇기 사진이 있어요.');
        return;
      }
      try {
        let months = selection?.months;
        if (!months) {
          let perm = await MediaLibrary.getPermissionsAsync(false, ['photo']);
          if (!alive) return;
          if (!perm.granted && perm.canAskAgain && Platform.OS !== 'web') {
            perm = await MediaLibrary.requestPermissionsAsync(false, ['photo']);
          }
          if (!alive) return;
          if (!perm.granted) {
            setCanAskAgain(perm.canAskAgain && Platform.OS !== 'web');
            setEmptyStatus('no_permission');
            return;
          }
          setLimited(perm.accessPrivileges === 'limited');
          months = await loadYear(year, Infinity, () => !alive);
        }
        if (!alive) return;
        const photosByMonth = new Map(months.map(({ month, photos }) => [month, photos]));
        if (timing) timing.candidateCount = months.reduce((count, { month, photos }) =>
          count + (confirmedMonths.has(month) ? 0 : photos.length), 0);
        const monthMs = {};
        let monthStart = timing ? yearbookPhotos.pickerClockMs() : null;
        await fillYearbookMonths({
          confirmedMonths,
          loadMonth: async (month) => photosByMonth.get(month) ?? [],
          loadScorer,
          loadPersonDetector,
          pickFallback: pickForMonth,
          onMonth: (month, result) => {
            if (monthStart !== null && !confirmedMonths.has(month)) {
              const end = yearbookPhotos.pickerClockMs();
              monthMs[month] = end - monthStart;
              monthStart = end;
            }
            setAlbum((previous) => ({ ...previous, [month]: result }));
            if (timing && pendingTiming.current === timing) {
              if (result.status === 'fallback') timing.fallback = true;
              if (!timing.month && result.photo) {
                timing.month = month;
                setIndex(month);
                setMeasurement({ phase: 'displaying', timing });
              }
            }
          },
          onPhotoDone: selection ? () => setPhotosDone((count) => count + 1) : undefined,
          isCancelled: () => !alive,
        });
        if (alive && timing && pendingTiming.current === timing) {
          if (timing.month) {
            timing.monthMs = monthMs;
            timing.completeMs = yearbookPhotos.pickerClockMs() - timing.startedAtMs;
            completeMeasurement(timing);
          } else {
            failMeasurement(timing, '표시할 수 있는 대표사진을 고르지 못했어요.');
          }
        }
      } catch {
        if (alive) {
          setEmptyStatus('unavailable');
          failMeasurement(timing, '사진 추천 중 문제가 생겼어요.');
        }
      }
    })();
    return () => {
      alive = false;
    };
  }, [loaded, confirmedKey, roomId, scan, year, loadScorer, loadPersonDetector, selection, picking, failMeasurement, completeMeasurement]);

  useEffect(() => {
    if (emptyStatus !== 'no_permission' || canAskAgain || Platform.OS === 'web') return undefined;
    const listener = AppState.addEventListener('change', (state) => {
      if (state !== 'active') return;
      MediaLibrary.getPermissionsAsync(false, ['photo']).then(({ granted }) => {
        if (granted) setScan((value) => value + 1);
      }).catch(() => {});
    });
    return () => listener.remove();
  }, [emptyStatus, canAskAgain]);

  const frames = useMemo(() => {
    const list = [{ kind: 'intro' }];
    for (let month = 1; month <= 12; month += 1) {
      const l = linked[month];
      const a = album[month]?.photo;
      if (l) list.push({ kind: 'photo', month, uri: myPhoto(l).preview_url, date: new Date(myPhoto(l).captured_at), linked: true });
      else if (a) list.push({ kind: 'photo', month, uri: a.uri, date: new Date(a.creationTime), linked: false });
      else list.push({ kind: 'empty', month, status: album[month]?.status ?? emptyStatus });
    }
    return list;
  }, [linked, album, emptyStatus]);

  const nextPending = frames[(index + 1) % frames.length].status === 'pending';
  useEffect(() => {
    if (paused || nextPending || isMeasuring) return undefined;
    const timer = setTimeout(() => setIndex((i) => (i + 1) % frames.length), FRAME_MS);
    return () => clearTimeout(timer);
  }, [index, paused, nextPending, frames.length, isMeasuring]);

  const f = frames[index];

  const measurementFrame = measurement?.phase === 'displaying' && f.kind === 'photo' && !f.linked && f.month === measurement.timing.month;

  const confirmPhotos = (result, measure = false) => {
    const months = groupYearPhotos(result.photos, year);
    const yearCount = months.reduce((total, month) => total + month.photos.length, 0);
    let timing = null;
    if (measure) {
      const target = TIMING_TARGETS.find(({ count }) => count === result.selectedCount)?.label
        ?? (result.selectedCount >= CUSTOM_TIMING_TARGET.minCount ? CUSTOM_TIMING_TARGET.label : null);
      if (target && Number.isFinite(result.timing?.startedAtMs)) {
        timing = { ...result.timing, target, selectedCount: result.selectedCount };
        setMeasurement({ phase: 'analyzing' });
      } else {
        setMeasurement({
          phase: 'error',
          message: target ? '사진 선택 시간을 가져오지 못했어요.' : '측정하려면 사진 100장 또는 401장 이상을 골라 주세요.',
        });
      }
    }
    pendingTiming.current = timing;
    setSelection({
      months, yearCount, selectedCount: result.selectedCount,
      inaccessibleCount: result.selectedCount - result.photos.length, timing,
    });
    setPicking(false);
  };

  const choosePhotos = async (automaticCount) => {
    if (picking || choosingPhotos.current) return;
    const automatic = automaticCount !== undefined;
    pendingTiming.current = null;
    setMeasurement(null);
    setPicking(true);
    setPickerError('');
    if (!yearbookPhotos) return;
    choosingPhotos.current = true;
    try {
      if (automatic) {
        const startedAtMs = yearbookPhotos.pickerClockMs();
        const months = await loadYear(year, Infinity, undefined, automaticCount);
        const photos = months.flatMap((month) => month.photos);
        if (photos.length < automaticCount) {
          setPickerError(`${automaticCount}장 측정에는 올해 사진 ${automaticCount}장이 필요해요. 접근 가능한 사진은 ${photos.length}장이에요.`);
          return;
        }
        confirmPhotos({ photos, selectedCount: photos.length, timing: { startedAtMs, source: 'automatic' } }, true);
      } else {
        const result = await yearbookPhotos.pickPhotos();
        if (result) confirmPhotos(result, timingEnabled);
      }
    } catch {
      setPickerError(automatic ? '올해 사진을 읽지 못했어요. 사진 접근 권한을 확인해 주세요.'
        : '사진 보관함을 열지 못했어요. 사진 접근 권한을 확인해 주세요.');
    } finally {
      choosingPhotos.current = false;
      setPicking(false);
    }
  };

  const recordMeasurement = (timing) => {
    if (pendingTiming.current !== timing || timing.elapsedMs !== undefined) return;
    const elapsedMs = yearbookPhotos.pickerClockMs() - timing.startedAtMs;
    if (!Number.isFinite(elapsedMs) || elapsedMs < 0) {
      failMeasurement(timing, '측정 시간을 확인할 수 없어요.');
      return;
    }
    timing.elapsedMs = elapsedMs;
    if (timing.completeMs === undefined) setMeasurement({ phase: 'finishing', timing });
    completeMeasurement(timing);
  };

  return (
    <Screen
      backgroundColor="#FFFFFF"
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      eyebrow={`${year} 이어북`}
      title={`${myName}의 올해`}
      footer={roomId ? (
        <>
          <Button onPress={() => navigation.navigate('Export', { roomId, from: 'yearbook' })}>
            <View style={styles.shareRow}>
              <Icon paths={UPLOAD} size={18} stroke={color.onPrimary} />
              <Text style={styles.shareLabel}>공유하기</Text>
            </View>
          </Button>
          <Button label="앨범으로" variant="secondary" onPress={() => navigation.reset({ index: 0, routes: [{ name: 'Home' }] })} />
        </>
      ) : null}
    >
      {modelView}
      {picking && !yearbookPhotos ? (
        <YearbookGallery year={year} onConfirm={confirmPhotos} onCancel={() => {
          if (opensGallery && !selection && navigation.canGoBack()) navigation.goBack();
          else setPicking(false);
        }} />
      ) : null}
      <Pressable accessibilityRole="button" accessibilityLabel="다음 장면" onPress={() => { if (!isMeasuring) setIndex((index + 1) % frames.length); }} style={styles.frame}>
        {f.kind === 'intro' ? (
          <View style={styles.intro}>
            <Text style={styles.introYear}>{year}</Text>
            <Text style={styles.introTitle}>{myName}</Text>
            <Text style={styles.introSub}>열두 달, 열두 장</Text>
          </View>
        ) : f.kind === 'empty' ? (
          <View style={styles.intro}>
            <Text style={styles.badgeText}>{f.month}월</Text>
            <Text style={styles.emptyText}>{emptyMessages[f.status]}</Text>
          </View>
        ) : (
          <>
            <PhotoBox
              key={selection?.timing?.startedAtMs}
              uri={f.uri}
              radius={0}
              style={StyleSheet.absoluteFill}
              onDisplay={measurementFrame ? () => recordMeasurement(measurement.timing) : undefined}
              onError={measurementFrame ? () => failMeasurement(measurement.timing, '대표사진을 화면에 불러오지 못했어요.') : undefined}
            />
            <View style={styles.badge}>
              <Text style={styles.badgeText}>{f.month}월{f.linked ? `, ${friendName}님과` : ''}</Text>
            </View>
            <View style={styles.caption}>
              <Text style={styles.captionText}>{f.month}월 {f.date.getDate()}일</Text>
            </View>
          </>
        )}
      </Pressable>

      <View style={styles.controls}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={paused ? '재생' : '일시정지'}
          onPress={() => setPaused((p) => !p)}
          style={styles.play}
        >
          <SketchPill round />
          <View>
            <Svg width={15} height={15} viewBox="0 0 24 24">
              <Path d={paused ? 'M8 5v14l11-7z' : 'M7 5h3.5v14H7zM13.5 5H17v14h-3.5z'} fill={color.onPrimary} />
            </Svg>
          </View>
        </Pressable>
        <View style={styles.segs}>
          {frames.map((_, k) => (
            <View key={k} style={styles.seg}>
              <View style={[styles.segFill, { width: k < index ? '100%' : k === index ? '50%' : '0%' }]} />
            </View>
          ))}
        </View>
      </View>
      {frames.some((frame) => frame.status === 'pending')
        ? <Text accessibilityLiveRegion="polite" style={styles.loading}>올해 사진을 월별로 고르는 중 · {Object.keys(album).length + Object.keys(linked).length}/12개월</Text>
        : null}
      {selection ? (
        <Text accessibilityLiveRegion="polite" style={styles.loading}>
          선택 {selection.selectedCount}장, 올해 사진 {selection.yearCount}장
          {selection.inaccessibleCount ? `, 확인할 수 없는 사진 ${selection.inaccessibleCount}장` : ''}
          {photosDone > 0 ? `, 확인 ${photosDone}장` : ''}
        </Text>
      ) : null}
      {limited ? <Text style={styles.loading}>허용한 사진으로 골라요. 올해 사진 전체를 보려면 설정에서 전체 접근을 허용해 주세요.</Text> : null}
      {Platform.OS === 'ios' && loaded && Object.keys(linked).length < 12 && emptyStatus !== 'no_permission' ? (
        <>
          <Button label="사진 보관함에서 고르기" variant="secondary" onPress={() => choosePhotos()} disabled={picking} />
          {canMeasure ? (
            <Button label={timingEnabled ? '속도 측정 닫기' : '이어북 속도 측정'} variant="text" disabled={picking} onPress={() => {
              pendingTiming.current = null;
              setMeasurement(null);
              setTimingEnabled((enabled) => !enabled);
            }} />
          ) : null}
          {timingEnabled ? (
            <View style={styles.timing}>
              <Text style={styles.timingText}>자동 측정은 올해 찍은 최근 사진을 사용해요.</Text>
              {TIMING_TARGETS.map(({ count }) => (
                <Button key={count} label={`${count}장 자동 측정`} variant="secondary" disabled={picking} onPress={() => choosePhotos(count)} />
              ))}
              {measurement ? (
                <Text accessibilityLiveRegion="polite" style={styles.timingText}>
                  {measurement.phase === 'finishing' ? '첫 사진이 나왔어요. 나머지 달의 시간을 재는 중이에요.'
                    : measurement.phase === 'analyzing' ? '월별 대표사진을 고르는 중이에요.'
                    : measurement.phase === 'displaying' ? '첫 대표사진을 화면에 불러오는 중이에요.'
                    : measurement.message}
                </Text>
              ) : null}
              {[...TIMING_TARGETS, ...(measurements[CUSTOM_TIMING_TARGET.label] ? [CUSTOM_TIMING_TARGET] : [])].map(({ label }) => {
                const result = measurements[label];
                return (
                  <View key={label}>
                    <Text accessibilityLiveRegion="polite" style={styles.timingTotal}>
                      {result ? `${label} ${seconds(result.elapsedMs)}초` : `${label} 측정 전`}
                    </Text>
                    {result ? (
                      <Text style={styles.timingText}>
                        {yearbookTimingSources[result.source]}, 선택 {result.selectedCount}장, 후보 {result.candidateCount}장
                        {result.fallback ? ', 촬영일 기준으로 추천' : ''}
                      </Text>
                    ) : null}
                    {result ? (
                      <Text style={styles.timingText}>12개월 추천 {seconds(result.completeMs)}초
                        {result.performance?.peakMb >= 0 ? `, 최대 메모리 ${result.performance.peakMb.toFixed(1)}MiB` : ''}</Text>
                    ) : null}
                    {result?.source === 'check' ? (
                      <Text style={styles.timingText}>파란 체크부터 iOS 결과 수신까지 {seconds(result.resultsAtMs - result.startedAtMs)}초</Text>
                    ) : null}
                  </View>
                );
              })}
              {Object.keys(measurements).length > 0 ? (
                <Button label="측정 기록 복사" variant="text" onPress={async () => {
                  try {
                    await Clipboard.setStringAsync(Object.values(measurements).map(yearbookPerformanceLine).join('\n\n'));
                    setPickerError('');
                  } catch {
                    setPickerError('측정 기록을 복사하지 못했어요.');
                  }
                }} />
              ) : null}
            </View>
          ) : null}
          {selection ? (
            <Button label="올해 사진 전체에서 고르기" variant="text" onPress={() => {
              pendingTiming.current = null;
              setMeasurement(null);
              setSelection(null);
              setPickerError('');
            }} />
          ) : null}
          {pickerError ? <Text accessibilityLiveRegion="polite" style={styles.loading}>{pickerError}</Text> : null}
        </>
      ) : null}
      {emptyStatus === 'no_permission' && Platform.OS !== 'web' ? (
        <Button
          label={canAskAgain ? '사진 접근 허용' : '설정에서 사진 접근 허용'}
          variant="secondary"
          style={styles.pick}
          onPress={() => canAskAgain ? setScan((value) => value + 1) : Linking.openSettings().catch(() => {})}
        />
      ) : null}
      {Object.values(album).some((result) => result.status === 'fallback')
        ? <Text style={styles.loading}>이 환경에서는 촬영일을 기준으로 사진을 골랐어요.</Text>
        : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  frame: { alignSelf: 'center', width: 246, height: 437, borderRadius: 28, overflow: 'hidden', backgroundColor: '#F2F2F2', marginTop: 18 },
  intro: { flex: 1, justifyContent: 'center', gap: 8, paddingHorizontal: 24 },
  introYear: { fontSize: 13, fontWeight: '600', color: color.muted },
  introTitle: { fontSize: 28, fontWeight: '900', letterSpacing: -1, lineHeight: 34, color: color.text },
  introSub: { fontSize: 14, fontWeight: '600', color: color.subtle },
  emptyText: { fontSize: 15, color: '#595959' },
  badge: { position: 'absolute', left: 14, top: 14, height: 28, paddingHorizontal: 11, borderRadius: 14, backgroundColor: color.background, justifyContent: 'center' },
  badgeText: { fontSize: 12, fontWeight: '700', color: color.text },
  caption: { position: 'absolute', left: 16, right: 16, bottom: 16 },
  captionText: { fontSize: 17, fontWeight: '800', color: color.onPrimary, textShadowColor: 'rgba(0,0,0,0.4)', textShadowRadius: 6 },
  controls: { flexDirection: 'row', alignItems: 'center', gap: 14, width: 246, alignSelf: 'center', marginTop: 18 },
  play: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  shareRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  shareLabel: { ...font.button, color: color.onPrimary },
  segs: { flex: 1, flexDirection: 'row', gap: 3 },
  seg: { flex: 1, height: 4, borderRadius: 2, backgroundColor: color.avatar, overflow: 'hidden' },
  segFill: { height: 4, backgroundColor: color.text },
  pick: { marginTop: 18 },
  loading: { marginTop: 12, padding: 8, borderRadius: 6, backgroundColor: '#F2F2F2', textAlign: 'center', fontSize: 13, fontWeight: '500', color: '#595959' },
  timing: { gap: 8, padding: 12, borderRadius: 8, backgroundColor: '#F2F2F2' },
  timingText: { fontSize: 13, color: color.muted },
  timingTotal: { fontSize: 15, fontWeight: '700', fontVariant: ['tabular-nums'], color: color.text },
});
