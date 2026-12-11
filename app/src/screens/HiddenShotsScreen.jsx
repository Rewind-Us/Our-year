import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import { getAuthorizationHeaders } from '../api/client';
import { listHiddenShots, restoreShot } from '../api/shotsHidden';
import { cleanTitle, hiddenCountLabel } from '../shots/shotView';
import Button from '../components/Button';
import { FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import SketchCard, { SketchLine } from '../components/SketchCard';
import { API_URL, DEMO_MODE } from '../config';
import { color, font } from '../theme';

// 숨긴 캡처 목록과 복구 화면이에요.
// 미리보기는 GET /shots/{id}/preview를 인증 헤더와 함께 불러오고,
// 못 불러오면 자리표시를 보여 줘요.

// 캡처 미리보기 주소예요. 서버가 준 preview_url을 쓰고, 없으면 미리보기 경로를 만들어요.
function previewSource(shot, headers) {
  const url = shot.preview_url;
  if (url && typeof url !== 'string') return url;
  const uri = typeof url === 'string' && url
    ? (url.startsWith('http') ? url : `${API_URL}${url}`)
    : `${API_URL}/shots/${encodeURIComponent(shot.shot_id)}/preview`;
  return { uri, headers };
}

function ShotThumb({ source }) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [source?.uri]);

  // 예시 모드의 캡처는 미리보기가 없어 자리표시를 보여 줘요.
  if (DEMO_MODE || !source || failed) {
    return (
      <View style={[styles.thumb, styles.thumbPlaceholder]}>
        <View style={[styles.bar, { width: '60%', height: 10 }]} />
        <View style={[styles.bar, { width: '85%' }]} />
        <View style={[styles.bar, { width: '70%' }]} />
        <View style={styles.block} />
        <SketchBorder corner={14} />
      </View>
    );
  }

  return (
    <View style={styles.thumb}>
      <Image
        source={source}
        cachePolicy="none"
        onError={() => setFailed(true)}
        style={[StyleSheet.absoluteFill, styles.thumbImage]}
        contentFit="cover"
        accessibilityLabel="캡처 미리보기"
      />
      <SketchBorder corner={14} />
    </View>
  );
}

