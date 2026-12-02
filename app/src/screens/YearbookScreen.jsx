import * as MediaLibrary from 'expo-media-library/legacy';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Button from '../components/Button';
import PhotoBox from '../components/PhotoBox';
import Screen from '../components/Screen';
import { loadYear, pickForMonth } from '../photos/library';
import { myPhoto, recapItems } from '../rooms/linkingMock';
import { useLinking } from '../rooms/useLinking';
import { color } from '../theme';

// 07.8 이어북 (각자 버전)
// 이어북은 두 사람이 같이 보는 게 아니라 각자 하나씩 가져요. 그래서 제목에는 내 이름만 넣어요.
// 달마다 한 장씩, 열두 달을 이어서 보여 줘요.
// 1순위: 이 방에서 둘 다 「맞아요」한 순간 / 2순위: 그 달 내 앨범에서 자동으로 고른 사진 / 없으면 빈 달
// 내 앨범 사진은 휴대폰 안에서만 고르고 서버로 보내지 않아요.
const FRAME_MS = 2500;

export default function YearbookScreen({ navigation, route }) {
  const { roomId } = route.params;
  const { data, now, myName, friendName } = useLinking(roomId);
  const year = new Date().getFullYear();
  const [album, setAlbum] = useState(null);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);

  // 내 앨범에서 달마다 한 장 고르기
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const perm = await MediaLibrary.getPermissionsAsync();
        if (!perm.granted) {
          if (alive) setAlbum({});
          return;
        }
        const months = await loadYear(year, 4);
        const picks = Object.fromEntries(months.map((m) => [m.month, pickForMonth(m.photos)]));
        if (alive) setAlbum(picks);
      } catch {
        if (alive) setAlbum({});
      }
    })();
    return () => {
      alive = false;
    };
  }, [year]);

  const frames = useMemo(() => {
    const linked = {};
    for (const m of data ? recapItems(data, now) : []) {
      const at = myPhoto(m).captured_at;
      if (!at) continue;
      const month = new Date(at).getMonth() + 1;
      if (!linked[month]) linked[month] = m;
    }
    const list = [{ kind: 'intro' }];
    for (let month = 1; month <= 12; month += 1) {
      const l = linked[month];
      const a = album?.[month];
      if (l) list.push({ kind: 'photo', month, uri: myPhoto(l).preview_url, date: new Date(myPhoto(l).captured_at), linked: true });
      else if (a) list.push({ kind: 'photo', month, uri: a.uri, date: new Date(a.creationTime), linked: false });
      else list.push({ kind: 'empty', month });
    }
    return list;
  }, [data, now, album]);

  useEffect(() => {
    if (paused) return undefined;
    const timer = setTimeout(() => setIndex((i) => (i + 1) % frames.length), FRAME_MS);
    return () => clearTimeout(timer);
  }, [index, paused, frames.length]);

  const f = frames[index];

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : undefined}
      eyebrow={`${year} 이어북`}
      title={`${myName}의 올해`}
      footer={
        <>
          <Button label="⤴  공유하기" onPress={() => navigation.navigate('Export', { roomId, from: 'yearbook' })} />
          <Button label="앨범으로" variant="secondary" onPress={() => navigation.reset({ index: 0, routes: [{ name: 'Home' }] })} />
        </>
      }
    >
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
            <Text style={styles.emptyText}>이 달은 사진이 없어요</Text>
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
          <Text style={styles.playText}>{paused ? '▶' : '❚❚'}</Text>
        </Pressable>
        <View style={styles.segs}>
          {frames.map((_, k) => (
            <View key={k} style={styles.seg}>
              <View style={[styles.segFill, { width: k < index ? '100%' : k === index ? '50%' : '0%' }]} />
            </View>
          ))}
        </View>
      </View>
      {album === null ? <Text style={styles.loading}>내 앨범에서 달마다 사진을 고르는 중이에요…</Text> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  frame: { alignSelf: 'center', width: 246, height: 437, borderRadius: 28, overflow: 'hidden', backgroundColor: color.soft, marginTop: 18 },
  intro: { flex: 1, justifyContent: 'center', gap: 8, paddingHorizontal: 24 },
  introYear: { fontSize: 13, fontWeight: '600', color: color.muted },
  introTitle: { fontSize: 28, fontWeight: '900', letterSpacing: -1, lineHeight: 34, color: color.text },
  introSub: { fontSize: 14, fontWeight: '600', color: color.subtle },
  emptyText: { fontSize: 15, color: color.muted },
  badge: { position: 'absolute', left: 14, top: 14, height: 28, paddingHorizontal: 11, borderRadius: 14, backgroundColor: color.background, justifyContent: 'center' },
  badgeText: { fontSize: 12, fontWeight: '700', color: color.text },
  caption: { position: 'absolute', left: 16, right: 16, bottom: 16 },
  captionText: { fontSize: 17, fontWeight: '800', color: color.onPrimary, textShadowColor: 'rgba(0,0,0,0.4)', textShadowRadius: 6 },
  controls: { flexDirection: 'row', alignItems: 'center', gap: 14, width: 246, alignSelf: 'center', marginTop: 18 },
  play: { width: 40, height: 40, borderRadius: 20, backgroundColor: color.text, alignItems: 'center', justifyContent: 'center' },
  playText: { color: color.onPrimary, fontSize: 13, fontWeight: '900' },
  segs: { flex: 1, flexDirection: 'row', gap: 3 },
  seg: { flex: 1, height: 4, borderRadius: 2, backgroundColor: color.avatar, overflow: 'hidden' },
  segFill: { height: 4, backgroundColor: color.text },
  loading: { marginTop: 12, textAlign: 'center', fontSize: 12, color: color.muted },
});
