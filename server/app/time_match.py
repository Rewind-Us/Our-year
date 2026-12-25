"""두 사람이 찍은 시각을 맞춰 "같이 있었을 때"를 고르는 규칙 (KAN-143).

사진은 보지 않고 찍은 시각(분)만 봐요. 잇기 분석 전에 두 사람이 같은 때의 사진을 내게 하려고 써요.

    1. 내가 찍은 때와 친구가 찍은 때가 30분 안이면 한 쌍이에요. 분석도 30분까지만 비교해요(cross_tolerance_min).
       가까운 쌍부터 맺고, 한 사람당 5분에 한 번만 써요(연사 여러 장이 자리를 다 차지하지 않게요).
    2. 두 시간 넘게 비면 끊어서 만남으로 나눠요. 분석이 사진을 나누는 기준과 같아요(linking_v1/config.json event_gap_min).
    3. 쌍이 많은 만남부터, 한 만남에 몰지 않고 여러 만남에 돌아가며 순서를 줘요.
       한 쌍뿐인 만남은 따로 있다가 시각만 겹쳤을 때가 많아서 맨 뒤로 보내요.

두 사람 순서를 바꿔도 같은 쌍이 같은 순서로 나와요. 그래서 따로 골라도 서로 같은 때의 사진을 내요.
기준값은 가상 사진첩으로 골랐어요(ml/experiments/2026-12-26-linking-auto-pick).
"""

from bisect import bisect_left
from collections.abc import Iterable

WINDOW_MIN = 30
SLOT_MIN = 5
MEETING_GAP_MIN = 120
SIZE_POWER = 0.5
NEXT_PAIR = 0.7


def match_minutes(mine: Iterable[int], friend: Iterable[int]) -> list[int]:
    """친구도 그때 찍은 내 촬영 시각(epoch 분)을, 먼저 낼 순서로 돌려줘요."""
    theirs = sorted(set(friend))
    near = []
    for minute in sorted(set(mine)):
        at = bisect_left(theirs, minute - WINDOW_MIN)
        while at < len(theirs) and theirs[at] <= minute + WINDOW_MIN:
            near.append((abs(theirs[at] - minute), minute + theirs[at], minute, theirs[at]))
            at += 1
    near.sort()

    used_mine: set[int] = set()
    used_theirs: set[int] = set()
    pairs = []
    for gap, total, minute, other in near:
        if minute // SLOT_MIN in used_mine or other // SLOT_MIN in used_theirs:
            continue
        used_mine.add(minute // SLOT_MIN)
        used_theirs.add(other // SLOT_MIN)
        pairs.append((total, gap, minute))
    pairs.sort()  # total은 두 시각의 합이라 가운데 시각의 두 배예요. 누가 나인지와 상관없이 같은 순서예요.

    meetings: list[list[tuple[int, int, int]]] = []
    for pair in pairs:
        if meetings and pair[0] - meetings[-1][-1][0] <= 2 * MEETING_GAP_MIN:
            meetings[-1].append(pair)
        else:
            meetings.append([pair])

    ranked = []
    for meeting in meetings:
        weight = len(meeting) **SIZE_POWER
        for place, (total, gap, minute) in enumerate(sorted(meeting, key=lambda pair: (pair[1], pair[0]))):
            ranked.append((len(meeting) == 1, -weight * NEXT_PAIR**place, -total, minute))
    ranked.sort()
    return [minute for *_, minute in ranked]
