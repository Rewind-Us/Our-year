import { Image } from 'expo-image';
import * as MediaLibrary from 'expo-media-library/legacy';
import { useEffect, useState } from 'react';
import { ActivityIndicator, AppState, FlatList, Linking, Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { selectedGalleryPhotos } from '../photos/gallerySelection';
import { loadYear } from '../photos/library';
import { space } from '../theme';
import Button from './Button';
import Check from './Check';
import Screen from './Screen';

export default function YearbookGallery({ year, onConfirm, onCancel }) {
  const [photos, setPhotos] = useState(null);
  const [selected, setSelected] = useState(() => new Set());
  const [permission, setPermission] = useState(null);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);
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
      const months = await loadYear(year, Infinity, () => !active);
      if (!active) return;
      const assets = months.flatMap((month) => month.photos);
      const accessible = new Set(assets.map((photo) => photo.id));
      setSelected((previous) => new Set([...previous].filter((id) => accessible.has(id))));
      setPhotos(assets);
    })().catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [year, revision]);

  useEffect(() => {
    if (!permission || (permission.granted && permission.accessPrivileges !== 'limited')) return undefined;
    const resume = AppState.addEventListener('change', (state) => { if (state === 'active') reload(); });
    const library = permission.granted ? MediaLibrary.addListener((change) => {
      if (change.hasIncrementalChanges === false) reload();
    }) : null;
    return () => { resume.remove(); library?.remove(); };
  }, [permission?.granted, permission?.accessPrivileges]);

  const toggle = (id) => setSelected((previous) => {
    const next = new Set(previous);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  });

  const all = photos?.length > 0 && selected.size === photos.length;
  return (
    <Modal visible animationType="slide" onRequestClose={onCancel}>
      <Screen scroll={false} backgroundColor="#FFFFFF" headerTitle={`${year}년 사진`} onClose={onCancel} footer={
        <Button label={`선택한 ${selected.size}장으로 이어북 만들기`} disabled={!photos || !selected.size}
          style={[styles.confirm, (!photos || !selected.size) && styles.confirmDisabled]}
          onPress={() => onConfirm(selectedGalleryPhotos(photos, selected))} />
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
                <Button variant="text" label={all ? '전체 해제' : '전체 선택'} disabled={!photos.length}
                  onPress={() => setSelected(all ? new Set() : new Set(photos.map((photo) => photo.id)))} />
              </View>
              {permission?.accessPrivileges === 'limited' ? (
                <Button variant="text" label="허용할 사진 변경" onPress={() =>
                  MediaLibrary.presentPermissionsPickerAsync().catch(() => setError(true))} />
              ) : null}
              <FlatList data={photos} numColumns={4} initialNumToRender={6} windowSize={5} maxToRenderPerBatch={6}
                extraData={selected} keyExtractor={(photo) => photo.id}
                ListEmptyComponent={<Text>허용된 올해 사진이 없어요.</Text>}
                renderItem={({ item, index }) => (
                  <Pressable style={styles.cell} accessibilityRole="checkbox" accessibilityState={{ checked: selected.has(item.id) }}
                    accessibilityLabel={`${new Date(item.creationTime).toLocaleDateString('ko-KR')} 사진 ${index + 1}`}
                    onPress={() => toggle(item.id)}>
                    <Image source={{ uri: item.uri }} contentFit="cover" recyclingKey={item.id} style={styles.thumbnail} />
                    <Check on={selected.has(item.id)} size={20} />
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
  count: { color: '#595959', fontSize: 13, fontWeight: '500' },
  cell: { width: '25%', aspectRatio: 1, justifyContent: 'flex-end', alignItems: 'flex-end', padding: space.xs },
  thumbnail: { position: 'absolute', top: 1.5, right: 1.5, bottom: 1.5, left: 1.5, backgroundColor: '#F2F2F2' },
  confirm: { minHeight: 52, borderRadius: 12, backgroundColor: '#222222' },
  confirmDisabled: { backgroundColor: '#E8E8E8' },
});
