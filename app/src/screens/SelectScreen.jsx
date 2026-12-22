import { Image } from 'expo-image';
import * as MediaLibrary from 'expo-media-library/legacy';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { submitPhotoIds } from '../api/linking';
import { FormMessage } from '../components/FieldGroup';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Button from '../components/Button';
import Check from '../components/Check';
import SketchBorder from '../components/SketchBorder';
import SketchCard from '../components/SketchCard';
import Screen from '../components/Screen';
import { DEMO_MODE, PHOTO_MAX_COUNT, TARGET_YEAR } from '../config';
import { uploadLibraryPhoto } from '../photos/linkingUpload';
import { mapLimit } from '../photos/mapLimit';
import { dayPickIds, groupByDay } from '../photos/dayPick';
import { loadYear } from '../photos/library';
import { shouldAskNotifications } from '../push/pushTokens';
import { submitPhotos } from '../rooms/linkingMock';
import { color, space } from '../theme';

// 04 사진 고르기
// 한 해 회고라서 TARGET_YEAR(2026년)에 찍은 사진만 달별로 묶어서 보여 줘요. 달 전체, 한 해 전체를 한 번에 고를 수 있어요.
// 서버도 같은 해 사진만 분석해서, 기기 시계가 다른 해여도 2026년으로 고정해요(KAN-42).
const UPLOAD_CONCURRENCY = 4;

