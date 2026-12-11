// 웹(예시 모드)에는 인스타그램 스토리 공유가 없어요. 공유 창으로 대신 보내요.
export const META_APP_ID = '';
export const STORY_SIZE = { width: 1080, height: 1920 };
export async function canShareToStory() {
  return false;
}
export async function shareToStory() {
  throw new Error('instagram stories are iOS only');
}
