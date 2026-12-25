# Báo cáo tổng hợp: ứng dụng dịch Anh → Việt chạy local và các đợt thử nghiệm dẫn tới phiên bản hiện tại

Báo cáo này tóm tắt ứng dụng làm gì, rồi kể lại theo thứ tự thời gian từng đợt thử nghiệm: làm gì, vì sao, kết quả, giữ hay bỏ.
Số liệu chi tiết từng thí nghiệm (bảng đầy đủ, đường dẫn log) nằm ở `BAO_CAO_THUC_NGHIEM.md`; số mục trong ngoặc, ví dụ (mục 2.4),
trỏ tới file đó.

---

## 1. Ứng dụng là gì

Ứng dụng desktop dịch tiếng Anh sang tiếng Việt, **chạy hoàn toàn trên máy cá nhân** (không gửi dữ liệu lên mạng), dùng CPU.
Người dùng bật thường trực, nên yêu cầu quan trọng nhất là **nhẹ**: ít RAM, ít CPU, khởi động nhanh.

Ba đầu vào, gọi là ba pipeline, dùng chung một lõi dịch:

| Pipeline | Dịch cái gì | Hiển thị ở đâu |
|---|---|---|
| **A** | Âm thanh đang phát trên máy (video, cuộc gọi, livestream), dịch trực tiếp | Cửa sổ phụ đề trong suốt (overlay) nổi trên màn hình |
| **B** | Chữ trong ảnh, màn hình, phụ đề cứng, camera (OCR) | Tab "Dịch hình ảnh"; chữ đọc từ màn hình hiện cả trên overlay |
| **C** | Video tải lên, dịch cả video | Trình xem kiểu karaoke: video + danh sách câu, xuất file .srt |

**Kiến trúc:**

```
frontend/ (Electron + React)  ── REST + SignalR ──►  backend/TranslatorApi (ASP.NET Core, SQLite)
                                                        │ mỗi dòng một JSON qua stdin/stdout
                                       ┌────────────────┼─────────────────┐
                                       ▼                ▼                 ▼
                              pipeline_a/          pipeline_b/      backend/pipeline_c/
                              engine_server.py     (OCR)            engine_server.py
```

**Các model đang dùng:**

| Khâu | Model | Dung lượng |
|---|---|---|
| Lõi dịch (A, B, C) | **Marian opus-mt-en-vi finetune E7**, CTranslate2 INT8, token `>>vie<<` | 75 MB |
| A: phát hiện giọng nói | Silero VAD | 2 MB |
| A: nhận dạng giọng nói realtime | **Zipformer streaming lớn** (sherpa-onnx, `2023-06-26`), INT8 | 68 MB |
| A: đặt dấu câu | sherpa-onnx online punct (CNN-BiLSTM), INT8 | 7 MB |
| A, C: nhận dạng lại để sửa lỗi | **Whisper small.en** (faster-whisper, INT8) | 464 MB |
| B: OCR | PP-OCRv4 det + **en_PP-OCRv5 rec** (RapidOCR) | ~15 MB |

**Cách A chạy:** âm thanh → VAD → Zipformer ra chữ liên tục → đặt dấu câu, tách câu → **bản tạm**: dịch ngay phần đã nghe
(wait-k, Marian beam 1, Stabilizer khoá phần đã ổn định) → hết câu thì **bản chốt**: Whisper nghe lại đúng đoạn âm thanh của câu,
Marian dịch lại beam 4.

---

## 2. Quy tắc thử nghiệm (áp dụng cho mọi đợt)

1. **Chỉnh trên tập dev, báo cáo trên tập test.** Tập test chỉ chạy cho cấu hình ban đầu và cấu hình cuối.
2. **Mỗi lần chỉ đổi một yếu tố**, để biết chính xác thay đổi nào gây ra kết quả.
3. **Chỉ số chính cho dịch là COMET** (sát với đánh giá của người hơn); BLEU và chrF++ ghi kèm. Nhận dạng giọng nói/chữ đo bằng WER.
4. Ngưỡng giữ một thay đổi được đặt **trước** khi chạy.
5. Đo ở **đúng điều kiện triển khai** (INT8, CPU, cách tiền xử lý như app).

**Dữ liệu:** IWSLT'15 En–Vi (văn nói TED; dev tst2012, test tst2013), PhoMT (văn viết), PhoST (giọng TED thật: dev 31 bài, test 28
bài, mỗi bài cắt ≤ 3 phút), bộ ảnh phụ đề cứng tự sinh cho B. Đã xoá 4.353 cặp train trùng với dev/test.

---

## 3. Các đợt thử nghiệm

### Đợt 1 (07–08/12): dựng hệ thống ban đầu và đo mốc

**Làm gì:** hợp nhất hai thư mục cũ (A và C) thành một repo, làm thêm B, rồi đo cả ba trên dữ liệu thật để biết khâu nào yếu.

| Pipeline | Cấu hình ban đầu | Kết quả mốc |
|---|---|---|
| A | Zipformer 20M + VAD → Marian gốc; thêm dấu câu và Whisper chốt câu | Trên giọng đọc máy (TTS): Whisper đưa WER câu chốt 6,47% → 0% (mục 5.1) |
| B | OCR với model rec mặc định `ch_PP-OCRv4` | WER 31,5%: model train cho tiếng Trung **bỏ dấu cách giữa các từ tiếng Anh** ("thekey") |
| C | Whisper small.en + Marian gốc, PhoST test | WER 4,44%, BLEU 27,22; BLEU cấp bài 30,87 ≈ trần 30,79 (mục 3.1) |

**Kết luận dẫn sang đợt sau:**
- B: đổi sang model rec tiếng Anh **en_PP-OCRv5**: WER 31,5% → 1,8% (mục 4.1). **Giữ.**
- C: lỗi nhận dạng gần như không làm mất điểm dịch (BLEU bài bằng trần), **khâu yếu nhất là model dịch**. Lõi dịch dùng chung cho cả
  ba pipeline, nên cải thiện nó một lần thì cả A, B, C cùng tốt lên → đợt 2.

