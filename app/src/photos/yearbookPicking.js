import { cameraPhotos, isNotCameraPhoto } from './screenshotFilter.js';
import { excludeContent } from './yearbookClassifier.js';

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

// 즐겨찾기 여부는 이 달의 대표사진을 고르는 동안에만 사용해요.
async function groupFavorites(photos, readFavorite, isCancelled) {
  const favorites = [];
  const others = [];
  const batchSize = 6;
  for (let i = 0; i < photos.length; i += batchSize) {
    if (isCancelled()) return null;
    const batch = photos.slice(i, i + batchSize);
    const flags = await Promise.all(batch.map(async (photo) => {
      try { return await readFavorite(photo); } catch { return null; }
    }));
    if (isCancelled()) return null;
    batch.forEach((photo, index) => {
      if (flags[index] === true) favorites.push(photo);
      else others.push(photo);
    });
  }
  return { favorites, others };
}

async function pickMonthlyCover(photos, score, isCancelled, onPhotoDone, options, readFavorite) {
  const pick = (group) => pickYearbookPhoto(group, score, isCancelled, onPhotoDone, options);
  if (!readFavorite) return pick(photos);
  const unique = [...new Map(photos.map(photo => [photo.id, photo])).values()];
  if (unique.length < 2) return pick(unique);
  const groups = await groupFavorites(unique, readFavorite, isCancelled);
  if (!groups || isCancelled()) return null;
  const { favorites, others } = groups;
  if (!favorites.length || !others.length) return pick(unique);

  const preferred = await pick(favorites);
  if (!preferred || isCancelled()) return null;
  if (preferred.photo && !preferred.classifierUnavailable) return preferred;

  // 분류 실패로 확인하지 못한 하트보다 분류를 통과한 일반 사진을 먼저 써요.
  const regular = await pick(others);
  if (!regular || isCancelled()) return null;
  if (regular.photo && !regular.classifierUnavailable) return regular;
  if (preferred.photo) return preferred;
  if (regular.photo || regular.status === 'all_filtered') return regular;
  return preferred.status === 'unavailable' ? regular : preferred;
}

export async function pickYearbookPhoto(
  photos, score, isCancelled, onPhotoDone, { classify, rankLimit = 0 } = {},
) {
  const seen = new Set();
  const ranked = [];
  let evaluated = false;
  for (const photo of photos) {
    if (isCancelled()) return null;
    if (seen.has(photo.id)) continue;
    seen.add(photo.id);
    if (!isNotCameraPhoto(photo)) {
      const ratings = await score(photo).catch(() => null);
      if (isCancelled()) return null;
      if (Number.isFinite(ratings?.technical)) {
        evaluated = true;
        if (ratings.technical >= YEARBOOK_TECHNICAL_MIN && Number.isFinite(ratings.aesthetic)) {
          ranked.push({ photo, aesthetic: ratings.aesthetic });
        }
      }
    }
    onPhotoDone?.();
  }
  if (isCancelled()) return null;
  if (!ranked.length) return { status: evaluated ? 'below_quality_threshold' : 'unavailable' };

  ranked.sort(compareScores);
  const candidates = [];
  const unchecked = [];
  for (const { photo } of ranked) {
    if (isCancelled()) return null;
    if (classify) {
      try {
        const prediction = await classify(photo);
        if (isCancelled()) return null;
        if (excludeContent(prediction)) continue;
      } catch {
        if (isCancelled()) return null;
        unchecked.push(photo);
        continue;
      }
    }
    candidates.push(photo);
    if (candidates.length >= Math.max(1, rankLimit)) break;
  }
  // 분류를 통과한 사진이 없고 분류에 실패한 사진만 남으면, 달을 비우지 않고 NIMA 순위로 골라요.
  const usable = candidates.length ? candidates : unchecked.slice(0, Math.max(1, rankLimit));
  if (!usable.length) return { status: 'all_filtered' };
  return {
    status: 'recommended', photo: usable[0],
    ...(rankLimit > 0 ? { candidates: usable } : {}),
    ...(candidates.length ? {} : { classifierUnavailable: true }),
  };
}

export async function fillYearbookMonths({
  confirmedMonths, loadMonth, loadScorer, loadClassifier, pickFallback, onMonth, onPhotoDone, isCancelled, rankLimit = 0,
  readFavorite,
}) {
  let score;
  let classify = null;
  for (let month = 1; month <= 12 && !isCancelled(); month += 1) {
    if (confirmedMonths.has(month)) continue;
    const assets = await loadMonth(month).catch(() => null);
    const photos = assets && cameraPhotos(assets);
    if (isCancelled()) return;
    if (!photos?.length) {
      onMonth(month, { status: photos ? 'no_photos' : 'unavailable' });
      continue;
    }
    if (score === undefined) {
      score = await loadScorer().catch(() => null);
      if (score && loadClassifier && !isCancelled()) {
        classify = await loadClassifier().catch(() => null);
      }
    }
    if (isCancelled()) return;
    const result = score
      ? await pickMonthlyCover(photos, score, isCancelled, onPhotoDone, { classify, rankLimit }, readFavorite)
      : { status: 'fallback', photo: pickFallback(photos) };
    if (isCancelled()) return;
    if (score && loadClassifier && !classify && result.photo) result.classifierUnavailable = true;
    onMonth(month, result);
  }
}
