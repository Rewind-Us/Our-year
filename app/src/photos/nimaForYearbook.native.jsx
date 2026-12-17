import Constants, { ExecutionEnvironment } from 'expo-constants';
import { DEMO_MODE } from '../config';
import { loadNimaScorer } from './nima';
import { loadPersonDetector } from './personDetector';
import { useYearbookDemoScorer } from './yearbookDemoScorer';

const USE_WEB_MODEL = DEMO_MODE && Constants.executionEnvironment === ExecutionEnvironment.StoreClient;

export function useYearbookScorer() {
  const demo = useYearbookDemoScorer();
  return USE_WEB_MODEL ? demo : { loadScorer: loadNimaScorer, loadPersonDetector, modelView: null };
}
