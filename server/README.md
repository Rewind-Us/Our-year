# server

방 만들기, 친구 초대, 공동 사건 확인, 사진 공유 승인과 회수를 처리하는 API예요.

- 같은 순간 후보를 비교할 때 기기에서 보내는 정보(시각 범위, 위치 요약, 후보 벡터)를 다뤄요. 어디까지 보낼지는 아직 결정 중이에요.
- 사진 원본은 사용자가 공유를 승인한 것만 받아요.
- 무거운 처리는 직접 하지 않고 `worker/`에 작업으로 넘겨요.

## 기술 구성

- Python 3.12, FastAPI
- DB, 사진 저장, 로그인은 Supabase(PostgreSQL, Storage, Auth)를 써요. 지금은 로그인 토큰 확인과 DB(동의, 닉네임, 방)가 연결돼 있어요.

## 폴더 구조

```
server/
├── app/
│   ├── main.py      # FastAPI 앱, /health
│   ├── me.py        # /me, /me/consents (닉네임, 약관 동의)
│   ├── rooms.py     # /rooms, /invites (방 만들기, 초대, 참여)
│   ├── auth.py      # Supabase 로그인 토큰 확인
│   ├── db.py        # DB 연결 (DATABASE_URL)
│   ├── models.py    # DB 테이블 모양 (profiles, consents, rooms, room_members)
│   └── config.py    # .env에서 설정 읽기
├── migrations/      # Supabase SQL Editor에서 실행할 테이블 SQL
├── tests/           # pytest 테스트 (conftest.py가 테스트용 DB를 만들어요)
├── .env.example     # 필요한 환경 변수 목록 (값은 비워 둠)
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
uvicorn app.main:app --reload
```

- 상태 확인: http://127.0.0.1:8000/health → `{"status": "ok"}`
- API 문서: http://127.0.0.1:8000/docs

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

**방 응답** (`POST /rooms`, `POST /rooms/{id}/join`, `GET /rooms/{id}`)

```json
{"id": "74a3...", "status": "awaiting_submission", "invite_code": "K7Q2-MX9P", "capacity": 2,
 "viewer_id": "1b2c...",
 "members": [
   {"user_id": "8d0f...", "nickname": "우경", "seat": 1, "is_me": false, "joined_at": "..."},
   {"user_id": "1b2c...", "nickname": "민지", "seat": 2, "is_me": true,  "joined_at": "..."}
 ],
 "created_at": "..."}
```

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

## DB 테이블 만들기 (Supabase)

1. Supabase 대시보드 > SQL Editor를 열어요.
2. `migrations/` 안의 SQL 파일을 번호 순서대로(0001, 0002) 붙여 넣고 Run을 눌러요. 여러 번 실행해도 괜찮아요.
3. `.env`의 `DATABASE_URL`에 연결 주소를 넣어요(Connect > Session pooler 주소, 비밀번호 포함).

| 테이블 | 한 줄의 뜻 | 주요 칸 |
| --- | --- | --- |
| `profiles` | 사용자 한 명 | `user_id`(Supabase 사용자 ID), `nickname` |
| `consents` | 동의 한 번 | `user_id`, `type`, `policy_version`, `agreed`, `decided_at` |
| `rooms` | 방 하나 | `id`, `invite_code`, `created_by`, `status`, `capacity` |
| `room_members` | 방에 들어간 사람 한 명 | `room_id`, `user_id`, `seat`(1부터 들어온 순서) |

모든 테이블에 RLS를 켜고 정책을 만들지 않아서, 앱이 Supabase로 직접 읽고 쓸 수 없어요. 앱은 항상 이 서버를 거쳐요. `DATABASE_URL`이 비어 있으면 DB가 필요한 API는 503 `db_not_configured`를 보내요.

## 테스트하기

```bash
pytest
```

테스트는 Supabase나 인터넷 없이 로컬에서 돌아가요. 로그인 테스트는 테스트 안에서 만든 가짜 키로 토큰을 서명해서 확인해요. DB 테스트는 테스트마다 메모리 안에 새 SQLite DB를 만들어 써요(`tests/conftest.py`).
