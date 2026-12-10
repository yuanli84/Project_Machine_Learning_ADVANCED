# Pipeline A: dịch âm thanh trực tiếp (EN → VI, chạy trên máy)

Chỉ dùng model **pretrained**, không finetune gì. Mục tiêu của bản này là chạy được và đọc được: mỗi khối trong sơ đồ
nằm ở một file riêng, đầu mỗi file có ghi chú giải thích khối đó làm gì và vì sao cần nó.

```
Thu âm ──chunk 120 ms──▶ Tiền xử lý ──16 kHz mono──▶ Silero VAD ──đoạn có tiếng──▶ Zipformer streaming ──partial──▶ Sửa lỗi nghe nhầm
(capture.py)            (preprocess.py)            (vad.py)       │                (asr_stream.py)                  (correct.py)
                                                                  │ hết câu (VAD)                                       │
                                                                  └──────▶ Whisper chốt câu ──bản chốt──────────────────┘
                                                                           (whisper_final.py)                           │
                                                                                                        văn bản tiếng Anh│
  ┌─────────────────────────────── Lõi dịch dùng chung ──────────────────────────────┐                                ▼
  │ Context Manager (context.py) ─ngữ cảnh─▶ Dịch máy Marian INT8 ◀─thuật ngữ─ Glossary │◀──cụm đã chốt── Policy dịch/đợi
  │                                         (translate.py)          (glossary.py)       │                 wait-k (policy.py)
  └─────────────────────────────────────────────┬────────────────────────────────────┘
                                                 ▼ bản dịch tạm
                                     Stabilizer (stabilizer.py) ──bản dịch ổn định──▶ Overlay phụ đề (frontend/Electron)
```
File ghép mọi thứ lại: `engine/pipeline.py`. Tham số: `engine/config.py`.
Glossary được lưu trong SQLite ở backend (tab Thuật ngữ); backend gửi cả bảng xuống engine bằng lệnh `glossary` mỗi khi bảng đổi.
Chạy riêng bằng `main.py` thì đọc thẳng `glossary.csv` ở thư mục gốc.

## Các model (đều pretrained)

| Khối | Model | Vì sao chọn |
|---|---|---|
| VAD | Silero VAD v4 (ONNX, 0,6 MB) | rất nhẹ (~1 ms / 120 ms âm thanh), phân biệt tiếng nói với nhạc/ồn tốt |
| ASR streaming | Zipformer transducer `streaming-zipformer-en-2023-06-26` (k2-fsa, ~75 MB INT8) | ra chữ liên tục khi người còn đang nói, có hotwords |
| Dấu câu | CNN-BiLSTM `online-punct-en-2024-08-06` (~7 MB) | Zipformer ra chữ HOA không dấu; cần dấu chấm để tách câu sớm |
| ASR chốt câu | faster-whisper `small.en` (INT8) | chính xác hơn nhiều, nhưng phải đợi hết câu |
| Dịch | Marian `Helsinki-NLP/opus-mt-en-vi` (CTranslate2 INT8, ~75 MB) | nhỏ, nhanh, dịch lại prefix mỗi 2 từ vẫn kịp |

## Cài và chạy

```
pip install -r requirements.txt
python tools/download_models.py        # VAD, Zipformer, dấu câu, Whisper small.en  →  models/
python tools/convert_mt.py             # Marian gốc → CTranslate2 INT8 (cần torch lúc convert)

python main.py --wav samples/test_long.wav --show-drafts    # xem từng bản tạm, bản chốt tạm, bản Whisper
python main.py --loopback                                   # mở YouTube tiếng Anh rồi chạy
python -m pytest tests
```
Trong app: backend .NET chạy `engine_server.py` (giao thức ghi ở đầu file), tab "Dịch trực tiếp" bấm Bắt đầu.

## Một câu đi qua pipeline như thế nào (log thật từ `samples/test_long.wav`)

