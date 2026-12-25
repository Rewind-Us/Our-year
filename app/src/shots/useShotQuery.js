import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useEffect, useRef, useState } from 'react';

const CHECK_MS = 5000;

// 화면에 들어올 때 한 번 불러와요. poll은 받은 내용으로 「몇 ms 뒤에 다시 받을지」를 정하는 함수예요(0이면 다시 받지 않아요).
// 처음부터 불러오지 못했거나 마지막 요청이 실패했으면 5초 뒤에 다시 해 봐요. poll이 false면 한 번만 불러와요.
export function useShotQuery(load, poll = false) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const pending = useRef(null);
  const focused = useRef(false);
  // 다시 받을지는 화면에서 바꾼 내용(다시 분석 등)까지 반영한 값으로 정해요.
  const latest = useRef({ data: null, error: null });
  useEffect(() => { latest.current = { data, error }; }, [data, error]);

  const reload = useCallback(async () => {
    if (!focused.current) return;
    pending.current?.abort();
    const request = new AbortController();
    pending.current = request;
    try {
      const result = await load({ signal: request.signal });
      if (!request.signal.aborted) {
        setData(result);
        setError(null);
      }
    } catch (err) {
      if (!request.signal.aborted) setError(err);
    } finally {
      if (pending.current === request) pending.current = null;
    }
  }, [load]);

  const applyUpdate = useCallback((update) => {
    pending.current?.abort();
    setData(update);
    setError(null);
  }, []);

  useFocusEffect(useCallback(() => {
    focused.current = true;
    let active = true;
    let timer;
    const waitMs = () => {
      const { data: shown, error: failed } = latest.current;
      return shown && !failed ? poll(shown) : CHECK_MS;
    };
    const tick = async () => {
      if (waitMs()) await reload();
      if (active) timer = setTimeout(tick, waitMs() || CHECK_MS);
    };
    reload().then(() => {
      if (active && poll) timer = setTimeout(tick, waitMs() || CHECK_MS);
    });
    return () => {
      active = false;
      focused.current = false;
      clearTimeout(timer);
      pending.current?.abort();
    };
  }, [poll, reload]));

  return { data, error, reload, applyUpdate };
}
