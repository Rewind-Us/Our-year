"""내 정보 「올린 사진 모두 삭제」 테스트(KAN-52, 12/10 대흠 결정).

규칙: 내가 올린 사진만 지우고 나는 앨범에 남아요. 친구 사진은 그대로예요. 친구에게 푸시는 안 가요.
두 사람이 모두 맞다고 한 회고 카드는 친구 사진만으로 남고, 아니면 앨범이 다시 사진 고르기로 돌아가요.
등장인물은 conftest.py: 우경(방장), 민지(친구), 준호(방 밖).
"""

from app.models import (
    AnalysisConsent,
    Candidate,
    Job,
    Photo,
    RoomMember,
    Shot,
    Submission,
)
from tests import test_closing
from tests.helpers import JUNHO
from tests.test_closing import count, read_room
from tests.test_me import MINJI, WOOKYUNG
from tests.test_photos import submit, upload_many
from tests.test_shots import upload as upload_shot

# 방 나가기 테스트의 방 준비(분석 끝난 방, 회고 카드가 있는 방)를 그대로 써요.
busy_room = test_closing.busy_room
recap_room = test_closing.recap_room


def delete_my_photos(client, headers):
    response = client.delete("/me/photos", headers=headers)
    assert response.status_code == 200, response.json()
    return response.json()


def test_before_analysis_resets_only_my_submission(client, full_room, wookyung, minji, storage, db_sessionmaker):
    upload_many(client, minji, full_room, ["2026-03-01T10:00:00Z", "2026-04-01T10:00:00Z"])
    mine = upload_many(client, wookyung, full_room, ["2026-03-01T10:05:00Z"])
    assert submit(client, wookyung, full_room, mine).status_code == 200

    assert delete_my_photos(client, wookyung) == {"deleted_photos": 1, "rooms": 1}

    assert count(db_sessionmaker, Photo, user_id=WOOKYUNG) == 0
    assert count(db_sessionmaker, Photo, user_id=MINJI) == 2
    assert len(storage.files) == 2
    for model in (Submission, AnalysisConsent):
        assert count(db_sessionmaker, model, user_id=WOOKYUNG) == 0, model.__tablename__
    room = read_room(client, wookyung, full_room)
    assert room["status"] == "awaiting_submission"
    assert room["partner_left"] is False
    assert len(room["members"]) == 2
    assert count(db_sessionmaker, RoomMember, user_id=WOOKYUNG) == 1


def test_after_analysis_unfinished_goes_back_to_picking(
    client,
    busy_room,
    wookyung,
    minji,
    storage,
    db_sessionmaker,
    push_sender,
):
    minji_photos = count(db_sessionmaker, Photo, user_id=MINJI)
    before = read_room(client, wookyung, busy_room)

    result = delete_my_photos(client, wookyung)

    assert result["rooms"] == 1 and result["deleted_photos"] > 0
    assert len(storage.files) == minji_photos
    assert count(db_sessionmaker, Candidate) == 0
    assert count(db_sessionmaker, Job) == 0
    room = read_room(client, wookyung, busy_room)
    assert room["status"] == "awaiting_submission"
    assert room["round"] == before["round"] + 1
    assert room["partner_left"] is False
    statuses = {m["is_me"]: m["submission_status"] for m in room["members"]}
    assert statuses == {True: "pending", False: "submitted"}
    assert push_sender.sent == []

    # 다시 골라서 내면 친구의 기존 사진과 새로 분석해요.
    again = upload_many(client, wookyung, busy_room, ["2026-03-01T10:05:00Z"])
    assert submit(client, wookyung, busy_room, again).status_code == 200
    assert read_room(client, wookyung, busy_room)["status"] != "awaiting_submission"


def test_confirmed_cards_keep_friend_photos(client, recap_room, wookyung, minji, storage):
    before = client.get(f"/rooms/{recap_room['id']}/recap", headers=minji).json()["items"]

    delete_my_photos(client, wookyung)

    room = read_room(client, minji, recap_room)
    assert (room["status"], room["partner_left"]) == ("recap_ready", False)
    after = client.get(f"/rooms/{recap_room['id']}/recap", headers=minji).json()["items"]
    assert [i["candidate_id"] for i in after] == [i["candidate_id"] for i in before]
    for item in after:
        assert item["photos"] and all(photo["user_id"] == MINJI for photo in item["photos"])
    # 나도 앨범에 남아 카드를 볼 수 있어요.
    mine = client.get(f"/rooms/{recap_room['id']}/recap", headers=wookyung)
    assert mine.status_code == 200 and len(mine.json()["items"]) == len(after)


def test_album_where_friend_left_becomes_empty(client, recap_room, wookyung, minji, storage):
    client.post(f"/rooms/{recap_room['id']}/leave", headers=minji)

    delete_my_photos(client, wookyung)

    room = read_room(client, wookyung, recap_room)
    assert (room["status"], room["partner_left"]) == ("no_candidates", True)
    assert storage.files == {}


def test_captures_and_other_users_are_untouched(client, busy_room, wookyung, minji, junho, storage, db_sessionmaker):
    other = client.post("/rooms", headers=junho).json()
    upload_many(client, junho, other, ["2026-05-01T10:00:00Z"])
    assert upload_shot(client, wookyung).status_code == 201

    delete_my_photos(client, wookyung)

    assert count(db_sessionmaker, Photo, user_id=MINJI) > 0
    assert count(db_sessionmaker, Photo, user_id=JUNHO) == 1
    assert count(db_sessionmaker, Shot, user_id=WOOKYUNG) == 1


def test_twice_and_new_user_are_fine(client, busy_room, wookyung, junho, storage):
    delete_my_photos(client, wookyung)
    assert delete_my_photos(client, wookyung) == {"deleted_photos": 0, "rooms": 0}
    assert delete_my_photos(client, junho) == {"deleted_photos": 0, "rooms": 0}


def test_storage_failure_deletes_nothing(client, busy_room, wookyung, storage, db_sessionmaker):
    storage.fail_delete = True

    response = client.delete("/me/photos", headers=wookyung)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_unavailable"
    assert count(db_sessionmaker, Photo) == 5
    assert count(db_sessionmaker, Candidate) > 0


def test_needs_login(client):
    assert client.delete("/me/photos").status_code == 401
