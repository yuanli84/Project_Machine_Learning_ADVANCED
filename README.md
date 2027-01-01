# Ứng dụng dịch Anh → Việt thời gian thực chạy trên máy cá nhân

Đồ án môn Học máy nâng cao, nhóm 11. Ứng dụng desktop dịch tiếng Anh sang tiếng Việt, chạy hoàn toàn trên **CPU**, không cần mạng,
không gửi dữ liệu ra ngoài. Ba chức năng dùng chung một lõi dịch Marian đã tinh chỉnh:

| Pipeline | Đầu vào | Cách làm | Đầu ra |
|---|---|---|---|
| **A. Dịch trực tiếp** | Âm thanh đang phát trên máy (loa) | VAD → cân bằng âm lượng → Zipformer streaming → đặt dấu câu → tách câu → **bản tạm**; Whisper nghe lại câu → **bản chốt** | Phụ đề nổi trên màn hình |
| **B. Dịch hình ảnh** | Ảnh, màn hình, phụ đề cứng, camera | PP-OCRv4 dò chữ + en_PP-OCRv5 đọc chữ → gom dòng → chuẩn hoá chữ hoa → dịch | Bản dịch phủ đúng chỗ chữ gốc |
| **C. Dịch video** | File video | Whisper small.en (thời gian từng từ) → gom câu → dịch | Trình xem phụ đề song ngữ, file `.srt` |

## Kết quả chính (tập test, chạy một lần cho cấu hình cuối)

| Thành phần | Chỉ số | Ban đầu | Cuối |
|---|---|---|---|
| Lõi dịch (IWSLT tst2013) | BLEU / COMET | 36,79 / 86,18 | **37,49 / 86,60** |
| Pipeline B, ảnh khó | BLEU | 29,82 | **32,26** |
| Pipeline C, PhoST 28 bài | COMET | 77,80 | **82,09** |
| Pipeline A, 5 bài PhoST thời gian thực | BLEU | 34,49 | **35,73** |
| Nhận dạng theo giọng (test v3, 13 giọng, 3.520 câu) | WER | 20,91% | **19,51%** |

Điểm riêng của đề tài là **bộ dữ liệu tiếng Anh theo giọng người nói** nhóm tự xây: khoảng 46 giờ âm thanh, 13 nhóm giọng (Việt, Nhật,
Ấn, Trung Đông, Philippines...). Giọng của từng bài được người nghe xác nhận, và dữ liệu được chia train/dev/test theo người nói, có
công cụ tự dò rò rỉ người nói. Mô hình Zipformer tinh chỉnh trên bộ này, với cách cân bằng số giờ giữa các giọng nhưng giữ đủ dữ liệu
giọng Việt, giảm WER ở 10/13 giọng (Philippines −4,0, Ấn −2,9, Trung Đông −1,7 điểm).

## Kiến trúc

```
Electron + React (tab Dịch trực tiếp, Dịch hình ảnh, Dịch video, Thuật ngữ, Cài đặt)
      │ REST + SignalR
ASP.NET Core .NET 10 (chỉ nghe 127.0.0.1, SQLite)
      │ 3 tiến trình Python, JSON qua stdin/stdout
      ├─ pipeline_a/engine_server.py
      ├─ pipeline_b/engine_server.py
      └─ backend/pipeline_c/engine_server.py      (cả ba dùng chung lõi dịch Marian INT8 + glossary)
```

| Thư mục | Nội dung |
|---|---|
| `pipeline_a/`, `pipeline_b/`, `backend/pipeline_c/` | Ba engine, mỗi thư mục có README, `tools/` (đo), `tests/` |
| `backend/TranslatorApi/` | Backend, chạy và tự khởi động lại ba engine |
| `frontend/` | Giao diện Electron + React + TypeScript |
| `training/` | Tinh chỉnh Marian (`scripts/`), bộ dữ liệu theo giọng (`ted_accent/`), tinh chỉnh Zipformer (`zipformer_ft/`) |
| `glossary/`, `glossary.csv` | Bảng thuật ngữ chung và 38 bảng theo chủ đề |
| `packaging/` | Đóng gói thành app chạy ngay |
| `bao_cao/`, `BAO_CAO_TONG_HOP.md` | Báo cáo và nhật ký 24 đợt thử nghiệm |

## Cài đặt

Cần Python 3.10, .NET 10 SDK, Node.js 20+, **Git LFS** (các mô hình tự huấn luyện nằm trong repo qua LFS).

