"""템플릿 출력(JSON 줄)에서 칸(무엇, 종류, 어디)을 채운다. 규칙 기반 첫 버전.
사용: python slot_extract.py filtered.jsonl > slots.jsonl"""
import json, re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template_filter import REGION, PRICE, DOMAIN, norm

ADDR = re.compile(r"[가-힣0-9]+(로|길)\s?\d+")
HANDLE = re.compile(r"^[a-z0-9._]+$|님외|님이좋아|^@")
# 종류 사전: 화면 글자에 이 말이 있으면 종류로 쓴다(앞쪽이 더 구체적)
KIND_WORDS = [("화덕피자", "화덕피자"), ("에그타르트", "에그타르트"), ("에그번", "에그번"), ("오므라이스", "오므라이스"),
    ("omurice", "오므라이스"), ("야키니쿠", "야키니쿠"), ("무한리필", "무한리필"), ("라면", "라면"), ("생선구이", "생선구이"),
    ("온천", "온천"), ("호수", "호수"), ("숙소", "숙소"), ("미술관", "미술관"), ("상영관", "영화관"), ("영화관", "영화관"),
    ("카페", "카페"), ("커피", "카페"), ("bomber", "자켓"), ("jacket", "자켓"), ("재킷", "자켓"), ("jk", "자켓"),
    ("parka", "파카"), ("padding", "패딩"), ("패딩", "패딩"), ("zip-up", "후드 집업"), ("shoes", "신발"), ("pants", "바지"),
    ("팬츠", "바지"), ("블라인드백", "블라인드백"), ("피규어", "피규어"), ("테니스", "테니스"), ("tennis", "테니스"),
    ("plugin", "개발 도구"), ("prompt", "AI 프롬프트 모음"), ("프롬프트", "AI 프롬프트 모음"), ("model", "AI 모델"),
    ("소설", "책"), ("원서", "책"), ("저자", "책"), ("전집", "책"), ("tinydesk", "라이브 영상"), ("국도", "여행 코스"),
    ("route", "여행 코스"), ("days", "여행 코스")]
YEAR = re.compile(r"\((19|20)\d\d\)$")


def kind_of(text):
    t = norm(text).lower()
    if YEAR.search(norm(text)): return "영화"
    for w, k in KIND_WORDS:
        if w in t: return k
    return None


def addr_of(lines):
    for z in lines:
        t = z["t"].strip()
        t2 = re.sub(r"^(위치\s*[|:]\s*|[→~>\-]+\s*)", "", t)
        if REGION.match(norm(t2)) or ADDR.search(norm(t2)) or norm(t2).startswith("서울시"):
            return t2
    return None


def clean_name(t):
    t = re.sub(r"^\s*(\d{1,2}\.|[\d①-⑳]+\s)", "", t).strip()
    return re.sub(r"[✓√]+.*$", "", t).strip()


def item(what, kind=None, where=None):
    return {"what": what, "kind": kind, "where": where}


