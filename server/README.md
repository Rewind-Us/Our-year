# server

방 만들기, 친구 초대, 공동 사건 확인, 사진 공유 승인과 회수를 처리하는 API예요.

- 같은 순간 후보를 비교할 때 기기에서 보내는 정보(시각 범위, 위치 요약, 후보 벡터)를 다뤄요. 어디까지 보낼지는 아직 결정 중이에요.
- 사진 원본은 사용자가 공유를 승인한 것만 받아요.
- 무거운 처리는 직접 하지 않고 `worker/`에 작업으로 넘겨요.

## 기술 구성

- Python 3.12, FastAPI
- DB, 사진 저장, 로그인은 Supabase(PostgreSQL, Storage, Auth)를 써요. 로그인 토큰 확인, DB(동의, 닉네임, 방, 사진, 제출, 분석 작업), 사진 파일 저장(Storage 비공개 버킷)이 연결돼 있어요.

## 폴더 구조

```
server/
├── app/
│   ├── main.py      # FastAPI 앱, /health
│   ├── me.py        # /me, /me/consents (닉네임, 약관 동의)
│   ├── rooms.py     # /rooms, /invites (방 만들기, 초대, 참여)
│   ├── photos.py    # /rooms/{id}/photos, /submit, /analysis/retry, /reselect (사진 올리기, 제출, 다시 시도, 다시 고르기)
│   ├── photo_times.py # /rooms/{id}/photo-times (사진을 고르기 전에 두 사람이 찍은 시각 맞추기, KAN-143)
│   ├── time_match.py # 겹친 시각을 찾고 먼저 낼 순서를 정하는 규칙 (KAN-143)
│   ├── shots.py     # /shots (캡처 올리기, 목록, 상세, 미리보기, 수정, 재시도)
│   ├── jobs.py      # /jobs/{id} (분석 작업 조회)
│   ├── candidates.py # 후보, 공개 승인, 같은 순간 확인, 회고, 사진 미리보기
│   ├── analysis.py  # 작업 가져가기, 가짜 분석과 후보 저장 (MegaLoc 연결 전 자리표시)
│   ├── worker.py    # 잇기와 캡처 분석 워커 (python -m app.worker)
│   ├── worker_wake.py # 꺼진 분석 워커를 Fly Machines API로 켜기 (KAN-47)
│   ├── shot_analysis.py # 캡처 분석기 인터페이스, 모의 분석과 결과 저장 (KAN-58)
│   ├── image_meta.py # 사진 파일의 EXIF(위치 등) 지우기
│   ├── image_resize.py # 사진 긴 변 1280px로 줄이기(KAN-42)
│   ├── shot_model/  # 캡처 모델 추론: 글자 읽기, 줄 정리, final-ens-v1(세 개 평균), n2-v1(한 줄 입력, 다섯 개 평균), gp2-v1(구간 통째로 점수, 다섯 개 평균) (KAN-60, KAN-124, KAN-130)
│   ├── storage.py   # Supabase Storage에 사진 파일 저장
│   ├── closing.py   # 방 나가기(POST /rooms/{id}/leave), 계정 삭제(DELETE /me) (KAN-48), 올린 사진 모두 삭제(DELETE /me/photos) (KAN-52)
│   ├── push.py      # 푸시 토큰 등록(/me/push-tokens)과 Expo로 알림 보내기 (KAN-48)
│   ├── account_services.py # Supabase 로그인 계정 지우기, Apple 로그인 연결 끊기 (KAN-48)
│   ├── errors.py    # 오류 응답 모양 통일 {"detail": {"code", "message"}}
│   ├── monitoring.py # 서버 오류 자동 알림, 보내도 되는 것만 골라 Sentry로 (KAN-86, docs/error-monitoring.md)
│   ├── auth.py      # Supabase 로그인 토큰 확인
│   ├── db.py        # DB 연결 (DATABASE_URL)
│   ├── models.py    # DB 테이블 모양 (profiles, consents, rooms, room_members, photos, submissions, submission_photos, analysis_consents, photo_times, jobs, candidates, candidate_photos, candidate_responses, push_tokens, room_closures, shots)
│   └── config.py    # .env에서 설정 읽기
├── migrations/      # Supabase SQL Editor에서 실행할 테이블 SQL
├── tests/           # pytest 테스트 (conftest.py가 테스트용 DB를 만들어요)
├── .env.example     # 필요한 환경 변수 목록 (값은 비워 둠)
├── Dockerfile       # 배포용 이미지 (KAN-48, 안내는 docs/deploy.md)
├── Dockerfile.worker # 분석 워커 배포용 이미지, 모델 포함 (KAN-47)
├── fly.toml         # Fly.io API 서버 설정 (KAN-47)
├── fly.worker.toml  # Fly.io 분석 워커 설정 (KAN-47)
├── requirements.txt
└── pytest.ini
```

## 처음 설치하기

`server/` 폴더에서 실행해요.

```bash
cd server
python3.12 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # 필요한 값만 채워요
```

`.env`는 커밋하지 않아요. Supabase 키는 팀에서 따로 받아 각자 `.env`에만 적어요. 값이 비어 있어도 서버와 테스트는 돌아가요.

## 서버 실행하기

```bash
uvicorn app.main:app --reload    # API 서버
python -m app.worker             # 분석 워커(다른 터미널에서)
```

- 상태 확인: http://127.0.0.1:8000/health → `{"status": "ok"}`
- API 문서: http://127.0.0.1:8000/docs
- **`ANALYSIS_RUNNER=worker`면 분석은 API 서버가 아니라 분석 워커가 해요(KAN-43).** API 서버는 잇기 방에서 두 사람이 모두 제출하거나 캡처를 올리거나 다시 분석할 때 `jobs`에 작업을 넣어요. 워커가 실행 중이면 이 작업을 가져가요.
- 기본값은 `ANALYSIS_RUNNER=inline`이에요. 로컬 개발과 테스트(`tests/conftest.py`)는 API 서버가 응답 뒤 같은 프로세스에서 바로 분석해요. **운영(Fly.io, KAN-47)은 `fly.toml`과 `fly.worker.toml`이 둘 다 `worker`로 정해 두고, 워커가 잇기 모델로 분석해요.** 배포 순서는 [docs/deploy.md](../docs/deploy.md)예요.
- `python -m app.worker --once`는 줄에서 작업 하나만 처리하고 끝나요. 워커는 Ctrl+C나 SIGTERM을 받으면 하던 작업을 끝낸 뒤 멈춰요.