```
 13.15s [tạm #0] Hullo, mọi │ người và                       ← Hullo, every one and welcome to
 14.15s [tạm #0] Hullo, mọi người │ và chào mừng đến với bài giảng
 15.23s [chốt tạm #0] Hullo, mọi người và chào mừng đến với buổi thuyết trình ngày hôm nay trên học máy.
        EN: Hullo, every one and welcome to to Day's lecture on machine learning,
 16.73s [WHISPER #0]  Xin chào mọi người, và chào mừng đến với buổi thuyết trình hôm nay trên học máy.
        EN: Hello everyone, and welcome to today's lecture on machine learning.
```
(phần trước `│` = đã khoá, phần sau = đuôi tạm)
1. Zipformer nghe thành "HULLO EVERY ONE AND WELCOME TO TO DAY'S"; model dấu câu thêm dấu phẩy, chữ hoa.
2. Wait-k (k = 4, bỏ 1 từ cuối): đủ 4 từ mới dịch; sau đó cứ thêm 2 từ dịch lại; chỉ hiện (n − k + 1) × 1,3 âm tiết đầu.
3. Stabilizer (agree = 2): "Hullo, mọi người" giống nhau ở 2 lần dịch liên tiếp → khoá, không bao giờ nhảy nữa.
4. VAD thấy im lặng 0,55 s → hết đoạn nói → chốt câu, dịch bản chốt tạm bằng beam 4 (hiện ngay).
5. Whisper nghe lại đúng đoạn âm thanh đó: "Hello everyone, and welcome to today's lecture" → dịch lại → thay dòng.

Sửa lỗi nghe nhầm ở cùng file mẫu: Zipformer không hotwords nghe "PIE TORCH", "GET HUB"; có hotwords từ glossary thì
ra "PY TORCH", "GIT HUB"; bộ so khớp mờ ghép lại thành "PyTorch", "GitHub" trước khi dịch.

## Đo từng khâu (2 nhân CPU, `samples/test_long.wav` 27 s, giả lập thời gian thực, trước khi tối ưu)

| khâu | p50 (ms) | ghi chú |
|---|---|---|
| tiền xử lý / VAD / Zipformer mỗi chunk 120 ms | 0,3 / 0,8 / 0,3 (p95 46) | tổng ≪ 120 ms → không dồn ứ (`lag_queue` ≈ 0) |
| dấu câu | 11 | |
| Marian bản tạm (greedy) | 180 | máy 4–8 nhân nhanh hơn 2–3 lần |
| Marian bản chốt (beam 4) | 390 | |
| Whisper small.en mỗi đoạn | 2.860 (base.en: 970) | chạy ở luồng riêng, không chặn phụ đề |
| hết câu → bản Whisper hiện ra | 3.600 (base.en: 1.850) | |

Máy yếu: chọn Whisper `base.en` trong tab Cài đặt (hoặc `--whisper base.en`).

## Tối ưu pipeline (giữ nguyên model)

Đo bằng `python tools/bench.py --wav <file> --runs 2`: chạy theo đúng thời gian thực, lấy trung vị 2 lần, máy 2 nhân.
Hai file thử: `test_long.wav` (5 câu, nghỉ 0,9 s giữa các câu) và `test_continuous.wav` (10 câu nói liền, nghỉ 0,15 s
— giống người thật giảng bài hơn). `final_wait` = từ lúc một câu được chốt tới lúc bản Whisper của chính câu đó hiện ra.

| chỉ số | test_long: trước → sau | test_continuous: trước → sau |
|---|---|---|
| **final_wait p50** (ms) | 3.511 → 3.735 (như cũ, nhiễu đo) | **9.339 → 3.605** |
| **final_wait p95** (ms) | 4.148 → 4.656 | **17.121 → 4.176** |
| first_vi p50: bắt đầu nói → chữ Việt đầu tiên (ms) | 2.232 → 2.208 | 1.212 → 1.219 |
| draft_lag p50: chữ Anh mới → bản tạm (ms) | 123 → 139 | 122 → 125 |
| flicker: số lần chữ đã hiện bị đổi | 6 → 5 | 15 → 12 |
| WER câu cuối | 0 → 0 | 0 → 0 |
| số lần chạy Whisper | 5 → 5 | 3 → 10 |
| CPU (số nhân dùng trung bình) | 0,80 → 0,88 | 0,58 → 0,98 |

