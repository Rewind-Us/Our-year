import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Image } from 'expo-image';
import { getAuthorizationHeaders } from '../api/client';
import { listHiddenShots, restoreShot } from '../api/shotsHidden';
import { FormMessage } from '../components/FieldGroup';
import Header from '../components/Header';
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
      </View>
    );
  }

  return (
    <View style={styles.thumb}>
      <Image
        source={source}
        cachePolicy="none"
        onError={() => setFailed(true)}
        style={StyleSheet.absoluteFill}
        contentFit="cover"
        accessibilityLabel="캡처 미리보기"
      />
    </View>
  );
}

export default function HiddenShotsScreen({ navigation }) {
  const [items, setItems] = useState([]);
  const [nextCursor, setNextCursor] = useState(null);
  const [headers, setHeaders] = useState({});
  const [loaded, setLoaded] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [message, setMessage] = useState('');
  const [restoreMessage, setRestoreMessage] = useState('');

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [result, authHeaders] = await Promise.all([
          listHiddenShots({}),
          DEMO_MODE ? Promise.resolve({}) : getAuthorizationHeaders().catch(() => ({})),
        ]);
        if (!alive) return;
        setHeaders(authHeaders || {});
        setItems(result.items || []);
        setNextCursor(result.next_cursor || null);
      } catch (error) {
        if (alive) setMessage(error.message || '숨긴 캡처를 불러오지 못했어요.');
      } finally {
        if (alive) setLoaded(true);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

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
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <Header onBack={navigation.goBack} />
      <View style={styles.head}>
        <Text accessibilityRole="header" style={styles.title}>숨긴 캡처</Text>
        <Text style={styles.description}>버킷리스트와 관련 없어 보여서 숨긴 캡처예요. 잘못 숨겨졌으면 되돌려 주세요.</Text>
      </View>
      <ScrollView contentContainerStyle={styles.list}>
        <FormMessage>{message}</FormMessage>
        <FormMessage>{restoreMessage}</FormMessage>
        {!loaded ? (
          <View style={styles.loading}>
            <ActivityIndicator color={color.text} accessibilityLabel="숨긴 캡처를 불러오는 중" />
          </View>
        ) : items.length === 0 && !message ? (
          <Text style={styles.empty}>숨긴 캡처가 없어요.</Text>
        ) : (
          <>
            {items.map((shot) => {
              const title = shot.display_title || '제목 없음';
              return (
                <View key={shot.shot_id} style={styles.row}>
                  <ShotThumb source={previewSource(shot, headers)} />
                  <Text style={styles.cardTitle} numberOfLines={2}>{title}</Text>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={`${title} 되돌리기`}
                    onPress={() => restore(shot)}
                    style={styles.restoreButton}
                  >
                    <Text style={styles.restoreText}>되돌리기</Text>
                  </Pressable>
                </View>
              );
            })}
            {nextCursor ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="더 보기"
                accessibilityState={{ disabled: loadingMore }}
                disabled={loadingMore}
                onPress={loadMore}
                style={styles.moreButton}
              >
                {loadingMore ? (
                  <ActivityIndicator color={color.text} accessibilityLabel="더 불러오는 중" />
                ) : (
                  <Text style={styles.moreText}>더 보기</Text>
                )}
              </Pressable>
            ) : null}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: color.background },
  head: { paddingHorizontal: 24 },
  title: { marginTop: 4, fontSize: 34, fontWeight: '800', letterSpacing: -1, color: color.text },
  description: { ...font.body, color: color.muted, marginTop: 8 },
  list: { paddingHorizontal: 24, paddingTop: 16, paddingBottom: 40 },
  loading: { paddingVertical: 48, alignItems: 'center', justifyContent: 'center' },
  empty: { ...font.body, color: color.muted, textAlign: 'center', marginTop: 48 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: color.line },
  thumb: { width: 72, height: 72, borderRadius: 16, backgroundColor: '#F2F2F7', overflow: 'hidden' },
  thumbPlaceholder: { padding: 12, gap: 6 },
  bar: { height: 7, borderRadius: 4, backgroundColor: '#E2E2E6' },
  block: { flex: 1, marginTop: 4, borderRadius: 10, backgroundColor: '#E8E8EC' },
  cardTitle: { flex: 1, fontSize: 15, fontWeight: '700', color: color.text },
  restoreButton: { height: 40, paddingHorizontal: 16, borderRadius: 20, borderWidth: 1.5, borderColor: color.text, justifyContent: 'center' },
  restoreText: { fontSize: 14, fontWeight: '700', color: color.text },
  moreButton: { height: 48, marginTop: 20, borderRadius: 24, borderWidth: 1.5, borderColor: color.text, alignItems: 'center', justifyContent: 'center' },
  moreText: { fontSize: 15, fontWeight: '700', color: color.text },
});
