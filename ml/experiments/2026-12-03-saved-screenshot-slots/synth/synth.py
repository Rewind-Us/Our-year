#!/usr/bin/env python3
"""가짜 휴대폰 스크린샷 합성 (Pillow, 외부 이미지/로고 없음).

사용:
    python synth.py --out synth --n 120 --seed 0
    python synth.py --out synth --n 12 --seed 0 --preview synth/preview.png

앱 유형 6개:
    insta_post, insta_story, youtube, map_place, job_alert, shop_product

출력:
    synth_0000_insta_post.png ...
    synth_gold.json  {"파일": {"app", "keywords", "action"}}

변이:
    라이트/다크, 기기 크기 3종, 글꼴 0.9~1.2배, 오버레이 위치.
"""

import argparse
import json
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFont

FONT_PATH = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
DEVICES = [(1080, 2400), (1170, 2532), (1290, 2796)]
APPS = ["insta_post", "insta_story", "youtube", "map_place", "job_alert", "shop_product"]

THEMES = {
    "light": {
        "bg": "#ffffff",
        "fg": "#111111",
        "muted": "#737373",
        "line": "#e6e6e6",
        "card": "#ffffff",
        "soft": "#f3f4f6",
        "accent": "#2f6bff",
        "accent_fg": "#ffffff",
        "map_bg": "#eef0f2",
        "grid": "#dde1e5",
        "road": "#ffffff",
        "bubble": "#ffffff",
        "chat_bg": "#f2f3f5",
    },
    "dark": {
        "bg": "#0e0e10",
        "fg": "#f4f4f5",
        "muted": "#a1a1aa",
        "line": "#2a2a2e",
        "card": "#18181b",
        "soft": "#232327",
        "accent": "#5b8cff",
        "accent_fg": "#ffffff",
        "map_bg": "#1b1d21",
        "grid": "#2a2e35",
        "road": "#3a3f47",
        "bubble": "#1f1f23",
        "chat_bg": "#111114",
    },
}

PLACES = [
    {"name": "카페 산아래", "category": "카페", "hood": "망원동", "region": "서울 마포구", "street": "와우산로", "no": "21"},
    {"name": "모래재 베이커리", "category": "베이커리", "hood": "성수동", "region": "서울 성동구", "street": "연무장길", "no": "14"},
    {"name": "청록 국수집", "category": "국수집", "hood": "연남동", "region": "서울 마포구", "street": "성미산로", "no": "88"},
    {"name": "다락 서점", "category": "서점", "hood": "서촌", "region": "서울 종로구", "street": "자하문로", "no": "37"},
    {"name": "소소 브런치", "category": "브런치", "hood": "한남동", "region": "서울 용산구", "street": "이태원로", "no": "52"},
    {"name": "오후세시 바", "category": "바", "hood": "을지로", "region": "서울 중구", "street": "을지로", "no": "19"},
    {"name": "나무결 고기집", "category": "고기집", "hood": "잠실", "region": "서울 송파구", "street": "잠실로", "no": "240"},
    {"name": "별밤 식당", "category": "식당", "hood": "강남", "region": "서울 강남구", "street": "강남대로", "no": "102"},
    {"name": "온도 커피", "category": "카페", "hood": "노원", "region": "서울 노원구", "street": "노해로", "no": "61"},
    {"name": "골목끝 카페", "category": "카페", "hood": "익선동", "region": "서울 종로구", "street": "수표로", "no": "28"},
    {"name": "느린집 식당", "category": "식당", "hood": "삼청동", "region": "서울 종로구", "street": "삼청로", "no": "73"},
    {"name": "종이비행기 베이커리", "category": "베이커리", "hood": "홍대", "region": "서울 마포구", "street": "홍익로", "no": "9"},
]

TRAVELS = [
    {"city": "파리", "landmark": "에펠탑", "country": "프랑스"},
    {"city": "교토", "landmark": "청수사", "country": "일본"},
    {"city": "다낭", "landmark": "미케비치", "country": "베트남"},
    {"city": "제주", "landmark": "성산일출봉", "country": "대한민국"},
    {"city": "부산", "landmark": "해운대", "country": "대한민국"},
    {"city": "강릉", "landmark": "경포대", "country": "대한민국"},
    {"city": "여수", "landmark": "돌산대교", "country": "대한민국"},
    {"city": "경주", "landmark": "불국사", "country": "대한민국"},
    {"city": "뉴욕", "landmark": "센트럴파크", "country": "미국"},
    {"city": "바르셀로나", "landmark": "사그라다파밀리아", "country": "스페인"},
    {"city": "타이베이", "landmark": "지우펀", "country": "대만"},
    {"city": "오사카", "landmark": "도톤보리", "country": "일본"},
]

BOOKS = [
    {"title": "밤의 도서관", "author": "김하늘"},
    {"title": "느린 산책", "author": "이서윤"},
    {"title": "바다가 보이는 방", "author": "박도현"},
    {"title": "종이 달", "author": "최유진"},
    {"title": "겨울 수선", "author": "정민서"},
    {"title": "작은 항해", "author": "한지우"},
    {"title": "골목의 온도", "author": "오세린"},
    {"title": "새벽의 문장", "author": "윤가람"},
]

MOVIES = [
    {"title": "마지막 정류장", "director": "서재현"},
    {"title": "여름의 문", "director": "문지영"},
    {"title": "파도 위에서", "director": "강태오"},
    {"title": "오래된 카메라", "director": "임소라"},
    {"title": "별을 세는 밤", "director": "백준호"},
]

EXHIBITIONS = [
    {"title": "빛의 방", "venue": "모래갤러리"},
    {"title": "종이 정원", "venue": "청록아트홀"},
    {"title": "도시의 밤", "venue": "다락전시관"},
    {"title": "느린 풍경", "venue": "온도뮤지엄"},
    {"title": "색을 걷다", "venue": "골목갤러리"},
]

