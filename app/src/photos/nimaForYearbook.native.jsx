import Constants, { ExecutionEnvironment } from 'expo-constants';
import { useCallback, useEffect, useRef } from 'react';
import { StyleSheet } from 'react-native';
import { WebView } from 'react-native-webview';
import { DEMO_MODE } from '../config';
import { loadNimaScorer, readNimaPreview } from './nima';
import { YEARBOOK_TECHNICAL_MIN } from './yearbookPicking';

const DEMO_URL = 'https://our-year-photo-picking.kwonyc5820.chatgpt.site/';
const USE_WEB_MODEL = DEMO_MODE && Constants.executionEnvironment === ExecutionEnvironment.StoreClient;
const TIMEOUT = 45000;

// Expo Go에는 네이티브 TFLite 모듈이 없어 예시 모드에서만 기기 내 WebAssembly로 실행해요.
const BOOT_ENGINE = `
  globalThis.runYearbookDemoModel = async (id, preview, minimum) => {
    const post = (data) => globalThis.ReactNativeWebView.postMessage(JSON.stringify({ id, ...data }));
    try {
      globalThis.yearbookDemoModel ??= import('/nima.js?v=2').then(async (api) => {
        return { api, models: await api.getModels() };
      });
      const { api, models } = await globalThis.yearbookDemoModel;
      if (!preview) {
        post({ ready: true });
        return;
      }
      const bytes = Uint8Array.from(atob(preview), (value) => value.charCodeAt(0));
      const result = await api.scorePhoto(models, new Blob([bytes], { type: 'image/jpeg' }), minimum);
      URL.revokeObjectURL(result.image);
      post({ technical: result.quality, aesthetic: result.aesthetic });
    } catch {
      post({ error: true });
    }
  };
  globalThis.ReactNativeWebView.postMessage(JSON.stringify({ loaded: true }));
  true;
`;

export function useYearbookScorer() {
  const view = useRef(null);
  const pageReady = useRef(false);
  const waitingForPage = useRef(null);
  const requests = useRef(new Map());
  const nextId = useRef(0);
  const modelReady = useRef(null);

  const waitForPage = useCallback(() => {
    if (pageReady.current) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        waitingForPage.current = null;
        reject(new Error('NIMA demo page timed out'));
      }, TIMEOUT);
      waitingForPage.current = (ready) => {
        clearTimeout(timer);
        waitingForPage.current = null;
        if (ready) resolve();
        else reject(new Error('NIMA demo page is unavailable'));
      };
    });
  }, []);

  const run = useCallback((preview) => new Promise((resolve, reject) => {
    if (!view.current) {
      reject(new Error('NIMA demo view is unavailable'));
      return;
    }
    const id = nextId.current++;
    const timer = setTimeout(() => {
      requests.current.delete(id);
      reject(new Error('NIMA demo model timed out'));
    }, TIMEOUT);
    requests.current.set(id, (result) => {
      clearTimeout(timer);
      requests.current.delete(id);
      if (result.error) reject(new Error('NIMA demo inference failed'));
      else resolve(result);
    });
    // 사진 미리보기는 이 기기의 WebView에만 전달해요. 웹 요청에는 포함하지 않아요.
    view.current.injectJavaScript(
      `runYearbookDemoModel(${id}, ${JSON.stringify(preview)}, ${YEARBOOK_TECHNICAL_MIN}); true;`,
    );
  }), []);

  const loadScorer = useCallback(async () => {
    if (!USE_WEB_MODEL) return loadNimaScorer();
    modelReady.current ??= waitForPage().then(() => run(null)).catch((error) => {
      modelReady.current = null;
      throw error;
    });
    try {
      await modelReady.current;
      return async (photo) => {
        const { technical, aesthetic } = await run(await readNimaPreview(photo));
        if (!Number.isFinite(technical) || (technical >= YEARBOOK_TECHNICAL_MIN && !Number.isFinite(aesthetic))) {
          throw new Error('Invalid NIMA demo result');
        }
        return { technical, aesthetic };
      };
    } catch {
      return null;
    }
  }, [run, waitForPage]);

  useEffect(() => () => {
    waitingForPage.current?.(false);
    for (const finish of requests.current.values()) finish({ error: true });
  }, []);

  return {
    loadScorer,
    modelView: USE_WEB_MODEL ? (
      <WebView
        ref={view}
        source={{ uri: DEMO_URL }}
        containerStyle={styles.engine}
        pointerEvents="none"
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
        onShouldStartLoadWithRequest={({ url }) => url === DEMO_URL}
        onError={() => waitingForPage.current?.(false)}
        injectedJavaScript={BOOT_ENGINE}
        onMessage={({ nativeEvent }) => {
          if (nativeEvent.url !== DEMO_URL) return;
          try {
            const message = JSON.parse(nativeEvent.data);
            if (message.loaded) {
              pageReady.current = true;
              waitingForPage.current?.(true);
            } else {
              requests.current.get(message.id)?.(message);
            }
          } catch {
            // 모델 메시지가 아니면 무시해요.
          }
        }}
      />
    ) : null,
  };
}

const styles = StyleSheet.create({
  engine: { position: 'absolute', width: 1, height: 1, opacity: 0 },
});
