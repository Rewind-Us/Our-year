import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useEffect, useRef, useState } from 'react';
import { getRoom } from '../api/endpoints';
import { DEMO_MODE } from '../config';
import { getLinking } from './linkingMock';
import { loadLinking } from './linkingView';

const POLL_MS = 3000;

export function useLinking(roomId, { tickMs, poll = false } = {}) {
  const [room, setRoom] = useState(null);
  const [data, setData] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [loaded, setLoaded] = useState(false);
  const [message, setMessage] = useState('');
  const pending = useRef(null);

  const reload = useCallback(async () => {
    if (!roomId) return null;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const options = { signal: controller.signal };
    try {
      const result = DEMO_MODE
        ? { room: await getRoom(roomId, options).catch(() => null), data: await getLinking(roomId) }
        : await loadLinking(roomId, options);
      if (controller.signal.aborted) return null;
      setRoom(result.room);
      setData(result.data);
      setNow(Date.now());
      setMessage('');
      return result.data;
    } catch (error) {
      if (controller.signal.aborted) return null;
      setData(null);
      setMessage(error.message || '후보를 불러오지 못했어요.');
      return null;
    } finally {
      if (!controller.signal.aborted) setLoaded(true);
    }
  }, [roomId]);

  useFocusEffect(useCallback(() => {
    let active = true;
    let timer;
    const refresh = async () => {
      await reload();
      if (active && poll && !DEMO_MODE) timer = setTimeout(refresh, POLL_MS);
    };
    refresh();
    return () => {
      active = false;
      clearTimeout(timer);
      pending.current?.abort();
      if (!DEMO_MODE) setData(null);
    };
  }, [poll, reload]));

  useEffect(() => {
    if (!tickMs || !DEMO_MODE) return undefined;
    const timer = setInterval(() => setNow(Date.now()), tickMs);
    return () => clearInterval(timer);
  }, [tickMs]);

  const me = room?.members.find((member) => member.is_me);
  const friend = room?.members.find((member) => !member.is_me);
  return { room, data, setData, now, loaded: loaded || !roomId, message, reload, myName: me?.nickname || '나', friendName: friend?.nickname || '친구' };
}
