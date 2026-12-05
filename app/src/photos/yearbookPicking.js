export const YEARBOOK_TECHNICAL_MIN = 4;

// NIMA는 1~10점에 해당하는 확률을 그대로 반환해요.
export function meanNimaRating(output) {
  const probabilities = new Float32Array(output);
  if (probabilities.length !== 10) throw new Error('NIMA output must have ten probabilities');
  let total = 0;
  let weighted = 0;
  for (const [index, probability] of probabilities.entries()) {
    if (!Number.isFinite(probability) || probability < 0) throw new Error('Invalid NIMA probability');
    total += probability;
    weighted += (index + 1) * probability;
  }
  if (Math.abs(total - 1) > 0.01) throw new Error('Invalid NIMA probability sum');
  return weighted / total;
}

function compareScores(left, right) {
  if (left.aesthetic !== right.aesthetic) return right.aesthetic - left.aesthetic;
  if (left.technical !== right.technical) return right.technical - left.technical;
  return left.photo.id < right.photo.id ? -1 : left.photo.id === right.photo.id ? 0 : 1;
}

export async function pickYearbookPhoto(photos, score, isCancelled, onPhotoDone) {
  const seen = new Set();
  let best = null;
  let evaluated = false;
  for (const photo of photos) {
    if (isCancelled()) return null;
    if (seen.has(photo.id)) continue;
    seen.add(photo.id);
    const ratings = await score(photo).catch(() => null);
    if (isCancelled()) return null;
    onPhotoDone?.();
    if (!ratings) continue;
    evaluated = true;
    if (ratings.technical < YEARBOOK_TECHNICAL_MIN) continue;
    const candidate = { photo, ...ratings };
    if (!best || compareScores(candidate, best) < 0) best = candidate;
  }
  if (best) return { status: 'recommended', photo: best.photo };
  return { status: evaluated ? 'below_quality_threshold' : 'unavailable' };
}

export async function fillYearbookMonths({
  confirmedMonths, loadMonth, loadScorer, pickFallback, onMonth, onPhotoDone, isCancelled,
}) {
  let score;
  for (let month = 1; month <= 12 && !isCancelled(); month += 1) {
    if (confirmedMonths.has(month)) continue;
    const photos = await loadMonth(month).catch(() => null);
    if (isCancelled()) return;
    if (!photos?.length) {
      onMonth(month, { status: photos ? 'no_photos' : 'unavailable' });
      continue;
    }
    if (score === undefined) score = await loadScorer().catch(() => null);
    if (isCancelled()) return;
    const result = score
      ? await pickYearbookPhoto(photos, score, isCancelled, onPhotoDone)
      : { status: 'fallback', photo: pickFallback(photos) };
    if (!isCancelled()) onMonth(month, result);
  }
}
