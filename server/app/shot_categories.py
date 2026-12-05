"""저장만 했던 올해 관심사 목록. 캡처와 사용자 결정은 분류 정의와 따로 관리해요."""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from app.auth import get_current_user

router = APIRouter(tags=["shots"], dependencies=[Depends(get_current_user)])


class ShotCategory(BaseModel):
    category_id: str
    label: str
    icon_key: str
    order: int


class RetiredCategory(BaseModel):
    category_id: str
    merged_into: str
    retired_in_version: int


class ShotCategories(BaseModel):
    category_version: int
    items: list[ShotCategory]
    retired: list[RetiredCategory]


# 분석 분류가 정해지기 전에는 기존 앱 예시와 같은 관심사 목록을 내려줘요.
CATALOG = ShotCategories(
    category_version=1,
    items=[
        ShotCategory(category_id="food", label="음식", icon_key="food", order=1),
        ShotCategory(category_id="travel", label="여행", icon_key="travel", order=2),
        ShotCategory(category_id="study", label="공부", icon_key="study", order=3),
        ShotCategory(category_id="culture", label="문화생활", icon_key="culture", order=4),
        ShotCategory(category_id="hobby", label="취미", icon_key="hobby", order=5),
        ShotCategory(category_id="other", label="기타", icon_key="other", order=99),
    ],
    retired=[],
)
ETAG = f'"shots-categories-{CATALOG.category_version}"'


@router.get("/shots/categories", response_model=ShotCategories, responses={304: {"description": "분류 목록 변경 없음"}})
def list_categories(request: Request, response: Response) -> ShotCategories | Response:
    headers = {"ETag": ETAG, "Cache-Control": "private, no-cache"}
    validators = (tag.strip().removeprefix("W/") for tag in request.headers.get("If-None-Match", "").split(","))
    if any(tag in (ETAG, "*") for tag in validators):
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return CATALOG