export default function HiddenShotsScreen({ navigation, route }) {
  const total = route?.params?.total;
  const [restored, setRestored] = useState(0);
  const [items, setItems] = useState([]);
  const [nextCursor, setNextCursor] = useState(null);
  const [headers, setHeaders] = useState({});
  const [loaded, setLoaded] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [message, setMessage] = useState('');
  const [restoreMessage, setRestoreMessage] = useState('');

  // 처음 목록을 불러와요. 실패하면 '다시 불러오기'로 다시 불러요.
  const load = useCallback(async (isAlive = () => true) => {
    setLoaded(false);
    setMessage('');
    try {
      const [result, authHeaders] = await Promise.all([
        listHiddenShots({}),
        DEMO_MODE ? Promise.resolve({}) : getAuthorizationHeaders().catch(() => ({})),
      ]);
      if (!isAlive()) return;
      setHeaders(authHeaders || {});
      setItems(result.items || []);
      setNextCursor(result.next_cursor || null);
    } catch (error) {
      if (isAlive()) setMessage(error.message || '숨긴 캡처를 불러오지 못했어요.');
    } finally {
      if (isAlive()) setLoaded(true);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    load(() => alive);
    return () => {
      alive = false;
    };
  }, [load]);

  const loadMore = async () => {
    if (!nextCursor || loadingMore) return;
    setLoadingMore(true);
    setMessage('');
    try {
      const result = await listHiddenShots({ cursor: nextCursor });
      setItems((current) => {
        const seen = new Set(current.map((shot) => shot.shot_id));
        return [...current, ...(result.items || []).filter((shot) => !seen.has(shot.shot_id))];
      });
      setNextCursor(result.next_cursor || null);
    } catch (error) {
      setMessage(error.message || '숨긴 캡처를 불러오지 못했어요.');
    } finally {
      setLoadingMore(false);
    }
  };

  // 목록에서 바로 빼고, 실패하면 있던 자리로 다시 넣어요.
  const restore = async (shot) => {
    const index = items.findIndex((item) => item.shot_id === shot.shot_id);
    if (index < 0) return;
    setRestoreMessage('');
    setItems((current) => current.filter((item) => item.shot_id !== shot.shot_id));
    try {
      await restoreShot(shot.shot_id);
      setRestored((count) => count + 1);
    } catch (error) {
      setItems((current) => {
        if (current.some((item) => item.shot_id === shot.shot_id)) return current;
        const next = [...current];
        next.splice(Math.min(index, next.length), 0, shot);
        return next;
      });
      setRestoreMessage(error.message || '되돌리지 못했어요.');
    }
  };

  return (
    <Screen
      onBack={navigation.goBack}
      eyebrow={loaded ? hiddenCountLabel({ total, restored, loadedCount: items.length, hasMore: Boolean(nextCursor) }) : undefined}
      title="숨긴 캡처"
      titleStyle={styles.title}
      description="버킷리스트와 관련 없어 보여서 숨긴 캡처예요. 잘못 숨겨졌으면 되돌려 주세요."
    >
      <FormMessage>{message}</FormMessage>
      <FormMessage>{restoreMessage}</FormMessage>
      {!loaded ? (
        <View style={styles.loading}>
          <ActivityIndicator color={color.text} accessibilityLabel="숨긴 캡처를 불러오는 중" />
        </View>
      ) : items.length === 0 && message ? (
        <Button label="다시 불러오기" variant="outline" onPress={() => load()} style={styles.moreButton} />
      ) : items.length === 0 ? (
        <Text style={styles.empty}>숨긴 캡처가 없어요.</Text>
      ) : (
        <>
          {items.length > 0 ? (
            <SketchCard corner={24} style={styles.card}>
              {items.map((shot, index) => {
                const title = cleanTitle(shot.display_title) || '제목 없음';
                return (
                  <View key={shot.shot_id}>
                    <View style={styles.row}>
                      <ShotThumb source={previewSource(shot, headers)} />
                      <Text style={styles.cardTitle} numberOfLines={2}>{title}</Text>
                      <Button
                        variant="outline"
                        label="되돌리기"
                        accessibilityLabel={`${title} 되돌리기`}
                        onPress={() => restore(shot)}
                        style={styles.restoreButton}
                      />
                    </View>
                    {index < items.length - 1 ? <SketchLine /> : null}
                  </View>
                );
              })}
            </SketchCard>
          ) : null}
          {nextCursor ? (
            <Button
              variant="outline"
              label="더 보기"
              accessibilityLabel="더 보기"
              disabled={loadingMore}
              onPress={loadMore}
              style={styles.moreButton}
            >
              {loadingMore ? <ActivityIndicator color={color.text} accessibilityLabel="더 불러오는 중" /> : null}
            </Button>
          ) : null}
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 34, marginTop: 4 },
  loading: { paddingVertical: 48, alignItems: 'center', justifyContent: 'center' },
  empty: { ...font.body, color: color.muted, textAlign: 'center', marginTop: 48 },
  card: { paddingHorizontal: 16, paddingVertical: 4, marginTop: 20 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12 },
  thumb: { width: 64, height: 64, borderRadius: 14, backgroundColor: color.soft },
  thumbImage: { borderRadius: 14 },
  thumbPlaceholder: { padding: 12, gap: 6 },
  bar: { height: 7, borderRadius: 4, backgroundColor: color.line },
  block: { flex: 1, marginTop: 4, borderRadius: 10, backgroundColor: color.line },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: '700', color: color.text },
  restoreButton: { minHeight: 40, paddingHorizontal: 16 },
  moreButton: { marginTop: 20 },
});
