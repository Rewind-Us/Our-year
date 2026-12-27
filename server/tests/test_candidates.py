"""공개 승인, 같은 순간 확인, 회고, 미리보기 테스트(KAN-41).

등장인물과 준비물은 conftest.py에 있어요. 우경과 민지가 같은 날 사진을 내면 가짜 분석이 후보를 만들어요(app/analysis.py). 준호는 방 밖의 사람이에요.
사진은 파일 구조만 맞춘 가짜 바이트이고, 진짜 Storage 대신 메모리 저장소를 써요.
"""

import json
from io import BytesIO

import pytest
from PIL import Image

from tests.helpers import JFIF, SOS, jpeg_segment
from tests.test_me import MINJI, WOOKYUNG
from tests.test_photos import submit, upload, upload_many

# 같은 순간 두 개(12/14 점심, 12/24 저녁)와 겹치지 않는 사진 하나
WOOKYUNG_TIMES = ["2026-12-14T12:00:00+09:00", "2026-12-24T19:00:00+09:00", "2026-03-01T09:00:00+09:00"]
MINJI_TIMES = ["2026-12-14T12:05:00+09:00", "2026-12-24T19:20:00+09:00"]


def analyzed(client, room, wookyung, minji, mine=WOOKYUNG_TIMES, theirs=MINJI_TIMES):
    """두 사람이 사진을 내고 가짜 분석이 끝난 방. (우경 사진 ID 목록, 민지 사진 ID 목록)을 돌려줘요."""
    my_ids = upload_many(client, wookyung, room, mine)
    their_ids = upload_many(client, minji, room, theirs)
    assert submit(client, wookyung, room, my_ids).status_code == 200
    assert submit(client, minji, room, their_ids).status_code == 200
    return my_ids, their_ids


def candidates(client, headers, room):
    response = client.get(f"/rooms/{room['id']}/candidates", headers=headers)
    assert response.status_code == 200, response.json()
    return response.json()


def set_visibility(client, headers, room, **approved):
    items = [{"candidate_id": cid, "approved": value} for cid, value in approved.items()]
    return client.put(f"/rooms/{room['id']}/visibility", headers=headers, json={"items": items})


def share_all(client, headers, room, approved=True):
    ids = [item["candidate_id"] for item in candidates(client, headers, room)["items"]]
    response = set_visibility(client, headers, room, **dict.fromkeys(ids, approved))
    assert response.status_code == 200, response.json()
    return response.json()


def confirm(client, headers, room, candidate_id, decision):
    return client.put(
        f"/rooms/{room['id']}/candidates/{candidate_id}/confirmation", headers=headers, json={"decision": decision}
    )


def room_status(client, headers, room):
    return client.get(f"/rooms/{room['id']}", headers=headers).json()["status"]


def preview(client, headers, room, photo_id):
    return client.get(f"/rooms/{room['id']}/photos/{photo_id}/preview", headers=headers)


# --- 후보 목록 ---


def test_analysis_makes_candidates_newest_first(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji)

    body = candidates(client, wookyung, full_room)

    assert room_status(client, wookyung, full_room) == "reviewing"
    assert body["room_id"] == full_room["id"] and body["round"] == 1
    assert [item["event_date"] for item in body["items"]] == ["2026-12-24", "2026-12-14"]
    first = body["items"][0]
    assert first["candidate_status"] == "awaiting_visibility"
    assert first["match"] is None  # 가짜 분석은 장면 종류를 몰라요.
    assert (first["viewer_visibility"], first["partner_visibility"]) == ("pending", "pending")
    assert (first["viewer_confirmation"], first["partner_confirmation"]) == ("pending", "pending")
    assert first["exclusion_reason"] is None


def test_before_sharing_friend_photos_are_not_in_response(client, full_room, wookyung, minji, storage):
    my_ids, their_ids = analyzed(client, full_room, wookyung, minji)

    body = candidates(client, wookyung, full_room)

    item = body["items"][1]  # 12/14 점심
    assert [p["photo_id"] for p in item["viewer_owned_photos"]] == [my_ids[0]]
    assert item["viewer_owned_photos"][0]["preview_url"] == f"/rooms/{full_room['id']}/photos/{my_ids[0]}/preview"
    assert item["photos"] == []
    # 친구 사진 ID는 응답 어디에도 없어요(촬영 시각도).
    text = json.dumps(body)
    assert all(photo_id not in text for photo_id in their_ids)
    assert "03:05:00" not in text  # 민지 12:05 KST = 03:05 UTC


