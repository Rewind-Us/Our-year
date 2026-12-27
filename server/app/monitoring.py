"""서버 오류 자동 알림(KAN-86). API 서버와 분석 워커의 오류를 Sentry로 보내요.

SENTRY_DSN이 비어 있으면 아무 일도 하지 않아요. 로컬과 테스트는 비워 둬요.

개인정보를 막는 방법: 지울 것을 고르지 않고, **보내도 되는 것만 골라 새로 담아요**(clean_event).
그래서 SDK가 나중에 새 정보를 모으기 시작해도 밖으로 나가지 않아요.

    보내요        오류 종류, 코드 위치(파일, 줄, 함수, 우리 코드 몇 줄), 주소 틀(GET /rooms/{room_id}), 배포 번호,
                  우리 로그의 고정 문구("분석 작업 %s 실패"에서 %s 자리는 채우지 않아요)
    안 보내요     오류 메시지, 지역 변수, 요청 본문과 헤더, 실제 주소와 쿼리, 사용자, 이전 로그, 서버 이름

오류 메시지를 빼는 까닭: DB 오류 메시지에는 저장하려던 값(닉네임, 캡처 글자)이, 저장소 오류에는 사진 경로가 들어 있어요.
메시지가 필요하면 같은 시각의 fly logs를 봐요. 설정 방법: docs/error-monitoring.md

    python -m app.monitoring    시험 오류를 하나 보내요(DSN을 넣은 뒤 확인용).
"""

import logging
import os
import threading
import time
from contextvars import ContextVar
from typing import Any

from app.config import Settings

logger = logging.getLogger(__name__)

# 같은 오류는 프로세스마다 1시간에 5번까지만 보내요. 연말에 몰려도 무료 한도(월 5,000건)를 한 오류가 다 쓰지 않게요.
SAME_ERROR_LIMIT = 5
SAME_ERROR_WINDOW_SECONDS = 3600

_enabled = False
_request_scope: ContextVar[dict | None] = ContextVar("monitoring_request_scope", default=None)
_sent: dict[tuple, list[float]] = {}
_sent_lock = threading.Lock()

_EVENT_KEYS = ("event_id", "timestamp", "platform", "level", "logger", "release", "environment", "sdk")
_FRAME_KEYS = ("filename", "function", "module", "lineno", "pre_context", "context_line", "post_context")
_MECHANISM_KEYS = ("type", "handled", "source", "exception_id", "parent_id", "is_exception_group")


def init_monitoring(settings: Settings, service: str, **overrides: Any) -> bool:
    """Sentry를 켜요. DSN이 없으면 아무것도 하지 않고 False. service는 "api"나 "worker"예요. overrides는 테스트용이에요."""
    global _enabled
    dsn = settings.sentry_dsn.get_secret_value().strip() if settings.sentry_dsn else ""
    if not dsn:
        return False

    # 꺼져 있을 때 메모리와 켜지는 시간을 쓰지 않게 여기서 불러요.
    import sentry_sdk
    from sentry_sdk.integrations.atexit import AtexitIntegration
    from sentry_sdk.integrations.dedupe import DedupeIntegration
    from sentry_sdk.integrations.excepthook import ExcepthookIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration

    options: dict[str, Any] = {
        "dsn": dsn,
        "environment": settings.app_env,
        "release": _release(),
        "before_send": lambda event, hint: _before_send(event, hint, service),
        # 자동 연동(FastAPI, httpx, SQLAlchemy 등)은 주소, 헤더, 쿼리를 모아서 켜지 않고 필요한 것만 적어요.
        "default_integrations": False,
        "integrations": [
            LoggingIntegration(level=None, event_level=logging.ERROR, breadcrumb_level=None),
            ExcepthookIntegration(),
            DedupeIntegration(),  # 같은 예외를 두 번 보내지 않아요.
            AtexitIntegration(),  # 꺼질 때 남은 오류를 보내고 끝나요.
        ],
        # clean_event가 어차피 버리지만, 애초에 모으지도 않게 해요. SDK 3.x는 기본값이 "모두 모으기"예요.
        "data_collection": {
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "off"}},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "queues": False,
            "stack_frame_variables": False,
        },
        "max_breadcrumbs": 0,
        "attach_stacktrace": False,
        "auto_session_tracking": False,
        "send_client_reports": False,
        "trace_propagation_targets": [],
    }
    try:
        sentry_sdk.init(**(options | overrides))
    except Exception as exc:
        # 주소를 잘못 넣어도 서버는 켜져야 해요. DSN 값은 로그에 남기지 않아요.
        logger.error("Sentry를 켜지 못해 오류 알림 없이 돌아요(%s). SENTRY_DSN을 확인해 주세요.", type(exc).__name__)
        return False
    _enabled = True
    logger.info("오류 알림 켜짐(%s)", service)
    return True


