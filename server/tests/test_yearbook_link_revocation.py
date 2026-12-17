"""두 계정에서 이어북에 쓰는 회고 사진의 공개를 철회하는 흐름."""

from tests.test_candidates import analyzed, candidates, confirm, preview, set_visibility, share_all

def test_two_account_revoke(client, full_room, wookyung, minji, storage):
    times_a = ["2026-11-17T12:00:00+09:00", "2026-12-04T12:00:00+09:00"]
    times_b = ["2026-11-17T12:02:00+09:00", "2026-12-04T12:02:00+09:00"]
    a_ids, b_ids = analyzed(client, full_room, wookyung, minji, mine=times_a, theirs=times_b)
    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)
    by_month = {item["event_date"][5:7]: item["candidate_id"] for item in candidates(client, wookyung, full_room)["items"]}
    assert set(by_month) == {"11", "12"}
    room_url = f"/rooms/{full_room['id']}"
    for candidate in by_month.values():
        assert confirm(client, wookyung, full_room, candidate, "same_moment").status_code == 200
        assert confirm(client, minji, full_room, candidate, "same_moment").status_code == 200

    def snapshot():
        room = client.get(room_url, headers=wookyung)
        assert room.status_code == 200
        recap = client.get(f"{room_url}/recap", headers=wookyung)
        return {"room": room.json(), "candidates": candidates(client, wookyung, full_room),
                "recap": recap.json(), "recapStatus": recap.status_code}

    before = snapshot()
    assert {item["candidate_id"] for item in before["recap"]["items"]} == set(by_month.values())
    assert preview(client, wookyung, full_room, b_ids[1]).status_code == 200

    assert set_visibility(client, minji, full_room, **{by_month["12"]: False}).status_code == 200
    after_one = snapshot()
    assert after_one["recapStatus"] == 200
    assert [item["candidate_id"] for item in after_one["recap"]["items"]] == [by_month["11"]]
    assert preview(client, wookyung, full_room, b_ids[1]).status_code == 404
    assert preview(client, wookyung, full_room, b_ids[0]).status_code == 200
    assert preview(client, wookyung, full_room, a_ids[1]).status_code == 200

    assert set_visibility(client, minji, full_room, **{by_month["11"]: False}).status_code == 200
    after_all = snapshot()
    assert after_all["room"]["status"] == "no_candidates"
    assert after_all["recapStatus"] == 409
    assert after_all["candidates"]["items"] == []
