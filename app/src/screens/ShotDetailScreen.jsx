import { Image } from 'expo-image';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { getAuthorizationHeaders } from '../api/client';
import { createBucketItem } from '../api/bucket';
import { deleteShot, getAllShots, getShot, retryShot, updateShot } from '../api/shots';
import { useAuth } from '../auth/AuthProvider';
import Button from '../components/Button';
import ConfirmDialog from '../components/ConfirmDialog';
import { Field, FieldGroup, FormMessage } from '../components/FieldGroup';
import Screen from '../components/Screen';
import SketchBorder from '../components/SketchBorder';
import Svg, { Path } from 'react-native-svg';
import { API_URL, DEMO_MODE } from '../config';
import { CAN_READ_SCREENSHOTS, CAN_READ_SHOT_TEXT, readShotText } from '../photos/screenshots';
import { rememberDeletedShot } from '../shots/deletedShots';
import { previewSources } from '../shots/shotPreview';
import { cleanTitle, savedMonth, shotPollMs, shotStatusText, shotTitle, titleCandidates } from '../shots/shotView';
import { categoryOf, decide, deleteMockShot, editMockShot, getMockShot, getMockShots } from '../shots/shotsMock';
import { useShotQuery } from '../shots/useShotQuery';
import { color, radius } from '../theme';

const DECISIONS = {
  next_year: '내년에 해 볼래요',
  done: '이미 했어요',
  past: '지난 관심',
};

function Preview({ sources, demo, label, missing }) {
  const [step, setStep] = useState(0); // 그림을 찾는 곳(사진첩, 서버) 순서
  const source = sources[step] ?? null;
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
      <SketchBorder corner={28} />
      {image && !failed ? (
        <Image
          key={`${step}-${attempt}`}
          source={image}
          accessibilityLabel="캡처 이미지"
          accessible
          cachePolicy="none"
          contentFit="contain"
          onError={() => (sources[step + 1] ? setStep(step + 1) : setFailed(true))}
          style={styles.image}
        />
      ) : demo ? (
        <View style={styles.mockImage} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          <View style={[styles.bar, styles.barTop]} />
          <View style={[styles.bar, { width: '85%' }]} />
          <View style={[styles.bar, { width: '75%' }]} />
          <View style={styles.block} />
        </View>
      ) : source && !failed ? (
        <ActivityIndicator color={color.text} />
      ) : (
        <>
          <Text style={[styles.note, styles.missing]}>{missing}</Text>
          {source ? <Button label="이미지 다시 불러오기" variant="text" onPress={() => {
            setFailed(false);
            setAttempt((value) => value + 1);
          }} /> : null}
        </>
      )}
      {label ? (
        <View style={styles.tag}>
          <SketchBorder corner={14} />
          <Text style={styles.tagText}>{label}</Text>
        </View>
      ) : null}
    </View>
  );
}

// 잇기 앨범에서 관련 사진을 찾았을 때 보여 주는 줄이에요.
const CHECK = 'M4.8 12.3 C5.3 12.7 6.5 14.0 7.4 14.7 C8.3 15.4 9.3 16.7 10.1 16.7 C10.8 16.7 11.2 15.5 11.9 14.7 C12.6 13.9 13.5 12.7 14.3 11.8 C15.2 11.0 16.3 10.3 17.1 9.5 C17.9 8.7 18.9 7.4 19.2 7.0';
function Linked({ text }) {
  return (
    <View style={styles.linked}>
      <SketchBorder corner={18} />
      <Svg width={20} height={20} viewBox="0 0 24 24" fill="none" stroke={color.text} strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round">
        <Path d={CHECK} />
      </Svg>
      <Text style={styles.linkedText}>{text}</Text>
    </View>
  );
}

