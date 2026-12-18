# 시스템 구조와 운영 상세

서버 구성, 인증, 알림, 데이터 삭제, 비용 설계를 모은 문서예요. README의 [System Architecture](../../README.md#04-system-architecture)와 [Challenge 05](../../README.md#05-engineering-challenges)를 자세히 풀어 둔 문서예요. 배포 절차와 환경 변수는 [배포 안내](../deploy.md)에 있어요.

## 전체 구조

![올해 우리는 Full stack 구조](../figures/fullstack-architecture.svg)

그림을 읽는 순서예요. 그림의 원본은 [fullstack-architecture.html](../figures/fullstack-architecture.html)이고, 고친 뒤 SVG로 다시 내보내요.

1. **로그인**: 앱이 Supabase Auth에 직접 로그인하고, 받은 JWT를 모든 API 요청에 붙여요. API 서버는 Supabase의 JWKS 공개 키로 토큰을 검증해요.
2. **요청**: 앱의 요청(사진 업로드, 제출, 공개 승인, 확인)은 모두 API 서버로 가요. API 서버는 사진을 Storage 비공개 버킷에, 상태를 PostgreSQL에 저장해요.
3. **분석**: 두 사람이 모두 제출하면 API 서버가 `jobs`에 작업을 넣고 Fly Machines API로 워커를 깨워요. 워커는 `SKIP LOCKED`로 작업을 가져가 Storage에서 사진을 읽고, 잇기나 캡처 모델을 돌린 결과를 DB에 써요.
4. **알림**: API 서버와 워커가 Expo 푸시로 알림을 보내고, Expo가 APNs를 거쳐 iPhone에 전달해요.
5. **웹**: 앱이 없는 친구는 API 서버가 직접 내려주는 초대 페이지(`/i`)와 공유 링크 페이지(`/s`)를 브라우저로 열어요.
6. **모델**: 워커 이미지를 만들 때 Hugging Face에서 고정 커밋의 가중치를 받아 넣어요. 실행 중에는 내려받지 않아요.
7. **기기 안**: 이어북 추천(EfficientDet-Lite0, NIMA)과 영상 만들기는 iPhone 안에서 끝나서 서버 그림에 화살표가 없어요.

| 구성 | 역할 | 실행 환경 |
| --- | --- | --- |
| iOS 앱 (`app/`) | 화면, 사진 선택과 업로드, 이어북 추천과 영상 | Expo SDK 58, React Native 0.88, 자체 Swift 모듈 2개 |
| API 서버 (`server/app/`) | 인증, 방, 사진, 후보, 회고, 캡처, 버킷리스트, 공유 링크, 푸시 | FastAPI, Fly.io 도쿄 `nrt`, shared-cpu-1x 512MB |
| 분석 워커 (`server/app/worker.py`) | 잇기 분석과 캡처 분석 | 같은 코드베이스, Fly.io 도쿄, shared-cpu-2x 4GB, GPU 없음 |
| Supabase | PostgreSQL, 비공개 Storage, Auth | 도쿄 리전, SQL 마이그레이션 13개 |
| 외부 | Expo 푸시, Hugging Face(가중치) | |

## 비용과 실행 방식

| | 필요할 때만 켜기 (지금) | 항상 켜 두기 |
| --- | --- | --- |
| 월 비용 (추정) | 약 $1~3 | 약 $38 (API 약 $5 + 워커 약 $33) |
| 동작 | API는 요청이 없으면 멈추고, 워커는 대기열이 5분 비면 스스로 끝나요. API가 작업을 넣을 때 Fly Machines API로 워커를 다시 켜요 | 늘 켜 둠 |
| 대가 | 분석 시작이 20~40초 늦어요(기계 켜기와 모델 불러오기) | 바로 시작 |

- 월 비용은 2026-10 Fly.io 가격으로 계산한 **추정**이에요. $1~3은 베타에서 방 100개(분석 1분, 대기 5분)를 가정한 값이고, 실제 청구액이 아니에요. 계산 근거는 [배포 안내](../deploy.md)에 있어요.
- 워커 1대(2코어)는 60장씩 두 사람 방 하나를 최악 약 1분에 처리해요. 연말 몰림 때 항상 켜 두기로 바꾸고 워커를 늘리는 기준은 [배포 안내](../deploy.md#워커-늘리기와-연말-몰림-대비)에 있어요.
- 호스팅은 Fly.io(도쿄, 초 단위 과금, 꺼 두면 디스크값만), Render(싱가포르, 4GB $85), AWS Lightsail(도쿄, $24, 서버 직접 관리)을 비교해 골랐어요.
- 모델은 GPU 없이 CPU에서 돌려요. 잇기 모델은 2코어에서 두 사람 120장을 약 58초에 처리해요(무작위 가중치로 같은 계산량을 잰 값, `scripts.linking_benchmark`). 캡처 모델은 맥미니 CPU에서 글자 읽기를 포함해 장당 약 0.3초예요.

## 로그인

- 가입과 로그인은 앱이 Supabase Auth로 직접 해요(이메일, Sign in with Apple).
- 서버는 `Authorization: Bearer` 토큰을 Supabase가 공개한 **JWKS 공개 키(ES256, RS256)로 검증**하고 키를 캐시해요. 예전 방식(HS256)은 비밀값이 있을 때만 써요.
- JWKS 서버에 닿지 못하면 401이 아니라 **503**을 돌려줘요. 토큰 문제로 오해해 앱이 사용자를 로그아웃시키는 일을 막기 위해서예요.
- `GET /me`의 `needs_consent`, `needs_profile`로 앱이 동의, 프로필, 홈 중 첫 화면을 정해요. 약관 동의는 버전과 함께 쌓아서 기록해요.

## 푸시 알림

- Expo 푸시 서비스로 보내요. 앱이 로그인할 때마다 토큰을 등록하고, 로그아웃 전에 지워요.
- 종류: 친구 참여, 친구 제출, 분석 끝남(실패 포함), 친구 확인 마침, 회고 준비, 친구가 앨범을 나감, 공유 링크 동의 요청, 공유 링크 열림.
- 알림 data에는 `type`과 `room_id`만 넣어요. 앱은 누른 알림의 종류와 방 상태로 열 화면을 정해요.

## 나가기와 탈퇴

| 동작 | 서버가 하는 일 |
| --- | --- |
| 앨범 나가기 (`POST /rooms/{id}/leave`) | 나간 사람의 사진과 답만 지워요. 분석 뒤라면 두 사람이 확인한 회고 카드만 남은 사람 사진으로 보기 전용(`partner_left`)으로 남겨요. 마지막 사람이 나가면 방을 지워요 |
| 올린 사진 모두 삭제 (`DELETE /me/photos`) | 내 사진만 지우고 앨범은 남겨요 |
| 회원 탈퇴 (`DELETE /me`) | 방마다 나가기를 하고, 닉네임, 동의, 푸시 토큰, 캡처 파일, Supabase 로그인 계정을 지워요. Apple 가입자는 앱이 보낸 `authorizationCode`로 Apple 연결도 끊어요 |

## 앱 배포

EAS Build와 Submit으로 App Store에 올리고, 1.1부터는 `expo-updates`(EAS Update)로 JS 변경을 원격 업데이트해요. `runtimeVersion`은 앱 버전을 따라요.

## 검증 기록

| 대상 | 방법 | 결과 |
| --- | --- | --- |
| 서버 | `pytest` (메모리 SQLite, 가짜 저장소, 테스트 안에서 만든 키로 서명한 토큰) | 481개 통과, 8개 건너뜀 (2026-12-18, Python 3.12) |
| 동시성 | 로컬 PostgreSQL에서 두 사람 동시 제출 30번 | 매번 작업 1개 |
| 대기열 | PostgreSQL에서 워커 8개, 작업 300개 | 모든 작업이 한 번씩만 처리됨 |
| 모델 일치 | 서버 경로와 모델 카드의 ETH3D 점수 비교 | 차이 0.001 이하 |
| 캡처 모델 일치 | 실험 코드와 서버 코드의 결과 비교, 866장 | 숨김, 제목, 분야, 행동 모두 같음 |
| 이어북 | iPhone 12 mini 실기기 | 1,025장 141.28초, 백그라운드 복귀와 제한 권한 통과 |
| 앱 로직 | `node --test` (사진 날짜 고르기, 이어북 추천, 푸시 이동, 공유 링크 화면, 영상 장면) | `app/src/**/*.test.mjs` |
