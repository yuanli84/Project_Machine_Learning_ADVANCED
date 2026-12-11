#!/usr/bin/env bash
# Chạy mọi thử nghiệm đo trên VĂN BẢN (400 câu TED, bộ mô phỏng) của các bước 2 đến 6, theo thứ tự, mỗi lần đo ghi vào results/ của bước đó.
# Mỗi lần khoảng 3 phút, không cần âm thanh nên chạy song song với việc khác được (độ trễ ở đây tính bằng số từ, không phụ thuộc CPU).
#   bash cai-thien-ban-dich-tam/chay-do-van-ban.sh            # chạy hết
#   bash cai-thien-ban-dich-tam/chay-do-van-ban.sh t03        # chỉ các nhãn bắt đầu bằng t03
PY="${PY:-C:/Users/pc/AppData/Local/Programs/Python/Python310/python.exe}"
E="$(cd "$(dirname "$0")" && pwd)"
SIM="$E/buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/simulate_draft.py"
ONLY="${1:-}"
run() {   # run <nhãn> <thư mục bước> [tham số của simulate_draft.py...]
  local label="$1" dir="$2"; shift 2
  [[ -n "$ONLY" && "$label" != "$ONLY"* ]] && return
  [[ -f "$E/$dir/results/$label.json" ]] && { echo "bỏ qua $label (đã có)"; return; }
  echo "=== $label ==="
  "$PY" "$SIM" --label "$label" --out-dir "$E/$dir/results" "$@" 2>&1 | grep -v "Warning\|warn"
}
B2=buoc-2-giu-lai-tu-chuc-nang-cuoi-cau
B3=buoc-3-hien-chu-theo-do-tin-cay
B4=buoc-4-ep-prefix-khi-co-thuat-ngu
B5=buoc-5-chinh-tham-so-bang-so-lieu
B6=buoc-6-chot-theo-menh-de

# Bước 2 (đo lại trên 400 câu): giữ từ chức năng ở cuối
run t02-giu-tu-chuc-nang $B2 --set policy.hold_function_words=true
run t02-giu-toi-da-1 $B2 --set policy.hold_function_words=true --set policy.max_function_hold=1
run t02-giu-toi-da-2 $B2 --set policy.hold_function_words=true --set policy.max_function_hold=2
# Bước 3: hiện chữ theo độ tin cậy (quét ngưỡng)
for t in 0.2 0.3 0.4 0.5; do run "t03-nguong-$t" $B3 --set mt.draft_min_conf=$t; done
# Bước 4: ép prefix khi câu có thuật ngữ (nạp cả 17 gói chủ đề để có nhiều câu chứa thuật ngữ)
run t04-co-so-tat-ca-chu-de $B4 --topics all
run t04-ep-prefix-tat-ca-chu-de $B4 --topics all --set mt.prefix_with_glossary=true
# Bước 6: chốt theo mệnh đề
for m in 3 4 6; do run "t06-menh-de-min$m" $B6 --set policy.clause_lock=true --set policy.clause_min_words=$m; done
# Bước 5: quét từng tham số (mỗi lần đổi MỘT tham số so với mặc định k=4 step=2 agree=2 hold_last=1 beam_draft=1)
for v in 3 5 6; do run "t05-k$v" $B5 --set policy.k=$v; done
for v in 1 3; do run "t05-step$v" $B5 --set policy.step=$v; done
for v in 1 3; do run "t05-agree$v" $B5 --set stab.agree=$v; done
for v in 0 2; do run "t05-hold$v" $B5 --set policy.hold_last=$v; done
for v in 2 4; do run "t05-beam$v" $B5 --set mt.beam_draft=$v; done
# Bước 8: kết hợp các thay đổi có lợi (nạp cả 17 gói chủ đề; mốc là t04-co-so-tat-ca-chu-de). ft-full = model finetune của bước 7.
B8=buoc-8-ket-hop-va-kiem-lai-bang-am-thanh
FT="$E/buoc-7-finetune-tren-cau-dang-do/models/ft-full-ct2"
COMBO="--set policy.clause_lock=true --set mt.prefix_with_glossary=true"
run t08-a-menh-de $B8 --topics all $COMBO
run t08-b-menh-de-nguong0.3 $B8 --topics all $COMBO --set mt.draft_min_conf=0.3
run t08-c-menh-de-nguong0.3-beam2 $B8 --topics all $COMBO --set mt.draft_min_conf=0.3 --set mt.beam_draft=2
run t08-d-menh-de-nguong0.3-step3 $B8 --topics all $COMBO --set mt.draft_min_conf=0.3 --set policy.step=3
run t08-e-menh-de-nguong0.3-ft $B8 --topics all $COMBO --set mt.draft_min_conf=0.3 --set "mt.ct2_dir=$FT"
run t08-f-menh-de-ft $B8 --topics all $COMBO --set "mt.ct2_dir=$FT"
echo "xong"
