"""형식이 제각각인 캡처(인스타, 댓글, 범용)만 작은 언어 모델(Ollama)로 칸을 채우고, 나머지는 규칙 결과를 쓴다.
사용: python llm_slots.py filtered.jsonl rule_slots.jsonl MODEL [cpu] > slots.jsonl"""
import json, os, sys, time, statistics, urllib.request
LAYOUT = os.environ.get("LAYOUT", "0") == "1"
FREE = ("insta_post", "insta_story", "comments", "generic")
PROMPT = """다음은 휴대폰 스크린샷에서 읽은 글자입니다(위에서 아래 순서, OCR이라 오타가 있을 수 있음). [큰 글씨] 표시는 화면에서 글자가 큰 줄이라 제목이나 이름일 가능성이 높음.
사용자가 나중에 해 보거나 가 보거나 사려고 저장한 대상을 찾아 칸을 채우세요.

- what: 대상의 이름(가게, 장소, 상품, 책, 영화, 영상, 도구 이름). 화면에 적힌 표기 그대로. 계정 아이디, 광고 문구, 문장은 넣지 않음.
- kind: 대상의 종류를 짧게(예: 카페, 화덕피자, 자켓, 책, 영화, 온천, 개발 도구).
- where: 장소면 주소나 지역, 상품이면 쇼핑몰이나 브랜드, 콘텐츠면 출처(저자, 채널). 화면에 없으면 null.
- 대상이 여러 개면 각각 항목으로(최대 5개). 가장 중심이 되는 대상을 첫 항목으로. 화면에 없는 내용은 지어내지 않음.

글자:
{text}"""
SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "what": {"type": "string"}, "kind": {"type": ["string", "null"]}, "where": {"type": ["string", "null"]}},
    "required": ["what", "kind", "where"]}}}, "required": ["items"]}


def fmt(lines):
    if not LAYOUT: return "\n".join(z["t"].strip() for z in lines)
    med = statistics.median(z["h"] for z in lines)
    out = []
    for z in lines:
        tag = "[큰 글씨] " if z["h"] >= 1.3 * med else ""
        out.append(f"{tag}{z['t'].strip()}")
    return "\n".join(out)


def ask(model, text, cpu):
    body = {"model": model, "prompt": PROMPT.format(text=text), "format": SCHEMA, "stream": False, "think": False,
            "options": {"temperature": 0, "num_predict": 300, **({"num_gpu": 0} if cpu else {})}}
    req = urllib.request.Request("http://localhost:11434/api/generate", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = time.time(); r = json.loads(urllib.request.urlopen(req, timeout=600).read()); dt = time.time() - t
    try: items = json.loads(r["response"]).get("items", [])
    except Exception: items = []
    return items, dt, r.get("prompt_eval_count", 0), r.get("eval_count", 0)


if __name__ == "__main__":
    src, rule, model = sys.argv[1], sys.argv[2], sys.argv[3]; cpu = len(sys.argv) > 4 and sys.argv[4] == "cpu"
    rules = {json.loads(l)["file"]: json.loads(l) for l in open(rule)}
    for l in open(src):
        r = json.loads(l); out = rules[r["file"]]
        if r["app"] in FREE and not r.get("skip") and r["lines"]:
            text = fmt(r["lines"])
            items, dt, pin, pout = ask(model, text, cpu)
            out = {"file": r["file"], "app": r["app"], "skip": False, "items": items[:5], "sec": round(dt, 2), "tok_in": pin, "tok_out": pout}
        print(json.dumps(out, ensure_ascii=False), flush=True)
