"""분석에 실패한 캡처를 세고 다시 줄에 세우는 스크립트(KAN-141)."""

from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import select, update

from app import worker
from app.models import Job, Shot
from scripts import retry_failed_shots
from tests.test_shot_text import OCR, use_analyzer
from tests.test_shot_worker import capture, upload_id, worker_settings  # noqa: F401 (fixture)


def fail_everything(client, user, db_sessionmaker, settings, storage, monkeypatch):
    """이미지 캡처 2장과 글자 캡처 1장이 12/12 새벽(KST)에 실패한 상태를 만들어요."""
    images = [upload_id(client, user, key=f"image-{i}") for i in range(2)]
    text = client.post(
        "/shots/text", headers=user, json={"client_shot_id": "text", "consent": True, "ocr": OCR}
    ).json()["shot_id"]
    use_analyzer(monkeypatch, error=RuntimeError("가상 분석 실패"))
    while worker.run_once(db_sessionmaker, settings, storage=storage):
        pass
    with db_sessionmaker.begin() as session:
        session.execute(update(Job).values(finished_at=datetime(2026, 12, 11, 17, 0, tzinfo=UTC)))
    return images, text


def test_counts_then_requeues_only_captures_with_image(
    client, wookyung, worker_settings, storage, db_sessionmaker, monkeypatch, capsys  # noqa: F811
):
    images, text = fail_everything(client, wookyung, db_sessionmaker, worker_settings, storage, monkeypatch)
    woken = []
    monkeypatch.setattr(retry_failed_shots, "get_sessionmaker", lambda: db_sessionmaker)
    monkeypatch.setattr(retry_failed_shots, "wake_worker", lambda: woken.append(1))
    monkeypatch.setattr(retry_failed_shots, "BATCH", 1)

    assert client.patch(f"/shots/{images[0]}", headers=wookyung, json={"user_title": "나의 제목"}).status_code == 200
    with db_sessionmaker() as session:
        groups, users = retry_failed_shots.count_failed(session)
    assert users == 1
    assert groups == Counter({("2026-12-12", "analysis_error", True): 2, ("2026-12-12", "analysis_error", False): 1})

    # 미리 보기는 아무것도 바꾸지 않아요.
    assert retry_failed_shots.main([]) == 0
    assert "이미지가 남아 다시 분석할 수 있는 것: 2장" in capsys.readouterr().out
    assert {capture(client, wookyung, shot_id)["status"] for shot_id in (*images, text)} == {"failed"}
    assert woken == []

    assert retry_failed_shots.main(["--apply"]) == 0
    assert [capture(client, wookyung, shot_id)["status"] for shot_id in (*images, text)] == ["queued", "queued", "failed"]
    assert woken == [1]
    # 다시 돌려도 이미 줄에 선 캡처에 작업을 더 만들지 않아요.
    assert retry_failed_shots.main(["--apply"]) == 0
    with db_sessionmaker() as session:
        assert len(session.scalars(select(Job).where(Job.status == "queued")).all()) == 2

    use_analyzer(monkeypatch)
    while worker.run_once(db_sessionmaker, worker_settings, storage=storage):
        pass
    item = capture(client, wookyung, images[0])
    assert (item["status"], item["user_title"], item["preview_url"]) == ("done", "나의 제목", None)
    with db_sessionmaker() as session:
        assert session.scalars(select(Shot.status).where(Shot.id == text)).one() == "failed"