### 분석 워커 (`app/worker.py`, KAN-43, KAN-58)

![서버 구조](../docs/figures/kan43-server-architecture.svg)

- 워커는 `server/.env`를 API 서버와 같이 읽어요(`DATABASE_URL`, `TARGET_YEAR`). 바깥에서 워커로 들어오는 포트는 없고, 워커가 DB에서 작업을 가져가요.
- 잇기(`linking`) 작업은 만든 시각을 기준으로 골라요. 캡처(`shot_analysis`)는 사용자별 최신 캡처를 후보로 두고, 사용자가 마지막으로 작업을 시작한 시각이나 처음 대기한 시각을 기준으로 골라요. 다른 워커가 고르는 중인 줄은 건너뛰고(`SELECT ... FOR UPDATE SKIP LOCKED`), `queued → processing`으로 바꾸는 UPDATE가 성공한 워커만 돌려요. 그래서 워커를 여러 개 띄워도 작업 하나는 한 번만 처리돼요.
- 할 일이 없으면 `WORKER_POLL_SECONDS`(기본 2초)만큼 쉬고 다시 봐요. DB 연결이 잠깐 끊겨도 워커는 멈추지 않고 다시 해요.
- **`WORKER_IDLE_EXIT_SECONDS`가 0보다 크면 줄이 그만큼 비었을 때 워커가 스스로 끝나요(운영 300초, KAN-47).** API 서버는 작업을 넣을 때 `FLY_WORKER_APP`, `FLY_API_TOKEN`으로 꺼진 워커 기계를 켜요(`app/worker_wake.py`). 둘이 비어 있으면(로컬, 테스트) 켜지 않아요.
- 작업이 끝날 때마다 로그에 처리 시간과 최대 메모리를 남겨요. 예: `분석 작업 <id> 끝(linking, 48.3초, 최대 메모리 2650MB)`.
- 캡처 분석(`shots`) 작업은 아직 가져가지 않아요. 붙일 때 `worker.py`의 `KINDS`에 더해요.
- 기다리는 작업을 찾는 인덱스는 `migrations/0006_jobs_queue.sql`이에요. Supabase SQL Editor에서 한 번 실행해요.

### 잇기 모델 분석 (`app/linking.py`, KAN-44)

**`LINKING_ENGINE=model`이면 워커가 촬영 시각만 보던 가짜 분석 대신 잇기 모델 v1(MegaLoc + LoRA)로 같은 공간 사진을 찾아요.** 기본값 `fake`는 모델 없이 도는 가짜 분석이라 테스트, CI, 로컬 개발은 그대로예요.

```
제출 사진 → TARGET_YEAR 거르기 → 사건 나누기(120분) → 두 사람 사건이 ±30분 겹치는 묶음만
→ 그 사진만 Storage에서 받기 → 특징 뽑기(322x322) → 비슷한 10장만 정밀 비교
→ 직접 0.611, 다리 0.631로 잇기 → 두 사람 사진이 다 있는 묶음 = 후보 → pick_by_month(최대 24)
```

- 설치: `python -m pip install -r requirements.txt -r requirements-model.txt`. CPU 서버는 `--index-url https://download.pytorch.org/whl/cpu`로 CPU용 torch를 받으면 훨씬 작아요.
- 켜기: `.env`에 `ANALYSIS_RUNNER=worker`, `LINKING_ENGINE=model`. **API 서버(inline)에서 model을 켜면 설정 오류로 멈춰요.** 모델이 메모리 약 1GB를 써서 다른 요청까지 느려지기 때문이에요.
- **불러오기와 전처리는 Hugging Face `Damisoda/our-year-linking-v1`의 `linking_v1.py`를 그대로 받아 써요**(`load_model`이 sha256 대조). 받는 곳은 커밋 해시로 고정했고(약 920MB, 캐시 `HF_HOME`), 받은 `config.json`이 서버 복사본과 다르면 작업을 가져가기 전에 멈춰요. 가중치는 저장소에 넣지 않아요.
- `app/linking_v1/model.py`에는 서버용 계산 두 가지만 있어요. 백본을 한 번 돌려 패치 특징과 전역 벡터를 같이 얻기(`patch_features`, `global_vectors`), 고른 쌍만 점수 내기(`pair_scores`, `same_env_scores`와 같은 값).
- **워커 이미지는 나눠 저장한 모델을 써요(`LINKING_MODEL_DIR`, `app/linking_v1/packed.py`, KAN-142).** 백본과 LoRA, 요약층 앞부분(336MiB)만 읽으면 분석을 시작하고, 요약층의 마지막 선형층(536MiB)은 뒤이어 읽어요. 이 층은 비교 묶음이 12장 이상일 때 비슷한 10장을 추리는 데만 써서, 그보다 작은 방은 기다리지 않아요. 값은 원본 그대로이고, 이미지를 만들 때 원본과 값, 계산 결과가 같은지 확인해요. 로컬에서는 비워 두면 원본을 한 번에 불러와요.
- `app/linking_v1/pipeline.py`, `router.py`, `config.json`은 `ml/linking/v1/`과 같은 파일이에요. 배포 이미지에는 `server/`만 들어가서 복사해 뒀어요. 기준값을 바꾸면 두 곳을 같이 바꿔요(`tests/test_linking.py`가 바이트까지 같은지, `pipeline.link`의 판정이 `router.route`와 같은지 확인해요).
- **점수 검증(진짜 가중치)**: `python -m pip install py7zr` 뒤 `python -m scripts.linking_verify_eth3d`. 모델 카드와 같은 ETH3D 공개 사진을 저장소 밖(`~/.cache/our-year-eth3d`)에 받아, 서버 경로 점수가 모델 카드 사용법 점수와 0.001 안으로 같은지 봐요.
- 시간 재기: `python -m scripts.linking_benchmark`(가짜 무늬 사진 60장 x 2명). 4코어 CPU에서 약 33초, 메모리 최대 약 2.9GB였어요(무작위 가중치, 계산량은 같아요).
- **사람 마스크(KAN-45)가 있는 사진은 워커가 마스크도 같이 받아 `linking_v1.preprocess(image, person_mask)`로 넘겨요.** 14x14 조각의 절반 넘게 사람이면 그 조각을 점수에서 빼요. 마스크가 없거나 깨졌으면 그 사진만 마스크 없이 분석해요. 앱이 마스크를 만드는 일은 KAN-46이에요.

