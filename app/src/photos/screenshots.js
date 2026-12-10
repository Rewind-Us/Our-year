import { File } from 'expo-file-system';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import * as MediaLibrary from 'expo-media-library/legacy';
import { Platform } from 'react-native';
import { uploadShot } from '../api/shots';
import { formFile } from './formFile';

export const CAN_READ_SCREENSHOTS = Platform.OS === 'ios';
const SHOT_MAX_EDGE = 2560;
const MAX_BYTES = 5 * 1024 * 1024;
const FILE_TYPES = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', heic: 'image/heic' };

function filtersFor(year) {
  return {
    mediaType: MediaLibrary.MediaType.photo,
    mediaSubtypes: ['screenshot'],
    sortBy: [[MediaLibrary.SortBy.creationTime, false]],
    createdAfter: new Date(year, 0, 1).getTime() - 1,
    createdBefore: new Date(year + 1, 0, 1).getTime(),
  };
}

export async function countScreenshots(year) {
  if (!CAN_READ_SCREENSHOTS) return null;
  try {
    const { granted } = await MediaLibrary.getPermissionsAsync();
    if (!granted) return null;
    const page = await MediaLibrary.getAssetsAsync({ ...filtersFor(year), first: 1 });
    return page.totalCount;
  } catch {
    return null;
  }
}

export async function requestScreenshotPermission() {
  if (!CAN_READ_SCREENSHOTS) return false;
  const permission = await MediaLibrary.requestPermissionsAsync(false, ['photo']);
  return permission.granted;
}

export async function* readScreenshots(year, signal) {
  const filters = filtersFor(year);
  let after;
  while (!signal.aborted) {
    const page = await MediaLibrary.getAssetsAsync({ ...filters, first: 100, after });
    for (const asset of page.assets) {
      if (signal.aborted) return;
      if (asset.creationTime > filters.createdAfter && asset.creationTime < filters.createdBefore) yield asset;
    }
    if (!page.hasNextPage || !page.endCursor || page.endCursor === after) return;
    after = page.endCursor;
  }
}

function send(asset, file, type, name, signal) {
  const form = new FormData();
  form.append('client_shot_id', asset.id);
  form.append('file', formFile(file, name, type));
  form.append('captured_at', new Date(asset.creationTime).toISOString());
  form.append('consent', 'true');
  return uploadShot(form, { signal });
}

export async function uploadScreenshot(asset, signal) {
  const info = await MediaLibrary.getAssetInfoAsync(asset, { shouldDownloadFromNetwork: true });
  const uri = info.localUri ?? info.uri;
  if (!uri) throw new Error('캡처 파일을 열지 못했어요.');
  const extension = asset.filename?.split('.').pop()?.toLowerCase();
  const type = FILE_TYPES[extension];
  if (uri.startsWith('file://') && type) {
    const original = new File(uri);
    if (original.size > 0 && original.size <= MAX_BYTES) {
      return send(asset, original, type, `capture.${extension}`, signal);
    }
  }

  // 용량이 큰 캡처만 작은 글자를 읽을 수 있는 해상도를 유지하며 압축해요.
  const context = ImageManipulator.manipulate(uri);
  let image;
  let file;
  try {
    if (Math.max(asset.width, asset.height) > SHOT_MAX_EDGE) {
      context.resize(asset.width >= asset.height ? { width: SHOT_MAX_EDGE } : { height: SHOT_MAX_EDGE });
    }
    image = await context.renderAsync();
    const saved = await image.saveAsync({ format: SaveFormat.JPEG, compress: 0.92 });
    file = new File(saved.uri);
    return await send(asset, file, 'image/jpeg', 'capture.jpg', signal);
  } finally {
    try {
      if (file?.exists) file.delete();
    } catch {
      // 임시 파일 정리 실패가 업로드 결과를 바꾸지 않아요.
    }
    image?.release();
    context.release();
  }
}
