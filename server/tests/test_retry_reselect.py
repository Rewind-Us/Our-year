"""다시 시도와 다시 고르기 테스트(KAN-41).

등장인물과 준비물은 conftest.py에 있어요. 우경과 민지가 사진을 내고, 분석이 실패하거나 후보가 없을 때 이어 가요.
"""

from sqlalchemy import func, select

from app import analysis
from app.models import Job, Submission
from tests.test_me import MINJI, WOOKYUNG
from tests.test_photos import submit, upload, upload_many

CLOSE = (["2026-12-14T12:00:00+09:00"], ["2026-12-14T12:05:00+09:00"])  # 같은 순간
FAR = (["2026-12-14T12:00:00+09:00"], ["2026-12-14T18:00:00+09:00"])  # 후보 없음


def both_submit(client, room, wookyung, minji, times=CLOSE):
    mine = upload_many(client, wookyung, room, times[0])
    theirs = upload_many(client, minji, room, times[1])
    submit(client, wookyung, room, mine)
    return mine, theirs, submit(client, minji, room, theirs).json()


def read_room(client, headers, room):
    return client.get(f"/rooms/{room['id']}", headers=headers).json()


def retry(client, headers, room):
    return client.post(f"/rooms/{room['id']}/analysis/retry", headers=headers)


def reselect(client, headers, room):
    return client.post(f"/rooms/{room['id']}/reselect", headers=headers)


def statuses(body):
    return {m["user_id"]: m["submission_status"] for m in body["members"]}


def fail_analysis(monkeypatch):
    def broken(_photos):
        raise RuntimeError("모델 서버가 꺼져 있어요")

    monkeypatch.setattr(analysis, "find_fake_candidates", broken)


# --- 다시 시도 ---


