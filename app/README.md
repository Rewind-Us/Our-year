# app

올해 우리는 모바일 앱이에요. Expo(React Native)로 만들고, 개발 중에는 아이폰의 Expo Go에서 확인해요.

와이어프레임 01~12(화면 30개)가 동작해요.

| 화면 | 서버 연결 |
| --- | --- |
| 01 시작, 01.1 로그인, 01.3 이메일 가입 | Supabase 가입, 로그인, Apple 로그인(아이폰 개발 빌드에서만 버튼이 보여요, KAN-82) |
| 01.2 동의, 사진 권한 | `POST /me/consents`, 아이폰 사진 권한 요청 |
| 01.5 프로필 | `PATCH /me` (프로필 사진은 아직 저장하지 않음) |
| 02 홈, 02.2 새 앨범 시트 | `POST /rooms`, 초대 코드로 참여(`GET /invites/{코드}` → `POST /rooms/{id}/join`) |
| 02.5 초대 받은 친구 | 초대 링크로 열림, `GET /invites/{코드}` 미리보기, 가입 전이면 코드를 기억했다가 프로필 뒤에 참여 |
| 03 방 대기 | `GET /rooms/{id}`를 3초마다 확인, 코드 복사, 링크 공유 |
| 04 사진 고르기 | 동의하면 두 사람이 찍은 시각을 맞춰(`photos/useTimeMatch.js`) 겹친 때의 사진 60장을 먼저 골라 두고, 「고른 사진」에서 빼거나 「전체 사진」에서 더하기(KAN-143). 실제 모드는 서버에 제출해요 |
| 04.5 알림 권한 | 알림 권한 요청 (푸시 발송은 나중) |
| 05 분석 상태 | 이름은 `GET /rooms/{id}`, **분석 상태는 예시**. 개발 중에는 오른쪽 위 상태 표시를 눌러 상태를 바꿔 봐요. 분석이 실패하면 바로 07.5 예외 화면으로 가요 |

| 06 공개 승인, 06.5 후보 확인, 06.7 친구 확인 대기 | **예시 흐름**(`src/rooms/linkingMock.js`). 제출 6초 뒤 친구 제출, 12초 뒤 분석 완료, 내 확인 뒤 친구가 3초마다 「맞아요」. 공개 승인은 후보에 들어간 내 사진만 골라요. 후보를 전부 「아니에요」 하면 07.5 후보 없음으로 기억해요 |
| 07 회고 카드, 07.5 후보 없음, 분석 실패 | 둘 다 「맞아요」한 순간. 내 사진은 실제 사진, 친구 사진은 자리표시 |
| 07.8 이어북 | 「이어북 만들기」를 누르면 사진 권한을 확인하고 올해 사진을 끝까지 조회해요. 잇기로 확인한 달은 건너뛰고 나머지 달은 NIMA로 대표 사진 한 장을 골라요 |
| 09 공유 시트 | 회고 카드 이미지 저장, 카카오톡, 메시지는 아이폰 공유 창. 영상 저장, 인스타그램 스토리, 링크 복사는 준비 중 |
| 08 앨범 목록, 08.5 앨범 상세, 08.6 앨범 옵션 | 이 휴대폰에 기억한 방을 앨범으로 보여 줘요. 표지는 둘 다 「맞아요」 한 순간만 써요. 나가기, 삭제는 이 휴대폰에서만 지워요 |
| 10 내정보, 10.2 프로필 수정 | 닉네임은 `PATCH /me`, 프로필 사진과 숫자(앨범, 같이 보낸 순간)는 휴대폰 기준. 로그아웃 동작, 탈퇴는 준비 중 |
| 11 저장만 했던 올해, 11.2 관심사별 모아 보기, 11.5 관심사 다시 보기, 11.6 숨긴 캡처 | 실제 모드는 캡처 업로드, 분석 상태 조회, 관심사 목록, 미리보기와 수정에 서버 API를 사용해요. 예시 모드에서는 「내년에 해 볼래요」를 누르면 12에 더해져요 |
| 12 내년 버킷리스트, 12.5 친구에게 제안하기, 12.7 우리 버킷리스트 | 내가 고른 것과 했어요 표시는 휴대폰에 기억해요. 친구가 저장한 것, 같이 하기로 한 것, 친구 제안은 **예시**. 같은 앱을 쓰는 친구에게만 보내요(카카오톡 보내기는 빼기로 했어요) |

