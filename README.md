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
      ├─ pipeline_a/engine_server.py          Zipformer streaming + VAD → dấu câu → tách câu → wait-k → Marian → Stabilizer
      │                                       └ mỗi câu chốt: Whisper nghe lại → sửa thuật ngữ → Marian beam 4
      ├─ pipeline_b/engine_server.py          (so khung) → PP-OCR det + rec tiếng Anh → gom dòng thành đoạn → Marian (bộ nhớ) → thuật ngữ
      └─ backend/pipeline_c/engine_server.py  faster-whisper (thời gian từng từ) → gom câu → Marian → thuật ngữ
```

| Thư mục | Nội dung |
|---|---|
| `pipeline_a/` | Engine Pipeline A, bộ đo `tools/eval_stream.py` (xem `pipeline_a/README.md`) |
| `pipeline_b/` | Engine Pipeline B, bộ dữ liệu tự sinh và bộ đo `tools/eval_ocr.py` (xem `pipeline_b/README.md`) |
| `backend/pipeline_c/` | Engine Pipeline C (xem `backend/pipeline_c/README.md`) |
| `backend/TranslatorApi/` | Backend .NET 10, chạy và tự khởi động lại cả hai engine |
| `frontend/` | Electron + React + TypeScript (Vite) |
| `training/` | Finetune Marian và đánh giá (xem `training/README.md`) |
| `docs/` | Hỏi đáp đồ án, báo cáo tiến độ Pipeline C, hướng dẫn cài bản demo |
| `glossary.csv` | ~1.170 thuật ngữ, nhập ở tab Thuật ngữ |

Không có trong git (tải hoặc tạo lại được): `pipeline_a/models/`, `pipeline_b/models/`, `pipeline_b/samples/hardsub/`,
`backend/pipeline_c/models/`, `dataset/`,
`training/data/`, `training/runs/`, `training/.venv/`, `backend/TranslatorApi/data/` (SQLite và video đã tải lên), `node_modules/`.

## Train và test

Toàn bộ quá trình thực nghiệm theo đúng thứ tự (dữ liệu → phân tích → baseline → thí nghiệm → test → phân tích lỗi → triển khai),
kèm thông số từng thí nghiệm và bảng kết quả: **[quy_trinh/](quy_trinh/README.md)**.

Hai file ở thư mục gốc:

| file | làm gì | chạy bằng |
|---|---|---|
| `train.py` | finetune model dịch dùng chung (Marian opus-mt-en-vi), siêu tham số ghi ở đầu file | `training\.venv\Scripts\python train.py` |
| `test.py` | chấm model dịch hoặc từng pipeline trên tập test | `training\.venv\Scripts\python test.py <mt\|a\|b\|c\|unit>` |

```
training\.venv\Scripts\python train.py                         # Marian (~25 phút trên RTX 4060) -> training/runs/final_marian/best
training\.venv\Scripts\python test.py mt --model training/runs/final_marian/best --prefix ">>vie<<"
training\.venv\Scripts\python test.py a       # Pipeline A trên PhoST test (WER, BLEU, chrF++)
training\.venv\Scripts\python test.py b       # Pipeline B trên bộ ảnh phụ đề (OCR + dịch)
training\.venv\Scripts\python test.py c       # Pipeline C trên PhoST test
training\.venv\Scripts\python test.py unit    # unit test
```
`train.py` và `test.py` là lối vào gọn cho người đọc; các thí nghiệm chi tiết (E1–E9, thử NLLB N1–N2 rồi bỏ, ablation từng pipeline) dùng các
script trong `training/scripts/` và `pipeline_*/tools/`, mô tả trong báo cáo.

## Kết quả thực nghiệm

Toàn bộ quá trình tối ưu (mỗi thí nghiệm: lý do, tham số, kết quả, giữ hay bỏ) và bảng trước/sau trên tập test nằm ở
**[BAO_CAO_THUC_NGHIEM.md](BAO_CAO_THUC_NGHIEM.md)**. App nhỏ, bật thường trực, nên cả ba pipeline chỉ dùng **Marian**
(75 MB, CPU) cho lõi dịch; NLLB-600M đã thử nhưng nặng gấp 8, chậm gấp 4–8 lần mà chỉ hơn rất ít (báo cáo mục 8). Cấu hình đang dùng:

| | nhận dạng / OCR | model dịch |
|---|---|---|
| A | Zipformer lớn + Whisper small.en beam 3 | Marian finetune E7 (`models/opus-mt-en-vi-ft-ct2`) |
| B | PP-OCRv4 det + en_PP-OCRv5 rec, phóng ảnh tự động | Marian finetune E7 (`models/opus-mt-en-vi-ft-ct2`) |
| C | Whisper small.en, dùng câu trước làm ngữ cảnh | Marian finetune E7 (`models/opus-mt-en-vi-ft-ct2`) |

Model finetune tạo bằng `training/` (xem `training/README.md`), đưa vào app bằng `training/scripts/deploy_mt.py`. Không có model
finetune thì mỗi pipeline tự dùng model gốc.

## Cài đặt (làm một lần)
Cần: Python 3.10+, .NET 10 SDK, Node.js 20+, **Git LFS**.

**Model tự train có sẵn trong repo** (qua Git LFS), không phải train lại:
- `*/models/opus-mt-en-vi-ft-ct2/`: Marian E7, lõi dịch của cả A, B, C.
- `pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c5/`: Zipformer finetune trên dataset v3 theo giọng, 30,3 giờ (C5c, bản tạm của A, app dùng mặc định;
  test v3 WER 19,51% so với 20,91% của C4).
- `pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c4/`: bản trước (C4, 20,8 giờ), app tự dùng nếu thiếu C5c (`--asr ted_c4`).
- `pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c3/`: bản finetune trước (C3, 4 giờ), giữ để so (`--asr ted_c3`).

```
git lfs install          # một lần trên máy, TRƯỚC khi clone
git clone https://github.com/yuanli84/Project_Machine_Learning_ADVANCED.git
git lfs pull             # nếu đã clone trước khi cài LFS: tải các file model thật (không thì chỉ có file trỏ vài trăm byte)
```

Các model công khai còn lại (Silero VAD, model dấu câu, Zipformer gốc, Whisper) do `download_models.py` tự tải, như bên dưới.

**Dữ liệu không nằm trong repo**, vì giấy phép không cho phát tán lại:
- IWSLT'15, PhoMT, PhoST, FLEURS: tải từ nguồn gốc vào `dataset/` (PhoST phải đăng ký với VinAI).
- Bộ TED theo giọng tự dựng: nhãn giọng đã nghe xác nhận, cách chia tập và điểm phụ đề nằm ở `training/ted_accent/` (`review_accents.xlsx`,
  `manifest/`). Âm thanh và phụ đề TED (giấy phép CC BY-NC-ND) tải lại bằng `python -I training/ted_accent/build_dataset.py` rồi
  `build_dataset.py --fill 60`, sau đó chép `manifest/*.json*` vào `dataset/ted_accent/` và chạy
  `python -I training/ted_accent/layout.py` để xếp bài theo giọng. Bố cục: `dataset/ted_accent/accent_<giọng>/phu_de_nguoi/<id>/`
  (phụ đề người làm) và `accent_<giọng>/nhan_whisper/<id>/` (nhãn Whisper); bài chờ xác nhận ở `_cho_xac_nhan/`, bài bị loại ở `_bi_loai/`.
  Script đọc bài qua `layout.talk_dir(id)`, không tự ghép đường dẫn.
- Train lại Zipformer C3: `training/zipformer_ft/stage1.sh` → `stage2.sh` → `stage3.sh` trong Docker image `k2fsa/icefall:torch2.4.1-cuda12.4`
  (cách chạy ở `BAO_CAO_TONG_HOP.md`, đợt 12).

```
cd pipeline_a
pip install -r requirements.txt
python tools/download_models.py              # Silero VAD, ASR, dấu câu, Whisper small.en
python tools/convert_mt.py --kind marian     # model dịch cho Pipeline A

cd ..\pipeline_b
pip install -r requirements.txt
python tools/download_models.py              # model đọc chữ tiếng Anh (model dịch dùng chung với A nếu đã có)

cd ..\backend\pipeline_c
pip install -r requirements.txt
python tools\convert_mt.py --kind marian     # model dịch gốc cho Pipeline C

cd ..\..\frontend
npm install
```

Python cho các engine: mặc định `"Python": "auto"` trong `backend/TranslatorApi/appsettings.json`, tự chọn theo thứ tự: biến môi
trường `TRANSLATOR_PYTHON`, rồi `.venv\Scripts\python.exe` ở gốc repo, rồi `python` trong PATH. Máy cần chỉ định riêng thì tạo
`backend/TranslatorApi/appsettings.Local.json` (không đưa lên git), ví dụ:
```json
{ "Engine": { "Python": "C:/Python310/python.exe" }, "VideoEngine": { "Python": "C:/Python310/python.exe" },
  "ImageEngine": { "Python": "C:/Python310/python.exe" } }
```

## Chạy
Từ thư mục gốc:
```
npm run dev:all        # backend + Vite + Electron trong một terminal
```
Backend chạy cả ba engine. Góc trái dưới của app có ba đèn: "Trực tiếp", "Ảnh", "Video"; đợi đèn báo "Sẵn sàng".

Chạy từng phần riêng:
```
cd backend\TranslatorApi && dotnet run -c Release --no-launch-profile     # http://127.0.0.1:5050
cd frontend && npm run dev
cd pipeline_a && python main.py --loopback                                # Pipeline A không cần giao diện
cd pipeline_b && python main.py --image samples/sample.jpg --out out.jpg  # Pipeline B (hoặc --screen, --camera 0, --video x.mp4 --srt x.srt)
cd backend\pipeline_c && python main.py video.mp4 --srt both              # Pipeline C không cần giao diện
```

Kiểm thử:
```
cd pipeline_a && python -m pytest tests
cd pipeline_b && python -m pytest tests
cd backend\pipeline_c && python -m pytest tests
```

## API backend
| | |
|---|---|
| `GET /api/ping` | nhận diện backend của app (Electron dùng để không nhầm với chương trình khác chiếm port) |
| `POST /api/engines/{a,b,c}/restart` | khởi động lại một engine (nút trên giao diện) |
| `GET /api/health` | trạng thái engine Pipeline A |
| `POST /api/session/start` `{source:"loopback"\|"wav", path?, realtime?}`, `POST /api/session/stop` | Pipeline A: bắt đầu/dừng phiên dịch |
| `GET/PUT /api/settings`, `GET/DELETE /api/history` | Pipeline A: cài đặt, lịch sử |
| `GET /api/image/health`, `GET /api/image/capabilities` | trạng thái engine Pipeline B; danh sách màn hình |
| `POST /api/image/translate?name=&region=full\|subtitle` (thân = ảnh) | Pipeline B: dịch chữ trong ảnh, trả về các đoạn `{box, en, vi}` |
| `POST /api/screen/start` `{monitor, region, fps}`, `POST /api/screen/stop` | Pipeline B: đọc màn hình liên tục |
| `GET /api/video/health`, `GET /api/capabilities` | trạng thái engine Pipeline C; model Whisper và model dịch đang có |
| `PUT /api/videos?name=`, `GET /api/videos`, `GET/DELETE /api/videos/{id}` | Pipeline C: tải lên, danh sách, chi tiết, xoá |
| `GET /api/videos/{id}/file`, `POST /api/videos/{id}/process`, `POST /api/videos/{id}/cancel`, `GET /api/videos/{id}/export?lang=` | Pipeline C: phát, dịch, huỷ, xuất `.srt` |
| `GET/POST /api/glossary`, `PUT/DELETE /api/glossary/{id}`, `POST /api/glossary/import` | thuật ngữ, dùng chung |
| SignalR `/hub` | A: `state`, `event`, `settings`. B: `imageState`, `screen`, `screenStats`. C: `videoState`, `video`, `cue`, `videoDeleted` |

## Giới hạn đã biết
- Ba engine chạy song song và mỗi engine nạp model riêng, nên tốn RAM. Máy yếu thì chọn Whisper `base.en` trong tab Cài đặt.
- Pipeline A đã đo trên giọng người thật: PhoST dev (bài TED, giọng người, cả pipeline realtime: BLEU 35,95, bản chốt trễ p50 1,76 s)
  và bộ TED theo giọng (WER theo từng giọng: Việt, Nhật, Ấn, Trung...); số liệu trong `BAO_CAO_TONG_HOP.md`.
- Log đầy đủ (gồm lỗi của engine Python) nằm ở `backend/TranslatorApi/data/logs/` (bản app: `resources/backend/data/logs/`).
- Backend chỉ nghe `127.0.0.1`, không có xác thực. Không mở ra mạng.

## Đóng gói thành app chạy ngay (không cần cài Python, .NET, Node)

```
python packaging/build_app.py              # ra thư mục "../App dịch ngôn ngữ thời gian thực" (~1,4 GB)
python packaging/build_app.py --skip-ui    # chỉ đổi engine/model: dùng lại phần Electron đã build
python packaging/check_engines.py          # chạy thử ba engine bằng Python nhúng đi kèm
python packaging/check_marian_tok.py       # bộ tách từ gọn cho kết quả giống hệt transformers
```

Bản app gồm: Electron (giao diện), backend .NET tự chứa một file, Python 3.10 nhúng chỉ với thư viện engine cần (không torch,
transformers, scipy), và đúng các model cấu hình mặc định dùng: Marian E7, Zipformer C5c, đặt dấu câu INT8, Silero VAD,
Whisper small.en, OCR en_PP-OCRv5. Ba engine dùng chung một thư mục model (biến `TRANSLATOR_MODELS_DIR` do Electron đặt).
Glossary G3 tự nạp ở lần mở đầu (`Glossary:SeedFile`). Whisper base.en/tiny.en tự tải khi người dùng chọn (cần mạng).
