# Finetune Marian EN→VI: thiết lập cố định

Mọi lần chạy E1..E7 dùng đúng các thiết lập dưới đây. Chỉ đổi **một** yếu tố mỗi lần.

## Dữ liệu

| Vai trò | Nguồn | Số cặp câu |
|---|---|---|
| Train (văn nói) | `dataset/iwslt15-en-vi/clean/train.*` | 133.317 |
| Train (văn viết) | `training/data/phomt_train_500k/` (tập con ngẫu nhiên của PhoMT `detokenization/train`, seed 42) | 500.000 / 2.977.999 |
| Dev chính (chọn model) | `dataset/iwslt15-en-vi/clean/dev.*` (= tst2012) | 1.553 |
| Dev phụ (văn viết) | `training/data/phomt_dev_1500/` (tập con ngẫu nhiên của PhoMT `detokenization/dev`, seed 42) | 1.500 / 18.719 |
| Test (chấm một lần cuối) | `dataset/iwslt15-en-vi/clean/test.*` (= tst2013), PhoMT `detokenization/test` (đủ 19.151 câu) | |

Tạo lại các tập con: `python training/scripts/make_subsets.py` (kết quả và mã băm trong `training/data/subsets.json`).
`indices.txt` là số thứ tự dòng gốc (đếm từ 0) của từng câu được chọn.

Tập con chưa lọc gì: E1 train "mù". Bỏ câu trùng dev/test (E2) và làm sạch (E3) làm trên các file này.

## Tham số train

| Mục | Giá trị |
|---|---|
| Model gốc | `Helsinki-NLP/opus-mt-en-vi` |
| Learning rate | 5e-5, warmup 500 bước |
| Batch | 32 (fp16; nếu thiếu bộ nhớ: batch 16 × cộng dồn gradient 2) |
| Độ dài tối đa | 128 token |
| Ngân sách | **20.000 bước** cho mọi lần chạy (≈ 1 epoch của E1: 633.317 cặp / 32 = 19.792 bước, làm tròn) |
| Chấm dev | mỗi 2.000 bước: BLEU, chrF++ (sacrebleu); COMET (`Unbabel/wmt22-comet-da`) ở checkpoint cuối |
| Giải mã khi chấm | beam 4 (giống app) |
| Seed | 42 |
| Máy | RTX 4060 8GB |