## 초대 링크

- 방 대기 화면의 「링크 공유」가 `ouryear://invite/코드` 링크를 보내요. Expo Go에서는 `exp://…/--/invite/코드`로 만들어져요.
- 링크를 누르면 02.5 초대 화면이 열려요. 가입 전인 친구는 가입, 동의, 닉네임을 마치면 「○○님 방으로 들어가기」로 바로 들어가요.
- 서버에 "내 방 목록"이 아직 없어서, 만들거나 들어간 방을 휴대폰에 기억해 08 앨범 목록으로 보여 줘요.

## 실행하기

Node.js 22.13 이상 또는 24 LTS를 사용해요. 아이폰에는 앱스토어에서 Expo Go를 설치해요.

```bash
cd app
npm ci
npx expo start --go
```

터미널에 나오는 QR 코드를 아이폰 카메라로 찍으면 Expo Go에서 열려요. 컴퓨터와 아이폰이 같은 와이파이에 있어야 해요. 같은 와이파이를 쓸 수 없으면 `npx expo start --go --tunnel`로 열어요.

`expo-dev-client`가 들어 있어서 `--go` 없이 켜면 개발 빌드를 찾아요. Expo Go로 볼 때는 `--go`를 붙여요.

Mac에 Xcode가 있으면 `npx expo start --go --ios`로 아이폰 시뮬레이터에서 바로 열 수 있어요. Apple 개발자 계정이 없어도 돼요.

브라우저로 빠르게 볼 때는 `npm run web`을 써요.

## 올해 캡처 올리고 다시 보기

- 아이폰 앱의 캡처 탭에서 「올해 캡처 정리하기」를 누르고 분석에 동의해요. 허용한 사진첩의 올해 스크린샷을 최근 것부터 휴대폰 안에서 읽고(`modules/shot-ocr`, Apple Vision) **글자만** 서버로 보내요(KAN-128). 이미지는 보내지 않아요. 같은 사진첩 ID로 이미 올린 캡처는 건너뛰어요. 화면을 나가 전송이 멈추면 다시 눌러 이어서 올릴 수 있어요.
- 글자 읽기 모듈은 네이티브라 새 빌드가 필요해요. 모듈이 없는 1.1.0 빌드가 이 코드를 OTA로 받으면 예전처럼 「올해 캡처 올리기」로 이미지를 올려요. 글자를 못 읽은 캡처를 이미지로 대신 올리지는 않아요.
- 캡처 그림은 사진첩에서 먼저 찾고(`client_shot_id`가 사진첩 ID), 없으면 옛 앱이 올린 서버 이미지를 보여 줘요. 둘 다 없으면 이미지를 볼 수 없다고 안내하고, 제목과 관심사는 그대로 쓸 수 있어요.
- 실제 모드의 캡처 홈, 관심사 목록, 상세는 화면이 열려 있는 동안 서버를 다시 조회해요. 분석 결과가 비었거나 실패하면 상세에서 원본을 보며 직접 적을 수 있어요. 실패한 캡처는 「다시 분석」으로 재시도해요.
- 다시 분석할 수 있는 실패한 캡처가 있으면 캡처 홈에 「분석하지 못한 캡처 N장 다시 분석」이 보여요(KAN-141). 서버에 이미지가 남은 것은 그 이미지로, 글자만 올린 것은 사진첩에서 글자를 다시 읽어 보내요.
- 웹에서는 계정에 올라온 캡처 결과를 보고 수정할 수 있어요. 사진첩에서 캡처를 올리는 기능은 아이폰 앱에서 사용해요.
- 모델이 버킷리스트와 관련 없다고 본 캡처(p_skip 0.38 이상)는 숨겨요. 홈에 숨긴 캡처 수가 보이고, 누르면 11.6 숨긴 캡처 화면에서 원본을 보고 「되돌리기」로 복구해요. 복구는 다시 분석해도 유지돼요.
- 실제 캡처의 결정은 서버에 저장돼요. 버킷리스트 화면은 예시 모드에서 확인할 수 있어요.

