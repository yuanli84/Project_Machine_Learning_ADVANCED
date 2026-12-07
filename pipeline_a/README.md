# Pipeline A — Dịch âm thanh trực tiếp (EN→VI, chạy local)

```
âm thanh (WASAPI loopback / file wav)
  ├─→ Zipformer streaming (luồng liên tục: partial + thời gian từng từ)
  └─→ Silero VAD (chỉ để biết người nói vừa dừng)
        → đặt dấu câu + chữ hoa (sherpa-onnx online punct)
        → Segmenter: tách câu ngay cả khi người nói không dừng
            ├─ câu đang mở → wait-k → Marian (ép giữ phần đã khoá) → Stabilizer → "draft"
            └─ câu vừa chốt ─┬→ Marian ngay trên bản Zipformer → "final" provisional (~0,2 s)
                             └→ Whisper nghe lại đoạn âm thanh của câu → sửa thuật ngữ → Marian beam 4
                                → "final" (~2 s), thay bản provisional
```

## Đã làm

| Khâu | File | Ghi chú |
|---|---|---|
| Thu âm WASAPI loopback, file wav giả lập realtime | `engine/audio.py` | loopback cần Windows |
| Silero VAD v5 | `engine/vad.py` | chỉ báo "vừa dừng", không cắt luồng ASR |
| ASR streaming Zipformer | `engine/asr.py` | luồng liên tục, mồi 1 s im lặng khi tạo luồng mới |
| Đặt dấu câu + chữ hoa | `engine/punct.py` | model ~7 MB, ~10 ms/lần |
| Tách câu nhiều tín hiệu | `engine/segmenter.py` | dấu câu, khoảng lặng, câu quá dài (dấu phẩy, từ nối, cắt cứng) |
| Policy wait-k, Stabilizer (LocalAgreement-2) | `engine/policy.py`, `engine/stabilizer.py` | bản tạm ép giữ phần đã khoá (`target_prefix`) |
| Dịch CTranslate2 INT8 (Marian / NLLB) | `engine/translate.py` | Marian có token `>>vie<<` |
| Whisper chốt câu (lượt hai) | `engine/refine.py` | gióng hàng với Zipformer để lấy đúng từ của câu |
| Glossary | `engine/glossary.py` | giữ chỗ thuật ngữ khi dịch, sửa thuật ngữ nghe nhầm, gợi ý cho Whisper |
| Bộ đo | `tools/eval_stream.py` | WER, tách câu, độ nhấp nháy, độ trễ, BLEU/chrF |

## Các vấn đề cũ và cách đã sửa

1. **Không ngắt được câu khi người nói nói liên tục.** Trước đây chỉ ngắt khi VAD thấy im lặng, chữ
   Zipformer không có dấu chấm, nên câu dài tới 40 từ rồi bị cắt cứng. Giờ có model đặt dấu câu, và
   Segmenter chốt câu ở dấu kết câu khi đã nghe thêm 2 từ sau nó. Câu quá 24 từ thì cắt ở dấu phẩy,
   rồi trước từ nối ("and", "but", "so"...), cuối cùng mới cắt cứng.
2. **Mất mấy từ đầu mỗi câu** (lỗi tìm ra khi đo). Bản cũ tạo luồng ASR mới và reset VAD ở mỗi khoảng
   lặng. VAD vừa reset báo bắt đầu nói muộn, pre-roll chỉ còn 1–2 chunk, và Zipformer 20M còn bỏ ~1 s đầu
   mỗi luồng mới ("then you can start with" → "t with"). Giờ luồng ASR chạy liên tục, VAD chỉ là tín hiệu ngắt câu.
3. **Bản tạm nhảy.** Bản dịch tạm mới bị ép bắt đầu bằng phần chữ đậm đã khoá (CTranslate2 `target_prefix`),
   nên phần đã khoá không bao giờ bị rút lại. Bản chốt vẫn dịch lại cả câu.
4. **Sửa lỗi nghe nhầm.** Mỗi câu đã tách được Whisper nghe lại. Âm thanh đưa cho Whisper được đệm 0,4 s
   mỗi bên, rồi chỉ giữ các từ Whisper gióng hàng được với các từ Zipformer của câu đó (từ Zipformer bỏ
   sót vẫn được giữ). Thuật ngữ gần giống trong Glossary được sửa lại ("machine leaning" → "machine learning").
   Whisper chậm thì có bản provisional hiện trước. Máy yếu không kịp thì tự bỏ lượt hai cho câu cũ để đuổi kịp.

