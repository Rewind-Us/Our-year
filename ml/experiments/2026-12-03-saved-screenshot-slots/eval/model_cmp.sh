#!/usr/bin/env bash
# 작은 언어 모델 비교: 칸 정확도, 첫 제목 정확도, 장당 시간, 메모리
# 사용: OURYEAR_DATA=~/ouryear-lab/private-data bash eval/model_cmp.sh qwen3.5:0.8b gemma4:e2b
HERE=$(cd "$(dirname "$0")/.." && pwd); D=${OURYEAR_DATA:-~/ouryear-lab/private-data}; P=${PY:-python3}
cd "$D/run"
for m in "$@"; do
  f=cmp_$(echo $m | tr ':.' '__').jsonl
  curl -s localhost:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"hi\",\"stream\":false,\"think\":false}" >/dev/null  # 워밍업(ollama run은 원격에서 입력 대기로 멈춤)
  $P "$HERE/pipeline/llm_slots.py" fix6a.jsonl slots1.jsonl $m > $f
  echo "== $m"; $P "$HERE/eval/slot_eval.py" $f | grep -E "^what|추가"; $P "$HERE/eval/top1_eval.py" $f | cut -c1-60
  $P -c "import json,statistics as st; S=[json.loads(l)['sec'] for l in open('$f') if 'sec' in l]; print('  장당 중앙값',round(st.median(S),2),'초, 최대',round(max(S),1),'초')"
  ollama ps | grep $m | awk '{print "  메모리", $3, $4}'
done
