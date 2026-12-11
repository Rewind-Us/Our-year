import { requireOptionalNativeModule } from 'expo';

// 이어북 영상 인코더(KAN-88, modules/yearbook-video). 새 빌드(EAS)에만 들어 있어요. Expo Go에서는 null이에요.
export const yearbookVideo = requireOptionalNativeModule('YearbookVideo');