### Đợt 2 (08–09/12): finetune lõi dịch Marian

**Thiết lập:** Hugging Face Seq2SeqTrainer, từ `Helsinki-NLP/opus-mt-en-vi`, lr 5e-5, 10.000 bước (~23 phút trên RTX 4060),
dữ liệu IWSLT + 500.000 cặp PhoMT. Kết quả trên IWSLT dev (COMET), chi tiết ở mục 2.1:

| Lần | Thay đổi | Kết quả | Quyết định |
|---|---|---|---|
| E0 | Marian gốc, không train | 79,66 | mốc |
| E1 | finetune | 83,92 (+4,26) | |
| E2 | bỏ câu train trùng dev/test | 83,82 | **giữ** (bắt buộc để số trung thực) |
| E3 | lọc cặp có tỉ lệ độ dài bất thường | 83,71 | **bỏ**: lọc nhầm câu dịch thoáng nhưng đúng |
| E4a | lặp dữ liệu văn nói IWSLT 3 lần | 83,99 | giữ |
| E5 | lr 1e-4 | 83,69 | **bỏ**: model quên bớt kiến thức gốc |
| E6 | thêm nhiễu kiểu ASR (viết thường, bỏ dấu câu) cho 30% câu | câu không dấu câu: BLEU 25,80 → **29,33** | **giữ**: app luôn dịch chữ từ ASR/OCR |

**Phát hiện quan trọng nhất của đợt (mục 2.1b, 2.4):** Marian gốc cần token đích `>>vie<<` ở đầu câu. Thêm token, không cần
train, đã tăng 3,5 BLEU. So với mốc **đúng** (Marian gốc có token), phần lớn mức "+4,3 COMET" của finetune thực chất chỉ là do mốc
thiếu token. Vì vậy train lại **E7 = E6 nhưng có token trong câu nguồn** (train giống hệt lúc dùng):

| Test | Marian gốc + token | **E7** | Thay đổi |
|---|---|---|---|
| IWSLT tst2013 BLEU / COMET | 36,79 / 86,18 | **37,49 / 86,60** | +0,70 / +0,42 |
| PhoMT test BLEU / COMET | 33,68 / 83,69 | **36,22 / 84,18** | +2,54 / +0,49 |
| Câu không dấu câu (dev nhiễu) BLEU | 11,48 | **29,33** | ×2,6 |

Cũng finetune **NLLB-200-distilled-600M** (N1) để so: COMET cao hơn E7 một chút (+0,18 IWSLT, +0,95 PhoMT) nhưng nặng gấp 8 lần.
→ **E7 được chọn làm lõi dịch.** Quyết định về NLLB ở đợt 6.

### Đợt 3 (09/12): tối ưu từng pipeline trên tập dev

**Pipeline C** (PhoST dev 15 bài, mục 3.2):

| Thử | Kết quả so với mốc | Quyết định |
|---|---|---|
| C1: Whisper dùng câu trước làm ngữ cảnh | WER 3,63 → 3,50%, lệch đầu câu p90 938 → 645 ms | **giữ** |
| C2: Whisper medium.en | không tốt hơn, chậm 2–3 lần | bỏ |
| C3 / C4: câu tối đa 20 / 40 từ | BLEU −0,56 / không rõ ràng | bỏ |
| C6: thêm token `>>vie<<` cho Marian | **BLEU +3,60**, chrF++ +4,27 | **giữ** |

Chạy lại C6 lần hai cho kết quả giống hệt đến chữ số thứ hai, nên các chênh lệch nhỏ ở C là thật, không phải dao động.

**Pipeline B** (ảnh khó dev_hard 150 ảnh, mục 4.3, 4.4):

| Thử | Kết quả | Quyết định |
|---|---|---|
| Cạnh ảnh 736/1280/1600, min_score, box_thresh | không đổi gì | **phát hiện tham số vô hiệu**: thư viện tự chọn cỡ ảnh và bỏ qua giá trị đặt vào; đã xoá khỏi config |
| unclip 2,0 | bộ dễ: tốt hơn; **bộ khó: −1,69 BLEU** | bỏ (kết luận trên bộ dễ bị đảo ngược trên bộ khó) |
| phóng ảnh ×2 luôn luôn | BLEU +0,58, chậm gấp đôi | bỏ |
| **B13: phóng ảnh tự động** (chỉ khi chữ cao < 22 px) | BLEU +0,82, chậm thêm 81 ms ở trung vị | **giữ** |

Hai lỗi dữ liệu được tìm và sửa trong đợt này: bộ dev ban đầu quá dễ (mọi tham số cho cùng kết quả) → tạo bộ khó; một số ảnh
nền có sẵn phụ đề thật không có trong đáp án → dùng OCR lọc bỏ khung nền có chữ, tạo lại toàn bộ dữ liệu (bộ v2).

**Pipeline A** (PhoST dev 10 bài, mục 5.2–5.4):

| Thử | Kết quả | Quyết định |
|---|---|---|
| A1: tắt Whisper | WER chốt 5,2% → 17,0%, BLEU −4,25 | Whisper là thành phần quan trọng nhất, **bắt buộc** |
| A3: Whisper base.en | WER +0,7, nhanh gấp 2 | lựa chọn cho máy yếu |
| A4: đệm 0,8 s mỗi bên cho Whisper | lỗi chèn từ tăng, BLEU −0,45 | bỏ |
| A5: bản chốt dịch bằng NLLB | luồng chốt không theo kịp, trễ tới 56 s | **không dùng được realtime** |
| **Zipformer lớn + Whisper beam 3** | BLEU +0,49, chrF++ +0,58, WER Zipformer −1,8 | **giữ** |

Ba lỗi trong **cách đo** của A được tìm ra vì số liệu "trông không hợp lý":
1. Chế độ chạy nhanh (`--fast`) làm hàng đợi Whisper dài ra, cơ chế đuổi kịp bỏ qua 26/33 câu → Whisper có vẻ như vô dụng. Sửa
   bộ đo, WER đo lại 17,3% → 6,25%.
