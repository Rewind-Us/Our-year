export const HIDDEN_SHOTS_ROUTE = 'HiddenShots';

export function categoryOfShot(catalog, categoryId) {
  const merged = catalog.retired.find((item) => item.category_id === categoryId)?.merged_into;
  return catalog.items.find((item) => item.category_id === (merged ?? categoryId))
    ?? catalog.items.find((item) => item.category_id === 'other');
}

export function shotStatusText(shot) {
  switch (shot.status) {
    case 'queued': return '분석 대기 중';
    case 'analyzing': return '분석 중';
    case 'failed': return '분석에 실패했어요.';
    default: return '';
  }
}

export const shotTitle = (shot) => shot.display_title ?? '제목 없는 캡처';
export const savedMonth = (shot) => new Date(shot.saved_at).getMonth() + 1;
