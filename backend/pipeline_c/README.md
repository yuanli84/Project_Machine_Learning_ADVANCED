# Pipeline C: dịch video tải lên (EN→VI)

```
video/âm thanh → faster-whisper (word timestamps, VAD lọc im lặng, beam 5)
   → SentenceBuilder: gom từ thành câu theo dấu câu / khoảng lặng / độ dài
   → Marian hoặc NLLB (CTranslate2 INT8, beam 4) → thuật ngữ → sự kiện c_cue / c_vi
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
python tools/convert_mt.py --kind marian
python main.py video.mp4 --whisper small.en --mt marian --srt both
python -m pytest tests
```

Lưu ý: `av` phải `<17` (bản mới hơn chưa tương thích faster-whisper). Model Whisper tự tải về `models/whisper` ở lần dùng đầu.
