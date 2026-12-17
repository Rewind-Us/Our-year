import Constants, { ExecutionEnvironment } from 'expo-constants';
import { Directory, Paths } from 'expo-file-system';
import {
  EFFICIENT_DET_FILENAME,
  EFFICIENT_DET_REVISION,
  EFFICIENT_DET_SCORE_COUNT,
  EFFICIENT_DET_SHA256,
  EFFICIENT_DET_URL,
  PERSON_MIN_CONFIDENCE,
  efficientDetPixels,
  maxPersonConfidence,
} from './efficientDet';
import { readNimaRgb } from './nima';
import { cachedModelUri } from './yearbookModelCache';

async function createDetector() {
  const { loadTensorflowModel } = await import('react-native-fast-tflite');
  const directory = new Directory(Paths.cache, 'yearbook-person', EFFICIENT_DET_REVISION);
  directory.create({ idempotent: true, intermediates: true });
  const url = await cachedModelUri(directory, EFFICIENT_DET_URL, EFFICIENT_DET_FILENAME, EFFICIENT_DET_SHA256);
  const model = await loadTensorflowModel({ url }, []);
  let inference = Promise.resolve();
  return async (photo) => {
    const { data, width } = await readNimaRgb(photo);
    const input = efficientDetPixels(data, width);
    const result = inference.then(async () => {
      const outputs = await model.run([input.buffer]);
      const scores = outputs.find((output) => output.byteLength === EFFICIENT_DET_SCORE_COUNT * 4);
      if (!scores) throw new Error('Missing EfficientDet score tensor');
      return maxPersonConfidence(new Float32Array(scores)) >= PERSON_MIN_CONFIDENCE;
    });
    inference = result.catch(() => {});
    return result;
  };
}

let detector;

export async function loadPersonDetector() {
  if (Constants.executionEnvironment === ExecutionEnvironment.StoreClient) return null;
  detector ??= createDetector().catch(() => {
    detector = undefined;
    return null;
  });
  return detector;
}
