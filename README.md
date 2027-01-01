# Ứng dụng dịch Anh → Việt thời gian thực chạy trên máy cá nhân

Đồ án môn Học máy nâng cao, nhóm 11.

Ứng dụng desktop dịch tiếng Anh sang tiếng Việt, xử lý hoàn toàn trên CPU của máy người dùng, không cần kết nối mạng và không gửi
dữ liệu ra ngoài. Ba chức năng dùng chung một lõi dịch:

| Pipeline | Chức năng | Đầu vào | Đầu ra |
|---|---|---|---|
| A | Dịch giọng nói trực tiếp | Âm thanh đang phát trên máy | Phụ đề nổi trên màn hình |
| B | Dịch phụ đề, chữ trong ảnh | Ảnh, màn hình, phụ đề gắn cứng trong video, camera | Bản dịch phủ tại vị trí chữ gốc, phụ đề nổi |
| C | Dịch tệp video | File video | Trình xem phụ đề song ngữ, file `.srt` |

## Tải bản chạy ngay

Bản đóng gói cho Windows nằm ở mục Releases:
**[realtime_translate_app.zip, bản app-v2.0](https://github.com/yuanli84/Project_Machine_Learning_ADVANCED/releases/tag/app-v2.0)**, khoảng 954 MB.

1. Tải `realtime_translate_app.zip`, giải nén toàn bộ, không chạy trực tiếp trong tệp zip.
2. Mở thư mục `realtime_translate_app`, chạy `Dich ngon ngu thoi gian thuc.exe`.
3. Lần mở đầu mất khoảng 20 đến 60 giây để nạp mô hình.

Không cần cài Python, .NET hay Node.js, không cần mạng. Yêu cầu Windows 10 hoặc 11, 64-bit, RAM từ 8 GB.
Bản này được đóng gói từ mã nguồn ở nhánh [`app_exe`](https://github.com/yuanli84/Project_Machine_Learning_ADVANCED/tree/app_exe).

## Tính năng

- **Phụ đề nổi** dùng chung cho dịch giọng nói và dịch chữ trên màn hình: cửa sổ trong suốt luôn nằm trên cùng, kéo để di chuyển,
  kéo dãn theo chiều dọc để hiện nhiều dòng; câu mới hiện ở dòng dưới, câu cũ được đẩy lên để đọc lại câu trước. Khi khoá, chuột
  bấm xuyên qua phụ đề xuống video phía sau.
- **Bản tạm và bản chốt** khi dịch giọng nói: bản tạm hiện khi câu có khoảng bốn, năm từ, bản chốt của Whisper thay vào sau khoảng
  hai giây.
- **Khoanh vùng màn hình** khi dịch chữ trên màn hình: ngoài cả khung và dải phụ đề, người dùng kéo chuột để chỉ đọc đúng chỗ có chữ.
- **Ngữ cảnh**: gõ "Bạn đang xem gì?" ở các tab dịch hoặc ngay trên phụ đề nổi, app bật bảng thuật ngữ theo chủ đề cho cả ba pipeline.
- **Bảng thuật ngữ**: một bảng chung và 38 bảng theo chủ đề như bóng đá, F1, esports, y tế; người dùng thêm từ riêng ở tab Thuật ngữ.
- **Lịch sử**: khi bật, lưu câu đã dịch từ giọng nói và từ màn hình trên máy người dùng.
- **Tab Hướng dẫn** trong app: danh sách phím tắt và mẹo dùng hiệu quả.

## Phím tắt

| Phím | Tác dụng |
|---|---|
| `Ctrl+Alt+L` | Khoá hoặc mở khoá phụ đề nổi |
| `Ctrl+Alt+K` | Mở ô ngữ cảnh ngay trên phụ đề nổi, `Enter` để áp dụng, `Esc` để đóng |
| `Ctrl+V` | Dán ảnh để dịch, ở tab Dịch hình ảnh |
| `Esc` | Huỷ khoanh vùng màn hình |

## Kết quả chính

Kết quả trên tập test, mỗi tập chấm một lần sau khi chốt cấu hình trên tập dev. Số liệu chi tiết và biểu đồ trong [`ket_qua/`](ket_qua/).

| Thành phần | Chỉ số | Ban đầu | Sau tối ưu |
|---|---|---|---|
| Lõi dịch, IWSLT tst2013 | BLEU / COMET | 36,79 / 86,18 | **37,49 / 86,60** |
| Pipeline B, ảnh khó | BLEU | 29,82 | **32,26** |
| Pipeline C, PhoST 28 bài | COMET | 77,80 | **82,09** |
| Pipeline A, 5 bài PhoST chạy thời gian thực | BLEU | 34,49 | **35,73** |
| Nhận dạng theo giọng, 13 giọng, 3.520 câu, so với bản tinh chỉnh vòng trước | WER | 20,91% | **19,51%** |

## Kiến trúc

```
Electron + React  ──REST / SignalR──►  ASP.NET Core .NET 10 + SQLite
                                              │  JSON qua stdin/stdout
                         ┌────────────────────┼────────────────────┐
                    Pipeline A           Pipeline B           Pipeline C
                  Zipformer, Whisper       PP-OCR           Whisper small.en
                         └──────── Marian tinh chỉnh + bảng thuật ngữ ───────┘
```

Mỗi pipeline chạy trong một tiến trình Python riêng; backend khởi chạy, giám sát và chuyển dữ liệu giữa giao diện và các pipeline.

## Chạy từ mã nguồn

Yêu cầu: Windows, Python 3.10, .NET 10 SDK, Node.js 20 trở lên, Git LFS.

```
git lfs install
git clone https://github.com/yuanli84/Project_Machine_Learning_ADVANCED.git
cd Project_Machine_Learning_ADVANCED

cd pipeline_a && pip install -r requirements.txt && python tools/download_models.py && cd ..
cd pipeline_b && pip install -r requirements.txt && python tools/download_models.py && cd ..
cd backend/pipeline_c && pip install -r requirements.txt && cd ../..
cd frontend && npm install && cd ..

npm run dev:all                                   # backend + giao diện
```

Các lệnh `download_models.py` cần Internet một lần để tải mô hình công khai: Silero VAD, mô hình đặt dấu câu, Zipformer 20M,
mô hình embedding MiniLM dùng cho khung ngữ cảnh, Whisper small.en và mô hình đọc chữ tiếng Anh. Pipeline C tự tải Whisper ở lần
chạy đầu nếu chưa có. Các mô hình do nhóm tinh chỉnh được tải cùng repo qua Git LFS.

Backend tìm Python theo thứ tự: biến môi trường `TRANSLATOR_PYTHON`, `.venv` ở thư mục gốc, `python` trong PATH. Có thể chỉ định
riêng trong `backend/TranslatorApi/appsettings.Local.json`.

Chạy riêng từng pipeline, không cần giao diện:

```
cd pipeline_a && python main.py --loopback
cd pipeline_b && python main.py --image <ảnh> --out out.jpg
cd backend/pipeline_c && python main.py <video> --srt both
```

Kiểm thử: `python -m pytest tests` trong từng thư mục pipeline.

Đóng gói thành thư mục chạy ngay, không cần cài Python, .NET, Node: `python packaging/build_app.py`, kiểm tra bằng
`python packaging/check_engines.py`.

## Nội dung repo

| Thư mục | Nội dung |
|---|---|
| `pipeline_a/` | Pipeline A: thu âm thanh, VAD, cân bằng âm lượng, nhận dạng streaming, tách câu, dịch bản tạm và bản chốt |
| `pipeline_b/` | Pipeline B: nhận dạng chữ, gom dòng, chuẩn hoá chữ hoa, dịch |
| `backend/TranslatorApi/` | Backend ASP.NET Core |
| `backend/pipeline_c/` | Pipeline C: chép lời video, gom câu, dịch, xuất phụ đề |
| `frontend/` | Giao diện Electron + React + TypeScript |
| `glossary/`, `glossary.csv` | Bảng thuật ngữ chung và 38 bảng theo chủ đề |
| `training/scripts/` | Tinh chỉnh và đánh giá lõi dịch Marian |
| `training/zipformer_ft/` | Tinh chỉnh mô hình nhận dạng Zipformer |
| `training/ted_accent/` | Công cụ xây dựng bộ dữ liệu theo giọng và metadata của bộ dữ liệu |
| `quy_trinh/` | Script chạy thí nghiệm theo thứ tự và cấu hình tham số |
| `ket_qua/` | Điểm đánh giá trên tập test và biểu đồ |
| `packaging/` | Đóng gói ứng dụng thành thư mục chạy ngay |
| `train.py`, `test.py` | Lối vào huấn luyện lõi dịch và chấm từng pipeline |

## Mô hình

Các mô hình do nhóm tinh chỉnh nằm sẵn trong repo, lưu bằng Git LFS:

| Mô hình | Đường dẫn | Vai trò |
|---|---|---|
| Marian `opus-mt-en-vi` tinh chỉnh, CTranslate2 INT8 | `*/models/opus-mt-en-vi-ft-ct2/` | Lõi dịch của cả ba pipeline |
| Zipformer streaming tinh chỉnh theo giọng, bản cuối | `pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c5/` | Nhận dạng bản tạm của pipeline A |
| Zipformer, hai bản trước | `pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c4/`, `-c3/` | Dự phòng và đối chiếu |

Các mô hình công khai khác được tải bằng `tools/download_models.py` của từng pipeline: Silero VAD, mô hình đặt dấu câu, Whisper,
MiniLM chọn chủ đề và mô hình đọc chữ của PP-OCR.

## Dữ liệu

Repo chứa **metadata** của bộ dữ liệu tiếng Anh theo giọng người nói do nhóm xây dựng, trong `training/ted_accent/`:

- `manifest/index.json`: danh sách bài, nguồn video, giọng người nói đã được xác nhận bằng tai người;
- `manifest/split.json`: cách chia train, dev, test theo người nói;
- `manifest/label_scores.jsonl`: điểm chấm độ khớp giữa phụ đề và lời nói của từng câu;
- các bảng `.xlsx`: danh sách video do nhóm chọn và kết quả nghe xác nhận giọng.

Âm thanh và phụ đề gốc không nằm trong repo. Bài nói TED thuộc giấy phép
[CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/), không được dùng cho mục đích thương mại; các video YouTube khác
thuộc bản quyền của chủ kênh. Bộ dữ liệu được dùng cho mục đích học tập, nhằm chứng minh tính khả thi của bài toán, không phục vụ mục đích
thương mại.

## Mục đích sử dụng

Mã nguồn và mô hình phục vụ học tập trong khuôn khổ đồ án môn học, không dùng cho mục đích thương mại.
