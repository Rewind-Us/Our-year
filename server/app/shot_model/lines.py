"""OCR 줄을 모델 입력 줄로 바꿔요. 잡음 줄 버리기, 줄 표시, 문단 합치기, 위치 숫자 8개.

줄은 {"t": 글자, "x", "y", "w", "h"}이고 좌표는 화면 크기로 나눈 0~1 값이에요. "c"는 OCR 신뢰도예요.
학습 전처리(prep_v1, template_filter, para_merge, line_feats)와 같은 계산이에요.
"""

import re
import statistics

UI_WORDS = {
    "출발", "도착", "예약", "공유", "전화", "문의", "알림받기", "지원하기", "팔로우", "팔로잉",
    "홈", "소식", "메뉴", "리뷰", "사진", "주변", "정보", "정보더보기", "저장", "저장됨", "내장소",
    "댓글올리기...", "댓글올리기", "댓글달기", "댓글달기...", "답글", "채용공고", "친구초대", "채팅",
    "MY", "더보기", "빠른응답", "NEW", "포지션", "경력구분", "기간", "특이사항", "스킬", "포지션상세",
    "합격보상", "응답률", "기업사이트에서지원하기", "메시지보내기", "좋아요", "구매하기", "장바구니",
    "BUY", "Instagram", "번역보기", "더보기...",
}
# 시도 + 시군구로 시작하는 줄만 주소로 봐요. 시도 이름으로 시작하는 가게 이름은 주소로 잡지 않아요.
REGION = re.compile(
    r"^(?:(?:서울|부산|대구|인천|광주|대전|울산)(?:특별시|광역시|시)?[가-힣]{1,3}(?:구|군)"
    r"|(?:경기|강원|충북|충남|전북|전남|경북|경남|제주)(?:도|특별자치도)?[가-힣]{1,3}(?:시|군)"
    r"|세종)"
)
ADDR = re.compile(r"[가-힣0-9]+(로|길)\s?\d+")
ONLY_NUM = re.compile(r"^[\d\s.,:·%/~\-+()개명천만kmKM]*$")
# 조회수, 올린 시각 같은 게시물 정보
META_LINE = re.compile(
    r"^([\d.,]+(만|억|천)?회?·?)?\d+(초|분|시간|일|주|개월|달|년)\s?전$"
    r"|^[\d.,]+(만|억|천)회?·|님외(여러명)?|^게시물$|^알림톡도착$"
)
# 채용, 쇼핑 화면의 부가 정보
EXTRA = re.compile(
    r"^(경력\d+개|연봉|\d\.\d+\(|\d+건리뷰|쿠폰받기|.*최대할인가|.*무료배송|배송비|일반배송|문의하기"
    r"|배송현황|반품정보|수거현황|선물하기|비슷한상품|\d+%[\d,]+원)"
)
PRICE = re.compile(
    r"\d{1,3}(,\d{3})+원|(\d{1,3}(,\d{3})+|\d{4,})\s?원|₩\s?\d|KRW\s?\d|\d{1,3}(,\d{3})+\s?KRW", re.I
)
HANDLE = re.compile(r"^@?[a-z0-9_.]{4,30}$")
BUTTON = re.compile(
    r"^(구매하기|바로구매|장바구니(담기)?|선물하기|지원하기|예약하기|공유하기|저장하기|다음|확인|취소|닫기|더보기"
    r"|사진저장하기|메시지보내기|팔로우|팔로잉)$"
)
BUY_BUTTONS = {"구매하기", "바로구매", "장바구니", "장바구니담기"}

TALL_RATIO = 1.7  # 높이/너비가 이보다 크면 휴대폰 전체 화면으로 봐요.
TOP_BAR, BOTTOM_BAR = 0.055, 0.07  # 상태바와 탭바 자리
MIN_HEIGHT_RATIO = 0.6  # 줄 높이 중앙값의 이 배보다 작은 글자는 버려요.

# 합치기 규칙의 가로 간격을 세로 비율로 바꾸는 값(학습 캡처의 960 x 443 화면)
SCREEN_RATIO = 960 / 443


def norm(text: str) -> str:
    return "".join(str(text).split())


def is_noise(line: dict) -> bool:
    text = norm(line["t"])
    if re.search(r"[A-Za-z]", text) and not re.search(r"[가-힣]", text) and line.get("c", 1) < 0.8:
        return True  # 흐릿한 영어를 억지로 읽은 줄
    return (
        len(text) < 2
        or text in UI_WORDS
        or bool(ONLY_NUM.match(text))
        or bool(META_LINE.search(text))
        or bool(EXTRA.match(text))
    )


def tag_lines(lines: list[dict]) -> list[dict]:
    """잡음과 버튼 줄을 버리고 줄마다 표시(tags)를 붙여요."""
    keep = [z for z in lines if not is_noise(z) and not BUTTON.match(norm(z["t"]))]
    if not keep:
        return []
    median = statistics.median(z["h"] for z in keep)
    prices = [z for z in lines if PRICE.search(norm(z["t"]))]
    has_buy = any(norm(z["t"]) in BUY_BUTTONS for z in lines)
    out = []
    for z in keep:
        text = norm(z["t"])
        tags = []
        if z["h"] >= 1.3 * median:
            tags.append("큰글씨")
        elif z["h"] < 0.8 * median:
            tags.append("작은글씨")
        tags.append(("위", "가운데", "아래")[min(2, int(z["y"] * 3))])
        if PRICE.search(text):
            tags.append("가격")
        elif has_buy and any(0 < p["y"] - z["y"] < 0.12 for p in prices):
            tags.append("가격위")
        if REGION.match(text) or ADDR.search(text):
            tags.append("주소")
        if HANDLE.match(text):
            tags.append("계정")
        out.append({"t": z["t"].strip(), "tags": tags, "x": z["x"], "y": z["y"], "w": z["w"], "h": z["h"]})
    return out


