import { useMemo, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { captureRef, releaseCapture } from 'react-native-view-shot';
import PhotoBox from '../components/PhotoBox';
import { color } from '../theme';
import { sceneSources, VIDEO_SIZE, videoScenes } from './videoScenes';
import { yearbookVideo } from './yearbookVideo';

// 이어북 영상 만들기(KAN-88).
// 장면을 화면 밖에 270×480으로 그려 1080×1920 이미지로 찍고, 네이티브 인코더(modules/yearbook-video)로 MP4를 만들어요.
// 사진은 휴대폰 안에서만 써요. 서버로 보내지 않아요.
//
//   const video = useYearbookVideo({ pages, year, title });
//   {video.element}                       화면 어딘가에 넣어 둬요(만드는 동안만 그려져요)
//   const uri = await video.make();        file:// MP4. 한 번 만들면 다시 쓰고요.
//   video.rendering, video.progress        만드는 중인지, 얼마나 됐는지(0~1)

const SCENE = { width: 270, height: 480 };
const LOAD_TIMEOUT_MS = 15000;

const sourceKey = (source) => (typeof source === 'string' ? source : source?.uri);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitUntil(ready, timeoutMs) {
  const start = Date.now();
  while (!ready() && Date.now() - start < timeoutMs) await sleep(100);
}

export function useYearbookVideo({ pages, year, title }) {
  const scenes = useMemo(() => videoScenes(pages, { year, title }), [pages, year, title]);
  const [rendering, setRendering] = useState(false);
  // 0~1. 장면을 찍을 때마다 오르고, 마지막 묶는 단계는 진행을 알 수 없어서 끝날 때 1이 돼요.
  const [progress, setProgress] = useState(0);
  const refs = useRef({});
  const loaded = useRef({});
  const made = useRef(null);
  const available = Boolean(yearbookVideo) && scenes.length > 0;

  const make = async () => {
    if (made.current) return made.current;
    if (!available) throw new Error('video_unavailable');
    loaded.current = {};
    setProgress(0);
    setRendering(true);
    const frames = [];
    try {
      // 장면이 그려지고 사진이 모두 불러와질 때까지 기다려요. 사진 하나가 안 열려도 회색 칸으로 이어서 만들어요.
      await waitUntil(
        () => scenes.every((scene) => refs.current[scene.key] && sceneSources(scene).every((s) => loaded.current[sourceKey(s)])),
        LOAD_TIMEOUT_MS,
      );
      await sleep(100);
      for (const scene of scenes) {
        frames.push(await captureRef(refs.current[scene.key], { format: 'jpg', quality: 0.92, ...VIDEO_SIZE }));
        setProgress(frames.length / (scenes.length + 1));
      }
      const uri = await yearbookVideo.makeVideo({
        frames,
        seconds: scenes.map((scene) => scene.seconds),
        ...VIDEO_SIZE,
        fps: 30,
      });
      made.current = uri;
      setProgress(1);
      return uri;
    } finally {
      frames.forEach((frame) => releaseCapture(frame));
      setRendering(false);
    }
  };

  const markLoaded = (source) => { loaded.current[sourceKey(source)] = true; };

  const element = rendering ? (
    <View style={styles.offscreen} pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {scenes.map((scene) => (
        <View key={scene.key} ref={(node) => { refs.current[scene.key] = node; }} collapsable={false} style={styles.scene}>
          <Scene scene={scene} onLoad={markLoaded} />
        </View>
      ))}
    </View>
  ) : null;

  return { available, make, element, rendering, progress };
}

function Scene({ scene, onLoad }) {
  if (scene.kind === 'cover') {
    return (
      <View style={styles.center}>
        <Text style={styles.eyebrow}>{scene.year} 이어북</Text>
        <Text style={styles.title}>{scene.title}</Text>
      </View>
    );
  }
  if (scene.kind === 'end') {
    return (
      <View style={styles.center}>
        <Text style={styles.title}>올해 우리는</Text>
        <Text style={styles.caption}>친구와 같이 보낸 {scene.year}년을 이어 보세요</Text>
      </View>
    );
  }
  const photos = sceneSources(scene);
  return (
    <View style={styles.page}>
      <Text style={styles.month}>{scene.month}월</Text>
      <View style={styles.photos}>
        {photos.map((source) => (
          <PhotoBox key={sourceKey(source)} uri={source} radius={10} style={styles.photo}
            onLoad={() => onLoad(source)} onError={() => onLoad(source)} />
        ))}
      </View>
      <Text style={styles.brand}>{scene.year}  rewind us</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  offscreen: { position: 'absolute', left: -10000, top: 0 },
  scene: { ...SCENE, backgroundColor: '#FFFFFF', overflow: 'hidden' },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 24, gap: 8 },
  eyebrow: { fontSize: 13, color: color.muted },
  title: { fontSize: 24, fontWeight: '900', color: color.text, textAlign: 'center' },
  caption: { fontSize: 12, color: color.muted, textAlign: 'center' },
  page: { flex: 1, paddingHorizontal: 16, paddingTop: 28, paddingBottom: 18, gap: 10 },
  month: { fontSize: 22, fontWeight: '900', color: color.text },
  photos: { flex: 1, gap: 8 },
  photo: { flex: 1 },
  brand: { fontSize: 9, color: color.muted, textAlign: 'right' },
});
