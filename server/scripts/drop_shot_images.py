"""분석이 끝난 캡처의 이미지 파일을 지워요(KAN-140, 12/23 대흠 결정).

캡처는 이제 분석 결과(제목, 관심사)와 휴대폰 사진첩 ID(client_shot_id)만 남기고, 앱은 그림을 사진첩에서 불러와요.
예전에 이미지로 올라온 캡처 원본이 Supabase 무료 저장 공간 1GB를 넘겨서, 분석이 끝난 것의 이미지만 지워요.

    fly ssh console -a our-year-api -C "python -m scripts.drop_shot_images"                     # 미리 보기(아무것도 안 바꿈)
    fly ssh console -a our-year-api -C "python -m scripts.drop_shot_images --apply"             # 지우기
    fly ssh console -a our-year-api -C "python -m scripts.drop_shot_images --apply --orphans"   # DB에 없는 파일까지

- 분석이 끝난(done) 캡처만 지워요. 실패한 캡처는 다시 분석할 때 이미지가 필요하고(1.1.0 앱은 글자를 못 읽어요),
  분석 전 캡처는 아직 분석해야 해서 그대로 둬요.
- 한 번에 최대 100장씩: Storage API로 파일을 먼저 지우고, 그다음 DB에서 경로를 비워요(SQL로 지우지 않아요).
  파일 지우기가 실패하면 경로가 DB에 남아서 다시 돌리거나 계정을 지울 때 지워져요(KAN-91). 몇 번을 돌려도 돼요.
- 새 파일을 저장하지 않아서 저장 공간이 꽉 차 있어도 돌아요.
- --orphans는 DB의 어떤 캡처도 가리키지 않는, 하루 넘게 지난 shots/ 파일만 지워요.
"""

import argparse
import sys
from dataclasses import dataclass, field
from datetime import timedelta, timezone

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import Shot, utc_now
from app.storage import PhotoStorage, StorageError, get_photo_storage

BATCH = 100
# DB에 없는 파일은 이만큼 지난 것만 지워요. 막 올라와 아직 DB에 적히기 전인 파일을 건드리지 않으려고요.
ORPHAN_MIN_AGE = timedelta(days=1)

LABELS = {
    "done": "분석 끝남(지울 것)",
    "failed": "분석 실패(남김)",
    "waiting": "분석 전(남김)",
    "orphan": "DB에 없음",
}


@dataclass
class Plan:
    counts: dict[str, list[int]] = field(default_factory=dict)  # 이름 → [개수, 바이트]
    to_drop: list[tuple[str, str]] = field(default_factory=list)  # (캡처 ID, 경로)
    orphans: list[tuple[str, int]] = field(default_factory=list)  # 하루 지난 DB에 없는 파일

    def add(self, name: str, size: int) -> None:
        group = self.counts.setdefault(name, [0, 0])
        group[0] += 1
        group[1] += size


def storage_objects(session: Session, bucket: str) -> list[tuple[str, int, object]]:
    """버킷의 shots/ 파일 (경로, 크기, 만든 때). 읽기만 해요."""
    rows = session.execute(
        text(
            "select name, coalesce((metadata->>'size')::bigint, 0), created_at "
            "from storage.objects where bucket_id = :bucket and name like 'shots/%'"
        ),
        {"bucket": bucket},
    )
    return [(name, int(size), created) for name, size, created in rows]


def make_plan(session: Session, objects: list[tuple[str, int, object]]) -> Plan:
    shots = {
        path: (shot_id, status)
        for shot_id, path, status in session.execute(
            select(Shot.id, Shot.storage_path, Shot.status).where(Shot.storage_path.is_not(None))
        )
    }
    plan = Plan()
    cutoff = utc_now() - ORPHAN_MIN_AGE
    for path, size, created in objects:
        found = shots.get(path)
        if found is None:
            plan.add("orphan", size)
            if created is not None and _aware(created) < cutoff:
                plan.orphans.append((path, size))
            continue
        shot_id, status = found
        if status == "done":
            plan.add("done", size)
            plan.to_drop.append((shot_id, path))
        elif status == "failed":
            plan.add("failed", size)
        else:
            plan.add("waiting", size)
    return plan


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def drop_batch(make_session, storage: PhotoStorage, batch: list[tuple[str, str]]) -> tuple[int, int]:
    """(지운 수, 파일 지우기에 실패한 수)."""
    with make_session() as session:
        # 미리 보기 뒤에 바뀌었을 수 있어서, 아직 분석 끝남이고 경로가 그대로인 것만 지워요.
        current = {
            shot_id: path
            for shot_id, path in session.execute(
                select(Shot.id, Shot.storage_path).where(
                    Shot.id.in_([shot_id for shot_id, _path in batch]), Shot.status == "done"
                )
            )
        }
    ready = [(shot_id, path) for shot_id, path in batch if current.get(shot_id) == path]
    if not ready:
        return 0, 0
    try:
        storage.delete_many([path for _shot_id, path in ready])
    except StorageError as exc:
        print(f"파일 {len(ready)}개를 지우지 못했어요({exc}). 다시 돌리면 이어서 지워요.", file=sys.stderr)
        return 0, len(ready)
    with make_session() as session:
        for shot_id, path in ready:
            session.execute(
                update(Shot)
                .where(Shot.id == shot_id, Shot.storage_path == path)
                .values(storage_path=None, content_type=None)
            )
        session.commit()
    return len(ready), 0


def _mb(size: int) -> str:
    return f"{size / 1_000_000:,.1f}MB"


def print_plan(plan: Plan) -> None:
    total = sum(size for _count, size in plan.counts.values())
    count = sum(count for count, _size in plan.counts.values())
    print(f"캡처 파일 {count}개, {_mb(total)}")
    for key, label in LABELS.items():
        files, size = plan.counts.get(key, [0, 0])
        print(f"  {label}: {files}개, {_mb(size)}")
    old = sum(size for _path, size in plan.orphans)
    print(f"  └ DB에 없음 중 하루 지난 것(--orphans로 지움): {len(plan.orphans)}개, {_mb(old)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="실제로 지워요. 없으면 미리 보기만 해요")
    parser.add_argument("--orphans", action="store_true", help="--apply와 함께: DB에 없는 하루 지난 파일도 지워요")
    args = parser.parse_args(argv)

    settings = get_settings()
    make_session = get_sessionmaker()
    storage = get_photo_storage(settings)
    with make_session() as session:
        plan = make_plan(session, storage_objects(session, settings.photo_bucket))
    print_plan(plan)
    if not args.apply:
        print("미리 보기만 했어요. 지우려면 --apply를 붙여요.")
        return 0

    cleared = left = 0
    for start in range(0, len(plan.to_drop), BATCH):
        done, failed = drop_batch(make_session, storage, plan.to_drop[start : start + BATCH])
        cleared += done
        left += failed
        print(f"{min(start + BATCH, len(plan.to_drop))}/{len(plan.to_drop)} … 이미지 {cleared}장 지움")
    if args.orphans and plan.orphans:
        try:
            storage.delete_many([path for path, _size in plan.orphans])
            print(f"DB에 없는 파일 {len(plan.orphans)}개를 지웠어요.")
        except StorageError as exc:
            print(f"DB에 없는 파일을 지우지 못했어요({exc}).", file=sys.stderr)
            left += len(plan.orphans)
    print(f"끝: 캡처 이미지 {cleared}장 지움, 남은 파일 {left}개")
    return 0 if left == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
