"""내년 버킷리스트, 친구 제안, 우리 버킷리스트 (KAN-53)."""

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import BucketItem, BucketProposal, SharedBucketItem, Shot
from tests.helpers import FAKE_PNG, JUNHO
from tests.test_me import MINJI, WOOKYUNG

pytestmark = pytest.mark.usefixtures("storage")


@pytest.fixture(autouse=True)
def leave_queued(monkeypatch):
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def upload_shot(client, headers, key, captured_at="2026-05-02T10:00:00+09:00"):
    response = client.post(
        "/shots",
        headers=headers,
        data={"client_shot_id": key, "consent": "true", "captured_at": captured_at},
        files={"file": ("capture.png", FAKE_PNG, "image/png")},
    )
    assert response.status_code == 201
    return response.json()["shot_id"]


def set_category(db_sessionmaker, shot_id, category):
    with db_sessionmaker.begin() as session:
        session.get(Shot, shot_id).category_id = category


def add_item(client, headers, title, shot_ids=()):
    response = client.post("/bucket/items", headers=headers, json={"title": title, "shot_ids": list(shot_ids)})
    assert response.status_code == 201, response.json()
    return response.json()


def test_item_from_shots_follows_shot_category_and_marks_decision(client, wookyung, db_sessionmaker):
    first = upload_shot(client, wookyung, "a", "2026-04-12T21:03:00+09:00")
    second = upload_shot(client, wookyung, "b", "2026-06-01T09:00:00+09:00")
    set_category(db_sessionmaker, first, "food")
    set_category(db_sessionmaker, second, "food")

    item = add_item(client, wookyung, "  성수동 빵집 투어 ", [second, first])
    assert item["title"] == "성수동 빵집 투어"
    assert item["category_id"] == "food"
    assert item["shot_ids"] == [first, second]
    assert item["saved_count"] == 2
    assert item["first_saved_at"] == "2026-04-12T12:03:00Z"
    assert item["done"] is False
    assert client.get(f"/shots/{first}", headers=wookyung).json()["decision"] == "next_year"

    # 분류가 바뀌면 항목도 따라가요.
    set_category(db_sessionmaker, first, "culture")
    set_category(db_sessionmaker, second, "culture")
    [listed] = client.get("/bucket", headers=wookyung).json()["items"]
    assert listed["category_id"] == "culture"


def test_manual_item_has_no_shots_or_category(client, wookyung):
    item = add_item(client, wookyung, "한강 러닝")
    assert item["shot_ids"] == []
    assert item["category_id"] is None
    assert item["saved_count"] == 0
    assert item["first_saved_at"] is None


def test_item_rejects_other_users_shot_and_reused_shot(client, wookyung, minji):
    mine = upload_shot(client, wookyung, "a")
    theirs = upload_shot(client, minji, "a")
    response = client.post("/bucket/items", headers=wookyung, json={"title": "x", "shot_ids": [theirs]})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "shot_not_found"
    response = client.post("/bucket/items", headers=wookyung, json={"title": "x", "shot_ids": ["not-a-uuid"]})
    assert response.json()["detail"]["code"] == "shot_not_found"

    add_item(client, wookyung, "첫 항목", [mine])
    response = client.post("/bucket/items", headers=wookyung, json={"title": "둘째", "shot_ids": [mine]})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "shot_in_bucket"


def test_empty_title_is_rejected(client, wookyung):
    response = client.post("/bucket/items", headers=wookyung, json={"title": "   "})
    assert response.status_code == 422


def test_patch_and_delete_item(client, wookyung, minji):
    item = add_item(client, wookyung, "재즈 페스티벌")
    url = f"/bucket/items/{item['item_id']}"
    response = client.patch(url, headers=wookyung, json={"done": True, "title": "재즈 페스티벌 가기"})
    assert response.status_code == 200
    assert response.json()["done"] is True
    assert response.json()["title"] == "재즈 페스티벌 가기"
    assert client.patch(url, headers=wookyung, json={"title": None}).status_code == 422
    assert client.patch(url, headers=minji, json={"done": True}).json()["detail"]["code"] == "bucket_item_not_found"

    assert client.delete(url, headers=minji).status_code == 404
    assert client.delete(url, headers=wookyung).status_code == 204
    assert client.get("/bucket", headers=wookyung).json()["items"] == []


def test_friends_are_room_members_only(client, wookyung, minji, junho, full_room):
    friends = client.get("/bucket/friends", headers=wookyung).json()["items"]
    assert [(f["nickname"], f["agreed_count"], f["last_activity"]) for f in friends] == [("민지", 0, None)]
    assert client.get("/bucket/friends", headers=junho).json()["items"] == []

    item = add_item(client, wookyung, "빵집")
    response = client.post("/bucket/proposals", headers=wookyung, json={"friend_id": JUNHO, "item_ids": [item["item_id"]]})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_a_friend"
    assert client.get(f"/bucket/shared/{JUNHO}", headers=wookyung).status_code == 403


