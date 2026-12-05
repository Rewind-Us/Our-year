import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useEffect, useState } from 'react';
import { getRoom } from '../api/endpoints';
import { getLinking } from './linkingMock';

// 방 정보(서버)와 잇기 예시 데이터(휴대폰)를 같이 불러와요.
// tickMs를 주면 그 간격으로 시간을 다시 계산해요. (분석 진행, 친구 응답처럼 시간이 지나며 바뀌는 화면)
export function useLinking(roomId, { tickMs } = {}) {
  const [room, setRoom] = useState(null);
  const [data, setData] = useState(null);
  const [now, setNow] = useState(Date.now());
  const [loaded, setLoaded] = useState(false);

  const reload = useCallback(async () => {
    if (!roomId) return null;
    const [r, d] = await Promise.all([getRoom(roomId).catch(() => null), getLinking(roomId)]);
    setRoom(r);
    setData(d);
    setNow(Date.now());
    setLoaded(true);
    return d;
  }, [roomId]);

  useFocusEffect(
    useCallback(() => {
      reload();
    }, [reload]),
  );

  useEffect(() => {
    if (!tickMs) return undefined;
    const timer = setInterval(() => setNow(Date.now()), tickMs);
    return () => clearInterval(timer);
  }, [tickMs]);

  const me = room?.members.find((m) => m.is_me);
  const friend = room?.members.find((m) => !m.is_me);
  return {
    room,
    data,
    setData,
    now,
    loaded: loaded || !roomId,
    reload,
    myName: me?.nickname || '나',
    friendName: friend?.nickname || '친구',
  };
}
