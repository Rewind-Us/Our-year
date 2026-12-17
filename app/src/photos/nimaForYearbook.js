import { loadNimaScorer } from './nima';

export function useYearbookScorer() {
  return { loadScorer: loadNimaScorer, modelView: null };
}