2. Loạt A0–A9 ghi nhãn "Zipformer 20M" nhưng thật ra chạy bản lớn (chế độ `--asr auto` tự chọn bản lớn khi đã tải). Kết luận
   "bản lớn tệ hơn" là sai: A0 và A2 là cùng một cấu hình.
3. Dao động giữa hai lần chạy giống hệt nhau (~1,5 điểm WER) do CPU đang chạy song song việc khác. Chạy lại mỗi cấu hình 2 lần
   lúc máy rảnh: hai lần lệch ≤ 0,03 BLEU.

### Đợt 4 (09/12): chấm tập test trước và sau tối ưu

Chạy một lần cho cấu hình ban đầu và cấu hình cuối (mục 6, mục 8.4; số dưới đây là bản Marian E7 đang dùng trong app):

| Pipeline | Chỉ số | Trước | Sau | Thay đổi |
|---|---|---|---|---|
| A (PhoST test, 28 bài) | WER chốt / BLEU | 5,42% / 31,87 | **5,15% / 32,55** | −0,27 / +0,68 |
| A, chạy thời gian thực (5 bài) | BLEU / bản chốt p95 | 34,49 / 2,7 s | **35,73** / 6,0 s | +1,24 BLEU, nhưng câu chậm nhất trễ hơn |
| B, ảnh khó | OCR WER / BLEU | 13,15% / 29,82 | **10,72% / 32,26** | −2,4 / +2,44 |
| B, ảnh thường | BLEU / COMET | 34,20 / 85,29 | **36,09 / 85,79** | +1,89 / +0,50 |
| C (PhoST test, 28 bài) | BLEU / COMET | 27,22 / 77,80 | **30,80 / 82,09** | +3,58 / **+4,29** |

**Nhận xét:** phần lợi +0,49 BLEU của cấu hình A thấy trên dev **không lặp lại trên test**; lợi ích chắc chắn của Zipformer lớn là bản tạm
và chữ tiếng Anh đúng hơn (WER bản tạm 17,06% → 15,35%). Đây đúng là lý do phải tách dev và test.

### Đợt 5 (09/12): vòng tối ưu thứ hai, mỗi câu hỏi nảy ra từ kết quả đợt trước

| Câu hỏi | Thí nghiệm | Kết quả | Quyết định |
|---|---|---|---|
| Beam bao nhiêu là đủ? (mục 7.1) | beam 1, 2, 4, 6, 8 | bão hoà ở beam 4; beam 1 nhanh gấp 3, mất 0,6 BLEU | giữ beam 1 (bản tạm), beam 4 (bản chốt) |
| Marian sai kiểu gì? (mục 7.2) | phân loại lỗi tự động 1.553 câu | finetune giảm bỏ ý 1,5% → 0,6%; lỗi lớn nhất còn lại: "dịch" cả tên riêng (3,0% câu) | → câu hỏi kế tiếp |
| Tự giữ nguyên tên riêng có giúp? (mục 7.3, 7.5) | giữ chỗ tên riêng khi dịch | văn bản IWSLT: lỗi tên −58%; **giọng thật PhoST: BLEU −0,36** (giữ nhầm "King Babur", "Hindu") | **tắt mặc định** |
| Điểm dev lúc train có đúng? (mục 7.3b) | đọc mã thư viện | `group_by_length` xáo thứ tự tập dev khi chấm, điểm dev trong lúc train sai ở mọi lần | sửa bằng chấm theo thứ tự gốc; số trong báo cáo vẫn đúng vì luôn chấm lại riêng |
| Train lâu hơn có tốt hơn? (mục 7.4) | E8: 20.000 bước; N2: NLLB thêm 2.000 bước | E8 dev +0,17 COMET nhưng **test văn nói không hơn**; N2 dưới ngưỡng | giữ E7: đã gần bão hoà |
| Dịch kèm câu trước có giúp? (mục 7.6) | E9: train có ngữ cảnh "câu trước \|\|\| câu này" | −0,02 COMET (trong mức dao động) | không đưa vào app; cần bộ đo nhất quán xưng hô riêng |

### Đợt 6 (10/12): quyết định chỉ dùng Marian, và đo bản dịch tạm của A

**Chỉ dùng Marian cho cả ba pipeline** (mục 8). NLLB-600M tốt hơn chút ít về COMET nhưng:

| | Marian E7 | NLLB-600M | NLLB / Marian |
|---|---|---|---|
| Dung lượng INT8 | 75 MB | 636 MB | ×8,5 |
| Dịch 1.553 câu (CPU, beam 4) | 81 s | 328 s | ×4 |
| A: bản chốt realtime | theo kịp | không theo kịp | |

Với app nhỏ bật thường trực, đổi 0,2–1,0 điểm COMET lấy nhẹ hơn 8 lần là đáng. Cũng đã xoá Whisper medium.en và large-v3 khỏi app
(C2: không tốt hơn small.en), tiết kiệm 4,4 GB ổ đĩa.

**Chạy Whisper sớm** (bắt đầu nhận dạng khi thấy dấu kết câu, trước khi câu được chốt; 3 bài PhoST dev, thời gian thực):
bản chốt p50 1.778 → 1.731 ms (chỉ −3%), p95 2.844 → 3.620 ms (tệ hơn), WER 6,43% → 6,73%. Whisper mất ~1,7 s mỗi câu, lâu hơn
nhiều so với ~1 s tiết kiệm được, lại tranh CPU với Zipformer. → **Tắt mặc định.**

**Chất lượng bản dịch tạm** (bản hiện trên màn hình trước khi câu được chốt; 3 bài PhoST dev, thời gian thực, 112 câu):

| So sánh | chrF++ | BLEU |
|---|---|---|
| bản tạm cuối của câu với bản chốt (Whisper) | 58,8 | 43,1 |
| bản tạm cuối với bản dịch cả câu từ cùng chữ Zipformer | 69,9 | 58,9 |
| bản dịch cả câu từ chữ Zipformer với bản chốt (phần chênh do nghe sai) | 71,5 | 59,1 |

