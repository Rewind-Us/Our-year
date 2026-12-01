"""올해 우리는 API 서버.

실행: uvicorn app.main:app --reload  (server/ 폴더에서)
문서: http://127.0.0.1:8000/docs
"""

from typing import Annotated

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from app.auth import CurrentUser, get_current_user
from app.config import get_settings

settings = get_settings()

app = FastAPI(title="올해 우리는 API", version="0.1.0")


class MeResponse(BaseModel):
    id: str
    email: str | None


@app.get("/health")
def health() -> dict[str, str]:
    """서버가 살아 있는지 확인해요. 설정 값은 응답에 넣지 않아요."""
    return {"status": "ok"}


@app.get("/me", response_model=MeResponse)
def read_me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> MeResponse:
    """로그인한 내 정보를 돌려줘요. Authorization: Bearer <Supabase access token> 이 필요해요."""
    return MeResponse(id=user.id, email=user.email)
