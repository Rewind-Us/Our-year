// 보관함에서 읽을 수 있는 사진의 식별자, URI, 촬영일만 이어북으로 넘겨요.
export function selectedGalleryPhotos(photos, selectedIds) {
  const selected = [];
  for (const { id, uri, creationTime } of photos) {
    if (selectedIds.has(id)) selected.push({ id, uri, creationTime });
  }
  return { photos: selected, selectedCount: selected.length };
}
