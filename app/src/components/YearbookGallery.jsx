import { Image } from 'expo-image';
import * as MediaLibrary from 'expo-media-library/legacy';
import { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, AppState, FlatList, Linking, Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { selectedGalleryPhotos } from '../photos/gallerySelection';
import { loadMonth, loadYear } from '../photos/library';
import { YEARBOOK_RECOMMENDATION_COUNT } from '../photos/yearbookPicking';
import { color, space } from '../theme';
import Button from './Button';
import Check from './Check';
import Screen from './Screen';

export default function YearbookGallery({ year, month, candidates, rankPhotos, onConfirm, onCancel }) {
  const [photos, setPhotos] = useState(null);
  const [selected, setSelected] = useState(() => new Set());
  const [permission, setPermission] = useState(null);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);
  const [ranked, setRanked] = useState(null);
  const savedRecommendations = useMemo(() => {
    if (!photos || !candidates?.length) return [];
    const byId = new Map(photos.map((photo) => [photo.id, photo]));
    return candidates.map((id) => byId.get(id)).filter(Boolean);
  }, [photos, candidates]);
  // 즐겨찾기만 채점한 달은 바꾸기 화면을 열었을 때만 나머지 추천 칸을 채워요.
  const remaining = YEARBOOK_RECOMMENDATION_COUNT - savedRecommendations.length;
  const shouldRank = Boolean(month && rankPhotos && remaining > 0 && photos?.length > savedRecommendations.length);
  const ready = ranked?.photos === photos && ranked?.saved === savedRecommendations;
  const recommendations = ready ? [...savedRecommendations, ...ranked.items] : savedRecommendations;
  const isRanking = shouldRank && !ready && !savedRecommendations.length;

  useEffect(() => {
    if (!shouldRank) return undefined;
    let active = true;
    const savedIds = new Set(savedRecommendations.map(photo => photo.id));
    const rest = savedIds.size ? photos.filter(photo => !savedIds.has(photo.id)) : photos;
    const finish = items => {
      if (active) setRanked({ photos, saved: savedRecommendations, items: items.slice(0, remaining) });
    };
    rankPhotos(rest, () => !active)
      .then(finish)
      .catch(() => finish([]));
    return () => { active = false; };
  }, [photos, rankPhotos, shouldRank, savedRecommendations, remaining]);
  const reload = () => setRevision((n) => n + 1);

  useEffect(() => {
    let active = true;
    setError(false);
    setPhotos(null);
    (async () => {
      let access = await MediaLibrary.getPermissionsAsync(false, ['photo']);
      if (!active) return;
      if (access.status === 'undetermined') access = await MediaLibrary.requestPermissionsAsync(false, ['photo']);
      if (!active) return;
      setPermission(access);
      if (!access.granted) return;
      const assets = month ? await loadMonth(year, month, () => !active)
        : (await loadYear(year, Infinity, () => !active)).flatMap((page) => page.photos);
      if (!active) return;
      const accessible = new Set(assets.map((photo) => photo.id));
      setSelected((previous) => new Set([...previous].filter((id) => accessible.has(id))));
      setPhotos(assets);
    })().catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [year, month, revision]);

  useEffect(() => {
    if (!permission || (permission.granted && permission.accessPrivileges !== 'limited')) return undefined;
    const resume = AppState.addEventListener('change', (state) => { if (state === 'active') reload(); });
    const library = permission.granted ? MediaLibrary.addListener((change) => {
      if (change.hasIncrementalChanges === false) reload();
    }) : null;
    return () => { resume.remove(); library?.remove(); };
  }, [permission?.granted, permission?.accessPrivileges]);

  const toggle = (id) => setSelected((previous) => {
    if (month) return new Set(previous.has(id) ? [] : [id]);
    const next = new Set(previous);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  });

  const all = photos?.length > 0 && selected.size === photos.length;
  return (
    <Modal visible animationType="slide" onRequestClose={onCancel}>
      <Screen scroll={false} backgroundColor="#FFFFFF" onClose={onCancel} title={month ? `${month}월 사진 바꾸기` : `${year}년 사진`} titleStyle={styles.title} footer={
        <Button label={month ? '이 사진으로 바꾸기' : `선택한 ${selected.size}장으로 이어북 만들기`} disabled={!photos || !selected.size}
          onPress={() => onConfirm({ ...selectedGalleryPhotos(photos, selected), ...(month ? { recommendations } : {}) })} />
      }>
        {error ? <Button variant="text" label="사진 보관함 다시 불러오기" onPress={reload} /> :
          permission && !permission.granted ? (
            <Button label={permission.canAskAgain ? '사진 접근 허용' : '설정에서 사진 접근 허용'} onPress={async () => {
              try {
                if (permission.canAskAgain) { await MediaLibrary.requestPermissionsAsync(false, ['photo']); reload(); }
                else await Linking.openSettings();
              } catch { setError(true); }
            }} />
          ) : !photos ? <ActivityIndicator accessibilityLabel="사진 보관함을 불러오는 중" /> : (
            <>
              <View style={styles.actions}>
                <Text style={styles.count}>{photos.length}장</Text>
                {month ? null : (
                  <Button variant="text" label={all ? '전체 해제' : '전체 선택'} disabled={!photos.length}
                    onPress={() => setSelected(all ? new Set() : new Set(photos.map((photo) => photo.id)))} />
                )}
              </View>
              {permission?.accessPrivileges === 'limited' ? (
                <Button variant="text" label="허용할 사진 변경" onPress={() =>
                  MediaLibrary.presentPermissionsPickerAsync().catch(() => setError(true))} />
              ) : null}
              <FlatList data={photos} numColumns={4} style={styles.list} initialNumToRender={6} windowSize={5} maxToRenderPerBatch={6}
                extraData={selected} keyExtractor={(photo) => photo.id}
                ListEmptyComponent={<Text>{month ? '허용된 이달의 사진이 없어요.' : '허용된 올해 사진이 없어요.'}</Text>}
                ListHeaderComponent={isRanking ? <Text accessibilityLiveRegion="polite" style={styles.count}>추천 사진을 고르는 중이에요.</Text> : recommendations.length ? (
                  <View style={styles.recommendation}>
                    <Text accessibilityRole="header" style={styles.section}>추천 사진</Text>
                    <View style={styles.suggestions}>
                      {recommendations.map(({ id, uri }, index) => (
                        <Pressable key={id} style={styles.cell} accessibilityRole="checkbox" accessibilityLabel={`추천 사진 ${index + 1}`}
                          accessibilityState={{ checked: selected.has(id) }} onPress={() => toggle(id)}>
                          <Image source={{ uri }} contentFit="cover" style={styles.thumbnail} />
                          {selected.has(id) ? <View style={styles.shade} /> : null}
                          <View style={styles.check}><Check on={selected.has(id)} size={24} /></View>
                        </Pressable>
                      ))}
                    </View>
                    <Text accessibilityRole="header" style={styles.section}>이달의 모든 사진</Text>
                  </View>
                ) : null}
                renderItem={({ item, index }) => (
                  <Pressable style={styles.cell} accessibilityRole="checkbox" accessibilityState={{ checked: selected.has(item.id) }}
                    accessibilityLabel={`${new Date(item.creationTime).toLocaleDateString('ko-KR')} 사진 ${index + 1}`}
                    onPress={() => toggle(item.id)}>
                    <Image source={{ uri: item.uri }} contentFit="cover" recyclingKey={item.id} style={styles.thumbnail} />
                    {selected.has(item.id) ? <View style={styles.shade} /> : null}
                    <View style={styles.check}><Check on={selected.has(item.id)} size={24} /></View>
                  </Pressable>
                )} />
            </>
          )}
      </Screen>
    </Modal>
  );
}

const styles = StyleSheet.create({
  actions: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  // 캔버스 07.8.2: 04 사진 고르기와 같은 큰 제목, 사진 칸, 체크(KAN-76)
  title: { fontSize: 34, marginTop: 4 },
  count: { color: color.muted, fontSize: 14 },
  list: { marginHorizontal: -space.lg },
  section: { fontSize: 22, fontWeight: '800', color: color.text, paddingHorizontal: space.lg, paddingTop: 22, paddingBottom: 10 },
  recommendation: {},
  suggestions: { flexDirection: 'row' },
  cell: { width: '25%', aspectRatio: 1 },
  thumbnail: { position: 'absolute', top: 1, right: 1, bottom: 1, left: 1, backgroundColor: color.soft },
  shade: { position: 'absolute', top: 1, right: 1, bottom: 1, left: 1, backgroundColor: 'rgba(0,0,0,0.12)' },
  check: { position: 'absolute', top: 6, right: 6 },
});
