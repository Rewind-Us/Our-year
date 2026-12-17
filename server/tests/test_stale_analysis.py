"""멈춘 분석 정리 테스트(KAN-41, 사용자 흐름 점검 M1).

워커가 분석 도중 꺼지거나 아예 돌지 않으면 작업이 queued나 processing으로 남고 방은 analyzing에서 멈춰요.
분석 중(processing)은 10분(ANALYSIS_TIMEOUT_SECONDS), 대기 중(queued)은 1시간(ANALYSIS_QUEUE_TIMEOUT_SECONDS)이 넘으면
방이나 작업을 조회할 때 실패로 바꿔서, 「다시 시도」와 「다시 고르기」를 쓸 수 있게 해요(KAN-43에서 대기 시간을 따로 재도록 바꿈).
"""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import analysis, photos
from app.models import Candidate, Job, utc_now
from app.push import analysis_finished
from tests.test_closing import MINJI_PHONE, WOOKYUNG_PHONE, register_phone
from tests.test_retry_reselect import both_submit, read_room, reselect, retry


def stuck(client, room, wookyung, minji, monkeypatch):
    """두 사람이 냈지만 분석이 돌지 않은 방(서버가 응답 직후 꺼진 경우). job_id를 돌려줘요."""
    with monkeypatch.context() as patch:
        patch.setattr(photos, "run_fake_analysis", lambda *_: None)
        return both_submit(client, room, wookyung, minji)[2]["job_id"]


def age(db_sessionmaker, job_id, minutes, started=False):
    """작업을 만든(또는 시작한) 지 minutes분 지난 것으로 바꿔요."""
    with db_sessionmaker() as session:
        job = session.get(Job, job_id)
        past = utc_now() - timedelta(minutes=minutes)
        job.created_at = past
        if started:
            job.status = "processing"
            job.started_at = past
        session.commit()


def test_recent_job_stays_analyzing(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=9)

    assert read_room(client, wookyung, full_room)["status"] == "analyzing"
    assert client.get(f"/jobs/{job_id}", headers=minji).json()["status"] == "queued"


def test_stale_job_fails_when_room_is_read(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=11, started=True)

    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"
    job = client.get(f"/jobs/{job_id}", headers=minji).json()
    assert job["status"] == "failed"
    assert job["error"] == {"code": "analysis_timeout", "retryable": True}


def test_stale_job_fails_when_job_is_read(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=61)  # 워커가 1시간 넘게 가져가지 않은 작업

    assert client.get(f"/jobs/{job_id}", headers=minji).json()["status"] == "failed"
    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"


def test_retry_on_stuck_room_makes_new_job(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    """방을 다시 불러오지 않고 바로 「다시 시도」를 눌러도 새 작업이 돌아요."""
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=61)

    response = retry(client, wookyung, full_room)

    assert response.status_code == 200
    assert response.json()["job_id"] not in (None, job_id)
    assert read_room(client, minji, full_room)["status"] == "reviewing"  # 같은 사진으로 다시 분석해 후보가 나왔어요.
    assert client.get(f"/jobs/{job_id}", headers=minji).json()["status"] == "failed"


def test_reselect_on_stuck_room(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=11, started=True)

    response = reselect(client, minji, full_room)

    assert response.status_code == 200
    assert response.json()["status"] == "awaiting_submission"
    assert response.json()["round"] == 2


def test_long_queue_wait_is_not_a_timeout(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    """방이 몰려 줄에서 30분 기다린 작업은 분석 시간 10분을 넘겼어도 실패하지 않아요(KAN-43)."""
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=30)

    assert read_room(client, wookyung, full_room)["status"] == "analyzing"
    assert client.get(f"/jobs/{job_id}", headers=minji).json()["status"] == "queued"
    assert reselect(client, minji, full_room).status_code == 409


