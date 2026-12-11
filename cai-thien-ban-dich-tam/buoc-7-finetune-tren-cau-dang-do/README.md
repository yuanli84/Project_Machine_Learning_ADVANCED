# Bước 7. Finetune Marian trên câu dang dở (prefix-to-prefix)

## Giả thuyết
Nguyên nhân gốc của bản tạm kém là Marian chưa bao giờ được train trên câu dang dở: nó dịch phần đã nghe rồi đoán mò phần chưa nghe. Nếu finetune trên các cặp
(n từ Anh đầu, phần dịch tương ứng) như bài báo wait-k (Ma và cộng sự, 2019), model sẽ dịch bản tạm ổn định hơn. Dự đoán: model finetune kiểu prefix tốt hơn Marian gốc **và**
tốt hơn một model đối chứng finetune trên cùng dữ liệu nhưng chỉ có câu đầy đủ (để tách "học miền TED" khỏi "học câu dang dở").

## Dữ liệu và cách train
- Dữ liệu: IWSLT15 en-vi, tập train (129.834 cặp câu sau khi lọc 3 đến 60 từ), bài nói TED, tải từ Hugging Face (`mt_eng_vietnamese`, nhánh `refs/convert/parquet`).
  Tập đo `tst2013` không nằm trong dữ liệu train.
- `build_dataset.py`: mỗi câu cho một ví dụ đầy đủ (có EOS), và (nhóm prefix) thêm một ví dụ prefix: n từ Anh đầu (n bốc ngẫu nhiên từ k = 4 đến số từ − 1) với
  `ceil((n − k + 1) × 1,3)` âm tiết Việt đầu, đúng ngân sách wait-k của app, và **không có EOS ở cuối nhãn** (để model học dịch phần đã nghe rồi dừng chỗ đó, không học kết thúc câu giữa chừng).
  Nguồn luôn bắt đầu bằng `>>vie<<` như app dùng.
  - `data/prefix.jsonl`: 254.188 ví dụ (129.834 đầy đủ + 124.354 prefix).
  - `data/full.jsonl`: 129.834 ví dụ, chỉ câu đầy đủ (**nhóm đối chứng**).
- `train.py`: finetune toàn bộ Marian opus-mt-en-vi, 1 epoch, batch 32, lr 3e-5, khởi động 300 bước rồi giảm tuyến tính, bf16, một hạt giống (7). RTX 4060: 13 phút (prefix), 6,5 phút (đối chứng).
- `convert_ct2.py`: đổi sang CTranslate2 INT8 và chép tokenizer (không đổi).
- Môi trường: venv riêng `.venv` với torch bản CUDA (cu124), transformers, ctranslate2. Python của dự án chỉ có torch bản CPU nên không dùng được để train. Mạng nội bộ có chứng chỉ gốc tự ký,
  nên `pip install` cần `--cert` trỏ tới kho chứng chỉ Windows đã xuất ra PEM (không tắt kiểm tra TLS).

```
python -m venv .venv
.venv/Scripts/pip install --cert <ca-bundle.pem> torch --index-url https://download.pytorch.org/whl/cu124
.venv/Scripts/pip install --cert <ca-bundle.pem> transformers sentencepiece sacremoses pyarrow ctranslate2 accelerate sacrebleu
curl -L -o data/train.parquet "https://huggingface.co/datasets/mt_eng_vietnamese/resolve/refs%2Fconvert%2Fparquet/iwslt2015-en-vi/train/0000.parquet"
.venv/Scripts/python build_dataset.py --train data/train.parquet --out data/prefix.jsonl
.venv/Scripts/python build_dataset.py --train data/train.parquet --out data/full.jsonl --full-only
.venv/Scripts/python train.py --data data/prefix.jsonl --out models/ft-prefix
.venv/Scripts/python train.py --data data/full.jsonl --out models/ft-full
.venv/Scripts/python convert_ct2.py models/ft-prefix models/ft-prefix-ct2        # và ft-full
python cai-thien-ban-dich-tam/buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/simulate_draft.py --label t07-ft-prefix --set "mt.ct2_dir=<đường dẫn tuyệt đối>/models/ft-prefix-ct2" --out-dir <thư mục bước 7>/results
```
`data/` và `models/` (khoảng vài trăm MB) nằm trong `.gitignore`, tạo lại được bằng các lệnh trên.

