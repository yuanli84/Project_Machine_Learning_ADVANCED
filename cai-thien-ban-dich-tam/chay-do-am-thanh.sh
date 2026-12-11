#!/usr/bin/env bash
# Kiểm lại bằng ÂM THANH THẬT (2 file wav mẫu, thời gian thực, có Zipformer + Whisper) các cấu hình tốt nhất của bước 8.
# Phải chạy khi máy rảnh: CPU tranh nhau làm sai độ trễ (mili giây). Mỗi lần chạy khoảng 2,5 phút.
#   bash cai-thien-ban-dich-tam/chay-do-am-thanh.sh
PY="${PY:-C:/Users/pc/AppData/Local/Programs/Python/Python310/python.exe}"
E="$(cd "$(dirname "$0")" && pwd)"
M="$E/buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/measure_draft.py"
B8="$E/buoc-8-ket-hop-va-kiem-lai-bang-am-thanh/results"
run() {   # run <nhãn> <số lần chạy> [--set ...]
  local label="$1" runs="$2"; shift 2
  [[ -f "$B8/$label.json" ]] && { echo "bỏ qua $label (đã có)"; return; }
  echo "=== $label ==="
  "$PY" "$M" --label "$label" --runs "$runs" --out-dir "$B8" "$@" 2>&1 | grep -v "Warning\|warn" | grep "Đã ghi\|Error\|Traceback"
}
COMBO="--set policy.clause_lock=true --set mt.prefix_with_glossary=true"
run a08-a-menh-de 2 $COMBO
run a08-b-menh-de-nguong0.3 2 $COMBO --set mt.draft_min_conf=0.3
run a08-c-menh-de-nguong0.3-beam2 3 $COMBO --set mt.draft_min_conf=0.3 --set mt.beam_draft=2
echo "xong"
