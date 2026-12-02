#!/usr/bin/env bash
# 한국 일일 작업의 예약 실행 문지기. GitHub 예약 실행은 몇 시간씩 늦거나 빠지기 때문에 예비 시간을 여러 개 두고,
# 이미 그날 결과가 있거나 한국 장 시작 전·장중(07~16시)에 늦게 도착한 실행은 건너뛴다. 수동 실행은 항상 통과.
# 사용: kr_gate.sh file <stock-data 안 경로, DATE 자리에 거래일>   또는   kr_gate.sh marker <stock-data 안 파일(내용이 날짜)>
# 결과: GITHUB_OUTPUT 에 skip=true|false
set -u
OUT=${GITHUB_OUTPUT:-/dev/stdout}
if [ "${EVENT:-schedule}" != "schedule" ]; then echo "skip=false" >> "$OUT"; exit 0; fi
H=$((10#$(TZ=Asia/Seoul date +%H)))
if [ "$H" -ge 7 ] && [ "$H" -lt 16 ]; then
  echo "한국 시간 ${H}시: 장 시작 전·장중에 늦게 도착한 예약 실행이라 건너뜀"; echo "skip=true" >> "$OUT"; exit 0
fi
if [ "$H" -lt 7 ]; then D=$(TZ=Asia/Seoul date -d yesterday +%F); else D=$(TZ=Asia/Seoul date +%F); fi
if ! git fetch -q origin stock-data 2>/dev/null; then echo "skip=false" >> "$OUT"; exit 0; fi
if [ "$1" = "file" ]; then
  F=${2//DATE/$D}
  if git cat-file -e "FETCH_HEAD:$F" 2>/dev/null; then echo "$F 이미 있음: 건너뜀"; echo "skip=true" >> "$OUT"; exit 0; fi
else
  # 표식 = "거래일 최신훑기날짜". 같은 날이라도 새 훑기가 뒤늦게 들어오면 다시 돈다.
  S=$(git ls-tree --name-only FETCH_HEAD scan/ 2>/dev/null | grep -E 'scan/[0-9-]+\.csv$' | sort | tail -1 | sed 's#scan/##; s#\.csv##')
  if [ "$(git show "FETCH_HEAD:$2" 2>/dev/null | tr -s '[:space:]' ' ' | sed 's/ *$//')" = "$D $S" ]; then echo "$D (훑기 $S) 모의투자는 이미 실행함: 건너뜀"; echo "skip=true" >> "$OUT"; exit 0; fi
fi
echo "거래일 $D 작업 실행"; echo "skip=false" >> "$OUT"