## 아이폰 개발 빌드와 TestFlight

Expo Go 대신 우리 앱 전용 개발 빌드를 쓰면 푸시 알림처럼 Expo Go에서 안 되는 기능도 확인할 수 있어요. Apple 개발자 계정이 필요하고, Apple 로그인은 계정 담당자(대흠)가 직접 해요.

- 번들 ID: `com.rewindus.ouryear`
- 빌드 설정: `eas.json` (development, preview, production)

### 처음 한 번

```bash
cd app
npx eas-cli login          # Expo 계정
npx eas-cli init           # Expo 프로젝트와 연결, app.json에 projectId가 추가돼요
```

### 내 아이폰에 개발 빌드 설치

1. `npx eas-cli device:create`로 나오는 링크를 아이폰에서 열어 기기를 등록해요. 팀원 폰도 같은 방법으로 등록해요.
2. `npx eas-cli build --profile development --platform ios`로 빌드해요. Apple 로그인을 물으면 개발자 계정으로 로그인해요. 인증서와 프로비저닝 프로파일은 EAS가 만들어요.
3. 빌드가 끝나면 나오는 링크로 아이폰에 설치해요.
4. 그다음부터는 `npx expo start`로 켜고, 설치한 개발 빌드 앱에서 열어요.

기기를 새로 등록했다면 2번을 다시 해야 그 폰에 설치돼요.

### 팀원에게 TestFlight로 보내기

1. `npx eas-cli build --profile production --platform ios`
2. `npx eas-cli submit --platform ios` (App Store Connect에 앱이 없으면 이때 만들어져요)
3. App Store Connect의 TestFlight 탭에서 팀원 이메일을 내부 테스터로 추가해요. 내부 테스터는 심사 없이 바로 설치해요.

### 이어북 사진 추천 확인하기

NIMA 추론에는 TensorFlow Lite 네이티브 모듈이 필요해요. Mac에서 Xcode로 아이폰 개발 빌드를 실행해요.

```bash
cd app
npm ci
npx expo run:ios --device
```

