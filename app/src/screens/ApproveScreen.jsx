import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { FormMessage } from '../components/FieldGroup';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Button from '../components/Button';
import Check from '../components/Check';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import { candidateItems, formatWhen, myPhoto, saveVisibility } from '../rooms/linkingView';
import { useLinking } from '../rooms/useLinking';
import { color } from '../theme';
import { CARD_WIDTH } from '../photos/sizedSource';

// 06 공개 승인
// 같이 보낸 순간 후보에 들어간 내 사진만 보여 주고, 친구에게 보여 줄지 골라요.
// 후보에 안 들어간 사진은 친구에게 보이지 않아서 고를 필요가 없어요(계약: 후보마다 공개 승인, PUT /rooms/{id}/visibility로 한 번에 저장).
// 확인이 끝난 뒤에도 공개를 거둘 수 있고, 거둔 후보는 친구에게 없는 것처럼 보여요.
// 앨범 옵션이나 내정보에서 「공개한 사진 관리」로 들어오면(manage) 저장만 하고 돌아가요.
export default function ApproveScreen({ navigation, route }) {
  const { roomId, manage = false } = route.params;
  const { data, friendName, message: loadMessage } = useLinking(roomId);
  const [pub, setPub] = useState({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  // 후보마다 내 사진 한 장이에요. id는 candidate_id예요.
  const photos = candidateItems(data).map((c) => {
    const p = myPhoto(c);
    return { id: c.candidate_id, uri: p.preview_url, time: p.captured_at, visibility: c.viewer_visibility };
  });

  // 처음 볼 때(pending)는 공개로 켜 둬요. 이미 정한 후보는 저장된 값을 보여 줘요.
  useEffect(() => {
    if (data) setPub(Object.fromEntries(candidateItems(data).map((c) => [c.candidate_id, c.viewer_visibility !== 'declined'])));
  }, [data]);
  const shown = photos.filter((p) => pub[p.id]).length;
  // 후보가 많으면(최대 MAX_CANDIDATES) 4열 작은 칸으로 한 화면에 보이게 하고, 4장 이하면 2열 큰 칸이에요.
  const small = photos.length > 4;

  const toggle = (id) => setPub((prev) => ({ ...prev, [id]: !prev[id] }));
  const allOn = () => setPub(Object.fromEntries(photos.map((p) => [p.id, true])));

  const submit = async () => {
    setBusy(true);
    setMessage('');
    try {
      await saveVisibility(roomId, photos.map((p) => ({ candidate_id: p.id, approved: Boolean(pub[p.id]) })));
      if (manage) navigation.goBack();
      else navigation.navigate('Candidates', { roomId });
    } catch (error) {
      setMessage(error.message || '공개 여부를 저장하지 못했어요.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      headerRight={
        <>
          <Button label="모두 공개" variant="outline" onPress={allOn} style={styles.allOn} />
          {manage ? null : <AlbumOptionsButton roomId={roomId} canManage={false} />}
        </>
      }
      eyebrow={`후보 ${photos.length}장 중 ${shown}장 공개`}
      title={`${friendName}에게 보여 줄\n사진을 골라요`}
      description="같이 보낸 순간 후보에 들어간 내 사진이에요. 공개한 사진만 친구에게 보여요."
      footer={
        <>
          <FormMessage>{message || loadMessage}</FormMessage>
          <Button label={manage ? '저장' : '승인하고 후보 보기'} onPress={submit} disabled={busy || !data || (data.server ? !photos.length : !manage && !shown)} />
        </>
      }
    >
      <View style={styles.grid}>
        {photos.map((p) => {
          const on = Boolean(pub[p.id]);
          return (
            <Pressable
              key={p.id}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: on }}
              accessibilityLabel={`${formatWhen(p.time)} 사진 ${on ? '공개' : '비공개'}`}
              onPress={() => toggle(p.id)}
              style={[small ? styles.tileSmall : styles.tile, !on && styles.tileOff]}
            >
              <PhotoBox uri={p.uri} width={CARD_WIDTH} radius={small ? 10 : 14} style={StyleSheet.absoluteFill} />
              <View style={[styles.when, small && styles.whenSmall]}>
                <Text style={[styles.whenText, small && styles.whenTextSmall]}>{small ? `${new Date(p.time).getMonth() + 1}월` : formatWhen(p.time).split(' 오')[0]}</Text>
              </View>
              {on ? (
                <View style={[styles.check, small && styles.checkSmall]}><Check on size={small ? 18 : 22} /></View>
              ) : (
                <View style={styles.hidden}>
                  <Text style={[styles.hiddenText, small && styles.hiddenTextSmall]}>{small ? '🔒' : '🔒 비공개'}</Text>
                </View>
              )}
            </Pressable>
          );
        })}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  allOn: { minHeight: 40, paddingHorizontal: 16 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 22 },
  tile: { width: '48.5%', height: 180, borderRadius: 16, overflow: 'hidden', borderWidth: 1.5, borderColor: 'transparent' },
  tileSmall: { width: '23.4%', height: 76, borderRadius: 10, overflow: 'hidden', borderWidth: 1.5, borderColor: 'transparent' },
  tileOff: { borderColor: color.dashed, borderStyle: 'dashed' },
  when: { position: 'absolute', left: 8, bottom: 8, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10, backgroundColor: 'rgba(255,255,255,0.9)' },
  whenText: { fontSize: 11, fontWeight: '700', color: color.text },
  whenSmall: { left: 4, bottom: 4, paddingHorizontal: 5, paddingVertical: 1, borderRadius: 7 },
  whenTextSmall: { fontSize: 10 },
  check: { position: 'absolute', top: 8, right: 8 },
  checkSmall: { top: 4, right: 4 },
  hidden: { ...StyleSheet.absoluteFill, backgroundColor: 'rgba(255,255,255,0.7)', alignItems: 'center', justifyContent: 'center' },
  hiddenText: { fontSize: 12, fontWeight: '700', color: color.text },
  hiddenTextSmall: { fontSize: 16 },
  policy: { fontSize: 12, color: color.muted, textAlign: 'center', marginBottom: 6 },
});
