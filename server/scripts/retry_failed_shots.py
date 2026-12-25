"""분석에 실패한 캡처를 원인별로 세고, 이미지가 남아 있는 것을 다시 분석해요(KAN-141).

12/12 새벽에는 워커에 OCR 모델 파일이 빠져 있어서 그때 올린 캡처가 모두 실패했어요. 앱(1.1.0)은 실패한 캡처를 다시 올리지 않고
한 장씩만 다시 분석할 수 있어서, 서버에 이미지가 남은 것은 여기서 한 번에 다시 줄에 세워요.

    fly ssh console -a our-year-api -C "python -m scripts.retry_failed_shots"            # 미리 보기(아무것도 안 바꿈)
    fly ssh console -a our-year-api -C "python -m scripts.retry_failed_shots --apply"    # 다시 줄에 세우고 워커 켜기

- 캡처 내용, 사용자 이름은 출력하지 않고 수만 보여 줘요.
- 글자만 올린 캡처(KAN-128)는 글자를 지워서 서버 혼자 다시 분석할 수 없어요. 앱의 「다시 분석」이 휴대폰에서 글자를 다시 읽어 보내요.
- 사용자가 적은 제목, 결정, 되돌리기는 그대로예요. 분석이 끝나면 이미지도 지워져요(KAN-140).
- 한 번에 최대 100장씩 커밋해요. 도중에 멈춰도 되고, 몇 번을 돌려도 이미 줄에 선 캡처는 건드리지 않아요.
"""

import argparse
from collections import Counter
from datetime import timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.analysis import as_utc
from app.db import get_sessionmaker
from app.models import SHOT_JOB_KIND, Job, Shot
from app.shot_analysis import enqueue_shot_analysis
from app.worker_wake import wake_worker

BATCH = 100
KST = timezone(timedelta(hours=9))


def count_failed(session: Session) -> tuple[Counter, int]:
    """((실패한 날(KST), 오류 코드, 이미지가 남았는지)별 캡처 수, 사용자 수). 읽기만 해요."""
    finished_at = (
        select(func.max(Job.finished_at))
        .where(Job.shot_id == Shot.id, Job.kind == SHOT_JOB_KIND)
        .correlate(Shot)
        .scalar_subquery()
    )
    rows = session.execute(
        select(Shot.user_id, Shot.error_code, Shot.storage_path.is_not(None), finished_at).where(Shot.status == "failed")
    ).all()
    groups = Counter(
        (as_utc(finished).astimezone(KST).date().isoformat() if finished else "날짜 모름", code or "코드 없음", bool(image))
        for _user, code, image, finished in rows
    )
    return groups, len({user for user, *_rest in rows})


def requeue_batch(make_session) -> int:
    """이미지가 남은 실패한 캡처를 최대 BATCH장 다시 줄에 세우고, 세운 수를 돌려줘요."""
    with make_session() as session:
        shot_ids = session.scalars(
            select(Shot.id).where(Shot.status == "failed", Shot.storage_path.is_not(None)).order_by(Shot.id).limit(BATCH)
        ).all()
        done = 0
        for shot_id in shot_ids:
            changed = session.execute(
                update(Shot).where(Shot.id == shot_id, Shot.status == "failed").values(status="queued", error_code=None)
            ).rowcount
            if changed:
                enqueue_shot_analysis(session, shot_id)
                done += 1
        session.commit()
    return done


def print_counts(groups: Counter, users: int) -> None:
    with_image = sum(count for (_day, _code, image), count in groups.items() if image)
    print(f"분석에 실패한 캡처 {sum(groups.values())}장, 사용자 {users}명")
    print(f"  이미지가 남아 다시 분석할 수 있는 것: {with_image}장")
    print("  실패한 날(KST), 오류 코드, 이미지, 장수")
    for (day, code, image), count in sorted(groups.items()):
        print(f"  {day}  {code}  {'있음' if image else '없음'}  {count}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="실제로 다시 줄에 세워요. 없으면 미리 보기만 해요")
    args = parser.parse_args(argv)

    make_session = get_sessionmaker()
    with make_session() as session:
        print_counts(*count_failed(session))
    if not args.apply:
        print("미리 보기만 했어요. 다시 분석하려면 --apply를 붙여요.")
        return 0

    total = 0
    while done := requeue_batch(make_session):
        total += done
        print(f"{total}장 다시 줄에 세움")
    if total:
        wake_worker()
    print(f"끝: {total}장을 다시 분석해요. 워커 로그에서 진행을 볼 수 있어요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
