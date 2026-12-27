import * as Clipboard from 'expo-clipboard';
import SketchPill from '../components/SketchPill';
import Icon from '../components/Icon';
import { UPLOAD } from '../art/icons';
import Svg, { Path } from 'react-native-svg';
import * as MediaLibrary from 'expo-media-library/legacy';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AppState, Linking, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { useAuth } from '../auth/AuthProvider';
import Button from '../components/Button';
import ConfirmDialog from '../components/ConfirmDialog';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import YearbookGallery from '../components/YearbookGallery';
import YearbookSuggestions from '../components/YearbookSuggestions';
import { DEMO_MODE, TARGET_YEAR, YEARBOOK_TIMING } from '../config';
import { seedYearbookTestBook, YEARBOOK_TEST_IMAGES, YEARBOOK_TEST_ROOM, YEARBOOK_TEST_SCENARIOS, yearbookTestRoom } from '../dev/yearbookTestRoom';
import { groupYearPhotos, loadYear, pickForMonth } from '../photos/library';
import { cameraPhotos, withoutScreenshots } from '../photos/screenshotFilter';
import { useYearbookScorer } from '../photos/nimaForYearbook';
import { readYearbookFavorite } from '../photos/yearbookFavorite';
import { albumPage, applyYearbookProposals, approvedYearbookLinks, blankYearbook, mergeYearbookRecommendations, reconcileYearbook, resolveYearbookPage, undoYearbookLink, YEARBOOK_MONTHS, yearbookProposals } from '../photos/yearbookBook';
import { fillYearbookMonths, pickYearbookPhoto, YEARBOOK_RECOMMENDATION_COUNT } from '../photos/yearbookPicking';
import { useYearbookPerformance, yearbookPerformanceLine, yearbookTimingSources } from '../photos/yearbookPerformance';
import { yearbookPhotos } from '../photos/yearbookPhotos';
import { loadYearbook, updateYearbook, yearbookKey } from '../photos/yearbookStore';
import { friendPhoto, myPhoto, partnerConfirmDone, recapItems } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color, font } from '../theme';

// 이어북은 내 사진으로 먼저 만들고, 방에서 공개된 잇기 사진을 달별로 적용할 수 있어요.
// 내 앨범 사진은 휴대폰 안에서만 고르고 서버로 보내지 않아요.
const FRAME_MS = 2500;
const TIMING_TARGETS = [
  { label: '100장', count: 100 },
  { label: '500장', count: 500 },
  { label: '1,000장', count: 1000 },
];
const CUSTOM_TIMING_TARGET = { label: '직접 선택', minCount: 401 };
const seconds = (ms) => (ms / 1000).toFixed(2);
const EMPTY_BOOK = blankYearbook();
const emptyMessages = {
  pending: '이 달의 사진을 고르는 중이에요',
  no_photos: '이 달은 사진이 없어요',
  all_filtered: '이 달은 필터를 통과한 사진이 없어요. 직접 사진을 골라 주세요.',
  below_quality_threshold: '이 달에 화질 기준을 통과한 사진이 없어요',
  unavailable: '이 달은 사진을 확인할 수 없어요',
  no_permission: '사진 접근을 허용하면 이 달을 채울 수 있어요',
};

