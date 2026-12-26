"""오류 응답 모양을 하나로 맞춰요.

계약(docs/linking-api.md)은 모든 오류를 `{"detail": {"code": "...", "message": "..."}}`로 보내요.
우리 코드가 내는 오류는 이미 이 모양이지만, FastAPI가 직접 내는 오류는 모양이 달랐어요.

    입력 검사 실패(422)  {"detail": [{"loc": [...], "msg": ...}]}  →  {"detail": {"code": "validation_error", ...}}
    없는 주소(404)       {"detail": "Not Found"}                   →  {"detail": {"code": "not_found", ...}}

앱은 `code`로만 화면을 나누고 `message`는 그대로 보여 줘도 되는 안내 문구예요.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import monitoring

logger = logging.getLogger(__name__)

# 우리 코드가 code를 정하지 않은 오류(FastAPI, Starlette가 직접 낸 오류)에 붙이는 code와 문구
DEFAULT_ERRORS: dict[int, tuple[str, str]] = {
    status.HTTP_400_BAD_REQUEST: ("bad_request", "요청을 이해하지 못했어요."),
    status.HTTP_401_UNAUTHORIZED: ("unauthorized", "다시 로그인해 주세요."),
    status.HTTP_403_FORBIDDEN: ("forbidden", "이 요청을 할 수 없어요."),
    status.HTTP_404_NOT_FOUND: ("not_found", "요청한 주소를 찾을 수 없어요."),
    status.HTTP_405_METHOD_NOT_ALLOWED: ("method_not_allowed", "지원하지 않는 요청 방식이에요."),
    status.HTTP_413_CONTENT_TOO_LARGE: ("request_too_large", "보낸 내용이 너무 커요."),
}


def error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"detail": {"code": code, "message": message}}


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if exc.status_code >= 500:
        monitoring.capture(exc)  # 사진 저장소가 멈춘 경우 등 서버 쪽 문제예요(KAN-86). 4xx는 보내지 않아요.
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        body = {"detail": detail}
    else:
        code, message = DEFAULT_ERRORS.get(
            exc.status_code, ("server_error" if exc.status_code >= 500 else "error", "요청을 처리하지 못했어요.")
        )
        body = error_body(code, message)
    return JSONResponse(body, status_code=exc.status_code, headers=getattr(exc, "headers", None))


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # 어느 칸이 틀렸는지만 알려 줘요(예: "body.nickname"). 보낸 값 자체는 개인 정보일 수 있어 응답에 다시 넣지 않아요.
    fields = sorted({".".join(str(part) for part in error.get("loc", ())) for error in exc.errors()})
    body = error_body("validation_error", "입력 값을 다시 확인해 주세요.")
    body["detail"]["fields"] = fields
    return JSONResponse(body, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


async def db_busy_handler(request: Request, exc: Exception) -> JSONResponse:
    # 요청이 몰려 DB 연결 풀이 다 찼거나(PoolTimeoutError) DB 연결이 잠깐 끊긴 경우(OperationalError)예요(KAN-107).
    # 앱이 잠시 뒤 다시 시도할 수 있게 500 대신 503과 Retry-After를 보내요. 예외 메시지는 접속 정보가 섞일 수 있어 종류만 남겨요.
    logger.warning("DB 바쁨 %s %s: %s", request.method, request.url.path, type(exc).__name__)
    monitoring.capture(exc)
    body = error_body("server_busy", "사람이 많아 잠시 느려요. 조금 뒤에 다시 시도해 주세요.")
    return JSONResponse(body, status_code=status.HTTP_503_SERVICE_UNAVAILABLE, headers={"Retry-After": "2"})


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(PoolTimeoutError, db_busy_handler)
    app.add_exception_handler(OperationalError, db_busy_handler)