## 로그인 확인 방식

로그인과 회원가입은 앱이 Supabase Auth로 직접 해요. 서버는 비밀번호를 받지 않아요.

1. 앱이 Supabase에 이메일과 비밀번호로 로그인하고 access token을 받아요.
2. 앱은 서버에 요청할 때 `Authorization: Bearer <access token>` 헤더를 붙여요.
3. 서버(`app/auth.py`)는 토큰의 서명, 만료 시각, 발급한 프로젝트를 확인하고 토큰 안의 사용자 ID로 요청한 사람을 알아내요.

로그인이 필요한 API는 `Depends(get_current_user)`를 붙이면 돼요.

```python
@router.get("/rooms")
def list_rooms(user: Annotated[CurrentUser, Depends(get_current_user)]):
    ...  # user.id가 요청한 사람의 Supabase 사용자 ID예요.
```

| 상황 | 응답 |
| --- | --- |
| 올바른 토큰 | 다음 단계로 진행 (예: `GET /me`는 200) |
| 토큰 없음, 만료, 다른 프로젝트 토큰, 위조 | 401, `{"detail": {"code": "unauthorized", ...}}` |
| `SUPABASE_URL`이 비어 있음 | 503, `{"detail": {"code": "auth_not_configured", ...}}` |

필요한 설정은 `SUPABASE_URL` 하나예요. 서버가 `SUPABASE_URL/auth/v1/.well-known/jwks.json`에서 공개 키를 받아 서명을 확인해요. 예전(HS256) 방식 프로젝트라면 `SUPABASE_JWT_SECRET`도 채워요.

## 내 정보와 약관 동의 (`app/me.py`)

앱은 로그인 직후 `GET /me`를 불러 다음 화면을 정해요.

```
GET /me
200 {"id": "8d0f...", "email": "wk@example.com", "nickname": null,
     "needs_consent": true, "needs_profile": true, "consents": []}
```

| 값 | 앱이 갈 화면 |
| --- | --- |
| `needs_consent: true` | 01.2 동의 화면 |
| `needs_profile: true` | 닉네임 입력 화면 |
| 둘 다 `false` | 홈 |

**약관 동의** `POST /me/consents`

```json
{"items": [
  {"type": "terms",   "policy_version": "2026-11", "agreed": true},
  {"type": "privacy", "policy_version": "2026-11", "agreed": true},
  {"type": "push",    "policy_version": "2026-11", "agreed": false}
]}
```

- `terms`(이용약관), `privacy`(개인정보)는 필수, `push`(알림)는 선택이에요. 응답은 201과 `GET /me`와 같은 모양이에요.
- 필수 항목이 없거나 `false`면 422 `required_consent_missing`, 버전이 다르면 422 `policy_version_outdated`, 같은 항목이 두 번이면 422 `duplicate_consent`예요.
- 지금 약관 버전은 `app/me.py`의 `CURRENT_POLICY_VERSION`이에요. 약관이 바뀌어 이 값을 올리면 모두 `needs_consent: true`가 되어 다시 동의해요.
- 동의 기록은 지우거나 고치지 않고 한 줄씩 쌓아요. 알림을 껐다 켜도 언제 바꿨는지 남아요. 종류마다 가장 나중 줄이 지금 상태예요.
- 사진 서버 분석 동의는 방마다 받기 때문에 사진 제출 API에서 다뤄요.

**닉네임** `PATCH /me` `{"nickname": "우경"}`

- 보낸 항목만 바꿔요. 앞뒤 공백은 지우고 1~20자만 받아요. 비었거나 길면 422예요.

## 방과 초대 (`app/rooms.py`)

방은 친구와 같이 쓰는 공간이에요. 첫 베타 정원은 나와 친구 2명이에요. 방을 만들거나 들어가려면 약관 동의와 닉네임을 먼저 마쳐야 해요.

```
우경  POST /rooms                     201  방 생성, 초대 코드 "K7Q2-MX9P", 우경은 1번 자리
민지  GET  /invites/K7Q2-MX9P         200  로그인 없이 미리보기 (02.5)
민지  POST /rooms/{id}/join           200  민지는 2번 자리, 정원 2명이라 방이 꽉 참
둘 다 GET  /rooms/{id}                200  참여자 두 명과 방 상태
```

**방 응답** (`POST /rooms`, `POST /rooms/{id}/join`, `GET /rooms/{id}`, `POST /rooms/{id}/submit`)

```json
{"id": "74a3...", "status": "awaiting_submission", "invite_code": "K7Q2-MX9P", "capacity": 2,
 "viewer_id": "1b2c...", "round": 1, "job_id": null,
 "members": [
   {"user_id": "8d0f...", "nickname": "우경", "seat": 1, "is_me": false, "submission_status": "submitted", "joined_at": "..."},
   {"user_id": "1b2c...", "nickname": "민지", "seat": 2, "is_me": true,  "submission_status": "pending",   "joined_at": "..."}
 ],
 "created_at": "..."}
```