export default function SelectScreen({ navigation, route }) {
  const { roomId } = route.params;
  const [permission, requestPermission] = MediaLibrary.usePermissions();
  const year = TARGET_YEAR;
  const [months, setMonths] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [reload, setReload] = useState(0);
  const [selected, setSelected] = useState(() => new Set());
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
    setLoadError('');
    loadYear(year)
      .then((data) => alive && setMonths(data))
      .catch((error) => {
        if (!alive) return;
        setLoadError(error?.message || '사진을 불러오지 못했어요.');
        setMonths([]);
      });
    return () => {
      alive = false;
    };
  }, [granted, year, reload]); // year는 TARGET_YEAR로 고정

  const yearIds = useMemo(() => (months || []).flatMap((m) => m.photos.map((p) => p.id)), [months]);
  const yearAll = yearIds.length > 0 && yearIds.every((id) => selected.has(id));

  const setMany = (ids, on) =>
    setSelected((prev) => {
      const next = new Set(prev);
      ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
      return next;
    });

  const count = selected.size;

  // 날짜 묶음을 누르면 그날 사진을 통째로 골라요. 한도를 넘으면 남은 자리만큼 골고루 골라요(1.1).
  const toggleDay = (ids, pick) =>
    setSelected((prev) => {
      const next = new Set(prev);
      const all = ids.every((id) => next.has(id));
      ids.forEach((id) => next.delete(id));
      if (!all) pick.forEach((id) => next.add(id));
      return next;
    });
  // PHOTO_MAX_COUNT가 0이면 제한 없이 골라요.
  const limit = PHOTO_MAX_COUNT > 0 ? PHOTO_MAX_COUNT : null;
  const over = limit !== null && count > limit;
  // 「전체 선택」은 그 묶음만으로 한도를 넘지 않을 때 보여 줘요. 이미 다 골랐으면 해제는 늘 보여요.
  const fitsLimit = (n) => limit === null || n <= limit;
  const canSubmit = consent && count > 0 && !over && !busy;

  const submit = async () => {
    if (!canSubmit || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setSubmitError('');
    const byId = new Map((months || []).flatMap((month) => month.photos.map((photo) => [photo.id, photo])));
    const photos = [...selected].map((id) => byId.get(id)).filter(Boolean);
    try {
      if (photos.length !== count) throw new Error('접근할 수 없는 사진이 있어요. 사진을 다시 골라 주세요.');
      if (DEMO_MODE) {
        await submitPhotos(roomId, photos);
        navigation.replace('Notify', { roomId, count });
        return;
      }
      // 한 장씩 차례로 올리면 장수만큼 오래 걸려서 최대 4장씩 동시에 줄이고 올려요(KAN-102). 제출 순서는 고른 순서 그대로예요.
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
    body = <ActivityIndicator style={styles.loading} color={color.text} accessibilityLabel="사진을 불러오는 중" />;
  } else if (months.length === 0) {
    body = (
      <View style={styles.denied}>
        <Text style={styles.empty}>
          {loadError ? `사진을 불러오지 못했어요. (${loadError})` : `${year}년에 찍은 사진이 없어요.`}
        </Text>
        {limited ? <Button label="고를 수 있는 사진 추가하기" variant="secondary" onPress={addMorePhotos} style={styles.deniedButton} /> : null}
      </View>
    );
  } else {
    body = months.map(({ month, photos }) => {
      const ids = photos.map((p) => p.id);
      const all = ids.every((id) => selected.has(id));
      return (
        <View key={month} style={styles.month}>
          <View style={styles.monthHead}>
            <Text style={styles.monthTitle}>
              {month}월  <Text style={styles.monthCount}>{photos.length}장</Text>
            </Text>
            {all || fitsLimit(ids.length) ? (
              <Pressable accessibilityRole="button" onPress={() => setMany(ids, !all)} style={styles.monthToggle}>
                <SketchBorder corner={17} />
                <Text style={styles.monthToggleText}>{all ? '선택 해제' : '전체 선택'}</Text>
              </Pressable>
            ) : null}
          </View>
          {groupByDay(photos).map(({ day, photos: dayPhotos }) => {
            const dayIds = dayPhotos.map((p) => p.id);
            const inDay = dayIds.filter((id) => selected.has(id)).length;
            const dayAll = inDay === dayIds.length;
            const pick = dayPickIds(dayIds, { limit, selectedCount: count, alreadyInDay: inDay });
            const dayLabel = dayAll ? '선택 해제' : pick.length < dayIds.length ? `골고루 ${pick.length}장` : '이날 고르기';
            return (
              <View key={day}>
                <View style={styles.dayHead}>
                  <Text style={styles.dayTitle}>
                    {month}월 {day}일  <Text style={styles.monthCount}>{dayPhotos.length}장</Text>
                  </Text>
                  {dayAll || pick.length > inDay ? (
                    <Pressable
                      accessibilityRole="button"
                      accessibilityLabel={`${month}월 ${day}일 ${dayLabel}`}
                      onPress={() => toggleDay(dayIds, pick)}
                      hitSlop={8}
                    >
                      <Text style={styles.dayToggle}>{dayLabel}</Text>
                    </Pressable>
                  ) : null}
                </View>
                <View style={styles.grid}>
                  {dayPhotos.map((photo, index) => {
                    const on = selected.has(photo.id);
                    return (
                      <Pressable
                        key={photo.id}
                        accessibilityRole="checkbox"
                        accessibilityState={{ checked: on }}
                        accessibilityLabel={`${month}월 ${day}일 사진 ${index + 1}`}
                        onPress={() => setMany([photo.id], !on)}
                        style={styles.tile}
                      >
                        <Image source={{ uri: photo.uri }} style={styles.thumb} contentFit="cover" recyclingKey={photo.id} />
                        {on ? <View style={styles.tileShade} /> : null}
                        <View style={styles.tileCheck}><Check on={on} size={24} /></View>
                      </Pressable>
                    );
                  })}
                </View>
              </View>
            );
          })}
        </View>
      );
    });
  }

  return (
    <Screen
      onClose={close}
      headerRight={
        <>
          {limit !== null && count > 0 ? (
            <View style={[styles.countChip, over && styles.countChipOver]} accessibilityLabel={`${limit}장 중 ${count}장 선택`}>
              <SketchBorder corner={15} />
              <Text style={[styles.countText, over && styles.countTextOver]}>{count} / {limit}</Text>
            </View>
          ) : null}
          {busy ? null : <AlbumOptionsButton roomId={roomId} canManage={false} />}
        </>
      }
      title="사진 고르기"
      titleStyle={styles.title}
      description={`${year}년 사진에서 골라요. 친구와 같이 있던 날을 눌러 그날 사진을 한 번에 고를 수 있어요.`}
      footer={
        <SketchCard style={styles.footerCard}>
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: consent }}
            onPress={() => setConsent((v) => !v)}
            style={styles.consent}
          >
            <Check on={consent} size={20} />
            <Text style={styles.consentText}>고른 사진을 서버에서 분석하는 데 동의해요</Text>
          </Pressable>
          {over ? <Text accessibilityRole="alert" style={styles.over}>{limit}장까지 고를 수 있어요. {count - limit}장을 빼 주세요.</Text> : null}
          <FormMessage>{submitError}</FormMessage>
          <Button
            label={busy ? `제출 중 (${uploadDone}/${count})` : over ? `${count} / ${limit}장 선택` : canSubmit ? `${count}장 제출하기` : `${count}장 선택, 동의하면 제출`}
            onPress={submit}
            disabled={!canSubmit}
            style={styles.submit}
          />
        </SketchCard>
      }
    >
      {granted ? (
        <View style={styles.yearRow}>
          {yearIds.length > 0 && (yearAll || fitsLimit(yearIds.length)) ? (
            <Pressable accessibilityRole="button" onPress={() => setMany(yearIds, !yearAll)} style={styles.yearChip}>
              <SketchBorder corner={21} />
              <Text style={styles.yearToggle}>{year}년 {yearAll ? '전체 해제' : '전체 선택'}</Text>
            </Pressable>
          ) : (
            <Text style={styles.yearText}>{year}년</Text>
          )}
        </View>
      ) : null}
      {granted && limited && months && months.length > 0 ? (
        <Pressable accessibilityRole="button" onPress={addMorePhotos} style={styles.limited}>
          <Text style={styles.limitedText}>일부 사진만 허용했어요. 사진 더 추가하기 ›</Text>
        </Pressable>
      ) : null}
      {body}
    </Screen>
  );
}

