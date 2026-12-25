import { Image } from 'expo-image';
import * as MediaLibrary from 'expo-media-library/legacy';
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, FlatList, Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { submitPhotoIds } from '../api/linking';
import { FormMessage } from '../components/FieldGroup';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Button from '../components/Button';
import Check from '../components/Check';
import SketchBorder from '../components/SketchBorder';
import SketchCard from '../components/SketchCard';
import Screen from '../components/Screen';
import { DEMO_MODE, PHOTO_MAX_COUNT, PHOTO_UPLOAD_MAX_COUNT, TARGET_YEAR } from '../config';
import { rankByMinutes, rankPhotos } from '../photos/autoPick';
import { uploadLibraryPhoto } from '../photos/linkingUpload';
import { mapLimit } from '../photos/mapLimit';
import { dayPickIds, spreadPick } from '../photos/dayPick';
import { loadYear } from '../photos/library';
import {
  EMPTY_SELECTION, addPhotos, dayKey, fillSelection, isSelected, keepAvailable, libraryRows, pickedRows, removePhotos, selectedCount,
} from '../photos/photoSelection';
import { loadSubmittedPhotos, rememberPhotos } from '../photos/submittedPhotos';
import { useTimeMatch } from '../photos/useTimeMatch';
import { requestNotifications, shouldAskNotifications } from '../push/pushTokens';
import { submitPhotos } from '../rooms/linkingMock';
import { nudgeFriend } from '../rooms/nudgeFriend';
import { color, font, space } from '../theme';

// 04 사진 고르기
// 한 해 회고라서 TARGET_YEAR(2026년)에 찍은 사진만 보여 줘요. 두 사람이 동의하면 서로 찍은 시각을 맞춰서,
// 친구도 사진을 찍던 때의 사진을 앱이 먼저 골라 둬요(KAN-143, useTimeMatch). 「고른 사진」에서 확인하며 빼거나 「전체 사진」에서 날짜나 한 장씩 더해요. 앱이 고른 사진도 제출을 눌러야 올라가요.
// 서버도 같은 해 사진만 분석해서, 기기 시계가 다른 해여도 2026년으로 고정해요(KAN-42).
const UPLOAD_CONCURRENCY = 4;
// 날짜를 눌렀을 때 한 번에 고르는 최대 장수. 하루가 자리를 다 차지하면 다른 날을 찾지 못해요. 더 넣고 싶으면 한 장씩 눌러요.
const DAY_PICK_MAX = 12;
// PHOTO_MAX_COUNT가 0이면 제한 없이 골라요.
const LIMIT = PHOTO_MAX_COUNT > 0 ? PHOTO_MAX_COUNT : null;

