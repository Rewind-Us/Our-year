export const EFFICIENT_DET_REVISION = '2c3b3e2fc45b9fddf8ef8ad03a63ca874458add6';
export const EFFICIENT_DET_FILENAME = 'efficientdet_lite0_int8.tflite';
export const EFFICIENT_DET_SHA256 = '0720bf247bd76e6594ea28fa9c6f7c5242be774818997dbbeffc4da460c723bb';
export const EFFICIENT_DET_URL = `https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0/resolve/${EFFICIENT_DET_REVISION}/${EFFICIENT_DET_FILENAME}`;
export const EFFICIENT_DET_SIZE = 320;
export const PERSON_MIN_CONFIDENCE = 0.5;

const NUM_CLASSES = 90;
const NUM_BOXES = 19206;
const PERSON_INDEX = 0;
export const EFFICIENT_DET_SCORE_COUNT = NUM_BOXES * NUM_CLASSES;

const quantized = Uint8Array.from({ length: 256 }, (_, pixel) => {
  // 모델 메타데이터의 mean, std, scale, zero point를 적용해요.
  const value = Math.round((pixel / 127.5 - 1) * 128 + 127);
  return Math.max(0, Math.min(255, value));
});

export function efficientDetPixels(rgb, sourceSize, stride = 3) {
  if (rgb.length !== sourceSize * sourceSize * stride) throw new Error('Invalid EfficientDet preview size');
  const size = EFFICIENT_DET_SIZE;
  const positions = Array.from({ length: size }, (_, i) => Math.floor(i * sourceSize / size));
  const input = new Uint8Array(size * size * 3);
  let offset = 0;
  for (const y of positions) {
    for (const x of positions) {
      const index = (y * sourceSize + x) * stride;
      input[offset++] = quantized[rgb[index]];
      input[offset++] = quantized[rgb[index + 1]];
      input[offset++] = quantized[rgb[index + 2]];
    }
  }
  return input;
}

export function maxPersonConfidence(scores) {
  if (scores.length !== EFFICIENT_DET_SCORE_COUNT) throw new Error('Invalid EfficientDet score tensor');
  let best = 0;
  // 이 체크포인트의 라벨 맵에서 person은 첫 번째 클래스예요.
  for (let index = PERSON_INDEX; index < scores.length; index += NUM_CLASSES) {
    best = Math.max(best, scores[index]);
  }
  if (!Number.isFinite(best) || best > 1) throw new Error('Invalid EfficientDet person score');
  return best;
}
