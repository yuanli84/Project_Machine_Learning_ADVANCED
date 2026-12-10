# Pipeline B — Dịch chữ trong hình ảnh (EN→VI, chạy local)

```
nguồn ảnh: ảnh tải lên / dán · màn hình (mss) · camera · khung hình video
  → cắt vùng đọc (cả khung, hoặc dải phụ đề phía dưới)
  → [màn hình] cổng so khung: hình không đổi thì không đọc lại
  → PP-OCRv4 det (tìm dòng chữ) → PP-OCRv5 rec tiếng Anh (đọc chữ)        (RapidOCR, onnxruntime, CPU)
  → gom dòng thành đoạn (ghép mảnh cùng dòng, ghép dòng liền nhau, nối từ bị gạch nối)
  → chuẩn hoá chữ VIẾT HOA → tách câu nếu đoạn dài
  → bộ nhớ bản dịch (khớp gần đúng) → Glossary → Marian opus-mt-en-vi (CTranslate2 INT8, beam 4)
  → các đoạn {box, en, vi}: phủ lên ảnh, hiện trên overlay
```

| Khâu | File | Ghi chú |
|---|---|---|
| Nguồn ảnh | `engine/capture.py` | ảnh, màn hình (mss), video (PyAV), camera (OpenCV) |
| Cổng so khung | `engine/gate.py` | ảnh xám thu nhỏ, trung bình khác biệt < 1,5 thì bỏ qua; cứ 10 khung đọc lại một lần |
| OCR | `engine/ocr.py` | det PP-OCRv4 đi kèm gói; rec chọn trong `config.py` (`en_v5` mặc định) |
| Gom đoạn | `engine/layout.py` | ngưỡng trong `LayoutCfg`; chuẩn hoá chữ hoa, tách câu |
| Dịch | `engine/translate.py` | cùng model với A và C; nhớ 2.000 đoạn, khớp gần đúng ≥ 92% |
| Glossary | `engine/glossary.py` | bản giống Pipeline A (giữ chỗ thuật ngữ khi dịch) |
| Ghép cả chuỗi, phiên đọc màn hình | `engine/pipeline.py` | `ImagePipeline`, `ScreenSession` (chỉ báo khi chữ đổi; chữ biến mất 3 lần thì xoá) |
| Engine cho backend | `engine_server.py` | lệnh `image`, `screen_start`, `screen_stop`, `glossary`; sự kiện `b_image`, `b_screen` |
| Dòng lệnh | `main.py` | `--image`, `--screen`, `--camera`, `--video ... --srt` |
| Dữ liệu tự sinh | `tools/make_hardsub.py` | câu IWSLT vẽ lên khung hình: nhiều font, cỡ, viền, nền, JPEG |
| Bộ đo | `tools/eval_ocr.py` | F1 phát hiện, CER/WER, tỉ lệ gom đúng, BLEU/chrF++, ms/ảnh |

## Cài đặt và chạy

```
pip install -r requirements.txt
python tools/download_models.py                   # model rec tiếng Anh (en_v5, en_v3) vào models/ocr/
python tools/convert_mt.py --kind marian          # chỉ cần nếu Pipeline A/C chưa có models/opus-mt-en-vi-ct2

python main.py --image samples/sample.jpg --out out.jpg          # một ảnh: in EN → VI, lưu ảnh đã phủ bản dịch
python main.py --screen --region subtitle                        # đọc phụ đề cứng đang phát trên màn hình
python main.py --screen --region full --fps 1                    # đọc cả màn hình (trang web, game)
python main.py --camera 0
python main.py --video phim.mp4 --region subtitle --srt phim.srt # phụ đề cứng trong video → .srt song ngữ
python -m pytest tests
```

Trong app: tab **Dịch hình ảnh** có ba chế độ:
- **Ảnh:** kéo thả, chọn file, hoặc dán bằng Ctrl+V (ví dụ sau Win+Shift+S).
- **Màn hình:** chọn màn hình, vùng đọc và tốc độ đọc. Bản dịch hiện trong tab và trên cửa sổ phụ đề nổi của Pipeline A.
- **Camera:** chụp một lần hoặc dịch liên tục khoảng mỗi 1,5 giây.

## Đo đạc

Chưa có bộ công khai nào gồm ảnh chữ tiếng Anh kèm bản dịch tiếng Việt, nên bộ đo dùng **bộ phụ đề cứng tự sinh**:
```
python tools/make_hardsub.py --split test --n 200     # câu IWSLT tst2013 (dev: tst2012)
python tools/eval_ocr.py --split test --ablation
python tools/eval_ocr.py --split test --rec ch_v4     # so model nhận dạng
```
Mỗi ảnh có đúng một câu, nên biết sẵn vị trí từng dòng, chữ gốc và bản dịch chuẩn. Khoảng 15% ảnh là kiểu "màn hình"
(chữ tối trên nền sáng, vị trí bất kỳ), 10% câu VIẾT HOA; nền là khung hình lấy từ video đã tải lên app (nếu có)
và nền tự sinh. Bộ này nằm ở `samples/hardsub/` và không đưa lên git, vì nền lấy từ video của người dùng.

