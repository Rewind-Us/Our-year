import { Image } from 'expo-image';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Platform, StyleSheet, Text, View } from 'react-native';
import { getAuthorizationHeaders } from '../api/client';
import { getShot, getShots, retryShot, updateShot } from '../api/shots';
import Button from '../components/Button';
import { Field, FieldGroup, FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import { API_URL, DEMO_MODE } from '../config';
import { savedMonth, shotStatusText, shotTitle } from '../shots/shotView';
import { categoryOf, decide, editMockShot, getMockShot, getMockShots } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color, radius } from '../theme';

const DECISIONS = {
  next_year: '내년에 해 볼래요',
  done: '이미 했어요',
  past: '지난 관심',
};

function Preview({ source, demo }) {
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [objectUrl, setObjectUrl] = useState(null);
  const web = Platform.OS === 'web';

  useEffect(() => {
    setFailed(false);
    if (!web || !source) return undefined;
    const controller = new AbortController();
    const { signal } = controller;
    let url;
    setObjectUrl(null);
    const load = async () => {
      try {
        const response = await fetch(source.uri, { headers: source.headers, signal, cache: 'no-store', redirect: 'error' });
        if (!response.ok) throw new Error('미리보기 응답 오류');
        const blob = await response.blob();
        if (signal.aborted) return;
        url = URL.createObjectURL(blob);
        setObjectUrl(url);
      } catch {
        if (!signal.aborted) setFailed(true);
      }
    };
    load();
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [source, web, attempt]);

  const image = web ? objectUrl : source;
  return (
    <View style={styles.frame}>
      {image && !failed ? (
        <Image
          key={attempt}
          source={image}
          accessibilityLabel="캡처 이미지"
          accessible
          cachePolicy="none"
          contentFit="contain"
          onError={() => setFailed(true)}
          style={styles.image}
        />
      ) : demo ? (
        <View style={styles.mockImage} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          <View style={[styles.bar, { width: '65%' }]} />
          <View style={[styles.bar, { width: '85%' }]} />
          <View style={styles.block} />
        </View>
      ) : source && !failed ? (
        <ActivityIndicator color={color.text} />
      ) : (
        <>
          <Text style={styles.note}>캡처 이미지를 불러오지 못했어요.</Text>
          {source ? <Button label="이미지 다시 불러오기" variant="text" onPress={() => {
            setFailed(false);
            setAttempt((value) => value + 1);
          }} /> : null}
        </>
      )}
    </View>
  );
}

function ShotCard({ shot, authorization, position, total, onBack, onNext, onSave, onRetry, onDecision, error }) {
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const working = useRef(false);
  const previewPath = `/shots/${encodeURIComponent(shot.shot_id)}/preview`;
  const canPreview = Boolean(authorization && shot.preview_url === previewPath);
  const source = useMemo(() => canPreview ? {
    uri: API_URL + previewPath,
    headers: { Authorization: authorization },
  } : null, [canPreview, authorization, previewPath]);

  const startEditing = () => {
    const title = shot.user_title ?? shot.display_title ?? '';
    const activity = shot.user_activity ?? shot.activity ?? '';
    setMessage('');
    setDraft({ title, activity, initialTitle: title, initialActivity: activity });
  };

  const run = async (action, successMessage = '') => {
    if (working.current) return;
    working.current = true;
    setBusy(true);
    setMessage('');
    try {
      await action();
      setMessage(successMessage);
    } catch (err) {
      setMessage(err.message || '다시 시도해 주세요.');
    } finally {
      working.current = false;
      setBusy(false);
    }
  };

  const save = () => run(async () => {
    const patch = {};
    if (draft.title !== draft.initialTitle) patch.user_title = draft.title.trim() || null;
    if (draft.activity !== draft.initialActivity) patch.user_activity = draft.activity.trim() || null;
    if (Object.keys(patch).length) await onSave(patch);
    setDraft(null);
  }, '수정했어요.');

  const needsTitle = shot.status === 'done' && !shot.display_title;
  const failed = shot.status === 'failed';
  const pending = shot.status === 'queued' || shot.status === 'analyzing';

  return (
    <Screen
      onBack={onBack}
      headerRight={position > 0 ? <Text style={styles.position}>{position} / {total}</Text> : null}
      eyebrow={`${savedMonth(shot)}월에 저장했어요`}
      title={shotTitle(shot)}
    >
      <Preview source={source} demo={DEMO_MODE} />
      {DEMO_MODE && shot.linked ? <Text style={styles.note}>{shot.linked}</Text> : null}
      {pending || failed ? (
        <View style={styles.status} accessibilityLiveRegion="polite">
          {pending ? <ActivityIndicator color={color.text} /> : null}
          <Text style={styles.note}>{shotStatusText(shot)}</Text>
        </View>
      ) : null}
      {needsTitle || failed ? <Text style={styles.note}>캡처를 보며 제목과 활동을 직접 적을 수 있어요.</Text> : null}
      {failed && onRetry ? <Button label="다시 분석" variant="outline" disabled={busy} onPress={() => run(onRetry)} /> : null}

      <View style={styles.section}>
        <Text style={styles.activity}>활동: {shot.user_activity ?? shot.activity ?? '아직 없어요'}</Text>
        {draft ? (
          <>
            <FieldGroup>
              <Field label="제목" value={draft.title} maxLength={200} editable={!busy} onChangeText={(title) => setDraft((old) => ({ ...old, title }))} />
              <Field label="활동" value={draft.activity} maxLength={200} editable={!busy} onChangeText={(activity) => setDraft((old) => ({ ...old, activity }))} />
            </FieldGroup>
            <View style={styles.row}>
              <Button label="수정 저장" onPress={save} disabled={busy} style={styles.half} />
              <Button label="취소" variant="outline" onPress={() => setDraft(null)} disabled={busy} style={styles.half} />
            </View>
          </>
        ) : (
          <Button label={needsTitle || failed ? '직접 입력' : '제목과 활동 수정'} variant="outline" disabled={busy} onPress={startEditing} />
        )}
        <FormMessage>{message || error?.message}</FormMessage>
      </View>
      {!draft && (!pending || shot.display_title) ? (
        <View style={styles.section}>
          {shot.decision ? <Text style={styles.note}>내가 고른 것: {DECISIONS[shot.decision]}</Text> : null}
          <Button label={DECISIONS.next_year} onPress={() => run(() => onDecision('next_year'))} disabled={busy} />
          <View style={styles.row}>
            <Button label={DECISIONS.done} variant="outline" onPress={() => run(() => onDecision('done'))} disabled={busy} style={styles.half} />
            <Button label={DECISIONS.past} variant="outline" onPress={() => run(() => onDecision('past'))} disabled={busy} style={styles.half} />
          </View>
        </View>
      ) : null}
      {onNext && !draft ? <Button label="다음 캡처" variant="text" onPress={onNext} disabled={busy} /> : null}
    </Screen>
  );
}

export default function ShotDetailScreen({ navigation, route }) {
  const { id, ids, cat } = route.params ?? {};
  const load = useCallback(async (options) => {
    if (DEMO_MODE) {
      const list = (await getMockShots()).filter((item) => !cat || categoryOf(item.category_id)?.category_id === cat);
      const shot = id ? await getMockShot(id) : list[0];
      return { shot, sequence: ids ?? list.map((item) => item.shot_id) };
    }
    const [shot, headers] = await Promise.all([
      id ? getShot(id, options) : getShots({ limit: 1, category: cat }, options).then((page) => page.items[0]),
      getAuthorizationHeaders(),
    ]);
    return { shot, authorization: headers.Authorization, sequence: ids ?? [] };
  }, [id, ids, cat]);
  const { data, error, reload, applyUpdate } = useShotQuery(load, !DEMO_MODE);
  const shot = data?.shot;

  if (!shot || error?.status === 404) {
    return (
      <Screen onBack={navigation.goBack} title="캡처">
        <Text style={styles.note}>{error?.message || (data ? '볼 수 있는 캡처가 없어요.' : '캡처를 불러오는 중이에요.')}</Text>
        {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : null}
      </Screen>
    );
  }

  const index = data.sequence.indexOf(shot.shot_id);
  const next = index >= 0 ? data.sequence[index + 1] : null;
  const goNext = next ? () => navigation.replace('ShotDetail', { cat, id: next, ids: data.sequence }) : null;
  const apply = (updated) => applyUpdate((previous) => ({ ...previous, shot: updated }));
  const save = async (patch) => apply(await (DEMO_MODE ? editMockShot(shot.shot_id, patch) : updateShot(shot.shot_id, patch)));
  const retry = async () => apply(await retryShot(shot.shot_id));
  const choose = async (choice) => {
    if (!DEMO_MODE) return save({ decision: choice });
    await decide(shot, choice);
    if (goNext) goNext();
    else navigation.replace('Bucket');
  };

  return (
    <ShotCard
      key={shot.shot_id}
      shot={shot}
      authorization={data.authorization}
      position={index + 1}
      total={data.sequence.length}
      onBack={navigation.goBack}
      onNext={goNext}
      onSave={save}
      onRetry={DEMO_MODE ? null : retry}
      onDecision={choose}
      error={error}
    />
  );
}

const styles = StyleSheet.create({
  position: { fontSize: 14, fontWeight: '700', color: color.text },
  frame: { marginTop: 18, padding: 12, borderRadius: radius.card, borderWidth: 1.5, borderColor: color.text },
  image: { height: 320, borderRadius: 16, backgroundColor: color.soft },
  mockImage: { height: 240, backgroundColor: color.soft, borderRadius: 16, padding: 20, gap: 10 },
  bar: { height: 10, borderRadius: 5, backgroundColor: '#E2E2E6' },
  block: { flex: 1, borderRadius: 12, backgroundColor: '#E8E8EC' },
  section: { gap: 8, marginTop: 16 },
  status: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8 },
  note: { fontSize: 15, lineHeight: 22, color: color.subtle },
  activity: { fontSize: 16, fontWeight: '700', color: color.text },
  row: { flexDirection: 'row', gap: 8 },
  half: { flex: 1, minHeight: 54 },
});