1. 예시 모드의 첫 화면이나 테스트 방의 회고에서 「이어북 만들기」를 눌러요. 아이폰 사진 권한을 허용하면 올해 사진을 끝까지 읽어요. 제한된 접근을 선택하면 허용한 사진만 평가해요.
2. 잇기로 확정한 달을 건너뛰고, 빈 달의 사진을 휴대폰에서만 평가해요. 개발 빌드는 인물 검출 점수가 0.5 이상인 사진을 먼저 NIMA로 평가해요. 화질 4점은 통과 기준이에요. 통과한 인물컷은 미적 점수로 순위를 정하고 동점이면 사진 ID 순서로 골라요. 통과한 인물컷이 없으면 그 달의 나머지 사진에 같은 NIMA 기준을 적용해요. 현재 기기에 없는 iCloud 사진은 건너뛰어요.
3. 첫 실행에서는 고정된 가중치를 내려받아 SHA-256을 확인하고 앱 캐시에 저장해요. 캐시가 유효하면 오프라인에서도 평가할 수 있어요. [NIMA LiteRT](https://huggingface.co/litert-community/NIMA-LiteRT), [EfficientDet-Lite0 INT8](https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0).

아이폰 Expo Go의 예시 첫 화면에서 「이어북 만들기」를 누르면 앱 안에서 올해 사진을 골라요. 105장을 한 번에 선택하거나 「전체 선택」을 누른 뒤 「선택한 105장으로 이어북 만들기」를 눌러요. 허용된 사진의 ID와 촬영일로 선택을 끝내고, 평가할 때마다 224픽셀 미리보기를 요청해요. iCloud에 있는 사진은 미리보기를 가져오는 데 시간이 걸릴 수 있어요. 아이폰 개발 빌드의 「사진 보관함에서 고르기」는 iOS 시스템 선택창을 사용해요.

예시 모드의 Expo Go에서는 모델 파일을 받아 기기 내 WebAssembly로 EfficientDet과 NIMA를 실행해요. 사진 분석은 기기에서 끝나요. EfficientDet을 준비할 수 없으면 NIMA로 이어서 고르고, NIMA를 준비하지 못하면 촬영일 규칙을 사용하고 화면에 표시해요. 재현 테스트는 `node --test src/photos/yearbookPicking.test.mjs`로 실행해요.

같은 달의 사진으로 기존 NIMA와 인물 우선을 비교할 때는 별도로 배포한 [아이폰 비교 시연](https://our-year-photo-picking.kwonyc5820.chatgpt.site/iphone)에서 「한 달 사진 비교」를 열어요. 두 방식이 고른 사진과 분석 시간을 나란히 보여 줘요. 시간 측정에는 모델 준비와 사진 미리보기 생성 시간이 빠져요.

아이폰 Expo Go로 시연할 때는 PC의 Expo CLI와 아이폰의 Expo Go에 같은 Expo 계정으로 로그인해요. 같은 Wi-Fi에 연결하고, Windows PowerShell에서는 아래처럼 서버를 실행해요.

```powershell
cd app
npx expo login
$env:EXPO_PUBLIC_DEMO = '1'
npx expo start --go --lan
```

아이폰 카메라로 터미널의 QR을 찍고, 예시 앱의 첫 화면에서 「이어북 만들기」를 눌러요.

## 예시 모드 (키, 서버 없이 확인하기)

Supabase 키나 서버가 없어도 01~05를 끝까지 눌러 볼 수 있어요.

1. `app/.env`에 `EXPO_PUBLIC_DEMO=1`을 적어요.
2. `npx expo start --go`(같은 와이파이가 아니면 `--tunnel`)로 아이폰 Expo Go에서 열어요.
3. 시작 화면에 「예시 모드」가 보이면 아무 이메일, 8자 이상 비밀번호로 가입해요.
4. 방을 만들면 5초 뒤에 예시 친구 「지수」가 들어와요. 사진 고르기는 진짜 사진첩을 써요.

- 가짜 서버는 `src/dev/demoBackend.js`예요. 데이터는 앱 안에만 있고, 앱을 다시 켜면 로그인만 남아요.
- 실제 Supabase와 서버로 확인할 때는 `EXPO_PUBLIC_DEMO=0`으로 바꾸고 `npx expo start`를 다시 켜요.

## 설정 (.env)

`.env.example`을 `.env`로 복사하고 값을 채워요. `.env`는 커밋하지 않아요.

| 값 | 내용 |
| --- | --- |
| `EXPO_PUBLIC_API_URL` | 서버 주소. 아이폰에서 내 컴퓨터의 서버에 붙을 때는 `localhost` 대신 컴퓨터의 내부 IP(예: `http://192.168.0.12:8000`) |
| `EXPO_PUBLIC_SUPABASE_URL` | Supabase 프로젝트 주소. 팀에서 받아요 |
| `EXPO_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon(public) 키. `service_role` 키는 절대 적지 않아요 |
| `EXPO_PUBLIC_DEMO` | `1`이면 예시 모드 |

`.env`를 바꾸면 `npx expo start`를 껐다 켜야 반영돼요.

## 로그인

- 가입과 로그인은 앱이 Supabase Auth로 직접 해요. 로그인 상태는 휴대폰에 저장돼서 앱을 껐다 켜도 유지돼요.
- 로그인하면 `GET /me`를 불러 첫 화면을 정해요. 약관 동의 전이면 01.2 동의, 닉네임이 없으면 01.5 프로필, 둘 다 끝났으면 02 홈이에요.
- 서버 호출에는 로그인 토큰이 자동으로 붙어요.
- Supabase에서 이메일 인증을 켜 두었으면 가입 후 "메일함을 확인해 주세요" 화면이 나오고, 메일의 링크를 누른 뒤 로그인해요.
- 개발 중에는 「화면 목록」 맨 아래 「로그아웃」으로 로그아웃해요.

## 폴더 구조

```
app/
├── App.jsx                    # 앱 시작점, 화면 이동 구조를 감싸요
├── src/
│   ├── theme.js               # 색, 글자, 간격. 디자인이 나오면 이 파일만 고쳐요
│   ├── config.js              # 서버 주소
│   ├── api/client.js          # 서버 호출. 로그인 토큰을 붙이고 오류 코드를 읽어요
│   ├── api/endpoints.js       # 서버 API 목록
│   ├── auth/                  # Supabase 로그인, 로그인 상태(AuthProvider)
│   ├── dev/demoBackend.js     # 예시 모드용 가짜 로그인과 서버
│   ├── invite/                # 초대 링크 만들기, 읽기, 가입 전 초대 기억하기
│   ├── rooms/                 # 방 목록(roomStore), 잇기 예시 흐름(linkingMock) (서버 API가 생기면 교체)
│   ├── shots/shotsMock.js     # 캡처, 버킷리스트 예시 흐름
│   ├── components/            # Button, Header, Screen 같은 공통 컴포넌트
│   ├── navigation/
│   │   ├── routes.js          # 와이어프레임 화면 목록과 화면끼리 이어지는 버튼
│   │   └── RootNavigator.jsx  # 화면 이동 구조
│   └── screens/               # 화면. 아직 만들지 않은 화면은 PlaceholderScreen이 보여 줘요
└── .env.example
```

## 화면 만들기

1. `src/screens/`에 화면 파일을 만들어요. 공통 틀은 `Screen`, 버튼은 `Button`을 써요.
2. `src/navigation/routes.js`에서 해당 화면의 `component`에 만든 화면을 넣어요.
3. 개발 중에는 화면 오른쪽 위 「화면 목록」으로 원하는 화면에 바로 갈 수 있어요.

## 서버 호출

```js
import { api, ApiError } from './src/api/client';

try {
  const room = await api.post('/rooms', {});
  // room.invite_code, room.members ... 필드 이름은 서버와 같은 snake_case예요
} catch (error) {
  if (error instanceof ApiError && error.code === 'room_full') {
    // 꽉 찬 방 안내
  }
}
```

- 로그인 토큰은 `AuthProvider`가 등록해 `Authorization: Bearer` 헤더에 자동으로 붙어요.
- 서버 오류는 `error.code`(예: `invite_not_found`, `room_full`)로 구분해요. 서버에 닿지 못하면 `network_error`예요.

## Apple 로그인 (KAN-82)

- 아이폰에서만 공식 Apple 버튼이 보여요. 웹, 안드로이드, 예시 모드, Expo Go에서는 숨겨요.
- `expo-apple-authentication`으로 받은 identityToken과 nonce를 `supabase.auth.signInWithIdToken({ provider: 'apple' })`에 넘겨요(`src/auth/appleSignIn.js`).
- Apple은 이름을 처음 가입할 때만 줘서, 휴대폰에 잠깐 기억했다가 프로필(01.5) 닉네임 기본값으로 한 번 넣어요.
- 탈퇴(13)할 때 Apple 가입자면 Apple 창을 한 번 더 띄워 받은 `authorizationCode`를 `DELETE /me`에 보내 서버가 Apple 연결을 끊어요. 창을 닫으면 코드 없이 탈퇴해요.
- 동작하려면 먼저 해야 할 것: developer.apple.com에서 `com.rewindus.ouryear`에 Sign in with Apple 켜기, Supabase Auth > Providers > Apple 켜고 Client IDs에 `com.rewindus.ouryear`, 서버 Fly secrets `APPLE_CLIENT_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY`(연결 끊기용). `app.json`의 `ios.usesAppleSignIn`이 켜져 있어서 다음 EAS 빌드부터 권한이 들어가요.
