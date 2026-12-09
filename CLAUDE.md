# Ghi chú cho Claude (đọc mỗi lần mở dự án)

Luôn trả lời bằng **tiếng Việt**. Người dùng làm đồ án môn Học máy nâng cao, chạy trên **Windows**,
có .NET 10 (không có .NET 8), Python, Node.js.

## Dự án
Ứng dụng dịch Anh → Việt chạy local. Báo cáo đồ án chia 3 pipeline:
- **Pipeline A**: dịch âm thanh trực tiếp (WASAPI loopback, VAD, ASR streaming, wait-k, Stabilizer). Engine ở `pipeline_a/`
  (xem `pipeline_a/README.md`), tab "Dịch trực tiếp" + cửa sổ overlay.
- **Pipeline B**: dịch hình ảnh (ảnh tải lên/dán, màn hình, phụ đề cứng, camera) bằng OCR. Engine ở `pipeline_b/`
  (xem `pipeline_b/README.md`), tab "Dịch hình ảnh"; bản dịch đọc từ màn hình cũng hiện trên overlay.
- **Pipeline C**: dịch video tải lên, xem kiểu karaoke 8:2. Engine ở `backend/pipeline_c/`, tab "Dịch video".

Ngày 2026-12-07 đã hợp nhất hai thư mục cũ (`realtime-translator` = A, `realtime-translator (1)/realtime-translator` = C)
thành repo này. Backend chạy **ba** engine song song: `EngineHost` (A, mục `Engine` trong appsettings, sự kiện SignalR `state`),
`ImageEngineHost` + `ImageService` (B, mục `ImageEngine`, sự kiện `imageState`, `screen`, `GET /api/image/health`)
và `VideoEngineHost` (C, mục `VideoEngine`, sự kiện `videoState`, `GET /api/video/health`).
Cả ba `*:Python` trỏ thẳng tới `Python310\python.exe`: shell của người dùng có thể đang bật một virtualenv khác
(`Backend_Project_Manager`) không có thư viện nào, nên khi chạy lệnh Python thủ công cũng gọi thẳng đường dẫn đó.

Pipeline B: RapidOCR (PP-OCRv4 det đi kèm gói) + rec tiếng Anh `en_PP-OCRv5_mobile_rec` (`pipeline_b/models/ocr/en_v5`,
tải bằng `tools/download_models.py`). Model rec mặc định của RapidOCR (`ch_v4`) bỏ dấu cách giữa từ tiếng Anh (WER ~30%).
Đo bằng bộ phụ đề cứng tự sinh `tools/make_hardsub.py` (câu IWSLT tst2012/tst2013 vẽ lên khung hình) và `tools/eval_ocr.py`.

**Thực nghiệm và cấu hình đã chốt (2026-12-09): đọc `BAO_CAO_THUC_NGHIEM.md` trước khi đổi gì.** Tóm tắt:
- **App nhỏ, bật thường trực → chỉ dùng Marian** (quyết định của người dùng 2026-12-10; báo cáo mục 8). Đừng đưa NLLB hay model
  nặng khác trở lại app. Lõi dịch: Marian E7 (`training/runs/E7`, train kèm token `>>vie<<`) cho cả A, B, C, triển khai bằng
  `training/scripts/deploy_mt.py --to a b c` vào `models/opus-mt-en-vi-ft-ct2`; config mỗi pipeline tự dùng bản finetune nếu thư mục
  có `model.bin`, không thì Marian gốc. NLLB-600M (N1, N2) chỉ còn là thí nghiệm đã làm (code train ở `training/scripts`).
- A: Zipformer lớn (`--asr auto` chọn khi đã tải) + Whisper small.en beam 3. Tự giữ tên riêng (`engine/names.py`) có sẵn nhưng
  TẮT mặc định: có lợi trên IWSLT văn bản nhưng làm giảm BLEU trên giọng thật PhoST (báo cáo mục 7.5).
- B: rec en_PP-OCRv5, phóng ảnh tự động (`ocr.upscale = 0`). C: token `>>vie<<` cho Marian, Whisper `condition_prev = True`.
- Bộ đo: `pipeline_a/tools/eval_phost_a.py`, `pipeline_b/tools/eval_ocr.py`, `backend/pipeline_c/tools/eval_phost.py`,
  `training/scripts/{evaluate,ct2_check,error_analysis,name_protect}.py`. Quy tắc: chỉnh trên dev, test chạy một lần.
- Lỗi đã gặp, tránh lặp lại: `--fast` của A phải tắt `max_backlog` (bộ đo đã tự làm); `--asr auto` chọn bản lớn nếu có, muốn
  20M phải `--asr small`; `group_by_length` làm sai điểm dev trong Trainer (đã sửa bằng SequentialSampler trong train.py);
  máy ngủ sẽ giết tác vụ nền (chạy tách bằng Start-Process).

Lưu ý tên gọi: engine nằm ở `backend/pipeline_c/` (trước đây đặt nhầm là `pipeline_b`, đã đổi).
Sự kiện engine dùng tiền tố `c_*`.