def vision_lines(ocr: dict) -> list[dict]:
    """아이폰 Vision이 읽은 줄(KAN-128)을 학습 때(vision_v2.py server_lines)와 같은 순서로 정리해 표시를 붙여요.

    ocr은 {"w": 화면 너비, "h": 화면 높이, "lines": 줄}이에요. gp2-v1은 이 처리를 거친 Vision 줄로 학습했어요.
    좌표를 반올림하면 문단 합치기가 달라져서 정렬할 때만 반올림해요.
    """
    lines = [z for z in ocr["lines"] if z["t"].strip()]
    if not lines:
        return []
    smallest = MIN_HEIGHT_RATIO * statistics.median(z["h"] for z in lines)
    tall = ocr["h"] / ocr["w"] > TALL_RATIO

    def keep(z: dict) -> bool:
        center = z["y"] + z["h"] / 2
        return z["h"] >= smallest and not (tall and not TOP_BAR <= center <= 1 - BOTTOM_BAR)

    return tag_lines(sorted(filter(keep, lines), key=lambda z: (round(z["y"], 4), round(z["x"], 4))))


def _rows(lines: list[dict]) -> list[list[dict]]:
    """같은 가로줄은 왼쪽부터, 가로줄은 위부터 읽는 순서로 묶어요."""
    rows: list[tuple[float, list[dict]]] = []
    for z in sorted(lines, key=lambda z: z["y"] + z["h"] / 2):
        center = z["y"] + z["h"] / 2
        if rows and abs(center - rows[-1][0]) < 0.5 * min(z["h"], rows[-1][1][0]["h"]):
            rows[-1][1].append(z)
        else:
            rows.append((center, [z]))
    return [sorted(row, key=lambda z: z["x"]) for _, row in rows]


def _box(unit: list[dict]) -> tuple[float, float, float, float]:
    """(왼쪽, 오른쪽, 위, 아래)"""
    return (
        min(z["x"] for z in unit),
        max(z["x"] + z["w"] for z in unit),
        min(z["y"] for z in unit),
        max(z["y"] + z["h"] for z in unit),
    )


def _same_paragraph(upper: list[dict], lower: list[dict]) -> bool:
    if any("가격" in z["tags"] for z in upper + lower):
        return False
    ux0, ux1, _, uy1 = _box(upper)
    lx0, lx1, ly0, _ = _box(lower)
    upper_h = sum(z["h"] for z in upper) / len(upper)
    lower_h = sum(z["h"] for z in lower) / len(lower)
    if min(upper_h, lower_h) / max(upper_h, lower_h) < 0.8:
        return False
    if not -0.3 * upper_h <= ly0 - uy1 <= 0.75 * upper_h:
        return False
    return abs(lx0 - ux0) <= 0.03 or abs((lx0 + lx1) / 2 - (ux0 + ux1) / 2) <= 0.03


def merge_lines(lines: list[dict]) -> list[dict]:
    """가로로 끊긴 조각과 여러 줄로 나뉜 문단을 한 줄로 합쳐요. 가격 줄은 위아래로 합치지 않아요."""
    units: list[list[dict]] = []
    for row in _rows(lines):
        current = [row[0]]
        for z in row[1:]:
            prev = current[-1]
            low, high = min(prev["h"], z["h"]), max(prev["h"], z["h"])
            if low / high >= 0.75 and z["x"] - (prev["x"] + prev["w"]) <= 0.5 * low * SCREEN_RATIO:
                current.append(z)
            else:
                units.append(current)
                current = [z]
        units.append(current)

    groups: list[list[list[dict]]] = []
    for unit in units:
        group = next((g for g in reversed(groups[-6:]) if _same_paragraph(g[-1], unit)), None)
        if group is None:
            groups.append([unit])
        else:
            group.append(unit)
    return [_join([z for unit in group for z in unit]) for group in groups]


def _join(parts: list[dict]) -> dict:
    if len(parts) == 1:  # 상자를 다시 계산하면 소수 오차가 생겨서 그대로 둬요.
        return dict(parts[0])
    x0, x1, y0, y1 = _box(parts)
    return {
        "t": " ".join(z["t"] for z in parts if z["t"]),
        "tags": list(dict.fromkeys(tag for z in parts for tag in z["tags"])),
        "x": x0,
        "y": y0,
        "w": x1 - x0,
        "h": y1 - y0,
    }


def line_features(lines: list[dict]) -> list[list[float]]:
    """줄마다 [x, y, w, h x 10, 최대 높이 대비, 가장 큰 줄인지, 두 번째 안인지, 글자 수(40자까지) / 40]"""
    heights = [float(z["h"]) for z in lines]
    tallest = max(heights, default=0) or 1.0
    order = sorted(range(len(lines)), key=lambda i: -heights[i])
    rank = {i: r for r, i in enumerate(order)}
    return [
        [
            float(z["x"]),
            float(z["y"]),
            float(z["w"]),
            heights[i] * 10,
            heights[i] / tallest,
            float(rank[i] == 0),
            float(rank[i] <= 1),
            min(len(z["t"]), 40) / 40,
        ]
        for i, z in enumerate(lines)
    ]