## Kết quả trên bộ phụ đề cứng tự sinh (test, 200 ảnh, CPU)

Trần trên khi OCR hoàn hảo (dịch thẳng câu chuẩn bằng Marian): **BLEU 35,15, chrF++ 52,54**.

**1. Chọn model nhận dạng chữ** (vùng đọc = dải phụ đề, có chuẩn hoá chữ hoa):

| model rec | CER (%) | WER (%) | BLEU | chrF++ | OCR p50 (ms) |
|---|---|---|---|---|---|
| `ch_PP-OCRv4` (mặc định của RapidOCR) | 4,29 | 32,70 | 29,94 | 47,50 | 518 |
| `en_PP-OCRv3` | 0,77 | 5,62 | 33,18 | 50,82 | 482 |
| **`en_PP-OCRv5` (đang dùng)** | **0,27** | **1,44** | **33,85** | **51,33** | 325 |

Model mặc định đọc đúng ký tự nhưng hay bỏ dấu cách giữa các từ tiếng Anh ("thekey", "anoise machine"), nên WER
tới 33% và BLEU mất 5 điểm. Đổi sang model rec tiếng Anh PP-OCRv5 đưa BLEU lên 33,85, chỉ còn kém trần 1,3 điểm.

**2. Ablation** (rec `en_v5`):

| chỉ số | cả khung, không chuẩn hoá hoa | cả khung + chuẩn hoá hoa | dải phụ đề + chuẩn hoá hoa |
|---|---|---|---|
| phát hiện dòng P / R / F1 (%) | 77,4 / 99,7 / 87,1 | 77,4 / 99,7 / 87,1 | 100 / 99,7 / 99,9 |
| CER / WER (%) | 5,41 / 5,98 | 5,41 / 5,98 | 0,27 / 1,44 |
| gom đúng 1 đoạn (%) | 79,0 | 79,0 | 99,5 |
| BLEU / chrF++ | 32,79 / 49,69 | 33,81 / 50,99 | 33,85 / 51,33 |
| BLEU riêng câu VIẾT HOA (n = 17) | 13,51 | 25,85 | 28,27 |
| tổng p50 / p95 (ms/ảnh) | 1022 / 1490 | 898 / 1456 | 479 / 801 |

- **Chuẩn hoá chữ hoa:** Marian dịch câu VIẾT HOA rất kém. Đổi về chữ thường kiểu câu trước khi dịch đưa BLEU của
  nhóm này từ 13,5 lên 25,9, và BLEU cả bộ thêm 1 điểm.
- **Dải phụ đề thay vì cả khung:** chạy nhanh gấp 2 lần. Precision của chế độ cả khung thấp vì app đọc thêm chữ thật
  có sẵn trong khung hình nền (dòng "Listen and Repeat" trong video), không phải lỗi OCR. Đáp án chỉ có câu phụ đề,
  nên chỉ số này bị tính thấp hơn thực tế.
- Thời gian đo trong lúc máy còn chạy việc khác, nên chỉ để so các cấu hình với nhau. Lần đầu đọc một khung mất thêm
  thời gian khởi động onnxruntime; đọc cả màn hình nhiều chữ (1440×992, hàng chục dòng) mất 2–5 s mỗi lần.

Kết quả JSON (kèm 40 ví dụ OCR và bản dịch) ở `logs/eval-hardsub-*.json`.

## Giới hạn và bước tiếp theo

- **Chưa đo trên dữ liệu thật.** Bộ tự sinh dùng font máy, chữ thẳng, nền ít nhiễu, nên dễ hơn ảnh camera và phụ đề thật.
  Bước tiếp: thêm ICDAR 2015 / TextOCR để đo OCR trên ảnh chụp tự nhiên (F1 phát hiện, độ chính xác từ), và lấy vài
  video có phụ đề cứng thật để đo `main.py --video --srt` so với phụ đề gốc.
- Mỗi đoạn dịch riêng, chưa dùng ngữ cảnh các đoạn khác trên cùng màn hình.
- Chưa phân biệt được chữ đã là tiếng Việt: màn hình có chữ Việt thì OCR đọc thành chữ không dấu và vẫn đem đi dịch.
- Cửa sổ phụ đề nổi nằm trong vùng đọc thì app sẽ đọc lại chính bản dịch. Nên đặt nó ngoài vùng đọc.
- Finetune `en_v5` rec bằng ảnh tự sinh (bước "finetune rec" trong kế hoạch) chưa làm. Trên bộ này OCR chỉ làm mất
  1,3 BLEU (33,85 so với trần 35,15); phần lớn sai số nằm ở chính model dịch, nên finetune lõi dịch (dùng chung A, B, C) có lợi hơn.
