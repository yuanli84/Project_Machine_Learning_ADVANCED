# Dịch Anh → Việt chạy local (đồ án Học máy nâng cao)

Một ứng dụng, hai chức năng dùng chung backend, giao diện và bảng thuật ngữ:

- **Pipeline A, Dịch trực tiếp:** dịch tiếng Anh đang phát trên máy (WASAPI loopback) thành phụ đề tiếng Việt nổi trên màn hình.
- **Pipeline C, Dịch video:** tải video tiếng Anh lên, app chép lời, dịch, rồi phát lại với phụ đề song ngữ (bố cục 8:2) và xuất `.srt`.
- Pipeline B (dịch hình ảnh bằng OCR) chưa làm.

```
Electron + React ── tab Dịch trực tiếp (+ overlay phụ đề) · Dịch video (trình xem 8:2) · Thuật ngữ · Cài đặt · Lịch sử
      │  REST + SignalR /hub
ASP.NET Core (.NET 10) ─ SQLite (thuật ngữ, cài đặt, lịch sử, video, câu phụ đề)
      │  hai tiến trình con, stdin/stdout, mỗi dòng một JSON
      ├─ pipeline_a/engine_server.py          Zipformer streaming + VAD → dấu câu → tách câu → wait-k → Marian → Stabilizer
      │                                       └ mỗi câu chốt: Whisper nghe lại → sửa thuật ngữ → Marian beam 4
      └─ backend/pipeline_c/engine_server.py  faster-whisper (thời gian từng từ) → gom câu → Marian/NLLB → thuật ngữ
```

| Thư mục | Nội dung |
|---|---|
| `pipeline_a/` | Engine Pipeline A, bộ đo `tools/eval_stream.py` (xem `pipeline_a/README.md`) |
| `backend/pipeline_c/` | Engine Pipeline C (xem `backend/pipeline_c/README.md`) |
| `backend/TranslatorApi/` | Backend .NET 10, chạy và tự khởi động lại cả hai engine |
| `frontend/` | Electron + React + TypeScript (Vite) |
| `training/` | Finetune Marian và đánh giá (xem `training/README.md`) |
| `docs/` | Hỏi đáp đồ án, báo cáo tiến độ Pipeline C, hướng dẫn cài bản demo |
| `glossary.csv` | ~1.170 thuật ngữ, nhập ở tab Thuật ngữ |

Không có trong git (tải hoặc tạo lại được): `pipeline_a/models/`, `backend/pipeline_c/models/`, `dataset/`,
`training/data/`, `training/runs/`, `training/.venv/`, `backend/TranslatorApi/data/` (SQLite và video đã tải lên), `node_modules/`.

## Cài đặt (làm một lần)
Cần: Python 3.10+, .NET 10 SDK, Node.js 20+.

```
cd pipeline_a
pip install -r requirements.txt
python tools/download_models.py              # Silero VAD, ASR, dấu câu, Whisper small.en
python tools/convert_mt.py --kind marian     # model dịch cho Pipeline A

cd ..\backend\pipeline_c
pip install -r requirements.txt
python tools\convert_mt.py --kind marian     # model dịch cho Pipeline C (thêm --kind nllb nếu muốn)

cd ..\..\frontend
npm install
```

Đường dẫn Python cho từng engine nằm trong `backend/TranslatorApi/appsettings.json`: `Engine:Python` cho
Pipeline A và `VideoEngine:Python` cho Pipeline C. Nếu `python` trên máy không phải bản đã cài thư viện, sửa hai mục này.

## Chạy
Từ thư mục gốc:
```
npm run dev:all        # backend + Vite + Electron trong một terminal
```
Backend chạy cả hai engine. Góc trái dưới của app có hai đèn, "Trực tiếp" và "Video"; đợi đèn báo "Sẵn sàng".

Chạy từng phần riêng:
```
cd backend\TranslatorApi && dotnet run -c Release --no-launch-profile     # http://127.0.0.1:5050
cd frontend && npm run dev
cd pipeline_a && python main.py --loopback                                # Pipeline A không cần giao diện
cd backend\pipeline_c && python main.py video.mp4 --srt both              # Pipeline C không cần giao diện
```

Kiểm thử:
```
cd pipeline_a && python -m pytest tests
cd backend\pipeline_c && python -m pytest tests
```

## API backend
| | |
|---|---|
| `GET /api/health` | trạng thái engine Pipeline A |
| `POST /api/session/start` `{source:"loopback"\|"wav", path?, realtime?}`, `POST /api/session/stop` | Pipeline A: bắt đầu/dừng phiên dịch |
| `GET/PUT /api/settings`, `GET/DELETE /api/history` | Pipeline A: cài đặt, lịch sử |
| `GET /api/video/health`, `GET /api/capabilities` | trạng thái engine Pipeline C; model Whisper và model dịch đang có |
| `PUT /api/videos?name=`, `GET /api/videos`, `GET/DELETE /api/videos/{id}` | Pipeline C: tải lên, danh sách, chi tiết, xoá |
| `GET /api/videos/{id}/file`, `POST /api/videos/{id}/process`, `POST /api/videos/{id}/cancel`, `GET /api/videos/{id}/export?lang=` | Pipeline C: phát, dịch, huỷ, xuất `.srt` |
| `GET/POST /api/glossary`, `PUT/DELETE /api/glossary/{id}`, `POST /api/glossary/import` | thuật ngữ, dùng chung |
| SignalR `/hub` | A: `state`, `event`, `settings`. C: `videoState`, `video`, `cue`, `videoDeleted` |

## Giới hạn đã biết
- Hai engine chạy song song và mỗi engine nạp model riêng, nên tốn RAM. Máy yếu thì chọn Whisper `base.en` trong tab Cài đặt.
- Pipeline A mới đo trên giọng đọc máy (`pipeline_a/samples/test_long.wav`), chưa đo trên giọng người (PhoST/FLEURS).
- Backend chỉ nghe `127.0.0.1`, không có xác thực. Không mở ra mạng.
