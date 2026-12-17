import json, os, re, sys, statistics as st
D = os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "")
n = lambda s: re.sub(r"[\s.,·()\[\]:]", "", str(s)).lower()
G = {k.rsplit(".", 1)[0]: v for k, v in json.load(open(D + "gold.json")).items()}
G.update(json.load(open(D + "gold_holdout.json"))); G.pop("IMG_1773", None)
WATCH = ["돌솥", "꽃밭", "우뮬"]
for f in sys.argv[1:]:
    R = {json.loads(l)["file"].rsplit(".", 1)[0]: json.loads(l) for l in open(f)}
    ok = tot = 0; ms = []; miss = []
    for k, kws in G.items():
        if k not in R: continue
        T = n(" ".join(R[k]["texts"])); ms.append(R[k]["ms"])
        for kw in kws:
            tot += 1
            if n(kw) in T: ok += 1
            else: miss.append(kw)
    allt = n(" ".join(" ".join(r["texts"]) for r in R.values()))
    w = {x: (x in allt) for x in WATCH}
    print(f"{os.path.basename(f):16} 재현율 {ok}/{tot}={ok/tot:.1%}  장당 {st.median(ms)/1000:.2f}초  받침 오인식 3개 맞힘 {w}")