- Hai nguồn mất chất lượng có cỡ ngang nhau: dịch khi câu còn dở dang, và Zipformer nghe sai.
- Phần chữ đã khoá (chữ đậm) có độ chính xác chrF 78,1 so với bản dịch cả câu từ cùng chữ Zipformer (62,7 so với bản chốt), và
  **không bị rút lại lần nào**.
- Bản tạm đầu tiên hiện sau 4 từ; 94,6% câu có bản tạm; bản tạm hiện sau 72 ms (trung vị).
- **Nghe thêm gần như không làm bản tạm tốt hơn:** độ chính xác chỉ tăng từ 56,4 (đã nghe 0–25% câu) lên 60,2 (75–100%). Vì vậy tăng
  số từ chờ trước khi dịch sẽ chỉ làm bản tạm ra chậm hơn mà không đúng hơn.

Hạn chế: mới 3 bài, "đáp án" là bản dịch của chính hệ thống, không phải bản dịch gốc.

### Đợt 7 (25–26/12): trải nghiệm hiển thị và kiểm tra lựa chọn model nhận dạng

**Hiển thị phụ đề trên overlay.** Trước đây overlay chỉ hiện câu đang dịch và một câu trước đó. Đổi sang kiểu phụ đề nhiều dòng:
- App đo kích thước khung overlay mỗi khi người dùng kéo đổi cỡ. Số dòng tối đa = chiều cao khung ÷ (cỡ chữ × 1,35), làm tròn xuống.
  Khung được cắt vừa đúng số dòng, nên không có dòng nào bị cắt nửa.
- Câu đầu tiên hiện ở dòng 1, câu mới nối xuống dưới; đầy khung thì câu cũ trôi lên từng dòng một. Câu cũ hiện mờ hơn câu đang dịch.
- Cửa sổ vẫn trong suốt, nền tối chỉ bọc phần có chữ.
- Khi mở khoá overlay để chỉnh, góc trên hiện thông số: kích thước khung, cỡ chữ, số dòng, số câu đang hiện.

**Zipformer lớn: bản INT8 (68 MB) hay bản gốc fp32 (252 MB)?** Cùng một model; fp32 là bản gốc chưa nén. Đo riêng khâu Zipformer,
cấu hình như app (greedy, 2 luồng CPU, mỗi lần 160 ms âm thanh). Script: `pipeline_a/tools/compare_asr_precision.py`.

| Dữ liệu | Bản | WER | RTF | Xử lý 160 ms âm thanh (p50 / p95) | RAM |
|---|---|---|---|---|---|
| PhoST dev, 31 bài, 91 phút | INT8 | **15,41%** | **0,063** | **12,6 / 24,5 ms** | **135 MB** |
| | fp32 | 15,42% | 0,103 | 19,5 / 45,4 ms | 288 MB |
| Bài TEDx giọng Việt nói tiếng Anh, 18 phút | INT8 | 26,05% | **0,058** | **7,8 / 20,6 ms** | **135 MB** |
| | fp32 | **25,88%** | 0,087 | 11,8 / 30,1 ms | 290 MB |

(RTF = thời gian xử lý / độ dài âm thanh. Đáp án của bài TEDx là phụ đề tiếng Anh của video.)

**Kết luận:** độ chính xác coi như bằng nhau (chênh 0,01–0,17 điểm WER; hai bản chỉ ra chữ khác nhau 0,9–2,2% số từ). Bản fp32 chậm hơn
khoảng 1,5 lần và tốn gấp đôi RAM. → **Chỉ giữ INT8**: đã xoá file fp32 (tiết kiệm 252 MB) và bỏ ô chọn khỏi Cài đặt.
WER trên bài TEDx cao hơn hẳn PhoST (26% so với 15%): Zipformer nghe giọng Anh của người Việt kém hơn giọng TED gốc. Đây là lỗi
chung của cả hai bản; trong app, lượt Whisper sửa phần lớn lỗi này.

Hạn chế: lần đo này bị một lần chạy trùng chồng lên ở đoạn cuối, nên số tốc độ của fp32 có thể bị đội lên một chút. Lần chạy thử
1 bài không bị chồng cho kết quả cùng chiều (fp32 chậm hơn). Số WER không bị ảnh hưởng.

**Thay Zipformer bằng kiến trúc khác?** Khảo sát kho model của sherpa-onnx (thư viện đang dùng): bản nhận dạng tiếng Anh realtime chỉ
có các model transducer (Zipformer và **LSTM transducer** `sherpa-onnx-lstm-en-2023-02-17`); các model CTC realtime chỉ có bản tiếng Trung
và tiếng Nga. LSTM transducer dùng được ngay với code hiện tại (cùng bộ file encoder/decoder/joiner). Đã chuẩn bị script so sánh nhưng
**chưa chạy**.

### Đợt 8 (26/12): tự dựng bộ dữ liệu TED theo giọng (accent)

**Vì sao làm.** Khi dùng thử, app dịch tốt video giọng chuẩn, rõ ràng, nhưng kém với giọng không chuẩn và nói nhanh. Đây mới là
cảm nhận; muốn cải thiện có chủ đích thì phải đo được nó. Các bộ đang dùng không đo được điều này: PhoST là giọng TED, phần lớn
là người nói bản xứ, và không ghi người nói thuộc giọng nào. Cần một bộ dữ liệu **chia theo giọng**, có âm thanh, lời tiếng Anh
và bản dịch tiếng Việt do người làm, để vừa làm tập đánh giá theo giọng, vừa làm dữ liệu train cho các hướng cải tiến (đợt 9 trở đi).

**Vì sao chọn TED.** Không đủ người để tự ghi âm. TED có phụ đề tiếng Anh do người gõ và bản dịch tiếng Việt do tình nguyện viên
dịch theo từng dòng phụ đề, nên câu tiếng Anh và câu tiếng Việt khớp nhau theo thời gian. IWSLT và PhoST cũng được làm từ nguồn này,
nên số đo trên bộ mới so được với số cũ.

**Các bước và lý do của từng bước** (script `training/ted_accent/build_dataset.py`):

