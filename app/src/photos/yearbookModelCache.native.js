import { CryptoDigestAlgorithm, digest } from 'expo-crypto';
import { File } from 'expo-file-system';

async function hasExpectedHash(file, expected) {
  if (!file.exists) return false;
  const checksum = new Uint8Array(await digest(CryptoDigestAlgorithm.SHA256, await file.bytes()));
  return Array.from(checksum, (value) => value.toString(16).padStart(2, '0')).join('') === expected;
}

export async function cachedModelUri(directory, url, filename, expected) {
  const file = new File(directory, filename);
  if (await hasExpectedHash(file, expected)) return file.uri;
  const partial = new File(directory, `${filename}.part`);
  try {
    await File.downloadFileAsync(url, partial, { idempotent: true });
    if (!(await hasExpectedHash(partial, expected))) throw new Error('Yearbook model checksum mismatch');
    if (file.exists) file.delete();
    partial.move(file);
    return file.uri;
  } finally {
    // File.move는 partial의 URI도 바꾸므로 원래 임시 경로를 다시 확인해요.
    const leftover = new File(directory, `${filename}.part`);
    if (leftover.exists) leftover.delete();
  }
}
