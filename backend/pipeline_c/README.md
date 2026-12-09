# Pipeline C: dịch video tải lên (EN→VI)

```
video/âm thanh → faster-whisper (word timestamps, VAD lọc im lặng, beam 5)
   → SentenceBuilder: gom từ thành câu theo dấu câu / khoảng lặng / độ dài
   → Marian opus-mt-en-vi finetune E7 (CTranslate2 INT8, beam 4, token >>vie<<) → thuật ngữ → sự kiện c_cue / c_vi
```

Whisper hay cắt segment giữa câu ("...the squalid quarter" | "of the brothels."). Dịch theo segment thì model dịch
nhận hai mảnh vụn, nên ta gom lại thành câu hoàn chỉnh trước rồi mới dịch.

| File | Việc |
|---|---|
| `engine/offline.py` | `SentenceBuilder`, `OfflineRunner` (chạy một video, phát sự kiện) |
| `engine/translate.py` | dịch CTranslate2; `prepare()` thêm chữ hoa đầu câu và dấu chấm (Marian cần) |
| `engine/glossary.py` | thay thuật ngữ trên bản dịch tiếng Việt |
| `engine/config.py` | model, beam, cách tách câu |
| `engine_server.py` | engine chạy dưới backend, giao thức JSON từng dòng (mô tả ở đầu file) |
| `main.py` | chạy một video từ console, in câu và ghi `.srt` |
| `tools/convert_mt.py` | tải và convert model dịch |

```
pip install -r requirements.txt
python tools/convert_mt.py --kind marian     # Marian gốc; bản finetune E7: training/scripts/deploy_mt.py --to c
python main.py video.mp4 --whisper small.en --mt marian --srt both
python -m pytest tests
```

Lưu ý: `av` phải `<17` (bản mới hơn chưa tương thích faster-whisper). Model Whisper tự tải về `models/whisper` ở lần dùng đầu.

## Đo trên PhoST (giọng người thật, TED)

```
cd ..\..\pipeline_a && python tools/fetch_phost.py --split test --talks 0     # cắt clip (một lần)
cd ..\backend\pipeline_c && python tools/eval_phost.py [--whisper base.en] [--split dev]
```
Âm thanh mỗi bài được đưa vào như một video. Câu máy tạo ra được gán vào câu mẫu trùng thời gian nhiều nhất, rồi chấm từng
cặp. BLEU cấp bài ghép cả bài, nên không phụ thuộc cách tách câu. "Trần" là dịch thẳng câu chép lời mẫu bằng cùng model.
Bản dịch đã gióng theo câu mẫu nằm ở `logs/phost-*/` (`src.en`, `ref.vi`, `hyp.vi`, `gold.vi`), dùng để chấm COMET.

PhoST test, 28 bài × tối đa 3 phút (81,7 phút, 663 câu), Whisper `small.en` + Marian, CPU:

| chỉ số | giá trị |
|---|---|
| WER (%) | **4,44** |
| BLEU / chrF++ (gióng theo câu mẫu) | 27,22 / 46,28 |
| BLEU cấp bài | **30,87** |
| trần (dịch từ chép lời mẫu) BLEU / chrF++ | 30,79 / 49,29 |
| câu mẫu không nhận được câu máy nào (%) | 5,58 |
| lệch đầu câu p50 / p90 (ms) | 80 / 680 |
| lệch cuối câu p50 / p90 (ms) | 170 / 370 |
| RTF (thời gian xử lý / độ dài âm thanh) | 0,179 |

- Nhận dạng gần như không làm mất điểm dịch: BLEU cấp bài (30,87) bằng trần (30,79). Khâu yếu là **model dịch**.
- BLEU gióng theo câu thấp hơn BLEU cấp bài khoảng 3,6 điểm, vì app tách câu khác bản mẫu: một câu máy vắt qua hai câu
  mẫu thì chỉ được gán cho một câu. Số này dùng để so các cấu hình với nhau; còn so với các bài báo thì dùng BLEU cấp bài
  hoặc gióng lại bằng mwerSegmenter.
- WER cao nhất ở bài 39095 (31%) và 266 (16%); 26 bài còn lại dưới 9%.
- Cùng bài 1188: Pipeline C có WER 3,9%, Pipeline A (realtime) 20,5%. Whisper nghe cả bài nên có nhiều ngữ cảnh hơn
  nhiều so với nghe từng câu ngắn.