def capture(exc: BaseException) -> None:
    """이미 처리해서 밖으로 던지지 않는 오류를 알려요. 꺼져 있으면 아무 일도 하지 않아요."""
    if not _enabled:
        return
    import sentry_sdk

    sentry_sdk.capture_exception(exc)


class MonitoringMiddleware:
    """처리하지 못한 오류(500)를 보내고, 어느 API에서 났는지 clean_event에 알려 줘요."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        token = _request_scope.set(scope)
        try:
            await self.app(scope, receive, send)
        except Exception as exc:
            capture(exc)
            raise
        finally:
            _request_scope.reset(token)


def _release() -> str | None:
    """배포마다 달라지는 이름. Fly가 넣어 주는 FLY_IMAGE_REF(…:deployment-01H…)의 뒷부분이에요."""
    _, found, tag = os.environ.get("FLY_IMAGE_REF", "").rpartition(":")
    return tag.partition("@")[0] if found and "/" not in tag else None


def _before_send(event: dict, hint: dict, service: str) -> dict | None:
    cleaned = clean_event(event, service)
    return cleaned if _allow(cleaned) else None


def clean_event(event: dict, service: str) -> dict:
    """보내도 되는 것만 골라 새 이벤트를 만들어요. 여기 없는 것은 나가지 않아요."""
    cleaned: dict[str, Any] = {key: event[key] for key in _EVENT_KEYS if key in event}
    cleaned["tags"] = {"service": service}

    route = _route_template()
    if route:
        cleaned["transaction"] = route

    if event.get("logentry"):
        # 우리 코드의 고정 문구만 보내요. 라이브러리 로그는 문구에 값을 섞어 쓰기도 해서 로거 이름만 남겨요.
        name = str(event.get("logger", ""))
        ours = name == "__main__" or name.startswith("app.")
        message = event["logentry"].get("message") if ours else f"라이브러리 오류 로그({name})"
        cleaned["logentry"] = {"message": message}

    exceptions = (event.get("exception") or {}).get("values") or []
    if exceptions:
        cleaned["exception"] = {"values": [_clean_exception(item) for item in exceptions]}
    return cleaned


def _clean_exception(item: dict) -> dict:
    frames = (item.get("stacktrace") or {}).get("frames") or []
    mechanism = item.get("mechanism") or {}
    return {
        "type": item.get("type"),
        "module": item.get("module"),
        "mechanism": {key: mechanism[key] for key in _MECHANISM_KEYS if key in mechanism},
        "stacktrace": {"frames": [_clean_frame(frame) for frame in frames]},
    }


def _clean_frame(frame: dict) -> dict:
    cleaned = {key: frame[key] for key in _FRAME_KEYS if key in frame}
    # 우리 코드만 표시해요. SDK의 판단으로는 SQLAlchemy가 만든 코드까지 우리 코드로 잡혀 원인 줄이 가려져요.
    cleaned["in_app"] = str(frame.get("module", "")).partition(".")[0] in ("app", "scripts", "__main__")
    return cleaned


def _route_template() -> str | None:
    """실제 주소(/s/토큰) 대신 주소 틀(/s/{token}). 틀을 모르면 비워요."""
    scope = _request_scope.get()
    path = getattr(scope.get("route"), "path", None) if scope else None
    return f"{scope['method']} {path}" if path else None


def _allow(event: dict) -> bool:
    """같은 오류(종류와 난 자리, 또는 로그 문구)가 짧은 시간에 너무 많으면 False."""
    exceptions = (event.get("exception") or {}).get("values") or [{}]
    frames = (exceptions[-1].get("stacktrace") or {}).get("frames") or [{}]
    key = (
        exceptions[-1].get("type"),
        frames[-1].get("filename"),
        frames[-1].get("lineno"),
        (event.get("logentry") or {}).get("message"),
        event.get("transaction"),
    )
    now = time.monotonic()
    with _sent_lock:
        recent = [at for at in _sent.get(key, ()) if now - at < SAME_ERROR_WINDOW_SECONDS]
        allowed = len(recent) < SAME_ERROR_LIMIT
        _sent[key] = [*recent, now] if allowed else recent
        return allowed


def send_test_error() -> bool:
    """시험 오류를 하나 보내고, 보내기를 맡겼으면 True. DSN이 없거나 잘못됐으면 False."""
    from app.config import get_settings

    if not init_monitoring(get_settings(), "test"):
        return False
    import sentry_sdk

    try:
        raise RuntimeError("KAN-86 시험 오류")
    except RuntimeError as exc:
        sent = sentry_sdk.capture_exception(exc) is not None
    sentry_sdk.flush(timeout=5)
    return sent


if __name__ == "__main__":
    print("시험 오류를 보냈어요. Sentry에서 RuntimeError를 찾아보세요." if send_test_error() else "꺼져 있어요. SENTRY_DSN을 확인해 주세요.")