def test_analysis_keeps_two_per_month_up_to_24(client, full_room, wookyung, minji, storage):
    """1~12월 달마다 같이 보낸 날이 3번씩(36개) 있으면, 달마다 시각 차이가 작은 2개씩 24개가 남아요(KAN-42)."""
    days = [f"2026-{month:02d}-{day:02d}" for month in range(1, 13) for day in (1, 2, 3)]
    gaps = {1: 3, 2: 1, 3: 2}  # 날짜(일)마다 민지 사진의 시각 차이(분). 2일 → 3일 → 1일 순으로 좋아요.
    analyzed(
        client,
        full_room,
        wookyung,
        minji,
        mine=[f"{day}T12:00:00+09:00" for day in days],
        theirs=[f"{day}T12:0{gaps[int(day[-2:])]}:00+09:00" for day in days],
    )
    dates = [item["event_date"] for item in candidates(client, wookyung, full_room)["items"]]
    assert len(dates) == 24
    expected = [f"2026-{month:02d}-{day:02d}" for month in range(1, 13) for day in (2, 3)]
    assert dates == sorted(expected, reverse=True)  # 최근 날짜부터


def test_photos_outside_target_year_are_not_analyzed(client, full_room, wookyung, minji, storage):
    """2026년(한국 시각) 밖에서 찍은 사진은 분석에서 빠져요. 경계는 한국 날짜로 봐요."""
    analyzed(
        client,
        full_room,
        wookyung,
        minji,
        # 2025-12-31 밤, 2026-12-31 밤, 2027-01-01 새벽(UTC로는 2026-12-31)
        mine=["2025-12-31T23:40:00+09:00", "2026-12-31T23:40:00+09:00", "2027-01-01T00:10:00+09:00"],
        theirs=["2025-12-31T23:45:00+09:00", "2026-12-31T23:45:00+09:00", "2027-01-01T00:15:00+09:00"],
    )
    assert [item["event_date"] for item in candidates(client, wookyung, full_room)["items"]] == ["2026-12-31"]


def test_only_outside_target_year_is_no_candidates(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji, mine=["2025-06-01T12:00:00+09:00"], theirs=["2025-06-01T12:05:00+09:00"])
    assert room_status(client, wookyung, full_room) == "no_candidates"


def test_event_date_uses_korean_date(client, full_room, wookyung, minji, storage):
    # 12/15 00:10 KST는 UTC로 12/14 15:10이에요. 날짜는 한국 날짜로 보여요.
    analyzed(client, full_room, wookyung, minji, mine=["2026-12-15T00:10:00+09:00"], theirs=["2026-12-14T15:12:00Z"])
    assert candidates(client, minji, full_room)["items"][0]["event_date"] == "2026-12-15"


def test_candidates_before_analysis_is_empty(client, full_room, wookyung, storage):
    assert candidates(client, wookyung, full_room)["items"] == []


# --- 공개 승인 ---


def test_both_share_then_photos_appear(client, full_room, wookyung, minji, storage):
    my_ids, their_ids = analyzed(client, full_room, wookyung, minji)

    after_mine = share_all(client, wookyung, full_room)
    assert {item["candidate_status"] for item in after_mine["items"]} == {"awaiting_visibility"}
    assert {item["viewer_visibility"] for item in after_mine["items"]} == {"approved"}
    assert all(item["photos"] == [] for item in after_mine["items"])
    assert candidates(client, minji, full_room)["items"][0]["partner_visibility"] == "approved"

    body = share_all(client, minji, full_room)

    lunch = body["items"][1]
    assert lunch["candidate_status"] == "awaiting_confirmation"
    assert [(p["user_id"], p["photo_id"]) for p in lunch["photos"]] == [(WOOKYUNG, my_ids[0]), (MINJI, their_ids[0])]
    assert lunch["photos"][1]["captured_at"].startswith("2026-12-14T03:05:00")
    assert room_status(client, wookyung, full_room) == "reviewing"