const styles = StyleSheet.create({
  loading: { marginTop: 60 },
  denied: { marginTop: space.xl, gap: space.sm },
  deniedTitle: { fontSize: 18, fontWeight: '800', color: color.text },
  deniedBody: { fontSize: 14, lineHeight: 21, color: color.muted },
  deniedButton: { marginTop: space.md },
  empty: { marginTop: 40, textAlign: 'center', color: color.muted },
  emptyHint: { textAlign: 'center', fontSize: 13, color: color.muted },
  limited: { paddingVertical: 8 },
  limitedText: { fontSize: 13, fontWeight: '600', color: color.text },
  title: { fontSize: 34, marginTop: 4 },
  yearRow: { flexDirection: 'row', alignItems: 'center', paddingTop: 18, paddingBottom: 6 },
  yearChip: { height: 42, paddingHorizontal: 16, borderRadius: 21, justifyContent: 'center', backgroundColor: color.background },
  yearText: { fontSize: 15, fontWeight: '800', color: color.text },
  yearToggle: { fontSize: 14, fontWeight: '700', color: color.text },
  month: {},
  monthHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 22, paddingBottom: 10 },
  monthTitle: { fontSize: 22, fontWeight: '800', color: color.text },
  monthCount: { fontSize: 13, fontWeight: '400', color: color.muted },
  monthToggle: { minHeight: 34, paddingHorizontal: 14, borderRadius: 17, justifyContent: 'center', backgroundColor: color.soft },
  monthToggleText: { fontSize: 13, fontWeight: '700', color: color.text },
  dayHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 12, paddingBottom: 8 },
  dayTitle: { fontSize: 15, fontWeight: '700', color: color.text },
  dayToggle: { fontSize: 13, fontWeight: '700', color: color.text, textDecorationLine: 'underline' },
  // 사진은 화면 끝까지 붙여 4열로, 사이는 2px
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 2, marginHorizontal: -space.lg },
  tile: { width: '24.6%', aspectRatio: 1, overflow: 'hidden', backgroundColor: color.soft },
  thumb: { width: '100%', height: '100%' },
  tileShade: { ...StyleSheet.absoluteFill, backgroundColor: 'rgba(0,0,0,0.12)' },
  tileCheck: { position: 'absolute', top: 6, right: 6 },
  footerCard: { marginHorizontal: -8, marginBottom: 8, padding: 16, gap: 12 },
  consent: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 4 },
  consentText: { flex: 1, fontSize: 14, lineHeight: 20, color: color.text },
  submit: { minHeight: 54 },
  over: { fontSize: 13, fontWeight: '700', color: color.danger, textAlign: 'center' },
  countChip: { height: 30, paddingHorizontal: 12, borderRadius: 15, backgroundColor: color.background, justifyContent: 'center', marginRight: 4 },
  countChipOver: { backgroundColor: color.dangerSoft },
  countText: { fontSize: 13, fontWeight: '700', color: color.text },
  countTextOver: { color: color.danger },
});
