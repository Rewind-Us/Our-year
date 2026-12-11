// 이어북 자동 추천에서 화면 캡처는 대표사진 후보로 쓰지 않아요.
// (캡처는 '저장만 했던 올해'에서 따로 다뤄요. iOS 사진 보관함이 붙여 주는 screenshot 표시로 가려요.)
export function isScreenshot(asset) {
  const subtypes = asset?.mediaSubtypes;
  return Array.isArray(subtypes) ? subtypes.includes('screenshot') : subtypes === 'screenshot';
}

// [{ month, photos }] 에서 캡처를 빼요. 사진이 하나도 안 남은 달은 빼요.
export function withoutScreenshots(months) {
  return months
    .map(({ month, photos }) => ({ month, photos: photos.filter((photo) => !isScreenshot(photo)) }))
    .filter(({ photos }) => photos.length > 0);
}