| Bước | Làm gì | Vì sao |
|---|---|---|
| 1. Chọn bài | Chỉ nhận video kênh TED hoặc TEDx Talks, âm thanh tiếng Anh, dài 3–30 phút, có phụ đề EN **và** VI do người làm | Phụ đề tự động là đầu ra của một model khác, không dùng làm đáp án được. Loại TED-Ed vì là hoạt hình do người Mỹ đọc. Loại video không phải tiếng Anh vì TEDx địa phương hay nói tiếng bản xứ, khi đó phụ đề EN chỉ là bản dịch |
| 2. Tải | Âm thanh 16 kHz mono (đúng dạng app nghe) + hai file phụ đề | |
| 3. Ghép câu | Nối các dòng phụ đề EN tới khi gặp dấu kết câu (tối đa 40 từ); bản VI là các dòng VI có điểm giữa nằm trong khoảng thời gian của câu | Phụ đề chia theo dòng hiển thị, không theo câu; model dịch cần câu hoàn chỉnh |
| 4. Kiểm tra trùng | So từng câu (≥ 6 từ) với IWSLT train, IWSLT tst2012/2013 và PhoST dev/test; bài có > 20% câu trùng thì đánh dấu | Bài nằm trong tập đánh giá cũ mà đưa vào train sẽ làm số test cũ sai (lỗi rò rỉ đã gặp ở E1). Bài Marian E7 đã học thì không dùng làm test cho Marian được |
| 5. Cân bằng | Mỗi giọng một danh sách từ khoá (bài TED chính, sự kiện TEDx ở nước đó), thu thập tới khi đủ **60 phút lời nói** | Nếu một giọng có nhiều dữ liệu hơn hẳn, model train trên bộ này sẽ thiên về giọng đó, và WER giữa các giọng không so sánh công bằng được |

**Diễn biến:**
- Lượt đầu chọn tay 19 bài, 1–2 bài mỗi giọng. Được 18 bài: một bài TEDx giọng Việt chỉ có phụ đề tiếng Anh do người làm, không có tiếng Việt.
- 4 bài bị YouTube chặn tải (lỗi 403). Cho yt-dlp dùng Node.js để chạy JavaScript của YouTube, kèm tải lại tối đa 3 lần, thì tải được.
- Lượt lấp đầy: 10/13 giọng đạt 60 phút ngay. Ý, Nhật, Hàn thiếu vì hết kết quả tìm kiếm, nên thêm từ khoá (TEDx ở các thành phố
  khác) và chạy bổ sung.

**Kết quả:** 74 bài, 8.877 câu, **14,4 giờ** lời nói (1,8 GB), ở `dataset/ted_accent/`.

| Giọng | Bài | Câu | Phút lời nói | Từ/giây (TB) | Marian đã học | Trùng tập test cũ | Sạch hoàn toàn |
|---|---|---|---|---|---|---|---|
| Mỹ | 6 | 792 | 69,3 | 2,82 | 2 | 0 | 4 |
| Anh | 6 | 758 | 61,7 | 2,89 | 2 | 0 | 4 |
| Úc | 5 | 670 | 63,6 | 2,69 | 0 | 0 | 5 |
| Ấn Độ | 5 | 693 | 66,6 | 2,49 | 2 | 0 | 3 |
| Trung Quốc | 4 | 506 | 60,5 | 2,13 | 2 | 0 | 2 |
| **Việt Nam** | 6 | 850 | 69,1 | 2,49 | 0 | 0 | 6 |
| Nhật | 7 | 612 | 66,4 | 2,03 | 0 | 0 | 7 |
| Hàn | 8 | 647 | 68,7 | 2,27 | 2 | 1 | 5 |
| Châu Phi | 6 | 634 | 69,0 | 2,63 | 3 | 1 | 2 |
| Ý | 6 | 625 | 57,9 | 2,51 | 0 | 1 | 5 |
| Pháp | 5 | 817 | 72,9 | 2,99 | 0 | 0 | 5 |
| Mỹ Latin | 5 | 638 | 75,3 | 2,67 | 3 | 0 | 2 |
| Trung Đông | 5 | 635 | 61,6 | 2,90 | 1 | 0 | 4 |

**Nhận xét:**
- Các bài TED nổi tiếng gần như đều đã nằm trong IWSLT train (17/74 bài), tức Marian đã học bản dịch của chúng. Nếu không kiểm tra
  trùng, đánh giá Marian trên các bài này sẽ cao hơn thực tế.
- 3 bài (Hàn, châu Phi, Ý) trùng IWSLT tst2013 (49–57% câu). Chúng không bao giờ được đưa vào dữ liệu train.
- Tốc độ nói trung bình theo giọng chênh nhau khá rõ: chậm nhất Nhật (2,03 từ/giây), nhanh nhất Pháp (2,99), nên bộ này đo được cả
  ảnh hưởng của tốc độ nói.

**Hạn chế (phải xử lý trước khi dùng):**
1. **Nhãn giọng chưa được xác minh.** Nhãn suy ra từ từ khoá tìm kiếm hoặc nơi tổ chức sự kiện; một sự kiện TEDx ở Tokyo vẫn có thể
   có người nói không phải người Nhật. Cách xử lý: nghe và xác nhận từng bài trong `training/ted_accent/review_accents.csv`.

   **Thử tự động hoá việc xác nhận (không thành công, ghi lại vì có giá trị).**
   - *Vì sao thử:* 74 bài, nếu một model nhận dạng giọng làm được thì đỡ công nghe tay.
   - *Cách làm:* model CommonAccent ECAPA (SpeechBrain, train trên Common Voice, 16 giọng tiếng Anh, script `auto_accent.py`).
     Model này chỉ biết các giọng bản xứ, Ấn Độ, châu Phi và vài vùng châu Á nói tiếng Anh; không biết giọng Việt, Trung, Nhật,
     Hàn, Ý, Pháp, Mỹ Latin, Trung Đông. Mỗi bài cho nghe 3 đoạn 10 s (ở 1/3, 1/2, 2/3 bài) rồi cộng xác suất.
   - *Kết quả:* xác suất cao nhất chỉ 0,10–0,28, trong khi đoán bừa đều cho 16 giọng đã là 0,06, nghĩa là model gần như không phân
     biệt được. Mức khớp với nhãn: Mỹ 6/6, Ấn Độ 4/5, Anh 3/6, Úc 0/5, châu Phi 0/6. Model nghiêng về "us"/"england" với hầu hết
     các bài. Quan trọng nhất, nó sai cả ở những bài **biết chắc nhãn đúng** (Chimamanda Adichie, người Nigeria; William Kamkwamba,
     người Malawi đều bị đoán là giọng Anh).
   - *Lý do có thể:* model học trên giọng đọc qua micro máy tính (Common Voice), còn TED là giọng diễn thuyết trên sân khấu, có tiếng
     vang và tiếng khán giả.
   - *Quyết định:* không dùng model này để lọc nhãn; xác suất của nó chỉ giữ làm cột tham khảo. Nhãn được xác nhận bằng người nghe, dùng
     các đoạn 10 s đã cắt sẵn (`make_review_clips.py`, trang `dataset/ted_accent/_review/review.html`).