PRODUCTS = [
    {"name": "오버핏 후드 집업", "price": "39,900원", "brand": "모래상점"},
    {"name": "코튼 루즈 셔츠", "price": "29,800원", "brand": "청록마켓"},
    {"name": "와이드 데님 팬츠", "price": "45,000원", "brand": "다락웨어"},
    {"name": "가죽 스니커즈", "price": "68,000원", "brand": "골목상회"},
    {"name": "울 머플러", "price": "24,500원", "brand": "온도생활"},
    {"name": "캔버스 백", "price": "19,900원", "brand": "종이비행기"},
    {"name": "세라믹 머그", "price": "14,000원", "brand": "느린집"},
    {"name": "무선 이어폰", "price": "89,000원", "brand": "별밤테크"},
    {"name": "릴랙스 팬츠", "price": "32,000원", "brand": "모래상점"},
    {"name": "니트 카디건", "price": "42,900원", "brand": "청록마켓"},
]

COMPANIES = [
    {"name": "하늘소프트", "position": "프론트엔드 개발자"},
    {"name": "모래시계랩스", "position": "백엔드 개발자"},
    {"name": "청록데이터", "position": "데이터 분석가"},
    {"name": "다락커머스", "position": "프로덕트 디자이너"},
    {"name": "별밤미디어", "position": "콘텐츠 에디터"},
    {"name": "온도테크", "position": "iOS 개발자"},
    {"name": "골목길스튜디오", "position": "마케팅 매니저"},
    {"name": "느린집컴퍼니", "position": "QA 엔지니어"},
]

HANDLES = ["dami.log", "travel_note_", "book.byeol", "seoul_walk", "slow.table", "film.room"]
CHANNELS = ["한입서울", "느린여행", "책읽는밤", "골목식당", "주말기록", "페이지터너"]
PHOTO_PALETTES = [
    ("#f6d365", "#fda085"),
    ("#a1c4fd", "#c2e9fb"),
    ("#d4fc79", "#96e6a1"),
    ("#fbc2eb", "#a6c1ee"),
    ("#ffecd2", "#fcb69f"),
    ("#84fab0", "#8fd3f4"),
    ("#e0c3fc", "#8ec5fc"),
    ("#f093fb", "#f5576c"),
]

_font_cache = {}


def get_font(size, bold=False):
    key = (max(8, int(round(size))), bold)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(
            FONT_PATH, key[0], index=6 if bold else 0
        )
    return _font_cache[key]


def rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def mix(c1, c2, t):
    a, b = rgb(c1), rgb(c2)
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def gradient(draw, box, c1, c2, vertical=True):
    x0, y0, x1, y1 = [int(v) for v in box]
    if x1 <= x0 or y1 <= y0:
        return
    steps = max(2, (y1 - y0) if vertical else (x1 - x0))
    for i in range(steps):
        t = i / float(steps - 1)
        color = mix(c1, c2, t)
        if vertical:
            draw.line([(x0, y0 + i), (x1, y0 + i)], fill=color)
        else:
            draw.line([(x0 + i, y0), (x0 + i, y1)], fill=color)


def wrap_text(draw, s, px, max_w, bold=False):
    fnt = get_font(px, bold)
    lines = []
    current = ""
    for word in s.split():
        trial = (current + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_w:
            current = trial
            continue
        if current:
            lines.append(current)
            current = ""
        if draw.textlength(word, font=fnt) <= max_w:
            current = word
            continue
        part = ""
        for ch in word:
            if draw.textlength(part + ch, font=fnt) <= max_w:
                part += ch
            else:
                if part:
                    lines.append(part)
                part = ch
        current = part
    if current:
        lines.append(current)
    return lines


def draw_lines(draw, x, y, lines, px, fill, bold=False, anchor="la", line_gap=1.28):
    for line in lines:
        draw.text((x, y), line, font=get_font(px, bold), fill=fill, anchor=anchor)
        y += px * line_gap
    return y


def shadow_text(draw, xy, s, px, fill, bold=True, anchor="ma"):
    x, y = xy
    draw.text(
        (x + max(1, px * 0.035), y + max(1, px * 0.045)),
        s,
        font=get_font(px, bold),
        fill=(0, 0, 0),
        anchor=anchor,
    )
    draw.text((x, y), s, font=get_font(px, bold), fill=fill, anchor=anchor)


def status_bar(draw, W, H, th, F):
    y = H * 0.016
    draw.text((W * 0.06, y), "9:41", font=get_font(F(32), True), fill=th["fg"])
    draw.text((W * 0.795, y), "5G", font=get_font(F(30), True), fill=th["fg"])
    draw.text((W * 0.855, y), "87%", font=get_font(F(28)), fill=th["fg"])
    bx = W * 0.925
    by = H * 0.019
    bw = W * 0.055
    bh = H * 0.011
    draw.rounded_rectangle(
        (bx, by, bx + bw, by + bh),
        radius=bh * 0.3,
        outline=th["fg"],
        width=max(1, int(W * 0.002)),
    )
    draw.rectangle(
        (bx + bw * 0.12, by + bh * 0.18, bx + bw * 0.78, by + bh * 0.82),
        fill=th["fg"],
    )


def avatar(draw, cx, cy, d, color, letter, W):
    draw.ellipse((cx - d / 2, cy - d / 2, cx + d / 2, cy + d / 2), fill=color)
    draw.text(
        (cx, cy),
        letter,
        font=get_font(d * 0.42, True),
        fill=(255, 255, 255),
        anchor="mm",
    )


def button(draw, box, label, px, fill, fg, outline=None, radius=None, width=None):
    x0, y0, x1, y1 = box
    r = radius if radius is not None else (y1 - y0) / 2
    draw.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=r,
        fill=fill,
        outline=outline,
        width=width or 1,
    )
    draw.text(
        ((x0 + x1) / 2, (y0 + y1) / 2),
        label,
        font=get_font(px, True),
        fill=fg,
        anchor="mm",
    )


