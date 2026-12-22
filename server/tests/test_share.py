"""회고 공유 링크 테스트(KAN-78). 등장인물과 준비물은 conftest.py, recap_room은 test_closing.py에 있어요."""

import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import share
from app.models import ShareLink, ShareLinkConsent
from tests.test_candidates import analyzed, candidates, confirm, share_all
from tests.test_closing import MINJI_PHONE, WOOKYUNG_PHONE, recap_room, register_phone  # noqa: F401


@pytest.fixture(autouse=True)
def fresh_counter():
    share.reset_miss_counter()
    yield
    share.reset_miss_counter()


def create(client, headers, room):
    return client.post(f"/rooms/{room['id']}/share-links", headers=headers)


def token_of(link):
    return link["url"].rsplit("/", 1)[1]


def test_link_opens_only_after_both_agree(client, recap_room, wookyung, minji):  # noqa: F811
    first = create(client, wookyung, recap_room)
    assert first.status_code == 201
    link = first.json()
    assert link["link_status"] == "pending_consent"
    assert link["created_by_me"] and link["viewer_consented"] and not link["partner_consented"]
    assert link["url"].startswith("http://testserver/s/")
    token = token_of(link)
    assert len(token) >= 43

    assert client.get(f"/s/{token}").status_code == 404  # 민지가 아직 동의하지 않았어요.

    seen = client.get(f"/rooms/{recap_room['id']}/share-links", headers=minji).json()["link"]
    assert seen["link_id"] == link["link_id"] and not seen["viewer_consented"] and seen["partner_consented"]
    agreed = client.put(f"/rooms/{recap_room['id']}/share-links/{link['link_id']}/consent", headers=minji)
    assert agreed.status_code == 200
    assert agreed.json()["link_status"] == "active"

    page = client.get(f"/s/{token}")
    assert page.status_code == 200
    assert "우경 &amp; 민지의 올해" in page.text or "민지 &amp; 우경의 올해" in page.text
    assert "noindex" in page.text
    assert page.headers["cache-control"] == "private, no-store"
    assert 'property="og:image"' in page.text


def test_page_shows_one_photo_each(client, full_room, wookyung, minji, storage):
    """한 순간에 내 사진이 여러 장이어도 사람마다 공개 승인 화면에 보인 첫 장만 열려요(KAN-134)."""
    mine, theirs = analyzed(
        client,
        full_room,
        wookyung,
        minji,
        mine=["2026-12-14T12:00:00+09:00", "2026-12-14T12:02:00+09:00"],
        theirs=["2026-12-14T12:05:00+09:00"],
    )
    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)
    [item] = candidates(client, wookyung, full_room)["items"]
    shown = item["viewer_owned_photos"][0]["photo_id"]  # 앱의 공개 승인 화면이 보여 주는 사진
    assert [p["photo_id"] for p in item["viewer_owned_photos"]] == mine
    for headers in (wookyung, minji):
        assert confirm(client, headers, full_room, item["candidate_id"], "same_moment").status_code == 200
    token = token_of(create(client, wookyung, full_room).json())
    create(client, minji, full_room)

    page = client.get(f"/s/{token}")

    assert re.findall(r'<img src="[^"]*/photos/([^"]+)"', page.text) == [shown, theirs[0]]
    assert client.get(f"/s/{token}/photos/{theirs[0]}").status_code == 200
    assert client.get(f"/s/{token}/photos/{mine[1]}").status_code == 404


def test_same_room_gets_same_link_and_second_post_consents(client, recap_room, wookyung, minji):  # noqa: F811
    link = create(client, wookyung, recap_room).json()
    again = create(client, minji, recap_room)
    assert again.status_code == 200
    assert again.json()["link_id"] == link["link_id"]
    assert again.json()["link_status"] == "active"
    assert create(client, wookyung, recap_room).json()["url"] == link["url"]


