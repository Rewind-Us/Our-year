# app

올해 우리는 모바일 앱이에요. Expo(React Native)로 만들고, 개발 중에는 아이폰의 Expo Go에서 확인해요.

지금은 와이어프레임 01~07 화면 이동 구조만 있어요. 각 화면은 자리표시 화면이고, 실제 화면은 KAN-28부터 하나씩 만들어요.

## 실행하기

Node.js 22.13 이상 또는 24 LTS를 사용해요. 아이폰에는 앱스토어에서 Expo Go를 설치해요.

```bash
cd app
npm ci
npx expo start
```

터미널에 나오는 QR 코드를 아이폰 카메라로 찍으면 Expo Go에서 열려요. 컴퓨터와 아이폰이 같은 와이파이에 있어야 해요. 같은 와이파이를 쓸 수 없으면 `npx expo start --tunnel`로 열어요.

브라우저로 빠르게 볼 때는 `npm run web`을 써요.

## 서버 주소

`.env.example`을 `.env`로 복사하고 `EXPO_PUBLIC_API_URL`을 적어요. 아이폰에서 내 컴퓨터의 서버에 붙을 때는 `localhost` 대신 컴퓨터의 내부 IP(예: `http://192.168.0.12:8000`)를 적어요. `.env`는 커밋하지 않아요.

## 폴더 구조

```
app/
├── App.jsx                    # 앱 시작점, 화면 이동 구조를 감싸요
├── src/
│   ├── theme.js               # 색, 글자, 간격. 디자인이 나오면 이 파일만 고쳐요
│   ├── config.js              # 서버 주소
│   ├── api/client.js          # 서버 호출. 로그인 토큰을 붙이고 오류 코드를 읽어요
│   ├── components/            # Button, Header, Screen 같은 공통 컴포넌트
│   ├── navigation/
│   │   ├── routes.js          # 와이어프레임 화면 목록과 화면끼리 이어지는 버튼
│   │   └── RootNavigator.jsx  # 화면 이동 구조
│   └── screens/               # 화면. 아직 만들지 않은 화면은 PlaceholderScreen이 보여 줘요
├── demo/                      # 예전 웹 체험판(KAN-8). 화면 목록에서 열어요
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

- 로그인 토큰은 `setTokenProvider`로 등록한 함수에서 가져와 `Authorization: Bearer` 헤더에 붙여요. 로그인 작업(KAN-28)에서 연결해요.
- 서버 오류는 `error.code`(예: `invite_not_found`, `room_full`)로 구분해요. 서버에 닿지 못하면 `network_error`예요.