def heart(draw, cx, cy, size, color, filled=False, width=3):
    pts = [
        (cx, cy + size * 0.48),
        (cx - size * 0.55, cy - size * 0.06),
        (cx - size * 0.50, cy - size * 0.44),
        (cx - size * 0.20, cy - size * 0.50),
        (cx, cy - size * 0.26),
        (cx + size * 0.20, cy - size * 0.50),
        (cx + size * 0.50, cy - size * 0.44),
        (cx + size * 0.55, cy - size * 0.06),
    ]
    if filled:
        draw.polygon(pts, fill=color)
    else:
        draw.polygon(pts, outline=color, width=width)


def speech_bubble(draw, cx, cy, size, color, filled=False, width=3):
    r = size * 0.42
    box = (cx - r, cy - r * 0.8, cx + r, cy + r * 0.55)
    draw.rounded_rectangle(box, radius=size * 0.18, outline=color, width=width)
    draw.polygon(
        [(cx - r * 0.45, cy + r * 0.5), (cx - r * 0.15, cy + r * 0.95), (cx - r * 0.05, cy + r * 0.45)],
        fill=color,
    )


def share_icon(draw, cx, cy, size, color, width=3):
    draw.line([(cx - size * 0.5, cy + size * 0.35), (cx + size * 0.45, cy - size * 0.45)], fill=color, width=width)
    draw.polygon(
        [(cx + size * 0.45, cy - size * 0.45), (cx + size * 0.18, cy - size * 0.42), (cx + size * 0.42, cy - size * 0.16)],
        fill=color,
    )


def star(draw, cx, cy, r, color):
    pts = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = r if i % 2 == 0 else r * 0.45
        pts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(pts, fill=color)


def play_icon(draw, cx, cy, r, fg, bg):
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fg)
    draw.polygon(
        [(cx - r * 0.28, cy - r * 0.42), (cx - r * 0.28, cy + r * 0.42), (cx + r * 0.45, cy)],
        fill=bg,
    )


def pin(draw, cx, cy, size, color, inner):
    r = size * 0.38
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    draw.ellipse((cx - r * 0.42, cy - r * 0.42, cx + r * 0.42, cy + r * 0.42), fill=inner)
    draw.polygon([(cx - r * 0.55, cy + r * 0.62), (cx + r * 0.55, cy + r * 0.62), (cx, cy + size * 0.72)], fill=color)


def photo_area(draw, box, rng, c1, c2):
    gradient(draw, box, c1, c2)
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    for _ in range(3):
        cx = x0 + rng.uniform(0.1, 0.9) * w
        cy = y0 + rng.uniform(0.1, 0.9) * h
        r = rng.uniform(0.08, 0.26) * min(w, h)
        color = mix(c1, c2, rng.uniform(0.25, 0.75))
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    draw.rounded_rectangle(
        (x0 + w * 0.12, y0 + h * 0.16, x0 + w * 0.46, y0 + h * 0.36),
        radius=min(w, h) * 0.03,
        fill=mix(c1, "#ffffff", 0.45),
    )


EAT = {"카페", "베이커리", "국수집", "브런치", "고기집", "식당"}


def place_action(p):
    return "먹기" if p["category"] in EAT else "가기"