export default function SelectScreen({ navigation, route }) {
  const { roomId } = route.params;
  const [permission, requestPermission] = MediaLibrary.usePermissions();
  const year = TARGET_YEAR;
  const [months, setMonths] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [reload, setReload] = useState(0);
  const [scanned, setScanned] = useState(0);
  const [selection, setSelection] = useState(EMPTY_SELECTION);
  const [view, setView] = useState('picked');
  const [history, setHistory] = useState({ submitted: [], uploaded: [] });
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [uploadDone, setUploadDone] = useState(0);
  const [submitError, setSubmitError] = useState('');
  const uploaded = useRef(new Map());
  const submitting = useRef(false);

  const granted = permission?.granted;
  const limited = permission?.accessPrivileges === 'limited';

  // 사진 접근을 일부만 허용했으면, 고를 수 있는 사진을 더 추가하는 창을 띄워요.
  const addMorePhotos = async () => {
    try {
      await MediaLibrary.presentPermissionsPickerAsync();
    } catch {
      Linking.openSettings();
    }
    setReload((n) => n + 1);
  };

  useEffect(() => {
    if (permission && !permission.granted && permission.canAskAgain) requestPermission();
  }, [permission, requestPermission]);

  useEffect(() => {
    if (!granted) return undefined;
    let alive = true;
    setMonths(null);
    setScanned(0);
    setLoadError('');
    Promise.all([
      loadYear(year, Infinity, () => !alive, Infinity, (n) => alive && setScanned(n)),
      loadSubmittedPhotos(roomId),
    ])
      .then(([data, saved]) => {
        if (!alive) return;
        setHistory(saved);
        setMonths(data);
      })
      .catch((error) => {
        if (!alive) return;
        setLoadError(error?.message || '사진을 불러오지 못했어요.');
        setMonths([]);
      });
    return () => {
      alive = false;
    };
  }, [granted, year, reload, roomId]); // year는 TARGET_YEAR로 고정

  const allPhotos = useMemo(() => (months || []).flatMap((m) => m.photos), [months]);
  const dayOf = useMemo(() => new Map(allPhotos.map((p) => [p.id, dayKey(p.creationTime)])), [allPhotos]);
  const match = useTimeMatch(roomId, months && allPhotos, () => navigation.replace('Status', { roomId }));
  const matched = match.status === 'ready';
  const picking = matched || match.status === 'alone';
  const ranked = useMemo(
    () => (matched ? rankByMinutes(allPhotos, match.minutes) : rankPhotos(allPhotos)),
    [allPhotos, matched, match.minutes],
  );
  const libraryList = useMemo(() => libraryRows(months || []), [months]);
  const pickedList = useMemo(() => pickedRows(months || [], selection), [months, selection]);

  // 고를 순서가 정해지면(시각을 맞췄거나 혼자 고르기로 했으면) 빈자리를 채워요.
  useEffect(() => {
    if (!picking || allPhotos.length === 0) return;
    setSelection((prev) => fillSelection(keepAvailable(prev, dayOf), ranked, dayOf, fillOptions(history)));
    // 앱이 고를 사진이 없으면 전체 사진부터 보여 줘요.
    setView(ranked.length === 0 ? 'all' : 'picked');
  }, [picking, allPhotos, dayOf, ranked, history]);

  const waiting = match.status === 'waiting';
  const [canAskPush, setCanAskPush] = useState(false);
  useEffect(() => {
    if (waiting) shouldAskNotifications().then(setCanAskPush);
  }, [waiting]);
  const askPush = async () => {
    setCanAskPush(false);
    await requestNotifications().catch(() => {});
  };

  const count = selectedCount(selection);
  const over = LIMIT !== null && count > LIMIT;
  const canSubmit = consent && count > 0 && !over && !busy;

  const setMany = useCallback((ids, on) => {
    if (submitting.current) return;
    setSelection((prev) => (on ? addPhotos(prev, ids, ranked, LIMIT) : removePhotos(prev, ids)));
  }, [ranked]);
  const toggle = useCallback((id) => {
    if (submitting.current) return;
    setSelection((prev) => (isSelected(prev, id) ? removePhotos(prev, [id]) : addPhotos(prev, [id], ranked, LIMIT)));
  }, [ranked]);

  // 뺀 자리를 다른 날 사진으로 다시 채울 때 몇 장이 들어오는지 미리 세어 봐요.
  const refilled = useMemo(
    () => (LIMIT !== null && count < LIMIT ? fillSelection(selection, ranked, dayOf, fillOptions(history)) : selection),
    [selection, ranked, dayOf, history, count],
  );
  const refillCount = selectedCount(refilled) - count;

  const submit = async () => {
    if (!canSubmit || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setSubmitError('');
    const photos = allPhotos.filter(({ id }) => isSelected(selection, id));
    const submitted = photos.map(({ id }) => id);
    try {
      if (photos.length !== count) throw new Error('접근할 수 없는 사진이 있어요. 사진을 다시 골라 주세요.');
      if (DEMO_MODE) {
        await submitPhotos(roomId, photos);
        await rememberPhotos(roomId, { submitted });
        navigation.replace('Notify', { roomId, count });
        return;
      }
      // 한 장씩 차례로 올리면 장수만큼 오래 걸려서 최대 4장씩 동시에 줄이고 올려요(KAN-102). 제출 순서는 최근 사진부터예요.
      let done = 0;
      setUploadDone(0);
      const photoIds = await mapLimit(photos, UPLOAD_CONCURRENCY, async (photo) => {
        if (!uploaded.current.has(photo.id)) {
          const result = await uploadLibraryPhoto(roomId, photo);
          uploaded.current.set(photo.id, result.photo_id);
        }
        done += 1;
        setUploadDone(done);
        return uploaded.current.get(photo.id);
      });
      await submitPhotoIds(roomId, photoIds);
      await rememberPhotos(roomId, { submitted });
      // 알림 권한을 아직 안 물었으면 04.5에서 물어요. 1.0은 실제 모드에서 이 화면을 건너뛰었어요.
      if (await shouldAskNotifications()) navigation.replace('Notify', { roomId, count });
      else navigation.replace('Status', { roomId, count });
    } catch (error) {
      if (error.code === 'already_submitted') {
        navigation.replace('Status', { roomId });
        return;
      }
      setSubmitError(error.message || '사진을 제출하지 못했어요. 다시 시도해 주세요.');
    } finally {
      if (uploaded.current.size) await rememberPhotos(roomId, { uploaded: [...uploaded.current.keys()] });
      submitting.current = false;
      setBusy(false);
    }
  };

  // 개발용: 사진첩을 못 쓰는 곳(웹 미리보기 등)에서 예시 사진으로 다음 단계를 확인해요.
  const submitSamples = async () => {
    const base = new Date(year, 10, 14, 14, 30).getTime();
    const day = 24 * 60 * 60 * 1000;
    const samples = [0, 0, 0, 40, 40, 90].map((d, i) => ({ id: `sample-${i}`, uri: null, creationTime: base - d * day + i * 60000 }));
    await submitPhotos(roomId, samples);
    navigation.replace('Notify', { roomId, count: samples.length });
  };

  // 개발용: 후보가 많을 때(최대 MAX_CANDIDATES) 화면을 보려고, 달마다 이틀씩 사진 2장을 만들어 제출해요.
  const submitManySamples = async () => {
    const samples = [];
    for (let m = 11; m >= 0; m -= 1) {
      [20, 5].forEach((d) => {
        const t = new Date(year, m, d, 15, 0).getTime();
        [0, 1].forEach((k) => samples.push({ id: `many-${m}-${d}-${k}`, uri: null, creationTime: t + k * 60000 }));
      });
    }
    await submitPhotos(roomId, samples);
    navigation.replace('Notify', { roomId, count: samples.length });
  };

  const close = () => {
    if (submitting.current) return;
    if (navigation.canGoBack()) navigation.goBack();
    else navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  };

  let body;
  if (!permission) {
    body = <ActivityIndicator style={styles.loading} color={color.text} />;
  } else if (!granted) {
    body = (
      <View style={styles.denied}>
        <Text style={styles.deniedTitle}>사진 접근을 허용해 주세요</Text>
        <Text style={styles.deniedBody}>같이 보낸 날 사진을 고르려면 사진 접근이 필요해요. 일부만 허용해도 괜찮아요.</Text>
        <Button
          label={permission.canAskAgain ? '사진 접근 허용하기' : '설정에서 허용하기'}
          onPress={permission.canAskAgain ? requestPermission : () => Linking.openSettings()}
          style={styles.deniedButton}
        />
        {__DEV__ && DEMO_MODE ? <Button label="개발용: 예시 사진으로 제출" variant="text" onPress={submitSamples} /> : null}
        {__DEV__ && DEMO_MODE ? <Button label="개발용: 후보 24개 예시로 제출" variant="text" onPress={submitManySamples} /> : null}
      </View>
    );
  } else if (!months) {
    body = (
      <View style={styles.loading}>
        <ActivityIndicator color={color.text} />
        <Text accessibilityLiveRegion="polite" style={styles.loadingText}>
          {scanned > 0 ? `${year}년 사진 ${scanned.toLocaleString()}장을 살펴보고 있어요` : `${year}년 사진을 살펴보고 있어요`}
        </Text>
      </View>
    );
  } else if (months.length === 0) {
    body = (
      <View style={styles.denied}>
        <Text style={styles.empty}>
          {loadError ? `사진을 불러오지 못했어요. (${loadError})` : `${year}년에 찍은 사진이 없어요.`}
        </Text>
        {loadError ? <Button label="다시 불러오기" variant="secondary" onPress={() => setReload((n) => n + 1)} style={styles.deniedButton} /> : null}
        {limited ? <Button label="고를 수 있는 사진 추가하기" variant="secondary" onPress={addMorePhotos} style={styles.deniedButton} /> : null}
      </View>
    );
  } else if (match.status === 'checking') {
    body = <ActivityIndicator style={styles.loading} color={color.text} />;
  } else if (!picking) {
    body = (
      <SketchCard style={styles.matchCard}>
        <Text accessibilityRole="header" style={styles.deniedTitle}>{waiting ? '친구를 기다리고 있어요' : '친구와 찍은 시각을 맞춰 볼까요?'}</Text>
        {(waiting ? WAITING_LINES : ASK_LINES).map((line) => <Text key={line} style={styles.deniedBody}>{line}</Text>)}
        {waiting && canAskPush ? (
          <Pressable accessibilityRole="button" onPress={askPush} hitSlop={8}>
            <Text style={styles.dayToggle}>친구가 오면 알림 받기</Text>
          </Pressable>
        ) : null}
      </SketchCard>
    );
  }

  const ready = !body;
  // 시각을 맞출지 묻거나 친구를 기다리는 카드가 보일 때예요.
  const asking = Boolean(granted && months?.length && (match.status === 'ask' || waiting));
  const picked = view === 'picked';
  const noMatch = matched && ranked.length === 0;
  const description = !ready
    ? `${year}년 사진에서 친구와 같이 있던 날을 먼저 골라 드려요.`
    : noMatch
      ? '친구와 같은 때 찍은 사진을 찾지 못했어요. 같이 보낸 날이 있으면 날짜를 눌러 골라 주세요.'
      : !picked
        ? `날짜나 사진을 눌러 더해요.${LIMIT !== null && selection.auto.size > 0 ? ` ${LIMIT}장이 차면 앱이 고른 사진부터 빠져요.` : ''}`
        : history.submitted.length > 0
        ? '되도록 지난번과 다른 날로 골랐어요. 친구가 없던 날은 눌러서 빼고, 다른 날로 채워 주세요.'
        : matched
          ? '친구도 사진을 찍던 때의 사진이에요. 우연히 시각만 겹친 날이 있으면 눌러서 빼 주세요.'
        : '친구와 같이 있었을 만한 날로 먼저 골라 뒀어요. 친구가 없던 날은 눌러서 빼고, 다른 날로 채워 주세요.';
  const heading = (
    <View style={ready && styles.heading}>
      <Text accessibilityRole="header" style={styles.title}>사진 고르기</Text>
      {asking ? null : <Text style={styles.description}>{description}</Text>}
      {ready ? (
        <View accessibilityRole="tablist" style={styles.tabs}>
          <Tab label={`고른 사진 ${count}`} on={picked} onPress={() => setView('picked')} />
          <Tab label={`전체 사진 ${allPhotos.length.toLocaleString()}`} on={!picked} onPress={() => setView('all')} />
        </View>
      ) : null}
      {ready && limited ? (
        <Pressable accessibilityRole="button" onPress={addMorePhotos} style={styles.limited}>
          <Text style={styles.limitedText}>일부 사진만 허용했어요. 사진 더 추가하기 ›</Text>
        </Pressable>
      ) : null}
    </View>
  );

  const renderRow = ({ item }) => {
    if (item.type === 'photos') {
      return (
        <View style={styles.row}>
          {item.photos.map((photo) => (
            <PhotoTile key={photo.id} photo={photo} month={item.month} on={isSelected(selection, photo.id)} showDay={picked} onToggle={toggle} />
          ))}
        </View>
      );
    }
    if (item.type === 'month') {
      const all = !picked && item.ids.every((id) => isSelected(selection, id));
      return (
        <View style={styles.monthHead}>
          <Text style={styles.monthTitle}>
            {item.month}월  <Text style={styles.monthCount}>{item.count.toLocaleString()}장</Text>
          </Text>
          {/* 「전체 선택」은 그 달만으로 한도를 넘지 않을 때 보여 줘요. 이미 다 골랐으면 해제는 늘 보여요. */}
          {!picked && (all || LIMIT === null || item.ids.length <= LIMIT) ? (
            <Pressable accessibilityRole="button" onPress={() => setMany(item.ids, !all)} style={styles.monthToggle}>
              <SketchBorder corner={17} />
              <Text style={styles.monthToggleText}>{all ? '선택 해제' : '전체 선택'}</Text>
            </Pressable>
          ) : null}
        </View>
      );
    }
    // 날짜를 누르면 그날 사진을 골고루 골라요. 앱이 고른 사진은 자리를 내주니까 내가 고른 장수만 빼고 남은 자리를 세요(1.1).
    const inDay = item.ids.filter((id) => isSelected(selection, id)).length;
    const free = dayPickIds(item.ids, {
      limit: LIMIT,
      selectedCount: selection.mine.size,
      alreadyInDay: item.ids.filter((id) => selection.mine.has(id)).length,
    });
    const pick = spreadPick(item.ids, Math.min(free.length, DAY_PICK_MAX));
    const clear = inDay > 0 && inDay >= pick.length;
    const dayLabel = clear ? '선택 해제' : pick.length < item.ids.length ? `골고루 ${pick.length}장` : '이날 고르기';
    return (
      <View style={styles.dayHead}>
        <Text style={styles.dayTitle}>
          {item.month}월 {item.day}일  <Text style={styles.monthCount}>{item.ids.length}장</Text>
        </Text>
        {clear || pick.length > 0 ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`${item.month}월 ${item.day}일 ${dayLabel}`}
            onPress={() => setMany(clear ? item.ids : pick, !clear)}
            hitSlop={8}
          >
            <Text style={styles.dayToggle}>{dayLabel}</Text>
          </Pressable>
        ) : null}
      </View>
    );
  };

  return (
    <Screen
      scroll={!ready}
      onClose={close}
      headerRight={
        <>
          {LIMIT !== null && count > 0 ? (
            <View style={[styles.countChip, over && styles.countChipOver]} accessibilityLabel={`${LIMIT}장 중 ${count}장 선택`}>
              <SketchBorder corner={15} />
              <Text style={[styles.countText, over && styles.countTextOver]}>{count} / {LIMIT}</Text>
            </View>
          ) : null}
          {busy ? null : <AlbumOptionsButton roomId={roomId} canManage={false} />}
        </>
      }
      footer={ready ? (
        <SketchCard style={styles.footerCard}>
          {!busy && refillCount > 0 ? (
            <Pressable accessibilityRole="button" onPress={() => setSelection(refilled)} hitSlop={6} style={styles.refill}>
              <Text style={styles.refillText}>{LIMIT - count}자리가 비었어요</Text>
              <Text style={styles.dayToggle}>다른 날로 {refillCount}장 채우기</Text>
            </Pressable>
          ) : null}
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: consent }}
            onPress={() => setConsent((v) => !v)}
            style={styles.consent}
          >
            <Check on={consent} size={20} />
            <Text style={styles.consentText}>고른 사진을 서버에서 분석하는 데 동의해요</Text>
          </Pressable>
          {over ? <Text accessibilityRole="alert" style={styles.over}>{LIMIT}장까지 고를 수 있어요. {count - LIMIT}장을 빼 주세요.</Text> : null}
          <FormMessage>{submitError}</FormMessage>
          <Button
            label={busy ? `제출 중 (${uploadDone}/${count})` : over ? `${count} / ${LIMIT}장 선택` : canSubmit ? `${count}장 제출하기` : `${count}장 선택, 동의하면 제출`}
            onPress={submit}
            disabled={!canSubmit}
            style={styles.submit}
          />
        </SketchCard>
      ) : asking ? (
        <>
          <FormMessage>{match.error}</FormMessage>
          {waiting ? (
            <Button label="친구에게 알리기" onPress={() => nudgeFriend('submit')} />
          ) : (
            <Button label={match.busy ? '맞춰 보는 중' : '동의하고 맞춰 보기'} onPress={match.agree} disabled={match.busy} />
          )}
          <Button
            label={waiting ? '기다리지 않고 혼자 고르기' : '시각을 보내지 않고 혼자 고르기'}
            variant="text"
            onPress={match.pickAlone}
            disabled={match.busy}
            style={styles.alone}
          />
        </>
      ) : null}
    >
      {ready ? (
        <FlatList
          key={view}
          data={picked ? pickedList : libraryList}
          extraData={selection}
          renderItem={renderRow}
          keyExtractor={(item) => item.key}
          ListHeaderComponent={heading}
          ListEmptyComponent={<Text style={styles.empty}>고른 사진이 없어요. 「전체 사진」에서 골라 주세요.</Text>}
          initialNumToRender={12}
          maxToRenderPerBatch={12}
          windowSize={7}
          style={styles.list}
        />
      ) : (
        <>
          {heading}
          {body}
        </>
      )}
    </Screen>
  );
}

