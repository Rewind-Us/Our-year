"""OCR 결과(JSON 줄)에 앱별 템플릿을 적용해 잡음 줄을 버린다.

템플릿은 고정 좌표가 아니라 기준 글자(anchor)의 위치를 따라 움직인다.
순서: 기준 글자 찾기 -> 앱 판별 -> 기준 글자 기준으로 남길 영역(band) 정하기 -> 영역 밖과 앱 문구 버리기

- map: 같은 줄의 "출발", "도착" -> 버튼 위 카드(버튼 y - 0.2 ~ 버튼 y) + 버튼 아래 주소 줄
- comments: 위쪽의 "댓글" 머리말 -> 머리말 아래 댓글 본문(아이디, 답글 버튼 제외)
- job: 채용 기준 글자 2개 이상 -> 위쪽(0.1~0.6)에서 글자가 큰 줄 4개
- shop: "BUY", "구매", "장바구니" + 가격 줄 -> 가격 줄과 그 위 0.12 안의 상품명, 상품 사진 속 큰 글자, 주소창의 쇼핑몰 도메인
- insta_story: 아래쪽 "메시지 보내기" -> 계정 줄 아래부터 입력창 위까지
- insta_post: 위쪽 "팔로우" -> 계정 줄 아래 전체(이미지 속 글자, 캡션), 좋아요, 댓글 수, 시간 줄 제외
- alimtalk: "알림톡도착", "알림톡차단", "채널추가" -> "항목: 값" 줄(이어지는 줄 포함)과 완료, 확정, 예약 같은 상태 줄
- email: 위쪽 "받는사람" -> 제목(가장 큰 줄)과 제목 바로 아래 짧은 줄(보낸 곳 로고), 본문 버림
- map_full: 출발/도착 카드 없이 짧은 지명이 20줄 넘게 흩어진 지도 -> 위쪽 검색창 한 줄
- delivery: "함께주문", "메뉴추가", "배달·픽업" -> 관심사가 아닌 앱 화면이라 통째로 버린다(skip)
- generic: 기준 글자가 없으면 앱 문구, 숫자만 있는 줄, 조회수와 "N일 전" 같은 메타 줄을 버린다

출력에는 debug(찾은 기준 글자, 남긴 영역)를 넣어 과정을 그림으로 확인할 수 있게 한다.
사용: python template_filter.py ocr.jsonl > filtered.jsonl
"""

import json
import os
import re
import sys

CONDENSE = os.environ.get("CONDENSE", "1") == "1"

UI_WORDS = {
    "출발", "도착", "예약", "공유", "전화", "문의", "알림받기", "지원하기", "팔로우", "팔로잉",
    "홈", "소식", "메뉴", "리뷰", "사진", "주변", "정보", "정보더보기", "저장", "저장됨", "내장소",
    "댓글올리기...", "댓글올리기", "댓글달기", "댓글달기...", "답글", "채용공고", "친구초대", "채팅",
    "MY", "더보기", "빠른응답", "NEW", "포지션", "경력구분", "기간", "특이사항", "스킬", "포지션상세",
    "합격보상", "응답률", "기업사이트에서지원하기", "메시지보내기", "좋아요", "구매하기", "장바구니",
    "BUY", "Instagram", "번역보기", "더보기...",
}
JOB_ANCHORS = ["지원하기", "포지션", "경력구분", "합격보상", "채용공고", "포지션상세"]
SHOP_ANCHORS = ["BUY", "구매", "장바구니", "앱에서구매하기"]
# 시도 + 시군구로 시작하는 줄만 주소로 본다. "서울집시"(상호)처럼 시도 이름으로 시작하는 상호를 주소로 잡지 않도록
# 특별시와 광역시 뒤에는 "구, 군", 나머지 도 뒤에는 "시, 군"이 와야 한다.
REGION = re.compile(
    r"^(?:(?:서울|부산|대구|인천|광주|대전|울산)(?:특별시|광역시|시)?[가-힣]{1,3}(?:구|군)"
    r"|(?:경기|강원|충북|충남|전북|전남|경북|경남|제주)(?:도|특별자치도)?[가-힣]{1,3}(?:시|군)"
    r"|세종)")