```
git lfs install
git clone https://github.com/yuanli84/Project_Machine_Learning_ADVANCED.git
cd Project_Machine_Learning_ADVANCED

cd pipeline_a && pip install -r requirements.txt && python tools/download_models.py && cd ..
cd pipeline_b && pip install -r requirements.txt && python tools/download_models.py && cd ..
cd backend/pipeline_c && pip install -r requirements.txt && cd ../..
cd frontend && npm install && cd ..
```

`download_models.py` tải các mô hình công khai (Silero VAD, đặt dấu câu, Whisper, OCR). Mô hình tự huấn luyện có sẵn:
Marian tinh chỉnh (`*/models/opus-mt-en-vi-ft-ct2/`) và Zipformer theo giọng
(`pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c5/`, bản cuối; `-ted-c4/` là bản trước, dùng khi thiếu bản cuối).

Backend tự tìm Python theo thứ tự: biến `TRANSLATOR_PYTHON`, `.venv` ở gốc repo, `python` trong PATH. Máy cần chỉ định riêng thì tạo
`backend/TranslatorApi/appsettings.Local.json` (không đưa lên git).

## Chạy

```
npm run dev:all                                              # backend + giao diện, đợi ba đèn "Sẵn sàng"

cd pipeline_a && python main.py --loopback                   # chạy riêng từng pipeline, không cần giao diện
cd pipeline_b && python main.py --image samples/sample.jpg --out out.jpg
cd backend/pipeline_c && python main.py video.mp4 --srt both

python -m pytest tests                                       # trong từng thư mục pipeline
```

Bản chạy ngay cho Windows (không cần cài Python, .NET, Node) được tạo bằng `python packaging/build_app.py`, kiểm tra bằng
`python packaging/check_engines.py`; file nén khoảng 950 MB nên không đặt trên GitHub.

## Dữ liệu

Dữ liệu **không nằm trong repo** vì giấy phép không cho phân phối lại.

- **IWSLT'15, PhoMT, PhoST:** tải từ nguồn gốc vào `dataset/` (PhoST cần đăng ký với VinAI).
- **Bộ dữ liệu theo giọng:** repo chỉ chứa danh sách bài, nhãn giọng, cách chia tập và điểm phụ đề (`training/ted_accent/manifest/`, các file
  `.xlsx`). Âm thanh và phụ đề được tải lại bằng `training/ted_accent/build_dataset.py` và `add_channel_eval.py`. Sau mỗi lần thêm bài, chạy
  `check_v3.py` (dò rò rỉ người nói) và `validate_dataset.py` (kiểm tra toàn vẹn).

## Huấn luyện và đánh giá

```
training/.venv/Scripts/python train.py                       # tinh chỉnh Marian (~25 phút trên RTX 4060)
training/.venv/Scripts/python test.py mt|a|b|c|unit          # chấm lõi dịch hoặc từng pipeline trên tập test
python -I training/ted_accent/run_c5_pipeline.py             # kiểm tra dữ liệu → train Zipformer (Docker icefall) → đo theo giọng
python -I training/ted_accent/eval_asr_accent.py --parts dev_v3 --models zipformer_agc:<thư mục onnx>
```

Quy tắc thực nghiệm: chỉ chỉnh trên dev, test chạy một lần cho cấu hình cuối; mỗi lần đổi một yếu tố; đo đúng điều kiện triển khai
(INT8, CPU). Kết quả đo lưu ở `training/runs/asr_accent/*.json`.

## Tài liệu

- [bao_cao/BAO_CAO_DAY_DU.md](bao_cao/BAO_CAO_DAY_DU.md): báo cáo đầy đủ (dữ liệu, tối ưu từng pipeline, vấn đề và cách khắc phục, kết quả).
- [BAO_CAO_TONG_HOP.md](BAO_CAO_TONG_HOP.md): nhật ký 24 đợt thử nghiệm, mỗi đợt ghi lý do, cách làm, kết quả, giữ hay bỏ.
- [quy_trinh/](quy_trinh/README.md): quy trình thực nghiệm theo thứ tự.

## Giới hạn

- Ba engine chạy song song nên tốn RAM; máy yếu nên chọn Whisper `base.en` trong Cài đặt (bản chốt nhanh gấp khoảng 3 lần, BLEU −1,7).
- Giọng có ít dữ liệu (Hàn, Anh, châu Phi, Pháp, Mỹ Latin) gần như chưa được cải thiện.
- Backend không có xác thực, chỉ dùng trên máy cục bộ.