2. **Phụ đề có thể rút gọn lời nói.** Phụ đề TED đôi khi lược bớt từ cho dễ đọc. Cách xử lý (bước kế tiếp): cho Whisper nghe từng câu,
   bỏ câu lệch quá nhiều so với phụ đề, và ghi rõ ngưỡng lọc vì cách lọc này giữ lại những câu Whisper vốn nghe tốt.
3. Giấy phép TED là CC BY-NC-ND: dùng cho đồ án (phi thương mại) được, nhưng không chia sẻ lại bộ dữ liệu đã cắt.

#### Cấu trúc dữ liệu: một bài TED được chia ra như thế nào

Bộ dữ liệu không giữ video, chỉ giữ âm thanh và lời. Mỗi bài là một thư mục `dataset/ted_accent/<mã video>/`:

| File | Nội dung | Vì sao giữ dạng này |
|---|---|---|
| `audio.wav` | toàn bộ âm thanh bài nói, 16 kHz, 1 kênh | Đúng dạng app nhận. Giữ nguyên cả bài, không cắt thành hàng nghìn file nhỏ, vì mỗi cách dùng cần cắt khác nhau (thêm đệm hai đầu, ghép câu liền nhau) |
| `en.vtt`, `vi.vtt` | phụ đề gốc tiếng Anh và tiếng Việt, kèm thời gian từng dòng | Giữ bản gốc để kiểm tra lại và làm lại bước ghép câu nếu đổi cách làm |
| `segments.jsonl` | mỗi dòng một **câu**: giây bắt đầu, giây kết thúc, câu EN, câu VI, tốc độ nói (từ/giây) | Đây là "đơn vị dữ liệu": cắt âm thanh từ `start` tới `end` là ra lời của đúng câu đó |

Từ cùng một bài, mỗi hướng cải tiến lấy phần mình cần:
- **Nhận dạng giọng nói** (Whisper, Zipformer): đoạn âm thanh `[start, end]` + câu EN.
- **Dịch** (Marian): câu EN + câu VI, không cần âm thanh.
- **Đánh giá theo giọng và tốc độ:** nhãn giọng của bài + tốc độ nói của từng câu.

**Cách chia train / dev / test (sẽ làm sau khi kiểm chứng xong):**
1. **Chia theo bài, không chia theo câu.** Mọi câu của một bài, tức của một người nói, nằm trọn trong một tập. Nếu chia theo câu, model
   được nghe chính giọng người đó lúc train rồi được chấm trên cùng giọng đó, nên điểm cao giả.
2. Dev và test chỉ lấy bài **không trùng** tập đánh giá cũ. Tập test cho Marian chỉ lấy bài Marian **chưa học**.
3. **Cân bằng:** mỗi giọng được cắt về cùng số phút, để model không thiên về giọng có nhiều dữ liệu, và để so sánh WER giữa các giọng
   là công bằng.

#### Quy trình kiểm chứng của người làm đề tài

Dữ liệu tự động gom từ YouTube **chưa thể tin ngay**: nhãn giọng chỉ được đoán theo từ khoá tìm kiếm, và phụ đề có thể không khớp lời
nói. Vì vậy có hai vòng kiểm chứng bằng tai người, cả hai đều có công cụ và cách chấm cố định để làm lại được:

| Vòng | Kiểm cái gì | Công cụ | Cách chấm |
|---|---|---|---|
| **1. Cấp bài** | người nói có đúng giọng đã gán không | `make_review_clips.py`: mỗi bài một đoạn 10 s ở khoảng 1/3 bài (đầu bài thường là nhạc, vỗ tay, người giới thiệu); trang `_review/review.html` | `xac_nhan_giong` = đúng / sai, kèm ghi chú giọng thật, trong `review_accents.xlsx` |
| **2. Cấp câu** | lời EN có đúng lời nói không; mốc thời gian có khớp không; bản VI có đúng câu không | `make_sentence_audit.py`: 10 câu ngẫu nhiên mỗi giọng (seed 42, 130 câu), cắt đúng theo mốc thời gian, đệm 0,3 s; trang `_review/audit.html` | `en_dung` = đúng / rút gọn / sai; `thoi_gian` = đúng / cắt đầu / cắt cuối / lệch; `vi_dung` = đúng / thiếu ý / sai / lệch câu, trong `audit_sentences.csv` |

Thử thay vòng 1 bằng model tự động (CommonAccent) thì không được: model sai cả ở bài biết chắc nhãn (chi tiết ở mục hạn chế bên trên).
Vì vậy việc nghe kiểm chứng là bắt buộc, không phải bước phụ.

**Kết quả vòng 1** (người làm đề tài nghe đủ 74 bài):