ONLY_NUM = re.compile(r"^[\d\s.,:·%/~\-+()개명천만kmKM]*$")
PRICE = re.compile(r"\d{1,3}(,\d{3})+원")
DOMAIN = re.compile(r"[a-z0-9\-]+\.(com|kr|co\.kr|net|shop)", re.I)
# 조회수와 올린 시각(유튜브 목록), 게시물 메타(인스타를 캡처로 받은 경우)
META_LINE = re.compile(r"^([\d.,]+(만|억|천)?회?·?)?\d+(초|분|시간|일|주|개월|달|년)\s?전$|^[\d.,]+(만|억|천)회?·|님외(여러명)?|^게시물$|^알림톡도착$")
KV = re.compile(r"^[가-힣A-Za-z ]{1,8}:\s?\S")
STATUS = re.compile(r"완료|확정|예약|접수|결제|도착예정")
# 채용, 쇼핑 화면의 부가 정보(경력 수, 연봉, 평점, 리뷰 수, 쿠폰, 배송, 문의 버튼)
EXTRA = re.compile(r"^(경력\d+개|연봉|\d\.\d+\(|\d+건리뷰|쿠폰받기|.*최대할인가|.*무료배송|배송비|일반배송|문의하기|배송현황|반품정보|수거현황|선물하기|비슷한상품|\d+%[\d,]+원)")
DELIVERY = ["함께주문", "메뉴추가", "배달·픽업", "장보기·쇼핑"]
ADDR = re.compile(r"[가-힣0-9]+(로|길)\s?\d+")
INSTA_META = re.compile(r"^(좋아요|댓글\d|댓글.*모두보기|\d+(분|시간|일|주)전|조회\d)")


def norm(s):
    return "".join(str(s).split())


def find(lines, word, ylo=0.0, yhi=1.0, exact=False):
    out = []
    for z in lines:
        t = norm(z["t"])
        if ylo <= z["y"] <= yhi and ((t == word) if exact else (word.lower() in t.lower())):
            out.append(z)
    return out


def is_noise(z):
    t = norm(z["t"])
    if re.search(r"[A-Za-z]", t) and not re.search(r"[가-힣]", t) and z.get("c", 1) < 0.8:
        return True  # 흐릿한 영어를 억지로 읽은 줄(신뢰도 낮음)
    return (len(t) < 2 or t in UI_WORDS or bool(ONLY_NUM.match(t)) or bool(META_LINE.search(t))
            or bool(EXTRA.match(t)))


