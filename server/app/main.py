"""올해 우리는 API 서버.

실행: uvicorn app.main:app --reload  (server/ 폴더에서)
문서: http://127.0.0.1:8000/docs
API: /health(app/main.py), /me와 /me/consents(app/me.py), /rooms와 /invites(app/rooms.py),
     사진 올리기와 제출(app/photos.py), 찍은 시각 맞추기(app/photo_times.py), /jobs(app/jobs.py),
     후보, 공개 승인, 같은 순간 확인, 회고, 미리보기(app/candidates.py),
     방 나가기와 계정 삭제(app/closing.py), 푸시 토큰과 알림(app/push.py),
     내년 버킷리스트와 친구 제안(app/bucket.py), /terms와 /privacy 웹페이지(app/web),
     회고 공유 링크와 /s/{token} 페이지(app/share.py), 초대 링크 /i/{code} 페이지(app/invite_page.py)
오류 응답 모양: app/errors.py
"""

from fastapi import FastAPI

from app import bucket, candidates, closing, invite_page, jobs, me, photo_times, photos, push, rooms, share, shot_categories, shots, web
from app.config import get_settings
from app.errors import install_error_handlers
from app.monitoring import MonitoringMiddleware, init_monitoring

settings = get_settings()
monitoring_on = init_monitoring(settings, "api")  # SENTRY_DSN이 있을 때만 켜져요(KAN-86).

app = FastAPI(title="올해 우리는 API", version="0.1.0")
app.include_router(me.router)
app.include_router(rooms.router)
app.include_router(photos.router)
app.include_router(photo_times.router)
app.include_router(jobs.router)
app.include_router(candidates.router)
app.include_router(shot_categories.router)
app.include_router(shots.router)
app.include_router(bucket.router)
app.include_router(closing.router)
app.include_router(push.router)
app.include_router(share.router)
app.include_router(web.router)
app.include_router(invite_page.router)
install_error_handlers(app)
if monitoring_on:
    app.add_middleware(MonitoringMiddleware)


@app.get("/health")
def health() -> dict[str, str]:
    """서버가 살아 있는지 확인해요. 설정 값은 응답에 넣지 않아요."""
    return {"status": "ok"}

