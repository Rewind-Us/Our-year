"""Select one representative photo for each Year Book month."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class ScoredPhoto:
    photo_id: str
    captured_at: datetime
    fingerprint: int
    technical_score: float
    aesthetic_score: float


def capture_month(captured_at: datetime) -> str:
    return f"{captured_at.year:04d}-{captured_at.month:02d}"


def validate_settings(year: int, technical_min: float, window_seconds: int, hash_distance: int) -> None:
    if not 1 <= year <= 9999:
        raise ValueError("연도는 1~9999 사이로 지정해 주세요.")
    if not 1 <= technical_min <= 10 or window_seconds < 0 or not 0 <= hash_distance <= 63:
        raise ValueError("기술 점수는 1~10, 시간 범위는 0초 이상, 해시 거리는 0~63이어야 해요.")


def confirmed_months(year: int, confirmed: Mapping[str, str]) -> dict[str, str]:
    months = {f"{year:04d}-{number:02d}" for number in range(1, 13)}
    if not isinstance(confirmed, Mapping):
        raise ValueError("confirmed_months에는 YYYY-MM과 사진 ID를 연결해 주세요.")
    for month, photo_id in confirmed.items():
        if month not in months or not isinstance(photo_id, str) or not photo_id.strip():
            raise ValueError(f"대상 연도의 월과 확정 사진 ID를 확인해 주세요: {month!r}")
    return dict(confirmed)


def time_sort_key(photo: ScoredPhoto) -> tuple[int, datetime, str]:
    time = photo.captured_at
    if time.utcoffset() is not None:
        return (0, time.astimezone(UTC).replace(tzinfo=None), photo.photo_id)
    return (1, time, photo.photo_id)


def quality_sort_key(photo: ScoredPhoto) -> tuple[float, float, str]:
    return (-photo.aesthetic_score, -photo.technical_score, photo.photo_id)


def distinct_candidates(
    photos: list[ScoredPhoto], window_seconds: int, hash_distance: int
) -> list[ScoredPhoto]:
    # A group must fit within one time window and every pair in it must be visually close.
    groups: list[list[ScoredPhoto]] = []
    recent: list[list[ScoredPhoto]] = []
    for photo in sorted(photos, key=time_sort_key):
        recent = [
            group for group in recent
            if (group[0].captured_at.utcoffset() is None) == (photo.captured_at.utcoffset() is None)
            and (photo.captured_at - group[0].captured_at).total_seconds() <= window_seconds
        ]
        matches = []
        for group in recent:
            distance = max((photo.fingerprint ^ other.fingerprint).bit_count() for other in group)
            if distance <= hash_distance:
                matches.append((distance, group[0].photo_id, group))
        if matches:
            min(matches, key=lambda match: match[:2])[2].append(photo)
        else:
            group = [photo]
            groups.append(group)
            recent.append(group)
    return sorted((min(group, key=quality_sort_key) for group in groups), key=quality_sort_key)[:3]


def monthly_recommendations(
    photos: Iterable[ScoredPhoto],
    *,
    year: int,
    confirmed: Mapping[str, str] | None = None,
    technical_min: float = 4.0,
    window_seconds: int = 60,
    hash_distance: int = 10,
) -> list[dict]:
    """Return 12 month slots, starting with choices already confirmed through 잇기."""
    validate_settings(year, technical_min, window_seconds, hash_distance)
    confirmed = confirmed_months(year, confirmed if confirmed is not None else {})
    by_month: dict[str, list[ScoredPhoto]] = {}
    for photo in photos:
        month = capture_month(photo.captured_at)
        if photo.captured_at.year == year and month not in confirmed:
            by_month.setdefault(month, []).append(photo)

    results = []
    for number in range(1, 13):
        month = f"{year:04d}-{number:02d}"
        if month in confirmed:
            results.append({
                "month": month,
                "status": "confirmed",
                "source": "linking",
                "photo_id": confirmed[month],
                "other_photo_ids": [],
                "candidates": [],
            })
            continue

        month_photos = by_month.get(month, [])
        eligible = [photo for photo in month_photos if photo.technical_score >= technical_min]
        candidates = distinct_candidates(eligible, window_seconds, hash_distance)
        results.append({
            "month": month,
            "status": "recommended" if candidates else "below_quality_threshold" if month_photos else "no_photos",
            "source": "album" if candidates else None,
            "photo_id": candidates[0].photo_id if candidates else None,
            "other_photo_ids": [photo.photo_id for photo in candidates[1:]],
            "photo_count": len(month_photos),
            "eligible_photo_count": len(eligible),
            "candidates": [
                {
                    "photo_id": photo.photo_id,
                    "technical_score": round(photo.technical_score, 4),
                    "aesthetic_score": round(photo.aesthetic_score, 4),
                }
                for photo in candidates
            ],
        })
    return results