Đã thử rồi bỏ (ghi vào báo cáo): đưa câu trước hoặc cả Glossary vào `initial_prompt` của Whisper làm
Whisper bỏ từ và bịa chữ ("…in the real world" → "World."). Giờ chỉ đưa thuật ngữ thật sự gần giống
một cụm trong câu.

## Kết quả đo trên `samples/test_long.wav`

File thử là giọng đọc máy (Windows TTS, tốc độ +2), 33 s, 8 câu nói liền gần như không
nghỉ. Giọng máy dễ nhận dạng hơn giọng người thật nhiều, nên số dưới đây chỉ để so các cấu hình với nhau,
**không** phải kết quả để báo cáo. Kết quả thật cần đo trên PhoST/FLEURS (xem cuối file).

`python tools/eval_stream.py --wav samples/test_long.wav --ref-en samples/test_long.en.txt --ablation`
(chạy thời gian thực, CPU, Zipformer 20M):

| chỉ số | chỉ VAD | + dấu câu | + Whisper small.en |
|---|---|---|---|
| WER câu chốt (%) | 6,47 | 6,47 | **0,0** |
| lỗi thay / xoá / chèn | 5/1/3 | 5/1/3 | 0/0/0 |
| số câu (lý do tách) | 8 (từ nối 5, cắt cứng 1, lặng 2) | 10 (dấu câu 5, phẩy 2, từ nối 1, lặng 2) | như bên trái |
| bản tạm p50 / p95 (ms) | 51 / 77 | 49 / 84 | 82 / 184 |
| bản chốt provisional p50 / p95 (ms) | – | – | 175 / 431 |
| bản chốt cuối p50 / p95 (ms) | 89 / 122 | 74 / 110 | 2003 / 3151 |
| Whisper mỗi câu p50 / p95 (ms) | – | – | 1833 / 2154 |

Ép giữ phần đã khoá (`--no-force-prefix` để tắt): ký tự đậm bị rút lại 14,5 → **0** trên 100 ký tự hiện ra;
bù lại bản chốt khác phần đậm cuối của bản tạm nhiều hơn (26 → 51 trên 100), vì sai sót khoá sớm
("anh" thay vì "bạn") chỉ được sửa khi câu chốt.

## Cài đặt và chạy

```
pip install -r requirements.txt
python tools/download_models.py            # VAD, ASR 20M, dấu câu, Whisper small.en (--asr big: thêm ASR lớn)
python tools/convert_mt.py --kind marian   # cần torch; thêm --kind nllb nếu muốn
python main.py --wav samples/test_long.wav --show-src     # thử bằng file
python main.py --loopback                                # Windows: dịch tiếng đang phát
python -m pytest tests
```
Máy yếu: `--whisper base.en` (hoặc chọn trong tab Cài đặt của app). `--whisper off` là baseline chỉ có Zipformer.

## Đo đạc

```
python tools/eval_stream.py --wav x.wav --ref-en x.en.txt [--ref-vi x.vi.txt]
python tools/eval_stream.py --wav x.wav --ref-en x.en.txt --ablation      # chỉ VAD | + dấu câu | + Whisper
python tools/eval_stream.py --wav x.wav --ref-en x.en.txt --sweep-k       # k = 2..6 (E4)
python tools/eval_stream.py --wav x.wav --asr big --label "ASR lớn"       # E1
```
Kết quả JSON (kèm từng câu: Zipformer / Whisper / bản dịch) ghi ở `logs/eval-*.json`.
Chạy thời gian thực (mặc định) thì số độ trễ mới có nghĩa; `--fast` chỉ để xem nhanh chất lượng.

## Chưa làm / bước tiếp theo

- **Đo trên dữ liệu thật:** chưa có số trên giọng người. Bước tiếp: ghép vài bài PhoST/FLEURS thành wav
  + file chép lời, chạy `--ablation` và `--sweep-k`, và thêm Average Lagging (cần thời gian từng câu của PhoST).
- Zipformer lớn (E1): code tự dùng nếu đã tải (`--asr big`), chưa đo.
- RNNoise, Context Manager (ngữ cảnh câu trước cho model dịch), finetune (E6): chưa làm.
- Hotwords cho chính Zipformer cần `bpe.model` (model 20M không có) và `modified_beam_search`.