def condense(lines, cap=6):
    """긴 캡션과 본문에서 필요한 줄만: 큰 글씨(제목), 주소와 위치, 번호 매긴 항목, '항목: 값', 첫 줄."""
    if len(lines) <= 3:
        return lines
    hs = sorted(z["h"] for z in lines); med = hs[len(hs) // 2]
    out = []
    for i, z in enumerate(lines):
        t = norm(z["t"])
        if (i == 0 or z["h"] >= 1.2 * med or REGION.match(t) or ADDR.search(t) or "위치" in t or "→" in t
                or re.match(r"^\d{1,2}\.", t) or KV.match(z["t"].strip())):
            out.append(z)
    return out[:cap]


BADGES = {"place+", "재방문많은", "방문자많은", "새로오픈", "TV", "쿠폰", "예약", "N예약"}
META_SEG = re.compile(r"^(\d\.\d{1,2}|(리뷰|후기|방문자리뷰|블로그리뷰)[\d,.]+(천|만)?|\d+(\.\d+)?k?m|영업.*|.*라스트오더.*|.*에영업.*)$")


def segments(t):
    return [s.strip() for s in re.split(r"[·•]", t) if s.strip()]


def map_fields(card, below):
    """지도 카드에서 상호, 업종, 주소(없으면 지역)만 뽑는다. 별점, 리뷰 수, 거리, 영업 상태는 버린다."""
    rows = [z for z in sorted(card, key=lambda z: (z["y"], z["x"]))
            if norm(z["t"]) not in BADGES and not is_noise(z)]
    place = category = None
    if rows:
        name = max(rows, key=lambda z: z["h"])  # 카드에서 글자가 가장 큰 줄이 상호
        place = name["t"].strip()
        for z in rows:
            if z["y"] < name["y"] + name["h"] * 0.8 or REGION.match(norm(z["t"])):  # 상호와 같은 줄의 배지는 건너뜀
                continue
            segs = [s for s in segments(z["t"]) if not META_SEG.match(norm(s))]
            if segs:
                category = re.sub(r"[\d.]+$", "", segs[0]).strip() or None  # "한식4.91"처럼 붙은 별점 제거
                break
    address = None
    for z in sorted(below, key=lambda z: -len(norm(z["t"]))) + [z for z in rows if REGION.match(norm(z["t"]))]:
        segs = [s for s in segments(z["t"]) if REGION.match(norm(s))]
        if segs:
            address = re.sub(r"[<>∨√v]+$", "", segs[0]).strip()
            break
    if address is None:
        for z in rows:
            for s in segments(z["t"]):
                if REGION.match(norm(s)):
                    address = s.strip()
    return {"place": place, "category": category, "address": address}


def band(lines, lo, hi):
    return [z for z in lines if lo <= z["y"] <= hi]


def apply(r):
    lines = r["lines"]
    anchors, bands = [], []

    go = [z for z in lines if norm(z["t"]).startswith("출발") and 0.1 <= z["y"] <= 0.9]
    arrive = [z for z in lines if norm(z["t"]).startswith("도착") and 0.1 <= z["y"] <= 0.9]
    pair = [(g, a) for g in go for a in arrive if abs(g["y"] - a["y"]) < 0.02 and a["x"] > g["x"]]
    head = [z for z in find(lines, "댓글", 0.25, 0.6) if len(norm(z["t"])) <= 8]
    job = [z for z in lines if any(norm(z["t"]).startswith(w) for w in JOB_ANCHORS)]
    job_kinds = {w for w in JOB_ANCHORS for z in job if norm(z["t"]).startswith(w)}
    # 구매 버튼은 화면 아래쪽에 있다. 위쪽 탭의 "장바구니" 같은 아이콘 글자는 쓰지 않는다(주문 내역의 "구매확정"은 예외).
    shop = [z for z in lines if (z["y"] >= 0.5 and any(norm(z["t"]).startswith(w) for w in SHOP_ANCHORS))
            or norm(z["t"]).startswith("구매확정")]
    prices = [z for z in lines if PRICE.search(norm(z["t"]))]
    story = find(lines, "메시지보내기", 0.8, 1.0)
    follow = find(lines, "팔로우", 0.0, 0.25)
    talk = [z for z in lines if norm(z["t"]) in ("알림톡도착", "알림톡차단") or norm(z["t"]).endswith("채널추가")]
    mail = find(lines, "받는사람", 0.0, 0.2)
    short = [z for z in lines if len(norm(z["t"])) <= 6]
    scattered = len(lines) >= 25 and len(short) >= 0.6 * len(lines)

    if any(norm(z["t"]).startswith(w) or w in norm(z["t"]) for z in lines for w in DELIVERY):
        app = "delivery"
        keep = []
        anchors = [z for z in lines if any(w in norm(z["t"]) for w in DELIVERY)][:2]
    elif pair:
        app = "map"
        g, a = pair[0]
        by = min(g["y"], a["y"])
        anchors = [g, a]
        bands = [(by - 0.2, by - 0.005, "카드"), (by + 0.02, 1.0, "주소 줄만")]
        card = band(lines, by - 0.2, by - 0.005)
        below = [z for z in band(lines, by + 0.02, 1.0) if REGION.match(norm(z["t"]))]
        fields = map_fields(card, below)
        keep = [dict(card[0] if card else g, t=v) for v in (fields["place"], fields["category"], fields["address"]) if v]
    elif head:
        app = "comments"
        hy = min(z["y"] for z in head)
        anchors = head[:1]
        bands = [(hy + 0.01, 0.93, "댓글 본문")]
        keep = [z for z in band(lines, hy + 0.01, 0.93)
                if not norm(z["t"]).startswith("@") and not norm(z["t"]).startswith("답글")]
    elif len(job_kinds) >= 2:
        app = "job"
        anchors = job
        bands = [(0.1, 0.6, "큰 글씨 4줄")]
        top = [z for z in band(lines, 0.1, 0.6) if not is_noise(z)]
        keep = sorted(top, key=lambda z: -z["h"])[:4]
    elif shop and prices:
        app = "shop"
        anchors = shop + prices
        keep = []
        for p in prices:
            bands.append((p["y"] - 0.12, p["y"] + p["h"], "상품명과 가격"))
            keep += band(lines, p["y"] - 0.12, p["y"] + p["h"])
        # 상품 사진 속 큰 글자(브랜드, 시리즈 이름): 화면 위 머리 아래부터 첫 상품명 영역 전까지, 글자가 큰 줄만
        img_hi = min(p["y"] for p in prices) - 0.12
        big = [z for z in band(lines, 0.15, img_hi) if z["h"] >= 0.028 and len(norm(z["t"])) >= 4
               and re.search(r"[A-Za-z가-힣]", z["t"])]
        if big:
            bands.append((0.15, img_hi, "상품 사진 속 큰 글자"))
            keep += big
        top_domain = [z for z in band(lines, 0.0, 0.12) if DOMAIN.search(norm(z["t"]))]
        if top_domain:
            bands.append((0.0, 0.12, "쇼핑몰 주소"))
            keep += top_domain
    elif talk:
        app = "alimtalk"
        anchors = talk[:2]
        bands = [(0.0, 1.0, "항목: 값 줄과 상태 줄")]
        keep, prev = [], None
        for z in sorted(lines, key=lambda z: (z["y"], z["x"])):
            t = norm(z["t"])
            if KV.match(z["t"].strip()) or STATUS.search(t):
                keep.append(z); prev = z
            elif prev is not None and KV.match(prev["t"].strip()) and 0 < z["y"] - prev["y"] < 0.03 and ":" not in t:
                keep.append(z); prev = None  # 길어서 다음 줄로 넘어간 값
            else:
                prev = None
    elif mail:
        app = "email"
        my = min(z["y"] for z in mail)
        anchors = mail[:1]
        head = [z for z in band(lines, my + 0.02, my + 0.25) if not is_noise(z)]
        keep = []
        if head:
            subj = max(head, key=lambda z: z["h"])
            keep = [subj] + [z for z in band(lines, subj["y"] + 0.01, subj["y"] + 0.15) if len(norm(z["t"])) <= 12]
            bands = [(subj["y"], subj["y"] + 0.15, "제목과 보낸 곳")]
    elif scattered:
        app = "map_full"
        top = [z for z in band(lines, 0.03, 0.15) if not is_noise(z) and len(norm(z["t"])) >= 3]
        keep = sorted(top, key=lambda z: -z["h"])[:1]
        anchors = keep
        bands = [(0.03, 0.15, "검색창")]
    elif story:
        app = "insta_story"
        sy = min(z["y"] for z in story)
        anchors = story
        bands = [(0.1, sy - 0.01, "스토리 본문")]
        keep = band(lines, 0.1, sy - 0.01)
    elif follow:
        app = "insta_post"
        f = follow[0]
        anchors = [f]
        bands = [(f["y"] + f["h"] + 0.005, 1.0, "이미지 글자와 캡션")]
        keep = [z for z in band(lines, f["y"] + f["h"] + 0.005, 1.0)
                if not INSTA_META.match(norm(z["t"]))]
    else:
        app = "generic"
        keep = lines

    seen, out = set(), []
    for z in sorted(keep, key=lambda z: (z["y"], z["x"])):
        k = (z["t"], z["y"], z["x"])
        if k in seen or is_noise(z):
            continue
        seen.add(k)
        out.append(z)
    # 긴 캡션, 댓글, 본문은 필요한 줄만 남긴다
    if CONDENSE and app in ("insta_post", "insta_story", "comments", "generic"):
        out = condense(out)
    debug = {"anchors": [{"t": z["t"], "x": z["x"], "y": z["y"], "w": z["w"], "h": z["h"]} for z in anchors],
             "bands": [[round(max(0, lo), 4), round(min(1, hi), 4), label] for lo, hi, label in bands]}
    return dict(r, app=app, lines=out, all_lines=lines, debug=debug, skip=(app == "delivery"))


def main():
    for l in open(sys.argv[1], encoding="utf-8"):
        print(json.dumps(apply(json.loads(l)), ensure_ascii=False))


if __name__ == "__main__":
    main()
