# server

방 만들기, 친구 초대, 공동 사건 확인, 사진 공유 승인과 회수를 처리하는 API예요.

- 같은 순간 후보를 비교할 때 기기에서 보내는 정보(시각 범위, 위치 요약, 후보 벡터)를 다뤄요. 어디까지 보낼지는 아직 결정 중이에요.
- 사진 원본은 사용자가 공유를 승인한 것만 받아요.
- 무거운 처리는 직접 하지 않고 `worker/`에 작업으로 넘겨요.

## 기술 구성

- Python 3.12, FastAPI
- DB, 사진 저장, 로그인은 Supabase(PostgreSQL, Storage, Auth)를 쓸 예정이에요. 실제 연결은 다음 작업에서 해요.

## 폴더 구조

```
server/
├── app/
│   ├── main.py      # FastAPI 앱과 /health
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

## 테스트하기

```bash
pytest
```

테스트는 Supabase나 인터넷 없이 로컬에서 돌아가요.
