"""DB가 바쁠 때 500 대신 503(server_busy)으로 답하는지 확인해요(KAN-107)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.errors import install_error_handlers


def make_client() -> TestClient:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/pool")
    def pool() -> None:
        raise PoolTimeoutError("QueuePool limit reached")

    @app.get("/down")
    def down() -> None:
        raise OperationalError("select 1", {}, Exception("password=secret host=db"))

    return TestClient(app, raise_server_exceptions=False)


def test_pool_timeout_is_503_with_retry_after():
    response = make_client().get("/pool")
    assert response.status_code == 503
    assert response.headers["retry-after"] == "2"
    assert response.json()["detail"]["code"] == "server_busy"


def test_db_connection_error_is_503_without_details(caplog):
    response = make_client().get("/down")
    assert response.status_code == 503
    assert "secret" not in response.text
    assert all("secret" not in r.getMessage() for r in caplog.records)
