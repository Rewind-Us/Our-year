import { toByteArray } from 'base64-js';
import Constants, { ExecutionEnvironment } from 'expo-constants';
import { CryptoDigestAlgorithm, digest } from 'expo-crypto';
import { Directory, File, Paths } from 'expo-file-system';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import * as MediaLibrary from 'expo-media-library/legacy';
import { decode } from 'jpeg-js';
import { meanNimaRating, YEARBOOK_TECHNICAL_MIN } from './yearbookPicking';
import { yearbookPhotos } from './yearbookPhotos';

// ml/picking/nima.py와 같은 체크포인트를 사용해요.
const REVISION = '5e27e756cf38d2e738ee0c7c5d6f1c43f2073038';
const MODEL_URL = `https://huggingface.co/litert-community/NIMA-LiteRT/resolve/${REVISION}`;
const WEIGHTS = [
  ['nima_technical_fp16.tflite', '34fe245d9b6ae14f48cc1b0e276b93d18b905083dafe24f502e862dd8b81f0fa'],
  ['nima_aesthetic_fp16.tflite', 'a5051a0fcced735682735e3e0fd58ee54c83ed664282a003f52235b3dbcb9320'],
];
const SIZE = 224;

async function hasExpectedHash(file, expected) {
  if (!file.exists) return false;
  const checksum = new Uint8Array(await digest(CryptoDigestAlgorithm.SHA256, await file.bytes()));
  return Array.from(checksum, (value) => value.toString(16).padStart(2, '0')).join('') === expected;
}

async function modelUri(directory, filename, expected) {
  const file = new File(directory, filename);
  if (await hasExpectedHash(file, expected)) return file.uri;
  // Android에서 다운로드가 중단되어도 검증된 파일 이름에는 부분 파일을 남기지 않아요.
  const partial = new File(directory, `${filename}.part`);
  try {
    await File.downloadFileAsync(`${MODEL_URL}/${filename}`, partial, { idempotent: true });
    if (!(await hasExpectedHash(partial, expected))) throw new Error('NIMA model checksum mismatch');
    if (file.exists) file.delete();
    partial.move(file);
    return file.uri;
  } finally {
    // File.move는 partial의 URI도 바꾸므로 원래 임시 경로를 다시 확인해요.
    const leftover = new File(directory, `${filename}.part`);
    if (leftover.exists) leftover.delete();
  }
}

export async function readNimaPreview(photo) {
  if (yearbookPhotos && photo.uri?.startsWith('ph://')) {
    const preview = await yearbookPhotos.readThumbnail(photo.id);
    if (!preview) throw new Error('Photo thumbnail is not available on this device');
    return preview;
  }

  let uri = photo.uri;
  if (!uri?.startsWith('ph://')) {
    const info = await MediaLibrary.getAssetInfoAsync(photo, { shouldDownloadFromNetwork: false });
    uri = info?.localUri ?? uri;
    if (!uri || !/^(file|content):\/\//.test(uri)) throw new Error('Photo is not available on this device');
  }

  // Expo Go의 ph:// 입력도 PhotoKit에 224px 축소본을 직접 요청해요.
  const context = ImageManipulator.manipulate(uri, { maxWidth: SIZE, maxHeight: SIZE });
  let image;
  try {
    image = await context.resize({ width: SIZE, height: SIZE }).renderAsync();
    const preview = await image.saveAsync({ base64: true, compress: 1, format: SaveFormat.JPEG });
    const file = new File(preview.uri);
    try {
      return preview.base64;
    } finally {
      if (file.exists) file.delete();
    }
  } finally {
    image?.release();
    context.release();
  }
}

async function photoTensor(photo) {
  const preview = await readNimaPreview(photo);
  const { data, width, height } = decode(toByteArray(preview), {
    useTArray: true, formatAsRGBA: false, maxResolutionInMP: 1, maxMemoryUsageInMB: 16,
  });
  if (width !== SIZE || height !== SIZE) throw new Error('Invalid NIMA image size');
  const pixels = new Float32Array(data.length);
  for (let i = 0; i < data.length; i += 1) pixels[i] = data[i] / 127.5 - 1;
  return pixels.buffer;
}

async function createScorer() {
  const { loadTensorflowModel } = await import('react-native-fast-tflite');
  const directory = new Directory(Paths.cache, 'yearbook-nima', REVISION);
  directory.create({ idempotent: true, intermediates: true });
  const models = [];
  for (const [filename, expected] of WEIGHTS) {
    const url = await modelUri(directory, filename, expected);
    models.push(await loadTensorflowModel({ url }, []));
  }
  const [technicalModel, aestheticModel] = models;
  let inference = Promise.resolve();
  return async (photo) => {
    const input = await photoTensor(photo);
    // 한 인터프리터를 여러 화면이 함께 쓸 때 텐서 갱신이 겹치지 않게 해요.
    const result = inference.then(async () => {
      const [quality] = await technicalModel.run([input]);
      const technical = meanNimaRating(quality);
      if (technical < YEARBOOK_TECHNICAL_MIN) return { technical };
      const [beauty] = await aestheticModel.run([input]);
      return { technical, aesthetic: meanNimaRating(beauty) };
    });
    inference = result.catch(() => {});
    return result;
  };
}

let scorer;

export async function loadNimaScorer() {
  if (Constants.executionEnvironment === ExecutionEnvironment.StoreClient) return null;
  scorer ??= createScorer().catch(() => {
    scorer = undefined;
    return null;
  });
  return scorer;
}
