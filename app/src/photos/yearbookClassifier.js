// Model label order: normal, document, screen, price, monitor, accident, id.
export function excludeContent({ category, confidence }) {
  if (!Number.isInteger(category) || category < 0 || category > 6 ||
      !Number.isFinite(confidence) || confidence < 0 || confidence > 1) {
    throw new Error('Invalid yearbook classification');
  }
  return category !== 0 && (category !== 4 || confidence >= 0.49);
}

export function decodeContent(buffer) {
  const scores = new Float32Array(buffer);
  if (scores.length !== 7 || scores.some(x => !Number.isFinite(x) || x < 0 || x > 1) ||
      Math.abs(scores.reduce((sum, x) => sum + x, 0) - 1) > 0.001) {
    throw new Error('Invalid yearbook classifier output');
  }
  const confidence = Math.max(...scores);
  return { category: scores.indexOf(confidence), confidence };
}