def test_photos_follow_the_link(client, recap_room, wookyung, minji, storage):  # noqa: F811
    link = create(client, wookyung, recap_room).json()
    create(client, minji, recap_room)
    token = token_of(link)
    recap = client.get(f"/rooms/{recap_room['id']}/recap", headers=wookyung).json()
    photo_id = recap["items"][0]["photos"][0]["photo_id"]

    photo = client.get(f"/s/{token}/photos/{photo_id}")
    assert photo.status_code == 200
    assert photo.headers["cache-control"] == "private, no-store"
    assert client.get(f"/s/{token}/photos/00000000-0000-0000-0000-000000000000").status_code == 404

    # 누구든 끄면 페이지와 사진이 바로 닫혀요. 다시 만들면 새 주소예요.
    assert client.delete(f"/rooms/{recap_room['id']}/share-links/{link['link_id']}", headers=minji).status_code == 204
    assert client.get(f"/s/{token}").status_code == 404
    assert client.get(f"/s/{token}/photos/{photo_id}").status_code == 404
    assert client.get(f"/rooms/{recap_room['id']}/share-links", headers=wookyung).json() == {"link": None}
    renewed = create(client, wookyung, recap_room).json()
    assert renewed["url"] != link["url"]


def test_withdrawing_visibility_hides_card_from_page(client, recap_room, wookyung, minji):  # noqa: F811
    link = create(client, wookyung, recap_room).json()
    create(client, minji, recap_room)
    for item in candidates(client, minji, recap_room)["items"]:
        client.put(
            f"/rooms/{recap_room['id']}/visibility",
            headers=minji,
            json={"items": [{"candidate_id": item["candidate_id"], "approved": False}]},
        )
    assert client.get(f"/s/{token_of(link)}").status_code == 404  # 회고 카드가 남지 않았어요.


def test_expired_link_is_closed(client, recap_room, wookyung, minji, db_sessionmaker):  # noqa: F811
    link = create(client, wookyung, recap_room).json()
    create(client, minji, recap_room)
    with db_sessionmaker() as session:
        row = session.get(ShareLink, link["link_id"])
        row.expires_at = row.created_at - timedelta(seconds=1)
        session.commit()
    assert client.get(f"/s/{token_of(link)}").status_code == 404
    assert client.get(f"/rooms/{recap_room['id']}/share-links", headers=wookyung).json() == {"link": None}
    consent = client.put(f"/rooms/{recap_room['id']}/share-links/{link['link_id']}/consent", headers=minji)
    assert consent.status_code == 409


def test_needs_recap_and_membership(client, full_room, wookyung, minji, junho, storage):
    analyzed(client, full_room, wookyung, minji)
    response = create(client, wookyung, full_room)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "recap_not_ready"
    assert create(client, junho, full_room).status_code == 403
    assert client.get(f"/rooms/{full_room['id']}/share-links", headers=junho).status_code == 403


def test_outsider_cannot_touch_link(client, recap_room, wookyung, junho):  # noqa: F811
    link = create(client, wookyung, recap_room).json()
    path = f"/rooms/{recap_room['id']}/share-links/{link['link_id']}"
    assert client.delete(path, headers=junho).status_code == 403
    assert client.put(f"{path}/consent", headers=junho).status_code == 403


@pytest.mark.parametrize("how", ["leave", "withdraw"])
def test_leaving_or_withdrawing_deletes_links(client, recap_room, wookyung, minji, db_sessionmaker, auth_admin, how):  # noqa: F811
    link = create(client, wookyung, recap_room).json()
    create(client, minji, recap_room)
    if how == "leave":
        assert client.post(f"/rooms/{recap_room['id']}/leave", headers=minji).status_code == 200
    else:
        assert client.delete("/me", headers=minji).status_code == 200
    assert client.get(f"/s/{token_of(link)}").status_code == 404
    with db_sessionmaker() as session:
        assert session.scalars(select(ShareLink)).all() == []
        assert session.scalars(select(ShareLinkConsent)).all() == []


def test_pushes(client, recap_room, wookyung, minji, push_sender):  # noqa: F811
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)
    push_sender.sent.clear()
    link = create(client, wookyung, recap_room).json()
    assert [(m.type, m.room_id) for _, m in push_sender.sent] == [("share_requested", recap_room["id"])]
    push_sender.sent.clear()
    client.put(f"/rooms/{recap_room['id']}/share-links/{link['link_id']}/consent", headers=minji)
    assert [m.type for _, m in push_sender.sent] == ["share_ready"]


def test_unknown_tokens_get_rate_limited(client):
    for _ in range(share.MISS_LIMIT):
        assert client.get("/s/nope").status_code == 404
    assert client.get("/s/nope").status_code == 429


def test_access_log_hides_token():
    import logging

    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("1.2.3.4", "GET", "/s/secret-token/photos/x", "1.1", 200), None)
    share._HideShareTokens().filter(record)
    assert "secret-token" not in record.getMessage()
