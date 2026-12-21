"""초대 링크 웹 쪽 (KAN-90)."""

from app.config import get_settings


def test_invite_page_opens_without_login(client, room):
    code = room["invite_code"]
    response = client.get(f"/i/{code}")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "우경님이 초대했어요." in response.text
    assert "같은 날 찍은 사진을 모아 함께한 순간을 찾아봐요." in response.text
    assert code in response.text
    assert 'og:title" content="우경님이 초대했어요."' in response.text
    assert get_settings().app_store_url in response.text
    assert response.headers["cache-control"] == "no-store"
    # 버튼 하나로 코드를 복사하고 App Store로 가요. 앱은 이 문구에서 코드를 꺼내요(1.1).
    assert "앱 설치하고 방 들어가기" in response.text
    assert f'data-copy="올해 우리는 초대 코드 {code}"' in response.text
    # 이미 앱이 있으면 앱 스킴으로 바로 열어요.
    assert "앱이 있으면 앱에서 열기" in response.text
    assert f'href="ouryear://invite/{code.replace("-", "")}"' in response.text


def test_invite_page_accepts_code_without_dash(client, room):
    response = client.get(f"/i/{room['invite_code'].replace('-', '').lower()}")
    assert response.status_code == 200


def test_unknown_invite_page_is_404(client):
    response = client.get("/i/ZZZZ-ZZZZ")
    assert response.status_code == 404
    assert "찾을 수 없어요" in response.text


def test_app_site_association_needs_team_id(client):
    assert client.get("/.well-known/apple-app-site-association").status_code == 404


def test_app_site_association(client, monkeypatch):
    monkeypatch.setenv("APPLE_TEAM_ID", "ABCDE12345")
    get_settings.cache_clear()
    response = client.get("/.well-known/apple-app-site-association")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    detail = response.json()["applinks"]["details"][0]
    assert detail["appIDs"] == ["ABCDE12345.com.rewindus.ouryear"]
    assert detail["components"] == [{"/": "/i/*"}]
    get_settings.cache_clear()


def test_invite_pages_are_not_in_api_docs(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/i/{invite_code}" not in paths


def test_invite_page_has_preview_image(client, room):
    response = client.get(f"/i/{room['invite_code']}")
    assert 'og:image" content="http://testserver/og-image.png"' in response.text
    image = client.get("/og-image.png")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"


def test_invite_page_tells_android_it_is_iphone_only(client, room):
    ua = "Mozilla/5.0 (Linux; Android 15; SM-S928N) AppleWebKit/537.36 KAKAOTALK"
    response = client.get(f"/i/{room['invite_code']}", headers={"User-Agent": ua})
    assert response.status_code == 200
    assert "아직 아이폰만 돼요" in response.text
    assert "앱 설치하고 방 들어가기" not in response.text
    assert 'og:image"' in response.text