## Kết quả (400 câu TED, mô phỏng; chênh lệch so với Marian gốc `t00-co-so`)
Mỗi model tự so bản tạm của nó với bản chốt của chính nó. `BLEU` là bản chốt so với bản dịch tham chiếu của người.

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | Chữ đầu | Trễ (từ) | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|---|---|
| t00-co-so (Marian gốc) | 12.4 | 10.4 | 75.7 | 37.5 | 27.1 | 5 | 3.56 | 35.23 | — | — |
| t07-ft-full (đối chứng) | 9.9 (-2.5) | 8.1 (-2.3) | 77.2 (+1.5) | 47 (+9.5) | 20.9 (-6.2) | 5 (+0.0) | 3.66 (+0.1) | 35.99 (+0.8) | 163/115 (p=0.0048) | 153/101 (p=0.0014) |
| t07-ft-prefix | 10.7 (-1.7) | 8 (-2.4) | 76.8 (+1.1) | 45.5 (+8.0) | 20.9 (-6.2) | 5 (+0.0) | 3.61 (+0.0) | 35.75 (+0.5) | 173/116 (p=0.001) | 161/122 (p=0.0239) |

Trực tiếp giữa hai model finetune (`t07-ft-prefix` so với `t07-ft-full`):

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|
| t07-ft-prefix | 10.7 (+0.8) | 8.0 (−0.1) | 76.8 (−0.4) | 45.5 (−1.5) | 20.9 (+0.0) | 35.75 (−0.2) | 135/111 (p=0.14) | 115/133 (p=0.28) |

## Kết luận: finetune có lợi, nhưng **phần "học câu dang dở" không có thêm tác dụng** so với đối chứng
- **Cả hai model finetune đều tốt hơn Marian gốc** rõ rệt và có ý nghĩa thống kê: chữ bị xoá lúc đang nói giảm 23% (27,1 → 20,9), chữ đổi khi chốt giảm 14 đến 20%,
  phần đầu bản tạm trùng đầu bản chốt tăng 8 đến 9,5 điểm, BLEU bản chốt tăng 0,5 đến 0,8, độ trễ gần như không đổi.
- **Nhưng model đối chứng (chỉ câu đầy đủ) tốt ngang hoặc hơn model prefix** (không có khác biệt có ý nghĩa: p = 0,14 và 0,28). Giả thuyết "dạy dịch câu dang dở giúp thêm" **không được ủng hộ** ở cấu hình này.
  Phần lớn lợi ích đến từ việc model quen miền TED và nhất quán hơn.
- **Cẩn thận khi đọc con số**: (1) đo trong miền, train và đo đều là TED; trên bài giảng khác, họp công ty, hay phim thì lợi ích có thể nhỏ hơn và model còn có thể kém đi so với Marian gốc;
  (2) mỗi model được so với bản chốt của chính nó, nên model "nhất quán hơn" cũng được điểm cao hơn mà chưa chắc dịch đúng hơn (BLEU chỉ nhích 0,5 đến 0,8 điểm, ở mức nhỏ);
  (3) một hạt giống, một epoch.
- Vì vậy **chưa đưa model finetune vào app**. Cần kiểm ngoài miền trước (xem dưới).

## Giải thích có thể và việc nên làm tiếp
- Vì sao prefix không thắng: nhãn prefix chia theo tỉ lệ cố định (1,3 âm tiết/từ) mà không căn chỉnh từ nên có thể cắt giữa cụm; chỉ 1 ví dụ prefix mỗi câu, 1 epoch; lúc suy luận app còn ép prefix đã khoá và giới hạn độ dài, khác lúc train.
- **Thử tiếp**, theo thứ tự ưu tiên:
  1. Kiểm ngoài miền: đo cả ba model trên các câu của gói chủ đề và âm thanh mẫu, và BLEU trên một tập không phải TED. Nếu model finetune kém đi ngoài TED thì không dùng được.
  2. Prefix có căn chỉnh từ (awesome-align hoặc fast_align) để cắt đúng chỗ; nhiều ví dụ prefix mỗi câu (3 đến 5) và 2 đến 3 epoch; thử thêm hạt giống để biết dao động.
  3. Finetune nhẹ (LoRA hoặc đóng băng encoder) để giảm nguy cơ quên miền chung.
  4. Train kèm câu có thuật ngữ glossary (dữ liệu tổng hợp từ các gói chủ đề) để model tự học giữ thuật ngữ, thay vì chỉ dựa vào cơ chế chỗ giữ.
