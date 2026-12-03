# 모델 재실행 없이 후처리만: 1) 빈 답이면 규칙 결과 2) 앞 번호 떼기 3) 큰 글씨 줄에 있는 후보를 앞으로
import json, os, re, statistics, sys
R = os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "run/")
L = lambda f: {json.loads(l)["file"]: json.loads(l) for l in open(R + f)}
tpl, rule, llm = L("fix6a.jsonl"), L("slots1.jsonl"), L("lay_gemma4_e2b.jsonl")
n = lambda s: re.sub(r"\s", "", str(s)).lower()
steps = sys.argv[1]
out = open(R + f"post_{steps}.jsonl", "w")
for f, r in llm.items():
    r = json.loads(json.dumps(r))
    if "sec" in r:
        if "1" in steps and not r["items"]: r["items"] = rule[f]["items"]
        if "2" in steps:
            for i in r["items"]: i["what"] = re.sub(r"^\s*\d{1,2}\s*(?=[가-힣A-Za-z])", "", str(i["what"]))
        if "3" in steps and r["items"] and tpl[f]["lines"]:
            med = statistics.median(z["h"] for z in tpl[f]["lines"])
            big = [n(z["t"]) for z in tpl[f]["lines"] if z["h"] >= 1.3 * med]
            r["items"].sort(key=lambda i: not any(n(i["what"]) and (n(i["what"]) in b or b in n(i["what"])) for b in big))
    out.write(json.dumps(r, ensure_ascii=False) + "\n")
