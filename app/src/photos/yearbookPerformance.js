import { useEffect } from 'react';
import { AppState } from 'react-native';

export function useYearbookPerformance(module, active, pendingTiming) {
  useEffect(() => {
    const timing = pendingTiming.current;
    if (!active || !timing || !module?.readPerformance) return undefined;
    let live = true;
    const performance = timing.performance ??= { peakMb: -1, peakThermal: -1, backgroundVisits: 0, returns: 0 };
    let previous = AppState.currentState;
    const subscription = AppState.addEventListener('change', (state) => {
      if (state === 'background' && previous !== 'background') performance.backgroundVisits += 1;
      if (state === 'active' && previous !== 'active' && performance.backgroundVisits > performance.returns) performance.returns += 1;
      previous = state;
    });
    const sample = async () => {
      try {
        const reading = await module.readPerformance();
        if (!live || pendingTiming.current !== timing) return;
        performance.device = reading.device;
        performance.ios = reading.ios;
        performance.peakMb = Math.max(performance.peakMb, reading.residentMb);
        performance.peakThermal = Math.max(performance.peakThermal, reading.thermal);
        if (reading.battery >= 0) {
          performance.firstBattery ??= reading.battery;
          performance.lastBattery = reading.battery;
        }
      } catch {
        // 측정 센서를 읽지 못해도 사진 추천은 계속해요.
      }
    };
    module.setPerformanceMonitoring?.(true)?.catch(() => {});
    sample();
    const timer = setInterval(sample, 800);
    return () => {
      live = false;
      clearInterval(timer);
      subscription.remove();
      module.setPerformanceMonitoring?.(false)?.catch(() => {});
    };
  }, [active, module, pendingTiming]);
}

export const yearbookTimingSources = {
  automatic: '자동 측정 버튼부터',
  check: '파란 체크부터',
  results: '선택 결과 수신부터',
};

const thermalLabels = ['정상', '다소 따뜻함', '높음', '매우 높음'];
const sec = (ms) => `${(ms / 1000).toFixed(2)}초`;

export function yearbookPerformanceLine(entry) {
  const stats = entry.performance;
  const monthly = Object.values(entry.monthMs ?? {});
  const mean = monthly.length ? sec(monthly.reduce((total, duration) => total + duration, 0) / monthly.length) : '미측정';
  const battery = stats?.firstBattery >= 0 ? `${((stats.firstBattery - stats.lastBattery) * 100).toFixed(1)}%p` : '미측정';
  return `${stats?.device ?? '기기 미측정'} / iOS ${stats?.ios ?? '미측정'} / ${entry.selectedCount}장 (후보 ${entry.candidateCount}장)\n`
    + `${yearbookTimingSources[entry.source]}, 첫 사진 ${sec(entry.elapsedMs)}, 12개월 ${sec(entry.completeMs)}, 달별 평균 ${mean}\n`
    + `최대 메모리 ${stats?.peakMb >= 0 ? `${stats.peakMb.toFixed(1)}MiB` : '미측정'}, 발열 ${thermalLabels[stats?.peakThermal] ?? '미측정'}, 배터리 ${battery}\n`
    + `백그라운드 ${stats?.backgroundVisits ?? 0}회, 복귀 ${stats?.returns ?? 0}회, ${entry.fallback ? '촬영일 기준' : '모델 추천'}`;
}
