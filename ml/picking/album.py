"""Read album photos, score empty months and return Year Book IDs."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from .yearbook import ScoredPhoto, capture_month, confirmed_months, monthly_recommendations, validate_settings


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
DCT = np.cos(np.pi * np.outer(np.arange(8), np.arange(32) + 0.5) / 32)
DCT[0] /= np.sqrt(2)


@dataclass(frozen=True)
class AlbumPhoto:
    photo_id: str
    path: Path
    captured_at: datetime | None


def load_album(folder: Path, entries: list[dict] | None = None) -> list[AlbumPhoto]:
    if not folder.is_dir():
        raise ValueError("사진 폴더를 찾을 수 없어요.")
    if entries is None:
        return [
            AlbumPhoto(path.relative_to(folder).as_posix(), path, None)
            for path in sorted(folder.rglob("*"))
            if path.suffix.lower() in IMAGE_EXTENSIONS and path.is_file()
            and path.resolve().is_relative_to(folder)
        ]
    if not isinstance(entries, list):
        raise ValueError("photos는 사진 ID, path, 선택 항목인 captured_at을 담은 배열이어야 해요.")

    photos, ids = [], set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("photos의 각 항목은 객체여야 해요.")
        photo_id, relative, date = entry.get("photo_id"), entry.get("path"), entry.get("captured_at")
        if not isinstance(photo_id, str) or not photo_id.strip() or photo_id in ids:
            raise ValueError(f"비어 있거나 중복된 사진 ID가 있어요: {photo_id!r}")
        if not isinstance(relative, str) or not relative or Path(relative).anchor:
            raise ValueError(f"{photo_id}의 path에 사진 폴더 안의 상대 경로를 넣어 주세요.")
        path = (folder / relative).resolve()
        if not path.is_relative_to(folder):
            raise ValueError(f"{photo_id}의 path가 사진 폴더 밖을 가리켜요.")
        try:
            if date is not None and (not isinstance(date, str) or "T" not in date):
                raise ValueError
            time = datetime.fromisoformat(date) if date is not None else None
        except ValueError as exc:
            raise ValueError(f"{photo_id}의 captured_at은 ISO 8601 촬영 시각이어야 해요.") from exc
        photos.append(AlbumPhoto(photo_id, path, time))
        ids.add(photo_id)
    return photos


def capture_time(image: Image.Image) -> datetime | None:
    exif = image.getexif()
    capture = exif.get_ifd(34665)
    value = capture.get(36867) or exif.get(36867)
    offset = capture.get(36881) or exif.get(36881)
    if not isinstance(value, str):
        return None
    try:
        time = datetime.strptime(value.strip(" \x00"), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    if isinstance(offset, str):
        try:
            return datetime.fromisoformat(time.isoformat() + offset.strip(" \x00"))
        except ValueError:
            pass
    return time


def perceptual_hash(image: Image.Image) -> int:
    gray = image.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    block = (DCT @ np.asarray(gray, dtype=np.float64) @ DCT.T).ravel()[1:]
    return int.from_bytes(np.packbits(block > np.median(block)).tobytes(), "big")


def recommend_album(
    folder: Path,
    score: Callable[[Image.Image], tuple[float, float]],
    *,
    year: int,
    confirmed: Mapping[str, str] | None = None,
    entries: list[dict] | None = None,
    technical_min: float = 4.0,
    window_seconds: int = 60,
    hash_distance: int = 10,
) -> dict:
    validate_settings(year, technical_min, window_seconds, hash_distance)
    confirmed = confirmed_months(year, confirmed if confirmed is not None else {})
    photos = load_album(folder.resolve(), entries)
    register_heif_opener()
    scored, errors, undated, duplicates = [], [], [], []
    seen = {}
    skipped_confirmed = outside_year = 0
    for photo in photos:
        # Read only EXIF for unlisted folders. Covered months never run image inference.
        try:
            time = photo.captured_at
            if time is None:
                with Image.open(photo.path) as image:
                    time = capture_time(image)
            if time is None:
                undated.append(photo.photo_id)
                continue
            if time.year != year:
                outside_year += 1
                continue
            month = capture_month(time)
            if month in confirmed:
                skipped_confirmed += 1
                continue
            with photo.path.open("rb") as data:
                digest = hashlib.file_digest(data, "sha256").hexdigest()
            key = (month, digest)
            if key in seen:
                duplicates.append({"photo_id": photo.photo_id, "original_photo_id": seen[key]})
                continue
            with Image.open(photo.path) as image:
                pixels = ImageOps.exif_transpose(image).convert("RGB")
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            errors.append({"photo_id": photo.photo_id, "reason": type(exc).__name__})
            continue

        technical, aesthetic = score(pixels)
        scored.append(ScoredPhoto(photo.photo_id, time, perceptual_hash(pixels), technical, aesthetic))
        seen[key] = photo.photo_id

    return {
        "year": year,
        "input_photo_count": len(photos),
        "scored_photo_count": len(scored),
        "skipped_confirmed_photo_count": skipped_confirmed,
        "outside_year_photo_count": outside_year,
        "settings": {"technical_min": technical_min, "window_seconds": window_seconds, "hash_distance": hash_distance},
        "months": monthly_recommendations(scored, year=year, confirmed=confirmed, technical_min=technical_min,
                                          window_seconds=window_seconds, hash_distance=hash_distance),
        "undated_photo_ids": undated,
        "duplicates": duplicates,
        "errors": errors,
    }
