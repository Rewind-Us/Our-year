import json,os,sys,statistics as st,collections
R=os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "")
stem=lambda f:f.rsplit(".",1)[0]; n=lambda s:"".join(str(s).split()).lower()
G49={stem(k):v for k,v in json.load(open(R+"gold.json")).items()}
GH=json.load(open(R+"gold_holdout.json"))
def ev(path,G):
    hit=tot=lines=noise=0; ms=[]; rec=[]; miss=[]; apps=collections.Counter()
    for l in open(path):
        r=json.loads(l); k=stem(r["file"])
        if k not in G: continue
        if k=="IMG_1773": continue  # 중복 1장은 한 번만 센다
        ms.append(r["ms"]); rec.append(r.get("recognized",len(r["lines"]))); apps[r.get("app","-")]+=1
        T=n("".join(z["t"] for z in r["lines"])); K=[n(x) for x in G[k]]
        for w,kw in zip(G[k],K):
            tot+=1
            if kw in T: hit+=1
            else: miss.append(w)
        for z in r["lines"]:
            t=n(z["t"]); lines+=1
            if not any((kw in t) or (len(t)>=2 and t in kw) for kw in K): noise+=1
    return f"재현율 {hit}/{tot}={hit/tot:.1%}  줄 {lines/len(ms):.1f}/장  잡음 {noise/max(1,lines):.0%}  인식상자 {st.mean(rec):.1f}/장  시간 중앙값 {st.median(ms):.0f}ms  앱 {dict(apps)}\n    놓침: {miss}"
for f in sys.argv[1:]:
    print(f); print("  49장:",ev(R+"run/"+f,G49)); print("  새18장:",ev(R+"run/"+f,GH))
