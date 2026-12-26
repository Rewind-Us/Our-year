"""분석이 끝난 캡처 이미지 지우기 스크립트(KAN-140)."""

from datetime import timedelta

from sqlalchemy import select, update

from app import worker
from app.models import Shot, utc_now
from scripts.drop_shot_images import drop_batch, make_plan
from tests.test_shot_worker import upload_id, worker_settings  # noqa: F401 (fixture)


def objects_for(storage, extra=()):
    old = utc_now() - timedelta(days=2)
    return [(path, len(data), old) for path, (data, _type) in storage.files.items()] + list(extra)


def test_plan_splits_files_and_drop_keeps_results(client, wookyung, worker_settings, storage, db_sessionmaker):  # noqa: F811
    worker_settings_keep = worker_settings.model_copy(update={"shot_keep_image": True})
    done_id = upload_id(client, wookyung, key="done")
    assert worker.run_once(db_sessionmaker, worker_settings_keep, storage=storage)  # 예전처럼 이미지가 남은 캡처
    waiting_id = upload_id(client, wookyung, key="waiting")
    failed_id = upload_id(client, wookyung, key="failed")
    with db_sessionmaker() as session:
        session.execute(update(Shot).where(Shot.id == failed_id).values(status="failed"))
        session.commit()
        paths = dict(session.execute(select(Shot.id, Shot.storage_path)).all())
    storage.upload("shots/someone/orphan.png", b"x" * 10, "image/png")
    recent = ("shots/someone/new.png", 5, utc_now())

    with db_sessionmaker() as session:
        plan = make_plan(session, objects_for(storage, [recent]))
    assert {name: group[0] for name, group in plan.counts.items()} == {
        "done": 1, "waiting": 1, "failed": 1, "orphan": 2,
    }
    assert plan.to_drop == [(done_id, paths[done_id])]
    assert plan.orphans == [("shots/someone/orphan.png", 10)]  # 막 올라온 파일은 빼요.

    assert drop_batch(db_sessionmaker, storage, plan.to_drop) == (1, 0)
    assert paths[done_id] not in storage.files
    assert paths[waiting_id] in storage.files and paths[failed_id] in storage.files
    item = client.get(f"/shots/{done_id}", headers=wookyung).json()
    assert item["preview_url"] is None and item["status"] == "done" and item["client_shot_id"] == "done"
    # 다시 돌려도 아무것도 하지 않아요.
    assert drop_batch(db_sessionmaker, storage, plan.to_drop) == (0, 0)


def test_failed_delete_keeps_path_and_next_run_finishes(client, wookyung, worker_settings, storage, db_sessionmaker):  # noqa: F811
    shot_id = upload_id(client, wookyung, key="done")
    assert worker.run_once(db_sessionmaker, worker_settings.model_copy(update={"shot_keep_image": True}), storage=storage)
    (path,) = storage.files
    storage.fail_delete = True
    assert drop_batch(db_sessionmaker, storage, [(shot_id, path)]) == (0, 1)
    with db_sessionmaker() as session:
        plan = make_plan(session, objects_for(storage))
    assert plan.to_drop == [(shot_id, path)] and plan.orphans == []  # 경로가 남아 있어서 다시 지울 수 있어요.

    storage.fail_delete = False
    assert drop_batch(db_sessionmaker, storage, plan.to_drop) == (1, 0)
    assert not storage.files
