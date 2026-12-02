import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import Check from '../components/Check';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import { formatWhen, setPublic } from '../rooms/linkingMock';
import { useLinking } from '../rooms/useLinking';
import { color } from '../theme';

// 06 공개 승인
// 같이 보낸 순간 후보에 들어간 내 사진만 보여 주고, 친구에게 보여 줄지 골라요.
// 후보에 안 들어간 사진은 친구에게 보이지 않아서 고를 필요가 없어요(API 초안: 후보마다 공개 승인).
// 앨범 옵션이나 내정보에서 「공개한 사진 관리」로 들어오면(manage) 저장만 하고 돌아가요.
// 서버 API가 없어서 예시 흐름(rooms/linkingMock.js)에 저장해요.
export default function ApproveScreen({ navigation, route }) {
  const { roomId, manage = false } = route.params;
  const { data, friendName } = useLinking(roomId);
  const [pub, setPub] = useState({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (data) setPub(data.public);
  }, [data]);

  // 후보마다 내 사진 한 장이에요.
  const photos = (data?.candidates || []).map((c) => ({ id: c.photo_id, uri: c.uri, time: c.time }));
  const shown = photos.filter((p) => pub[p.id]).length;

  const toggle = (id) => setPub((prev) => ({ ...prev, [id]: !prev[id] }));
  const allOn = () => setPub(Object.fromEntries(photos.map((p) => [p.id, true])));

  const submit = async () => {
    setBusy(true);
    await setPublic(roomId, pub);
    setBusy(false);
    if (manage) navigation.goBack();
    else navigation.navigate('Candidates', { roomId });
  };

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      headerRight={<Button label="모두 공개" variant="outline" onPress={allOn} style={styles.allOn} />}
      eyebrow={`후보 ${photos.length}장 중 ${shown}장 공개`}
      title={`${friendName}에게 보여 줄\n사진을 골라요`}
      description="같이 보낸 순간 후보에 들어간 내 사진이에요. 공개한 사진만 친구에게 보여요."
      footer={
        <>
          <Text style={styles.policy}>[사진 삭제 위치, 보관 방식 합의 후 추가]</Text>
          <Button label={manage ? '저장' : '승인하고 후보 보기'} onPress={submit} disabled={busy || (!manage && shown === 0)} />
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
              style={[styles.tile, !on && styles.tileOff]}
            >
              <PhotoBox uri={p.uri} radius={14} style={StyleSheet.absoluteFill} />
              <View style={styles.when}><Text style={styles.whenText}>{formatWhen(p.time).split(' 오')[0]}</Text></View>
              {on ? (
                <View style={styles.check}><Check on size={22} /></View>
              ) : (
                <View style={styles.hidden}>
                  <Text style={styles.hiddenText}>🔒 비공개</Text>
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
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 22 },
  tile: { width: '48.5%', height: 180, borderRadius: 16, overflow: 'hidden', borderWidth: 1.5, borderColor: 'transparent' },
  tileOff: { borderColor: color.dashed, borderStyle: 'dashed' },
  when: { position: 'absolute', left: 8, bottom: 8, paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10, backgroundColor: 'rgba(255,255,255,0.9)' },
  whenText: { fontSize: 11, fontWeight: '700', color: color.text },
  check: { position: 'absolute', top: 8, right: 8 },
  hidden: { ...StyleSheet.absoluteFillObject, backgroundColor: 'rgba(255,255,255,0.7)', alignItems: 'center', justifyContent: 'center' },
  hiddenText: { fontSize: 12, fontWeight: '700', color: color.text },
  policy: { fontSize: 12, color: color.muted, textAlign: 'center', marginBottom: 6 },
});
