import { requireOptionalNativeModule } from 'expo';

// 캡처 글자 읽기 모듈(modules/shot-ocr). 이 모듈이 없는 옛 빌드(1.1.0)와 Expo Go에서는 null이에요.
export const shotOcr = requireOptionalNativeModule('ShotOcr');