def make_content(app, rng):
    if app == "insta_post":
        topic = rng.choice(["place", "travel", "book", "movie"])
        handle = rng.choice(HANDLES)
        if topic == "place":
            p = rng.choice(PLACES)
            overlay = [p["name"], f'{p["hood"]} {p["category"]}']
            caption = f'{p["region"]} {p["hood"]} · {p["category"]} · 다음에 또 가자'
            keywords = [p["name"], p["category"], p["region"]]
            action = place_action(p)
        elif topic == "travel":
            t = rng.choice(TRAVELS)
            overlay = [t["city"], t["landmark"]]
            caption = f'{t["city"]} 여행 기록 · {t["landmark"]}'
            keywords = [t["city"], t["landmark"]]
            action = "여행"
        elif topic == "book":
            b = rng.choice(BOOKS)
            overlay = [b["title"], b["author"]]
            caption = f'{b["title"]} · {b["author"]} · 다 읽고 나서'
            keywords = [b["title"], b["author"]]
            action = "읽기"
        else:
            m = rng.choice(MOVIES)
            overlay = [m["title"]]
            caption = f'{m["title"]} · {m["director"]} · 주말에 보기'
            keywords = [m["title"]]
            action = "보기"
        return {
            "app": app,
            "handle": handle,
            "overlay": overlay,
            "caption": caption,
            "keywords": keywords,
            "ui": [handle, "팔로우", "좋아요"],
            "action": action,
            "likes": rng.choice([124, 892, 1204, 2310, 3480]),
            "comments": rng.choice([12, 38, 91, 144]),
            "time": rng.choice(["2시간 전", "5시간 전", "1일 전"]),
            "palette": rng.choice(PHOTO_PALETTES),
        }

    if app == "insta_story":
        kind = rng.choice(["question", "product"])
        handle = rng.choice(HANDLES)
        if kind == "question":
            p = rng.choice(PLACES)
            sticker = [f'{p["name"]} 가 본 사람?', p["region"]]
            keywords = [p["name"], p["region"]]
            action = place_action(p)
            product = None
        else:
            product = rng.choice(PRODUCTS)
            sticker = [product["name"], product["price"]]
            keywords = sticker
            action = "사기"
        return {
            "app": app,
            "kind": kind,
            "handle": handle,
            "sticker": sticker,
            "product": product,
            "keywords": keywords,
            "ui": [handle, "메시지 보내기"],
            "action": action,
            "time": rng.choice(["2시간 전", "4시간 전", "8시간 전"]),
            "palette": rng.choice(PHOTO_PALETTES),
        }

    if app == "youtube":
        kind = rng.choice(["맛집", "산책", "여행", "책", "영화", "전시"])
        channel = rng.choice(CHANNELS)
        if kind == "맛집":
            p = rng.choice(PLACES)
            title = f'{p["hood"]} {p["category"]} 맛집 | {p["name"]}'
            others = rng.sample([q for q in PLACES if q is not p], 3)
            recs = [f'{q["hood"]} {q["category"]} 추천 | {q["name"]}' for q in others]
            action = place_action(p)
        elif kind == "산책":
            p = rng.choice(PLACES)
            title = f'{p["hood"]} 동네 산책 브이로그 | {p["name"]}'
            others = rng.sample([q for q in PLACES if q is not p], 3)
            recs = [f'{q["hood"]} 산책 코스 | {q["name"]}' for q in others]
            action = "가기"
        elif kind == "영화":
            m = rng.choice(MOVIES)
            title = f'{m["title"]} 리뷰 | {m["director"]} 감독'
            others = rng.sample([q for q in MOVIES if q is not m], 3)
            recs = [f'영화 리뷰 | {q["title"]}' for q in others]
            action = "보기"
        elif kind == "전시":
            e = rng.choice(EXHIBITIONS)
            title = f'전시 리뷰 | {e["title"]} @{e["venue"]}'
            others = rng.sample([q for q in EXHIBITIONS if q is not e], 3)
            recs = [f'전시 추천 | {q["title"]}' for q in others]
            action = "보기"
        elif kind == "여행":
            t = rng.choice(TRAVELS)
            title = f'{t["city"]} 3박 4일 | {t["landmark"]}'
            others = rng.sample([q for q in TRAVELS if q is not t], 3)
            recs = [f'{q["city"]} 여행 브이로그 | {q["landmark"]}' for q in others]
            action = "여행"
        else:
            b = rng.choice(BOOKS)
            title = f'이번 달 읽은 책 | {b["title"]}'
            others = rng.sample([q for q in BOOKS if q is not b], 3)
            recs = [f'책 리뷰 | {q["title"]}' for q in others]
            action = "읽기"
        views = f'조회수 {rng.choice([3, 5, 8, 12, 18, 24, 31, 47])}만회 · {rng.choice(["1일", "3일", "1주", "2주"])} 전'
        subs = f'구독자 {rng.choice([2.1, 4.8, 8.2, 12.4, 21.7])}만명'
        return {
            "app": app,
            "kind": kind,
            "title": title,
            "channel": channel,
            "recs": recs,
            "keywords": [title, channel],
            "related": list(recs),
            "ui": [views, subs, "구독", "다음 동영상"],
            "action": action,
            "views": views,
            "subs": subs,
            "palette": rng.choice(PHOTO_PALETTES),
        }

    if app == "map_place":
        p = rng.choice(PLACES)
        nearby = rng.sample([q for q in PLACES if q is not p], 4)
        rating = round(rng.uniform(4.1, 4.9), 1)
        return {
            "app": app,
            "place": p,
            "nearby": [q["name"] for q in nearby],
            "rating": rating,
            "reviews": rng.choice([84, 213, 508, 1208, 2314]),
            "keywords": [p["name"], p["category"], p["region"]],
            "ui": [f"{rating}", "출발", "도착"],
            "action": place_action(p),
        }

    if app == "job_alert":
        c = rng.choice(COMPANIES)
        note = rng.choice(
            [
                "채용 담당자가 확인하면 안내드릴게요.",
                "지원서가 정상적으로 접수되었습니다.",
                "결과는 등록하신 이메일로 알려드립니다.",
            ]
        )
        return {
            "app": app,
            "company": c["name"],
            "position": c["position"],
            "note": note,
            "keywords": [c["name"], c["position"]],
            "ui": ["지원 완료", note.rstrip(".")],
            "action": "입사하기",
            "time": rng.choice(["오후 2:14", "오전 10:32", "오후 6:05"]),
        }

    p = rng.choice(PRODUCTS)
    delivery = rng.choice(["무료배송 · 내일 도착", "무료배송 · 2~3일 소요", "오늘 출발"])
    return {
        "app": app,
        "product": p,
        "keywords": [p["brand"], p["name"], p["price"]],
        "ui": ["구매하기", "장바구니", delivery],
        "action": "사기",
        "delivery": delivery,
        "palette": rng.choice(PHOTO_PALETTES),
    }


def render_insta_post(draw, W, H, th, rng, c, F):
    status_bar(draw, W, H, th, F)
    mx = W * 0.06
    top = H * 0.055
    av = W * 0.095
    color = mix(th["accent"], "#ff8a5c", rng.random())
    avatar(draw, mx + av / 2, top + av / 2, av, color, c["handle"][0].upper(), W)

    draw.text(
        (mx + av + W * 0.03, top + H * 0.004),
        c["handle"],
        font=get_font(F(31), True),
        fill=th["fg"],
    )
    draw.text(
        (mx + av + W * 0.03, top + H * 0.025),
        "서울 · " + c["time"],
        font=get_font(F(24)),
        fill=th["muted"],
    )

    bw, bh = W * 0.20, H * 0.036
    button(
        draw,
        (W - mx - bw, top + bh * 0.2, W - mx, top + bh * 1.2),
        "팔로우",
        F(25),
        None,
        th["fg"],
        outline=th["fg"],
        radius=bh / 2,
        width=max(1, int(W * 0.002)),
    )

    my = top + av + H * 0.022
    mh = W
    photo_area(draw, (0, my, W, my + mh), rng, *c["palette"])

    lines = c["overlay"][:3]
    px = F(86)
    wrapped = []
    for line in lines:
        wrapped.extend(wrap_text(draw, line, px, W * 0.84, True))
    total = len(wrapped) * px * 1.18
    start = my + mh * c["overlay_pos"] - total / 2
    for i, line in enumerate(wrapped):
        shadow_text(
            draw,
            (W / 2, start + i * px * 1.18),
            line,
            px,
            "#ffffff",
            True,
            "ma",
        )

    ay = my + mh + H * 0.018
    icon = W * 0.065
    heart(draw, mx + icon * 0.55, ay + icon * 0.5, icon, th["fg"], width=max(2, int(W * 0.004)))
    speech_bubble(draw, mx + icon * 2.1, ay + icon * 0.5, icon, th["fg"], width=max(2, int(W * 0.004)))
    share_icon(draw, mx + icon * 3.7, ay + icon * 0.5, icon * 0.9, th["fg"], width=max(2, int(W * 0.004)))

    ly = ay + icon + H * 0.008
    draw.text(
        (mx, ly),
        f'좋아요 {c["likes"]:,}개',
        font=get_font(F(30), True),
        fill=th["fg"],
    )
    cy = ly + H * 0.032
    prefix = c["handle"] + " "
    draw.text((mx, cy), prefix, font=get_font(F(28), True), fill=th["fg"])
    px0 = mx + draw.textlength(prefix, font=get_font(F(28), True))
    cap_lines = wrap_text(draw, c["caption"], F(28), W - mx - px0, False)[:2]
    cap_end = draw_lines(draw, px0, cy, cap_lines, F(28), th["fg"], line_gap=1.25)
    draw.text(
        (mx, cap_end + H * 0.008),
        c["time"],
        font=get_font(F(23)),
        fill=th["muted"],
    )