- `status`: `awaiting_submission`, `analyzing`, `reviewing`, `recap_ready`, `no_candidates`, `analysis_failed` ([계약](../docs/linking-api.md#방-상태-roomstatus)).
- `round`: 다시 고르기를 할 때마다 1씩 늘어요. `job_id`: 이번 회차의 분석 작업, 두 사람이 모두 내기 전에는 `null`.

**초대 미리보기** `GET /invites/{초대 코드}` (로그인 필요 없음)

```json
{"room_id": "74a3...", "invite_code": "K7Q2-MX9P", "owner_nickname": "우경",
 "member_count": 1, "capacity": 2, "is_full": false}
```

**초대 코드로 참여** `POST /rooms/{id}/join` `{"invite_code": "K7Q2-MX9P"}`

| 상황 | 응답 |
| --- | --- |
| 방 생성 | 201 |
| 참여, 이미 들어와 있는 사람이 다시 참여 | 200 (자리는 그대로) |
| 틀린 코드, 다른 방 코드, 없는 방 | 404 `invite_not_found` (세 경우 모두 같은 답) |
| 정원이 다 찬 방 | 409 `room_full` |
| 약관 동의 전 / 닉네임 없음 | 403 `consent_required` / `profile_required` |
| 방에 없는 사람이 `GET /rooms/{id}` | 403 `not_room_member` |
| 없는 방 `GET /rooms/{id}` | 404 `room_not_found` |
| 로그인 안 함 (미리보기 제외) | 401 |

- 초대 코드는 헷갈리는 글자(0, O, 1, I, L)를 뺀 8자예요. 소문자, 하이픈 없음, 앞뒤 공백도 받아요(`k7q2mx9p`).
- 정원은 설정값 `ROOM_CAPACITY`(기본 2, 2~20)예요. 늘리려면 `.env`에 `ROOM_CAPACITY=4`처럼 적어요. 방을 만들 때 `rooms.capacity`에 저장해서, 설정을 바꿔도 이미 만든 방의 정원은 그대로예요.
- 자리 번호(`seat`)는 들어온 순서대로 1, 2, 3...이에요. `room_members`의 (방, 자리 번호)가 겹칠 수 없어서, 두 사람이 동시에 마지막 자리에 들어와도 한 명만 들어가요.
- 로그인 토큰이 참여자를 알려 줘서 API 초안의 "참여 세션"은 따로 만들지 않았어요.
- 방 목록, 방 나가기와 삭제, 초대 코드 만료는 아직 없어요.

## 사진 올리기와 제출 (`app/photos.py`, `app/jobs.py`)

```
우경  POST /rooms/{id}/photos  ×N     201  사진 한 장씩 (같은 client_photo_id면 200, 처음 사진 그대로)
우경  POST /rooms/{id}/submit         200  우경 submitted, 방은 awaiting_submission
민지  POST /rooms/{id}/photos  ×N
민지  POST /rooms/{id}/submit         200  두 번째 제출 → 작업 하나, 방 analyzing, job_id
워커  작업을 가져가 가짜 분석          방 reviewing(후보 있음) 또는 no_candidates
둘 다 GET  /jobs/{job_id}             200  {"status": "succeeded", "progress": {"done": 3, "total": 3}, ...}
```

**사진 올리기** `POST /rooms/{id}/photos` (multipart/form-data)

| 칸 | 값 |
| --- | --- |
| `client_photo_id` | 앱이 정한 이름표(기기 사진 ID 등, 1~200자). 같은 값으로 다시 올리면 새로 만들지 않아요 |
| `file` | 축소본 파일. JPEG, PNG, WebP, HEIC. 파일 앞부분으로 종류를 확인해요 |
| `captured_at` | 촬영 시각, 시간대가 들어간 ISO 8601(`2026-12-14T10:20:00+09:00`). 모르면 빼요 |
| `person_mask` | 선택(KAN-45). 사람 마스크 흑백 PNG(사람=흰색). 세운 사진과 같은 비율, 1MB(`PERSON_MASK_MAX_BYTES`)까지 |

응답: `{"photo_id": "...", "client_photo_id": "IMG_0001", "person_mask": true}`. **사람 마스크는 긴 변 1280px, 1비트 PNG로 사진 옆 `{사진 ID}.mask.png`에 저장하고 `photos.person_mask_path`에 적어요(`app/person_mask.py`, 0010 마이그레이션).** 마스크가 잘못되면 사진도 저장하지 않아요. 서버는 위치 정보를 저장하지 않아요. 파일 안의 EXIF, XMP 같은 숨은 정보(GPS 위치 포함)는 서버가 Storage에 넣기 전에 지워요(`app/image_meta.py`, KAN-41). **저장 전에 긴 변을 1280px(`PHOTO_MAX_EDGE`)까지 줄이고, EXIF의 회전 표시대로 사진을 돌려 저장해요(`app/image_resize.py`, Pillow, KAN-42).** 이미 작은 사진은 다시 압축하지 않아요. HEIC와 Pillow가 읽지 못하는 파일은 줄이지 않고 그대로 저장해요. 구조를 읽지 못하는 파일은 지웠다고 장담할 수 없어 422 `unsupported_image`로 받지 않아요.

**사진을 저장소로 보내는 동안에는 DB 연결을 잡지 않아요(KAN-146).** 올릴 수 있는지 확인한 뒤 연결을 놓고, 파일을 보낸 다음 방 줄을 잠그고 다시 확인해서 기록해요. 그사이 방을 나갔거나 제출했거나 올리기 한도가 찼으면 기록하지 않고 올린 사진과 마스크 파일을 지워요. 저장됐는지 끝내 확인할 수 없을 때만 파일을 남기고 로그를 남겨요.

**제출** `POST /rooms/{id}/submit` `{"photo_ids": ["...", "..."], "consent": true}` → 방 응답

- `consent`는 사진 분석 동의예요. `true`가 아니면 422 `analysis_consent_required`. 제출할 때마다 `analysis_consents`에 한 줄 쌓여요(지우지 않음).

- 같은 목록(순서 상관없음)을 다시 보내면 처음 결과를 그대로 돌려줘요. 다른 목록이면 409 `already_submitted`.
- 마지막 사람이 내면 분석 작업을 하나 만들고 방이 `analyzing`이 돼요. 친구가 아직 안 들어왔으면 먼저 내도 되고, 작업은 친구가 낸 뒤에 생겨요.
- 두 사람이 동시에 내도 방 줄을 잠그고(`SELECT ... FOR UPDATE`) 차례로 처리해서 작업은 하나만 생겨요.

**분석 작업** `GET /jobs/{job_id}` → `{"job_id", "kind": "linking", "status", "progress": {"done", "total"} | null, "error": {"code", "retryable"} | null}`

- `status`: `queued`, `processing`, `succeeded`, `failed`. 작업이 속한 방의 참여자만 볼 수 있어요.
- **분석이 시작된 뒤 `ANALYSIS_TIMEOUT_SECONDS`(기본 600초) 넘게 끝나지 않거나, 시작도 못 하고 줄에서 `ANALYSIS_QUEUE_TIMEOUT_SECONDS`(기본 3600초) 넘게 기다리면 멈춘 것으로 보고 작업은 `failed`(`analysis_timeout`, 다시 시도 가능), 방은 `analysis_failed`로 바꿔요.** 방이 몰려 줄이 길어도 기다리는 동안은 10분 제한에 걸리지 않아요(KAN-43). 따로 도는 감시 프로그램 없이 `GET /rooms/{id}`, `GET /jobs/{id}`, 다시 시도, 다시 고르기에서 확인해요. 실패로 바뀐 뒤 늦게 끝난 분석 결과는 저장하지 않아요.
- 지금은 **가짜 분석**(`app/analysis.py`)이에요. 사진을 촬영 시각 순으로 늘어놓고 30분 안쪽이면 같은 묶음으로 이어서, 두 사람 사진이 모두 든 묶음을 후보로 저장해요(최대 24개, 달마다 2개씩 먼저 고르고 남는 자리는 시각 차이가 작은 순서로). 후보가 있으면 `reviewing`, 없으면 `no_candidates`예요. MegaLoc 연결 작업에서 `find_fake_candidates`만 진짜 분석으로 바꿔요.
- **분석 대상 기간은 한국 시각 `TARGET_YEAR`(기본 2026) 1월 1일~12월 31일이에요(KAN-42).** 기간 밖 사진과 촬영 시각이 없는 사진은 제출은 되지만 분석에서 빠져요(`in_target_year`). 후보 고르기 규칙은 `pick_by_month`에 있어요.

| 상황 | 응답 |
| --- | --- |
| 방 참여자가 아님 | 403 `not_room_member` |
| 없는 방 / 없는 작업 | 404 `room_not_found` / `job_not_found` |
| 제출 사진 0장, 제출 한도(`PHOTO_LIMIT`, 기본 60) 초과, 올리기 한도(`PHOTO_UPLOAD_LIMIT`, 기본 120) 초과 | 422 `photo_count_out_of_range` |
| 분석 동의 없음 | 422 `analysis_consent_required` |
| 내 사진이 아니거나 이 방 사진이 아님, 같은 사진 두 번 | 422 `invalid_photo` |
| 사진이 아닌 파일 / 너무 큰 파일(`PHOTO_MAX_BYTES`, 기본 5MB) | 422 `unsupported_image` / 413 `photo_too_large` |
| 사람 마스크가 PNG 아님 / 사진과 비율 다름 / 너무 큼 | 422 `invalid_person_mask` / 422 `person_mask_ratio_mismatch` / 413 `person_mask_too_large` |
| 이미 낸 뒤 다른 목록 제출, 낸 뒤 사진 올리기 | 409 `already_submitted` |
| 지금 상태에서 할 수 없음(예: 분석 중) | 409 `invalid_room_state` |
| Storage 설정 없음 / 연결 실패 | 503 `storage_not_configured` / `storage_unavailable` |

**다시 시도** `POST /rooms/{id}/analysis/retry` → 방 응답

- `analysis_failed`에서만 받아요. 같은 사진으로 새 작업을 만들고 방은 `analyzing`, 응답에 새 `job_id`예요. `round`는 그대로예요.
- 이미 `analyzing`이면(두 사람이 같이 눌렀거나 다시 보낸 경우) 돌고 있는 작업을 그대로 돌려줘요. 다른 상태는 409 `invalid_room_state`.

**다시 고르기** `POST /rooms/{id}/reselect` → 방 응답

- `no_candidates`, `analysis_failed`, 그리고 분석 전 `awaiting_submission`에서 내가 이미 낸 경우에 받아요. 다른 상태(`analyzing`, `reviewing`, `recap_ready`)는 409 `invalid_room_state`.
- **누른 사람의 제출만** 지워요. 친구 제출은 그대로예요. 방은 `awaiting_submission`, `round` +1, `job_id`는 `null`.
- 다시 고른 사람이 내면 새 사진과 친구의 기존 사진으로 새 작업을 만들어요. 지난 회차 후보와 답은 쓰지 않아요(후보 목록은 지금 회차만 보여 줘요).
- 올린 사진과 분석 동의 기록은 남아요. 같은 `client_photo_id`로 다시 올리면 처음 사진을 그대로 써요. 올리기 한도(120장)는 회차를 합쳐 세요.
- 이미 다시 고르는 중에 또 보내면 `round`를 더 올리지 않고 방 응답을 그대로 돌려줘요.

## 공개 승인, 같은 순간 확인, 회고 (`app/candidates.py`)

```
둘 다 GET  /rooms/{id}/candidates                        후보 최대 24개(최근 날짜부터). 친구 사진은 아직 없음
우경  PUT  /rooms/{id}/visibility                         {"items": [{"candidate_id", "approved": true}, ...]}
민지  PUT  /rooms/{id}/visibility                         두 사람 모두 approved → photos에 두 사람 사진, awaiting_confirmation
우경  PUT  /rooms/{id}/candidates/{cid}/confirmation      {"decision": "same_moment"}
민지  PUT  /rooms/{id}/candidates/{cid}/confirmation      둘 다 same_moment → confirmed
서버  모든 후보가 confirmed나 excluded                    confirmed 1개 이상 → recap_ready, 없으면 no_candidates
둘 다 GET  /rooms/{id}/recap                             confirmed 후보(회고 카드)만
      GET  /rooms/{id}/photos/{photo_id}/preview         사진 파일(EXIF 지운 축소본)
```

후보 상태는 저장하지 않고 두 사람의 답(`candidate_responses`)에서 계산해요.

| 두 사람의 답 | `candidate_status` | 친구에게 |
| --- | --- | --- |
| 누군가 공개 거절(거둠) | `excluded`, `not_shared` | 거절한 사람의 친구 목록에서는 아예 빠져요 |
| 누군가 공개 `pending` | `awaiting_visibility` | 내 사진만 보여요(`viewer_owned_photos`) |
| 누군가 `different_moment` | `excluded`, `different_moment` | 두 사람 모두에게 보여요 |
| 둘 다 `same_moment` | `confirmed` | 회고에 들어가요 |
| 그 밖 | `awaiting_confirmation` | 두 사람 사진이 `photos`에 들어가요 |

- **공개 전에는 친구 사진이 응답에 없어요.** 사진 ID, 미리보기 경로, 촬영 시각 모두요. 미리보기도 같은 기준이라, 내 사진이거나 두 사람이 모두 공개한 이번 회차 후보의 사진만 받을 수 있어요. 나머지는 있는지조차 알 수 없게 404 `photo_not_found`예요.
- 미리보기는 `Cache-Control: private, no-store`라서 공개를 거두면 바로 볼 수 없어요.
- 공개는 회고가 나온 뒤(`recap_ready`)나 모두 빠진 뒤(`no_candidates`)에도 거두거나 다시 공개할 수 있어요. 그때마다 방 상태를 다시 계산해요. 다시 공개하면 같은 순간 답은 그대로라, 둘 다 `same_moment`였던 후보는 바로 `confirmed`로 돌아가요.
- 같은 순간 답은 친구가 답하기 전까지 바꿀 수 있어요. 두 사람 답이 모두 정해진 뒤 같은 답을 다시 보내면 그대로 200, 다른 답이면 409 `confirmation_closed`.

| 상황 | 응답 |
| --- | --- |
| 방 참여자가 아님 | 403 `not_room_member` |
| 없는 후보, 친구가 공개를 거둬 나에게 안 보이는 후보 | 404 `candidate_not_found` |
| 볼 수 없는 사진 | 404 `photo_not_found` |
| 분석 전에 공개 저장 | 409 `invalid_room_state` |
| 두 사람이 모두 공개하기 전 확인, 친구가 아니에요로 빼 버린 후보 확인 | 409 `invalid_candidate_state` |
| 두 사람 답이 정해진 뒤 다른 답 | 409 `confirmation_closed` |
| 회고가 아직 없음 | 409 `recap_not_ready` |
| 같은 후보에 서로 다른 공개 값 | 422 `validation_error` |

## 캡처 올리기, 조회와 수정 (KAN-57, KAN-58)

- `POST /shots`는 `multipart/form-data`로 `file` 한 장, `client_shot_id`, `consent=true`, 선택 `captured_at`을 받아요. 처음엔 201과 `queued` 캡처, 같은 사용자의 같은 ID 재전송에는 200과 기존 캡처를 돌려줘요. 약관과 사진 분석에 동의한 뒤 올려요. 사용자당 `SHOT_UPLOAD_LIMIT`(기본 2,000장)에 도달하면 새 ID는 422 `shot_count_out_of_range`를 받아요. 같은 ID의 재전송은 계속 200이에요.
- 잇기 사진과 같은 파일 검사, 용량 제한(`PHOTO_MAX_BYTES`, 기본 5MB), EXIF 제거를 적용해요. 작은 글씨를 OCR에서 읽을 수 있도록 캡처의 긴 변은 `SHOT_MAX_EDGE`(기본 3000px)까지 줄여요. 아이폰 캡처(세로 최대 2868px)는 줄이지 않아서, 업로드 때 서버가 PNG를 다시 압축하지 않아요(KAN-120). 0이면 축소하지 않아요. 파일은 기존 비공개 버킷의 `shots/{사용자 ID}/{캡처 ID}.{확장자}`에 보관해요. 미리보기(`GET /shots/{shot_id}/preview`)는 소유자만 열 수 있어요. 계정 삭제 때 캡처 파일도 지워요.
- `POST /shots/text`는 아이폰이 읽은 글자만 받아요(KAN-128). JSON으로 `client_shot_id`, `ocr`(`w`, `h`, `lines`), `consent=true`, 선택 `captured_at`을 보내요. 이미지가 없어서 `storage_path`와 `preview_url`이 비어 있고, 분석이 끝나면(성공, 실패, 시간 초과) `ocr`을 지워요. 다시 분석할 때는 `ocr`을 다시 보내요. 옛 앱의 `POST /shots`도 그대로 받아요. 글자를 읽는 조건은 [캡처 API 계약](../docs/shots-api.md#글자만-올리기-post-shotstext-kan-128)에 있어요.
- `GET /shots`는 최근 저장 시각부터 보여 줘요. 숨김까지 보려면 `include_hidden=true`, 숨긴 캡처만 보려면 `hidden_only=true`를 보내요. `limit`과 응답의 `next_cursor`로 다음 페이지를 받아요. `GET /shots/{shot_id}`는 캡처 하나를 돌려줘요.
- `PATCH /shots/{shot_id}`로 `user_title`, `user_activity`, `user_restored`, `decision`을 저장해요. 제목과 활동은 공백을 지운 뒤 200자까지 받고 빈 값은 `null`로 저장해요. `display_title`은 사용자 제목, 모델 대상, 모델 활동 순으로 고르고 모두 비었으면 `null`이에요.
- 모델 결과를 저장할 때 `p_skip`이 `SHOT_HIDE_THRESHOLD` 이상이면(비우면 모델 버전 기본값: final-ens-v1 0.38, n2-v1 0.59, gp2-v1 0.77, d5-v1 0.51) `model_hidden=true`예요. gp2-v1과 d5-v1은 제목을 못 찾은 캡처(`target` 없음)도 숨겨요(KAN-130). 사용자가 복구하면 목록에 다시 보여요.
- `POST /shots/{shot_id}/analysis/retry`는 `failed` 캡처만 `queued`로 돌려요(다른 상태는 409). 사용자 수정, 결정과 복구는 분석을 다시 해도 유지돼요. 업로드와 재시도는 캡처와 대기 작업을 함께 저장해요.
- 워커가 작업을 가져가면 캡처 상태는 `analyzing`이 돼요. 분석에 성공하면 `done`, 실패하면 `failed`와 오류 코드가 저장돼요. 대기와 분석 제한은 각각 기본 1시간과 10분이고, 워커가 다음 작업을 가져가기 전과 캡처 조회 및 재시도에서 검사해요.
- `SHOT_ANALYZER=mock`(기본값)은 Storage에서 읽은 이미지 바이트와 저장 시각, 이미지 형식을 분석기에 넘겨 가상 결과를 저장해요. 같은 이미지 바이트에서 같은 결과가 나와요.
- `SHOT_ANALYZER=model`은 캡처 모델(`app/shot_model/`, KAN-60)을 써요. 버전은 `SHOT_MODEL_VERSION`으로 골라요: `final-ens-v1`(기본, 줄 고르기 모델 세 개) `n2-v1`(한 줄 입력 모델 다섯 개, KAN-124), `gp2-v1`(n2-v1 입력에 제목 구간을 통째로 점수 매기는 머리, 다섯 개, KAN-130), `d5-v1`(gp2-v1과 같은 구조, 새 사이트 화면으로 학습, 운영 모델, KAN-145). 버전을 바꾸면 `download_shot_model`로 그 버전 파일을 받아요. 분석 워커에서만 켜고, 다음 순서로 준비해요. 파일이 없거나 버전이 다르면 `shot_model_not_configured`로 실패해요.
  1. `python -m pip install -r requirements.txt -r requirements-model.txt`
  2. `.env`에 `SHOT_MODEL_DIR`(모델을 둘 폴더)과 비공개 저장소를 읽을 수 있는 `HF_TOKEN`을 적고 `python -m scripts.download_shot_model`(약 170MB, 커밋 해시 고정, sha256 확인)
  3. `python -m scripts.check_shot_model`로 가상 캡처의 결과, 시간, 메모리 확인. 이때 RapidOCR이 글자 읽기 모델(약 18MB)을 설치 폴더에 받아요.

필드와 오류는 [캡처 API 계약](../docs/shots-api.md#캡처-저장과-조회-kan-57-kan-58)을 참고해요.

## 내년 버킷리스트와 친구 제안 (`app/bucket.py`, KAN-53)

계약은 [캡처 API 계약의 버킷리스트](../docs/shots-api.md#버킷리스트-요청과-응답-kan-53)예요. 표는 0011 마이그레이션이 만들어요.

- 내 항목: `GET /bucket`, `POST /bucket/items`, `PATCH`, `DELETE /bucket/items/{item_id}`. 캡처에서 만들면 캡처 결정이 `next_year`가 돼요.
- 친구는 잇기 방을 같이 쓰는 사람이에요. `GET /bucket/friends`가 친구별 숫자를 돌려줘요.
- 제안: `POST /bucket/proposals`, `POST /bucket/proposals/{id}/response`. 받아 주면 두 사람의 우리 버킷리스트(`shared_bucket_items`)에 들어가요.
- 둘 다 저장한 것은 친구별 요약이나 우리 버킷리스트를 열 때 제목을 비교해 넣어요.
- 계정을 지우면 버킷 표를 모두 지워요(`delete_user_bucket_rows`).

## 방 나가기와 계정 삭제 (`app/closing.py`, KAN-48)

**나간 사람의 사진(Storage 파일 포함)과 답만 지우고 앨범은 남은 사람에게 남아요**(12/10 대흠 결정, 12/5의 "방 전체 삭제"를 바꿈). 남은 사람에게 `friend_left` 푸시를 보내요. 분석이 시작된 뒤 나갔으면 두 사람이 맞다고 한 회고 카드만(남은 사람 사진만) 남고 방은 보기 전용(`partner_left: true`)이에요. 마지막 사람이 나가면 방이 지워져요. 자세한 건 [잇기 API 계약](../docs/linking-api.md#방-나가기와-계정-삭제-kan-48).

```
민지  POST /rooms/{id}/leave   200 {"room_id": "...", "closed": false}   → 우경에게 friend_left 푸시
우경  GET  /rooms/{id}         200 {..., "status": "recap_ready", "partner_left": true}
우경  POST /rooms/{id}/leave   200 {"room_id": "...", "closed": true}    → 방 삭제
민지  DELETE /me               200 {"deleted": true, "closed_rooms": 1, "apple_revoke": "not_apple_user"}
```

**올린 사진 모두 삭제(`DELETE /me/photos`, KAN-52)** 는 나가기와 달리 앨범에 남아요. 내 사진, 제출, 분석 동의만 지우고, 두 사람이 맞다고 한 카드는 친구 사진만으로 남겨요(`recap_ready`). 남는 카드가 없으면 방은 사진 고르기(`awaiting_submission`, 분석 뒤였으면 `round` +1)로 돌아가요. 푸시는 없어요. 순서는 나가기와 같아요(방 잠금 → Storage 먼저 → DB). 규칙은 `delete_member_photos`.

| 순서 | 하는 일 | 실패하면 |
| --- | --- | --- |
| 1 | (Apple 가입자) 앱이 보낸 `apple_authorization_code`로 Apple 로그인 연결 끊기 | 로그만 남기고 계속 |
| 2 | 내가 들어간 방과 프로필을 잠그고 방 안 사진과 내 캡처 파일을 Storage에서 지우기 | 503 `storage_unavailable`, 아무것도 안 지워짐 |
| 3 | 방에 딸린 줄 지우기, 남은 사람마다 `room_closures` 한 줄, 내 캡처, 닉네임, 동의, 푸시 토큰 지우기 | |
| 4 | Supabase 로그인 계정 지우기(관리자 API) | 503 `account_delete_failed`, 다시 부르면 이 단계만 |

- **표마다 어떻게 지우는지와 배포 서버 확인 방법은 [탈퇴하면 지워지는 데이터](../docs/data-deletion.md)에 있어요.** 새 표를 만들고 삭제를 빠뜨리면 `tests/test_data_deletion.py`가 실패해요(KAN-91).
- DB cascade에 기대지 않고 코드가 직접 지워요. 그래서 `rooms.created_by`의 cascade(방장 계정이 지워질 때만 방이 지워지던 연결)가 혼자 동작할 일이 없어요.
- 계정 삭제에는 `SUPABASE_SERVICE_ROLE_KEY`가 꼭 있어야 해요(없으면 아무것도 지우기 전에 503 `account_delete_not_configured`). Apple 연결 끊기는 `APPLE_CLIENT_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY`가 모두 있어야 하고, 없으면 건너뛰어요(`apple_revoke: not_configured`).
- Apple 로그인 토큰도 이메일 로그인과 같은 방법으로 확인해요(같은 프로젝트 키, `aud`, `iss`). 토큰의 `app_metadata.provider`가 `apple`이면 Apple 가입자로 봐요(`app/auth.py`).

## 푸시 알림 (`app/push.py`, KAN-48)

앱(Expo)이 받은 `ExponentPushToken[...]`을 `POST /me/push-tokens`로 등록하면, 서버가 Expo 푸시 서비스로 알림을 보내요. Expo가 애플(APNs)에 전달해요. **애플 푸시 키(.p8)는 서버가 아니라 Expo(EAS)에 한 번 올려요**(`eas credentials`, 안내는 [docs/deploy.md](../docs/deploy.md)).

| `data.type` | 보내는 때 | 받는 사람 |
| --- | --- | --- |
| `friend_submitted` | 친구가 사진을 제출함 | 방의 다른 사람 |
| `analysis_finished` | 분석이 끝남(후보 있음, 없음, 실패. 시간 제한을 넘겨 실패로 바뀐 때도) | 방의 모든 사람 |
| `friend_reviewed` | 친구가 공개 여부와 같은 순간 확인을 모두 마침 | 방의 다른 사람 |
| `recap_ready` | 회고 카드가 준비됨 | 마지막으로 답한 사람 말고 |

- **DB에 저장(commit)된 뒤에만 보내요.** 요청이 실패하면 알림도 안 가요. 분석 워커(KAN-43)에서 분석이 끝나도 같은 방법으로 보내요.
- 보내기는 별도 스레드에서 해서 API 응답이 늦어지지 않아요. Expo가 `DeviceNotRegistered`(앱 삭제)라고 하면 그 토큰을 지워요.
- 알림 문구에는 친구 닉네임과 방 ID만 들어가요. 사진, 위치, 후보 내용은 넣지 않아요.
- 로컬에서 보내지 않으려면 `.env`에 `PUSH_PROVIDER=off`. 테스트는 항상 가짜(`MemoryPushSender`)를 써요.

## 오류 응답 모양 (`app/errors.py`)

모든 오류는 `{"detail": {"code": "...", "message": "..."}}`예요. FastAPI가 직접 내는 오류도 같은 모양으로 바꿔요.

- 입력 검사 실패(422): `{"detail": {"code": "validation_error", "message": "...", "fields": ["body.nickname"]}}`
- 없는 주소(404): `not_found`, 지원하지 않는 방식(405): `method_not_allowed`

## DB 테이블 만들기 (Supabase)

1. Supabase 대시보드 > SQL Editor를 열어요.
2. `migrations/` 안의 SQL 파일을 번호 순서대로(0001, 0002, 0003, 0004, 0005, 0006, 0007, 0008, 0009, 0010, 0011, 0012, 0013, 0014, 0015) 붙여 넣고 Run을 눌러요. 여러 번 실행해도 괜찮아요. 0003은 사진 버킷 `photos`(비공개)도 만들어요. 0009는 이미 대기 상태인 캡처에 분석 작업을 생성해요. 0011은 버킷리스트 표를 만들어요(KAN-53). 0012는 캡처 제목 후보 칸을 더해요(KAN-59). 0013은 공유 링크 표를 만들어요. 0014는 글자만 올린 캡처의 `ocr` 칸을 더해요(KAN-128). 0015는 찍은 시각을 맞추는 `photo_times` 표를 만들어요(KAN-143). API와 워커를 배포하기 전에 먼저 실행해요.
3. `.env`의 `DATABASE_URL`에 연결 주소를 넣어요(Connect > Session pooler 주소, 비밀번호 포함).

| 테이블 | 한 줄의 뜻 | 주요 칸 |
| --- | --- | --- |
| `profiles` | 사용자 한 명 | `user_id`(Supabase 사용자 ID), `nickname` |
| `consents` | 동의 한 번 | `user_id`, `type`, `policy_version`, `agreed`, `decided_at` |
| `rooms` | 방 하나 | `id`, `invite_code`, `created_by`, `status`, `capacity` |
| `room_members` | 방에 들어간 사람 한 명 | `room_id`, `user_id`, `seat`(1부터 들어온 순서) |
| `photos` | 올린 사진 한 장 | `room_id`, `user_id`, `client_photo_id`, `storage_path`, `captured_at` |
| `submissions` | 한 사람의 제출 | `room_id`, `user_id`, `round` |
| `submission_photos` | 제출에 넣은 사진 한 장 | `room_id`, `user_id`, `photo_id` |
| `analysis_consents` | 사진 분석 동의 한 번 | `room_id`, `user_id`, `round`, `agreed_at` |
| `jobs` | 잇기 방 또는 캡처 한 장의 분석 작업 | `room_id`, `round`(잇기), `shot_id`(캡처), `kind`, `status`, `progress_done`, `progress_total` |
| `candidates` | 같이 보낸 순간 후보 하나(회차마다 최대 24개) | `room_id`, `round`, `job_id`, `event_date`, `match_kind`, `time_gap_minutes` |
| `candidate_photos` | 후보에 든 사진 한 장 | `candidate_id`, `photo_id` |
| `candidate_responses` | 후보마다 참여자 한 명의 답 | `candidate_id`, `user_id`, `visibility`, `confirmation` |
| `push_tokens` | 휴대폰 한 대의 푸시 토큰(KAN-48) | `token`, `user_id`, `platform` |
| `shots` | 내가 올린 캡처 한 장(KAN-57) | `user_id`, `client_shot_id`, `storage_path`(글자만 올렸으면 비어 있음), `ocr`(분석이 끝나면 지움), `saved_at`, `status`, 모델 결과, 사용자 수정 |
| `room_closures` | 친구가 떠나 닫힌 방의 남은 사람 한 명(KAN-48) | `room_id`, `user_id`, `reason`(`left`, `account_deleted`) |

모든 테이블에 RLS를 켜고 정책을 만들지 않아서, 앱이 Supabase로 직접 읽고 쓸 수 없어요. 앱은 항상 이 서버를 거쳐요. `DATABASE_URL`이 비어 있으면 DB가 필요한 API는 503 `db_not_configured`를 보내요.

사진 파일은 Storage 버킷 `photos`의 `{방 ID}/{사용자 ID}/{사진 ID}.jpg`에 들어가요. 버킷은 비공개이고 Storage 정책도 만들지 않아서 서버(서비스 키 `SUPABASE_SERVICE_ROLE_KEY`)만 올리고 읽을 수 있어요. 사진을 올리려면 `.env`에 `SUPABASE_URL`과 `SUPABASE_SERVICE_ROLE_KEY`가 있어야 해요(없으면 503 `storage_not_configured`).

## 배포하기 (KAN-48)

`server/Dockerfile`로 HTTPS 주소에 올려요. 호스팅 고르기, 환경 변수, Apple과 Expo 설정은 [docs/deploy.md](../docs/deploy.md)에 있어요.

## 테스트하기

```bash
pytest
```

테스트는 Supabase나 인터넷 없이 로컬에서 돌아가요. 로그인 테스트는 테스트 안에서 만든 가짜 키로 토큰을 서명해서 확인해요. DB 테스트는 테스트마다 메모리 안에 새 SQLite DB를 만들어 써요(`tests/conftest.py`). 사진 테스트는 진짜 사진 대신 파일 구조만 JPEG, PNG 모양으로 맞춘 가짜 바이트(`tests/helpers.py`)와 메모리 저장소를 써요. EXIF 지우기 테스트는 위치 자리에 표시 글자만 넣어요.
