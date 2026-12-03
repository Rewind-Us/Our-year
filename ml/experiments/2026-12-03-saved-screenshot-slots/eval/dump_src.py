import json, os
R = os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "")
G = {k.rsplit(".", 1)[0]: v for k, v in json.load(open(R + "gold.json")).items()}
G.update(json.load(open(R + "gold_holdout.json")))
V = {}
for l in open(R + "run/vision_full.jsonl"):
    r = json.loads(l); V[r["file"].rsplit(".", 1)[0]] = " / ".join(z["t"] for z in r["lines"])
for l in open(R + "run/crop0.jsonl"):
    r = json.loads(l); k = r["file"].rsplit(".", 1)[0]
    if k not in V: V[k] = "(rapid) " + " / ".join(z["t"] for z in r["lines"])
for i, k in enumerate(sorted(V)):
    print(f"#{i} {k.replace('KakaoTalk_Photo_2026-12-02-','K')} | 키워드 {G.get(k)} | {V[k][:260]}")
