# 서버 배포와 출시 설정 (KAN-48)

애플 심사와 베타에 필요한 것: **HTTPS 주소의 API 서버, 앱 안 계정 삭제, Apple 로그인, 푸시 알림.** 코드는 이 PR에 있고, 이 문서는 사람이 계정과 키를 만들어 넣는 순서예요.

```mermaid
flowchart LR
    App[아이폰 앱<br/>Expo] -- HTTPS + 로그인 토큰 --> API[API 서버<br/>server/Dockerfile]
    App -- 로그인 --> Auth[Supabase Auth<br/>이메일, Apple]
    API --> DB[(Supabase DB<br/>도쿄)]
    API --> Storage[(Supabase Storage<br/>photos)]
    API -- 푸시 --> Expo[Expo 푸시] --> APNs[애플 APNs] --> App
    API -- 계정 삭제 때 --> Apple[Apple 연결 끊기]
```

## 1. 호스팅 고르기

**키는 이미지나 저장소에 넣지 않고 호스팅의 환경 변수(secret)로만 넣어요.** 어느 호스팅이든 `server/Dockerfile` 하나로 올라가요.

| 호스팅 | 가까운 지역 | 장점 | 주의 |
| --- | --- | --- | --- |
| **Fly.io (추천)** | 도쿄(`nrt`) | Supabase(도쿄)와 같은 도시라 DB 왕복이 짧아요. 작은 기계를 꺼지지 않게 둘 수 있어요. | 카드 등록 필요, 작은 기계 하나 월 몇 달러 수준 |
| Render | 싱가포르 | 화면이 쉬워요. GitHub 연결만으로 배포 | 무료 플랜은 15분 쉬면 잠들어서 첫 요청이 느리고, 응답 뒤 분석과 푸시가 끊길 수 있어요. 베타는 유료 플랜 |
| Railway | 싱가포르 등 | 설정이 적어요 | 사용량 과금 |

지금 분석은 API 서버 안에서 응답 뒤 돌아요(KAN-43 워커 배포 전). 그래서 **서버가 잠들지 않는(항상 켜진) 플랜**이어야 해요.

### Fly.io로 올리기 (추천안)

PowerShell, `server` 폴더에서:

```powershell
# 1) flyctl 설치: https://fly.io/docs/flyctl/install/  설치 뒤 로그인
fly auth login
# 2) 앱 만들기 (Dockerfile을 알아서 찾아요. 지역은 nrt(도쿄), 지금은 배포하지 않음)
fly launch --name our-year-api --region nrt --no-deploy
# 3) 키 넣기 (값은 .env에서 복사, 따옴표 안에)
fly secrets set DATABASE_URL="..." SUPABASE_URL="..." SUPABASE_SERVICE_ROLE_KEY="..." APP_ENV="production"
# 4) 배포
fly deploy
# 5) 확인 → {"status":"ok"}
curl https://our-year-api.fly.dev/health
```

`fly launch`가 만든 `fly.toml`에서 `internal_port = 8000`, `auto_stop_machines = "off"`, `min_machines_running = 1`로 두면 잠들지 않아요.

## 2. 환경 변수

| 이름 | 필수 | 어디서 | 하는 일 |
| --- | --- | --- | --- |
| `DATABASE_URL` | 필수 | Supabase > Connect > Session pooler | DB |
| `SUPABASE_URL` | 필수 | Supabase > Project Settings > API | 로그인 토큰 확인, Storage |
| `SUPABASE_SERVICE_ROLE_KEY` | 필수 | Supabase > API Keys > secret | 사진 저장, **계정 삭제** |
| `APP_ENV` | 권장 | `production` | |
| `PUSH_PROVIDER` | 선택 | 기본 `expo` | `off`면 알림을 보내지 않음 |
| `EXPO_ACCESS_TOKEN` | 선택 | expo.dev > Access tokens | Enhanced push security를 켰을 때만 |
| `APPLE_CLIENT_ID` | Apple 로그인 시 | `com.rewindus.ouryear` | Apple 연결 끊기 |
| `APPLE_TEAM_ID` | Apple 로그인 시 | 애플 개발자 > Membership | |
| `APPLE_KEY_ID` | Apple 로그인 시 | 아래 3번에서 만든 키 | |
| `APPLE_PRIVATE_KEY` | Apple 로그인 시 | 그 키 `.p8` 파일 내용 | 줄바꿈은 `\n`으로 |

`.p8` 파일은 저장소에 올리지 않아요(`.gitignore`에 `*.p8`).

## 3. Apple 로그인 (애플 개발자 계정 승인 뒤)

1. developer.apple.com > Identifiers > `com.rewindus.ouryear` > **Sign in with Apple** 켜기.
2. Keys > + > **Sign in with Apple**(그리고 푸시도 같이 쓰려면 **Apple Push Notifications service**)를 켠 키 만들기 → `.p8` 내려받기(한 번만 받을 수 있어요), Key ID 적기.
3. Supabase > Authentication > Sign In / Providers > **Apple** 켜기. Client IDs에 번들 ID `com.rewindus.ouryear`를 넣어요(앱 안 네이티브 로그인용).
4. 서버 환경 변수 `APPLE_*` 넷 넣기(위 표).
5. 앱은 `expo-apple-authentication`으로 로그인 → `supabase.auth.signInWithIdToken({ provider: 'apple', token: identityToken })`. 서버는 따로 바꿀 것 없이 이 토큰을 받아요(테스트로 확인했어요).

**계정 삭제 때 Apple 연결 끊기:** 앱이 삭제 확인을 누르면 `AppleAuthentication.signInAsync()`를 한 번 더 불러 `authorizationCode`를 받고 `DELETE /me`에 `{"apple_authorization_code": "..."}`로 보내요. 서버가 Apple에 토큰 취소를 요청해요(애플 심사 기준 5.1.1(v)).

## 4. 푸시 알림 (애플 개발자 계정 승인 뒤)

서버는 Expo 푸시 서비스로 보내요. **애플 푸시 키는 서버가 아니라 Expo(EAS)에 올려요.**

1. `app` 폴더에서 `eas credentials` → iOS → Push Notifications → 위 2번의 `.p8` 키(또는 새로 만들기)를 등록.
2. 앱 개발 빌드(EAS)를 새로 만들어요. Expo Go에서는 원격 푸시가 안 와요.
3. 앱에서 알림 권한 → `getExpoPushTokenAsync({ projectId })` → `POST /me/push-tokens`.
4. 확인: 두 휴대폰으로 방을 만들고 한 명이 사진을 내면 다른 휴대폰에 "○○님이 사진을 골랐어요".

## 5. DB 표 만들기

Supabase > SQL Editor에서 `server/migrations/0007_push_tokens_room_closures.sql`을 실행해요(여러 번 실행해도 괜찮아요). KAN-43의 0006과는 상관없어요.

## 6. 심사 전 확인

| 항목 | 상태 |
| --- | --- |
| HTTPS API 주소 | 1번 배포 뒤 앱의 `EXPO_PUBLIC_API_URL`을 바꿔요 |
| 앱 안 계정 삭제 | 서버 `DELETE /me` 완료, 앱 버튼은 앱 작업 |
| Apple 로그인과 연결 끊기 | 서버 완료, Apple 키와 앱 작업 남음 |
| 개인정보 처리방침 URL | 따로 준비 |
| 심사용 테스트 계정 | 이메일 계정 하나 만들어 심사 메모에 적기 |
