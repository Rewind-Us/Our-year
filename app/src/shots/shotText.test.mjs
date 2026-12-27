import test from 'node:test';
import assert from 'node:assert/strict';
import { LINES_MAX, LINE_MAX_LENGTH, shotTextBody, toShotText } from './shotText.js';

const line = (t, extra = {}) => ({ t, x: 0.12345678901234567, y: 0.2, w: 0.3, h: 0.02, c: 0.5, ...extra });
const read = (...lines) => ({ w: 1179, h: 2556, lines });

test('빈 줄은 빼고 순서, 좌표, 신뢰도는 그대로 보내요', () => {
  // 좌표를 반올림하거나 신뢰도를 빼면 서버가 학습 때와 다른 글자를 모델에 넣어요.
  assert.deepEqual(toShotText(read(line('별빛 빵집'), line('  '), line('소금빵', { y: 0.4 }))), read(
    line('별빛 빵집'),
    line('소금빵', { y: 0.4 }),
  ));
});

test('서버 한도에 맞춰 줄 수와 글자 수를 잘라요', () => {
  assert.equal(toShotText(read(...Array.from({ length: LINES_MAX + 5 }, () => line('가나')))).lines.length, LINES_MAX);
  const [cut] = toShotText(read(line('😀'.repeat(LINE_MAX_LENGTH + 5)))).lines;
  assert.equal(cut.t, '😀'.repeat(LINE_MAX_LENGTH)); // 이모지를 반으로 자르면 서버가 받지 않아요.
});

test('요청에는 이미지 없이 사진 ID, 찍은 시각, 동의, 글자만 담아요', () => {
  const ocr = read(line('별빛 빵집'));
  assert.deepEqual(shotTextBody({ id: 'A/L0/001', creationTime: Date.UTC(2026, 3, 12), uri: 'ph://A' }, ocr), {
    client_shot_id: 'A/L0/001',
    captured_at: '2026-04-12T00:00:00.000Z',
    consent: true,
    ocr,
  });
});
