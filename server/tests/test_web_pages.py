"""약관과 개인정보 처리방침 웹페이지 (KAN-70)."""

import pytest

from app.me import CURRENT_POLICY_VERSION


@pytest.mark.parametrize(("path", "title"), [("/terms", "이용약관"), ("/privacy", "개인정보 처리방침")])
def test_policy_pages_open_without_login(client, path, title):
    response = client.get(path)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert f"<h1>{title}</h1>" in response.text
    assert f"버전 {CURRENT_POLICY_VERSION}" in response.text
    assert "rewindus.team@gmail.com" in response.text


def test_support_page(client):
    response = client.get("/support")
    assert response.status_code == 200
    assert "rewindus.team@gmail.com" in response.text


def test_policy_pages_are_not_in_api_docs(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert "/terms" not in paths
    assert "/privacy" not in paths