def test_retry_after_failure_makes_new_job(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    with monkeypatch.context() as patch:
        fail_analysis(patch)
        failed_job = both_submit(client, full_room, wookyung, minji)[2]["job_id"]
    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"

    response = retry(client, wookyung, full_room)

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "analyzing"  # 응답 뒤에 분석이 돌아요.
    assert body["job_id"] not in (None, failed_job)
    assert body["round"] == 1
    after = read_room(client, minji, full_room)
    assert after["status"] == "reviewing"  # 같은 사진으로 다시 분석해 후보가 나왔어요.
    assert client.get(f"/jobs/{body['job_id']}", headers=minji).json()["status"] == "succeeded"
    assert client.get(f"/jobs/{failed_job}", headers=minji).json()["status"] == "failed"
    with db_sessionmaker() as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 2


def test_retry_only_when_failed(client, full_room, wookyung, minji, junho, storage):
    no = retry(client, wookyung, full_room)
    assert (no.status_code, no.json()["detail"]["code"]) == (409, "invalid_room_state")
    both_submit(client, full_room, wookyung, minji)  # 성공 → reviewing
    assert retry(client, wookyung, full_room).status_code == 409
    assert retry(client, junho, full_room).json()["detail"]["code"] == "not_room_member"


def test_retry_while_analyzing_returns_same_job(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    with monkeypatch.context() as patch:
        fail_analysis(patch)
        both_submit(client, full_room, wookyung, minji)
    # 분석이 아직 돌고 있는 상황을 만들려고 응답 뒤 분석을 잠시 멈춰요.
    monkeypatch.setattr("app.photos.run_fake_analysis", lambda *_: None)
    first = retry(client, wookyung, full_room).json()
    again = retry(client, minji, full_room).json()
    assert again["status"] == "analyzing"
    assert again["job_id"] == first["job_id"]
    with db_sessionmaker() as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 2  # 실패한 작업 + 새 작업 하나


# --- 다시 고르기 ---


def test_reselect_after_no_candidates(client, full_room, wookyung, minji, storage, db_sessionmaker):
    _, theirs, _ = both_submit(client, full_room, wookyung, minji, FAR)
    assert read_room(client, wookyung, full_room)["status"] == "no_candidates"

    response = reselect(client, wookyung, full_room)

    body = response.json()
    assert response.status_code == 200
    assert (body["status"], body["round"], body["job_id"]) == ("awaiting_submission", 2, None)
    assert statuses(body) == {WOOKYUNG: "pending", MINJI: "submitted"}  # 민지 제출은 그대로

    # 우경이 새 사진을 내면 민지의 기존 사진과 함께 새 작업이 생겨요.
    new = [upload(client, wookyung, full_room, "IMG_NEW", "2026-12-14T17:58:00+09:00").json()["photo_id"]]
    after = submit(client, wookyung, full_room, new).json()
    assert after["status"] == "analyzing" and after["round"] == 2
    assert read_room(client, minji, full_room)["status"] == "reviewing"
    items = client.get(f"/rooms/{full_room['id']}/candidates", headers=minji).json()["items"]
    assert len(items) == 1
    assert items[0]["viewer_owned_photos"][0]["photo_id"] == theirs[0]
    with db_sessionmaker() as session:
        job = session.get(Job, after["job_id"])
        assert job.round == 2


def test_reselect_hides_last_round_candidates(client, full_room, wookyung, minji, storage):
    both_submit(client, full_room, wookyung, minji)
    lunch = client.get(f"/rooms/{full_room['id']}/candidates", headers=wookyung).json()["items"][0]["candidate_id"]
    for headers in (wookyung, minji):
        client.put(f"/rooms/{full_room['id']}/visibility", headers=headers, json={"items": [{"candidate_id": lunch, "approved": True}]})
        client.put(f"/rooms/{full_room['id']}/candidates/{lunch}/confirmation", headers=headers, json={"decision": "different_moment"})
    assert read_room(client, wookyung, full_room)["status"] == "no_candidates"

    reselect(client, minji, full_room)

    body = client.get(f"/rooms/{full_room['id']}/candidates", headers=wookyung).json()
    assert (body["round"], body["items"]) == (2, [])


def test_reselect_after_failure_and_before_analysis(client, full_room, wookyung, minji, storage, monkeypatch):
    # 분석 전: 내가 냈고 친구는 아직이면 내 제출만 되돌려요.
    mine = upload_many(client, wookyung, full_room, ["2026-12-14T12:00:00+09:00"])
    submit(client, wookyung, full_room, mine)
    body = reselect(client, wookyung, full_room).json()
    assert (body["status"], body["round"], statuses(body)[WOOKYUNG]) == ("awaiting_submission", 2, "pending")
    # 같은 사진을 다시 올리면 처음 사진을 그대로 쓰고, 다시 낼 수 있어요.
    assert submit(client, wookyung, full_room, mine).status_code == 200

    # 분석 실패 뒤에도 다시 고를 수 있어요.
    with monkeypatch.context() as patch:
        fail_analysis(patch)
        submit(client, minji, full_room, upload_many(client, minji, full_room, ["2026-12-14T12:05:00+09:00"]))
    assert read_room(client, minji, full_room)["status"] == "analysis_failed"
    after = reselect(client, minji, full_room).json()
    assert (after["status"], after["round"], after["job_id"]) == ("awaiting_submission", 3, None)
    assert statuses(after) == {WOOKYUNG: "submitted", MINJI: "pending"}


def test_reselect_twice_does_not_bump_round_again(client, full_room, wookyung, minji, storage):
    both_submit(client, full_room, wookyung, minji, FAR)
    assert reselect(client, wookyung, full_room).json()["round"] == 2
    assert reselect(client, wookyung, full_room).json()["round"] == 2  # 네트워크 오류 뒤 다시 보내도 그대로


def test_reselect_not_allowed_states(client, full_room, wookyung, minji, junho, storage, db_sessionmaker):
    both_submit(client, full_room, wookyung, minji)  # reviewing
    response = reselect(client, wookyung, full_room)
    assert (response.status_code, response.json()["detail"]["code"]) == (409, "invalid_room_state")
    assert reselect(client, junho, full_room).json()["detail"]["code"] == "not_room_member"
    with db_sessionmaker() as session:
        assert session.scalar(select(func.count()).select_from(Submission)) == 2
