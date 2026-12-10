import { File } from 'expo-file-system';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import * as MediaLibrary from 'expo-media-library/legacy';
import { uploadPhoto } from '../api/linking';
import { formFile } from './formFile';

const MAX_EDGE = 1280;

export async function uploadLibraryPhoto(roomId, asset) {
  const info = await MediaLibrary.getAssetInfoAsync(asset, { shouldDownloadFromNetwork: true });
  const uri = info.localUri ?? asset.uri;
  if (!uri) throw new Error('사진 파일을 불러오지 못했어요.');

  const context = ImageManipulator.manipulate(uri, { maxWidth: MAX_EDGE, maxHeight: MAX_EDGE });
  let source;
  let resized;
  let file;
  try {
    source = await context.renderAsync();
    let image = source;
    if (Math.max(source.width, source.height) > MAX_EDGE) {
      context.resize(source.width >= source.height ? { width: MAX_EDGE } : { height: MAX_EDGE });
      resized = await context.renderAsync();
      image = resized;
    }
    const preview = await image.saveAsync({ format: SaveFormat.JPEG, compress: 0.85 });
    file = new File(preview.uri);
    const form = new FormData();
    form.append('client_photo_id', asset.id);
    form.append('file', formFile(file, 'photo.jpg', 'image/jpeg'));
    if (Number.isFinite(asset.creationTime)) form.append('captured_at', new Date(asset.creationTime).toISOString());
    return await uploadPhoto(roomId, form);
  } finally {
    try {
      if (file?.exists) file.delete();
    } catch {
      // 임시 파일 정리 실패가 업로드 결과를 바꾸지 않아요.
    }
    resized?.release();
    source?.release();
    context.release();
  }
}