def render_insta_story(draw, W, H, th, rng, c, F):
    gradient(draw, (0, 0, W, H), c["palette"][0], c["palette"][1])
    for _ in range(3):
        r = rng.uniform(0.12, 0.3) * W
        cx = rng.uniform(0, W)
        cy = rng.uniform(0, H)
        draw.ellipse(
            (cx - r, cy - r, cx + r, cy + r),
            fill=mix(c["palette"][0], c["palette"][1], rng.uniform(0.2, 0.8)),
        )

    mx = W * 0.05
    seg_gap = W * 0.012
    seg_w = (W - 2 * mx - 3 * seg_gap) / 4
    for i in range(4):
        x0 = mx + i * (seg_w + seg_gap)
        draw.rounded_rectangle(
            (x0, H * 0.017, x0 + seg_w, H * 0.017 + H * 0.004),
            radius=H * 0.002,
            fill="#ffffff" if i < 2 else mix(c["palette"][1], "#ffffff", 0.65),
        )

    top = H * 0.035
    av = W * 0.08
    avatar(draw, mx + av / 2, top + av / 2, av, mix("#ffffff", c["palette"][1], 0.3), c["handle"][0].upper(), W)
    draw.text(
        (mx + av + W * 0.025, top + H * 0.002),
        c["handle"],
        font=get_font(F(30), True),
        fill="#ffffff",
    )
    draw.text(
        (mx + av + W * 0.025, top + H * 0.022),
        c["time"],
        font=get_font(F(24)),
        fill="#f0f0f0",
    )
    draw.text((W - mx, top + H * 0.004), "×", font=get_font(F(46), True), fill="#ffffff", anchor="ra")

    card_w = W * 0.72
    card_h = H * 0.16 if c["kind"] == "question" else H * 0.13
    cx = W / 2
    cy = H * c["sticker_pos"]
    draw.rounded_rectangle(
        (cx - card_w / 2, cy - card_h / 2, cx + card_w / 2, cy + card_h / 2),
        radius=W * 0.03,
        fill="#ffffff",
    )
    if c["kind"] == "question":
        draw.text(
            (cx, cy - card_h * 0.18),
            c["sticker"][0],
            font=get_font(F(44), True),
            fill="#111111",
            anchor="mm",
        )
        draw.text(
            (cx, cy + card_h * 0.16),
            c["sticker"][1],
            font=get_font(F(28)),
            fill="#666666",
            anchor="mm",
        )
    else:
        draw.text(
            (cx, cy - card_h * 0.22),
            c["sticker"][0],
            font=get_font(F(34), True),
            fill="#111111",
            anchor="mm",
        )
        draw.text(
            (cx, cy + card_h * 0.14),
            c["sticker"][1],
            font=get_font(F(32), True),
            fill="#2f6bff",
            anchor="mm",
        )

    bar_y = H * 0.925
    bar_h = H * 0.05
    draw.rounded_rectangle(
        (mx, bar_y, W - mx, bar_y + bar_h),
        radius=bar_h / 2,
        outline="#ffffff",
        width=max(2, int(W * 0.003)),
    )
    draw.text(
        (mx + W * 0.05, bar_y + bar_h / 2),
        "메시지 보내기",
        font=get_font(F(27)),
        fill="#f2f2f2",
        anchor="lm",
    )
    heart(draw, W - mx - W * 0.06, bar_y + bar_h / 2, W * 0.05, "#ffffff", width=max(2, int(W * 0.003)))


