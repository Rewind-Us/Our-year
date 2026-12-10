export const YEARBOOK_TECHNICAL_MIN = 4;
export const YEARBOOK_RECOMMENDATION_COUNT = 3;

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
  return left.photo.id < right.photo.id ? -1 : left.photo.id === right.photo.id ? 0 : 1;
}

export async function pickYearbookPhoto(
  photos, score, isCancelled, onPhotoDone, { detectPerson, peopleOnly = false, rankLimit = 0 } = {},
) {
  const seen = new Set();
  const deferred = [];
  let best = null;
  const ranked = [];
  let evaluated = false;
  let hasPerson = false;

  async function consider(photo) {
    const ratings = await score(photo).catch(() => null);
    if (isCancelled() || !ratings) return;
    evaluated = true;
    if (ratings.technical < YEARBOOK_TECHNICAL_MIN) return;
    const candidate = { photo, aesthetic: ratings.aesthetic };
    if (!best || compareScores(candidate, best) < 0) best = candidate;
    if (rankLimit > 0) {
      ranked.push(candidate);
      ranked.sort(compareScores);
      if (ranked.length > rankLimit) ranked.pop();
    }
  }

  for (const photo of photos) {
    if (isCancelled()) return null;
    if (seen.has(photo.id)) continue;
    seen.add(photo.id);
    const isPerson = detectPerson ? await detectPerson(photo).catch(() => false) : false;
    if (isCancelled()) return null;
    if (detectPerson && !isPerson) {
      if (!peopleOnly) deferred.push(photo);
    } else {
      hasPerson ||= isPerson;
      await consider(photo);
    }
    if (isCancelled()) return null;
    onPhotoDone?.();
  }

  if (!best) {
    for (const photo of deferred) {
      if (isCancelled()) return null;
      await consider(photo);
    }
  }
  if (isCancelled()) return null;
  if (best) {
    return {
      status: 'recommended',
      photo: best.photo,
      ...(rankLimit > 0 ? { candidates: ranked.map(({ photo }) => photo) } : {}),
    };
  }
  if (detectPerson && peopleOnly && !hasPerson) return { status: 'no_people' };
  return { status: evaluated ? 'below_quality_threshold' : 'unavailable' };
}

export async function fillYearbookMonths({
  confirmedMonths, loadMonth, loadScorer, loadPersonDetector, pickFallback, onMonth, onPhotoDone, isCancelled, rankLimit = 0,
}) {
  let score;
  let detectPerson = null;
  for (let month = 1; month <= 12 && !isCancelled(); month += 1) {
    if (confirmedMonths.has(month)) continue;
    const photos = await loadMonth(month).catch(() => null);
    if (isCancelled()) return;
    if (!photos?.length) {
      onMonth(month, { status: photos ? 'no_photos' : 'unavailable' });
      continue;
    }
    if (score === undefined) {
      score = await loadScorer().catch(() => null);
      if (score && loadPersonDetector && !isCancelled()) {
        detectPerson = await loadPersonDetector().catch(() => null);
      }
    }
    if (isCancelled()) return;
    const result = score
      ? await pickYearbookPhoto(photos, score, isCancelled, onPhotoDone, { detectPerson, rankLimit })
      : { status: 'fallback', photo: pickFallback(photos) };
    if (!isCancelled()) onMonth(month, result);
  }
}
