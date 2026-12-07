import { useCallback, useEffect, useRef } from 'react';
import { StyleSheet } from 'react-native';
import { WebView } from 'react-native-webview';
import { PERSON_MIN_CONFIDENCE } from './efficientDet';
import { readNimaPreview } from './nima';
import { YEARBOOK_TECHNICAL_MIN } from './yearbookPicking';

const DEMO_URL = 'https://our-year-photo-picking.kwonyc5820.chatgpt.site/expo-go/engine-v3';
const TIMEOUT = 45000;

export function useYearbookDemoScorer() {
  const view = useRef(null);
  const pageReady = useRef(false);
  const waitingForPage = useRef(null);
  const requests = useRef(new Map());
  const nextId = useRef(0);
  const modelReady = useRef(new Map());

  const waitForPage = useCallback(() => {
    if (pageReady.current) return Promise.resolve();
    if (waitingForPage.current) return waitingForPage.current.promise;
    let finish;
    const promise = new Promise((resolve, reject) => {
      const timer = setTimeout(() => finish(false), TIMEOUT);
      finish = (ready) => {
        clearTimeout(timer);
        waitingForPage.current = null;
        if (ready) resolve();
        else reject(new Error('이어북 모델 실행 페이지를 열 수 없어요.'));
      };
    });
    waitingForPage.current = { promise, finish };
    return promise;
  }, []);

  const run = useCallback((kind, preview) => new Promise((resolve, reject) => {
    if (!view.current) {
      reject(new Error('이어북 모델 실행 페이지가 준비되지 않았어요.'));
      return;
    }
    const id = nextId.current++;
    const timer = setTimeout(() => {
      requests.current.delete(id);
      reject(new Error('이어북 모델 응답이 지연됐어요.'));
    }, TIMEOUT);
    requests.current.set(id, (result) => {
      clearTimeout(timer);
      requests.current.delete(id);
      if (result.error) reject(new Error(result.error === 'model' ? '모델 파일을 읽지 못했어요.' : '사진 분석에 실패했어요.'));
      else resolve(result);
    });
    // 사진 미리보기는 이 기기의 WebView에만 전달해요.
    view.current.injectJavaScript(
      `runYearbookDemoModel(${id}, ${JSON.stringify(kind)}, ${JSON.stringify(preview)}, ${YEARBOOK_TECHNICAL_MIN}); true;`,
    );
  }), []);

  const prepare = useCallback((kind) => {
    const pending = modelReady.current.get(kind);
    if (pending) return pending;
    const next = waitForPage().then(() => run(kind, null)).catch((error) => {
      if (modelReady.current.get(kind) === next) modelReady.current.delete(kind);
      throw error;
    });
    modelReady.current.set(kind, next);
    return next;
  }, [run, waitForPage]);

  const resetPage = useCallback(() => {
    pageReady.current = false;
    modelReady.current.clear();
    waitingForPage.current?.finish(false);
    for (const finish of requests.current.values()) finish({ error: true });
  }, []);

  const analyze = useCallback(async (kind, photo) => {
    const session = prepare(kind);
    await session;
    const preview = await readNimaPreview(photo);
    return run(kind, preview).catch(async (error) => {
      if (modelReady.current.get(kind) === session || !view.current) throw error;
      await prepare(kind);
      return run(kind, preview);
    });
  }, [prepare, run]);

  const loadScorer = useCallback(async () => {
    try {
      await prepare('nima').catch(() => prepare('nima'));
      return async (photo) => {
        const { technical, aesthetic } = await analyze('nima', photo);
        if (!Number.isFinite(technical) || (technical >= YEARBOOK_TECHNICAL_MIN && !Number.isFinite(aesthetic))) {
          throw new Error('NIMA 점수가 유효하지 않아요.');
        }
        return { technical, aesthetic };
      };
    } catch {
      return null;
    }
  }, [analyze, prepare]);

  const loadPersonDetector = useCallback(async () => {
    try {
      await prepare('person');
      return async (photo) => {
        const { confidence } = await analyze('person', photo);
        if (!Number.isFinite(confidence) || confidence < 0 || confidence > 1) throw new Error('인물 점수가 유효하지 않아요.');
        return confidence >= PERSON_MIN_CONFIDENCE;
      };
    } catch {
      return null;
    }
  }, [analyze, prepare]);

  useEffect(() => resetPage, [resetPage]);

  return {
    loadScorer,
    loadPersonDetector,
    modelView: (
      <WebView
        ref={view}
        source={{ uri: DEMO_URL }}
        containerStyle={styles.engine}
        pointerEvents="none"
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
        onShouldStartLoadWithRequest={({ url }) => url === DEMO_URL}
        onError={resetPage}
        onContentProcessDidTerminate={() => {
          resetPage();
          view.current?.reload();
        }}
        onLoadEnd={() => view.current?.injectJavaScript('globalThis.announceYearbookEngine?.(); true;')}
        onMessage={({ nativeEvent }) => {
          if (nativeEvent.url !== DEMO_URL) return;
          try {
            const message = JSON.parse(nativeEvent.data);
            if (message.loaded) {
              pageReady.current = true;
              waitingForPage.current?.finish(true);
            } else {
              requests.current.get(message.id)?.(message);
            }
          } catch {
            // 모델 메시지가 아니면 무시해요.
          }
        }}
      />
    ),
  };
}

const styles = StyleSheet.create({
  engine: { position: 'absolute', width: 1, height: 1, opacity: 0 },
});
