"""모델 세 개의 확률을 평균하고 서버가 쓰는 이름으로 바꿔요. torch 없이 돌아요."""

from dataclasses import dataclass

# 순서는 모델 출력 칸 순서예요. 서버 분류 목록의 순서와 달라서 이름으로 연결해요.
INTERESTS = ("음식", "여행", "문화생활", "공부", "취미", "쇼핑", "아님")
SKIP = INTERESTS.index("아님")
CATEGORY_IDS = {
    "음식": "food",
    "여행": "travel",
    "문화생활": "culture",
    "공부": "study",
    "취미": "hobby",
    "쇼핑": "shopping",
}
ACTIONS = (
    "VISIT", "EAT", "EXPERIENCE", "TRAVEL", "STAY", "WATCH",
    "BUY", "LEARN", "ACHIEVE", "APPLY", "DO", "OTHER",
)
MAX_CANDIDATES = 3


@dataclass(frozen=True)
class SlotOutput:
    """대상이나 활동 하나. probs는 줄마다 확률이고 마지막 칸은 "없음"이에요. texts는 줄마다 잘라 낸 글자예요."""

    probs: list[float]
    texts: list[str]


@dataclass(frozen=True)
class ModelOutput:
    interests: list[float]
    actions: list[float]
    target: SlotOutput
    activity: SlotOutput


@dataclass(frozen=True)
class Prediction:
    target: str | None
    title_candidates: tuple[str, ...]
    activity: str | None
    action_type: str
    category_id: str
    p_skip: float


def _mean(rows: list[list[float]]) -> list[float]:
    return [sum(values) / len(rows) for values in zip(*rows, strict=True)]


def _argmax(values: list[float]) -> int:
    return max(range(len(values)), key=values.__getitem__)


def _pick(slots: list[SlotOutput]) -> tuple[str | None, list[str]]:
    """(고른 글자, 확률순 후보). "없음" 확률이 가장 높은 줄 이상이면 고른 글자는 None이에요."""
    *lines, none = _mean([slot.probs for slot in slots])
    order = sorted(range(len(lines)), key=lambda i: -lines[i])[:MAX_CANDIDATES]
    # 자른 글자는 그 줄에 확률을 가장 높게 준 모델의 것을 써요.
    texts = [max(slots, key=lambda slot: slot.probs[i]).texts[i] for i in order]
    if not order or none >= lines[order[0]]:
        return None, texts
    return texts[0] or None, texts


def combine(outputs: list[ModelOutput]) -> Prediction:
    interests = _mean([output.interests for output in outputs])
    target, candidates = _pick([output.target for output in outputs])
    activity, _ = _pick([output.activity for output in outputs])
    return Prediction(
        target=target,
        title_candidates=tuple(dict.fromkeys(text for text in candidates if text)),
        activity=activity,
        action_type=ACTIONS[_argmax(_mean([output.actions for output in outputs]))],
        category_id=CATEGORY_IDS[INTERESTS[_argmax(interests[:SKIP])]],
        p_skip=min(1.0, max(0.0, interests[SKIP])),
    )
