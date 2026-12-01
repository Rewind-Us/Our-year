"""올해 우리는 API 서버.

실행: uvicorn app.main:app --reload  (server/ 폴더에서)
문서: http://127.0.0.1:8000/docs
API: /health(app/main.py), /me와 /me/consents(app/me.py), /rooms와 /invites(app/rooms.py)
"""

from fastapi import FastAPI

from app import me, rooms
from app.config import get_settings

settings = get_settings()

app = FastAPI(title="올해 우리는 API", version="0.1.0")
app.include_router(me.router)
app.include_router(rooms.router)


@app.get("/health")
def health() -> dict[str, str]:
    """서버가 살아 있는지 확인해요. 설정 값은 응답에 넣지 않아요."""
    return {"status": "ok"}

