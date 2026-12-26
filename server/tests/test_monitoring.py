"""서버 오류 자동 알림(KAN-86): 개인정보가 밖으로 나가지 않는지, 꺼져 있을 때 아무 일도 없는지 확인해요.

진짜 Sentry 대신 보낼 내용을 모아 두는 가짜 전송을 끼워서, 밖으로 나갈 바이트 전체를 검사해요.
"""

import ast
import logging
import sys
from pathlib import Path

import pytest
import sentry_sdk
from fastapi import FastAPI, Header, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sentry_sdk.transport import Transport
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from app import monitoring
from app.config import Settings
from app.errors import install_error_handlers
from app.storage import StorageError

DSN = "https://public@o1.ingest.sentry.io/1"
EMAIL = "minji@example.com"
TOKEN = "share-token-abc123"
PHOTO_URL = "https://example.supabase.co/storage/v1/object/photos/room1/photo1.jpg"
SHOT_TEXT = "성수동 비밀 카페"
SECRETS = (EMAIL, TOKEN, PHOTO_URL, "photo1.jpg", SHOT_TEXT, "bearer-xyz")


class MemoryTransport(Transport):
    def __init__(self) -> None:
        super().__init__()
        self.envelopes = []

    def capture_envelope(self, envelope) -> None:
        self.envelopes.append(envelope)

    @property
    def events(self) -> list[dict]:
        return [event for envelope in self.envelopes if (event := envelope.get_event())]

    @property
    def sent_text(self) -> str:
        # JSON은 한글을 \\uXXXX로 바꿔 적기도 해서 풀어서 비교해요.
        raw = b"".join(envelope.serialize() for envelope in self.envelopes).decode()
        return raw + raw.encode().decode("unicode_escape", errors="ignore")


def settings(dsn: str | None = DSN) -> Settings:
    return Settings(_env_file=None, sentry_dsn=dsn, app_env="test")


@pytest.fixture(autouse=True)
def reset_monitoring():
    monitoring._sent.clear()
    yield
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)
    monitoring._enabled = False
    monitoring._sent.clear()


@pytest.fixture
def sent():
    transport = MemoryTransport()
    assert monitoring.init_monitoring(settings(), "api", transport=transport)
    return transport


class Body(BaseModel):
    email: str
    text: str


@pytest.fixture
def api(sent):
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(monitoring.MonitoringMiddleware)

    @app.post("/s/{token}/boom")
    def boom(token: str, body: Body, q: str, authorization: str = Header()) -> None:
        photo_url = PHOTO_URL  # noqa: F841  지역 변수도 나가면 안 돼요.
        raise ValueError(f"{body.email} {body.text} {token} {PHOTO_URL} {authorization}")

    @app.get("/s/{token}/storage")
    def storage_down(token: str) -> None:
        from fastapi import HTTPException

        try:
            raise StorageError(PHOTO_URL)
        except StorageError as exc:
            raise HTTPException(503, detail={"code": "storage_unavailable", "message": PHOTO_URL}) from exc

    @app.get("/busy/{email}")
    def busy(email: str) -> None:
        raise OperationalError("select 1", {"email": email}, Exception(TOKEN))

    @app.get("/missing")
    def missing(request: Request) -> None:
        from fastapi import HTTPException

        raise HTTPException(404)

    return TestClient(app, raise_server_exceptions=False)


def assert_no_secrets(sent: MemoryTransport) -> None:
    for secret in SECRETS:
        assert secret not in sent.sent_text, secret


def test_unhandled_error_is_sent_with_code_location_but_no_personal_data(api, sent):
    response = api.post(
        f"/s/{TOKEN}/boom?q={EMAIL}",
        json={"email": EMAIL, "text": SHOT_TEXT},
        headers={"Authorization": "bearer-xyz", "Cookie": f"a={TOKEN}"},
    )

    assert response.status_code == 500
    assert len(sent.events) == 1
    event = sent.events[0]
    error = event["exception"]["values"][-1]
    last = error["stacktrace"]["frames"][-1]
    assert error["type"] == "ValueError"
    assert last["function"] == "boom" and last["context_line"].strip().startswith("raise ValueError(")
    assert event["transaction"] == "POST /s/{token}/boom"
    assert event["environment"] == "test" and event["tags"] == {"service": "api"}
    assert not {"request", "user", "breadcrumbs", "contexts", "extra", "server_name", "modules"} & event.keys()
    assert "vars" not in last and "value" not in error
    assert_no_secrets(sent)


def test_handled_server_errors_are_sent_but_client_errors_are_not(api, sent):
    assert api.get(f"/s/{TOKEN}/storage").status_code == 503
    assert api.get(f"/busy/{EMAIL}").status_code == 503
    assert api.get("/missing").status_code == 404
    assert api.post(f"/s/{TOKEN}/boom", json={}).status_code == 422

    types = [[value["type"] for value in event["exception"]["values"]] for event in sent.events]
    assert len(types) == 2
    assert "StorageError" in types[0] and "HTTPException" in types[0]  # 원인까지 이어서 보여요.
    assert "OperationalError" in types[1]
    assert_no_secrets(sent)


