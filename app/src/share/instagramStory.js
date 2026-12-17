import { Linking, Platform } from 'react-native';
import Share from 'react-native-share';

// 인스타그램 스토리 공유(KAN-93).
// 인스타는 스토리 공유에 Meta 앱 ID를 요구해요. EAS 환경변수 EXPO_PUBLIC_META_APP_ID로 넣어요.
// 앱 ID가 없거나 인스타가 없으면 아이폰 공유 창으로 대신 보내요.
export const META_APP_ID = process.env.EXPO_PUBLIC_META_APP_ID || '';

// 스토리 배경 이미지 크기(9:16)
export const STORY_SIZE = { width: 1080, height: 1920 };

export async function canShareToStory() {
  if (Platform.OS !== 'ios' || !META_APP_ID) return false;
  try {
    return await Linking.canOpenURL('instagram-stories://share');
  } catch {
    return false;
  }
}

// 이미지는 captureRef가 만든 file:// 이미지예요.
// backgroundImage: 화면을 꽉 채우는 배경, stickerImage: 흰 배경 위에 옮길 수 있는 스티커
export function shareToStory({ backgroundImage, backgroundVideo, stickerImage }) {
  return Share.shareSingle({
    social: Share.Social.INSTAGRAM_STORIES,
    appId: META_APP_ID,
    ...(backgroundImage ? { backgroundImage } : {}), ...(backgroundVideo ? { backgroundVideo } : {}),
    ...(stickerImage ? { stickerImage } : {}),
    backgroundTopColor: '#FFFFFF',
    backgroundBottomColor: '#FFFFFF',
  });
}
