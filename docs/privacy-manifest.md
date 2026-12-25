# 개인정보 매니페스트와 App Privacy 라벨 대조표 (KAN-72, KAN-84)

`app/app.json`의 `expo.ios.privacyManifests`가 빌드 때 `PrivacyInfo.xcprivacy`가 돼요. App Store Connect의 App Privacy 라벨(KAN-84)은 이 표와 똑같이 적어요. 하나를 바꾸면 다른 하나도 같은 PR에서 바꿔요.

## 수집하는 데이터

모두 계정에 연결돼요(Linked). 추적(Tracking)과 광고에는 쓰지 않고, 목적은 앱 기능(App Functionality) 하나예요.

| 매니페스트 값 | App Privacy 라벨 | 무엇을 | 어디서 |
| --- | --- | --- | --- |
| `NSPrivacyCollectedDataTypeEmailAddress` | 연락처 정보 > 이메일 주소 | 가입, 로그인, 비밀번호 재설정 | Supabase Auth |
| `NSPrivacyCollectedDataTypeUserID` | 식별자 > 사용자 ID | 계정 ID, 방과 사진의 주인 | 서버 DB |
| `NSPrivacyCollectedDataTypePhotosorVideos` | 사용자 콘텐츠 > 사진 또는 비디오 | 잇기에 고른 사진 축소본, 촬영 시각, 시각 맞추기에 동의하면 올해 사진의 촬영 시각 목록(회고 카드가 나오면 지움, KAN-143) | 서버 Storage |
| `NSPrivacyCollectedDataTypeOtherUserContent` | 사용자 콘텐츠 > 기타 사용자 콘텐츠 | 저장만 했던 올해 캡처에서 읽은 글자(분석이 끝나면 지우고 제목 후보와 관심사만 남김, KAN-128), 캡처 제목 수정, 버킷 항목과 제안 한마디, 닉네임 | 서버 DB, Storage |

## 수집하지 않는 것 (라벨에서 체크하지 않음)

- 위치: 사진의 EXIF와 GPS는 서버가 저장 전에 지워요(`server/app/image_meta.py`). 앱도 `isAccessMediaLocationEnabled: false`예요.
- 기기 ID: 지금 앱은 푸시 토큰을 등록하지 않아요. 푸시 토큰 등록을 붙이면 「식별자 > 기기 ID」를 이 표와 매니페스트에 같이 더해요.
- 이름: 닉네임은 실명이 아니라 사용자가 정한 별명이라 「기타 사용자 콘텐츠」로 봤어요. 심사에서 이름으로 보라고 하면 「연락처 정보 > 이름」으로 옮겨요.
- 진단(충돌, 성능), 분석, 구매, 광고 데이터: 수집하는 SDK가 없어요.
- 프로필 사진: 휴대폰 안에만 저장하고 서버로 보내지 않아요(`app/src/profile/profilePhoto.js`).

## 필수 사유 API (Required Reason API)

앱 코드와 React Native 코어가 쓰는 것을 앱 매니페스트에 적었어요. Expo 모듈과 AsyncStorage, view-shot은 각자 매니페스트가 있어요(빌드 때 합쳐져요). 매니페스트가 없는 네이티브 라이브러리(fast-tflite, nitro-modules, screens, svg, safe-area-context, webview, expo-image, image-manipulator, image-picker 등)와 우리 `modules/yearbook-photos`, `modules/shot-ocr`(12/23)은 이 API를 쓰지 않는 것을 코드 검색으로 확인했어요(12/10).

| 분류 | 사유 코드 | 쓰는 곳 |
| --- | --- | --- |
| UserDefaults | `CA92.1` | React Native 코어, AsyncStorage |
| FileTimestamp | `C617.1`, `0A2A.1`, `3B52.1` | React Native 코어, expo-file-system |
| SystemBootTime | `35F9.1` | React Native 코어(시간 측정) |
| DiskSpace | `E174.1`, `85F4.1` | expo-file-system |

## 권한 문구

| 키 | 문구 | 비고 |
| --- | --- | --- |
| `NSPhotoLibraryUsageDescription` | 올해 사진으로 이어북을 만들고 친구와 같이 보낸 순간을 찾는 데 써요. | expo-media-library 설정 |
| `NSPhotoLibraryAddUsageDescription` | 회고 카드와 이어북 영상을 사진 앱에 저장하는 데 써요. | |
| 카메라, 마이크 | 넣지 않음 | 프로필 사진은 사진첩에서만 골라요. expo-image-picker의 카메라와 마이크 권한을 껐어요 |
| 알림 | 문구 키 없음 | iOS는 알림 권한에 Info.plist 문구를 쓰지 않아요 |

`NSLocalNetworkUsageDescription`은 expo-dev-client가 개발 빌드에서 넣는 값이에요.

## 암호화 신고

`ITSAppUsesNonExemptEncryption: false`예요. HTTPS와 iOS 기본 암호화만 써서 업로드 때 수출 규정 질문이 뜨지 않아요.

## 확인할 것

- EAS production 빌드를 올린 뒤 ITMS-91053(필수 사유 API 누락), ITMS-90683(권한 문구 누락) 메일이 오지 않는지 봐요. 오면 메일에 적힌 API나 키를 이 표와 `app.json`에 더해요.