def test_proposal_accept_puts_items_in_both_shared_lists(client, wookyung, minji, full_room, db_sessionmaker):
    shot = upload_shot(client, wookyung, "a")
    set_category(db_sessionmaker, shot, "food")
    bread = add_item(client, wookyung, "성수동 빵집 투어", [shot])
    climb = add_item(client, wookyung, "클라이밍 원데이 클래스")
    minji_id = MINJI

    response = client.post(
        "/bucket/proposals",
        headers=wookyung,
        json={"friend_id": minji_id, "item_ids": [bread["item_id"], climb["item_id"]], "message": " 내년에 같이 가자! "},
    )
    assert response.status_code == 201
    proposal = response.json()
    assert proposal["status"] == "pending"
    assert proposal["message"] == "내년에 같이 가자!"
    assert [i["title"] for i in proposal["items"]] == ["성수동 빵집 투어", "클라이밍 원데이 클래스"]

    # 같은 항목을 다시 보내면 새로 만들지 않아요.
    again = client.post("/bucket/proposals", headers=wookyung, json={"friend_id": minji_id, "item_ids": [bread["item_id"]]})
    assert again.status_code == 200
    assert again.json()["proposal_id"] == proposal["proposal_id"]

    [summary] = client.get("/bucket/friends", headers=wookyung).json()["items"]
    assert summary["waiting_count"] == 2
    assert summary["last_activity"] == "i_proposed"
    [incoming] = client.get("/bucket/friends", headers=minji).json()["items"]
    assert incoming["incoming_proposal_count"] == 1
    assert incoming["last_activity"] == "friend_proposed"
    shared = client.get(f"/bucket/shared/{WOOKYUNG}", headers=minji).json()
    assert shared["incoming"] == [
        {"proposal_id": proposal["proposal_id"], "titles": ["성수동 빵집 투어", "클라이밍 원데이 클래스"], "message": "내년에 같이 가자!"}
    ]

    answer_url = f"/bucket/proposals/{proposal['proposal_id']}/response"
    assert client.post(answer_url, headers=wookyung, json={"response": "accept"}).json()["detail"]["code"] == (
        "not_proposal_recipient"
    )
    assert client.post(answer_url, headers=minji, json={"response": "maybe"}).json()["detail"]["code"] == "invalid_value"
    assert client.post(answer_url, headers=minji, json={"response": "later"}).json()["status"] == "later"
    accepted = client.post(answer_url, headers=minji, json={"response": "accept"})
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"

    mine = client.get(f"/bucket/shared/{minji_id}", headers=wookyung).json()
    assert [(i["title"], i["reason"], i["category_id"]) for i in mine["items"]] == [
        ("성수동 빵집 투어", "proposed", "food"),
        ("클라이밍 원데이 클래스", "proposed", None),
    ]
    assert mine["waiting"] == []
    [summary] = client.get("/bucket/friends", headers=wookyung).json()["items"]
    assert (summary["agreed_count"], summary["waiting_count"], summary["last_activity"]) == (2, 0, "friend_responded")

    # 다 들어간 항목은 다시 제안할 수 없어요.
    response = client.post("/bucket/proposals", headers=wookyung, json={"friend_id": minji_id, "item_ids": [climb["item_id"]]})
    assert response.status_code == 409


def test_both_saved_and_done_marks_are_per_person(client, wookyung, minji, full_room):
    add_item(client, wookyung, "재즈 페스티벌 가기")
    add_item(client, minji, "재즈페스티벌 가기!")
    add_item(client, minji, "혼자 하는 것")

    [summary] = client.get("/bucket/friends", headers=wookyung).json()["items"]
    assert (summary["agreed_count"], summary["both_saved_count"]) == (1, 1)

    shared = client.get(f"/bucket/shared/{MINJI}", headers=wookyung).json()
    [item] = shared["items"]
    assert (item["reason"], item["done_by_me"], item["done_by_friend"]) == ("both_saved", False, False)

    url = f"/bucket/shared/{WOOKYUNG}/items/{item['shared_item_id']}"
    response = client.patch(url, headers=minji, json={"done": True})
    assert response.status_code == 200
    assert response.json()["done_by_me"] is True
    [mine] = client.get(f"/bucket/shared/{MINJI}", headers=wookyung).json()["items"]
    assert (mine["done_by_me"], mine["done_by_friend"]) == (False, True)

    # 친구가 맞지만 남의 우리 버킷 항목 ID는 404예요.
    assert client.patch(f"/bucket/shared/{WOOKYUNG}/items/{WOOKYUNG}", headers=minji, json={"done": True}).status_code == 404


def test_deleting_item_drops_emptied_proposal_but_keeps_shared(client, wookyung, minji, full_room, db_sessionmaker):
    item = add_item(client, wookyung, "빵집")
    response = client.post("/bucket/proposals", headers=wookyung, json={"friend_id": MINJI, "item_ids": [item["item_id"]]})
    assert response.status_code == 201
    assert client.delete(f"/bucket/items/{item['item_id']}", headers=wookyung).status_code == 204
    with db_sessionmaker() as session:
        assert session.scalar(select(func.count()).select_from(BucketProposal)) == 0


def test_account_deletion_removes_bucket_rows(client, wookyung, minji, full_room, auth_admin, apple, db_sessionmaker):
    add_item(client, wookyung, "같이 할 것")
    add_item(client, minji, "같이 할 것")
    client.get("/bucket/friends", headers=wookyung)
    proposal_item = add_item(client, wookyung, "제안할 것")
    client.post("/bucket/proposals", headers=wookyung, json={"friend_id": MINJI, "item_ids": [proposal_item["item_id"]]})

    assert client.request("DELETE", "/me", headers=wookyung).status_code == 200
    with db_sessionmaker() as session:
        assert session.scalar(select(func.count()).select_from(SharedBucketItem)) == 0
        assert session.scalar(select(func.count()).select_from(BucketProposal)) == 0
        assert session.scalars(select(BucketItem.title)).all() == ["같이 할 것"]  # 민지 것만 남아요.
