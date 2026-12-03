#!/bin/bash
# 68장 x 3 = 204장으로 N프로세스 x T스레드 처리량 측정
HERE=$(cd "$(dirname "$0")" && pwd); cd "${OURYEAR_DATA:-$HOME/ouryear-lab/private-data}/run"; P=${PY:-python3}; B="$HERE/bench_ocr.py"
ls r960/*.jpg r960/*.jpg r960/*.jpg > /tmp/b204.txt
run() { N=$1; T=$2; C=$3; s=$(python3 -c 'import time;print(time.time())')
  for ((k=0;k<N;k++)); do awk -v k=$k -v n=$N 'NR%n==k' /tmp/b204.txt | tr '\n' '\0' | CROP=$C THREADS=$T xargs -0 $P $B > /tmp/bo_${k}.jsonl 2>/dev/null & done; wait
  e=$(python3 -c "import time;print(round(time.time()-$s,1))"); echo "N=$N T=$T crop=$C : ${e}s, $(python3 -c "print(round($e/204,3))")s/장"; }
run 1 -1 0; run 2 -1 0; run 2 4 0; run 4 2 0; run 5 2 0; run 10 1 0; run 4 2 1