def render_youtube(draw, W, H, th, rng, c, F):
    status_bar(draw, W, H, th, F)
    mx = W * 0.05
    py = H * 0.05
    ph = W * 9 / 16
    photo_area(draw, (0, py, W, py + ph), rng, *c["palette"])
    play_icon(draw, W / 2, py + ph / 2, W * 0.075, "#ffffff", "#111111")

    dur_w, dur_h = W * 0.12, H * 0.022
    draw.rounded_rectangle(
        (W - mx - dur_w, py + ph - dur_h * 1.8, W - mx, py + ph - dur_h * 0.8),
        radius=dur_h * 0.25,
        fill="#111111",
    )
    draw.text(
        (W - mx - dur_w / 2, py + ph - dur_h * 1.3),
        "12:04",
        font=get_font(F(22), True),
        fill="#ffffff",
        anchor="mm",
    )

    ty = py + ph + H * 0.018
    title_lines = wrap_text(draw, c["title"], F(44), W - 2 * mx, True)[:2]
    ty = draw_lines(draw, mx, ty, title_lines, F(44), th["fg"], True)
    draw.text(
        (mx, ty + H * 0.006),
        c["views"],
        font=get_font(F(26)),
        fill=th["muted"],
    )

    chy = ty + H * 0.055
    av = W * 0.09
    avatar(draw, mx + av / 2, chy + av / 2, av, mix(th["accent"], "#ff8a5c", 0.3), c["channel"][0], W)
    draw.text(
        (mx + av + W * 0.025, chy + H * 0.002),
        c["channel"],
        font=get_font(F(30), True),
        fill=th["fg"],
    )
    draw.text(
        (mx + av + W * 0.025, chy + H * 0.024),
        c["subs"],
        font=get_font(F(23)),
        fill=th["muted"],
    )
    sw, sh = W * 0.19, H * 0.036
    button(
        draw,
        (W - mx - sw, chy + sh * 0.2, W - mx, chy + sh * 1.2),
        "구독",
        F(24),
        "#e5484d",
        "#ffffff",
        radius=sh / 2,
    )

    dy = chy + av + H * 0.025
    draw.line((0, dy, W, dy), fill=th["line"], width=max(1, int(W * 0.002)))
    draw.text(
        (mx, dy + H * 0.016),
        "다음 동영상",
        font=get_font(F(30), True),
        fill=th["fg"],
    )

    ry = dy + H * 0.06
    thumb_w = W * 0.36
    thumb_h = thumb_w * 9 / 16
    for i, rec in enumerate(c["recs"][:3]):
        photo_area(
            draw,
            (mx, ry, mx + thumb_w, ry + thumb_h),
            rng,
            *PHOTO_PALETTES[(i + 2) % len(PHOTO_PALETTES)],
        )
        tx = mx + thumb_w + W * 0.03
        rec_lines = wrap_text(draw, rec, F(27), W - tx - mx, True)[:2]
        draw_lines(draw, tx, ry + H * 0.002, rec_lines, F(27), th["fg"], True)
        draw.text(
            (tx, ry + thumb_h - H * 0.022),
            f'{c["channel"]} · 조회수 {rng.choice([2, 6, 11, 19])}만회',
            font=get_font(F(22)),
            fill=th["muted"],
        )
        ry += thumb_h + H * 0.018


def render_map_place(draw, W, H, th, rng, c, F):
    status_bar(draw, W, H, th, F)
    mx = W * 0.05
    p = c["place"]

    sy = H * 0.048
    sh = H * 0.052
    draw.rounded_rectangle(
        (mx, sy, W - mx, sy + sh),
        radius=sh / 2,
        fill=th["soft"],
    )
    draw.ellipse(
        (mx + sh * 0.3, sy + sh * 0.3, mx + sh * 0.55, sy + sh * 0.55),
        outline=th["muted"],
        width=max(1, int(W * 0.003)),
    )
    draw.line(
        (mx + sh * 0.52, sy + sh * 0.52, mx + sh * 0.65, sy + sh * 0.68),
        fill=th["muted"],
        width=max(1, int(W * 0.003)),
    )
    draw.text(
        (mx + sh * 0.85, sy + sh / 2),
        p["name"],
        font=get_font(F(28)),
        fill=th["fg"],
        anchor="lm",
    )

    map_top = H * 0.115
    map_bottom = H * 0.56
    draw.rectangle((0, map_top, W, map_bottom), fill=th["map_bg"])

    step = W * 0.075
    x = 0
    while x <= W:
        draw.line((x, map_top, x, map_bottom), fill=th["grid"], width=1)
        x += step
    y = map_top
    while y <= map_bottom:
        draw.line((0, y, W, y), fill=th["grid"], width=1)
        y += step

    for i in range(2):
        yy = map_top + (map_bottom - map_top) * rng.uniform(0.2, 0.8)
        draw.line((0, yy, W, yy + rng.uniform(-H * 0.05, H * 0.05)), fill=th["road"], width=max(3, int(W * 0.012)))

    marker_x, marker_y = W * 0.54, map_bottom - (map_bottom - map_top) * 0.42
    route = [
        (W * 0.12, map_bottom - (map_bottom - map_top) * 0.1),
        (W * 0.26, map_bottom - (map_bottom - map_top) * 0.3),
        (W * 0.42, map_bottom - (map_bottom - map_top) * 0.28),
        (marker_x, marker_y),
    ]
    draw.line(route, fill=th["accent"], width=max(4, int(W * 0.008)), joint="curve")

    positions = [(0.12, 0.18), (0.68, 0.2), (0.2, 0.72), (0.78, 0.62)]
    for (fx, fy), name in zip(positions, c["nearby"]):
        lx, ly = W * fx, map_top + (map_bottom - map_top) * fy
        draw.ellipse((lx - W * 0.008, ly - W * 0.008, lx + W * 0.008, ly + W * 0.008), fill=th["muted"])
        draw.text(
            (lx + W * 0.016, ly),
            name,
            font=get_font(F(22)),
            fill=th["muted"],
            anchor="lm",
        )

    pin(draw, marker_x, marker_y, W * 0.075, th["accent"], "#ffffff")

    card_y = H * 0.54
    draw.rounded_rectangle(
        (0, card_y, W, H + W * 0.05),
        radius=W * 0.045,
        fill=th["card"],
    )

    draw.text((mx, H * 0.585), p["name"], font=get_font(F(56), True), fill=th["fg"])
    draw.text(
        (mx, H * 0.638),
        f'{p["category"]} · {p["hood"]}',
        font=get_font(F(30)),
        fill=th["muted"],
    )

    ry = H * 0.677
    star(draw, mx + F(16), ry + F(14), F(15), "#f5a623")
    draw.text(
        (mx + F(40), ry),
        f'{c["rating"]}',
        font=get_font(F(30), True),
        fill=th["fg"],
    )
    draw.text(
        (mx + F(40) + draw.textlength(f'{c["rating"]}', font=get_font(F(30), True)) + F(10), ry),
        f'리뷰 {c["reviews"]:,}',
        font=get_font(F(28)),
        fill=th["muted"],
    )
    draw.text(
        (mx, H * 0.715),
        f'{p["region"]} {p["street"]} {p["no"]}',
        font=get_font(F(27)),
        fill=th["muted"],
    )
    draw.text(
        (mx, H * 0.75),
        "영업 중 · 21:00에 종료",
        font=get_font(F(26)),
        fill=th["accent"],
    )

    by = H * 0.855
    bh = H * 0.055
    gap = W * 0.03
    bw = (W - 2 * mx - gap) / 2
    button(draw, (mx, by, mx + bw, by + bh), "출발", F(32), th["accent"], th["accent_fg"], radius=bh * 0.3)
    button(
        draw,
        (mx + bw + gap, by, W - mx, by + bh),
        "도착",
        F(32),
        None,
        th["fg"],
        outline=th["fg"],
        radius=bh * 0.3,
        width=max(2, int(W * 0.003)),
    )


