import json, os, sys, re
R = os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "")
G = json.load(open(R + "gold_slots.json"))
n = lambda s: re.sub(r"[\s.,·()\[\]]", "", str(s)).lower()
def hit(p, alts):
    if p is None or alts is None: return False
    p = n(p)
    return any((n(a) in p and len(p) <= 60) or (len(p) >= 2 and p in n(a) and len(p) >= 0.6 * len(n(a))) for a in alts)
APP = {}
S = {"skip": [0, 0], "what": [0, 0], "kind": [0, 0], "where": [0, 0], "extra": 0}; miss = []
for l in open(sys.argv[1]):
    r = json.loads(l); k = r["file"].rsplit(".", 1)[0]
    if k not in G or k == "IMG_1773": continue
    g = G[k]; S["skip"][1] += 1; S["skip"][0] += (r["skip"] == g["skip"])
    used = set()
    for gi in g["items"]:
        S["what"][1] += 1; APP.setdefault(r["app"], [0, 0])[1] += 1
        j = next((j for j, p in enumerate(r["items"]) if j not in used and hit(p["what"], gi["what"])), None)
        if j is None:
            miss.append((k[-12:], "무엇", gi["what"][0], [p["what"] for p in r["items"]])); continue
        used.add(j); S["what"][0] += 1; p = r["items"][j]
        APP.setdefault(r["app"], [0, 0])[0] += 1
        for s, lab in (("kind", "종류"), ("where", "어디")):
            if gi[s] is None: continue
            S[s][1] += 1
            if hit(p[s], gi[s]): S[s][0] += 1
            else: miss.append((k[-12:], lab, gi[s][0], p[s]))
    S["extra"] += len(r["items"]) - len(used) if not g["skip"] else len(r["items"])
for s in ("skip", "what", "kind", "where"):
    a, b = S[s]; print(f"{s:6} {a}/{b} = {a/b:.0%}")
print("정답에 없는 추가 항목", S["extra"])
print("앱별 무엇 정확도:", {a: f"{x}/{y}" for a, (x, y) in sorted(APP.items())})
if "-v" in sys.argv:
    for m in miss: print("  ", m)