def test_declined_candidate_is_hidden_from_friend(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji)
    items = candidates(client, wookyung, full_room)["items"]
    dinner, lunch = items[0]["candidate_id"], items[1]["candidate_id"]

    response = set_visibility(client, wookyung, full_room, **{dinner: False, lunch: True})

    assert response.status_code == 200
    mine = {item["candidate_id"]: item for item in response.json()["items"]}
    assert mine[dinner]["candidate_status"] == "excluded"
    assert mine[dinner]["exclusion_reason"] == "not_shared"
    assert mine[dinner]["viewer_visibility"] == "declined"
    # 민지에게는 저녁 후보가 아예 없어요.
    assert [item["candidate_id"] for item in candidates(client, minji, full_room)["items"]] == [lunch]
    # 민지가 숨은 후보에 답하려 해도 없는 후보예요.
    assert set_visibility(client, minji, full_room, **{dinner: True}).json()["detail"]["code"] == "candidate_not_found"


def test_visibility_only_changes_listed_candidates(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji)
    lunch = candidates(client, wookyung, full_room)["items"][1]["candidate_id"]

    body = set_visibility(client, wookyung, full_room, **{lunch: True}).json()

    assert [item["viewer_visibility"] for item in body["items"]] == ["pending", "approved"]


def test_same_visibility_twice_is_same_result(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji)
    first = share_all(client, wookyung, full_room)
    assert share_all(client, wookyung, full_room) == first


def test_visibility_errors(client, full_room, wookyung, minji, storage):
    # 분석 전에는 공개를 정할 수 없어요.
    assert set_visibility(client, wookyung, full_room).json()["detail"]["code"] == "invalid_room_state"
    analyzed(client, full_room, wookyung, minji)
    lunch = candidates(client, wookyung, full_room)["items"][1]["candidate_id"]

    unknown = set_visibility(client, wookyung, full_room, **{"7b0e5a8e-0000-4000-8000-000000000000": True})
    assert (unknown.status_code, unknown.json()["detail"]["code"]) == (404, "candidate_not_found")
    bad_id = set_visibility(client, wookyung, full_room, **{"not-an-id": True})
    assert bad_id.status_code == 404
    conflicting = client.put(
        f"/rooms/{full_room['id']}/visibility",
        headers=wookyung,
        json={"items": [{"candidate_id": lunch, "approved": True}, {"candidate_id": lunch, "approved": False}]},
    )
    assert (conflicting.status_code, conflicting.json()["detail"]["code"]) == (422, "validation_error")


# --- 같은 순간 확인 ---


def test_both_same_moment_makes_recap(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji)
    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)
    dinner, lunch = (item["candidate_id"] for item in candidates(client, wookyung, full_room)["items"])

    first = confirm(client, wookyung, full_room, lunch, "same_moment")
    assert first.status_code == 200
    assert first.json()["viewer_confirmation"] == "same_moment"
    assert first.json()["candidate_status"] == "awaiting_confirmation"
    # 민지는 우경의 답을 볼 수 있어요.
    assert candidates(client, minji, full_room)["items"][1]["partner_confirmation"] == "same_moment"

    done = confirm(client, minji, full_room, lunch, "same_moment").json()
    assert done["candidate_status"] == "confirmed"
    assert room_status(client, minji, full_room) == "reviewing"  # 저녁 후보가 남았어요.
    assert client.get(f"/rooms/{full_room['id']}/recap", headers=minji).json()["detail"]["code"] == "recap_not_ready"

    confirm(client, wookyung, full_room, dinner, "different_moment")
    excluded = confirm(client, minji, full_room, dinner, "same_moment")
    assert excluded.status_code == 409  # 우경이 이미 아니에요라고 해서 후보가 빠졌어요.
    assert excluded.json()["detail"]["code"] == "invalid_candidate_state"

    assert room_status(client, wookyung, full_room) == "recap_ready"
    recap = client.get(f"/rooms/{full_room['id']}/recap", headers=wookyung).json()
    assert recap["round"] == 1
    assert [item["candidate_id"] for item in recap["items"]] == [lunch]
    assert {p["user_id"] for p in recap["items"][0]["photos"]} == {WOOKYUNG, MINJI}