// 시각을 보내기 전에 무엇을 보내고 어떻게 쓰는지 알려 줘요. 내용이 바뀌면 개인정보 처리방침(server/app/web/privacy.html)도 같이 고쳐요.
const ASK_LINES = [
  '두 사람이 같은 때 찍은 사진을 골라 드려요. 그래야 같은 순간을 찾을 수 있어요.',
  `${TARGET_YEAR}년 사진을 찍은 시각만 서버로 보내요. 사진과 위치는 보내지 않아요.`,
  '친구에게 내 시각을 보여 주지 않고, 회고 카드가 나오면 지워요.',
];
const WAITING_LINES = [
  '친구도 사진 고르기에서 시각 맞추기에 동의하면, 같은 때 찍은 사진을 바로 골라 드려요.',
  '화면을 닫고 나중에 다시 열어도 돼요.',
];

const fillOptions = ({ submitted, uploaded }) => ({ limit: LIMIT, submitted, uploaded, uploadLimit: PHOTO_UPLOAD_MAX_COUNT });

function Tab({ label, on, onPress }) {
  return (
    <Pressable accessibilityRole="tab" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.tab, on && styles.tabOn]}>
      <SketchBorder corner={21} />
      <Text style={[styles.tabText, on && styles.tabTextOn]}>{label}</Text>
    </Pressable>
  );
}