| Giọng đoán | Số bài | Đoán đúng | Sau xác nhận: số bài | Phút lời nói |
|---|---|---|---|---|
| Mỹ | 6 | 6 | **24** | **296,2** |
| Anh | 6 | 5 | 6 | 64,2 |
| Trung Quốc | 4 | 4 | 4 | 60,5 |
| Việt Nam | 6 | 5 | 5 | 58,6 |
| Ấn Độ | 5 | 4 | 4 | 57,8 |
| Hàn | 8 | 6 | 6 | 52,4 |
| Châu Phi | 6 | 4 | 4 | 46,7 |
| Nhật | 7 | 5 | 5 | 43,2 |
| Pháp | 5 | 2 | 2 | 35,3 |
| Ý | 6 | 2 | 2 | 30,0 |
| Mỹ Latin | 5 | 2 | 2 | 24,3 |
| Trung Đông | 5 | 1 | 1 | 11,7 |
| Úc | 5 | **0** | 0 | 0 |

**Đoán theo từ khoá chỉ đúng 46/74 bài (62%).** Cách xử lý các bài sai, quy tắc nằm trong `apply_review.py`:
- **19 bài chuyển nhãn**, vì ghi chú của người nghe nói rõ giọng thật: 18 bài thành giọng Mỹ, 1 bài thành giọng Anh. Giữ lại thay vì bỏ
  vì đó vẫn là dữ liệu tốt, chỉ sai nhãn.
- **9 bài bỏ:**
  - giọng pha, không rõ giọng: 3 bài;
  - nhiều người nói: 1 bài;
  - không có lời nói (video nhảy, biểu diễn): 2 bài;
  - giọng chỉ có một bài (Nga, Tây Ban Nha, Slovakia): 3 bài, vì một bài không chia được cả train lẫn test.

**Nhận xét:**
1. **Đoán sai không ngẫu nhiên: hầu hết bài đoán sai hoá ra là người Mỹ** (18/28). Tìm "TED talk Australian speaker" hay "TEDxDubai" vẫn ra
   nhiều người Mỹ, vì người Mỹ chiếm phần lớn TED. Nếu bỏ qua bước nghe, bộ "cân bằng theo giọng" thực chất vẫn thiên về giọng Mỹ, và mọi
   kết luận theo giọng rút ra từ nó sẽ sai. Đây là lý do bước kiểm chứng bằng tai người là bắt buộc.
2. **Nhóm giọng người học tiếng Anh ở châu Á được đoán đúng nhiều nhất** (Trung 4/4, Việt 5/6, Hàn 6/8, Ấn 4/5). Nhóm có tiếng Anh gần
   với giọng Mỹ (Úc, Trung Đông, Mỹ Latin, Ý, Pháp) bị đoán sai nhiều nhất.
3. **Sau xác nhận, bộ dữ liệu mất cân bằng:** giọng Mỹ 296 phút, giọng Úc 0 phút, giọng Trung Đông 12 phút.

**Bước tiếp theo, do kết quả vòng 1 quyết định:**
- Thu thập bổ sung cho các nhóm thiếu (Úc, Trung Đông, Mỹ Latin, Ý, Pháp, Nhật, châu Phi). Lấy dư khoảng 2 lần số cần, vì độ chính xác
  khi đoán chỉ khoảng 60%, rồi nghe xác nhận theo đúng quy trình vòng 1.
- Giọng Mỹ dư thì chỉ lấy đủ mức chung khi chia tập cân bằng; phần dư giữ làm dữ liệu train thêm cho giọng chuẩn.
- Làm vòng 2 (cấp câu) trên bộ đã xác nhận.

### Đợt 9 (26/12, đang làm): hướng A, dạy Marian dịch câu dở dang (E10)

**Vì sao làm.** Đợt 6 cho thấy bản tạm (hiện ngay) kém bản chốt (đến sau khoảng 2 s): chrF++ 58,8 so với bản chốt, và khoảng một nửa
phần kém là do **dịch khi câu còn dở dang**. Bản tạm của app dịch lại phần câu đã nghe mỗi khi có thêm 2 từ, nhưng Marian chỉ từng
được train trên câu hoàn chỉnh. Gặp nửa câu, model có thể tự "đoán" phần đuôi hoặc chọn cấu trúc câu sai, rồi phải sửa ở lần dịch
sau. Kỹ thuật **prefix augmentation** (Arivazhagan và cộng sự, 2020, "Re-translation versus streaming for simultaneous translation")
dạy model các cặp "đầu câu → đầu bản dịch" và được đề xuất đúng cho kiểu dịch lại liên tục như app.

**Cách tạo dữ liệu và lý do** (`training/scripts/make_prefix_data.py`):

| Lựa chọn | Giá trị | Vì sao |
|---|---|---|
| Dữ liệu gốc | đúng dữ liệu IWSLT của E7 (lặp 3 lần, đã có nhiễu kiểu ASR) + PhoMT giữ nguyên | **Chỉ đổi một yếu tố** so với E7 |
| Tỉ lệ câu bị thay bằng đầu câu | 30% câu IWSLT (câu ≥ 4 từ), chọn lại ngẫu nhiên ở mỗi bản lặp | Phần lớn dữ liệu vẫn là câu hoàn chỉnh, để bản chốt (dịch cả câu) không kém đi |
| Điểm cắt | giữ r phần đầu số từ EN và r phần đầu số từ VI, r ngẫu nhiên trong 0,3–0,9 | Cắt theo tỉ lệ vì tiếng Anh và tiếng Việt cùng trật tự chủ – vị – tân; lệch chủ yếu trong cụm danh từ ngắn. Không cần công cụ gióng từ |
| Tổng số cặp | 393.186, bằng E7 (115.317 cặp là đầu câu) | Cùng số bước train (10.000) và cùng lượng dữ liệu, nên khác biệt chỉ do dữ liệu đầu câu |

Ví dụ một cặp tạo ra: "We realized that we" → "Chúng tôi nhận ra mình".

**Bộ đo mới, và vì sao cần nó** (`training/scripts/eval_prefix.py`). `eval_draft.py` đo trên cả pipeline với giọng thật: chạy đúng
thời gian thực (khoảng 10 phút một lần) và lẫn cả lỗi nghe. Để thấy riêng tác dụng của việc train lại Marian, cần một phép đo chỉ có
chữ:
- Lấy 600 câu IWSLT dev, cắt ở 25/50/75/100% số từ, dịch bằng đúng hàm dịch của app (beam 1 như bản tạm).
- So với bản dịch cả câu của chính model đó (beam 4, như bản chốt), bằng độ chính xác chrF: phần chữ đã hiện có nằm trong bản cuối không.
- Kèm tỉ lệ độ dài: bản tạm dài hơn phần tương ứng của bản chốt nghĩa là model tự thêm chữ.

