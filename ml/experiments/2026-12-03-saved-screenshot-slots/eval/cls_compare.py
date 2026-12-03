# 고정 분류 정확도 비교: 분류 설명문 임베딩과의 유사도로 캡처를 나눈다 (LLM 없음)
import json, sys, time, os, resource, numpy as np
from sentence_transformers import SentenceTransformer
R = os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "run/")
docs = [json.loads(l) for l in open(R + "clean_v2.jsonl")]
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
# 설명문 (결과 보기 전에 고정)
CAT = {
 "food": "맛집, 식당, 카페, 디저트, 빵집, 술집, 메뉴와 음식 restaurant cafe food",
 "travel": "여행지, 해외여행, 숙소, 관광 명소, 여행 일정 travel trip hotel",
 "culture": "영화, 전시, 공연, 음악, 미술관, 콘서트 movie exhibition music concert",
 "book": "책, 소설, 독서, 추천 도서, 문학 book novel reading",
 "fashion": "옷, 패션, 코디, 자켓, 아우터, 쇼핑몰 의류 clothes fashion jacket",
 "goods": "물건, 소품, 피규어, 인형, 굿즈, 중고 거래 goods figure toy",
 "job": "채용 공고, 인턴, 취업, 지원서, 회사, 커리어 job hiring internship career",
 "dev": "개발, 프로그래밍, AI, 코딩 도구, 생산성 팁 programming AI developer tools",
 "sport": "운동, 스포츠, 테니스, 헬스, 러닝 sports exercise tennis",
}
keys = list(CAT)
ids = [i for i in range(len(docs)) if T[i] != "other"]
for m in sys.argv[1:]:
    t0 = time.time(); model = SentenceTransformer(m, device="cpu"); load = time.time() - t0
    pre = "query: " if "e5" in m.lower() else ""
    params = sum(p.numel() for p in model.parameters()) / 1e6
    C = model.encode([("passage: " if pre else "") + CAT[k] for k in keys], normalize_embeddings=True)
    flat = [pre + c for d in docs for c in d["chunks"]]; own = [i for i, d in enumerate(docs) for _ in d["chunks"]]
    t0 = time.time(); v = model.encode(flat, normalize_embeddings=True, batch_size=16); ms = (time.time() - t0) / len(flat) * 1000
    X = np.zeros((len(docs), v.shape[1])); np.add.at(X, own, v); X /= np.linalg.norm(X, axis=1, keepdims=True)
    S = X @ C.T; pred = [keys[j] for j in S.argmax(1)]
    acc = np.mean([pred[i] == T[i] for i in ids])
    wrong = [f"{i}:{T[i]}->{pred[i]}" for i in ids if pred[i] != T[i]]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9
    print(f"{m}\n  정확도 {acc:.0%} ({sum(pred[i]==T[i] for i in ids)}/{len(ids)})  조각당 {ms:.0f}ms  파라미터 {params:.0f}M  최대메모리 {rss:.1f}GB\n  오답 {wrong}", flush=True)
    del model
