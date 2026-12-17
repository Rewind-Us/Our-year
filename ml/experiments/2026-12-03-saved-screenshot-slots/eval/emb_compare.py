import json, sys, time, os, numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import adjusted_rand_score
R = os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "run/")
docs = [json.loads(l) for l in open(R + "clean_v2.jsonl")]
# 주제 정답 (모델 결과를 보기 전에 작성)
T = {}
for i in [7,8,9,10,11,12,13,14,15,24,25,26,27,29,30,31,32,33,39,40,41,43,47,63]: T[i] = "food"
for i in [28,34,35,46,49]: T[i] = "travel"
for i in [2,42,44,45,48]: T[i] = "culture"
for i in [36,53,54]: T[i] = "book"
for i in [38,50,51,52,55,56,57,58,59,60,61,62]: T[i] = "fashion"
for i in [64,65]: T[i] = "goods"
for i in [3,4,5,16,17,18,19,20,21,22,23]: T[i] = "job"
for i in [1,6,66,67]: T[i] = "dev"
T[37] = "sport"; T[0] = "other"
assert len(T) == len(docs), (len(T), len(docs))
y = [T[i] for i in range(len(docs))]
ENG = [1,2,6,22,23,28,32,35,36,38,47,66]  # 영어 위주 화면
models = sys.argv[1:]
for m in models:
    t0 = time.time(); model = SentenceTransformer(m); load = time.time() - t0
    pre = "query: " if "e5" in m.lower() else ""
    flat = [pre + c for d in docs for c in d["chunks"]]; own = [i for i, d in enumerate(docs) for _ in d["chunks"]]
    t0 = time.time(); v = model.encode(flat, normalize_embeddings=True, batch_size=16); dt = (time.time() - t0) / len(flat) * 1000
    X = np.zeros((len(docs), v.shape[1])); np.add.at(X, own, v); X /= np.linalg.norm(X, axis=1, keepdims=True)
    S_ = X @ X.T; np.fill_diagonal(S_, -9)
    nn = S_.argmax(1)
    p1 = np.mean([y[i] == y[nn[i]] for i in range(len(docs))])
    p1e = np.mean([y[i] == y[nn[i]] for i in ENG])
    best = (0, 0, 0)
    for th in np.arange(0.02, 0.86, 0.02):
        lab = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average", distance_threshold=th).fit_predict(X)
        a = adjusted_rand_score(y, lab)
        if a > best[0]: best = (a, th, len(set(lab)))
    wrong = [(i, y[i], y[nn[i]]) for i in ENG if y[i] != y[nn[i]]]
    print(f"{m}\n  최근접 같은주제 {p1:.0%}  영어화면 {p1e:.0%}  ARI최고 {best[0]:.2f}(거리 {best[1]:.2f}, {best[2]}그룹)  조각당 {dt:.0f}ms  차원 {v.shape[1]}\n  영어 오답 {wrong}", flush=True)
