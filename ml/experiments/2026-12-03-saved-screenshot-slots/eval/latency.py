import json, time, subprocess, concurrent.futures as cf, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline")); import llm_slots as L
M = "qwen3.5:4b-16k-nothink"
rows = [json.loads(l) for l in open(os.path.join(os.environ.get("OURYEAR_DATA", os.path.expanduser("~/ouryear-lab/private-data")), "run/fix6a.jsonl"))]
texts = ["\n".join(z["t"] for z in r["lines"]) for r in rows if r["app"] in L.FREE and r["lines"]][:8]
subprocess.run(["/usr/local/bin/ollama", "stop", M], capture_output=True); time.sleep(2)
t = time.time(); L.ask(M, texts[0], False); print("콜드 스타트(모델 불러오기 포함):", round(time.time() - t, 1), "초")
t = time.time(); L.ask(M, texts[1], False); print("따뜻한 상태 한 장:", round(time.time() - t, 1), "초")
for c in (4,):
    t = time.time()
    with cf.ThreadPoolExecutor(c) as ex: res = list(ex.map(lambda x: L.ask(M, x, False)[1], texts[:c]))
    print(f"동시 {c}명: 전체 {round(time.time()-t,1)}초, 각자 기다린 시간 최대 {round(max(res),1)}초")