## Kiến trúc
```
frontend/ (Electron + React + Vite)  ──REST + SignalR /hub──►  backend/TranslatorApi (ASP.NET Core net10, SQLite)
                                                                   │ stdin/stdout, mỗi dòng một JSON
                                                                   ▼
                                                  backend/pipeline_c/engine_server.py (Python, tiến trình con)
```
- Engine: faster-whisper (word timestamps, vad_filter) → `SentenceBuilder` gom từ thành câu
  (`engine/offline.py`) → Marian `opus-mt-en-vi` (finetune E7) qua CTranslate2 INT8 (`engine/translate.py`,
  `prepare()` thêm chữ hoa đầu câu + dấu chấm vì Marian cần) → glossary thay từ trên bản tiếng Việt.
- Giao thức engine (đầu `engine_server.py`): lệnh `transcribe`, `cancel`, `glossary`, `shutdown`;
  sự kiện `ready` (capabilities), `status`, `c_progress`, `c_cue`, `c_vi`, `c_done`, `c_error`, `c_cancelled`.
- Backend (phần C): `VideoEngineHost` (chạy và tự khởi động lại engine C), `VideoPipeline` (hàng đợi, một video một lúc),
  `VideoStore` (bảng `videos`, `cues`), `GlossaryStore`, `Srt` (xuất .srt en/vi/both). Chỉ nghe 127.0.0.1.
- Frontend: tab "Dịch video" (`VideoTab.tsx`) và "Thuật ngữ"; trình xem `Player.tsx` lưới `8fr : 2fr`,
  phụ đề trên video (EN trên, VI dưới), danh sách câu bên phải (tô sáng theo thời gian, bấm để tua),
  một kết nối SignalR dùng chung ở `shared/hub.ts`.
- Models nằm ở `backend/pipeline_c/models/` (không đưa vào git): `opus-mt-en-vi-ct2` (gốc), `opus-mt-en-vi-ft-ct2` (E7),
  `whisper/` (tự tải lần đầu). Tạo model dịch: `python tools/convert_mt.py --kind marian`.
- `VideoEngine:Python` trong appsettings.json trỏ thẳng tới `Python310\python.exe` (bản có đủ thư viện engine),
  vì `python` trên PATH có thể là virtualenv khác không có ctranslate2.
- Glossary (`engine/glossary.py`): vế trái không dấu = thuật ngữ tiếng Anh, áp trên câu EN trước khi dịch
  (tạm thay bằng tên Marian luôn chép nguyên: Twitter, Berlin, Google..., dịch, rồi điền vế phải); hai vế giống nhau
  = giữ nguyên tên riêng. Vế trái có dấu = thay trên bản VI. Chữ hoa đầu từ / từ viết tắt phải khớp hoa thường.
  File `glossary.csv` ở gốc dự án: ~1.170 mục đã đo trên Marian (nhập ở tab Thuật ngữ; dòng `#` là chú thích).
- `av` phải `<17` (faster-whisper chưa hợp với av 17+).

## Chạy
```
cd frontend && npm run dev:all                                            # backend + Vite + Electron chung 1 terminal (khuyên dùng)
cd backend\TranslatorApi && dotnet run -c Release --no-launch-profile     # http://127.0.0.1:5050
cd frontend && npm run dev                                                # Electron
cd backend\pipeline_c && python main.py video.mp4 --whisper small.en --srt both   # không cần giao diện
cd backend\pipeline_c && python -m pytest tests
```

## So với sơ đồ Pipeline C trong báo cáo, còn thiếu
1. **Context Manager**: đưa 3–5 câu trước vào lúc dịch (hiện dịch từng câu riêng).
2. **Diarization** (sherpa-onnx): gán người nói, lưu cột `speaker`, hiện trong danh sách câu.
3. Xuất script dạng JSON (hiện chỉ có .srt).

## Kế hoạch đánh giá và finetune (đã thống nhất)
- Chỉ số: WER (Whisper), BLEU / chrF++ / COMET (dịch), SubER hoặc độ lệch thời gian, RTF, tỉ lệ đúng thuật ngữ.
  Đo dịch hai cách: từ bản chép lời chuẩn và từ đầu ra Whisper để biết khâu nào yếu.
- Lõi dịch dùng chung cho A, B, C: finetune Marian bằng Hugging Face `Seq2SeqTrainer`, rồi convert bằng
  `ct2-transformers-converter` vào `models/opus-mt-en-vi-ct2`.
  - Train: PhoMT (`detokenization/`), thêm văn bản train của PhoST.
  - Dev: IWSLT'15 tst2012. Test: IWSLT'15 tst2013 và PhoMT test.
  - Phải xoá khỏi train các câu trùng với dev/test (PhoMT có câu TED).
  - Mẹo dữ liệu: thêm nhiễu kiểu ASR/OCR; ghép "câu trước <sep> câu hiện tại" để dạy dùng ngữ cảnh.
- Test cả Pipeline C: PhoST test (lấy mẫu 10–20 bài) và FLEURS (en_us + vi_vn).
