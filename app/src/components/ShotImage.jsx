import { Image } from 'expo-image';
import { useEffect, useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { API_URL, DEMO_MODE } from '../config';
import { CAN_READ_SCREENSHOTS } from '../photos/screenshots';
import { previewSources } from '../shots/shotPreview';

// 썸네일을 한꺼번에 많이 부르면 서버가 잠깐 바빠서(503) 실패할 수 있어요. 조금 기다렸다가 다시 불러요.
const RETRY_DELAYS_MS = [1500, 4000, 10000];

// 진짜 캡처 그림을 보여 줘요. 사진첩에 없으면 서버 그림을 써요.
// 예시 모드이거나 끝내 그림을 못 받으면 fallback을 보여 줘요.
// width는 서버에서 받을 크기(긴 변)예요. 원본(긴 변 2560px) 대신 줄여서 보내요(KAN-106).
export default function ShotImage({ shot, authorization, width, style, fallback = null }) {
  const [step, setStep] = useState(0); // 그림을 찾는 곳(사진첩, 서버) 순서
  const [attempt, setAttempt] = useState(0);
  const [waiting, setWaiting] = useState(false);
  const failed = attempt > RETRY_DELAYS_MS.length;
  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setTimeout(() => {
      setWaiting(false);
      setAttempt((n) => n + 1);
    }, RETRY_DELAYS_MS[attempt] ?? 0);
    return () => clearTimeout(timer);
  }, [waiting, attempt]);
  const sources = useMemo(() => (DEMO_MODE ? [] : previewSources(shot, {
    apiUrl: API_URL, authorization, library: CAN_READ_SCREENSHOTS, width,
  })), [shot, authorization, width]);
  const found = sources[step];
  const source = found && attempt ? { ...found, uri: `${found.uri}&try=${attempt}` } : found;
  const onError = () => {
    if (!found?.headers) setStep(step + 1); // 사진첩에 없는 캡처는 기다려도 없으니 바로 다음 곳을 봐요.
    else if (attempt < RETRY_DELAYS_MS.length) setWaiting(true);
    else setAttempt(RETRY_DELAYS_MS.length + 1);
  };
  if (!source || failed) return fallback;
  return (
    <View style={[styles.wrap, style]} accessible={false}>
      {waiting ? null : (
        <Image
          key={`${step}-${attempt}`}
          source={source}
          cachePolicy="memory"
          contentFit="cover"
          contentPosition="top"
          recyclingKey={`${shot.shot_id}-${step}-${attempt}`}
          onError={onError}
          style={styles.image}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { overflow: 'hidden', backgroundColor: '#EFEFF4' },
  image: { flex: 1 },
});
