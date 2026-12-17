// 이어북 자동 추천에서 화면 캡처는 대표사진 후보로 쓰지 않아요.
// (캡처는 '저장만 했던 올해'에서 따로 다뤄요. iOS 사진 보관함이 붙여 주는 screenshot 표시로 가려요.)
export function isScreenshot(asset) {
  const subtypes = asset?.mediaSubtypes;
  return Array.isArray(subtypes) ? subtypes.includes('screenshot') : subtypes === 'screenshot';
}

// 카메라는 PNG, GIF, WebP를 만들지 않아요. 이런 파일은 웹이나 메신저에서 저장한 그림이라 이어북 추천에서 빼요(KAN-122).
const SAVED_IMAGE_EXTENSIONS = new Set(['png', 'gif', 'webp']);

export function isSavedImage(asset) {
  const extension = asset?.filename?.split('.').pop()?.toLowerCase();
  return Boolean(extension && SAVED_IMAGE_EXTENSIONS.has(extension));
}

// 이어북 자동 추천에 쓰지 않는 사진: 화면 캡처, 저장한 그림.
export function isNotCameraPhoto(asset) {
  return isScreenshot(asset) || isSavedImage(asset);
}

export function cameraPhotos(photos) {
  return (photos ?? []).filter((photo) => !isNotCameraPhoto(photo));
}

// [{ month, photos }] 에서 캡처와 저장한 그림을 빼요. 사진이 하나도 안 남은 달은 빼요.
export function withoutScreenshots(months) {
  return months
    .map(({ month, photos }) => ({ month, photos: cameraPhotos(photos) }))
    .filter(({ photos }) => photos.length > 0);
}