// 모델이 고른 제목 후보(최대 3개, 점수순). 하나를 누르면 그 제목으로 저장해요(KAN-59).
function TitleCandidates({ shot, disabled, onPick }) {
  const candidates = titleCandidates(shot);
  if (shot.status !== 'done' || candidates.length < 2) return null;
  return (
    <View style={styles.section}>
      <Text style={styles.note}>어떤 제목이 맞나요? 고르면 바로 저장해요.</Text>
      <View style={styles.chips} accessibilityRole="radiogroup">
        {candidates.map((candidate) => {
          const selected = candidate === cleanTitle(shot.display_title);
          return (
            <Pressable
              key={candidate}
              accessibilityRole="radio"
              accessibilityState={{ selected, disabled }}
              disabled={disabled || selected}
              onPress={() => onPick(candidate)}
              style={({ pressed }) => [styles.chip, selected && styles.chipSelected, pressed && styles.chipPressed]}
            >
              <SketchBorder corner={18} />
              <Text style={[styles.chipText, selected && styles.chipTextSelected]} numberOfLines={2}>{candidate}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

function ShotCard({ shot, label, authorization, position, total, onBack, onNext, onSave, onRetry, onDecision, onDelete, error }) {
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [askDelete, setAskDelete] = useState(false);
  const working = useRef(false);
  const { shot_id, client_shot_id, preview_url } = shot;
  // 5초마다 새로 받은 캡처로 그림을 다시 불러오지 않게, 그림 주소에 쓰는 값이 바뀔 때만 새로 만들어요.
  const sources = useMemo(() => (DEMO_MODE ? [] : previewSources(
    { shot_id, client_shot_id, preview_url },
    { apiUrl: API_URL, authorization, library: CAN_READ_SCREENSHOTS },
  )), [shot_id, client_shot_id, preview_url, authorization]);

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
      eyebrow={`${savedMonth(shot)}월에 저장했어요${shot.saved_count > 1 ? `, ${shot.saved_count}번` : ''}`}
      title={shotTitle(shot)}
    >
      <Preview
        sources={sources}
        demo={DEMO_MODE}
        label={label}
        missing={preview_url ? '캡처 이미지를 불러오지 못했어요.' : '이 휴대폰 사진첩에 캡처가 없어서 이미지는 볼 수 없어요. 캡처 이미지는 서버에 남겨 두지 않아요.'}
      />
      {DEMO_MODE && shot.linked ? <Linked text={shot.linked} /> : null}
      {pending || failed ? (
        <View style={styles.status} accessibilityLiveRegion="polite">
          {pending ? <ActivityIndicator color={color.text} /> : null}
          <Text style={styles.note}>{shotStatusText(shot)}</Text>
        </View>
      ) : null}
      {needsTitle || failed ? <Text style={styles.note}>캡처를 보며 제목과 활동을 직접 적을 수 있어요.</Text> : null}
      {failed && onRetry ? <Button label="다시 분석" variant="outline" disabled={busy} onPress={() => run(onRetry)} /> : null}

      {!draft ? <TitleCandidates shot={shot} disabled={busy} onPick={(title) => run(() => onSave({ user_title: title }), '제목을 골랐어요.')} /> : null}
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
      {!draft ? <Button label="이 캡처 지우기" variant="text" onPress={() => setAskDelete(true)} disabled={busy} /> : null}
      <ConfirmDialog
        visible={askDelete}
        title="이 캡처를 지울까요?"
        body="앱에서만 지워요. 사진첩의 캡처와 버킷리스트에 담은 것은 그대로 있어요."
        okLabel="지우기"
        danger
        onCancel={() => setAskDelete(false)}
        onOk={() => {
          setAskDelete(false);
          run(onDelete);
        }}
      />
    </Screen>
  );
}

const detailPollMs = (data) => shotPollMs(data.shot ? [data.shot] : []);

export default function ShotDetailScreen({ navigation, route }) {
  const { session } = useAuth();
  const { id, ids, cat } = route.params ?? {};
  const load = useCallback(async (options) => {
    if (DEMO_MODE) {
      const list = (await getMockShots()).filter((item) => !cat || categoryOf(item.category_id)?.category_id === cat);
      const shot = id ? await getMockShot(id) : list[0];
      return { shot, sequence: ids ?? list.map((item) => item.shot_id) };
    }
    if (id) {
      const [shot, headers] = await Promise.all([getShot(id, options), getAuthorizationHeaders()]);
      return { shot, authorization: headers.Authorization, sequence: ids ?? [] };
    }
    // 「하나씩 다시 보기」와 「더 고르기」는 아직 고르지 않은 캡처를 차례로 보여 줘요(KAN-121).
    // 예전에는 첫 캡처 한 장만 불러와서, 고르고 나면 같은 캡처로만 돌아왔어요.
    const filters = cat ? { decision: 'none', category: cat } : { decision: 'none' };
    const [pending, headers] = await Promise.all([getAllShots(filters, options), getAuthorizationHeaders()]);
    return { shot: pending[0], authorization: headers.Authorization, sequence: pending.map((item) => item.shot_id), done: pending.length === 0 };
  }, [id, ids, cat]);
  const { data, error, reload, applyUpdate } = useShotQuery(load, !DEMO_MODE && detailPollMs);
  const shot = data?.shot;

  if (!shot || error?.status === 404) {
    return (
      <Screen onBack={navigation.goBack} title="캡처">
        <Text style={styles.note}>{error?.message || (data?.done ? '남은 캡처를 모두 골랐어요.' : data ? '볼 수 있는 캡처가 없어요.' : '캡처를 불러오는 중이에요.')}</Text>
        {error ? <Button label="다시 불러오기" variant="text" onPress={reload} /> : null}
      </Screen>
    );
  }

  const index = data.sequence.indexOf(shot.shot_id);
  const next = index >= 0 ? data.sequence[index + 1] : null;
  const goNext = next ? () => navigation.replace('ShotDetail', { cat, id: next, ids: data.sequence }) : null;
  const apply = (updated) => applyUpdate((previous) => ({ ...previous, shot: updated }));
  const save = async (patch) => apply(await (DEMO_MODE ? editMockShot(shot.shot_id, patch) : updateShot(shot.shot_id, patch)));
  // 글자만 올린 캡처는 사진첩에서 글자를 다시 읽어 보내요(KAN-128).
  const canRetry = !DEMO_MODE && Boolean(shot.preview_url || CAN_READ_SHOT_TEXT);
  const retry = async () => {
    const ocr = shot.preview_url ? undefined : await readShotText(shot.client_shot_id);
    apply(await retryShot(shot.shot_id, ocr));
  };
  const choose = async (choice) => {
    // 고르면 저장하고 바로 다음 캡처로 넘어가요. 마지막 캡처면 버킷리스트로 가요.
    // 실제 모드에서 「내년에 해 볼래요」는 버킷 항목을 만들고, 서버가 캡처 결정도 next_year로 바꿔요(KAN-53).
    if (DEMO_MODE) await decide(shot, choice);
    else if (choice === 'next_year') {
      try {
        await createBucketItem({ title: shotTitle(shot), shot_ids: [shot.shot_id] });
      } catch (err) {
        // 이미 버킷에 넣은 캡처면 결정만 저장해요. 버킷에서 뺀 캡처는 다시 담겨요.
        if (err.code !== 'shot_in_bucket') throw err;
        await save({ decision: choice });
      }
    } else await save({ decision: choice });
    if (goNext) goNext();
    else navigation.replace('Bucket');
  };

  const remove = async () => {
    if (DEMO_MODE) await deleteMockShot(shot.shot_id);
    else {
      await deleteShot(shot.shot_id);
      // 기억하지 못해도 지우기는 끝난 거예요. 다음에 정리할 때 다시 올라올 수만 있어요.
      await rememberDeletedShot(session?.user?.id, shot.client_shot_id).catch(() => {});
    }
    if (next) navigation.replace('ShotDetail', { cat, id: next, ids: data.sequence.filter((item) => item !== shot.shot_id) });
    else navigation.goBack();
  };

  return (
    <ShotCard
      key={shot.shot_id}
      shot={shot}
      label={DEMO_MODE ? categoryOf(shot.category_id)?.label : null}
      authorization={data.authorization}
      position={index + 1}
      total={data.sequence.length}
      onBack={navigation.goBack}
      onNext={goNext}
      onSave={save}
      onRetry={canRetry ? retry : null}
      onDecision={choose}
      onDelete={remove}
      error={error}
    />
  );
}

const styles = StyleSheet.create({
  position: { fontSize: 14, fontWeight: '700', color: color.text },
  frame: { marginTop: 18, padding: 12, borderRadius: radius.card, backgroundColor: color.background },
  image: { height: 300, borderRadius: 18, backgroundColor: color.soft },
  mockImage: { height: 300, backgroundColor: color.soft, borderRadius: 18, padding: 22, gap: 10 },
  bar: { height: 10, borderRadius: 5, backgroundColor: '#E8E8E8' },
  barTop: { width: '60%', height: 14, borderRadius: 7, backgroundColor: '#E2E2E2' },
  block: { flex: 1, marginTop: 6, borderRadius: 12, backgroundColor: '#EAEAEA' },
  tag: { position: 'absolute', left: 24, top: 24, height: 28, paddingHorizontal: 12, borderRadius: 14, backgroundColor: color.background, justifyContent: 'center' },
  tagText: { fontSize: 12, fontWeight: '800', color: color.text },
  linked: { marginTop: 12, flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 12, paddingHorizontal: 16, borderRadius: 18, backgroundColor: color.soft },
  linkedText: { flex: 1, fontSize: 14, fontWeight: '600', color: color.text },
  section: { gap: 8, marginTop: 16 },
  status: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 8 },
  note: { fontSize: 15, lineHeight: 22, color: color.subtle },
  missing: { padding: 16, textAlign: 'center' },
  activity: { fontSize: 16, fontWeight: '700', color: color.text },
  row: { flexDirection: 'row', gap: 8 },
  half: { flex: 1, minHeight: 54 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chip: { minHeight: 44, maxWidth: '100%', paddingVertical: 10, paddingHorizontal: 16, borderRadius: 18, backgroundColor: color.background, justifyContent: 'center' },
  chipSelected: { backgroundColor: color.soft },
  chipPressed: { opacity: 0.7 },
  chipText: { fontSize: 15, fontWeight: '600', color: color.text },
  chipTextSelected: { fontWeight: '800' },
});