def render_job_alert(draw, W, H, th, rng, c, F):
    status_bar(draw, W, H, th, F)
    mx = W * 0.05
    draw.rectangle((0, H * 0.10, W, H), fill=th["chat_bg"])

    draw.text((mx, H * 0.052), "<", font=get_font(F(40), True), fill=th["fg"])
    draw.text((W / 2, H * 0.062), "알림톡", font=get_font(F(33), True), fill=th["fg"], anchor="mm")
    for i in range(3):
        draw.ellipse(
            (W - mx - W * 0.012 + i * W * 0.014, H * 0.062, W - mx + i * W * 0.014, H * 0.062 + W * 0.012),
            fill=th["fg"],
        )

    bx = mx
    by = H * 0.14
    bw = W * 0.80
    bh = H * 0.21
    draw.rounded_rectangle(
        (bx, by, bx + bw, by + bh),
        radius=W * 0.03,
        fill=th["bubble"],
        outline=th["line"],
        width=max(1, int(W * 0.002)),
    )
    draw.polygon(
        [(bx, by + bh - W * 0.035), (bx - W * 0.025, by + bh), (bx + W * 0.035, by + bh - W * 0.01)],
        fill=th["bubble"],
    )

    px = bx + W * 0.05
    draw.text((px, by + H * 0.028), c["company"], font=get_font(F(36), True), fill=th["fg"])
    draw.text((px, by + H * 0.07), c["position"], font=get_font(F(30)), fill=th["fg"])
    draw.text((px, by + H * 0.11), "지원 완료", font=get_font(F(34), True), fill=th["accent"])
    note_lines = wrap_text(draw, c["note"], F(25), bw - W * 0.10)[:2]
    draw_lines(draw, px, by + H * 0.16, note_lines, F(25), th["muted"], line_gap=1.3)

    draw.text(
        (bx + W * 0.01, by + bh + H * 0.01),
        c["time"],
        font=get_font(F(22)),
        fill=th["muted"],
    )

    bar_y = H * 0.925
    bar_h = H * 0.05
    draw.rounded_rectangle(
        (mx, bar_y, W - mx - W * 0.13, bar_y + bar_h),
        radius=bar_h / 2,
        fill=th["soft"],
    )
    draw.text(
        (mx + W * 0.045, bar_y + bar_h / 2),
        "메시지 입력",
        font=get_font(F(26)),
        fill=th["muted"],
        anchor="lm",
    )
    draw.ellipse(
        (W - mx - bar_h, bar_y, W - mx, bar_y + bar_h),
        fill=th["accent"],
    )
    draw.polygon(
        [
            (W - mx - bar_h * 0.62, bar_y + bar_h * 0.5),
            (W - mx - bar_h * 0.32, bar_y + bar_h * 0.28),
            (W - mx - bar_h * 0.32, bar_y + bar_h * 0.72),
        ],
        fill=th["accent_fg"],
    )


def render_shop_product(draw, W, H, th, rng, c, F):
    status_bar(draw, W, H, th, F)
    mx = W * 0.05
    p = c["product"]

    draw.text((mx, H * 0.052), "<", font=get_font(F(40), True), fill=th["fg"])
    draw.text((W / 2, H * 0.062), "상품", font=get_font(F(31), True), fill=th["fg"], anchor="mm")
    draw.text((W - mx, H * 0.055), "공유", font=get_font(F(26)), fill=th["fg"], anchor="ra")

    iy0, iy1 = H * 0.10, H * 0.54
    photo_area(draw, (0, iy0, W, iy1), rng, *c["palette"])

    cx, cy = W / 2, (iy0 + iy1) / 2
    body_w, body_h = W * 0.42, (iy1 - iy0) * 0.48
    shade = mix(c["palette"][1], "#ffffff", 0.25)
    draw.rounded_rectangle(
        (cx - body_w / 2, cy - body_h * 0.35, cx + body_w / 2, cy + body_h * 0.65),
        radius=W * 0.035,
        fill=shade,
    )
    draw.rounded_rectangle(
        (cx - body_w * 0.82, cy - body_h * 0.25, cx - body_w * 0.38, cy + body_h * 0.35),
        radius=W * 0.03,
        fill=shade,
    )
    draw.rounded_rectangle(
        (cx + body_w * 0.38, cy - body_h * 0.25, cx + body_w * 0.82, cy + body_h * 0.35),
        radius=W * 0.03,
        fill=shade,
    )
    draw.arc(
        (cx - body_w * 0.26, cy - body_h * 0.62, cx + body_w * 0.26, cy - body_h * 0.05),
        200,
        340,
        fill=mix(c["palette"][1], "#000000", 0.18),
        width=max(3, int(W * 0.008)),
    )

    draw.text((mx, H * 0.57), p["brand"], font=get_font(F(25)), fill=th["muted"])
    ny = H * 0.60
    name_lines = wrap_text(draw, p["name"], F(44), W - 2 * mx, True)[:2]
    ny = draw_lines(draw, mx, ny, name_lines, F(44), th["fg"], True)
    draw.text((mx, H * 0.678), p["price"], font=get_font(F(50), True), fill=th["fg"])
    draw.text((mx, H * 0.735), c["delivery"], font=get_font(F(25)), fill=th["muted"])

    draw.line((mx, H * 0.785, W - mx, H * 0.785), fill=th["line"], width=max(1, int(W * 0.002)))
    draw.text((mx, H * 0.805), "사이즈", font=get_font(F(25)), fill=th["muted"])
    chip_y = H * 0.835
    chip_h = H * 0.038
    chip_w = W * 0.12
    for i, label in enumerate(["M", "L", "XL"]):
        x0 = mx + i * (chip_w + W * 0.02)
        selected = i == 0
        draw.rounded_rectangle(
            (x0, chip_y, x0 + chip_w, chip_y + chip_h),
            radius=chip_h * 0.25,
            fill=th["accent"] if selected else None,
            outline=None if selected else th["line"],
            width=max(1, int(W * 0.002)),
        )
        draw.text(
            (x0 + chip_w / 2, chip_y + chip_h / 2),
            label,
            font=get_font(F(24), True),
            fill=th["accent_fg"] if selected else th["fg"],
            anchor="mm",
        )

    bar_y = H * 0.91
    bar_h = H * 0.058
    cart_w = W * 0.30
    button(
        draw,
        (mx, bar_y, mx + cart_w, bar_y + bar_h),
        "장바구니",
        F(28),
        None,
        th["fg"],
        outline=th["fg"],
        radius=bar_h * 0.25,
        width=max(2, int(W * 0.003)),
    )
    button(
        draw,
        (mx + cart_w + W * 0.03, bar_y, W - mx, bar_y + bar_h),
        "구매하기",
        F(30),
        th["accent"],
        th["accent_fg"],
        radius=bar_h * 0.25,
    )