def test_db_error_parameters_are_not_sent(sent):
    engine = create_engine("sqlite://")
    with engine.connect() as connection:
        try:
            connection.execute(text("insert into missing values (:nickname)"), {"nickname": EMAIL})
        except Exception as exc:
            assert EMAIL in str(exc)  # 메시지에는 값이 들어 있어요. 그래서 메시지를 빼요.
            monitoring.capture(exc)
    assert len(sent.events) == 1
    frames = [frame for value in sent.events[0]["exception"]["values"] for frame in value["stacktrace"]["frames"]]
    assert not any(frame["in_app"] for frame in frames if "sqlalchemy" in frame["filename"])
    assert_no_secrets(sent)


def test_logged_errors_send_template_only(sent):
    logging.getLogger("app.analysis").error("분석 작업 %s 실패", TOKEN)
    logging.getLogger("app.analysis").warning("경고는 보내지 않아요")
    logging.getLogger("some.library").error(f"failed {PHOTO_URL}")
    try:
        raise RuntimeError(SHOT_TEXT)
    except RuntimeError:
        logging.getLogger("app.push").exception("푸시 알림을 보내지 못했어요 %s", EMAIL, extra={"email": EMAIL})

    messages = [event["logentry"]["message"] for event in sent.events]
    assert messages == ["분석 작업 %s 실패", "라이브러리 오류 로그(some.library)", "푸시 알림을 보내지 못했어요 %s"]
    assert sent.events[2]["exception"]["values"][-1]["type"] == "RuntimeError"
    assert_no_secrets(sent)


def test_scope_data_added_by_someone_is_dropped(sent):
    sentry_sdk.set_user({"email": EMAIL})
    sentry_sdk.set_tag("token", TOKEN)
    sentry_sdk.set_context("photo", {"url": PHOTO_URL})
    sentry_sdk.add_breadcrumb(message=SHOT_TEXT)
    monitoring.capture(ValueError(EMAIL))
    sentry_sdk.get_isolation_scope().clear()

    assert len(sent.events) == 1
    assert_no_secrets(sent)


def test_only_our_code_is_marked_in_app():
    marked = {name: monitoring._clean_frame({"module": name})["in_app"] for name in ("app.photos", "__main__", "sqlalchemy.orm", "apple")}
    assert marked == {"app.photos": True, "__main__": True, "sqlalchemy.orm": False, "apple": False}


def test_same_error_is_limited(sent):
    for _ in range(monitoring.SAME_ERROR_LIMIT + 10):
        logging.getLogger("app.x").error("같은 오류")
    logging.getLogger("app.x").error("다른 오류")

    messages = [event["logentry"]["message"] for event in sent.events]
    assert messages.count("같은 오류") == monitoring.SAME_ERROR_LIMIT
    assert messages.count("다른 오류") == 1


def test_only_error_events_are_sent(api, sent):
    api.get("/missing")
    logging.getLogger("app.x").info("정보 로그")
    assert sent.envelopes == []  # 접속 기록, 성능 기록, 일반 로그는 보내지 않아요.


@pytest.mark.parametrize("dsn", [None, "", "  "])
def test_off_without_dsn(dsn, monkeypatch):
    monkeypatch.setattr(sentry_sdk, "init", lambda **_: pytest.fail("DSN이 없는데 켜졌어요"))
    monkeypatch.setattr(sentry_sdk, "capture_exception", lambda *_: pytest.fail("꺼졌는데 보냈어요"))

    assert monitoring.init_monitoring(settings(dsn), "api") is False
    monitoring.capture(ValueError("x"))


def test_wrong_dsn_does_not_stop_server_or_leak(caplog):
    assert monitoring.init_monitoring(settings("not-a-dsn-secret"), "api") is False
    assert "not-a-dsn-secret" not in caplog.text


def test_tests_never_send_to_real_sentry():
    from app.main import app, monitoring_on

    assert monitoring_on is False
    assert all(item.cls is not monitoring.MonitoringMiddleware for item in app.user_middleware)


def test_release_from_fly_image(monkeypatch):
    monkeypatch.setenv("FLY_IMAGE_REF", "registry.fly.io/our-year-api:deployment-01ABC")
    assert monitoring._release() == "deployment-01ABC"
    monkeypatch.delenv("FLY_IMAGE_REF")
    assert monitoring._release() is None


def test_our_error_logs_use_fixed_templates():
    """error, exception, critical 로그의 첫 인자는 고정 문구여야 해요. f-string이면 값이 Sentry로 나가요."""
    bad = []
    for path in (Path(monitoring.__file__).parent).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("error", "exception", "critical")
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "logger"
                and not (node.args and isinstance(node.args[0], ast.Constant))
            ):
                bad.append(f"{path.name}:{node.lineno}")
    assert bad == []


def test_uncaught_worker_crash_is_sent(sent, capsys):
    try:
        raise RuntimeError(EMAIL)
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    capsys.readouterr()
    assert sent.events[0]["exception"]["values"][-1]["type"] == "RuntimeError"
    assert_no_secrets(sent)
