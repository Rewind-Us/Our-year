import { useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { SvgXml } from 'react-native-svg';
import { EMPTY_WINDOW } from '../art/drawings';
import { requestAnalysisRetry, requestReselect } from '../api/linkingRecovery';
import { FormMessage } from '../components/FieldGroup';
import { DEMO_MODE } from '../config';
import AlbumOptionsButton from '../components/AlbumOptionsButton';
import Button from '../components/Button';
import Screen from '../components/Screen';
import SketchCard from '../components/SketchCard';
import { retryAnalysis } from '../rooms/linkingMock';
import { color } from '../theme';

// 07.5 예외: 후보 없음, 분석 실패
const COPY = {
  analysis_failed: {
    eyebrow: '분석 실패',
    title: '분석하지\n못했어요',
    sub: '고른 사진은 그대로 남아 있어요.',
    tips: ['다시 시도해도 사진이 두 번 올라가지 않아요', '계속 안 되면 잠시 후에 다시 열어 주세요'],
  },
  no_candidates: {
    eyebrow: '후보 없음',
    title: '같이 보낸 순간을\n찾지 못했어요',
    sub: '촬영 시각이 가깝거나 장소가 비슷한 사진이 없었어요.',
    tips: ['같은 날 함께 있었던 사진으로 다시 골라 보세요', '촬영 시각이 빠진 사진은 찾기 어려워요', '공개한 사진이 너무 적지 않은지 확인해 보세요'],
  },
};

export default function EmptyScreen({ navigation, route }) {
  // kind는 계약의 방 상태예요: no_candidates, analysis_failed
  const { roomId, kind = 'no_candidates' } = route.params || {};
  const copy = COPY[kind] || COPY.no_candidates;
  const failed = kind === 'analysis_failed';
  const pending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  const home = () => navigation.reset({ index: 0, routes: [{ name: 'Home' }] });
  const recover = async (action) => {
    if (!roomId || pending.current) return;
    pending.current = true;
    setBusy(true);
    setMessage('');
    try {
      if (action === 'retry') {
        await (DEMO_MODE ? retryAnalysis(roomId) : requestAnalysisRetry(roomId));
        navigation.replace('Status', { roomId });
      } else {
        if (!DEMO_MODE) await requestReselect(roomId);
        navigation.replace('Select', { roomId });
      }
    } catch (error) {
      setMessage(error.message || '요청을 처리하지 못했어요. 다시 시도해 주세요.');
    } finally {
      pending.current = false;
      setBusy(false);
    }
  };

  return (
    <Screen
      onBack={navigation.canGoBack() ? navigation.goBack : home}
      headerRight={roomId ? <AlbumOptionsButton roomId={roomId} canManage={!failed} /> : null}
      eyebrow={copy.eyebrow}
      title={copy.title}
      footer={
        <View style={styles.actions}>
          <FormMessage>{message}</FormMessage>
          <Button label="내 사진으로 이어북 만들기" variant="secondary" disabled={busy || !roomId}
            onPress={() => navigation.navigate('Yearbook', { roomId, personalFirst: true, returnTo: 'Empty', returnKind: kind })} />
          <View style={styles.row}>
            <Button label="앨범으로" variant="outline" onPress={home} disabled={busy} style={styles.half} />
            <Button
              label={failed ? '다시 시도' : '다시 고르기'}
              onPress={() => recover(failed ? 'retry' : 'reselect')}
              disabled={busy || !roomId}
              style={styles.half}
            />
          </View>
          {failed && !DEMO_MODE ? (
            <Button label="사진 다시 고르기" variant="text" onPress={() => recover('reselect')} disabled={busy || !roomId} />
          ) : null}
        </View>
      }
    >
      <View style={styles.art} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        <SvgXml xml={EMPTY_WINDOW} width={300} height={169} />
      </View>
      <SketchCard style={styles.box}>
        <Text style={styles.sub}>{copy.sub}</Text>
        {copy.tips.map((t) => (
          <View key={t} style={styles.tip}>
            <View style={styles.bullet} />
            <Text style={styles.tipText}>{t}</Text>
          </View>
        ))}
      </SketchCard>
    </Screen>
  );
}

const styles = StyleSheet.create({
  art: { alignItems: 'center', paddingTop: 32, marginBottom: -10 },
  box: { paddingVertical: 20, paddingHorizontal: 22, gap: 12 },
  sub: { fontSize: 14, color: color.subtle },
  tip: { flexDirection: 'row', gap: 10 },
  bullet: { width: 5, height: 5, marginTop: 9, borderRadius: 3, backgroundColor: color.text },
  tipText: { flex: 1, fontSize: 15, fontWeight: '600', lineHeight: 22, color: color.text },
  actions: { gap: 8 },
  row: { flexDirection: 'row', gap: 10 },
  half: { flex: 1 },
});
