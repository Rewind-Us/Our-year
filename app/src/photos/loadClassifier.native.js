import Constants, { ExecutionEnvironment } from 'expo-constants';
import { readNimaRgb } from './nima';
import { decodeContent } from './yearbookClassifier';

async function createClassifier() {
  const { loadTensorflowModel } = await import('react-native-fast-tflite');
  const model = await loadTensorflowModel(require('../../assets/yearbook/yearbook49.tflite'), []);
  let pending = Promise.resolve();
  return async photo => {
    const { data } = await readNimaRgb(photo);
    if (data.length !== 224 * 224 * 3) throw new Error('Invalid yearbook preview');
    // The model includes RGB normalization and softmax.
    const input = Float32Array.from(data);
    const result = pending.then(async () => {
      const [output] = await model.run([input.buffer]);
      return decodeContent(output);
    });
    pending = result.catch(() => {});
    return result;
  };
}

let classifier;
export async function loadClassifier() {
  if (Constants.executionEnvironment === ExecutionEnvironment.StoreClient) return null;
  classifier ??= createClassifier().catch(() => {
    classifier = undefined;
    return null;
  });
  return classifier;
}
