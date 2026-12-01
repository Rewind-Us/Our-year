# server

방 만들기, 친구 초대, 공동 사건 확인, 사진 공유 승인과 회수를 처리하는 API예요.

- 같은 순간 후보를 비교할 때 기기에서 보내는 정보(시각 범위, 위치 요약, 후보 벡터)를 다뤄요. 어디까지 보낼지는 아직 결정 중이에요.
- 사진 원본은 사용자가 공유를 승인한 것만 받아요.
- 무거운 처리는 직접 하지 않고 `worker/`에 작업으로 넘겨요.

## 기술 구성

- Python 3.12, FastAPI
- DB, 사진 저장, 로그인은 Supabase(PostgreSQL, Storage, Auth)를 써요. 지금은 로그인 토큰 확인만 연결돼 있어요.

## 폴더 구조

```
server/
├── app/
│   ├── main.py      # FastAPI 앱, /health, /me
│   ├── auth.py      # Supabase 로그인 토큰 확인
│   └── config.py    # .env에서 설정 읽기
├── tests/           # pytest 테스트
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
@app.get("/me")
def read_me(user: Annotated[CurrentUser, Depends(get_current_user)]):
    return {"id": user.id, "email": user.email}
```

| 상황 | 응답 |
| --- | --- |
| 올바른 토큰 | 200, `{"id": "...", "email": "..."}` |
| 토큰 없음, 만료, 다른 프로젝트 토큰, 위조 | 401, `{"detail": {"code": "unauthorized", ...}}` |
| `SUPABASE_URL`이 비어 있음 | 503, `{"detail": {"code": "auth_not_configured", ...}}` |

필요한 설정은 `SUPABASE_URL` 하나예요. 서버가 `SUPABASE_URL/auth/v1/.well-known/jwks.json`에서 공개 키를 받아 서명을 확인해요. 예전(HS256) 방식 프로젝트라면 `SUPABASE_JWT_SECRET`도 채워요.

## 테스트하기

```bash
pytest
```

테스트는 Supabase나 인터넷 없이 로컬에서 돌아가요. 로그인 테스트는 테스트 안에서 만든 가짜 키로 토큰을 서명해서 확인해요.
