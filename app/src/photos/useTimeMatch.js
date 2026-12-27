import { useIsFocused } from '@react-navigation/native';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getPhotoTimes, sendPhotoTimes } from '../api/linking';
import { photoMinutes } from './autoPick';

// 04 사진 고르기에서 두 사람이 찍은 시각을 맞춰요(KAN-143, 서버 계약은 docs/linking-api.md).
//   checking → ask(동의 전) → waiting(친구를 기다림) → ready(겹친 시각을 받음)
//   alone: 시각을 보내지 않고 내 사진만 보고 골라요. 시각을 맞출 수 없는 옛 서버에서도 alone이에요.
// 한 번 동의한 방은 다시 열 때 묻지 않고, 그사이 늘어난 사진의 시각까지 다시 보내요.
const POLL_MS = 5000;
const SLOW_POLL_MS = 20000;
const SLOW_AFTER = 24; // 2분

const CHECKING = { status: 'checking', minutes: [] };
const ALONE = { status: 'alone', minutes: [] };

// photos는 사진첩을 다 읽기 전에는 null이에요.
export function useTimeMatch(roomId, photos, onSubmitted) {
  const focused = useIsFocused();
  const [match, setMatch] = useState(CHECKING);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const alone = useRef(false);
  const submitted = useRef(onSubmitted);
  submitted.current = onSubmitted;
  const mine = useMemo(() => (photos ? photoMinutes(photos) : null), [photos]);

  useEffect(() => {
    if (!mine) return undefined;
    // 캡처와 저장한 그림뿐이면 맞춰 볼 시각이 없어요.
    if (alone.current || mine.length === 0) {
      setMatch(ALONE);
      return undefined;
    }
    let alive = true;
    setMatch(CHECKING);
    (async () => {
      let saved;
      try {
        saved = await getPhotoTimes(roomId);
        const next = saved.status === 'not_sent' ? { status: 'ask', minutes: [] } : await sendPhotoTimes(roomId, mine);
        if (alive) setMatch(next);
      } catch (e) {
        if (!alive) return;
        if (e.code === 'already_submitted') submitted.current();
        else if (saved) setMatch(saved); // 새 시각을 못 보내도 전에 맞춰 둔 결과를 써요.
        else if (e.status === 404 && e.code === 'error') setMatch(ALONE); // 이 API가 없는 옛 서버
        else setMatch({ status: 'ask', minutes: [] });
      }
    })();
    return () => {
      alive = false;
    };
  }, [mine, roomId]);

  const agree = useCallback(async () => {
    setBusy(true);
    setError('');
    try {
      setMatch(await sendPhotoTimes(roomId, mine));
    } catch (e) {
      if (e.code === 'already_submitted') submitted.current();
      else setError(e.message || '시각을 보내지 못했어요. 다시 시도해 주세요.');
    } finally {
      setBusy(false);
    }
  }, [mine, roomId]);

  const pickAlone = useCallback(() => {
    alone.current = true;
    setMatch(ALONE);
  }, []);

  const waiting = match.status === 'waiting';
  useEffect(() => {
    if (!waiting || !focused) return undefined;
    const controller = new AbortController();
    let timer;
    let tries = 0;
    const check = async () => {
      try {
        const next = await getPhotoTimes(roomId, { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (next.status !== 'waiting') {
          setMatch(next.status === 'ready' ? next : { status: 'ask', minutes: [] });
          return;
        }
        setError('');
      } catch (e) {
        if (controller.signal.aborted) return;
        // 친구가 나갔거나 방이 없어졌으면 더 물어보지 않아요. 연결이 잠깐 끊긴 것은 다음에 다시 물어봐요.
        if (e.status >= 400 && e.status < 500) {
          setError(e.message);
          return;
        }
      }
      tries += 1;
      timer = setTimeout(check, tries < SLOW_AFTER ? POLL_MS : SLOW_POLL_MS);
    };
    timer = setTimeout(check, 1000);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [waiting, focused, roomId]);

  return { ...match, busy, error, agree, pickAlone };
}
