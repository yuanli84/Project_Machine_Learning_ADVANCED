#!/usr/bin/env bash
# Quét ngưỡng VAD của Pipeline A (mỗi lần đổi MỘT tham số quanh mặc định), chạy thời gian thực trên 5 bài PhoST dev,
# cùng 5 bài với phép đo Zipformer/beam để so được. Chạy MỘT MÌNH trên máy: tải CPU làm lệch điểm cắt câu và độ trễ.
#   bash tools/sweep_vad.sh            -> training/runs/A_vad.log
# Mặc định (engine/config.py VadCfg): threshold 0,5 / neg_threshold 0,35 / min_silence_ms 400 / min_speech_ms 150.
cd "$(dirname "$0")/.."
PY="${PY:-C:/Users/pc/AppData/Local/Programs/Python/Python310/python.exe}"
L=../training/runs/A_vad.log
: > "$L"
run() {   # nhãn, rồi các --set
  local label=$1; shift
  echo "=== $label $(date +%H:%M)" >> "$L"
  "$PY" -X utf8 tools/eval_phost_a.py --split dev --talks 5 --asr ted --whisper small.en --label "$label" --set "$@" >> "$L" 2>&1
}
run V_mac_dinh_lan2  whisper.beam=3                                   # chạy lại mặc định: đo dao động giữa hai lần giống hệt
run V_lang250        whisper.beam=3 vad.min_silence_ms=250
run V_lang600        whisper.beam=3 vad.min_silence_ms=600
run V_lang800        whisper.beam=3 vad.min_silence_ms=800
run V_nguong_thap    whisper.beam=3 vad.threshold=0.3 vad.neg_threshold=0.2
run V_nguong_cao     whisper.beam=3 vad.threshold=0.7 vad.neg_threshold=0.5
run V_tieng_ngan300  whisper.beam=3 vad.min_speech_ms=300
echo "XONG $(date +%H:%M)" >> "$L"
