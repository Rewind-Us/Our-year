# 서버 오류 자동 알림 (KAN-86)

**API 서버나 분석 워커에서 오류가 나면 Sentry가 모아서 팀 메일로 알려 줘요.** 코드는 `server/app/monitoring.py`에 있고, `SENTRY_DSN`을 넣어야 켜져요. 앱(아이폰) 오류는 아직 모으지 않아요.

```mermaid
flowchart LR
    API[API 서버] --> F{보내도 되는 것만<br/>골라 담기}
    W[분석 워커] --> F
    F -- 오류 종류, 코드 위치 --> S[Sentry]
    S -- 새 오류일 때 --> M[팀 메일]
    F -. 메시지, 주소, 본문 .-> X[버림]
```

## 1. 켜는 순서 (사람이 한 번, 약 10분)

1. [sentry.io](https://sentry.io/signup/)에서 **팀 메일로 가입해요.** 무료 플랜은 사용자가 1명이고 알림도 메일만 돼요. 그래서 팀이 같이 보는 메일이어야 해요.
2. 데이터 위치(US, EU)를 골라요. **나중에 바꿀 수 없어요.** 처리방침 초안(4번)은 US 기준이라 EU를 고르면 나라를 독일로 바꿔요.
3. 프로젝트를 만들어요. 플랫폼은 FastAPI, 이름은 `our-year-server`. 화면에 나온 **DSN**(`https://...@...ingest...sentry.io/...`)을 복사해요. 설치 안내 코드는 따라 하지 않아도 돼요.
4. Monitors > Alerts > Create Alert에서 **"A new issue is created"** 조건, 나에게 알림으로 하나 만들어요.
5. PowerShell, `server` 폴더에서 두 앱에 같은 값을 넣고 배포해요. DSN은 저장소에 적지 않아요. **KAN-146이 아직 배포 전이면 같이 나가니 워커를 먼저 배포해요.**

```powershell
fly secrets set --stage -c fly.worker.toml SENTRY_DSN="복사한 값"
fly secrets set --stage -c fly.toml SENTRY_DSN="복사한 값"
# 워커 이미지는 캡처 모델을 받아서 HF 토큰이 필요해요
fly deploy -c fly.worker.toml --build-secret HF_TOKEN="hf_..."
fly deploy -c fly.toml
```

6. 시험 오류를 보내요. API 기계가 꺼져 있으면 `/health`를 먼저 열어 깨워요.

```powershell
curl.exe https://our-year-api.fly.dev/health
fly ssh console -a our-year-api -C "python -m app.monitoring"
```

**Sentry에 `RuntimeError`가 보이고 팀 메일이 오면 끝이에요.** 끄려면 두 앱에서 `fly secrets unset SENTRY_DSN`을 해요.

## 2. 무엇이 나가고 무엇이 안 나가나

**지울 것을 고르지 않고, 보내도 되는 것만 새로 담아요.** SDK가 나중에 다른 정보를 모으기 시작해도 나가지 않아요. `server/tests/test_monitoring.py`가 나가는 내용 전체를 검사해요.

| 나가요 | 안 나가요 |
| --- | --- |
| 오류 종류(`OperationalError`) | 오류 메시지(DB 값, 사진 경로가 섞일 수 있어요) |
| 코드 위치와 그 주변 우리 코드 몇 줄 | 지역 변수 값 |
| 주소 틀(`GET /s/{token}`) | 실제 주소, 쿼리, 헤더, 본문, 쿠키 |
| 로그의 고정 문구(`분석 작업 %s 실패`) | `%s`에 들어간 값, 이전 로그 |
| 환경, 배포 번호, `api`나 `worker` | 이메일, 사용자 ID, IP, 서버 이름 |

메시지가 필요하면 Sentry에서 시각을 보고 `fly logs`에서 같은 시각을 찾아요. 서버 로그를 새로 쓸 때는 `logger.error("... %s", 값)`처럼 **값을 문구에 섞지 않아요.** f-string을 쓰면 테스트가 실패해요.

**알려 주는 오류:** 처리하지 못한 오류(500), 서버가 503 등으로 답한 오류(DB가 바쁨, 저장소 멈춤), 분석 실패와 시간 초과, 푸시와 계정 삭제 실패, 워커가 오류로 꺼짐.

**알 수 없는 것:** 서버가 아예 꺼졌거나 메모리가 모자라 강제로 꺼진 경우는 오류를 보낼 틈이 없어요. `fly logs`로 봐요.

## 3. 무료 플랜 한도 (2026-12-26 확인)

| 항목 | 무료(Developer) | 우리에게 |
| --- | --- | --- |
| 오류 | 월 5,000건 | 같은 오류는 프로세스마다 1시간에 5번까지만 보내서 아껴요 |
| 사용자 | 1명 | 팀 메일로 가입 |
| 알림 | 메일만(슬랙 안 됨) | 팀 메일 |
| 보관 | 30일 | |

출처: [요금](https://sentry.io/pricing/), [보관 기간](https://docs.sentry.io/security-legal-pii/security/data-retention-periods/), [데이터 위치](https://docs.sentry.io/organization/data-storage-location/), [알림 만들기](https://docs.sentry.io/product/alerts/create-alerts/issue-alert-config/). 팀에 학생이 있으면 [교육 플랜](https://sentry.io/for/education/)(GitHub Student Developer Pack 필요, 1년 무료, 월 5만 건, 인원 제한 없음)도 있어요.

## 4. 개인정보 처리방침과 App Privacy 문구 초안

**아직 공개된 방침(`server/app/web/privacy.html`)은 바꾸지 않았어요.** 방침 8번에 따라 바꾸기 7일 전에 앱과 페이지에 알려야 해요.

**서버만 켤 때:** 이용자 정보가 들어가지 않게 만들었지만, 바깥 회사를 쓰는 만큼 적어 두는 것을 추천해요. 넣을지는 팀이 정해요.

> (4번 표에 한 줄) Functional Software, Inc.(Sentry) | 미국 | 서버 오류 확인 | 오류 종류와 코드 위치. 이메일, 사진, 캡처 글자 등 이용자 정보는 보내지 않아요. 30일 동안 보관해요

**앱에도 붙일 때(다음 버전):**

> (1번 표에 한 줄) 앱이 멈추거나 오류가 났을 때의 진단 데이터(오류 종류와 코드 위치, 앱 버전, 기기 종류, iOS 버전) | 오류를 찾아 고치기
>
> (4번 표에 한 줄) Functional Software, Inc.(Sentry) | 미국 | 앱과 서버 오류 확인 | 위 진단 데이터. 30일 동안 보관해요

**App Privacy는 서버만 켤 때는 바꾸지 않아도 되는 것으로 봤어요.** 애플은 [기기 밖으로 보내는 데이터](https://developer.apple.com/app-store/app-privacy-details/)를 기준으로 하는데, 앱이 새로 보내는 것이 없어요. 앱에 붙이면 「진단 > 충돌 데이터」를 앱 기능 목적, 추적 안 함으로 더하고 `app/app.json`의 매니페스트와 [대조표](privacy-manifest.md)를 같은 PR에서 바꿔요. 사용자 ID를 넣지 않으면 「사용자와 연결되지 않음」으로 고를 수 있어요.

## 5. 앱에 붙일 때 할 일 (다음 버전, 앱 담당)

네이티브 모듈이라 **새 빌드와 심사가 필요하고 원격 업데이트로는 못 붙여요.** 자세한 순서는 [Expo 안내](https://docs.expo.dev/guides/using-sentry/)를 봐요.

1. Sentry에 React Native 프로젝트를 따로 만들어요(`our-year-app`). DSN은 `EXPO_PUBLIC_SENTRY_DSN`처럼 빌드 환경 변수로 넣고, 비어 있으면 켜지 않아요.
2. `@sentry/react-native`를 설치하고 `app.json`에 `@sentry/react-native/expo` 플러그인, Metro 설정을 더해요.
3. EAS에 `SENTRY_AUTH_TOKEN`을 비밀 값으로 넣어요. 그래야 빌드 때 소스맵이 올라가 원본 코드 줄로 보여요. `eas update`를 한 뒤에는 `npx sentry-expo-upload-sourcemaps dist`도 돌려요.
4. 릴리스 이름은 앱 버전과 빌드 번호로 둬요.
5. **서버처럼 `beforeSend`에서 보내도 되는 것만 새로 담아요.** 화면 녹화(Replay), 스크린샷, 이전 기록(breadcrumbs), 사용자 정보는 꺼요. 사진 주소와 초대, 공유 링크가 섞이기 쉬워요.
6. 일부러 낸 오류가 원본 코드 줄로 보이는지, 이메일과 토큰이 없는지 확인해요.