**Mốc E7:**

| Đã nghe | Độ chính xác so với bản chốt của chính E7 | Độ chính xác so với bản dịch người làm | Tỉ lệ độ dài |
|---|---|---|---|
| 25% | 70,62 | 46,16 | 1,050 |
| 50% | 79,03 | 48,90 | 0,993 |
| 75% | 82,29 | 48,17 | 0,985 |
| 100% (beam 1) | 89,23 | 48,10 | 0,982 |

**Phát hiện quan trọng.** Trên chữ sạch, bản tạm của E7 **tốt dần rõ rệt** khi nghe thêm (70,6 → 89,2). Đợt 6 đo trên cả pipeline với
giọng thật thì đường cong gần như phẳng (56,4 → 60,2). Hai kết quả này cho thấy phần lớn khoảng cách của bản tạm **không nằm ở cách
Marian dịch câu dở dang**, mà ở những gì xảy ra trước đó: chữ Zipformer nghe được khác chữ Whisper nghe lại, và cách tách câu. Hệ quả cho
kế hoạch:
- Tác dụng kỳ vọng của E10 phải hạ xuống: chủ yếu ở mức mới nghe 25–50% câu (70,6 và 79,0), cùng việc bớt tự thêm chữ ở đầu câu
  (tỉ lệ 1,05).
- Hướng sửa **lỗi nghe** (B, C, hoặc train Marian trên chữ do Zipformer nghe thật) có thể quan trọng hơn dự tính. Kết luận này sẽ được
  kiểm lại khi có kết quả E10.

**Ngưỡng giữ E10 (đặt trước khi train):** giữ nếu độ chính xác so với bản chốt ở mức 25% và 50% đều tăng ít nhất 1 điểm, **và**
COMET IWSLT dev khi dịch cả câu không giảm quá 0,3 so với E7 (84,05). Sau đó mới đo cả pipeline bằng `eval_draft.py` trên PhoST dev.

**Trạng thái:** dữ liệu và bộ đo đã xong; **chưa train** vì GPU đang được một game dùng (5,6/8 GB, 81% tải). Lệnh train (giống E7, chỉ
đổi dữ liệu IWSLT):
`train.py --id E10 --data ../data/e10_prefix30/iwslt ../data/e6_e2/phomt --lr 5e-5 --steps 10000 --batch 32 --src-prefix ">>vie<<"`.

**Hướng C (finetune Zipformer):** máy chỉ có WSL đi kèm Docker Desktop, chưa có bản Ubuntu để cài bộ công cụ train icefall. Cần cài
Ubuntu trên WSL trước khi bắt đầu.

---

## 4. Cấu hình hiện tại của app

| Pipeline | Cấu hình |
|---|---|
| **A** | Silero VAD → Zipformer lớn INT8 → đặt dấu câu → tách câu (≤ 24 từ) → bản tạm: chờ 4 từ, dịch lại mỗi 2 từ mới, bỏ 1 từ cuối, khoá phần trùng qua 2 bản dịch, Marian E7 beam 1 → bản chốt: Whisper small.en beam 3 (đệm 0,4 s), Marian E7 beam 4. Whisper chạy sớm: tắt. Giữ tên riêng: tắt |
| **B** | PP-OCRv4 det + en_PP-OCRv5 rec, phóng ảnh tự động khi chữ < 22 px, gom dòng thành đoạn, chuẩn hoá chữ VIẾT HOA, Marian E7 + token, beam 4 |
| **C** | Whisper small.en (có ngữ cảnh câu trước), câu ≤ 28 từ, Marian E7 + token, beam 4; base.en là lựa chọn cho máy yếu |

## 5. Những điều rút ra

1. **Mốc so sánh phải đúng điều kiện triển khai.** Thiếu token `>>vie<<` làm Marian gốc bị đánh giá thấp 3,5 BLEU, khiến finetune trông
   tốt hơn thực tế nhiều lần.
2. **Model nhỏ dùng đúng cách đủ tốt cho sản phẩm.** Marian 75 MB kém NLLB 636 MB chưa tới 1 điểm COMET.
3. **Cải tiến đúng ở một khâu chưa chắc đúng ở cả hệ thống.** Giữ tên riêng có lợi trên văn bản nhưng hại trên giọng thật.
4. **Dev lạc quan hơn test.** Nhiều cải tiến thấy trên dev không lặp lại trên test; vì vậy test chỉ chạy một lần, ở cuối.
5. **Phải kiểm tra chính cách đo.** Đã tìm và sửa 5 lỗi đo, mỗi lỗi đều lộ ra vì một con số "trông không hợp lý".
6. **Model to hơn hay ít nén hơn chưa chắc tốt hơn.** Whisper medium không hơn small; Zipformer fp32 không hơn INT8. Cả hai chỉ chậm hơn.

## 6. Hướng tiếp theo

- **Thêm dữ liệu đúng miền** (văn bản PhoST, phụ đề phim) thay vì train lâu hơn, vì Marian đã gần bão hoà.
- **Bản dịch tạm:** đường cong phẳng cho thấy vấn đề nằm ở cách dịch bản tạm, không phải ở lượng từ đã nghe. Nên thử từng yếu tố một:
  ép bản dịch mới bắt đầu bằng phần đã khoá (bật/tắt), beam của bản tạm (1 / 2 / 4), số từ cuối bị bỏ qua (1 / 0).
- **Giọng Anh của người Việt:** Zipformer sai 26% trên bài TEDx. Có thể chạy so sánh LSTM transducer đã chuẩn bị, và nên lập một bộ dev
  giọng Việt nói tiếng Anh để đo đúng nhóm người dùng của app.
- Bộ đo nhất quán đại từ, xưng hô để đánh giá lại dịch có ngữ cảnh (E9); đo B trên ảnh thật.
