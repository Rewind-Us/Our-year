# 사용자가 캡처 하나를 버킷에 넣을 때 첫 번째 제안 제목이 정답 항목 중 하나와 맞는가(제외 화면 빼고)
import json, os, sys, re
R = os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "")
G = json.load(open(R + "gold_slots.json"))
n = lambda s: re.sub(r"[\s.,·()\[\]]", "", str(s)).lower()
def hit(p, alts):
    p = n(p); return any((n(a) in p and len(p) <= 60) or (len(p) >= 2 and p in n(a) and len(p) >= 0.6 * len(n(a))) for a in alts)
for f in sys.argv[1:]:
    ok = tot = 0; by = {}
    for l in open(R + "run/" + f):
        r = json.loads(l); k = r["file"].rsplit(".", 1)[0]
        if k not in G or G[k]["skip"] or k == "IMG_1773": continue
        tot += 1; good = bool(r["items"]) and any(hit(r["items"][0]["what"], gi["what"]) for gi in G[k]["items"])
        ok += good; a = by.setdefault(r["app"], [0, 0]); a[0] += good; a[1] += 1
    print(f"{f}: 첫 제안 제목 정답 {ok}/{tot} = {ok/tot:.0%}  ", {k: f"{a}/{b}" for k, (a, b) in sorted(by.items())})