def test_recent_job_still_blocks_reselect(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    stuck(client, full_room, wookyung, minji, monkeypatch)

    assert reselect(client, minji, full_room).status_code == 409


def test_late_result_is_dropped(client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker):
    """분석이 도는 사이 시간 초과로 실패 처리되면, 늦게 나온 결과는 저장하지 않아요."""
    real = analysis.find_fake_candidates

    def slow(photos_):
        drafts = real(photos_)
        # 분석이 10분 넘게 걸리는 사이 친구가 방을 열어 작업이 실패로 바뀐 상황
        with db_sessionmaker() as session:
            for job in session.scalars(select(Job)):
                job.status = "failed"
                job.error_code = "analysis_timeout"
            session.commit()
        return drafts

    with monkeypatch.context() as patch:
        patch.setattr(analysis, "find_fake_candidates", slow)
        job_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]

    with db_sessionmaker() as session:
        assert session.get(Job, job_id).status == "failed"
        assert session.scalar(select(func.count()).select_from(Candidate)) == 0
    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"


# --- 시간 초과도 "분석 끝남" 푸시(대흠 요청, KAN-48 후속) ---


def finished_pushes(push_sender):
    return [(token, message) for token, message in push_sender.sent if message.type == "analysis_finished"]


@pytest.fixture
def phones(client, wookyung, minji):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)


def test_timeout_pushes_failure_to_both(
    client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker, phones, push_sender
):
    """워커가 꺼져 10분이 넘으면, 방을 연 사람과 친구 모두에게 "분석이 잘 끝나지 않았어요"가 가요."""
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=11, started=True)
    push_sender.sent.clear()

    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"

    pushes = finished_pushes(push_sender)
    assert {token for token, _ in pushes} == {WOOKYUNG_PHONE, MINJI_PHONE}
    assert all(message == analysis_finished(full_room["id"], "analysis_failed") for _, message in pushes)


def test_queue_timeout_pushes_once(
    client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker, phones, push_sender
):
    """1시간 넘게 줄에 있던 작업도 실패 푸시가 가요. 두 사람이 계속 열어 봐도 한 번만 가요."""
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=61)
    push_sender.sent.clear()

    assert client.get(f"/jobs/{job_id}", headers=minji).json()["status"] == "failed"
    read_room(client, wookyung, full_room)
    read_room(client, minji, full_room)

    assert sorted(token for token, _ in finished_pushes(push_sender)) == sorted([WOOKYUNG_PHONE, MINJI_PHONE])


def test_worker_failed_job_left_room_analyzing_pushes(
    client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker, phones, push_sender
):
    """작업은 실패로 끝났는데 방만 analyzing으로 남았던 경우도, 맞춰 줄 때 푸시가 가요."""
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    with db_sessionmaker() as session:
        session.get(Job, job_id).status = "failed"
        session.commit()
    push_sender.sent.clear()

    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"
    assert len(finished_pushes(push_sender)) == 2


def test_recent_job_sends_no_push(
    client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker, phones, push_sender
):
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=9, started=True)
    push_sender.sent.clear()

    assert read_room(client, wookyung, full_room)["status"] == "analyzing"
    assert finished_pushes(push_sender) == []


def test_retry_on_stuck_room_skips_failure_push(
    client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker, phones, push_sender
):
    """「다시 시도」로 곧바로 새 분석이 시작되면 실패 알림은 보내지 않아요. 새 분석 결과 알림만 가요."""
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=61)
    push_sender.sent.clear()

    assert retry(client, wookyung, full_room).status_code == 200

    messages = [message for _, message in finished_pushes(push_sender)]
    assert messages and all(message == analysis_finished(full_room["id"], "reviewing") for message in messages)


def test_reselect_on_stuck_room_skips_failure_push(
    client, full_room, wookyung, minji, storage, monkeypatch, db_sessionmaker, phones, push_sender
):
    """「다시 고르기」도 방이 곧바로 사진 고르기로 돌아가니 실패 알림은 보내지 않아요."""
    job_id = stuck(client, full_room, wookyung, minji, monkeypatch)
    age(db_sessionmaker, job_id, minutes=11, started=True)
    push_sender.sent.clear()

    assert reselect(client, minji, full_room).status_code == 200
    assert finished_pushes(push_sender) == []
