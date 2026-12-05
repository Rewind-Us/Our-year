"""KAN-42 베타 숫자 테스트: 후보 고르기(달마다 2개 → 점수 순), 분석 대상 연도.

API 흐름 테스트(36개 중 24개, 2026년 밖 사진 제외)는 test_candidates.py, 사진 줄이기는 test_image_resize.py에 있어요.
"""

from datetime import UTC, date, datetime

from app import analysis
from app.analysis import CandidateDraft, SubmittedPhoto, in_target_year, pick_by_month
from app.models import MAX_CANDIDATES

# --- 후보 고르기 ---


def draft(month: int, day: int) -> CandidateDraft:
    return CandidateDraft(photo_ids=[f"{month}-{day}"], event_date=date(2026, month, day))


def names(drafts):
    return [d.photo_ids[0] for d in drafts]


def test_pick_by_month_example_from_docstring():
    """3월 5개, 7월 1개, 12월 2개 → 달마다 1등, 달마다 2등, 남는 자리는 좋은 순서(3월 ③④⑤)."""
    ranked = [draft(3, 1), draft(3, 2), draft(12, 1), draft(3, 3), draft(7, 1), draft(3, 4), draft(12, 2), draft(3, 5)]
    assert names(pick_by_month(ranked)) == ["3-1", "12-1", "7-1", "3-2", "12-2", "3-3", "3-4", "3-5"]


def test_pick_by_month_fills_by_score_when_tier_is_too_long():
    """한 차례 안에서 자리가 모자라면 좋은 후보부터 들어가요."""
    ranked = [draft(5, 1), draft(1, 1), draft(5, 2), draft(9, 1), draft(1, 2)]
    assert names(pick_by_month(ranked, limit=2)) == ["5-1", "1-1"]
    assert names(pick_by_month(ranked, limit=4)) == ["5-1", "1-1", "9-1", "5-2"]


def test_pick_by_month_caps_at_max_candidates():
    ranked = [draft(month, day) for day in range(1, 6) for month in range(1, 13)]  # 60개
    picked = pick_by_month(ranked)
    assert len(picked) == MAX_CANDIDATES == 24
    assert {(d.event_date.month, d.event_date.day) for d in picked} == {
        (month, day) for month in range(1, 13) for day in (1, 2)
    }


def test_in_target_year_uses_korean_date():
    def at(value):
        return SubmittedPhoto("p", "u", datetime.fromisoformat(value).astimezone(UTC))

    assert in_target_year(at("2026-01-01T00:00:00+09:00"), 2026)
    assert in_target_year(at("2026-12-31T23:59:59+09:00"), 2026)
    assert not in_target_year(at("2025-12-31T23:59:59+09:00"), 2026)
    assert not in_target_year(at("2027-01-01T00:00:00+09:00"), 2026)  # UTC로는 2026-12-31 15:00
    assert not in_target_year(SubmittedPhoto("p", "u", None), 2026)


def test_fake_candidates_use_pick_by_month():
    t = datetime(2026, 3, 1, 3, 0, tzinfo=UTC)
    photos = [SubmittedPhoto("a", "a", t), SubmittedPhoto("b", "b", t)]
    assert len(analysis.find_fake_candidates(photos)) == 1
