# Dịch Anh → Việt chạy local (đồ án Học máy nâng cao)

Một ứng dụng, ba chức năng dùng chung backend, giao diện, lõi dịch và bảng thuật ngữ:

- **Pipeline A, Dịch trực tiếp:** dịch tiếng Anh đang phát trên máy (WASAPI loopback) thành phụ đề tiếng Việt nổi trên màn hình.
- **Pipeline B, Dịch hình ảnh:** đọc chữ tiếng Anh (OCR) trong ảnh tải lên/dán, trên màn hình (phụ đề cứng, trang web, game)
  hoặc qua camera, rồi dịch và phủ bản dịch đúng chỗ chữ gốc.
- **Pipeline C, Dịch video:** tải video tiếng Anh lên, app chép lời, dịch, rồi phát lại với phụ đề song ngữ (bố cục 8:2) và xuất `.srt`.

```
Electron + React ── tab Dịch trực tiếp (+ overlay phụ đề) · Dịch hình ảnh · Dịch video (trình xem 8:2) · Thuật ngữ · Cài đặt · Lịch sử
      │  REST + SignalR /hub
ASP.NET Core (.NET 10) ─ SQLite (thuật ngữ, cài đặt, lịch sử, video, câu phụ đề)
      │  ba tiến trình con, stdin/stdout, mỗi dòng một JSON
      ├─ backend/pipeline_a/engine_server.py          loopback → VAD → Zipformer streaming → dấu câu → sửa lỗi nghe → wait-k → Marian → Stabilizer
      │                                       └ hết câu (VAD): Whisper nghe lại → sửa thuật ngữ → Marian beam 4
      ├─ backend/pipeline_b/engine_server.py          (so khung) → PP-OCR det + rec tiếng Anh → gom dòng thành đoạn → Marian (bộ nhớ) → thuật ngữ
      └─ backend/pipeline_c/engine_server.py  faster-whisper (thời gian từng từ) → gom câu → Marian → thuật ngữ
```

| Thư mục | Nội dung |
|---|---|
| `backend/pipeline_a/` | Engine Pipeline A (xem `backend/pipeline_a/README.md`) |
| `backend/pipeline_b/` | Engine Pipeline B (xem `backend/pipeline_b/README.md`) |
| `backend/pipeline_c/` | Engine Pipeline C (xem `backend/pipeline_c/README.md`) |
| `backend/TranslatorApi/` | Backend .NET 10, chạy và tự khởi động lại cả ba engine |
| `frontend/` | Electron + React + TypeScript (Vite) |
| `glossary.csv` | ~1.170 thuật ngữ, nhập ở tab Thuật ngữ |

Không có trong zip (tải hoặc tạo lại được): `backend/pipeline_*/models/`, `backend/TranslatorApi/data/` (SQLite và video đã tải lên),
`backend/TranslatorApi/bin|obj/`, `frontend/node_modules/` (chạy `npm install`), `frontend/dist/` (tạo bằng `npm run build`).

## Model: chỉ dùng bản pretrained, không finetune
| Khâu | Model | Dùng ở |
|---|---|---|
| Phát hiện giọng nói | Silero VAD | A |
| ASR streaming | Zipformer transducer `streaming-zipformer-en-2023-06-26` (sherpa-onnx) | A |
| Dấu câu + chữ hoa | CNN-BiLSTM `online-punct-en-2024-08-06` (sherpa-onnx) | A |
| ASR chốt câu / chép lời | faster-whisper `small.en` (hoặc tiny/base/distil) | A, C |
| Đọc chữ | PP-OCR det + rec tiếng Anh | B |
| Dịch | Marian `Helsinki-NLP/opus-mt-en-vi` gốc + token `>>vie<<`, CTranslate2 INT8 | A, B, C (dùng chung một bản convert) |

## Chủ đề và Chuẩn bị phiên (xử lý chủ đề lạ)

Marian gốc hay dịch sai thuật ngữ ngoài miền dữ liệu của nó (đo trên máy: "Large Hadron Collider" → "khẩu súng săn lớn", "fine-tuning" → "làm sạch").
Thay vì sửa model, app đưa đúng thuật ngữ vào đầu vào của nó, ba tầng, tầng cụ thể thắng tầng chung:

1. **Glossary chung** (tab Thuật ngữ): luôn áp dụng.
2. **Chủ đề có sẵn**: 17 gói trong `backend/TranslatorApi/Topics/*.csv` (CNTT và AI, y tế, tài chính, kinh doanh, pháp lý, giáo dục, khoa học, môi trường, thể thao, thể thao điện tử, du lịch, ẩm thực, giải trí, chính trị, ô tô, bất động sản, mạng xã hội), nạp vào glossary
   lần chạy đầu. Chọn chủ đề của buổi họp ở ô cuộn "Chủ đề" (tab Dịch trực tiếp hoặc Thuật ngữ); cùng một từ có thể dịch khác nhau theo chủ đề.
   Thêm chủ đề mới: thêm một dòng trong `Services/Topics.cs` và một file CSV cùng id. Muốn nạp lại gói sau khi sửa file, tăng `SeedVersion` trong
   `GlossaryStore.cs`. `python tools/audit_topics.py` (trong `backend/pipeline_a`) đo gói sửa được bao nhiêu lỗi của Marian gốc.