export default function YearbookScreen({ navigation, route }) {
  const { roomId, personalFirst, returnTo, returnKind, offerLinks } = route.params ?? {};
  const testRoomOpen = DEMO_MODE && roomId === YEARBOOK_TEST_ROOM;
  const [scenario, setScenario] = useState('matched');
  const [revokedMonth, setRevokedMonth] = useState(null);
  const linking = useLinking(testRoomOpen ? null : roomId, { poll: true, tickMs: 1000 });
  const { now, loaded, myName, friendName } = linking;
  const { session, me } = useAuth();
  const { loadScorer, loadClassifier, modelView } = useYearbookScorer();
  const rankMonthPhotos = useCallback(async (photos, isCancelled) => {
    const score = await loadScorer().catch(() => null);
    if (!score || isCancelled()) return [];
    const classify = loadClassifier ? await loadClassifier().catch(() => null) : null;
    // 사진 바꾸기 화면의 「추천 사진」에도 캡처와 저장한 그림은 넣지 않아요(KAN-122).
    const result = await pickYearbookPhoto(cameraPhotos(photos), score, isCancelled, undefined, {
      classify, rankLimit: YEARBOOK_RECOMMENDATION_COUNT,
    });
    return result?.candidates ?? [];
  }, [loadScorer, loadClassifier]);
  const year = TARGET_YEAR;
  const fixture = useMemo(() => testRoomOpen ? yearbookTestRoom(year, YEARBOOK_TEST_IMAGES, { scenario, revokedMonth })
    : null, [testRoomOpen, year, scenario, revokedMonth]);
  const data = fixture?.data ?? linking.data;
  const name = fixture ? 'KAN-87 테스트 방' : roomId ? myName : me?.nickname || myName;
  const storageRoomId = fixture && scenario !== 'matched' ? `${roomId}-${scenario}` : roomId;
  const storeKey = yearbookKey(fixture ? 'kan-87-local-test' : session?.user.id ?? 'demo', year, storageRoomId);
  const [album, setAlbum] = useState({});
  const [savedBook, setSavedBook] = useState(null);
  const [photoIndex, setPhotoIndex] = useState(() => new Map());
  const [bookReady, setBookReady] = useState(false);
  const [editMonth, setEditMonth] = useState(null);
  const [showSuggestions, setShowSuggestions] = useState(Boolean(offerLinks));
  const [askReset, setAskReset] = useState(false);
  const [saveMessage, setSaveMessage] = useState('');
  const [savingBook, setSavingBook] = useState(false);
  const writing = useRef(false);
  const [emptyStatus, setEmptyStatus] = useState('pending');
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(testRoomOpen);
  const { height: windowHeight } = useWindowDimensions();
  const [scan, setScan] = useState(0);
  const [canAskAgain, setCanAskAgain] = useState(true);
  const [limited, setLimited] = useState(false);
  const [selection, setSelection] = useState(null);
  const [photosDone, setPhotosDone] = useState(0);
  const [yearPhotoCount, setYearPhotoCount] = useState(null);
  const opensGallery = route.params?.pickFromLibrary && Platform.OS === 'ios' && !yearbookPhotos;
  const [picking, setPicking] = useState(Boolean(opensGallery));
  const [pickerError, setPickerError] = useState('');

  const [timingEnabled, setTimingEnabled] = useState(false);
  const [measurement, setMeasurement] = useState(null);
  const [measurements, setMeasurements] = useState({});
  const pendingTiming = useRef(null);
  const choosingPhotos = useRef(false);
  const canMeasure = YEARBOOK_TIMING && typeof yearbookPhotos?.pickerClockMs === 'function';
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
  const links = useMemo(() => approvedYearbookLinks(data ? recapItems(data, now) : [], year, myPhoto, friendPhoto), [data, now, year]);
  const linksRef = useRef(links);
  useEffect(() => { linksRef.current = links; }, [links]);
  const linksKey = Object.keys(links.byId).sort().join(',');
  const linksKnown = !roomId || Boolean(data);
  const book = savedBook?.key === storeKey ? savedBook.book : EMPTY_BOOK;
  const proposals = yearbookProposals(book, links);
  const pages = useMemo(() => Object.fromEntries(YEARBOOK_MONTHS.map((month) => [
    month, resolveYearbookPage(month, book.months[month], links, photoIndex),
  ])), [book, links, photoIndex]);

  useEffect(() => {
    if (!loaded || picking) return undefined;
    let alive = true;
    setAlbum({});
    setPhotosDone(0);
    setYearPhotoCount(null);
    setEmptyStatus('pending');
    setLimited(false);
    setBookReady(false);
    setIndex(0);
    const timing = selection?.timing;
    (async () => {
      try {
        if (fixture) {
          const persisted = await updateYearbook(storeKey, (current) => {
            return alive ? seedYearbookTestBook(current, fixture, linksRef.current) : current;
          });
          if (alive) {
            setPhotoIndex(fixture.sources);
            setEmptyStatus('no_photos');
            setSavedBook({ key: storeKey, book: persisted });
            setIndex(revokedMonth ?? fixture.months[0]);
          }
          return;
        }
        const existing = await loadYearbook(storeKey);
        if (!alive) return;
        const approval = linksRef.current;
        let library = [];
        let fullAccess = false;
        let mayReadPhotos = true;
        {
          let perm = await MediaLibrary.getPermissionsAsync(false, ['photo']);
          if (!alive) return;
          if (!perm.granted && perm.canAskAgain && Platform.OS !== 'web') {
            perm = await MediaLibrary.requestPermissionsAsync(false, ['photo']);
          }
          if (!alive) return;
          if (!perm.granted) {
            setCanAskAgain(perm.canAskAgain && Platform.OS !== 'web');
            setEmptyStatus('no_permission');
            mayReadPhotos = false;
          }
          fullAccess = perm.granted && perm.accessPrivileges !== 'limited';
          setLimited(perm.accessPrivileges === 'limited');
          library = mayReadPhotos ? await loadYear(year, Infinity, () => !alive) : [];
        }
        if (!alive) return;
        // 사진 보관함에서 직접 고른 사진은 그대로 쓰고, 자동 추천은 캡처를 빼고 골라요.
        const months = selection?.months ?? withoutScreenshots(library);
        const byId = new Map(library.flatMap(({ photos }) => photos.map((photo) => [photo.id, photo])));
        setPhotoIndex(byId);
        if (mayReadPhotos) setYearPhotoCount(byId.size);
        const policy = { fullAccess, linksKnown };
        const base = reconcileYearbook(existing ?? EMPTY_BOOK, byId, approval, policy);
        setSavedBook({ key: storeKey, book: base });
        const photosByMonth = new Map(months.map(({ month, photos }) => [month, photos]));
        const confirmedMonths = new Set(YEARBOOK_MONTHS.filter((month) => {
          const entry = base.months[month];
          if (selection && entry?.source === 'auto' && photosByMonth.has(month)) return false;
          return Boolean(entry);
        }));
        const newPages = {};
        if (timing) timing.candidateCount = months.reduce((count, { month, photos }) =>
          count + (confirmedMonths.has(month) ? 0 : photos.length), 0);
        const monthMs = {};
        let monthStart = timing ? yearbookPhotos.pickerClockMs() : null;
        if (mayReadPhotos) await fillYearbookMonths({
          confirmedMonths,
          loadMonth: async (month) => photosByMonth.get(month) ?? [],
          loadScorer,
          loadClassifier,
          readFavorite: readYearbookFavorite,
          pickFallback: pickForMonth,
          rankLimit: YEARBOOK_RECOMMENDATION_COUNT,
          onMonth: (month, result) => {
            if (monthStart !== null && !confirmedMonths.has(month)) {
              const end = yearbookPhotos.pickerClockMs();
              monthMs[month] = end - monthStart;
              monthStart = end;
            }
            setAlbum((previous) => ({ ...previous, [month]: result }));
            if (result.photo) newPages[month] = albumPage(result.photo, 'auto', result.candidates);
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
        if (alive) {
          const persisted = await updateYearbook(storeKey, (current) => {
            if (!alive) return current;
            const hydrated = current.updatedAt ? reconcileYearbook(current, byId, approval, policy) : base;
            return mergeYearbookRecommendations(hydrated, base, newPages, Boolean(selection));
          });
          if (alive) setSavedBook({ key: storeKey, book: persisted });
        }
      } catch {
        if (alive) {
          setEmptyStatus('unavailable');
          setSaveMessage('이어북을 읽거나 저장하지 못했어요. 다시 열어 주세요.');
          failMeasurement(timing, '사진 추천 중 문제가 생겼어요.');
        }
      } finally {
        if (alive) setBookReady(true);
      }
    })();
    return () => {
      alive = false;
    };
  }, [loaded, linksKey, linksKnown, personalFirst, scan, storeKey, year, loadScorer, loadClassifier,
    selection, picking, fixture, revokedMonth, failMeasurement, completeMeasurement]);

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
    for (const month of YEARBOOK_MONTHS) {
      const page = pages[month];
      const a = album[month]?.photo;
      if (page.uri) list.push({ kind: 'photo', ...page, date: new Date(page.date), linked: page.source === 'linked' });
      else if (a && !bookReady) list.push({ kind: 'photo', month, uri: a.uri, date: new Date(a.creationTime), linked: false });
      else list.push({ kind: 'empty', month, status: album[month]?.status ?? (bookReady && emptyStatus === 'pending' ? 'no_photos' : emptyStatus) });
    }
    return list;
  }, [pages, album, emptyStatus, bookReady]);

  const nextPending = frames[(index + 1) % frames.length].status === 'pending';
  const hasPendingMonths = frames.some((frame) => frame.status === 'pending');
  const holdFrame = !bookReady;
  useEffect(() => {
    if (paused || nextPending || holdFrame || isMeasuring) return undefined;
    const timer = setTimeout(() => setIndex((i) => (i + 1) % frames.length), FRAME_MS);
    return () => clearTimeout(timer);
  }, [index, paused, nextPending, frames.length, holdFrame, isMeasuring]);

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

  const changeBook = async (edit) => {
    if (writing.current) return false;
    writing.current = true;
    setSavingBook(true);
    setSaveMessage('');
    try {
      const persisted = await updateYearbook(storeKey, edit);
      setSavedBook({ key: storeKey, book: persisted });
      return true;
    } catch {
      setSaveMessage('이어북을 저장하지 못했어요. 다시 시도해 주세요.');
      return false;
    } finally {
      writing.current = false;
      setSavingBook(false);
    }
  };

  const returnToRoom = () => {
    if (returnTo) navigation.popTo(returnTo, { roomId, ...(returnKind ? { kind: returnKind } : {}) });
    else if (navigation.canGoBack()) navigation.goBack();
    else navigation.navigate('Home');
  };
  const selectedMonth = f.month;
  const ownEntry = book.months[selectedMonth];
  const canEditPage = bookReady && selectedMonth && !savingBook;
  const linkedCount = Object.values(pages).filter((page) => page.source === 'linked').length;
  const recapReady = data ? partnerConfirmDone(data, now) : false;

  // 인스타 스토리에 넣을 이어북 사진: 지금 보고 있는 달, 없으면 첫 사진 달이에요(KAN-93).
  const storyCover = () => {
    const page = f?.kind === 'photo' ? f : frames.find((frame) => frame.kind === 'photo');
    return page ? { coverUri: page.uri, coverFriendUri: page.friendUri } : {};
  };
  // 이어북 영상에 넣을 달 사진(KAN-88). 사진이 있는 달만 순서대로예요.
  const videoParams = () => ({
    videoTitle: `${name}의 올해`,
    videoPages: frames.filter((frame) => frame.kind === 'photo').map(({ month, uri, friendUri }) => ({ month, uri, friendUri })),
  });

  const frameSize = yearbookFrameSize(windowHeight, bookReady && proposals.length > 0);

  return (
    <Screen
      backgroundColor="#FFFFFF"
      onBack={navigation.canGoBack() || returnTo ? returnToRoom : undefined}
      eyebrow={`${year} 이어북`}
      title={`${name}의 올해`}
      footer={roomId && !fixture ? (
        <>
          <Button onPress={() => navigation.navigate('Export', { roomId, from: 'yearbook', ...storyCover(), ...videoParams() })}>
            <View style={styles.shareRow}>
              <Icon paths={UPLOAD} size={18} stroke={color.onPrimary} />
              <Text style={styles.shareLabel}>공유하기</Text>
            </View>
          </Button>
          {returnTo
            ? <Button label="방으로 돌아가기" variant="secondary" onPress={returnToRoom} />
            : <Button label="앨범으로" variant="secondary" onPress={() => navigation.reset({ index: 0, routes: [{ name: 'Home' }] })} />}
        </>
      ) : !roomId && videoParams().videoPages.length ? (
        // 친구 없이 만든 이어북도 영상으로 저장하고 공유해요(KAN-144).
        <Button disabled={!bookReady} onPress={() => navigation.navigate('Export', { from: 'yearbook', ...storyCover(), ...videoParams() })}>
          <View style={styles.shareRow}>
            <Icon paths={UPLOAD} size={18} stroke={bookReady ? color.onPrimary : color.muted} />
            <Text style={[styles.shareLabel, !bookReady && { color: color.muted }]}>{bookReady ? '공유하기' : '사진을 고르는 중이에요'}</Text>
          </View>
        </Button>
      ) : null}
    >
      {modelView}
      {fixture && bookReady ? (
        <View style={styles.offer}>
          <Text style={styles.offerTitle}>테스트 상황</Text>
          <View style={styles.editActions}>
            {YEARBOOK_TEST_SCENARIOS.map(({ id, label }) => (
              <Button key={id} label={label} variant={scenario === id ? 'primary' : 'secondary'}
                disabled={savingBook}
                onPress={() => {
                  setShowSuggestions(false);
                  setRevokedMonth(null);
                  setScenario(id);
                }} />
            ))}
          </View>
          <Text accessibilityLiveRegion="polite" style={styles.loading}>
            {revokedMonth ? `${revokedMonth}월 친구 사진의 공개를 취소한 상태예요.`
              : scenario === 'waiting' ? '친구가 사진을 아직 제출하지 않았어요.'
                : scenario === 'empty' ? '분석 결과가 0건이에요.' : '두 달의 잇기 결과가 있어요.'}
          </Text>
          <View style={styles.editActions}>
            {fixture.months.map((month) => (
              <Button key={month} label={`${month}월 보기`} variant="secondary" onPress={() => {
                setPaused(true);
                setIndex(month);
              }} />
            ))}
          </View>
        </View>
      ) : null}
      {picking && !yearbookPhotos ? (
        <YearbookGallery year={year} onConfirm={confirmPhotos} onCancel={() => {
          if (opensGallery && !selection && navigation.canGoBack()) navigation.goBack();
          else setPicking(false);
        }} />
      ) : null}
      {editMonth ? (
        <YearbookGallery year={year} month={editMonth}
          candidates={book.months[editMonth]?.candidates ?? book.months[editMonth]?.previous?.candidates}
          rankPhotos={rankMonthPhotos}
          onCancel={() => setEditMonth(null)} onConfirm={async ({ photos: [photo], recommendations }) => {
            if (!photo) return;
            const saved = await changeBook((current) => ({
              ...current,
              months: { ...current.months, [editMonth]: albumPage(photo, 'manual', recommendations) },
              dismissed: links.byMonth[editMonth] ? { ...current.dismissed, [editMonth]: links.byMonth[editMonth].id } : current.dismissed,
            }));
            if (saved) {
              setPhotoIndex((previous) => new Map(previous).set(photo.id, photo));
              setEditMonth(null);
              setIndex(editMonth);
            }
          }} />
      ) : null}
      {showSuggestions && bookReady && proposals.length ? (
        <YearbookSuggestions proposals={proposals} pages={pages} friendName={friendName} busy={savingBook}
          onClose={() => setShowSuggestions(false)} onApply={async (chosen) => {
            if (await changeBook((current) => applyYearbookProposals(current,
              proposals.filter((pair) => linksRef.current.byId[pair.id]), chosen))) setShowSuggestions(false);
          }} />
      ) : null}
      {bookReady && proposals.length > 0 ? (
        <View style={styles.offer}>
          <Text style={styles.offerTitle}>{friendName}님과 함께한 달이 {proposals.length}개 있어요.</Text>
          <Button label="이어북에 넣을 달 고르기" variant="secondary" onPress={() => setShowSuggestions(true)} />
        </View>
      ) : !fixture && roomId && personalFirst && (data?.status === 'reviewing' || recapReady) ? (
        <Button label="친구와 찾은 순간 보기" variant="text"
          onPress={() => navigation.navigate(recapReady ? 'Recap' : 'Approve', { roomId })} />
      ) : null}
      <Pressable accessibilityRole="button" accessibilityLabel="다음 장면" disabled={holdFrame || isMeasuring} onPress={() => setIndex((index + 1) % frames.length)} style={[styles.frame, frameSize]}>
        {f.kind === 'intro' ? (
          <View style={styles.intro}>
            <Text style={styles.introYear}>{year}</Text>
            <Text style={styles.introTitle}>{name}</Text>
            <Text style={styles.introSub}>열두 달, 열두 장</Text>
          </View>
        ) : f.kind === 'empty' ? (
          <View style={styles.intro}>
            <Text style={styles.badgeText}>{f.month}월</Text>
            <Text style={styles.emptyText}>{emptyMessages[f.status]}</Text>
          </View>
        ) : (
          <>
            {f.friendUri ? (
              <View style={styles.pair}>
                <PhotoBox uri={f.uri} radius={0} style={styles.pairPhoto} />
                <PhotoBox uri={f.friendUri} radius={0} style={styles.pairPhoto} />
              </View>
            ) : (
              <PhotoBox
                key={selection?.timing?.startedAtMs}
                uri={f.uri}
                radius={0}
                style={StyleSheet.absoluteFill}
                onDisplay={measurementFrame ? () => recordMeasurement(measurement.timing) : undefined}
                onError={measurementFrame ? () => failMeasurement(measurement.timing, '대표사진을 화면에 불러오지 못했어요.') : undefined}
              />
            )}
            <View style={styles.badge}>
              <Text style={styles.badgeText}>{f.month}월{f.linked ? `, ${friendName}님과` : f.source === 'manual' ? ', 직접 고른 사진' : ''}</Text>
            </View>
            <View style={styles.caption}>
              <Text style={styles.captionText}>{f.month}월 {f.date.getDate()}일</Text>
            </View>
          </>
        )}
      </Pressable>

      <View style={[styles.controls, { width: frameSize.width }]}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={paused ? '재생' : '일시정지'}
          disabled={holdFrame}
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
      {canEditPage ? (
        <View style={styles.editActions}>
          {!fixture ? <Button label={`${selectedMonth}월 사진 바꾸기`} variant="text" onPress={() => {
            setPaused(true);
            setEditMonth(selectedMonth);
          }} /> : null}
          {fixture && ownEntry?.source === 'linked' ? (
            <Button label="친구 공개 철회 (시연)" variant="secondary" onPress={() => setRevokedMonth(selectedMonth)} />
          ) : null}
          {ownEntry?.source === 'linked' ? (
            <Button label="원래대로" variant="text" onPress={async () => {
              if (await changeBook((current) => undoYearbookLink(current, selectedMonth)) && !ownEntry.previous) setScan((value) => value + 1);
            }} />
          ) : null}
        </View>
      ) : null}
      {hasPendingMonths
        ? <Text accessibilityLiveRegion="polite" style={styles.loading}>
          {!selection && yearPhotoCount === null ? '올해 사진 전체를 불러오는 중이에요.'
            : `${!selection && yearPhotoCount !== null ? `올해 사진 ${yearPhotoCount}장에서 ` : ''}월별 대표사진을 고르는 중이에요 (${frames.slice(1).filter((frame) => frame.status !== 'pending').length}/12개월).`}
        </Text>
        : null}
      {selection ? (
        <Text accessibilityLiveRegion="polite" style={styles.loading}>
          선택 {selection.selectedCount}장, 올해 사진 {selection.yearCount}장
          {selection.inaccessibleCount ? `, 확인할 수 없는 사진 ${selection.inaccessibleCount}장` : ''}
          {photosDone > 0 ? `, 확인 ${photosDone}장` : ''}
        </Text>
      ) : null}
      {limited ? <Text style={styles.loading}>허용한 사진으로 골라요. 올해 사진 전체를 보려면 설정에서 전체 접근을 허용해 주세요.</Text> : null}
      {!fixture && Platform.OS === 'ios' && loaded && linkedCount < 12 && emptyStatus !== 'no_permission' ? (
        <>
          <View style={styles.pickGap}>
            <Button label="사진 보관함에서 고르기" variant="secondary" onPress={() => choosePhotos()} disabled={picking} />
          </View>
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
            <Button label="올해 사진 전체로 만들기" variant="secondary" onPress={() => {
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
          onPress={() => canAskAgain ? setScan((value) => value + 1) : Linking.openSettings().catch(() => {})}
        />
      ) : null}
      {Object.values(album).some((result) => result.classifierUnavailable)
        ? <Text style={styles.loading}>일부 달은 문서나 화면을 찍은 사진을 거르지 못하고 골랐어요.</Text>
        : null}
      {Object.values(album).some((result) => result.status === 'fallback')
        ? <Text style={styles.loading}>이 환경에서는 촬영일을 기준으로 사진을 골랐어요.</Text>
        : null}
      {bookReady && Object.keys(book.months).length > 0 ? (
        <Button label="처음부터 다시 고르기" variant="text" disabled={savingBook} onPress={() => setAskReset(true)} />
      ) : null}
      {saveMessage ? <Text accessibilityLiveRegion="polite" style={styles.loading}>{saveMessage}</Text> : null}
      <ConfirmDialog visible={askReset} title="이어북을 다시 고를까요?" body="이 이어북의 달별 선택을 비우고 올해 사진으로 다시 골라요."
        okLabel="다시 고르기" onCancel={() => setAskReset(false)} onOk={async () => {
          setAskReset(false);
          if (await changeBook(() => blankYearbook())) {
            if (fixture) setRevokedMonth(null);
            setScan((value) => value + 1);
          }
        }} />
    </Screen>
  );
}

// 첫 화면에서 재생 버튼까지 하단 버튼에 가리지 않게, 화면 높이에 맞춰 9:16 프레임을 줄여요.
const FRAME_MAX = { width: 246, height: 437 };
const FRAME_MIN_HEIGHT = 320;
// 제목, 달 버튼, 아래 고정 버튼 두 개(공유하기, 돌아가기) 자리를 빼요. 360이면 iPhone 17에서 아래 버튼이 가려졌어요(KAN-122).
const FRAME_RESERVED = 460;
const OFFER_HEIGHT = 120;

export function yearbookFrameSize(windowHeight, hasOffer) {
  const room = windowHeight - FRAME_RESERVED - (hasOffer ? OFFER_HEIGHT : 0);
  const height = Math.round(Math.max(FRAME_MIN_HEIGHT, Math.min(FRAME_MAX.height, room)));
  return { width: Math.round((height * FRAME_MAX.width) / FRAME_MAX.height), height };
}

const styles = StyleSheet.create({
  frame: { alignSelf: 'center', width: 246, height: 437, borderRadius: 28, overflow: 'hidden', backgroundColor: '#F2F2F2', marginTop: 18 },
  intro: { flex: 1, justifyContent: 'center', gap: 8, paddingHorizontal: 24 },
  introYear: { fontSize: 13, fontWeight: '600', color: color.muted },
  introTitle: { fontSize: 28, fontWeight: '900', letterSpacing: -1, lineHeight: 34, color: color.text },
  introSub: { fontSize: 14, fontWeight: '600', color: color.subtle },
  emptyText: { fontSize: 15, color: '#595959' },
  badge: { position: 'absolute', left: 14, top: 14, minHeight: 28, paddingHorizontal: 11, paddingVertical: 4, borderRadius: 14, backgroundColor: color.background, justifyContent: 'center' },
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
  pickGap: { marginTop: 8 },
  loading: { marginTop: 12, padding: 8, borderRadius: 6, backgroundColor: '#F2F2F2', textAlign: 'center', fontSize: 13, fontWeight: '500', color: '#595959' },
  playText: { color: color.onPrimary, fontSize: 13, fontWeight: '900' },
  offer: { borderWidth: 1, borderColor: color.line, borderRadius: 16, padding: 12, gap: 8, marginTop: 12, backgroundColor: color.background },
  offerTitle: { fontSize: 14, color: color.ink, fontWeight: '700' },
  pair: { ...StyleSheet.absoluteFill, flexDirection: 'row', gap: 3, backgroundColor: color.background },
  pairPhoto: { flex: 1 },
  editActions: { flexDirection: 'row', justifyContent: 'center', gap: 12, marginTop: 4 },
  timing: { gap: 8, padding: 12, borderRadius: 8, backgroundColor: '#F2F2F2' },
  timingText: { fontSize: 13, color: color.muted },
  timingTotal: { fontSize: 15, fontWeight: '700', fontVariant: ['tabular-nums'], color: color.text },
});
