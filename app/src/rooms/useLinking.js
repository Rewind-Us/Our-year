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

  // 다른 방으로 바뀌면 이전 방 내용을 비워요.
  useEffect(() => {
    setRoom(null);
    setData(null);
    setLoaded(false);
  }, [roomId]);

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
      // 잠깐 실패해도(503, 네트워크) 이미 보이던 앨범과 회고를 비우지 않아요. 처음부터 실패면 그대로 null이에요.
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
      // 다른 화면(앨범 옵션, 공유 시트 등)을 위에 띄워도 뒤 화면 내용은 그대로 둬요. 돌아오면 바로 새로 불러요.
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