def extract(r):
    app, L = r["app"], r["lines"]
    T = [z["t"].strip() for z in L]
    full = " ".join(T)
    if r.get("skip"): return {"skip": True, "items": []}
    if not L: return {"skip": False, "items": []}
    if app == "map":
        return {"skip": False, "items": [item(T[0], T[1] if len(T) > 1 and not REGION.match(norm(T[1])) else None,
                                              T[-1] if REGION.match(norm(T[-1])) else None)]}
    if app == "alimtalk":
        kv, last = {}, None
        for t in T:
            m = re.match(r"^\s*([가-힣A-Za-z ]{1,8})\s*:\s*(.+)$", t)
            if m: last = m.group(1).strip(); kv[last] = m.group(2).strip()
            elif last and last in kv and ":" not in t and not re.search(r"완료|확정", t): kv[last] += t
        what = re.sub(r"^\[[^\]]*\]\s*", "", kv.get("포지션", "")) or None
        return {"skip": False, "items": [item(what, "채용 지원 완료", kv.get("기업명"))]}
    if app == "email":
        return {"skip": False, "items": [item(T[0], "채용 지원 완료" if re.search("지원|입사|채용", T[0]) else None,
                                              T[1] if len(T) > 1 else None)]}
    if app == "job":
        company, rest = None, []
        for t in T:
            segs = [s.strip() for s in re.split(r"[·•]", t)]
            if len(segs) >= 2 and (REGION.match(norm(segs[1])) or "서울" in segs[1]):
                company = re.sub(r"\(.*?\)$", "", segs[0]).strip() or segs[0]
            elif re.search(r"\d+\.\d도$", t) and company is None:
                company = re.sub(r"\(주\)|\d+\.\d도$", "", t).strip()
            else:
                rest.append(t)
        joined = []
        for t in rest:  # 줄바꿈으로 잘린 제목 잇기
            if joined and (joined[-1].endswith(("(", ",")) or re.match(r"^[a-z)]", t) or t.startswith(("Deployed", "Hardware", "(EHS)", "정규직", "연계형"))):
                joined[-1] += " " + t
            else:
                joined.append(t)
        cand = [t for t in joined if re.search(r"인턴|Engineer|Manager|마케터|Lead|채용|FDE|Safety", t)]
        what = re.sub(r"^\[[^\]]*\]\s*", "", cand[0]) if cand else (joined[0] if joined else None)
        return {"skip": False, "items": [item(what, "채용 공고", company)]}
    if app == "shop":
        dom = next((t for t in T if DOMAIN.search(norm(t))), None)
        site = re.sub(r"^(shop\.)|(\.com|\.co\.kr|\.kr)$", "", norm(dom)) if dom else None
        if norm(dom or "").startswith("bunjang"): site = "번개장터"
        items, prices = [], [i for i, t in enumerate(T) if PRICE.search(norm(t))]
        for pi in prices:
            name = None
            for j in range(pi - 1, -1, -1):
                t = T[j]
                if PRICE.search(norm(t)) or DOMAIN.search(norm(t)) or re.search(r"\d개$|구매확정|반품|환불|주문번호", norm(t)) or len(norm(t)) < 4:
                    continue
                name = t; break
            if name and not any(i["what"] == name for i in items):
                items.append(item(name, kind_of(name) or kind_of(full), site))
        return {"skip": False, "items": items[:3] or [item(T[0], kind_of(full), site)]}
    # 댓글, 인스타, 범용
    items = []
    for i, t in enumerate(T):  # "이름 | 동네"
        m = re.match(r"^[\d\s]*([^|]+?)\s*\|\s*(.+)$", t)
        if m and not t.startswith("위치"): items.append(item(clean_name(m.group(1)), kind_of(full), m.group(2).strip()))
    if not items:
        nums = [i for i, t in enumerate(T) if re.match(r"^\s*\d{1,2}\.\s*\S", t)]
        for k, i in enumerate(nums):  # "01. 이름" 목록
            nxt = nums[k + 1] if k + 1 < len(nums) else len(T)
            items.append(item(clean_name(T[i]), kind_of(" ".join(T[i:nxt])), addr_of(L[i + 1:nxt])))
    if not items:
        loc = next((re.sub(r"^위치\s*:\s*", "", t) for t in T if norm(t).startswith("위치:")), None)
        where = addr_of(L)
        if loc:
            what = loc
        else:
            cand = [z for z in L[:5] if not HANDLE.search(norm(z["t"])) and len(norm(z["t"])) >= 2]
            if where:  # 주소 바로 위 짧은 줄을 이름으로
                ai = next(i for i, z in enumerate(L) if where in z["t"] or norm(where) in norm(z["t"]))
                short = [z for z in L[max(0, ai - 3):ai] if len(norm(z["t"])) <= 12 and not HANDLE.search(norm(z["t"]))]
                cand = short[-1:] or cand
            what = clean_name(max(cand[:3], key=lambda z: z["h"])["t"]) if cand else T[0]
        items.append(item(what, kind_of(full), where))
    return {"skip": False, "items": items}


if __name__ == "__main__":
    for l in open(sys.argv[1], encoding="utf-8"):
        r = json.loads(l)
        print(json.dumps({"file": r["file"], "app": r["app"], **extract(r)}, ensure_ascii=False))