def test_all_different_moment_is_no_candidates(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji)
    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)

    for item in candidates(client, wookyung, full_room)["items"]:
        assert confirm(client, wookyung, full_room, item["candidate_id"], "different_moment").status_code == 200

    items = candidates(client, minji, full_room)["items"]
    assert {(i["candidate_status"], i["exclusion_reason"]) for i in items} == {("excluded", "different_moment")}
    assert room_status(client, minji, full_room) == "no_candidates"
    assert client.get(f"/rooms/{full_room['id']}/recap", headers=minji).status_code == 409


def test_confirmation_rules(client, full_room, wookyung, minji, storage):
    analyzed(client, full_room, wookyung, minji)
    lunch = candidates(client, wookyung, full_room)["items"][1]["candidate_id"]

    # 두 사람이 모두 공개하기 전에는 확인할 수 없어요.
    early = confirm(client, wookyung, full_room, lunch, "same_moment")
    assert (early.status_code, early.json()["detail"]["code"]) == (409, "invalid_candidate_state")

    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)
    # 친구가 답하기 전에는 바꿀 수 있어요.
    assert confirm(client, wookyung, full_room, lunch, "different_moment").status_code == 200
    assert confirm(client, wookyung, full_room, lunch, "same_moment").json()["viewer_confirmation"] == "same_moment"
    assert confirm(client, minji, full_room, lunch, "same_moment").status_code == 200

    # 두 사람 답이 정해진 뒤: 같은 답 다시 보내기는 그대로, 다른 답은 409.
    assert confirm(client, minji, full_room, lunch, "same_moment").status_code == 200
    closed = confirm(client, minji, full_room, lunch, "different_moment")
    assert (closed.status_code, closed.json()["detail"]["code"]) == (409, "confirmation_closed")

    wrong = confirm(client, wookyung, full_room, "7b0e5a8e-0000-4000-8000-000000000000", "same_moment")
    assert (wrong.status_code, wrong.json()["detail"]["code"]) == (404, "candidate_not_found")
    invalid = client.put(
        f"/rooms/{full_room['id']}/candidates/{lunch}/confirmation", headers=wookyung, json={"decision": "maybe"}
    )
    assert invalid.status_code == 422


# --- 공개 거두기와 다시 공개 ---


def test_withdraw_after_recap_and_share_again(client, full_room, wookyung, minji, storage):
    my_ids, _ = analyzed(
        client, full_room, wookyung, minji, mine=["2026-12-14T12:00:00+09:00"], theirs=["2026-12-14T12:05:00+09:00"]
    )
    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)
    lunch = candidates(client, wookyung, full_room)["items"][0]["candidate_id"]
    confirm(client, wookyung, full_room, lunch, "same_moment")
    confirm(client, minji, full_room, lunch, "same_moment")
    assert room_status(client, wookyung, full_room) == "recap_ready"
    assert preview(client, minji, full_room, my_ids[0]).status_code == 200

    # 우경이 회고가 나온 뒤 공개를 거둬요.
    set_visibility(client, wookyung, full_room, **{lunch: False})

    assert candidates(client, minji, full_room)["items"] == []
    assert room_status(client, minji, full_room) == "no_candidates"
    assert client.get(f"/rooms/{full_room['id']}/recap", headers=minji).status_code == 409
    assert preview(client, minji, full_room, my_ids[0]).status_code == 404  # 미리보기도 바로 막혀요.

    # 다시 공개하면 두 사람의 답이 그대로라 바로 회고에 돌아와요.
    body = set_visibility(client, wookyung, full_room, **{lunch: True}).json()
    assert body["items"][0]["candidate_status"] == "confirmed"
    assert room_status(client, minji, full_room) == "recap_ready"


# --- 미리보기 ---