const PhotoTile = memo(function PhotoTile({ photo, month, on, showDay, onToggle }) {
  const day = new Date(photo.creationTime).getDate();
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityState={{ checked: on }}
      accessibilityLabel={`${month}월 ${day}일 사진`}
      onPress={() => onToggle(photo.id)}
      style={styles.tile}
    >
      <Image source={{ uri: photo.uri }} style={[styles.thumb, showDay && !on && styles.thumbOff]} contentFit="cover" recyclingKey={photo.id} />
      {on && !showDay ? <View style={styles.tileShade} /> : null}
      {showDay ? <View style={styles.tileDay}><Text style={styles.tileDayText}>{day}일</Text></View> : null}
      <View style={styles.tileCheck}><Check on={on} size={24} /></View>
    </Pressable>
  );
});

const styles = StyleSheet.create({
  loading: { marginTop: 60, gap: 14, alignItems: 'center' },
  loadingText: { fontSize: 14, color: color.muted },
  denied: { marginTop: space.xl, gap: space.sm },
  deniedTitle: { fontSize: 18, fontWeight: '800', color: color.text },
  deniedBody: { fontSize: 14, lineHeight: 21, color: color.muted },
  deniedButton: { marginTop: space.md },
  matchCard: { marginTop: space.xl, padding: space.lg, gap: 12 },
  alone: { minHeight: 48 },
  empty: { marginTop: 40, textAlign: 'center', color: color.muted },
  limited: { paddingVertical: 8 },
  limitedText: { fontSize: 13, fontWeight: '600', color: color.text },
  heading: { paddingHorizontal: space.lg },
  title: { ...font.title, fontSize: 34, marginTop: 4, color: color.text },
  description: { ...font.small, color: color.muted, marginTop: space.sm },
  list: { flex: 1, marginHorizontal: -space.lg, marginBottom: -space.lg },
  tabs: { flexDirection: 'row', gap: 8, paddingTop: 18, paddingBottom: 6 },
  tab: { flex: 1, minHeight: 42, paddingHorizontal: 8, borderRadius: 21, alignItems: 'center', justifyContent: 'center', backgroundColor: color.background },
  tabOn: { backgroundColor: color.text },
  tabText: { fontSize: 14, fontWeight: '700', color: color.text },
  tabTextOn: { color: color.onPrimary },
  monthHead: { paddingHorizontal: space.lg, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 22, paddingBottom: 10 },
  monthTitle: { fontSize: 22, fontWeight: '800', color: color.text },
  monthCount: { fontSize: 13, fontWeight: '400', color: color.muted },
  monthToggle: { minHeight: 34, paddingHorizontal: 14, borderRadius: 17, justifyContent: 'center', backgroundColor: color.soft },
  monthToggleText: { fontSize: 13, fontWeight: '700', color: color.text },
  dayHead: { paddingHorizontal: space.lg, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 12, paddingBottom: 8 },
  dayTitle: { fontSize: 15, fontWeight: '700', color: color.text },
  dayToggle: { fontSize: 13, fontWeight: '700', color: color.text, textDecorationLine: 'underline' },
  // 사진은 화면 끝까지 붙여 4열로, 사이는 2px
  row: { flexDirection: 'row', gap: 2, marginBottom: 2 },
  tile: { width: '24.6%', aspectRatio: 1, overflow: 'hidden', backgroundColor: color.soft },
  thumb: { width: '100%', height: '100%' },
  tileShade: { ...StyleSheet.absoluteFill, backgroundColor: 'rgba(0,0,0,0.12)' },
  thumbOff: { opacity: 0.35 },
  tileDay: { position: 'absolute', left: 5, bottom: 5, paddingHorizontal: 6, paddingVertical: 2, borderRadius: 8, backgroundColor: 'rgba(0,0,0,0.5)' },
  tileDayText: { fontSize: 11, fontWeight: '700', color: color.onPrimary },
  tileCheck: { position: 'absolute', top: 6, right: 6 },
  footerCard: { marginHorizontal: -8, marginBottom: 8, padding: 16, gap: 12 },
  refill: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingHorizontal: 4 },
  refillText: { fontSize: 14, color: color.muted },
  consent: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 4 },
  consentText: { flex: 1, fontSize: 14, lineHeight: 20, color: color.text },
  submit: { minHeight: 54 },
  over: { fontSize: 13, fontWeight: '700', color: color.danger, textAlign: 'center' },
  countChip: { height: 30, paddingHorizontal: 12, borderRadius: 15, backgroundColor: color.background, justifyContent: 'center', marginRight: 4 },
  countChipOver: { backgroundColor: color.dangerSoft },
  countText: { fontSize: 13, fontWeight: '700', color: color.text },
  countTextOver: { color: color.danger },
});