3. **Chuẩn bị phiên** (cột bên phải tab Dịch trực tiếp), như phiên dịch cabin đọc trước bản phác thảo: dán agenda để app bóc tên riêng, từ viết tắt, cụm từ lặp lại
   (`Services/TermExtractor.cs`, không dùng model), hoặc gõ nhanh `Mr. Minh = ông Minh` ngay lúc họp. Thuật ngữ của phiên có ưu tiên cao nhất và được đưa cho
   Whisper làm gợi ý chính tả (`ContextManager.keywords_prompt`) và cho Zipformer làm hotwords.

## Cài đặt (làm một lần)
Cần: Python 3.10+, .NET 10 SDK, Node.js 20+.

```
cd backend\pipeline_a
pip install -r requirements.txt
python tools/download_models.py              # Silero VAD, ASR, dấu câu, Whisper small.en
python tools/convert_mt.py                   # Marian gốc → CTranslate2 INT8 (B và C tự dùng chung bản này)

cd ..\pipeline_b
pip install -r requirements.txt
python tools/download_models.py              # model đọc chữ tiếng Anh

cd ..\pipeline_c
pip install -r requirements.txt              # Whisper tải tự động lần đầu; model dịch dùng chung với A

cd ..\..\frontend
npm install
```

Đường dẫn Python cho từng engine nằm trong `backend/TranslatorApi/appsettings.json`: `Engine:Python` (A),
`ImageEngine:Python` (B), `VideoEngine:Python` (C). Hiện cả ba trỏ tới `Python310\python.exe`; máy khác thì sửa ba mục này.

## Chạy
```
cd frontend && npm run dev:all       # backend + Vite + Electron trong một terminal
```
Backend chạy cả ba engine. Góc trái dưới của app có ba đèn: "Trực tiếp", "Ảnh", "Video"; đợi đèn báo "Sẵn sàng".

Chạy từng phần riêng:
```
cd backend\TranslatorApi && dotnet run -c Release --no-launch-profile     # http://127.0.0.1:5050
cd frontend && npm run dev
cd backend\pipeline_a && python main.py --loopback                                # Pipeline A không cần giao diện
cd backend\pipeline_b && python main.py --image samples/sample.jpg --out out.jpg  # Pipeline B (hoặc --screen, --camera 0, --video x.mp4 --srt x.srt)
cd backend\pipeline_c && python main.py video.mp4 --srt both              # Pipeline C không cần giao diện
```

Kiểm thử:
```
cd backend\pipeline_a && python -m pytest tests
cd backend\pipeline_b && python -m pytest tests
cd backend\pipeline_c && python -m pytest tests
```

## API backend
| | |
|---|---|
| `GET /api/health` | trạng thái engine Pipeline A |
| `POST /api/session/start` `{source:"loopback"\|"wav", path?, realtime?}`, `POST /api/session/stop` | Pipeline A: bắt đầu/dừng phiên dịch |
| `GET/PUT /api/settings`, `GET/DELETE /api/history` | Pipeline A: cài đặt, lịch sử |
| `GET /api/image/health`, `GET /api/image/capabilities` | trạng thái engine Pipeline B; danh sách màn hình |
| `POST /api/image/translate?name=&region=full\|subtitle` (thân = ảnh) | Pipeline B: dịch chữ trong ảnh, trả về các đoạn `{box, en, vi}` |
| `POST /api/screen/start` `{monitor, region, fps}`, `POST /api/screen/stop` | Pipeline B: đọc màn hình liên tục |
| `GET /api/video/health`, `GET /api/capabilities` | trạng thái engine Pipeline C; model Whisper và model dịch đang có |
| `PUT /api/videos?name=`, `GET /api/videos`, `GET/DELETE /api/videos/{id}` | Pipeline C: tải lên, danh sách, chi tiết, xoá |
| `GET /api/videos/{id}/file`, `POST /api/videos/{id}/process`, `POST /api/videos/{id}/cancel`, `GET /api/videos/{id}/export?lang=` | Pipeline C: phát, dịch, huỷ, xuất `.srt` |
| `GET/POST /api/glossary`, `PUT/DELETE /api/glossary/{id}`, `POST /api/glossary/import` | thuật ngữ, dùng chung (có trường `topic`, rỗng = chung) |
| `GET /api/topics`, `PUT /api/topics/active` | danh mục chủ đề và chủ đề đang bật |
| `GET/PUT/DELETE /api/briefing`, `POST /api/briefing/note`, `POST /api/briefing/extract` | Chuẩn bị phiên: thuật ngữ riêng của buổi họp, ô nhập nhanh, bóc thuật ngữ từ văn bản |
| SignalR `/hub` | A: `state`, `event`, `settings`. B: `imageState`, `screen`, `screenStats`. C: `videoState`, `video`, `cue`, `videoDeleted` |

## Giới hạn đã biết
- Ba engine chạy song song và mỗi engine nạp model riêng, nên tốn RAM. Máy yếu thì chọn Whisper `base.en` trong tab Cài đặt.
- Pipeline A mới đo trên giọng đọc máy (`backend/pipeline_a/samples/test_long.wav`), chưa đo trên giọng người.
- Marian gốc dịch từng câu độc lập: xưng hô, đại từ giữa các câu chưa nhất quán (muốn tốt hơn phải finetune — ngoài phạm vi).
- Backend chỉ nghe `127.0.0.1`, không có xác thực. Không mở ra mạng.