def test_preview_follows_sharing(client, full_room, wookyung, minji, storage):
    my_ids, their_ids = analyzed(client, full_room, wookyung, minji)

    mine = preview(client, wookyung, full_room, my_ids[2])  # 후보에 없는 내 사진도 나는 볼 수 있어요.
    assert mine.status_code == 200
    assert mine.headers["content-type"] == "image/jpeg"
    assert mine.headers["cache-control"] == "private, no-store"

    hidden = preview(client, wookyung, full_room, their_ids[0])
    assert (hidden.status_code, hidden.json()["detail"]["code"]) == (404, "photo_not_found")

    lunch = candidates(client, wookyung, full_room)["items"][1]["candidate_id"]
    set_visibility(client, wookyung, full_room, **{lunch: True})
    set_visibility(client, minji, full_room, **{lunch: True})

    assert preview(client, wookyung, full_room, their_ids[0]).status_code == 200
    assert preview(client, wookyung, full_room, their_ids[1]).status_code == 404  # 저녁 후보는 아직 공개 전
    assert preview(client, minji, full_room, my_ids[2]).status_code == 404  # 후보에 없는 친구 사진


def test_preview_width_returns_small_photo_with_same_access(client, full_room, wookyung, minji, storage):
    """KAN-144: 작은 칸에는 줄인 사진을 받아요. 볼 수 없는 사진은 width를 붙여도 404예요."""
    with BytesIO() as out, Image.new("RGB", (900, 1200), "white") as image:
        image.save(out, "JPEG")
        photo_id = upload(client, wookyung, full_room, client_photo_id="IMG_BIG", data=out.getvalue()).json()["photo_id"]
    path = f"/rooms/{full_room['id']}/photos/{photo_id}/preview"

    small = client.get(path, headers=wookyung, params={"width": 480})
    assert small.headers["cache-control"] == "private, no-store"
    with Image.open(BytesIO(small.content)) as image:
        assert max(image.size) == 480
    with Image.open(BytesIO(client.get(path, headers=wookyung).content)) as image:
        assert image.size == (900, 1200)
    assert client.get(path, headers=wookyung, params={"width": 10}).status_code == 422
    assert client.get(path, headers=minji, params={"width": 480}).status_code == 404


def test_uploaded_photo_has_no_exif(client, full_room, wookyung, minji, storage):
    """EXIF(위치 자리 표시 글자)가 든 사진을 올려도, 저장되고 친구에게 나가는 파일에는 없어요."""
    secret = b"GPS-SECRET"
    with_exif = b"\xff\xd8" + JFIF + jpeg_segment(0xE1, b"Exif\x00\x00" + secret) + SOS + b"0" * 10 + b"\xff\xd9"
    photo_id = upload(client, wookyung, full_room, client_photo_id="IMG_EXIF", data=with_exif).json()["photo_id"]
    their_id = upload_many(client, minji, full_room, ["2026-12-14T10:25:00+09:00"])[0]
    submit(client, wookyung, full_room, [photo_id])
    submit(client, minji, full_room, [their_id])
    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)

    response = preview(client, minji, full_room, photo_id)

    assert response.status_code == 200
    assert secret not in response.content
    assert all(secret not in data for data, _ in storage.files.values())


def test_preview_unknown_photo(client, full_room, wookyung, storage):
    response = preview(client, wookyung, full_room, "7b0e5a8e-0000-4000-8000-000000000000")
    assert response.status_code == 404


# --- 방 밖의 사람 ---


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "candidates", None),
        ("put", "visibility", {"items": []}),
        ("put", "candidates/{cid}/confirmation", {"decision": "same_moment"}),
        ("get", "recap", None),
        ("get", "photos/{pid}/preview", None),
    ],
)
def test_outsider_is_403_everywhere(client, full_room, wookyung, minji, junho, storage, method, path, body):
    my_ids, _ = analyzed(client, full_room, wookyung, minji)
    cid = candidates(client, wookyung, full_room)["items"][0]["candidate_id"]
    url = f"/rooms/{full_room['id']}/" + path.format(cid=cid, pid=my_ids[0])

    response = client.request(method.upper(), url, headers=junho, json=body)

    assert (response.status_code, response.json()["detail"]["code"]) == (403, "not_room_member")
