import { Image } from 'expo-image';
import * as MediaLibrary from 'expo-media-library/legacy';
import { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Check from '../components/Check';
import Screen from '../components/Screen';
import { PHOTO_MAX_COUNT } from '../config';
import { saveSubmission } from '../rooms/roomStore';
import { color, space } from '../theme';

// 04 사진 고르기
// 한 해 회고라서 올해 찍은 사진만 달별로 묶어서 보여 줘요. 달 전체, 올해 전체를 한 번에 고를 수 있어요.
// 서버에 사진 제출 API가 아직 없어서, 제출하면 고른 사진 ID만 휴대폰에 저장하고 다음 화면으로 가요.
const thisYear = new Date().getFullYear();
const PAGE = 500;

async function loadYear(year) {
  const createdAfter = new Date(year, 0, 1).getTime();
  const createdBefore = new Date(year + 1, 0, 1).getTime();
  const assets = [];
  let after;
  for (let i = 0; i < 6; i += 1) {
    const page = await MediaLibrary.getAssetsAsync({
      mediaType: MediaLibrary.MediaType.photo,
      sortBy: [[MediaLibrary.SortBy.creationTime, false]],
      createdAfter,
      createdBefore,
      first: PAGE,
      after,
    });
    assets.push(...page.assets);
    if (!page.hasNextPage) break;
    after = page.endCursor;
  }
  const byMonth = new Map();
  for (const asset of assets) {
    const month = new Date(asset.creationTime).getMonth() + 1;
    if (!byMonth.has(month)) byMonth.set(month, []);
    byMonth.get(month).push(asset);
  }
  return [...byMonth.entries()].sort((a, b) => b[0] - a[0]).map(([month, photos]) => ({ month, photos }));
}

export default function SelectScreen({ navigation, route }) {
  const { roomId } = route.params;
  const [permission, requestPermission] = MediaLibrary.usePermissions();
  const year = thisYear;
  const [months, setMonths] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [reload, setReload] = useState(0);
  const [selected, setSelected] = useState(() => new Set());
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);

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
  }, [granted, year, reload]); // year는 올해로 고정

  const yearIds = useMemo(() => (months || []).flatMap((m) => m.photos.map((p) => p.id)), [months]);
  const yearAll = yearIds.length > 0 && yearIds.every((id) => selected.has(id));

  const setMany = (ids, on) =>
    setSelected((prev) => {
      const next = new Set(prev);
      ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
      return next;
    });

  const count = selected.size;
  const over = PHOTO_MAX_COUNT > 0 && count > PHOTO_MAX_COUNT;
  const canSubmit = consent && count > 0 && !over && !busy;

  const submit = async () => {
    if (!canSubmit) return;
    setBusy(true);
    await saveSubmission(roomId, [...selected]);
    navigation.replace('Notify', { roomId, count });
  };

  const close = () => {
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
              {month}월 <Text style={styles.monthCount}>{photos.length}장</Text>
            </Text>
            <Pressable accessibilityRole="button" onPress={() => setMany(ids, !all)} style={styles.monthToggle}>
              <Text style={styles.monthToggleText}>{all ? '선택 해제' : '전체 선택'}</Text>
            </Pressable>
          </View>
          <View style={styles.grid}>
            {photos.map((photo, index) => {
              const on = selected.has(photo.id);
              return (
                <Pressable
                  key={photo.id}
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked: on }}
                  accessibilityLabel={`${month}월 사진 ${index + 1}`}
                  onPress={() => setMany([photo.id], !on)}
                  style={styles.tile}
                >
                  <Image source={{ uri: photo.uri }} style={styles.thumb} contentFit="cover" recyclingKey={photo.id} />
                  {on ? <View style={styles.tileShade} /> : null}
                  <View style={styles.tileCheck}><Check on={on} size={22} /></View>
                </Pressable>
              );
            })}
          </View>
        </View>
      );
    });
  }

  return (
    <Screen
      onClose={close}
      title="사진 고르기"
      description={`${year}년 사진에서 골라요. 달별로 한 번에 고를 수 있어요.`}
      footer={
        <>
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: consent }}
            onPress={() => setConsent((v) => !v)}
            style={styles.consent}
          >
            <Check on={consent} size={22} />
            <Text style={styles.consentText}>고른 사진을 서버에서 분석하는 데 동의해요</Text>
          </Pressable>
          {over ? <Text style={styles.over}>첫 베타는 {PHOTO_MAX_COUNT}장까지만 분석해요</Text> : null}
          <Button
            label={canSubmit ? `${count}장 제출하기` : `${count}장 선택 · 동의하면 제출`}
            onPress={submit}
            disabled={!canSubmit}
          />
        </>
      }
    >
      {granted ? (
        <View style={styles.yearRow}>
          <Text style={styles.yearText}>{year}년</Text>
          {yearIds.length > 0 ? (
            <Pressable accessibilityRole="button" onPress={() => setMany(yearIds, !yearAll)}>
              <Text style={styles.yearToggle}>{yearAll ? '올해 전체 해제' : '올해 전체 선택'}</Text>
            </Pressable>
          ) : null}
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
  yearRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 20, marginBottom: 8 },
  yearText: { fontSize: 15, fontWeight: '800', color: color.text },
  yearToggle: { fontSize: 13, fontWeight: '700', color: color.text, textDecorationLine: 'underline' },
  month: { marginTop: space.md },
  monthHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 },
  monthTitle: { fontSize: 17, fontWeight: '800', color: color.text },
  monthCount: { fontSize: 14, fontWeight: '500', color: color.muted },
  monthToggle: { height: 36, justifyContent: 'center' },
  monthToggleText: { fontSize: 13, fontWeight: '700', color: color.text },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 4 },
  tile: { width: '24.2%', aspectRatio: 1, borderRadius: 8, overflow: 'hidden', backgroundColor: color.soft },
  thumb: { width: '100%', height: '100%' },
  tileShade: { ...StyleSheet.absoluteFillObject, backgroundColor: 'rgba(255,255,255,0.35)' },
  tileCheck: { position: 'absolute', top: 6, right: 6 },
  consent: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 8 },
  consentText: { flex: 1, fontSize: 14, fontWeight: '600', color: color.text },
  over: { fontSize: 13, fontWeight: '600', color: color.text, textAlign: 'center' },
});
