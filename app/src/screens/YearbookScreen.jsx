import * as MediaLibrary from 'expo-media-library/legacy';
import { useEffect, useMemo, useState } from 'react';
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
    (async () => {
      if (confirmedMonths.size === 12) return;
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
        await fillYearbookMonths({
          confirmedMonths,
          loadMonth: async (month) => photosByMonth.get(month) ?? [],
          loadScorer,
          loadPersonDetector,
          pickFallback: pickForMonth,
          onMonth: (month, result) => setAlbum((previous) => ({ ...previous, [month]: result })),
          onPhotoDone: selection ? () => setPhotosDone((count) => count + 1) : undefined,
          isCancelled: () => !alive,
        });
      } catch {
        if (alive) setEmptyStatus('unavailable');
      }
    })();
    return () => {
      alive = false;
    };
  }, [loaded, confirmedKey, roomId, scan, year, loadScorer, loadPersonDetector, selection, picking]);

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
    if (paused || nextPending) return undefined;
    const timer = setTimeout(() => setIndex((i) => (i + 1) % frames.length), FRAME_MS);
    return () => clearTimeout(timer);
  }, [index, paused, nextPending, frames.length]);

  const f = frames[index];

  const confirmPhotos = (result) => {
    const months = groupYearPhotos(result.photos, year);
    const yearCount = months.reduce((total, month) => total + month.photos.length, 0);
    setSelection({
      months, yearCount, selectedCount: result.selectedCount,
      inaccessibleCount: result.selectedCount - result.photos.length,
    });
    setPicking(false);
  };

  const choosePhotos = async () => {
    if (picking) return;
    setPicking(true);
    setPickerError('');
    if (!yearbookPhotos) return;
    try {
      const result = await yearbookPhotos.pickPhotos();
      if (result) confirmPhotos(result);
    } catch {
      setPickerError('사진 보관함을 열지 못했어요. 사진 접근 권한을 확인해 주세요.');
    } finally {
      setPicking(false);
    }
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
      <Pressable accessibilityRole="button" accessibilityLabel="다음 장면" onPress={() => setIndex((index + 1) % frames.length)} style={styles.frame}>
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
            <PhotoBox uri={f.uri} radius={0} style={StyleSheet.absoluteFill} />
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
          <Button label="사진 보관함에서 고르기" variant="secondary" onPress={choosePhotos} disabled={picking} style={styles.pick} />
          {selection ? (
            <Button label="올해 사진 전체에서 고르기" variant="text" onPress={() => {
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
});