### Đã làm, và vì sao
1. **Whisper theo CÂU thay vì theo ĐOẠN** (`WhisperCfg.unit = "sentence"`). Trước: Whisper chỉ chạy khi VAD báo hết
   đoạn nói. Người nói liền mạch thì đoạn dài tới 15 s, nên câu đầu đoạn phải đợi cả đoạn (p95 17 s). Sau: Zipformer có
   mốc thời gian từng token (`asr_stream.word_times()`), nên khi một câu được chốt theo dấu chấm thì cắt ngay đúng âm
   thanh của câu đó gửi Whisper. Đây là thay đổi tạo ra gần hết khác biệt ở bảng trên.
   Cái giá: chạy Whisper nhiều lần hơn, vì encoder Whisper luôn xử lý cửa sổ 30 s dù câu chỉ 3 s → CPU tăng.
2. **Cắt gối đầu + bỏ từ thừa ở mép** (`segmenter.trim_edges`). Token của transducer phát ra *sau* lúc từ bắt đầu
   (phải nghe một phần mới nhận ra), nên cắt đúng mốc token sẽ mất âm đầu của câu sau ("Whisper listens" → "For listens").
   Hai câu liền nhau được cho gối lên nhau, rồi bỏ ≤ 2 từ thừa ở mép bằng cách gióng với chữ Zipformer.
3. **Ghép nhiều câu vào một lần Whisper khi bị dồn việc** (`batch_max_s = 12`). Cũng vì cửa sổ 30 s cố định, 3 câu
   chạy chung tốn gần bằng 1 câu. Lúc máy rảnh thì mỗi câu một lần (trễ thấp), lúc dồn thì tự ghép (theo kịp).
   Ghép quá dài (thử 23 s) thì Whisper bỏ sót cả câu, nên giới hạn 12 s và thêm lưới an toàn: Whisper ra < 50% số
   từ so với Zipformer thì giữ bản chốt tạm, không xoá dòng (`reason: "whisper-miss"`).
4. **Ép prefix cho bản tạm** (`MtCfg.force_prefix`). Phần đã khoá được đưa vào Marian làm `target_prefix`, model chỉ
   sinh tiếp phần sau → bản tạm luôn khớp phần đã khoá, đuôi bớt nhảy (flicker 15 → 12, 6 → 5). Không nhanh hơn.
5. **Giải mã bản tạm vừa đủ** (`MtCfg.bounded_draft`). Wait-k chỉ cho hiện (n−k+1)×1,3 âm tiết, nên dừng giải mã ở đó
   (nhanh hơn ~15% mỗi lần dịch, nhiều hơn ở đầu câu).
6. **Dùng lại bản dịch khi Whisper nghe giống Zipformer** (`reuse_same`): bớt lần dịch (66 → 61).
7. **Chia luồng CPU** (`auto_threads`): tổng số luồng của Zipformer + Marian + Whisper không vượt số nhân.
   Trên file thử thì gần như không đổi, vì mỗi câu chỉ tốn ~0,8 nhân. Giữ lại cho trường hợp máy bận.

### Đã thử, không dùng
- **Bỏ Whisper khi Zipformer "tự tin"** (dựa vào `ys_probs` = log-xác suất từng token). Câu Zipformer nghe đúng hoàn
  toàn vẫn có từ ở −1,3, ngang với câu nghe sai (−1,6 … −2,2) → không có ngưỡng nào tách được.
  Xác suất của transducer không được hiệu chỉnh (calibrated), nên không dùng làm độ tin cậy được.
