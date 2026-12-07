import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useRef, useState } from 'react';

const POLL_MS = 5000;

export function useShotQuery(load, poll = true) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const pending = useRef(null);
  const focused = useRef(false);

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
    const refresh = async () => {
      await reload();
      if (active && poll) timer = setTimeout(refresh, POLL_MS);
    };
    refresh();
    return () => {
      active = false;
      focused.current = false;
      clearTimeout(timer);
      pending.current?.abort();
    };
  }, [poll, reload]));

  return { data, error, reload, applyUpdate };
}
