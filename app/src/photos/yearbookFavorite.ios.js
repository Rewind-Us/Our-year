import * as MediaLibrary from 'expo-media-library/legacy';

// 사진 목록과 시스템 선택창 모두 PhotoKit의 localIdentifier를 id로 넘겨요.
export async function readYearbookFavorite(photo) {
  try {
    const { Asset } = require('expo-media-library');
    const favorite = await new Asset('ph://' + photo.id).getFavorite();
    if (typeof favorite === 'boolean') return favorite;
  } catch {
    // 새 API가 없는 빌드에서는 기존 메타데이터를 확인해요.
  }
  const info = await MediaLibrary.getAssetInfoAsync(photo.id, { shouldDownloadFromNetwork: false });
  return info?.isFavorite;
}
