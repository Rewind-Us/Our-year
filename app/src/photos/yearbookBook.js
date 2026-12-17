export const YEARBOOK_MONTHS = Array.from({ length: 12 }, (_, index) => index + 1);

export const blankYearbook = () => ({ months: {}, dismissed: {}, updatedAt: 0 });

export function albumPage(photo, source = 'auto', candidates = []) {
  return {
    source, assetId: photo.id, date: photo.creationTime,
    candidates: candidates.map((candidate) => candidate.id),
  };
}

export function approvedYearbookLinks(items, year, myPhoto, friendPhoto) {
  const byId = {};
  const byMonth = {};
  for (const item of items) {
    const own = myPhoto(item);
    const date = own.captured_at ? new Date(own.captured_at) : null;
    if (!item.candidate_id || !own.preview_url || date?.getFullYear() !== year) continue;
    const month = date.getMonth() + 1;
    const pair = {
      id: item.candidate_id, month, date: date.getTime(),
      own: own.preview_url, friend: friendPhoto(item)?.preview_url ?? null,
      score: item.match?.score ?? item.score,
      sameScene: item.match?.kind === 'same_scene',
      gap: Number.isFinite(item.match?.time_gap_minutes) ? item.match.time_gap_minutes : Infinity,
    };
    byId[pair.id] = pair;
    const lead = byMonth[month];
    if (!lead || ranksBefore(pair, lead)) byMonth[month] = pair;
  }
  return { byId, byMonth };
}

function ranksBefore(pair, lead) {
  const score = Number.isFinite(pair.score) ? pair.score : -Infinity;
  const leadScore = Number.isFinite(lead.score) ? lead.score : -Infinity;
  if (score !== leadScore) return score > leadScore;
  if (pair.sameScene !== lead.sameScene) return pair.sameScene;
  if (pair.gap !== lead.gap) return pair.gap < lead.gap;
  return pair.id < lead.id;
}

export function reconcileYearbook(book, photosById, links, { fullAccess, linksKnown }) {
  const months = { ...book.months };
  for (const month of YEARBOOK_MONTHS) {
    const entry = months[month];
    if (!entry) continue;
    if (entry.source === 'linked') {
      const previous = entry.previous && (!fullAccess || photosById.has(entry.previous.assetId)) ? entry.previous : null;
      if (linksKnown && !links.byId[entry.momentId]) {
        if (previous) months[month] = previous;
        else delete months[month];
      } else if (previous !== entry.previous) {
        months[month] = { ...entry, previous };
      }
    } else if (fullAccess && !photosById.has(entry.assetId)) {
      delete months[month];
    }
  }
  return { ...book, months };
}

export function yearbookProposals(book, links) {
  return YEARBOOK_MONTHS.flatMap((month) => {
    const pair = links.byMonth[month];
    const current = book.months[month];
    if (!pair || current?.source === 'linked' || book.dismissed[month] === pair.id) return [];
    return [pair];
  });
}

export function applyYearbookProposals(book, proposals, chosen) {
  const months = { ...book.months };
  const dismissed = { ...book.dismissed };
  for (const pair of proposals) {
    const current = months[pair.month];
    if (current?.source === 'linked') continue;
    if (chosen.has(pair.month)) {
      months[pair.month] = { source: 'linked', momentId: pair.id, previous: current ?? null };
    }
    dismissed[pair.month] = pair.id;
  }
  return { ...book, months, dismissed };
}

export function undoYearbookLink(book, month) {
  const entry = book.months[month];
  if (entry?.source !== 'linked') return book;
  const months = { ...book.months };
  if (entry.previous) months[month] = entry.previous;
  else delete months[month];
  return { ...book, months, dismissed: { ...book.dismissed, [month]: entry.momentId } };
}

export function resolveYearbookPage(month, entry, links, photosById) {
  const linked = entry?.source === 'linked' ? links.byId[entry.momentId] : null;
  if (linked) return { month, source: 'linked', date: linked.date, uri: linked.own, friendUri: linked.friend };
  const own = entry?.source === 'linked' ? entry.previous : entry;
  if (!own) return { month };
  const photo = photosById?.get(own.assetId);
  if (photosById && !photo) return { month };
  return { month, source: own.source, date: own.date, assetId: own.assetId, uri: photo?.uri };
}

export function mergeYearbookRecommendations(current, baseline, recommendations, replaceAuto) {
  const months = { ...current.months };
  for (const [month, page] of Object.entries(recommendations)) {
    const existing = months[month];
    if (!existing || (replaceAuto && existing.source === 'auto' && existing.assetId === baseline.months[month]?.assetId)) {
      months[month] = page;
    }
  }
  return { ...current, months };
}