RENDERERS = {
    "insta_post": render_insta_post,
    "insta_story": render_insta_story,
    "youtube": render_youtube,
    "map_place": render_map_place,
    "job_alert": render_job_alert,
    "shop_product": render_shop_product,
}


def make_preview(paths, labels, out_path, height=900):
    images = [Image.open(path).convert("RGB") for path in paths]
    scaled = []
    for image in images:
        width = int(round(image.width * height / image.height))
        scaled.append(image.resize((width, height), Image.LANCZOS))

    gap = 24
    pad = 24
    label_h = 64
    total_w = sum(image.width for image in scaled) + gap * (len(scaled) - 1) + pad * 2
    canvas = Image.new("RGB", (total_w, height + label_h + pad * 2), "#ffffff")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype(FONT_PATH, 30, index=6)

    x = pad
    for image, label in zip(scaled, labels):
        draw.text((x + 4, pad + 8), label, font=font, fill="#111111")
        canvas.paste(image, (x, pad + label_h))
        x += image.width + gap

    canvas.save(out_path)
    return out_path


def parse_args():
    parser = argparse.ArgumentParser(description="Pillow 가짜 스크린샷 합성")
    parser.add_argument("--out", required=True, help="출력 폴더")
    parser.add_argument("--n", type=int, default=120, help="생성 장수")
    parser.add_argument("--seed", type=int, default=0, help="난수 시드")
    parser.add_argument("--preview", help="대표 4장을 이어 붙일 PNG 경로")
    parser.add_argument(
        "--flat-gold",
        help="augment.py/eval.py용 {파일: [키워드]} 형식도 저장할 경로",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    if args.n < 0:
        print("--n은 0 이상이어야 합니다.", file=sys.stderr)
        return 2

    os.makedirs(args.out, exist_ok=True)
    rng = random.Random(args.seed)

    order = (APPS * ((args.n + len(APPS) - 1) // len(APPS)))[: args.n]
    rng.shuffle(order)

    gold = {}
    generated = []
    for i, app in enumerate(order):
        W, H = DEVICES[i % len(DEVICES)]
        theme_name = "dark" if (i // len(DEVICES)) % 2 == 1 else "light"
        th = THEMES[theme_name]
        font_scale = round(rng.uniform(0.9, 1.2), 2)

        def F(base, _s=font_scale):
            return base * (W / 1080.0) * _s

        content = make_content(app, rng)
        content["overlay_pos"] = rng.choice([0.22, 0.45, 0.68])
        content["sticker_pos"] = rng.choice([0.32, 0.5, 0.68])

        image = Image.new("RGB", (W, H), th["bg"])
        draw = ImageDraw.Draw(image)
        RENDERERS[app](draw, W, H, th, rng, content, F)

        name = f"synth_{i:04d}_{app}.png"
        path = os.path.join(args.out, name)
        image.save(path)

        gold[name] = {
            "app": app,
            "keywords": content["keywords"],
            "ui": content.get("ui", []),
            "related": content.get("related", []),
            "action": content["action"],
        }
        generated.append((name, app, path))

    gold_path = os.path.join(args.out, "synth_gold.json")
    with open(gold_path, "w", encoding="utf-8") as f:
        json.dump(gold, f, ensure_ascii=False, indent=2)

    print(f"생성 {len(gold)}장 → {args.out}")
    print(f"정답 → {gold_path}")

    if args.flat_gold:
        flat = {name: item["keywords"] for name, item in gold.items()}
        flat_path = args.flat_gold
        os.makedirs(os.path.dirname(os.path.abspath(flat_path)), exist_ok=True)
        with open(flat_path, "w", encoding="utf-8") as f:
            json.dump(flat, f, ensure_ascii=False, indent=2)
        print(f"평탄한 정답 → {flat_path}")

    if args.preview:
        picked = []
        seen = set()
        for name, app, path in generated:
            if app not in seen:
                seen.add(app)
                picked.append((name, app, path))
            if len(picked) == 4:
                break
        if not picked:
            print("미리보기로 만들 장이 없습니다.", file=sys.stderr)
            return 1
        os.makedirs(os.path.dirname(os.path.abspath(args.preview)), exist_ok=True)
        make_preview(
            [path for _, _, path in picked],
            [app for _, app, _ in picked],
            args.preview,
        )
        print(f"미리보기 → {args.preview}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