- Lần đo "trước" đầu tiên cho số rất xấu (Whisper 4,5 s, bản tạm 490 ms) vì máy đang bận việc khác. Đo lại khi máy rảnh
  mới ra số thật ở bảng trên. Bài học: luôn đo nhiều lần, ghi tải máy, và so trên cùng điều kiện.

### Độ trễ còn lại nằm ở đâu
- `first_vi` ≈ 1,2–2,2 s gần như hoàn toàn là **chờ có đủ từ** (k = 4 từ + 1 từ giữ lại ≈ 1,5 s lời nói) cộng ~0,3 s
  Zipformer nhìn sang phải. Dịch chỉ tốn ~0,13 s. Muốn nhanh hơn thì giảm k (đổi chất lượng lấy tốc độ).
- `final_wait` ≈ 3,6 s gần như hoàn toàn là **thời gian Whisper small.en chạy trên 2 nhân**. Máy 8 nhân hoặc
  `base.en` thì ~1–1,5 s. Đây là chỗ duy nhất còn lại mà chỉ đổi model (hoặc phần cứng) mới giảm được.

## Thí nghiệm để hiểu bản chất

| thử | lệnh | sẽ thấy |
|---|---|---|
| wait-k nhỏ vs lớn | `--k 1 --show-drafts` vs `--k 8` | k nhỏ: chữ hiện sớm nhưng hay đoán sai trật tự; k lớn: trễ hơn, đúng hơn |
| không ổn định hoá | `--agree 1 --show-drafts` | phần đã hiện bị thay liên tục (phụ đề "nhảy") |
| không giữ từ cuối | `--hold 0 --show-drafts` | bản tạm dịch theo từ Zipformer còn đang sửa, sai nhiều hơn |
| chỉ Zipformer | `--whisper off` | bản chốt = bản Zipformer, thấy rõ lỗi nghe ("Hullo", "near old networks") |
| không glossary | `--glossary none.csv` | "pie torch", "get hub" lọt vào bản dịch |
| bỏ token `>>vie<<` | sửa `MtCfg.target_token = ""` | Marian bỏ từ: "Machine learning is…" → "Việc học là…" |
| ngữ cảnh cho Marian | `ContextCfg.mt_mode = "concat"` | hầu như không đổi; xem `context.py` vì sao |
| ghi lại sự kiện | `--jsonl out.jsonl` | mọi sự kiện kèm thời điểm, đúng như frontend nhận |
| Whisper theo đoạn (cũ) | `tools/bench.py --wav samples/test_continuous.wav --set whisper.unit=segment` | câu đầu đoạn đợi tới 17 s |
| tắt mọi tối ưu | `tools/bench.py --set whisper.unit=segment --set whisper.batch_max_s=0 --set mt.force_prefix=false --set mt.bounded_draft=false --set reuse_same=false --set auto_threads=false` | đúng cấu hình "trước" |

## Giới hạn đã biết
- Chỉ thu **toàn hệ thống** (mọi app đang phát tiếng); thu riêng một app cần Process Loopback API của Windows.
- Zipformer pretrained trên sách nói (LibriSpeech/GigaSpeech): giọng lạ, nhạc nền, nhiều người nói chen nhau thì kém;
  Whisper sửa được phần lớn nhưng chỉ ở bản chốt.
- Marian gốc dịch từng câu độc lập: xưng hô / đại từ giữa các câu không nhất quán. Muốn khá hơn phải finetune
  (có ngữ cảnh, có nhiễu kiểu ASR) — ngoài phạm vi bản này.
- `samples/*.wav` là giọng máy (Piper), sạch hơn giọng người. Tạo file khác: `tools/make_test_wav.py`.
- Ranh giới câu do model dấu câu quyết định. Nó đặt sai thì câu hiển thị cũng sai ranh giới ("…system works first.").
  Whisper sửa chữ trong câu nhưng không dời ranh giới đã hiện.
