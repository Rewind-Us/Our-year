"""옛 Supabase Storage 파일을 Cloudflare R2로 옮겨요(KAN-135).

R2 설정을 넣고 배포한 뒤 한 번 돌려요. 그 전에 올라온 사진, 사람 마스크, 캡처를 R2에 복사해요.
이미 R2에 있는 파일은 건너뛰어서 여러 번 돌려도 돼요. --delete를 주면 복사한 파일을 Supabase에서 지워요.

    fly ssh console -a our-year-api -C "python -m scripts.copy_storage_to_r2"            # 복사만
    fly ssh console -a our-year-api -C "python -m scripts.copy_storage_to_r2 --delete"   # 복사 후 Supabase에서 지우기

복사하는 동안에도 앱은 R2에 없으면 Supabase에서 읽어서 그대로 돌아요(app/r2_storage.py FallbackPhotoStorage).
"""

import argparse
import logging
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import Photo, Shot
from app.r2_storage import FallbackPhotoStorage
from app.storage import PhotoStorage, StorageError, StorageNotFound, get_photo_storage

logger = logging.getLogger("copy_storage_to_r2")


def stored_paths(session: Session) -> list[tuple[str, str]]:
    """DB가 가리키는 모든 파일 (경로, 형식)."""
    rows: list[tuple[str, str]] = []
    for path, content_type, mask in session.execute(select(Photo.storage_path, Photo.content_type, Photo.person_mask_path)):
        rows.append((path, content_type))
        if mask:
            rows.append((mask, "image/png"))
    # 아이폰이 글자만 올린 캡처(KAN-128)는 파일이 없어요.
    shots = select(Shot.storage_path, Shot.content_type).where(Shot.storage_path.is_not(None))
    rows.extend((path, content_type) for path, content_type in session.execute(shots))
    return rows


def copy_all(paths: list[tuple[str, str]], r2: PhotoStorage, legacy: PhotoStorage, delete: bool = False) -> dict[str, int]:
    counts = {"copied": 0, "already": 0, "missing": 0, "failed": 0}
    for path, content_type in paths:
        try:
            try:
                r2.download(path)
                counts["already"] += 1
                copied = True
            except StorageNotFound:
                try:
                    data = legacy.download(path)
                except StorageNotFound:
                    counts["missing"] += 1
                    continue
                r2.upload(path, data, content_type)
                counts["copied"] += 1
                copied = True
            if copied and delete:
                legacy.delete(path)
        except StorageError as exc:
            counts["failed"] += 1
            logger.warning("옮기지 못했어요: %s (%s)", path, exc)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delete", action="store_true", help="복사한 파일을 Supabase Storage에서 지워요")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    storage = get_photo_storage(get_settings())
    if not isinstance(storage, FallbackPhotoStorage):
        print("R2 설정(R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET)이 없어요.", file=sys.stderr)
        return 1
    with get_sessionmaker()() as session:
        paths = stored_paths(session)
    counts = copy_all(paths, storage.primary, storage.legacy, delete=args.delete)
    print(f"파일 {len(paths)}개: 새로 복사 {counts['copied']}, 이미 있음 {counts['already']}, "
          f"Supabase에도 없음 {counts['missing']}, 실패 {counts['failed']}")
    return 0 if counts["failed"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
