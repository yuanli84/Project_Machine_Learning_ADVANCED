# Báo cáo tổng hợp: ứng dụng dịch Anh → Việt chạy local và các đợt thử nghiệm dẫn tới phiên bản hiện tại

Báo cáo này tóm tắt ứng dụng làm gì, rồi kể lại theo thứ tự thời gian từng đợt thử nghiệm: làm gì, vì sao, kết quả, giữ hay bỏ.
Số liệu chi tiết từng thí nghiệm (bảng đầy đủ, đường dẫn log) nằm ở `BAO_CAO_THUC_NGHIEM.md`; số mục trong ngoặc, ví dụ (mục 2.4),
trỏ tới file đó. Các hình vẽ từ đúng số liệu trong các bảng và log ở `training/runs/` bằng `bao_cao/make_figures.py`; bản PDF tạo bằng
`bao_cao/build_pdf.py`.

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

![Hình 1. Đợt 2: COMET trên IWSLT dev qua các lần train Marian (E6, E7 đo bằng chỉ số khác, xem bảng).](bao_cao/hinh/01_marian_dot2.png)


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

![Hình 2. Đợt 4: kết quả tập test trước và sau tối ưu, cả ba pipeline.](bao_cao/hinh/02_test_truoc_sau.png)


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
| Dịch kèm câu trước có giúp? (mục 7.6) | E9: train có ngữ cảnh "câu trước \|\|\| câu này" | −0,02 COMET (trong mức dao động); đo lại ở đợt 18 bằng độ nhất quán xưng hô: ngữ cảnh không giúp thêm | không đưa vào app |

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

Bộ dữ liệu không giữ video, chỉ giữ âm thanh và lời. Mỗi bài là một thư mục, xếp theo giọng và loại nhãn (từ đợt 22):
`dataset/ted_accent/accent_<giọng>/phu_de_nguoi/<mã video>/` hoặc `accent_<giọng>/nhan_whisper/<mã video>/`. Bên trong mỗi thư mục:

| File | Nội dung | Vì sao giữ dạng này |
|---|---|---|
| `audio.wav` | toàn bộ âm thanh bài nói, 16 kHz, 1 kênh | Đúng dạng app nhận. Giữ nguyên cả bài, không cắt thành hàng nghìn file nhỏ, vì mỗi cách dùng cần cắt khác nhau (thêm đệm hai đầu, ghép câu liền nhau) |
| `en.vtt`, `vi.vtt` | phụ đề gốc tiếng Anh và tiếng Việt, kèm thời gian từng dòng | Giữ bản gốc để kiểm tra lại và làm lại bước ghép câu nếu đổi cách làm |
| `segments.jsonl` | mỗi dòng một **câu**: giây bắt đầu, giây kết thúc, câu EN, câu VI, tốc độ nói (từ/giây) | Đây là "đơn vị dữ liệu": cắt âm thanh từ `start` tới `end` là ra lời của đúng câu đó |

![Hình 3. Một đoạn 22 giây của một bài trong bộ dữ liệu: dạng sóng audio.wav và 4 câu trong segments.jsonl.](bao_cao/hinh/14_cau_truc_du_lieu.png)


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

![Hình 4. Ảnh chụp trang nghe xác nhận giọng (dataset/ted_accent/_review/review_v2.html): mỗi bài một đoạn 10 giây, kèm phụ đề để đối chiếu.](bao_cao/hinh/16_trang_nghe_giong.png)

![Hình 5. Trích file nhãn người nghe đã điền (training/ted_accent/review_accents_v2.xlsx): 'v' = đúng giọng đoán, 'x' = sai, giọng thật ghi ở ghi chú.](bao_cao/hinh/15_file_nhan_giong.png)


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

![Hình 6. Đợt 8: số phút lời nói theo giọng, trước và sau khi người nghe xác nhận (74 bài).](bao_cao/hinh/03_dataset_vong1.png)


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

**Train:** giống hệt E7, chỉ đổi dữ liệu IWSLT (`train.py --id E10 --data ../data/e10_prefix30/iwslt ../data/e6_e2/phomt --lr 5e-5
--steps 10000 --batch 32 --src-prefix ">>vie<<"`), 891.088 cặp như E7, 37 phút trên RTX 4060. Chuyển sang CTranslate2 INT8 vào thư mục
riêng `opus-mt-en-vi-e10-ct2`, không ghi đè E7 mà app đang dùng.

**Kết quả:**

| Đã nghe | E7: độ chính xác so với bản chốt | **E10** | Thay đổi |
|---|---|---|---|
| 25% | 70,62 | 71,30 | +0,68 |
| 50% | 79,03 | 79,28 | +0,25 |
| 75% | 82,29 | 81,81 | −0,48 |
| 100% | 89,23 | 88,65 | −0,58 |

![Hình 7. Đợt 9: độ chính xác bản tạm theo phần câu đã nghe; đường đứt là số đo trên cả pipeline ở đợt 6.](bao_cao/hinh/04_ban_tam_E7_E10.png)


| Dịch cả câu (`evaluate.py`) | E7 | **E10** |
|---|---|---|
| IWSLT dev BLEU / chrF++ / COMET | 31,48 / 50,76 / 84,05 | 31,62 / 50,73 / **84,00** |
| PhoMT dev BLEU / chrF++ / COMET | 37,35 / 54,42 / 83,67 | 37,66 / 54,34 / **83,80** |

**Quyết định: không dùng E10.** Theo ngưỡng đặt trước, độ chính xác ở 25% và 50% phải cùng tăng ít nhất 1 điểm; thực tế chỉ tăng 0,68 và
0,25, còn ở 75–100% lại giảm khoảng 0,5. Dịch cả câu không bị ảnh hưởng (COMET −0,05 / +0,13, trong mức dao động), nên dữ liệu đầu câu
không làm hại model, chỉ là không đủ lợi.

**Giải thích, khớp với phát hiện từ mốc E7:** Marian vốn đã dịch câu dở dang khá ổn, nên dạy thêm chỉ giúp một chút ở đoạn rất đầu câu.
Phần lớn khoảng cách giữa bản tạm và bản chốt nằm ở **phần nghe**: chữ Zipformer nghe được khác chữ Whisper nghe lại. Vì vậy các đợt sau
tập trung vào nhận dạng giọng nói (đợt 11).

### Đợt 10 (26/12): cải thiện glossary bằng dữ liệu

**Vì sao làm.** `glossary.csv` có 1.172 mục do người làm đề tài soạn tay (tên thương hiệu, người nổi tiếng, địa danh, thuật ngữ AI...),
áp cho cả A, B, C, nhưng **chưa từng được đo** xem có giúp bản dịch hay không.

**Cách glossary hoạt động** (`engine/glossary.py`):
- Mục tiếng Anh: tạm thay thuật ngữ trong câu tiếng Anh bằng một tên Marian luôn chép nguyên (Twitter, Berlin...), dịch, rồi đổi tên đó
  thành vế phải.
- Mục tiếng Việt: thay chữ trên bản dịch.

**Cách đo** (`training/scripts/glossary_eval.py`, `glossary_compare.py`):

| Phép đo | Làm gì | Vì sao |
|---|---|---|
| Đối chiếu với người dịch | Với mỗi mục, tìm mọi câu chứa thuật ngữ trong 641 nghìn cặp câu người dịch (IWSLT train, PhoMT 500k, TED theo giọng); "đồng thuận" = tỉ lệ bản dịch người làm có chứa vế phải | Biết mục nào trái với thói quen người dịch, không cần chạy model |
| Tác dụng trên bản dịch | Câu IWSLT dev và TED (bài sạch) có chứa thuật ngữ, dịch bằng E7 (beam 4) có và không có glossary, chấm chrF++ so với bản dịch người làm | Biết glossary giúp hay hại |
| Thử từng mục | Mỗi mục lấy tối đa 12 câu trong phần PhoMT **Marian chưa học** (2,48 triệu câu, không thuộc 500k câu train của E7); dịch không glossary và chỉ bật riêng mục đó | Tách tác dụng của từng mục; dùng dữ liệu chưa học để quyết định, để Marian không được lợi vì đã thuộc câu |

**Một lỗi trong chính phép đo, đã sửa trước khi kết luận.** "Sweden → Thụy Điển" có đồng thuận 0%, vì người dịch viết "Thuỵ Điển": cùng một
chữ, chỉ khác chỗ đặt dấu thanh. Đã đưa cả bản máy lẫn bản người về một kiểu đặt dấu trước khi so. Sau khi sửa, kết luận vẫn giữ nguyên.

**G0, glossary ban đầu:** 897/1.146 mục tiếng Anh có xuất hiện trong dữ liệu; 175 mục khớp ít nhất 5 câu mà người dịch phần lớn dịch khác.
Ví dụ:
- "United States → Hoa Kỳ": người dịch thường dùng "Mỹ".
- "IP address → IP address": nên là "địa chỉ IP".
- "drone → drone": người dịch viết "máy bay không người lái".
- "Target": khớp nhầm cả động từ "target" viết hoa ở đầu câu.

**Phát hiện chính: glossary ban đầu làm bản dịch kém đi** trên đúng những câu nó tác động.

**G1, dọn mục theo dữ liệu.** Quy tắc đặt trước khi chạy: mục có từ 3 câu trở lên mà chrF++ trung bình giảm quá 1 điểm là mục có hại. Nếu
người dịch thường giữ nguyên từ tiếng Anh thì sửa vế phải thành từ tiếng Anh; nếu không thì bỏ. Mục ít hơn 3 câu thì giữ, vì không đủ bằng
chứng. Kết quả: giữ 683, **bỏ 282**, sửa 6, 175 mục không có câu để thử. Mục bị bỏ nhiều nhất thuộc nhóm địa danh (101) và thương hiệu (86).

**G2, đổi cách áp glossary: dịch thường trước.** Xem các mục bị bỏ thì thấy nhiều mục **đúng** vẫn gây hại. Ví dụ "Poland → Ba Lan" làm
giảm 6,6 điểm, dù Marian vốn dịch "Ba Lan" đúng sẵn. Cái hại đến từ **cách áp**: thay "Poland" bằng "Twitter" làm câu nguồn méo đi. Cách
mới: dịch thường trước; chỉ khi bản dịch thiếu vế phải của một mục mới dịch lại bằng chỗ giữ. Câu có thuật ngữ mà Marian dịch sai (khoảng
6% số câu) phải dịch hai lần.

**So sánh trên cùng một tập câu** (câu chứa thuật ngữ của G0; câu không còn thuật ngữ ở bản sau thì dịch thường, đúng như app):

| chrF++ | Không glossary | G0 | G1 | **G2 = G1 + dịch thường trước** | G0 + dịch thường trước |
|---|---|---|---|---|---|
| IWSLT dev (102 câu) | 53,93 | 52,60 | 53,61 | **53,89** | 53,73 |
| TED sạch (344 câu) | 55,58 | 55,12 | 55,51 | **55,81** | 55,73 |

**Nhận xét:**
1. Đổi cách áp là cải tiến lớn nhất: chỉ riêng nó đã lấy lại phần lớn chất lượng (cột cuối). Dọn mục thêm phần còn lại.
2. Với G2, glossary **lần đầu tiên có lợi** trên TED (+0,23 so với không dùng), và không còn hại trên IWSLT (−0,04).
3. Hai bộ đánh giá này là văn nói TED, ít tên thương hiệu và thuật ngữ, đúng những thứ glossary sinh ra để bảo vệ. Vì vậy với glossary,
   mục tiêu hợp lý trên các bộ này là "không làm hại"; G2 đạt mục tiêu đó.

**Đã áp dụng:**
- `glossary.csv` = bản G1 (890 mục). Bản cũ lấy lại được bằng `git show f79399c:glossary.csv`.
- Cách áp "dịch thường trước" được đưa vào `engine/glossary.py` của cả A, B, C. Test của cả ba pipeline đều qua (40 + 16 + 13), trong đó
  có một test mới cho trường hợp Marian dịch đúng sẵn.
- App lưu glossary trong cơ sở dữ liệu, nên cần nhập lại `glossary.csv` ở tab Thuật ngữ.

**G3, quyết định lại dưới đúng cách áp mới.** Quyết định bỏ mục của G1 được đưa ra khi glossary còn dùng cách áp cũ, nên một số mục đúng
(như "Poland → Ba Lan") bị bỏ chỉ vì cách áp cũ làm chúng có hại. Chạy lại phép thử từng mục, xuất phát từ G0 đủ 1.172 mục, với cách áp
"dịch thường trước": chỉ còn **70 mục bỏ** (thay vì 282), 5 mục sửa, 896 giữ, 175 không có câu để thử.

Các mục bị bỏ là mục có hại thật, và chỉ ra những loại lỗi rất cụ thể:

| Mục | Giảm chrF++ | Vì sao hại |
|---|---|---|
| software developer → lập trình viên | −17,7 | người dịch viết "nhà phát triển phần mềm" |
| Batman, Unity | −16,2 / −14,6 | khớp nhầm chữ thường viết hoa ở đầu câu ("Unity" = "sự đoàn kết") |
| IoT, IP address, drone → giữ tiếng Anh | −15,5 / −10,0 / −10,9 | người dịch viết "Internet vạn vật", "địa chỉ IP", "máy bay không người lái" |
| Confucius → giữ nguyên | −9,1 | người dịch viết "Khổng Tử" |

**So sánh cuối, trên cùng tập câu của G0, cùng cách áp mới:**

| chrF++ | Không glossary | G0 | G2 (890 mục) | **G3 (1.102 mục)** |
|---|---|---|---|---|
| IWSLT dev (102 câu) | 53,93 | 53,73 | 53,89 | 53,82 |
| TED sạch (344 câu) | 55,58 | 55,73 | 55,81 | **55,90** |

![Hình 8. Đợt 10: chrF++ của các phiên bản glossary trên cùng tập câu.](bao_cao/hinh/05_glossary.png)


**Quyết định: dùng G3** (`glossary.csv` hiện là G3, 1.102 mục). G2 và G3 ngang nhau, chênh dưới 0,1 điểm. G3 được chọn vì giữ thêm 206 mục
(tên nước, thành phố, thương hiệu) có ích cho nội dung người dùng hay xem như tin tức, công nghệ, và vì các quyết định của G3 được đo dưới
đúng cách áp mà app dùng.

### Đợt 11 (26/12): đo nhận dạng giọng nói theo giọng (B0), tự cân bằng âm lượng (C1), LoRA cho Whisper (B1)

**Chia dữ liệu** (`training/ted_accent/make_split.py`):
- Chia theo bài: mỗi giọng 1 bài test, cộng 1 bài dev nếu giọng có từ 3 bài trở lên; còn lại là train.
- Test và dev chỉ lấy bài không trùng tập đánh giá cũ, ưu tiên bài Marian chưa học, và ưu tiên bài dài gần 12 phút để tập test các giọng
  có cỡ gần nhau.
- Kết quả: test 12 bài (mỗi giọng 9–17 phút), dev 8 bài. Train ngoài giọng Mỹ chỉ có 12–41 phút mỗi giọng; giọng Trung Đông chỉ có 1 bài
  nên chỉ dùng làm test.

**B0, mốc nhận dạng theo giọng** (`eval_asr_accent.py`): mỗi câu cắt theo mốc thời gian (đệm 0,2 s), cho từng model nghe riêng như lượt hai
của app. Đáp án là phụ đề EN người làm. Tập dev, 988 câu:

| WER % (thay / xoá / chèn) | Zipformer (bản tạm) | Whisper base.en | Whisper small.en (bản chốt) |
|---|---|---|---|
| **Chung** | 26,47 | 9,23 | 7,21 |
| Anh | 10,89 | 3,18 | 1,69 (1,08 / 0,20 / 0,41) |
| Trung Quốc | 8,06 | 2,88 | 2,41 (1,53 / 0,71 / 0,18) |
| Nhật | **82,53** | 8,22 | 4,07 |
| Việt Nam | 24,55 | 9,77 | 7,26 (**3,36** / 0,85 / 3,06) |
| Hàn | 28,41 | 9,09 | 8,05 |
| Châu Phi | 24,93 | 11,04 | 9,43 |
| Mỹ | 21,72 | 10,90 | 9,61 (1,20 / 2,54 / **5,87**) |
| Ấn Độ | 22,55 | 13,73 | 10,38 (3,75 / 1,16 / **5,47**) |
| Nói chậm < 2 từ/s | 24,33 | 9,21 | 8,21 |
| Nói vừa 2–3 từ/s | 25,55 | 8,09 | 5,61 |
| Nói nhanh > 3 từ/s | 28,67 | 10,81 | 8,96 |

![Hình 9. Đợt 11 (B0): WER theo giọng của ba model nhận dạng, tập dev.](bao_cao/hinh/06_B0_theo_giong.png)


**Đọc bảng:**
1. **Lỗi thay từ (nghe nhầm) phản ánh giọng:** giọng Việt 3,36%, Ấn 3,75%, cao gấp 2–3 lần giọng Anh (1,08%) và Trung (1,53%).
2. **Lỗi chèn cao ở giọng Mỹ và Ấn (5,5–5,9%) nhiều khả năng là do phụ đề, không phải do model:** model ra từ không có trong phụ đề, tức phụ
   đề đã lược bớt lời nói. Vòng kiểm chứng cấp câu (vòng 2 ở đợt 8) sẽ xác nhận điều này. Nếu đúng, cần lọc các câu đó trước khi dùng làm đáp
   án.
3. **Nói nhanh làm tăng lỗi**, rõ nhất ở Zipformer, lỗi xoá tăng từ 5,1% lên 11,8%.
4. **Giọng Nhật 82,5% ở Zipformer là bất thường**, nên được kiểm tra riêng (bên dưới).

**Bất thường ở giọng Nhật và thí nghiệm C1, tự cân bằng âm lượng:**
- *Tìm nguyên nhân:* bài dev giọng Nhật (TEDxKyoto) có âm lượng lời nói chỉ RMS 0,0095, nhỏ hơn trung vị 74 bài (0,0745) khoảng 8 lần;
  4/5 bài nhỏ tiếng nhất đều là bài Nhật. Zipformer gặp tín hiệu nhỏ như vậy thì gần như không ra chữ: lỗi xoá 70%. Whisper thì không bị,
  vì nó tự chuẩn hoá âm lượng bên trong.
- *Kiểm chứng:* khuếch đại 5 câu của bài đó lên mức chuẩn thì số từ nhận ra tăng từ 36 lên 83, và câu ra gần đúng ("a river looks random
  but it actually has a strict order").
- *Hệ quả quan trọng cho phân tích theo giọng:* WER cao của "giọng Nhật" phần lớn là do **âm lượng bản thu, không phải do giọng**. Nếu không
  tách ra, kết luận theo giọng sẽ sai. Với app, lỗi này xảy ra thật mỗi khi video phát nhỏ tiếng.
- *Cách sửa (C1):* bộ tự cân bằng âm lượng trước Zipformer (`Agc` trong `engine/asr.py`). Nó ước lượng âm lượng lời nói bằng trung bình
  trượt, chỉ trên các đoạn có tiếng để không khuếch đại tiếng ồn lúc im lặng, và chỉ tăng, không giảm (hệ số 1–20). Mức mục tiêu 0,07 lấy
  theo trung vị âm lượng của 74 bài, không chọn tùy ý.
- *Kết quả trên tập dev:* WER Zipformer **26,47% → 21,94%**. Giọng Nhật 82,53% → 33,43% (lỗi xoá 70% → 7%). Các giọng khác lệch trong khoảng
  −0,1 đến +0,55 điểm, tức không đổi.
- *Quyết định:* bật mặc định (`AsrCfg.agc_target = 0.07`). Cần kiểm tra lại trên cả pipeline với PhoST.

![Hình 10. Minh hoạ C1: 8 giây của bài dev giọng Nhật trước và sau khi khuếch đại về mức mục tiêu.](bao_cao/hinh/13_agc_minh_hoa.png)


**B1, LoRA cho Whisper base.en** (`train_whisper_lora.py`):

| Lựa chọn | Giá trị | Vì sao |
|---|---|---|
| Model | Whisper base.en (74 triệu tham số) | Mục tiêu là base.en đạt gần small.en trên giọng không chuẩn, để bản chốt đến nhanh gấp đôi (đo cũ: 1,0 s so với 2,3 s mỗi câu) |
| Dữ liệu | phần train của mọi giọng; mỗi giọng tối đa 41,4 phút (bằng giọng nhiều nhất ngoài Mỹ), tổng khoảng 5 giờ | Không để giọng Mỹ (273 phút) lấn át; phần giọng Mỹ được lấy đóng vai trò giọng chuẩn để model không quên |
| LoRA | hạng 32, gắn vào q_proj và v_proj; phần được train 1,18 triệu tham số (1,6%) | Cấu hình phổ biến nhất cho Whisper; ít tham số nên ít học thuộc, train được trên GPU 8 GB |
| Train | lr 1e-3, 3 epoch, batch 16, fp16; giữ epoch có loss dev thấp nhất | |
| Triển khai | gộp LoRA vào trọng số, chuyển sang CTranslate2 INT8 | Model ra vẫn **73 MB**, cùng cỡ và cùng tốc độ với base.en gốc; app không phải đổi gì |

Loss trên dev thấp nhất ở epoch 1 (0,299), rồi tăng ở epoch 2 (0,304) và 3 (0,317): model bắt đầu học thuộc vì dữ liệu train còn ít.
Bản được dùng là bản epoch 1.

**Kết quả B1 (tập dev, 988 câu):**

| WER % | base.en gốc | **B1** | Thay đổi |
|---|---|---|---|
| Chung | **9,23** | 9,66 | +0,43 |
| Việt Nam | 9,77 | 9,92 | +0,15 |
| Nhật | 8,22 | 11,67 | +3,45 (lỗi thay 5,18 → 7,94) |
| Hàn | 9,09 | 10,04 | +0,95 |
| Ấn Độ | 13,73 | 12,29 | −1,44 (lỗi chèn 7,42 → 5,43) |
| Mỹ | 10,90 | 10,37 | −0,53 (lỗi chèn 6,28 → 4,98) |

**Quyết định: không dùng B1** (kém hơn model gốc). Hai giả thuyết, mỗi cái có dấu hiệu riêng:
1. **Học quá nhanh, quá ít dữ liệu:** lr 1e-3 trên khoảng 5 giờ, chỉ 2–4 người nói mỗi giọng. Loss dev tăng ngay sau epoch 1, và lỗi thay từ
   tăng trên những giọng có ít người nói train (Nhật 3 bài, Hàn 4 bài): model học thuộc giọng của vài người nói thay vì học giọng chung.
2. **Đáp án nhiễu:** phụ đề lược bớt lời nói. Lỗi chèn giảm ở giọng Mỹ và Ấn, đúng nơi B0 nghi phụ đề bị lược, cho thấy model đã học theo
   kiểu phụ đề (bỏ bớt từ).

**B2, kiểm tra giả thuyết 1:** chỉ đổi lr 1e-3 → 1e-4, chấm dev mỗi 100 bước để giữ đúng điểm tốt nhất. Loss dev giảm đều tới 0,2969 (thấp
hơn mức tốt nhất của B1), không còn dấu hiệu học thuộc. Nhưng WER lại cao hơn, và lỗi chèn tăng vọt.

**Phát hiện: bộ đo Whisper chưa giống cách app gọi Whisper. Đã sửa hai lần:**

| Lần | Khác biệt so với app | Hậu quả |
|---|---|---|
| 1 | Bộ đo để temperature mặc định: khi câu ra bất thường, faster-whisper chuyển sang lấy mẫu ngẫu nhiên. App cố định temperature 0, giải mã có mốc thời gian | Sinh chữ thừa ngẫu nhiên, nhất là với model finetune |
| 2 | App đệm 0,4 s hai đầu câu rồi chỉ giữ từ có điểm giữa nằm trong câu (`refine.select_words`); bộ đo không lọc | Nửa từ của câu bên cạnh lọt vào phần đệm bị tính là lỗi chèn |

Sau khi sửa, bộ đo gọi Whisper giống hệt app. Phần Zipformer không bị ảnh hưởng, nên số của C1 giữ nguyên. Cách đo giống app có một "sàn"
lỗi xoá chung 6–9% cho mọi model: mốc thời gian phụ đề không khớp chính xác lời nói, nên bước lọc theo thời gian bỏ cả từ ở mép câu. Sàn
này như nhau với mọi model nên không ảnh hưởng việc so sánh.

**Kết quả đo lại, cách đo giống app (tập dev, 988 câu):**

| WER % | base.en gốc | B1 (lr 1e-3) | B2 (lr 1e-4) | small.en gốc |
|---|---|---|---|---|
| Chung | **14,37** | 15,29 | 16,29 | (đang đo) |
| Việt Nam | 16,98 | 18,39 | 24,25 (chèn **11,22**) | |
| Trung Quốc | 8,59 | 9,00 | 17,65 (chèn **10,24**) | |
| Anh | 9,33 | 9,74 | **8,79** | |
| Mỹ | 16,51 | 18,65 | **14,91** | |

**Kết luận về B1, B2:** cả hai đều kém base.en gốc, và kết luận này **giữ nguyên qua cả 3 cách đo**, nên đáng tin. B2 sinh chữ lặp ở một số
câu giọng Việt và Trung (lỗi chèn 10–11%). Đây là hiện tượng quen thuộc khi finetune Whisper trên ít dữ liệu: model mất khả năng biết khi
nào dừng. Không dùng B1, B2.

**B3, kiểm tra giả thuyết 2 (đáp án nhiễu), đang chạy:** như B2, nhưng bỏ câu train mà Whisper small.en nghe lệch phụ đề quá nhiều.
- Chấm bằng `score_train_labels.py` trên GPU, 5.419 câu train. WER(Whisper, phụ đề) trung vị 0, p90 0,333.
- Ngưỡng chọn **trước khi train**, theo phân bố của dữ liệu train: bỏ câu có WER > 0,3, tức 10,9% số câu.
- Giọng Anh bị bỏ nhiều nhất (27,7%), khớp với nghi vấn phụ đề các bài giọng Anh bị lược lời.
- Hạn chế: lọc bằng Whisper giữ lại câu mà Whisper vốn nghe tốt, nên dữ liệu còn lại dễ hơn một chút.

**Kết quả B3:** WER dev **16,75%**, vẫn kém base.en gốc (14,37%). Lỗi chèn vẫn cao ở giọng Ấn (11,01%), Nhật (10,43%) và Việt (11,02%). Lọc đáp
án nhiễu **không chữa được** việc sinh chữ lặp, nên giả thuyết 2 không phải nguyên nhân chính. Không dùng B3.

**Giả thuyết 3, đang kiểm tra:** lệch định dạng giữa lúc train và lúc chạy. Nhãn train mang token `<|notimestamps|>` (model học chế độ không
có mốc thời gian), trong khi app chạy Whisper **có** mốc thời gian để lấy thời gian từng từ. Model finetune chưa từng tập chế độ đó nên có
thể không biết khi nào dừng. Cách kiểm tra không cần train lại: chấm B3 và base.en ở chế độ không mốc thời gian, mọi thứ khác giữ nguyên
(`eval_asr_accent.py --no-ts`). Nếu B3 hết chữ lặp thì giả thuyết đúng, và cách sửa là train với nhãn có mốc thời gian.

**Kết quả: giả thuyết 3 bị bác bỏ.** Ở chế độ không mốc thời gian, B3 còn tệ hơn nhiều: WER 33,28%, lỗi chèn 17–51% (giọng Anh 51%). Mất
34 phút để chấm, gấp đôi bình thường, vì model rơi vào vòng lặp chữ tới giới hạn độ dài. Kiểm tra thêm bước chuyển sang CTranslate2: cấu
hình chặn token của B3 (90 token chặn, 2 token chặn đầu câu, 5 đầu attention dùng gióng từ) giống hệt bản base.en gốc. Vậy bước chuyển
đổi cũng không phải nguyên nhân.

**Giả thuyết 4: LoRA làm hỏng phần sinh chữ (decoder).** Ba lần LoRA (B1–B3) đều sinh chữ lặp, dù đã đổi lr, đổi dữ liệu, đổi chế độ giải
mã. Phần chung của cả ba là LoRA gắn vào **cả encoder (phần nghe) lẫn decoder (phần sinh chữ, nơi quyết định khi nào kết thúc câu)**. Giọng
lạ là vấn đề âm thanh, thuộc encoder; sửa decoder trên ít dữ liệu, lại là phụ đề bị lược, có thể làm nó mất khả năng biết khi nào dừng.
**B4 = B3, chỉ gắn LoRA vào self-attention của encoder** (393 nghìn tham số, 0,54%), decoder giữ nguyên như gốc.

**Xem tận mắt đầu ra của B4 (3 câu dev, giọng châu Phi), và tìm ra nguyên nhân thật:**

| | Lời model nghe được |
|---|---|
| Phụ đề | "...where they'll benefit just a few of the elite." |
| base.en gốc | "...where they will benefit just a few of their elite. And therefore..." |
| **B4** | "...where they'll benefit just a few of the elite. And therefore, you know, you know, you know, y..." |

- **Trong phạm vi câu, B4 nghe đúng hơn bản gốc:** "they'll", "the elite", và ở câu sau "and that some successes are", khớp phụ đề. LoRA **có**
  giúp nghe giọng lạ.
- **Vấn đề nằm ở mép đoạn âm thanh.** App đệm 0,4 s sau câu, nên đoạn đưa vào luôn có nửa đầu câu kế tiếp ("And therefore..."). Bản gốc viết
  đúng mấy chữ đó rồi dừng; B4 rơi vào vòng lặp. Lúc train, những mẩu lời dở dang ở mép đoạn không bao giờ có nhãn (nhãn chỉ là câu chính),
  nên model không còn biết xử lý chúng.
- Điều này giải thích cả B1–B3: bỏ lr, lọc dữ liệu, đổi chế độ giải mã hay chỉ sửa encoder đều không chữa được, vì nguyên nhân nằm ở **cách cắt
  dữ liệu train**.

**Kết quả B4 (đủ 988 câu): WER 65,55%**, lỗi chèn 17–117%. Chỉ sửa encoder không chặn được vòng lặp mà còn làm nó nặng hơn, dù lỗi thay
từ vẫn thấp. Giả thuyết 4 (decoder gây lặp) sai. Không dùng B4.

**B5, sửa đúng nguyên nhân, cách cắt dữ liệu train:**
- *Cách làm:* chỉ cắt đoạn train ở những chỗ người nói ngừng (khoảng lặng ≥ 0,6 s giữa hai câu). Các câu nói liền nhau được gộp thành một đoạn
  (tối đa 25 s) kèm toàn bộ lời. Phần đệm hai đầu bằng một nửa khoảng lặng (tối đa 0,4 s), nên không lấn sang lời câu khác. Trong đoạn train
  không còn mẩu lời nào thiếu nhãn. Mọi thứ khác như B4.
- *Lưu ý:* B5 khác B4 ở hai điểm liên quan nhau. Những đoạn quá dài (> 29 s) hoặc có chứa câu bị lọc ở B3 bị bỏ cả đoạn, nên dữ liệu train giảm
  khoảng 20% (ví dụ châu Phi 11,1 → 8,1 phút).
- *Kiểm tra trên đúng 3 câu đã làm B4 lặp:* B5 xử lý mẩu lời ở mép đoạn giống bản gốc ("And therefore..." rồi dừng). Vòng lặp biến mất.

| WER dev, cách đo của app | base.en gốc | B4 | **B5** |
|---|---|---|---|
| Chung | **14,37** | 65,55 | 14,63 (+0,26) |
| Lỗi chèn, giọng Việt | 4,01 | 104,81 | 5,56 |
| Lỗi thay từ: Việt / Trung / Mỹ / Ấn / châu Phi | 5,41 / 1,53 / 2,36 / 4,59 / 3,68 | | **4,81 / 1,24 / 2,18 / 4,43 / 3,41** |
| Lỗi thay từ: Hàn / Nhật | 4,26 / 4,83 | | 5,11 / 5,04 |

**Kết luận B5:**
1. Nguyên nhân lặp chữ của B1–B4 là **mẩu lời thiếu nhãn ở mép đoạn train**, đã được xác nhận và sửa xong; lỗi chèn trở về mức bình thường.
2. Lỗi nghe nhầm (thay từ) giảm ở 5/7 giọng, trong đó có giọng Việt (5,41 → 4,81), nhưng tổng WER mới ngang bản gốc. **Chưa dùng B5.**
3. B4 chỉ sửa encoder vì chẩn đoán sai. Bước tiếp, **B6 = B5 nhưng gắn LoRA vào cả encoder lẫn decoder**, để model có nhiều tham số hơn mà học
   giọng.

**Kết quả B6: WER 18,35%, vòng lặp quay lại** (lỗi chèn giọng Việt 17,23%, Trung 13,53%, Mỹ 9,70%), dù dữ liệu đã cắt sạch mép.

| WER dev | Mép đoạn có lời thiếu nhãn | Mép đoạn sạch |
|---|---|---|
| LoRA cả encoder + decoder | B3: 16,75 (lặp) | B6: 18,35 (lặp) |
| LoRA chỉ encoder | B4: 65,55 (lặp nặng) | **B5: 14,63 (hết lặp)** |

![Hình 11. Đợt 11: WER tập dev của các lần LoRA cho Whisper base.en (B1–B6); đường chấm là base.en gốc.](bao_cao/hinh/08_whisper_lora.png)


**Kết luận hướng B:**
1. Vòng lặp chữ cần **hai điều kiện cùng lúc** mới hết: mép đoạn train sạch, **và** không sửa decoder. Thiếu một trong hai là lặp. Sửa decoder trên
   chỉ khoảng 4 giờ dữ liệu làm hỏng khả năng biết khi nào dừng của Whisper; còn encoder (phần nghe) thì sửa được an toàn.
2. Cấu hình đúng (B5) **ngang** base.en gốc (14,63 so với 14,37), và nghe nhầm ít hơn ở 5/7 giọng, nhưng **chưa vượt được**. Với lượng dữ liệu hiện
   có, mục tiêu "base.en đạt gần small.en (11,50%)" chưa đạt. **Không đưa model nào của hướng B vào app**; bản chốt vẫn dùng small.en gốc.
3. Hướng tiếp theo nếu tiếp tục B: **thêm dữ liệu** (cấu hình B5 đã đúng, vấn đề còn lại là lượng dữ liệu: 2–4 người nói mỗi giọng), rồi chạy lại B5.
   *(Đợt 20 đã thử với khoảng 20 giờ dữ liệu: kết luận "chỉ thiếu dữ liệu" sai.)*

**Bài học về cách làm:** 5 lần thử (B1–B5) mới ra nguyên nhân. Mỗi lần chỉ đổi một yếu tố nên loại trừ được từng giả thuyết: lr (B2), nhãn nhiễu
(B3), chế độ mốc thời gian (kiểm tra không mốc), decoder (B4). Cuối cùng, chính việc **đọc tận mắt đầu ra của model** chỉ ra nguyên nhân, điều
mà các con số tổng không cho thấy.

### Đợt 12 (26/12): hướng C, finetune Zipformer (bản tạm) trên bộ TED theo giọng (C3)

**Vì sao làm.** Đợt 9 kết luận phần lớn khoảng cách của bản tạm nằm ở phần nghe (Zipformer). Tra nguồn gốc model cho thấy Zipformer lớn được
train **chỉ trên LibriSpeech**, tức giọng đọc sách của người Mỹ. Điều này giải thích vì sao nó kém với giọng không chuẩn, và cho thấy dữ liệu
TED theo giọng đúng là thứ model còn thiếu.

**Vì sao phải dùng Docker.** Bản trong app là ONNX INT8: chỉ để chạy, không train tiếp được, vì trọng số đã bị làm tròn và chỉ còn đường tính
xuôi. Phải lấy checkpoint PyTorch gốc (`pretrained.pt`, repo `Zengwei/icefall-asr-librispeech-streaming-zipformer-2023-05-17`) và train
bằng icefall, mà icefall chỉ chạy trên Linux. Chọn Docker Desktop (máy đã có) với image `k2fsa/icefall:torch2.4.1-cuda12.4` (7,2 GB),
container thấy được GPU RTX 4060.

**Các bước** (`training/zipformer_ft/`):

| Bước | Làm gì | Vì sao |
|---|---|---|
| Dữ liệu (`prep_ted.py`) | Phần train, bỏ câu có WER phụ đề > 0,3, mỗi giọng tối đa 41,4 phút: **2.479 câu, 4,02 giờ**. Dev: 912 câu, 1,46 giờ. Fbank 80 chiều | Cùng dữ liệu với hướng B, nên so được |
| Chữ | VIẾT HOA, chỉ chữ cái và dấu `'`; bỏ câu có chữ số | Đúng dạng LibriSpeech; bộ BPE 500 của model không có chữ số |
| Script train | bản sao `finetune.py` của icefall, chỉ đổi phần nạp dữ liệu sang TED | Giữ nguyên mọi thứ khác của tác giả |
| Train | lr 0,002 (ví dụ của tác giả dùng 0,005 trên GigaSpeech lớn hơn nhiều), 15 epoch, fp16, giữ kiến trúc streaming (chunk 16/32/64, ngữ cảnh trái 64/128/256) | Ít dữ liệu nên lr nhỏ (bài học từ B1) |
| Chọn epoch | epoch có loss dev thấp nhất: **epoch 13** (0,267; epoch 1: 0,347) | |
| Xuất | `export-onnx-streaming.py` với đúng tham số của bản gốc (chunk 16, ngữ cảnh trái 128), INT8 | Ra 3 file cùng tên, cùng cỡ (encoder 66,9 MB) với bản app đang dùng |

![Hình 12. Đợt 12: loss trên tập dev của C3 theo epoch.](bao_cao/hinh/09_C3_loss.png)


**Kết quả trên dev TED theo giọng** (cùng cách đo với C1, cùng bật AGC):

| WER % | C1 (gốc + AGC) | **C3 (finetune + AGC)** | Thay đổi |
|---|---|---|---|
| **Chung** | 21,94 | **18,98** | **−2,96** (−13,5% tương đối) |
| Hàn | 28,22 | 21,31 | −6,91 |
| Việt Nam | 24,50 | 19,24 | −5,26 |
| Châu Phi | 25,48 | 22,04 | −3,44 |
| Ấn Độ | 22,47 | 19,91 | −2,56 |
| Nhật | 33,43 | 30,94 | −2,49 |
| Mỹ | 21,76 | 19,40 | −2,36 |
| Anh | 10,89 | 9,87 | −1,02 |
| Trung Quốc | 8,24 | 7,76 | −0,48 |
| Nói nhanh > 3 từ/s | 22,97 | 20,76 | −2,21 |

![Hình 13. Đợt 11–12: WER của Zipformer (bản tạm) theo giọng qua hai bước cải tiến.](bao_cao/hinh/07_zipformer_C1_C3.png)


**Kiểm tra model có "quên" giọng chuẩn không** (PhoST dev, 31 bài TED không dùng để train, nghe nguyên bài như app,
`tools/compare_zipformer_phost.py`): gốc 15,42% → **C3 14,59%** (−0,83). Không quên; giọng chuẩn còn tốt hơn một chút. Lỗi xoá tăng nhẹ
(2,91 → 3,83%), lỗi thay và chèn giảm. Phép đo này cũng xác nhận AGC không làm hại âm thanh có âm lượng bình thường: gốc có AGC 15,42%,
không AGC 15,41%.

**Quyết định: đưa C3 vào app.** Bản C3 nằm ở `models/sherpa-onnx-streaming-zipformer-en-ted-c3`; `pick_asr("auto")` ưu tiên nó, bản gốc vẫn
giữ để so (`--asr big`). Lưu ý khi đo về sau: `auto` giờ chọn C3, nên muốn đo bản gốc phải ghi rõ `--asr big` (đúng loại lỗi từng gặp ở 5.4).

**Phân biệt hai cải tiến của bản tạm:**
- AGC (C1) sửa lỗi do **âm lượng**.
- Finetune (C3) sửa lỗi do **giọng**: giảm nhiều nhất ở Hàn và Việt, hai giọng người học tiếng Anh có nhiều dữ liệu train nhất ngoài Mỹ
  và Anh.

Hai cải tiến cộng lại: WER bản tạm trên dev từ 26,47% (ban đầu) xuống **18,98%**.

**Hướng C (finetune Zipformer):** máy chỉ có WSL đi kèm Docker Desktop, chưa có bản Ubuntu để cài bộ công cụ train icefall. Cần cài Ubuntu
trên WSL trước. Trong lúc chờ, C1 (tự cân bằng âm lượng) là cải tiến cho Zipformer không cần train, và đã cho kết quả rõ.

### Đợt 13 (26/12, đang làm): mở rộng bộ dữ liệu theo người nói (đợt thu thập 2)

**Vì sao làm.** Đợt 12 kết luận: cách train đã đúng (C3 cho Zipformer; B5 cho Whisper hết lặp chữ), thứ còn thiếu là **dữ liệu**. Mỗi giọng chỉ
có 2–4 người nói train, nên model dễ học thuộc giọng của vài người thay vì học giọng chung.

**Số video mục tiêu, theo kết quả đo:**

| Giọng | Mục tiêu (video) | Vì sao |
|---|---|---|
| Việt Nam | **200** | nhóm người dùng chính của app; WER C3 19,2% |
| Nhật, châu Phi, Hàn, Ấn | 100 mỗi giọng | WER C3 cao nhất: 30,9 / 22,0 / 21,3 / 19,9% |
| Trung Đông, Mỹ Latin | 100 mỗi giọng | còn quá ít bài sau xác nhận: 1 và 2 bài |
| Ý | 60 | 2 bài |
| Trung Quốc | 40 | đã tốt (WER C3 7,8%) |
| Mỹ, Anh, Pháp, Úc | 0 | Mỹ (24 bài), Anh (6 bài) đã dư; Pháp, Úc theo quyết định của người làm đề tài |

**Thay đổi về tiêu chí so với đợt 1, và lý do:**

| Tiêu chí | Đợt 1 | Đợt 2 | Vì sao đổi |
|---|---|---|---|
| Nguồn | chỉ TED/TEDx | TED/TEDx trước; hết thì phỏng vấn, bài giảng, bài nói khác trên YouTube | TED không đủ bài cho một số giọng, nhất là giọng Việt |
| Phụ đề VI | bắt buộc | không bắt buộc (đánh dấu `has_vi`) | C3 và B5 (nhận dạng) chỉ cần lời tiếng Anh; bắt buộc VI sẽ loại phần lớn video ngoài TED |
| Kiểm tra âm thanh tiếng Anh | dựa vào trường ngôn ngữ của YouTube | **thêm**: Whisper base.en nghe 8 câu giữa bài, so với phụ đề EN; WER trung vị > 0,6 thì loại (`english_check`) | Nhiều video không ghi ngôn ngữ âm thanh; TEDx ở nước ngoài hay nói tiếng bản xứ kèm phụ đề Anh dịch sẵn. Bước này cũng loại phụ đề lệch thời gian |
| Trạng thái bài mới | dùng ngay | `review: pending`, **chưa dùng** cho tới khi người nghe xác nhận | Đợt 1 cho thấy đoán theo từ khoá chỉ đúng 62% |
| Cách đánh nhãn | "đúng/sai" + ghi chú | ghi thẳng **mã giọng thật** (`giong_that`) | Với khoảng 900 video, ghi chú tự do phải đọc tay từng dòng; mã giọng cho phép áp nhãn tự động, không phải suy diễn |

**Ngay lần chạy thử,** bước kiểm tra tiếng Anh đã loại một podcast dạy tiếng Trung (WER kiểm tra 0,96), video mà nếu chỉ dựa vào từ khoá thì sẽ
lọt vào nhóm "giọng Trung". Những bài đầu tiên của giọng Việt cũng cho thấy lý do cần người nghe xác nhận: có bài người Mỹ gốc Việt (TEDx
ở Mỹ) và bài người Thái (TEDxDoiSuthep).

**Hạn chế:** video ngoài TED có giấy phép khác nhau. Chúng chỉ dùng để train và đo trên máy, không phát tán lại (không đưa lên git, xem README).

**Hai sự cố khi chạy đợt 2, và cách sửa:**
1. *Chạy rất chậm* (11 giờ mới được 24 bài). Đo thì thấy script tải đầy đủ thông tin của mọi kết quả tìm kiếm (khoảng 1,4 s mỗi video), kể cả
   video loại được ngay từ kênh hay độ dài. Sửa: lấy danh sách nhanh trước (chế độ flat, nhanh gấp khoảng 7 lần), lọc theo kênh và độ dài,
   rồi mới tải thông tin đầy đủ. Kiểm tra tiếng Anh cũng làm trên 90 giây âm thanh trước khi tải cả bài.
2. *Loại nhầm.* Đoạn 90 giây tải riêng có thể lệch vài giây (ffmpeg cắt ở khung gần nhất), làm so từng câu bị lệch: một bài tiếng Anh
   ("Time isn't going anywhere", TEDxRoma) bị loại với WER 0,97. Sửa: nghe cả đoạn 90 giây một lần, so với toàn bộ phụ đề trong khoảng đó.
   Chạy lại thì bài đó được nhận, còn bài tiếng Ý vẫn bị loại đúng.

**Phát hiện: rất ít video giọng Việt có phụ đề EN do người làm.** Nhiều từ khoá TEDx Việt Nam (TEDxSaigon, TEDxFPTUniversity...) có 0 video
đủ điều kiện; phần lớn chỉ có phụ đề tự động của YouTube.

### Đợt 13b: tự gán nhãn (pseudo-labeling) cho giọng Việt

**Vì sao làm.** Chỉ dùng video có phụ đề người làm thì giọng Việt khó đạt mục tiêu. Kế hoạch ban đầu của đồ án đã có hướng "tự gán nhãn"
(cách distil-whisper được làm): dùng model mạnh để chép lời làm nhãn cho video không có phụ đề.

**Cách làm** (`collect_pseudo.py`, `pseudo_label.py`; dữ liệu ở thư mục **riêng** `dataset/ted_accent_whisper_label/`, tách khỏi dữ liệu
phụ đề người làm ở `dataset/ted_accent/`):

| Bước | Làm gì | Vì sao |
|---|---|---|
| Kiểm tra ngôn ngữ | chỉ nhận video mà phụ đề tự động YouTube có `en-orig` | YouTube chỉ tạo `<ngôn ngữ>-orig` cho đúng ngôn ngữ nghe được trong âm thanh; kiểm được trước khi tải |
| Gán nhãn | Whisper **large-v3** (fp16, GPU) chép lời cả bài | model mạnh nhất, chỉ dùng tạo dữ liệu, không vào app |
| Lọc 1: đồng thuận | giữ đoạn mà lời large-v3 và phụ đề tự động trong cùng khoảng thời gian lệch nhau ≤ 20% | hai hệ thống độc lập cùng nghe ra một lời thì nhãn đáng tin hơn |
| Lọc 2: vòng lặp | bỏ đoạn có một cụm 2–5 từ lặp từ 3 lần trở lên | xem kết quả kiểm chứng bên dưới |
| Phạm vi | chỉ vào tập **train**; dev/test luôn lấy từ dữ liệu phụ đề người làm | số đo vẫn trung thực |

**Kiểm chứng chất lượng nhãn trước khi dùng** (12 bài giọng Việt có phụ đề người làm, chạy đúng quy trình trên rồi so với phụ đề người làm):

| Phép so | WER | Thay | Xoá | Chèn |
|---|---|---|---|---|
| Từng đoạn: đoạn **giữ** / đoạn **bỏ** | 19,53% / 28,27% | | | |
| Cả bài, mọi đoạn large-v3 | 15,79% | 610 từ | 388 từ | **1.989 từ** |
| Cả bài, chỉ đoạn **giữ** | 14,55% | **2,90%** | 5,96% | 5,69% |

![Hình 14. Đợt 13b: thành phần lỗi của nhãn Whisper large-v3 trước và sau bộ lọc.](bao_cao/hinh/10_nhan_whisper.png)


Đọc kết quả, theo từng bước kiểm tra:
1. Lúc đầu nghi con số 19,5% bị thổi phồng do ranh giới đoạn của large-v3 không trùng ranh giới dòng phụ đề, nên so cả bài. Cả bài vẫn 15,8%,
   phần lớn là **chèn**.
2. Đếm các từ bị "chèn" thì thấy **large-v3 bịa chữ thật**, đúng những kiểu điển hình của Whisper khi chép đoạn dài: vòng lặp ("I want to thank
   all of you for joining us today" lặp khoảng 30 lần, "self awareness" 74 lần), câu bịa lúc có nhạc/vỗ tay (cả tiếng Tây Ban Nha), câu kết kiểu
   video YouTube ("I'll see you next time").
3. **Bộ lọc đồng thuận loại được 58/62 đoạn có vòng lặp** (94%), vì phụ đề tự động không lặp theo. Bộ lọc vòng lặp được thêm để loại nốt 4 đoạn
   còn sót.
4. Trên các đoạn được giữ, **lỗi nghe nhầm (thay từ) chỉ 2,90%**, ngang Whisper small.en trên giọng Việt (3,36%, đợt 11). Xoá và chèn gần bằng
   nhau (khoảng 6% mỗi loại), là dấu hiệu của lệch ranh giới giữa hai cách chia đoạn, chưa chắc là lỗi nhãn.

**Quyết định:** dùng nhãn tự gán cho train, với cả hai bộ lọc. Đổi lại, chỉ khoảng 30% số đoạn được giữ (96/315 trên bộ kiểm chứng), nên mỗi
video cho ít dữ liệu hơn video có phụ đề người làm. Bài nhãn máy vẫn chờ người nghe xác nhận giọng như mọi bài khác.

**Kết quả người nghe xác nhận giọng (đợt 2 + 3)**, quy ước `v` = đúng giọng đoán, `x` = không phải giọng đó, giọng thật lấy từ ghi chú nếu
có (`apply_review_v2.py`):

| Giọng đoán | Nguồn nhãn | Đúng (`v`) | Sai (`x`) | Tỉ lệ đúng |
|---|---|---|---|---|
| Nhật | phụ đề người làm | 35 | 44 | **44%** |
| Việt Nam | phụ đề người làm | 53 | 34 | 61% |
| Việt Nam | nhãn Whisper | 114 | 40 | 74% |
| Ý | phụ đề người làm | 6 | 1 | 86% |

![Hình 15. Tỉ lệ máy đoán đúng giọng, theo kết quả người nghe xác nhận (vòng 1 và đợt 2–3).](bao_cao/hinh/11_xac_nhan_giong.png)


- Giọng Nhật sai nhiều nhất: người nói ở TEDxTokyo/TEDxKyoto thường là người nước ngoài sống ở Nhật; danh sách còn có cả Jensen Huang, Tim Cook.
- Với giọng Việt, để đỡ công nghe, người làm đề tài đặt quy tắc: tên người nói trong tiêu đề là tên Việt thì nhận là giọng Việt
  (`label_vn_names.py`: tên có dấu tiếng Việt, hoặc gồm họ Việt và toàn âm tiết tên Việt). Tên lai Anh–Việt (Tony Nguyen, Nicole Nguyen),
  không có họ Việt, hoặc không thấy tên thì người làm đề tài tự nghe. Tên Việt mà sự kiện ở nước ngoài thì có ghi chú cảnh báo, vì có thể là
  người Việt lớn lên ở nước ngoài, nói giọng bản xứ.
- Bước gán nhãn Whisper được sửa để bỏ qua video người nghe đã loại, đỡ tốn GPU.

**Dừng thu thập đợt 2** (quyết định của người làm đề tài) khi đã có **161 bài phụ đề người làm dùng được, 30,5 giờ** (lúc train C3: 4 giờ), cộng
114 bài nhãn Whisper giọng Việt. 103 bài đã tải nhưng chưa nghe (Việt 22, Nhật 27, châu Phi 54) không được dùng.

### Đợt 14 (27/12): C4, train lại Zipformer trên dữ liệu mở rộng

**Vì sao.** Đợt 12 kết luận cách train C3 đã đúng, thứ còn thiếu là dữ liệu. C4 kiểm tra đúng điều đó: **cùng công thức với C3, chỉ đổi dữ liệu.**

| Thành phần | C4 | Vì sao |
|---|---|---|
| Dữ liệu train | phụ đề người làm (cũ + mới) + nhãn Whisper đã xác nhận giọng; vẫn lọc câu có phụ đề lệch (WER > 0,3) | chỉ đổi lượng dữ liệu |
| Giới hạn phút mỗi giọng | **bỏ** (C3: 41,4 phút) | giới hạn ở C3 có lý do là dữ liệu ít; giữ nó thì phải bỏ gần hết dữ liệu mới. Ảnh hưởng tới các giọng ít dữ liệu được đo riêng từng giọng |
| Chia tập | **giữ nguyên dev/test cũ**; mỗi giọng có từ 6 bài mới thì thêm 1 dev, 2 test (chỉ bài phụ đề người làm); nhãn Whisper chỉ vào train | so được với kết quả trước; tập test lớn hơn |
| Đo | trên cùng dev v2: Zipformer gốc + AGC, C3, C4; kiểm tra không quên giọng chuẩn trên PhoST | so trực tiếp |

Chạy tự động bằng `run_c4_pipeline.py --all`, sau khi gán nhãn Whisper xong.

**Thí nghiệm đối chứng về giá trị của bước người kiểm chứng (quyết định của người làm đề tài).** C4 được train **trước** khi người kiểm chứng
chất lượng dữ liệu: C4 chỉ có bước xác nhận giọng, chưa qua các điểm #2–#6 ở mục 3b. Sau khi người kiểm chứng xong và dữ liệu được sửa theo kết
quả kiểm chứng, train lại đúng công thức đó thành **C5**. So C4 với C5 trên cùng tập dev cho biết công sức kiểm chứng của người đóng góp bao
nhiêu vào kết quả. Đổi lại, phải train thêm một lần.

**Tiến độ và sự cố (27/12).** Gán nhãn Whisper xong lúc 05:15. Chia tập v2, chấm phụ đề train và tạo tài liệu kiểm chứng xong lúc 05:36.
Tập train gồm 132 bài phụ đề người làm và 114 bài nhãn Whisper (Vietnam thêm 94,4 phút). Bước tạo đặc trưng fbank (stage1) **lỗi lúc 05:42**:
lhotse báo `AssertionError: Trimmed cut has supervisions with different channels`.

- *Nguyên nhân:* đã kiểm tra, mọi file `audio.wav` đều mono 16 kHz. Lỗi đến từ 5 câu kết thúc **trễ hơn độ dài audio** 0,1–0,7 s (2 câu phụ đề người
  làm, 3 câu nhãn Whisper). lhotse cắt ra đoạn không còn câu nào, nên phép kiểm tra "một kênh" thất bại. Ngoài ra có 8 câu chồng thời gian lên câu
  trước (1 câu người làm, 7 câu Whisper).
- *Sửa:* `prep_ted.py` cắt đuôi câu về đúng độ dài audio và bỏ câu chồng lên câu trước. Đây cũng chính là loại lỗi dữ liệu mà điểm kiểm chứng
  #3/#5 nhắm tới, nhưng lần này máy tự phát hiện được nhờ lỗi khi chạy.
- Chạy lại phần train lúc 14:54. Mất khoảng 9 giờ vì không có ai theo dõi khi chuỗi dừng; đã thêm thông báo khi gặp lỗi. Lần chạy lại
  này, bộ điều phối bị tắt theo phiên lệnh đã khởi động nó (container vẫn chạy xong stage1). Đã chạy lại với `--skip-stage1`, khởi động
  tách hẳn khỏi phiên lệnh. Train C4 bắt đầu lúc 15:05.

![Hình 16. Đợt 14: số phút train của C4 theo giọng.](bao_cao/hinh/12_du_lieu_C4.png)

![Hình 17. Ảnh chụp trang tài liệu kiểm chứng dataset (dataset/ted_accent/_review/kiem_chung.html), dùng cùng file training/ted_accent/kiem_chung_dataset.xlsx.](bao_cao/hinh/17_trang_kiem_chung.png)

**Phát hiện từ tài liệu kiểm chứng, trước khi người kiểm (điểm #6, rò rỉ người nói).** Máy tách tên người nói từ tiêu đề và đối chiếu giữa các tập:

| Tên người nói | Bài | Vấn đề |
|---|---|---|
| Hoang Huy Nguyen | 1 bài **dev** giọng Việt (`bGlgJ3iCG-w`) + 2 bài **train** nhãn Whisper | **rò rỉ**: model được nghe giọng người này lúc train rồi được chấm trên chính giọng đó |
| Hyeonseo Lee | 1 bài nhãn `korea`, 1 bài nhãn `japan` | nhãn giọng mâu thuẫn (người Triều Tiên; nhãn `japan` nhiều khả năng sai) |
| Bino Vu, Khanh Vy Tran, George Takei, Takaharu Tezuka | 2 bài mỗi người, cùng nằm trong train | không phải rò rỉ (cùng một tập) |

Theo đúng thiết kế đối chứng, C4 vẫn train trên dữ liệu chưa sửa. Khi đo C4 sẽ tính WER giọng Việt hai lần, có và không có bài `bGlgJ3iCG-w`,
để đo riêng ảnh hưởng của rò rỉ. C5 sẽ chuyển 2 bài train của người này ra khỏi train (hoặc đổi bài dev), sau khi người làm đề tài xác nhận.

**Train C4.** 15 epoch, khoảng 5 phút mỗi epoch (cả train mất 75 phút). Loss dev thấp nhất ở **epoch 9** (0,1956), sau đó tăng đều tới 0,2054
ở epoch 15: model bắt đầu học thuộc. Chọn epoch 9. (Loss này đo trên dev v2, không so trực tiếp được với loss của C3.)

![Hình 18. Đợt 14: loss trên tập dev v2 của C4 theo epoch.](bao_cao/hinh/19_C4_loss.png)

**Kết quả trên dev v2** (1.392 câu: dev cũ + 1 bài mới mỗi giọng Ý, Nhật, Việt; cùng cách đo với C1/C3, cùng bật AGC;
`training/runs/asr_accent/C4_so_sanh.json`):

| WER % | Gốc + AGC | C3 (4,0 giờ) | **C4 (20,8 giờ)** | C4 so với C3 |
|---|---|---|---|---|
| **Chung** | 21,66 | 18,73 | **16,51** | **−2,22** (−11,9% tương đối) |
| Hàn | 28,22 | 21,31 | 16,00 | −5,31 |
| Nhật | 26,44 | 22,70 | 18,22 | −4,48 |
| Việt Nam | 22,66 | 18,75 | 14,14 | −4,61 |
| Trung Quốc | 8,24 | 7,76 | 6,00 | −1,76 |
| Ý | 21,29 | 19,34 | 18,21 | −1,13 |
| Anh | 10,82 | 9,87 | 8,86 | −1,01 |
| Mỹ | 21,72 | 19,40 | 18,78 | −0,62 |
| Ấn Độ | 22,39 | 19,91 | 19,31 | −0,60 |
| Châu Phi | 25,44 | 22,04 | 22,17 | +0,13 |
| Nói nhanh > 3 từ/s | 23,08 | 20,36 | 18,43 | −1,93 |

![Hình 19. Đợt 14: WER theo giọng trên dev v2 của Zipformer gốc + AGC, C3 và C4.](bao_cao/hinh/18_C4_so_sanh.png)

**Tách ảnh hưởng của rò rỉ người nói** (đo lại theo từng bài, `C4_theo_bai.json`):

| WER % | C3 | C4 | Chênh |
|---|---|---|---|
| Bài dev bị rò rỉ (`bGlgJ3iCG-w`, người nói có 2 bài trong train) | 19,24 | 13,78 | −5,46 |
| Bài dev giọng Việt còn lại (sạch) | 18,15 | 14,59 | **−3,56** |
| Toàn bộ dev, bỏ bài rò rỉ | 18,67 | 16,79 | **−1,88** |

**Đọc kết quả:**
1. **Thêm dữ liệu là đúng hướng**, khớp kết luận đợt 12: chỉ đổi lượng dữ liệu, WER giảm thêm 2,22 điểm. Giảm nhiều nhất ở Hàn, Việt, Nhật. Việt (523 phút train) và Nhật (281) là hai giọng có
   nhiều dữ liệu mới nhất. Hàn không có bài mới mà vẫn giảm; có thể nhờ giọng Nhật, Việt có nét gần giọng Hàn và nhờ
   nhiều giờ hơn nói chung.
2. **Giọng ít dữ liệu gần như đứng yên:** châu Phi (18 phút) +0,13, Ấn (28 phút) −0,60. Muốn cải thiện các giọng này phải thêm dữ liệu cho
   chính chúng.
3. **Rò rỉ có làm số đẹp hơn, nhưng không đổi kết luận.** Bài bị rò rỉ giảm 5,46 điểm, bài sạch giảm 3,56; chênh khoảng 2 điểm là phần "được
   lợi" do model đã nghe người nói đó. Bỏ hẳn bài này, C4 vẫn hơn C3 1,88 điểm. Đây là con số đo được đầu tiên về giá trị của điểm kiểm chứng
   #6: không kiểm thì WER giọng Việt bị báo tốt hơn thực tế khoảng 0,45 điểm (14,14 so với 14,59).
4. **Không quên giọng chuẩn:** PhoST dev (31 bài, nghe nguyên bài như app) C3 14,59% → C4 14,76% (+0,17; thay từ 8,90 → 9,25, xoá 3,83 → 3,57).
   Vẫn tốt hơn bản gốc (15,42%). Mức tăng nhỏ, cùng cỡ dao động giữa các bản; theo dõi lại ở C5.

**Quyết định: đưa C4 vào app.** Bản C4 ở `pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c4`; `pick_asr("auto")` ưu tiên C4, rồi
C3, rồi bản gốc. C3 vẫn giữ để so (`--asr ted_c3`). Test pipeline A qua 40/40. Lưu ý: số trên là dev; tập test chỉ chạy một lần cho cấu hình
cuối (sau C5).

**Bước tiếp:** người làm đề tài kiểm chứng #2–#6 (`kiem_chung_dataset.xlsx`), sửa dữ liệu theo kết quả (trước hết là rò rỉ người nói và nhãn
giọng mâu thuẫn), train **C5** đúng công thức C4, so C4 với C5 để đo giá trị của bước người kiểm chứng.

### Đợt 15 (28/12): đóng gói thành app chạy ngay

**Vì sao.** Người làm đề tài muốn gửi app cho người khác: tải thư mục về là dùng được, không cài Python, .NET hay Node, và nhẹ nhất có thể.

**Cách làm** (`packaging/build_app.py`, ra thư mục `../App dịch ngôn ngữ thời gian thực`):
- Electron (giao diện) chỉ giữ ngôn ngữ Anh và Việt; backend .NET tự chứa, một file; Python 3.10 nhúng.
- Chỉ cài thư viện engine thật sự dùng, ghim đúng phiên bản đang chạy tốt. **Bỏ torch, scipy, sympy**: scipy chỉ dùng khi đọc file
  .wav có tần số khác 16 kHz (app thu âm thanh hệ thống bằng soxr); sympy chỉ dùng trong công cụ phân tích model của onnxruntime.
- **Bỏ transformers (97 MB)**: thay bộ tách từ Marian bằng bản gọn chỉ dùng sentencepiece (`engine/marian_tok.py`). Kiểm trên toàn bộ IWSLT
  dev + test (2.826 câu nguồn, 2.824 câu đích, 2.826 câu giải mã, kèm câu khó: chữ hoa, ký tự lạ, emoji): **0 chỗ lệch** so với transformers
  (`packaging/check_marian_tok.py`). Máy có transformers thì vẫn dùng transformers.
- **Chỉ đưa model cấu hình mặc định dùng tới**, ba engine dùng chung một thư mục (biến `TRANSLATOR_MODELS_DIR`): Marian E7, Zipformer C4,
  đặt dấu câu INT8, Silero VAD, Whisper small.en, OCR en_PP-OCRv5. Bản phát triển giữ ba bản Marian và hai bản Whisper; bản app một bản mỗi loại.
- Glossary G3 tự nạp ở lần mở đầu.

**Kết quả: 1.378 MB** (model 622, Python 466, Electron khoảng 240, backend 49). Chạy thử trên chính bản đóng gói, đường dẫn có dấu tiếng Việt:
cả ba engine sẵn sàng sau 6–9 s; C dịch 40 s âm thanh TED trong 13 s; B dịch ảnh phụ đề khó trong 0,8 s; A ra 14 câu chốt qua Whisper và mở
được thu âm thanh loa; Whisper nạp được khi không có mạng; bấm đóng thì backend và cả ba engine tắt hết.

**Hai lỗi tìm ra khi đóng gói, và cách sửa:**
1. *Engine C treo vĩnh viễn khi nạp Whisper.* Dùng faulthandler in vị trí treo: nạp DLL của numpy (OpenBLAS) lần đầu ở **luồng phụ** trong khi
   luồng chính đang chặn đọc pipe stdin. Trên Windows, phần khởi tạo DLL hỏi trạng thái stdin và phải chờ lệnh đọc kia. Bản phát triển không
   gặp vì transformers tình cờ nạp numpy ở luồng chính từ trước; bỏ transformers thì lộ ra. Sửa: mọi `engine_server.py` nạp trước ở luồng
   chính các thư viện có DLL mà chỉ luồng phụ dùng (`preload(...)`).
2. *Thoát app để lại ba tiến trình Python chạy ngầm.* `kill()` của Electron chỉ tắt backend; sửa bằng tắt cả cây tiến trình (`taskkill /T`).

**Đã thử, chưa dùng:** Whisper small.en lưu sẵn dạng INT8 (241 MB thay vì 464 MB, lúc chạy app vốn đã đổi sang INT8). Hai bản làm tròn từ hai
nguồn khác nhau (fp32 gốc và fp16), nên cần đo WER trên dev trước khi dùng; phép đo bị dừng theo yêu cầu, bản INT8 giữ ở `packaging/_cache`.

### Đợt 16 (28/12): lựa chọn Zipformer, beam cho người dùng, và giả lập máy yếu

**Vì sao.** Đợt 4 đo được bản chốt ở 5% câu chậm nhất (p95) trễ tới 6 s. Người làm đề tài muốn cho người dùng chọn beam (1/3/4) và
Zipformer nhỏ. Trước khi đưa vào app, đo xem các lựa chọn đó có thật sự nhanh hơn không, và mất bao nhiêu chất lượng.

**Cách làm.** 5 bài PhoST dev, **chạy thời gian thực**, máy không làm gì khác (`training/runs/A_tre_beam.log`). Rồi **giả lập máy yếu**:
giới hạn tiến trình chỉ dùng 4 luồng CPU (như laptop 2 nhân 4 luồng, `A_may_yeu.log`).

| Cấu hình | Máy 12 luồng: chốt p50 / p95 | Máy 4 luồng: chốt p50 / p95 | WER bản tạm | BLEU |
|---|---|---|---|---|
| **C4 + Whisper small.en beam 3 (mặc định)** | 1,76 / 2,40 s | 3,92 / 6,41 s | 14,54% | 35,95 |
| C4 + beam 1 | 1,73 / 2,76 s | 3,33 / 6,15 s | 14,54% | 35,22 |
| C4 + beam 4 | 1,72 / 2,31 s | | 14,54% | 36,03 |
| Zipformer 20M + beam 1 | 1,65 / 2,10 s | 3,37 / 5,28 s | 20,37% | 34,04 |
| **C4 + Whisper base.en beam 3** | | **1,32 / 2,22 s** | 14,54% | 34,21 |

**Kết luận:**
1. Trên máy mạnh không có vấn đề độ trễ; con số 6 s ở đợt 4 xuất hiện lại **trên máy yếu**.
2. **Whisper mới là thứ chiếm thời gian**, không phải beam hay Zipformer: thời gian Whisper mỗi câu gần như không đổi theo beam. Đổi sang
   **base.en** nhanh gần **gấp 3** trên máy yếu (p95 6,4 → 2,2 s), giữ nguyên Zipformer C4 nên bản tạm và phần cải thiện giọng không đổi; đổi lại
   BLEU −1,7.
3. Beam 1 giúp ít (p50 −0,6 s trên máy yếu), BLEU −0,7. Beam 4 không hơn beam 3.
4. Zipformer 20M làm bản tạm kém hẳn (WER 14,5 → 20,4%) và mất phần đã học giọng Việt, Nhật, Hàn, đổi lại p95 nhanh hơn khoảng 1 s.

Lựa chọn beam 1/3/4 và Zipformer lớn/nhỏ đã có trong giao diện (tab Cài đặt); bộ lựa chọn cuối do người làm đề tài chốt theo bảng trên.

### Đợt 17 (28/12): glossary theo chủ đề và khung chat ngữ cảnh

**Vì sao.** Một glossary lớn áp cho mọi video có hai vấn đề: thiếu thuật ngữ chuyên ngành (đua xe, esports, y tế...), và từ nhiều nghĩa bị ép
sai nghĩa ("set" là "chuyền hai" khi xem bóng chuyền nhưng là "đặt" ở chỗ khác; "Visa" là thẻ thanh toán hay "thị thực"). Ý tưởng của người làm
đề tài: một glossary **chung** luôn bật (tên người, địa danh, thương hiệu), và glossary **theo chủ đề** chỉ bật khi cần; người dùng gõ ngữ
cảnh vào một khung chat nhỏ, một model đọc và bật đúng chủ đề.

**Thiết kế:**
- **Cây chủ đề** (`glossary/topics.json`): 13 chủ đề lớn chia thành 38 chủ đề nhỏ (thể thao: bóng đá, bóng rổ, bóng chuyền, quần vợt, cầu lông,
  võ thuật, golf; đua xe: F1, MotoGP; esports: MOBA, bắn súng; gaming/livestream; AI; sản phẩm công nghệ; tài chính; kinh doanh; giải trí;
  chính trị; y tế & khoa học; giáo dục; đời sống). G3 được tách thành **chung** (934 mục) và chủ đề **AI, Internet** (168 mục), không mất mục
  nào; 37 chủ đề còn lại soạn mới, mỗi chủ đề 32–57 mục.
- **Bộ chọn chủ đề** (lựa chọn của người làm đề tài: kết hợp; `pipeline_a/engine/topics.py`): từ khoá Việt + Anh trước (so không dấu, theo
  ranh giới từ, nhận số nhiều tiếng Anh); không khớp thì model embedding đa ngôn ngữ **paraphrase-multilingual-MiniLM-L12-v2** (lượng tử INT8:
  113 MB, độ giống cosine với bản fp32 0,986–0,993) so nghĩa câu với từng chủ đề.
- **Trong app:** cơ sở dữ liệu glossary có cột chủ đề (CSDL cũ tự chuyển, mọi mục cũ vào "chung"); engine chỉ nhận chung + chủ đề đang bật,
  trùng tên thì mục của chủ đề thắng; khung "Bạn đang xem gì?" ở đầu ba tab dịch, chip bật/tắt từng chủ đề; tab Thuật ngữ lọc theo chủ đề.
  Model ngữ cảnh chỉ chạy một lần khi gửi câu ngữ cảnh, không chạy cho từng câu dịch.

**Yêu cầu "đạt" cho mỗi chủ đề nhỏ, đặt trước khi chạy** (`glossary/check_topics.py`):

| | Yêu cầu |
|---|---|
| R1 | ≥ 30 mục đạt (qua R2 và R5) |
| R2 | ra đúng thuật ngữ: dịch câu mẫu bằng Marian E7 + glossary (cách áp "dịch thường trước" của app), bản dịch phải chứa vế phải |
| R3 | không mâu thuẫn với glossary chung, trừ từ nhiều nghĩa được khai báo ghi đè có chủ đích |
| R4 | ≥ 5/6 câu ngữ cảnh thử chọn đúng chủ đề |
| R5 | không gây hại, như G3 (đợt 10): trên câu thật trong PhoMT phần Marian chưa học, mục làm chrF++ trung bình giảm quá 1 điểm (≥ 3 câu) là có hại |

R5 được thêm sau khi nhận ra rủi ro: với cách áp "dịch thường trước", mục "set → chuyền hai" sẽ ép chữ "chuyền hai" vào câu "we need to set a goal"
của bình luận viên, đúng lỗi G0 từng mắc.

**Các vòng lặp (tối đa 20):**

| Vòng | Thay đổi | Kết quả |
|---|---|---|
| 1 | bản soạn đầu, chỉ từ khoá | 32/38 chủ đề đạt R1/R3/R4; câu thử chọn đúng 215/228; câu ngoài chủ đề không bật nhầm 6/6 |
| 2 | từ khoá nhận số nhiều; bỏ từ khoá quá chung ("lecture", "course"); khai báo 3 từ nhiều nghĩa (outlook, MVP, visa); bỏ "CFO" khỏi báo cáo tài chính | 38/38 đạt R1/R3/R4; 227/228 |
| 3 | model embedding: đại diện chủ đề bằng "mẫu" theo từng từ khoá + cả đoạn mô tả (top-1 chỉ embedding: 166 → 198/228); ngưỡng 0,48 theo phân bố điểm (câu ngoài chủ đề cao nhất 0,46); chạy đủ R2 + R5 trên 2.585 mục | R2 hầu hết đạt, nhưng **rất nhiều mục có hại theo R5**; chung có 1 mục có hại ("Mekong") |
| 4 | bỏ 424 mục có hại, viết lại 7 mục y tế theo cách nói thường ("bệnh tiểu đường", "cơn đau tim"...), thêm 84 mục mới | 20/38 đạt (nhiều chủ đề tụt dưới 30 mục; một số mục thêm mới lại chính là mục từng có hại) |
| 5 | chặn vĩnh viễn mọi mục **đã từng** bị đánh giá có hại (418+), bỏ 27, thêm 118; chung bỏ "Mekong", giữ "Mekong Delta" | 26/38; **chung sạch** (907 mục tiếng Anh, 0 mục có hại) |
| 6 | bỏ thêm 20 mục có hại, bổ sung golf và các chủ đề còn thiếu | **38/38 chủ đề đạt cả 5 yêu cầu** |

Ngoại lệ có chủ đích duy nhất ở R5: "cardiac arrest → ngừng tim" bị chấm có hại vì bản tham chiếu PhoMT dịch là "cơn đau tim", mà như vậy là
sai về y khoa (đau tim là nhồi máu cơ tim, khác ngừng tim), nên giữ và ghi vào `keep_despite_r5`.

**Một hạn chế của R5 cần nói rõ:** trong 1.413 mục chủ đề, chỉ **839 mục (59%)** có từ 3 câu PhoMT trở lên để đánh giá; 389 mục không có câu
nào chứa thuật ngữ và 185 mục chỉ có 1–2 câu. 574 mục này "đạt R5" vì **không đủ bằng chứng để kết luận là có hại**, chứ không phải đã được chứng
minh là an toàn (nhiều thuật ngữ chuyên sâu như tên chiêu esports hiếm khi xuất hiện trong phụ đề TED/PhoMT).

**Lưu ý phương pháp:** 6 câu thử mỗi chủ đề đã được dùng để chỉnh từ khoá và ngưỡng, nên là **tập dev**. Số báo cáo trung thực phải lấy từ các
bộ câu thử **giữ kín**, viết trước khi chạy và không dùng để chỉnh.

**Bộ chọn chủ đề: đo trên tập giữ kín lần 1 và sửa (vòng 7).**

1. Tập giữ kín 1 (`glossary/topics_test_heldout.json`, 76 câu thuộc chủ đề + 8 câu ngoài chủ đề), dùng **một lần**: chọn đúng chủ đề nhỏ chỉ
   **41/76 (54%)**, đúng chủ đề lớn 45/76; nhánh từ khoá đúng 38/42, embedding 3/3, **31 câu không chọn được gì**; 8/8 câu ngoài chủ đề không bật
   nhầm. So với 227/228 trên dev, đây là dấu hiệu rõ của **quá khớp vào dev**: câu thật hay chỉ nhắc tên riêng ("xem Knicks gặp Heat") mà
   không có từ khoá chung nào.
2. Thử hạ ngưỡng embedding (0,36–0,46) trên dev + một tập **dev 2** mới (`topics_dev2.json`, 38 + 20 câu): số câu ngoài chủ đề bị bật nhầm tăng
   từ 4 lên 15/26, nên **giữ ngưỡng 0,48**.
3. Dev 2 lộ một lỗi: từ khoá so **không dấu** gây trùng nghĩa ("ma lúc" khớp "mã lực", "sống" khớp "song"). Sửa: câu có dấu thì so với từ
   khoá có dấu, câu không dấu mới so bỏ dấu; đuôi số nhiều chỉ áp cho từ khoá tiếng Anh.
4. Vòng 7 (`glossary/_round7_entities.py`): thêm **396 tên riêng** (cầu thủ, đội, giải, tay đua, sản phẩm, ca sĩ, tổ chức...) vào trường
   `entities` của từng chủ đề. Tên riêng **chỉ dùng để khớp từ khoá, không làm mẫu embedding**: lần thử đầu cho chúng vào mẫu embedding thì câu
   đời thường "đi chợ Tết cùng mẹ" bị bật nhầm "làm đẹp" và dev tụt. Bỏ các từ quá chung dễ bật nhầm ("go", "heat", "spa", "review", "tướng"
   (vì "thủ tướng"), "swift" (vì Taylor Swift), "Ba Lan"...).

| Tập | Vai trò | Chọn đúng | Câu ngoài chủ đề bị bật nhầm |
|---|---|---|---|
| dev (6 câu × 38) | chỉnh | 227/228 | 0/6 |
| dev 2 | chỉnh lại sau giữ kín 1 | 12/38 → **36/38** (sau vòng 7) | 2/20 |
| giữ kín 1 | đo một lần, trước vòng 7 | 41/76 (54%) | 0/8 |
| **giữ kín 2** (`topics_test2.json`) | viết sau vòng 7, đo **một lần** | **65/73 (89%)** | **0/14** |

Tập giữ kín 2 có 76 + 15 câu; kiểm tra sau khi chạy thấy 4 câu trùng với tập cũ (3 câu thuộc chủ đề đều đúng, 1 câu ngoài chủ đề không bật
nhầm), nên số trong bảng đã **bỏ 4 câu đó** (tính cả thì 68/76, 0/15). 8 câu sai còn lại đều là kiểu "mô tả kỹ thuật không có từ khoá":
"pick and roll", "cú trái tay một tay", "gậy driver", "P/E ratio", "Pythagorean theorem", "lịch tập ngực vai tay sau", "Samsung announces
Galaxy Z Fold" (không chọn gì), và "G20 summit" bị chọn sang tổ chức quốc tế + quản trị thay vì ngoại giao. Kết luận: bộ chọn **thận trọng** (thà
không bật còn hơn bật nhầm, người dùng vẫn bật tay bằng chip được); điểm yếu là các câu kỹ thuật thuần, cần thêm từ khoá kỹ thuật hoặc model
embedding tốt hơn.

**Có làm dịch chậm đi không?** (`glossary/bench_latency.py`, chạy một mình, Marian E7 CPU, 388 câu PhoMT **có chứa** thuật ngữ của chủ đề, tức
trường hợp xấu nhất):

| Cấu hình | Thời gian dịch/câu | Câu phải dịch lại lần hai |
|---|---|---|
| chỉ glossary chung | 105 ms | 2% |
| chung + chủ đề đang bật | 164 ms | 64% |

- Bộ chọn chủ đề chạy **một lần khi gửi câu ngữ cảnh** (đo: từ khoá 0,5 ms; embedding lần đầu 4,2 s vì phải tải model và tính mẫu cho mọi từ khoá, các lần sau 3 ms), không
  chạy theo từng câu dịch. Vì 4,2 s lần đầu sẽ làm luồng đọc lệnh của engine đứng, model được **nạp ngầm ngay khi mở engine** (DLL onnxruntime
  nạp trước ở luồng chính, tránh lỗi treo khi nạp DLL trong luồng phụ ở đợt 15).
- Phần chậm thêm (+59 ms) chỉ xảy ra với câu **có** thuật ngữ mà bản dịch thường chưa ra đúng, vì cách "dịch thường trước" phải dịch lại lần hai
  có giữ chỗ. Câu không chứa thuật ngữ chủ đề thì gần như không đổi. So với độ trễ bản chốt khoảng 1,7 s (đợt 16), +59 ms là khoảng 3%.
- 64% câu phải dịch lại cho thấy Marian thường **không tự ra** thuật ngữ chuyên ngành, tức là glossary chủ đề thật sự có tác dụng.

**Thử trên app đóng gói** (build lại: 1.499 MB, tăng 121 MB vì model MiniLM; ba engine chạy bằng Python nhúng: C 0,6 s, B 1,2 s, A 4,6 s).
Gọi thẳng backend: `/api/topics` trả 38 chủ đề, CSDL mới nạp 933 mục chung và 41 mục F1; gửi "đang xem Verstappen chạy ở Suzuka" thì bật F1 (từ
khoá "verstappen", "suzuka"), "xem Knicks gặp Heat" bật bóng rổ (67 ms), "review phim Mai" bật phim ảnh (13 ms), "kể chuyện ma lúc nửa đêm"
không bật gì; "Tắt hết" về rỗng.

Lần thử đầu bắt được **một lỗi tranh chấp luồng**: gửi câu cần embedding ngay khi engine vừa sẵn sàng thì luồng nạp ngầm đã gán phiên ONNX nhưng
chưa nạp tokenizer, lệnh classify tưởng đã nạp xong nên lỗi; engine lại không trả lời nên backend chờ hết 20 s rồi báo 504. Sửa: nạp trong một khoá
riêng, chỉ đánh dấu "đã nạp" khi mọi thứ xong; lỗi trong classify vẫn trả lời đúng mã yêu cầu. Thử lại: câu gửi sớm chờ nạp xong rồi trả lời
(4,25 s), không còn 504; dev vẫn 227/228.

### Đợt 18 (28/12): đánh giá lại dịch có ngữ cảnh (E9) bằng độ nhất quán xưng hô

**Vì sao.** Lần đo E9 trước (mục 7.6) chỉ dùng COMET, mà COMET chấm từng câu riêng lẻ nên không thấy được lỗi xưng hô đổi qua lại giữa các câu
("quý vị" câu này, "các bạn" câu sau), tức là đúng thứ ngữ cảnh có thể giúp. Đây cũng là chức năng "dịch có ngữ cảnh" người làm đề tài muốn thêm.

**Cách làm** (`training/scripts/context_consistency.py`): 78 bài TED theo giọng có phụ đề Việt người làm, Marian **chưa học** (8.630 câu); câu
nguồn là phụ đề EN người làm để chỉ đo khâu dịch. Với các câu EN có "you/your", lấy cách gọi trong bản dịch (quý vị / các bạn / mọi người / bạn /
anh / chị / em) và đếm số lần câu sau gọi khác câu trước trong cùng bài, tính trên 100 cặp liền nhau (thấp hơn = nhất quán hơn); tương tự với
ngôi 1 ("I/me": tôi / mình / tớ / em / ta). Kèm chrF++ và COMET để chắc không làm hỏng từng câu. Bản dịch người làm cũng được đo, làm mốc.

| Cấu hình | Đổi xưng hô ngôi 2 /100 cặp | Đổi ngôi 1 /100 cặp | chrF++ | COMET |
|---|---|---|---|---|
| E7 (đang dùng, không ngữ cảnh) | 39,88 | 4,59 | 54,04 | 83,68 |
| E9, đưa câu trước làm ngữ cảnh | **28,71** | 5,02 | 53,85 | 83,67 |
| E9, ngữ cảnh rỗng | 29,00 | 5,22 | 53,83 | 83,69 |
| Người dịch (mốc) | 25,30 | 8,23 | | |

**Kết luận.** E9 đổi xưng hô ngôi 2 ít hơn E7 rõ rệt (39,9 → 28,7, gần mức người dịch 25,3), nhưng E9 **không có** ngữ cảnh cũng gần như vậy
(29,0). Như vậy phần nhất quán hơn đến từ **chính model E9** (có thể do train trên dữ liệu ghép câu nên quen giữ một cách gọi), còn việc đưa
câu trước vào lúc dịch chỉ giúp thêm 0,3 lần/100 cặp, nằm trong mức dao động. Ngôi 1 vốn đã ít đổi (người dịch còn đổi nhiều hơn vì đổi có chủ
đích). chrF++ và COMET của ba cấu hình chênh dưới 0,2, không đáng kể. **Quyết định:** không thêm chế độ "dịch kèm câu trước" vào app (phải giữ
câu trước, dịch dài hơn mà không có lợi). Có thể cân nhắc thay E7 bằng E9 (dùng ngữ cảnh rỗng) để xưng hô nhất quán hơn, nhưng cần đo lại E9 trên
IWSLT/PhoMT và câu dở dang của bản tạm trước khi đổi. Cách "dịch có ngữ cảnh" đáng giữ là ngữ cảnh do **người dùng** gõ để chọn glossary
(đợt 17).

### Đợt 19 (29/12): sửa lỗi khi chạy app trên máy khác

**Vì sao.** Người dùng thử app (bạn của người làm đề tài) báo lại một danh sách lỗi. Nhóm xếp thứ tự theo mức ảnh hưởng: lỗi làm app không chạy
được trên máy người khác làm trước, lỗi tiện dụng làm sau.

| # | Lỗi | Nguyên nhân | Sửa | Kiểm chứng |
|---|---|---|---|---|
| 1 | Đặt app trong thư mục có dấu ("App dịch ngôn ngữ thời gian thực") thì cả 3 engine sập | Thư viện C++ (sentencepiece, CTranslate2, sherpa-onnx) mở file bằng đường dẫn kiểu `char*`, Windows hiểu theo bảng mã ANSI của máy (1252/1258), chữ ngoài bảng mã thì không mở được. Máy phát triển bật "Unicode UTF-8" (code page 65001) nên **không bao giờ thấy lỗi** | sentencepiece đọc file bằng Python rồi nạp từ bytes; thư mục model đổi sang đường dẫn ASCII (`engine/safepath.py`): tên ngắn 8.3 nếu ổ đĩa bật, không thì directory junction ở `C:\Users\Public\TranslatorApp\links\<mã>` (không cần quyền admin) | Ổ F: tắt tên 8.3, junction được dùng; mọi đường dẫn đưa vào thư viện C++ là ASCII; cả 3 engine chạy từ thư mục có dấu. **Chưa thử được trên máy không bật UTF-8** (phải đổi cài đặt Windows của máy phát triển); HUONG_DAN ghi thêm cách dự phòng (giải nén vào thư mục không dấu) |
| 10 | Thiếu file model thì engine sập 5 lần rồi mới dừng, thông báo khó hiểu | Không kiểm tra trước khi nạp | `engine/modelcheck.py`: kiểm tra file bắt buộc của cấu hình đang dùng, thiếu thì báo đúng tên file và thoát mã 3; backend thấy mã 3 hoặc sự kiện `fatal` thì dừng thử lại ngay | Chạy 3 engine với thư mục model rỗng: cả 3 thoát mã 3, báo đúng "models\silero_vad.onnx", "models\ocr\en_v5\rec.onnx", "models\opus-mt-en-vi-ct2\model.bin"... |
| 9 | Lỗi trên máy khác chỉ thấy bản rút gọn trên giao diện | Log chỉ ra console (bản app không có console) | Backend ghi mọi log, gồm stderr đầy đủ của 3 engine, ra `data/logs/backend-<ngày>.log`, giữ 7 file | Bản đóng gói ghi đủ log nạp model của 3 engine. Lần thử đầu log gần như trống vì bản đóng gói đặt mức log "Warning", đã sửa thành "Information" |
| 6 | Port 5050 bị chương trình khác chiếm thì app không chạy; tắt app đột ngột thì backend và engine chạy ngầm | Electron chỉ hỏi `/api/health` (chương trình khác trả 200 cũng bị tưởng là backend); không có cơ chế tự thoát | Thêm `/api/ping` có chữ ký riêng; 5050 bận thì Electron chọn port trống, truyền `--urls` cho backend và URL cho giao diện qua preload. Backend nhận pid của Electron (`TRANSLATOR_PARENT_PID`), Electron mất thì tự tắt cùng 3 engine | Chiếm 5050 bằng server giả trả 200: app tự dùng port 49707, chạy bình thường. Kill riêng tiến trình Electron: sau 1 s không còn TranslatorApi lẫn engine Python nào |
| 7 | Engine sập quá 5 lần thì phải tắt mở cả app | Không có cách khởi động lại riêng | Nút "Khởi động lại engine" dưới thông báo lỗi ở từng tab (`POST /api/engines/{a,b,c}/restart`) | Bấm khởi động lại engine A khi đang chạy: tắt rồi chạy lại về "sẵn sàng", vẫn 3 engine |
| 2 | Mã nguồn ghi cứng đường dẫn Python của máy phát triển | | `"Python": "auto"`: biến `TRANSLATOR_PYTHON`, rồi `.venv` của repo, rồi `python` trong PATH; máy riêng ghi trong `appsettings.Local.json` (không lên git, chặn không lọt vào bản build) | Backend dev chạy đúng Python của máy phát triển qua file Local; bản build không có file Local |

**Whisper lặp chữ khi có nhạc nền (pipeline C).** Pipeline C bật `condition_on_previous_text` (đợt C1: WER 3,63 → 3,50%), mà cách này dễ kẹt
lặp một câu khi gặp nhạc. Không đổi cách giải mã (đã được chọn bằng số đo), chỉ thêm bộ lọc sau (`engine/offline.py`, `RepeatGuard`): bỏ segment
có một cụm 1–4 từ lặp liền ≥ 4 lần chiếm quá nửa segment, hoặc trùng nguyên văn (≥ 3 từ) với một trong 2 segment ngay trước. Câu như "I said no
no no no to that idea..." không bị bỏ.
- *Không gây hại:* 5 bài PhoST dev, bật / tắt bộ lọc cho kết quả **giống hệt** (WER 4,01%, BLEU 30,96, chrF++ 48,93, cùng số câu).
- *Có ích hay không: chưa kiểm chứng được.* Thử ghép 45 s nhạc tổng hợp (hợp âm, trống, giai điệu) vào giữa một bài và 30 s lời có nhạc nền:
  Whisper **không** bịa hay lặp chữ (VAD đã bỏ đoạn nhạc không lời), bộ lọc không phải bỏ segment nào. Nhạc tổng hợp quá đơn giản so với nhạc
  thật; cần video thật hay bị lặp để đo.

**Thử Whisper trên GPU (không đưa vào app).** Câu hỏi: chạy Whisper small.en bằng GPU thì pipeline nhanh hơn bao nhiêu? Đo trên bài PhoST dev
1191, RTX 4060 fp16 so với CPU INT8 4 luồng như app:

| | A: 1 câu (20 câu, tb 5,9 s), beam 3 | C: 180 s âm thanh, beam 5 |
|---|---|---|
| GPU fp16 | p50 173 ms, p95 300 ms | 4,3 s (RTF 0,024) |
| CPU INT8 | p50 2.003 ms, p95 2.261 ms | 39,4 s (RTF 0,219) |

Số CPU bị cao lên vì lúc đo có một bài chấm khác chạy song song trên CPU; dù vậy GPU vẫn nhanh khoảng 9–11 lần. **Không dùng** (quyết định của
người làm đề tài): phải kèm thư viện CUDA (cuBLAS + cuDNN khoảng 1,6 GB, app từ 1,5 lên khoảng 3,1 GB), chỉ chạy trên máy có card NVIDIA, và tranh
GPU với game. App giữ chạy CPU; máy yếu dùng chế độ Whisper base.en (đợt 16).

Chưa làm (để sau, không chặn việc dùng app): giảm RAM khi chạy 3 engine (chỉ bật engine khi mở tab), tiến độ và tải tiếp cho
`download_models.py` (chỉ người dùng mã nguồn cần).

### Đợt 20 (29/12): thử lại LoRA cho Whisper base.en trên dữ liệu mở rộng (B7–B9)

**Vì sao.** Đợt 11 kết luận cấu hình B5 (mép đoạn sạch, LoRA chỉ ở encoder) đã đúng, thứ thiếu là dữ liệu (khoảng 4 giờ). Sau đợt 13–13b có khoảng
20 giờ phụ đề người làm và thêm phần nhãn Whisper, nên chạy lại công thức B5 trên dữ liệu lớn. Tập dev cũng đổi sang dev v2 (1392 câu, 9 giọng),
nên chấm lại base.en, small.en và B5 trên đúng tập này để so.

**Cách làm.** Giữ nguyên công thức B5 (`--clean-edges --lora-part encoder --max-wer 0.3 --lr 1e-4`, 3 epoch), chấm dev mỗi 100 bước, dừng sớm theo
loss dev. Mỗi lần chỉ đổi một yếu tố:

| Lần | Thay đổi so với lần trước | Dữ liệu train | Số bước | WER dev v2 | Lỗi chèn (Việt / Mỹ / Trung) |
|---|---|---|---|---|---|
| base.en gốc | | | | 13,95 | |
| small.en gốc | | | | 11,22 | |
| B5 (đợt 11) | chấm lại trên dev v2 | 990 đoạn, tối đa 41 phút mỗi giọng | 186 | 14,76 | 5,32 / 4,54 / 1,76 |
| B7 | B5 + dữ liệu mở rộng, không giới hạn phút, thêm nhãn Whisper | 6324 đoạn | ~1190 | **137,49** | lặp ở mọi giọng (chèn 40–228%) |
| B8 | B7 bỏ nhãn Whisper | 5675 đoạn (Việt 449 phút, Nhật 304, Mỹ 236, giọng khác 12–48) | 1065 | **79,96** | 91,9 / 91,3 / 110,8 |
| B9 | B8 giới hạn 41,4 phút mỗi giọng (cùng cỡ B5) | 1349 đoạn | 255 | 18,65 | 4,33 / 5,65 / 1,59 (châu Phi, Ấn, Ý 10–11) |

**Kết quả từng bước:**
1. *B7 lặp nặng.* Giả thuyết đầu: nhãn Whisper chỉ giữ khoảng 30% câu, nên khoảng giữa hai câu được giữ thường là lời của câu bị loại, chứ không phải
   khoảng lặng. Hàm cắt đoạn vẫn đệm vào đó tới 0,4 s, tức đưa lại đúng lỗi mẩu lời thiếu nhãn của B1–B4.
2. *B8 (bỏ nhãn Whisper) giảm từ 137 xuống 80% nhưng vẫn lặp.* Giả thuyết 1 đúng một phần, không phải nguyên nhân chính. Đã kiểm tra bộ đệm log-mel
   (`--feat-cache`, mới thêm cho B7): khoá theo nội dung âm thanh và lời, và lần đo tốc độ trước cho loss giống hệt khi không dùng bộ đệm, nên không phải lỗi.
3. *B9 (giới hạn phút như B5) gần hết lặp: 18,65%.* Yếu tố chính là **train quá lâu**, khoảng 1000 bước so với 200 bước. Dù chỉ sửa encoder, sửa nhiều
   thì decoder gốc (giữ nguyên) không còn khớp với đặc trưng mới và mất khả năng biết khi nào dừng.
4. *B9 vẫn kém B5 (18,65 so với 14,76)* dù cùng cỡ dữ liệu. Lỗi thay từ của B9 cao hơn B5 ở mọi giọng (ví dụ châu Phi 4,05 so với 3,41, Ấn 5,83 so với
   4,43), và chèn còn 10–11% ở châu Phi, Ấn, Ý. Phụ đề của nguồn mới (TEDx, phỏng vấn do người tải lên) kém chính xác hơn phụ đề TED gốc của v1.
5. *Loss dev không báo được vòng lặp.* Ở B8, loss dev giảm đều từ 0,83 xuống 0,39 trong khi WER tăng lên 80%. Loss dev đo khi đã đưa sẵn câu đúng
   (teacher forcing), còn lặp chữ chỉ hiện ra khi model tự sinh, nên dừng sớm theo loss không chặn được.

**Kết luận.**
- Kết luận đợt 11 ("chỉ thiếu dữ liệu") **sai**: thêm dữ liệu, train lâu hơn làm kết quả tệ hơn. Với LoRA chỉ ở encoder, lượng sửa phải nhỏ (khoảng 200
  bước), mà sửa ít như vậy thì chưa vượt được bản gốc. B5 trên dev v2 cũng kém base.en gốc (14,76 so với 13,95).
- **Dừng hướng LoRA cho Whisper.** App giữ Whisper small.en gốc cho bản chốt.
- Nếu làm tiếp: chấm WER bằng giải mã thật (không dùng loss) để chọn điểm dừng, và chỉ dùng phụ đề đã kiểm tra thời gian.

### Đợt 21 (29/12): quét ngưỡng VAD của pipeline A

**Vì sao.** Các ngưỡng VAD của A (threshold 0,5 / neg_threshold 0,35 / min_silence 400 ms / min_speech 150 ms) là giá trị mặc định của Silero, chưa
từng được đo. VAD quyết định lúc chốt câu, nên ảnh hưởng tới cả bản chốt lẫn độ trễ.

**Cách làm.** `pipeline_a/tools/sweep_vad.sh`: chạy thời gian thực trên 5 bài PhoST dev (cùng 5 bài với phép đo beam ở đợt 16), cấu hình app
(Zipformer C4, Whisper small.en beam 3). Mỗi lần chỉ đổi một tham số quanh mặc định. Chạy một mình trên máy (06:24–08:12), vì tải CPU làm lệch điểm
cắt câu và độ trễ. Lần đầu chạy lại đúng cấu hình mặc định để đo dao động.

| Cấu hình | WER bản chốt | BLEU | chrF++ | Độ trễ bản chốt p50 / p95 (ms) | Câu tách ở khoảng lặng |
|---|---|---|---|---|---|
| Mặc định, lần 1 (đợt 16) | 5,53 | 35,95 | 59,98 | 1762 / 2400 | 74 |
| **Mặc định, lần 2** | **5,53** | **35,95** | **59,98** | 1642 / 2214 | 77 |
| Lặng tối thiểu 250 ms | 5,75 | 35,85 | 59,92 | 1598 / 2283 | |
| Lặng tối thiểu 600 ms | 6,31 | 35,56 | 59,94 | 1668 / 2078 | |
| Lặng tối thiểu 800 ms | 5,88 | 35,99 | 60,31 | 1670 / 2053 | |
| Ngưỡng thấp (0,3 / 0,2) | 5,66 | 35,71 | 59,87 | 1669 / 2311 | |
| Ngưỡng cao (0,7 / 0,5) | 5,53 | 35,84 | 59,98 | 1642 / 2240 | |
| Tiếng nói tối thiểu 300 ms | 5,27 | 35,70 | 59,96 | 1611 / 2147 | 102 |

**Kết quả.**
- *Dao động:* chạy lại đúng cấu hình mặc định cho WER, BLEU, chrF++ giống hệt lần trước; chỉ độ trễ lệch khoảng 100–200 ms (tải máy khác nhau). Vậy
  chênh lệch chất lượng trong bảng là thật, nhưng độ trễ chỉ đáng tin khi lệch quá khoảng 200 ms.
- *Không cấu hình nào tốt hơn cả hai mặt.* Tiếng nói tối thiểu 300 ms giảm WER (5,53 → 5,27) nhưng BLEU giảm 0,25. Lặng 800 ms tăng chrF++ 0,33 nhưng
  WER tăng 0,35. Ngưỡng cao gần như không đổi gì. Ngưỡng thấp và lặng 600 ms kém hơn ở mọi chỉ số.
- Mọi chênh lệch đều dưới 0,4 BLEU trên chỉ 5 bài, nhỏ hơn mức có thể dùng để quyết định.

**Quyết định.** Giữ VAD mặc định. Đầu ra của app là bản dịch, nên BLEU / chrF++ là chỉ số chính, và không thay đổi nào cải thiện rõ các chỉ số này.

### Đợt 22 (29/12): thêm video giọng Ấn chọn tay và xếp dữ liệu theo giọng

**Lý do.** Giọng Ấn mới có 4 bài với phụ đề do người làm. Người dùng chọn tay thêm 10 video giọng Ấn (file `review_accents_v2 1 (1).xlsx`).
Người dùng cũng muốn mỗi giọng nằm gọn trong một thư mục, để dễ xem và dễ đếm, thay vì để tất cả các bài trong cùng một thư mục.

**Cách làm.**
- *Tải video:* dùng script mới `training/ted_accent/add_videos.py`. Script đọc các dòng có `giong_doan` khớp giọng cần lấy.
  - Video có phụ đề EN do người làm được đưa qua `build_dataset.process`.
  - Video chỉ có phụ đề tự động thì được tải âm thanh cùng `auto_en.json3`, rồi đưa vào bộ nhãn Whisper. Giọng của các video này đã được xác nhận vì người dùng chọn tay.
- *Kết quả kiểm tra phụ đề:* yt-dlp cho thấy **cả 10 video đều không có phụ đề do người làm**. Phụ đề hiện trên YouTube là phụ đề tự động (en-orig). Vì vậy cả 10 video
  đều đi theo đường tự gán nhãn của đợt 13b: Whisper large-v3 chép lời, chỉ giữ đoạn mà bản chép lệch phụ đề tự động không quá 20%.
  Lý do không dùng thẳng phụ đề tự động làm nhãn vẫn như đợt 1: đó là đầu ra của một model khác, và nó nghe sai nhiều nhất đúng ở giọng cần dạy.
- *Xếp thư mục:* `training/ted_accent/layout.py` gom luật vào một chỗ.
  - Bài dùng được: `ted_accent/accent_<giọng>/phu_de_nguoi|nhan_whisper/<id>`.
  - Bài chờ xác nhận: `_cho_xac_nhan/accent_<giọng>/...`.
  - Bài bị loại: `_bi_loai/...`.
  - Các script tìm thư mục của một bài bằng `talk_dir(id)`, không ghép đường dẫn cứng nữa. `prep_ted.py` chạy trong Docker nên có bản quét riêng.
  - `build_dataset`, `collect_pseudo`, `add_videos` và `apply_review_v2` ghi bài mới thẳng vào đúng chỗ, rồi gọi `organize()` để xếp lại.

**Kết quả.**

| Video | Giữ / tổng đoạn | Phút giữ |
|---|---|---|
| dJgoTcyrFZ4 | 1 / 5 | 0,1 |
| 2o14gf4uQac | 15 / 62 | 1,5 |
| hLLrHjuOxPI | 1 / 5 | 0,0 |
| 2vYV4K1RQ1w | 13 / 23 | 1,5 |
| _S-cBzAg0GE | 3 / 11 | 0,3 |
| 1TGIfC5vapU | 9 / 17 | 0,9 |
| rOocMVYI6Zs | 25 / 84 | 3,5 |
| sIrqN2-_-B8 | 82 / 275 | 10,3 |
| r37RoPQBXNU | 45 / 138 | 5,4 |
| xYti9iy4kmc | 31 / 121 | 2,3 |
| **Tổng** | **225 / 741 (30%)** | **25,8** |

- Từ khoảng 7,5 giờ âm thanh chỉ giữ được 25,8 phút. Phần lớn đoạn bị bỏ vì large-v3 và phụ đề tự động lệch nhau quá 20%.
  Bộ lọc khắt khe là có chủ ý: đợt 13b cho thấy các đoạn bị bỏ chứa phần lớn nhãn sai.
- Đã chuyển 515 bài. Không bài nào trong index bị mất thư mục, và không thư mục nào nằm ngoài index. Mọi bài trong `split.json` đều ở trạng thái dùng được.
- Đo lại B5 trên dev sau khi chuyển để kiểm tra script vẫn tìm đúng âm thanh: WER 14,76% trên 1392 câu, đúng bằng lần đo trước khi chuyển.

**Quyết định.**
- Giữ cách xếp theo giọng.
- Đưa 10 bài giọng Ấn vào train và train lại Zipformer thành **C4i** (quyết định của người làm đề tài).

**C4i: C4 cộng 10 bài giọng Ấn.**
- *Thiết kế:* đúng công thức C4 (lr 0,002, 15 epoch, chọn epoch có loss dev thấp nhất, không giới hạn phút mỗi giọng). Chỉ đổi một thứ là dữ liệu giọng Ấn.
  So C4 với C4i trên cùng dev v2 sẽ cho biết riêng 10 bài này đóng góp bao nhiêu. Tên C5 vẫn để dành cho bản train sau khi người kiểm chứng xong.
- *Dữ liệu:* `make_split.py --v2` chỉ thêm đúng 10 bài vào `train_pseudo` (114 → 124). Train, dev và test giữ nguyên; bản chia cũ lưu ở `split_truoc_c4i.json`.
  Sau các bộ lọc của `prep_ted` (câu 1–20 giây, bỏ câu chồng thời gian), giọng Ấn trong train tăng từ 27,7 lên **45,8 phút**. Các giọng khác giữ nguyên số phút như C4.
- *Giới hạn của phép đo:* dev giọng Ấn chỉ có một bài (`0NV1KdWRHck`, 149 câu), tức là một người nói. Kết quả giọng Ấn vì thế chỉ phản ánh người này.
- Chạy bằng `training/ted_accent/run_c4i_pipeline.py` lúc 17:40–19:32 ngày 29/12 (tạo đặc trưng 10 phút, train 77 phút); log ở `training/runs/C4i_pipeline.log`.
- *Loss dev:* thấp nhất ở epoch 10 (0,1953). C4 thấp nhất ở epoch 9 (0,1956). Sau epoch 10 loss tăng dần, giống C4.

**Kết quả C4i** (dev v2, cùng cách đo và cùng bật AGC; `training/runs/C4i_do_dev_v2.log`, `C4i_so_sanh.json`):

| WER % | C4 | C4i | Chênh |
|---|---|---|---|
| **Chung (1392 câu)** | 16,51 | 16,74 | +0,23 |
| **Ấn Độ (149 câu, 1 người nói)** | 19,31 | 19,47 | +0,16 (thêm 4 lỗi trên 2.506 từ) |
| Anh | 8,86 | 7,57 | −1,29 |
| Việt Nam | 14,14 | 14,14 | 0 |
| Mỹ | 18,78 | 18,78 | 0 |
| Trung Quốc | 6,00 | 6,41 | +0,41 |
| Ý | 18,21 | 18,66 | +0,45 |
| Nhật | 18,22 | 18,61 | +0,39 |
| Châu Phi | 22,17 | 22,79 | +0,62 |
| Hàn | 16,00 | 17,52 | +1,52 |
| PhoST dev (31 bài, nghe nguyên bài) | 14,76 | 14,63 | −0,13 |

**Đọc kết quả.**
1. **Thêm 18 phút giọng Ấn không cải thiện giọng Ấn.** Chênh +0,16 điểm, tức là 4 lỗi trên 2.506 từ, nằm trong mức dao động.
   Các giọng khác dao động cùng cỡ theo cả hai chiều (Anh −1,29, Hàn +1,52), dù dữ liệu của chúng không đổi. Đó chỉ là khác biệt giữa hai lần train
   (thứ tự dữ liệu, epoch được chọn); hai giọng này có ít câu dev (108 và 78 câu) nên dao động mạnh nhất.
   Vậy mức dao động giữa hai lần train là khoảng ±0,5 điểm WER chung, và tới 1,5 điểm ở giọng ít câu dev. Mọi chênh lệch nhỏ hơn mức đó không dùng để kết luận được.
2. *Vì sao không có tác dụng (giả thuyết, chưa kiểm chứng riêng):*
   - Lượng thêm quá nhỏ. Giọng Việt được cải thiện ở C4 nhờ thêm khoảng 500 phút, còn ở đây chỉ thêm 18 phút.
   - Bộ lọc đồng thuận chỉ giữ đoạn mà cả large-v3 lẫn phụ đề tự động YouTube đều nghe ra gần giống nhau, tức là đoạn dễ nghe. Đó lại chính là
     đoạn model vốn nghe tốt, còn đoạn khó (nơi model cần học) bị bỏ.
   - Dev giọng Ấn chỉ có một người nói, khác với người nói trong 10 video mới.
3. PhoST không đổi (−0,13), nên C4i không làm quên giọng chuẩn.

**Quyết định.** Giữ **C4** trong app; C4i (`training/zipformer_ft/onnx_c4i`) chỉ để lại làm thí nghiệm.
- Muốn cải thiện giọng Ấn thì cần video giọng Ấn có **phụ đề do người làm**, cỡ hàng giờ chứ không phải vài chục phút, và cần dev giọng Ấn có nhiều người nói hơn.
- Bài học cho bộ lọc: bộ lọc đồng thuận tốt cho độ chính xác của nhãn, nhưng vì chỉ giữ đoạn dễ nên giá trị của mỗi phút nhãn thấp hơn một phút phụ đề người làm.

### Đợt 23 (29/12, đang làm): dev v3 / test v3 với nhiều người nói hơn

**Lý do.** Đợt C4i cho thấy hai lần train với cùng dữ liệu cũng lệch tới khoảng 1,5 điểm WER ở các giọng ít câu dev. Dev/test hiện có 1 người nói
cho mỗi giọng (Nhật, Việt có 2; Ý, Nhật, Việt có 3 ở test), nên không đủ để thấy cải tiến nhỏ. Trọng tâm do người làm đề tài chọn:
châu Á (Việt Nam > Nhật > Hàn > Trung), Trung Đông / Ả Rập, Ấn Độ. Dev v1 và v2 giữ nguyên để so với kết quả cũ; bộ mới đặt tên `dev_v3`, `test_v3` trong `split.json`.

**Tìm ứng viên tự động (bỏ).** `find_eval_candidates.py` tìm video TED/TEDx có phụ đề EN người làm và người nói chưa có trong dataset.
Người làm đề tài xem danh sách và đánh giá là không dùng được (nhiều video không đúng giọng, hoặc không phải bài nói tự nhiên).
Danh sách cũ lưu ở `review_eval_v3.ung_vien_cu.xlsx`. Từ đây người làm đề tài tự gửi link video.

**Kênh HaVN-life (giọng Việt).** Người làm đề tài chọn kênh này và đã kiểm phụ đề tự động của kênh là đúng. Thêm bằng `add_channel_eval.py`:
- 13 video vlog, cùng một người nói, tổng 181,8 phút lời nói, 2.102 câu. 12 video chỉ có phụ đề tự động (`label_source = auto_verified`,
  thư mục `accent_vietnam/phu_de_tu_dong/`); 1 video có phụ đề EN chủ kênh tải lên (`_IMkxvox3ZA`, `human_upload`).
- **Ngoại lệ có chủ ý** với quy tắc "dev/test chỉ dùng phụ đề người làm", dựa trên xác nhận của người làm đề tài. Bài ghi `eval_only = True`
  (`make_split` không đưa vào train) và nguồn nhãn ghi riêng, để khi báo cáo có thể tách riêng phần này.
- Sau đó người làm đề tài quyết định **chỉ giữ 2 video**, vì cả kênh là một người nói: `_IMkxvox3ZA` (phụ đề chủ kênh, 18,2 phút) và
  `4oLZ_O-8gX0` (phụ đề tự động, 10,1 phút), cả hai vào test_v3. 11 video còn lại chuyển vào `_bi_loai/` (không xoá).
  Danh sách bài đã vào dev/test ở sheet `da_dua_vao_dev_test` của `training/ted_accent/review_eval_v3.xlsx`.

**Giọng Việt thêm 3 người nói** (người làm đề tài gửi link, đã kiểm phụ đề tự động; 3 kênh vlog khác nhau, mỗi người 1 video).
Không chia cho train: mỗi người chỉ có 1 video, và train giọng Việt đã có hơn 600 phút.
dev_v3: Chang Normal Life (9,7 phút lời nói), Mỹ: Life in Vietnam (11,4). test_v3: Lanhraz (7,4; video 26 phút nhưng nhiều đoạn không nói).

**Giọng Trung thêm 4 người nói, giọng Nhật thêm 1** (người làm đề tài gửi link). Train giọng Trung chỉ có 28,7 phút, nhưng C4i cho thấy
thêm vài chục phút không đo được tác dụng, còn dev/test giọng Trung mỗi tập chỉ có 1 người, nên cả 4 vào dev/test.
dev_v3: kobo in china (12,0 phút lời nói, phụ đề chủ kênh), marcy in china (12,1), Daichi (Nhật, 12,0, phụ đề chủ kênh).
test_v3: Ni hao It's Sasa (12,9), Zhen Zhen in China (12,6, phụ đề chủ kênh).
- `fediDKQ5UMk` có lồng tiếng tự động sang 20 thứ tiếng (luồng âm thanh "dubbed-auto"). yt-dlp đã chọn đúng luồng gốc tiếng Anh; từ đợt này
  `build_dataset.download_audio` luôn ưu tiên luồng `original` để không bao giờ tải nhầm giọng máy lồng tiếng.
- Video giọng Trung Đông `f9-Aaisf_zA` chưa dùng: diễn viên ở London đọc đoạn sách "với giọng Trung Đông", có thể là giọng diễn chứ không phải giọng thật.

**Giọng Trung Đông / Ả Rập** (`training/ted_accent/Arab.xlsx`, người làm đề tài chọn và nghe xác nhận 18 video).
18 video chỉ thuộc 3 kênh, phần lớn là podcast nhiều người nói, khoảng 17 giờ. Quy tắc (quyết định của người làm đề tài):
mỗi video lấy tối đa 40 phút, tính từ mốc bắt đầu ghi trong file (bỏ phần giới thiệu).
- **train** (`train_extra`): 8 tập The Mo Show có khách người Ả Rập, tổng khoảng 272 phút lời nói. Người dẫn Mo Islam có mặt ở mọi tập,
  nên cả kênh chỉ được nằm trong một tập; train giọng Trung Đông trước đó là 0 phút.
- **dev_v3**: Omar Suleiman, bài phát biểu tốt nghiệp `g6UDM5xQsqA` (16,2 phút). Không lấy 3 video "Memorize Surah": có đoạn đọc kinh tiếng Ả Rập,
  mà phụ đề tự động tiếng Anh sẽ chép sai.
- **test_v3**: #ABtalks "Mama Shamsa" `swj-cI6Iq1Y`, đoạn 1:10–41:10 (37,0 phút).
- Không dùng: các tập có khách không phải người Ả Rập (Merih Demiral: Thổ Nhĩ Kỳ; Edouard Mendy: Senegal; Mufti Menk: Zimbabwe;
  Isack Hadjar: Pháp), video dạy tiếng "Learn Arabic while you Sleep", và video người nghe đánh `x`.
- *Cắt âm thanh:* cắt khi tải bằng ffmpeg có thể lệch vài giây, nên `add_channel_eval.py` tải cả bài rồi tự cắt đúng mẫu, và dịch mốc thời gian của câu theo.
  Nhiều video có lồng tiếng tự động; lệnh tải luôn chọn luồng âm thanh gốc.
- *Hạn chế:* podcast có hai người nói xen kẽ, và phụ đề tự động không cho biết câu nào của ai. Giọng của người dẫn và của khách cùng được tính là
  "Trung Đông". Dev và test mới có thêm 1 người mỗi tập.

**Giọng Ấn (người làm đề tài gửi link, đã kiểm phụ đề tự động).** Quy tắc: mỗi người nói một tập, mỗi người tối đa 1 video.
Từ 14 link, có 7 người nói khác nhau:

| Tập | Người nói | Phút lời nói | Nguồn nhãn |
|---|---|---|---|
| dev_v3 | Daulat (I am Daulat) | 5,3 | tự động |
| dev_v3 | R. Madhavan | 16,1 | chủ kênh tải lên |
| dev_v3 | Akshay Kumar | 9,2 | tự động |
| test_v3 | người dẫn Aevy TV | 21,9 | chủ kênh tải lên |
| test_v3 | Aamir Khan | 24,4 | chủ kênh tải lên |
| test_v3 | Shah Rukh Khan | 23,6 | chủ kênh tải lên |
| train (`train_extra`) | Priyanka Chopra | 17,1 | chủ kênh tải lên |

- 6 video khác của Aevy TV không dùng: cùng một người với video đã lấy.
- Bỏ `JU8dJK-EW80`: YouTube nhận video là tiếng Hindi, nên phụ đề "en" chỉ là bản máy dịch từ phụ đề Hindi, không phải lời tiếng Anh.
  `add_channel_eval.py` giờ tự bỏ video không có phụ đề tự động gốc tiếng Anh (`en-orig`).
- `train_extra` là danh sách train gán tay; `prep_ted.py` đọc thêm danh sách này, còn `make_split.py` bỏ qua mọi bài có tập gán tay (`eval_part`).
- *Rủi ro cần nhớ khi đọc kết quả:* phụ đề tự động vẫn có chỗ nghi sai (vd. "I live in an ice commodity working room"). Lượng của **một** người
  đã được giảm còn khoảng 28 phút, nhưng WER vẫn phải báo theo từng người nói.


**Kiểm tra và chốt (`check_v3.py`).**
- *Chất lượng nhãn:* Whisper base.en nghe lại từng câu của 16 bài mới và so với nhãn. 14 bài có WER 2,4–23,4%, mức bình thường với giọng không bản xứ
  và một model nhỏ. **Hai bài HaVN-life cao bất thường** (`_IMkxvox3ZA` 41,4%, `4oLZ_O-8gX0` 41,7%, 53/142 câu nghi sai), nên chờ người làm đề tài nghe lại.
  Các câu nghi sai (WER ≥ 0,5) ở sheet `cau_nghi_sai`, có link tua đúng giây.
- *Rò rỉ người nói:* dò tên người nói giữa train, dev_v3 và test_v3. Tìm thấy 2 trường hợp, đã sửa:
  - `BZ7v0wVrKDo` (Shah Rukh Khan, test_v3 mới) cùng người với bài dev cũ `0NV1KdWRHck`: bỏ bài mới (chuyển vào `_bi_loai`).
  - Bài dev cũ `bGlgJ3iCG-w` (Hoang Huy Nguyen) có bài train `P7ZDi_2ngao`, lỗi đã ghi từ đợt 14: không đưa vào dev_v3 (v1, v2 giữ nguyên).
  - Lỗi đầu do khi thêm bài mới chỉ dò tên trong các bài mới. Từ nay chạy `check_v3.py` sau mỗi lần thêm bài.
- *Tập v3 lúc chốt* (dev_v3 = dev v2 + bài mới, test_v3 = test v2 + bài mới):

| | dev v2 | dev_v3 | test v2 | test_v3 |
|---|---|---|---|---|
| Số bài / câu / phút | 11 / 1.392 / 139,0 | 18 / 1.942 / 211,0 | 18 / 2.219 / 214,6 | 25 / 3.165 / 322,1 |
| Người nói: Việt Nam | 2 | 3 | 3 | 5 |
| Ấn Độ | 1 | 4 | 1 | 3 |
| Trung Quốc | 1 | 3 | 1 | 3 |
| Nhật | 2 | 3 | 3 | 3 |
| Hàn | 1 | 1 | 1 | 1 |
| Trung Đông | 0 | 0 | 1 | 1 |

- Các giọng khác (châu Phi, Ý, Anh, Mỹ, Pháp, Latin) giữ nguyên như v2. Hàn và Trung Đông vẫn thiếu người nói.

**Phát hiện lỗi dữ liệu cũ: mã HTML trong phụ đề (`&nbsp;`).** Khi xem câu nghi sai của HaVN-life, thấy nhãn có chữ "nbsp".
- *Nguyên nhân:* phụ đề do chủ kênh tải lên (không phải TED) hay chứa `&nbsp;`, và `build_dataset.cues` không đổi mã HTML thành ký tự.
  Bước chuẩn hoá chữ biến nó thành từ "nbsp" trong nhãn. Dấu chấm câu đứng trước `&nbsp;` cũng không được nhận ra, nên câu bị gộp dài.
- *Phạm vi:* 24 bài. Dev cũ không có bài nào bị ảnh hưởng, nên **các kết quả đo trên dev v2 trước đây vẫn đúng**. Test cũ có 1 câu (test chưa chạy lần nào).
  **Train có 9 bài**, nặng nhất `hfmYqZUDv9Q` (72/103 câu), `Fzar4vb03TI` (69/93) và `zDsOI2mkFgo` (40/40). C3, C4, C4i đã train trên nhãn có lỗi này.
  Bộ lọc WER > 0,3 của `score_train_labels` có thể đã bỏ bớt các câu đó, nhưng chưa kiểm.
- *Sửa:* `cues()` gọi `html.unescape` và đổi dấu cách không ngắt thành dấu cách thường. Tạo lại `segments.jsonl` cho 24 bài (bản cũ lưu ở scratchpad).
  Đã bỏ điểm chấm phụ đề của 9 bài train trong `label_scores.jsonl` vì số thứ tự câu đã đổi: **phải chấm lại 9 bài này trước lần train sau.**

**Sửa nhãn HaVN-life và chuyển sang dev_v3** (quyết định của người làm đề tài, để dev giọng Việt có 4 người nói).
`consensus_eval.py`: Whisper large-v3 nghe lại từng câu, chỉ giữ câu mà large-v3 và nhãn lệch không quá 20%, giống cách của đợt 13b.
`_IMkxvox3ZA` giữ 47/67 câu (12,4 phút), `4oLZ_O-8gX0` giữ 68/142 câu (5,2 phút). Bản gốc lưu ở `segments_goc.jsonl`.
Hạn chế: câu được giữ là câu large-v3 nghe đúng, nên phần còn lại dễ hơn một chút.
Sau khi lọc, Whisper base.en vẫn lệch khoảng 32% trên 2 bài này (các bài khác 2–20%): nhãn còn lại đã đúng, chỉ là giọng khó với model nhỏ.

**Sửa toàn bộ dữ liệu bị ảnh hưởng** (người làm đề tài yêu cầu, để bảo đảm dữ liệu đúng):
- *Mã HTML:* sửa thêm mọi chỗ khác đọc phụ đề: `pseudo_label.py` (phụ đề người làm khi kiểm chứng, phụ đề tự động json3), `add_channel_eval.py`
  và `pipeline_a/tools/compare_asr_precision.py`. Tạo lại câu cho cả 11 bài trong `_bi_loai`. Quét lại toàn bộ `segments.jsonl`: không còn mã HTML.
  Có 1 file phụ đề tự động (`Ap_62ZM04hE`) có 2 mã HTML. File này chỉ dùng để so khớp; nhãn là lời large-v3 nên không bị ảnh hưởng.
  9 bài kiểm chứng của đợt 13b không bài nào dính lỗi, nên các số kiểm chứng ở đợt 13b vẫn đúng.
- *Chấm lại phụ đề train:* `score_train_labels.py` chấm lại 9 bài train đã tạo lại câu, cộng bài `train_extra`. Mọi bài train đều đã có điểm.
  Một bài (`zDsOI2mkFgo`) có phụ đề không dấu câu nên câu dài 19–48 s; bước train vốn chỉ lấy câu 1–20 s, nên bài này gần như không vào train (như trước).
- *Câu quá dài trong dev/test:* Whisper chỉ nghe được 30 s mỗi lần, nên câu dài hơn bị cắt đuôi và WER tăng giả. Dev cũ không có câu nào dài hơn 29 s,
  nên các kết quả cũ không bị ảnh hưởng. 4 bài mới và bài test cũ `5CSQTPc0UFk` (8 câu, dài nhất 38 s) có câu như vậy.
  `build_dataset.sentences` có thêm tham số `max_dur`, ngắt câu ở ranh giới dòng phụ đề (mặc định tắt để không đổi bài cũ).
  Đã tách lại 7 bài mới có phụ đề chủ kênh tải lên (15 s) và bài `5CSQTPc0UFk` (20 s). Sau khi tách, câu dài nhất là 21 s.
  `_IMkxvox3ZA` được tách lại rồi lọc đồng thuận lần nữa: giữ 66/108 câu.
- *Kết quả sau khi sửa mã HTML* (Whisper base.en so với nhãn): `XaCLLUfOAT4` 19,1 → 6,1%, `fediDKQ5UMk` 22,2 → 12,1%.

| Giọng Việt | Người nói | Câu | Phút |
|---|---|---|---|
| dev_v3 | Hân Gia Nguyễn Lê, Ha VN, Chang Normal Life, Mỹ: Life in Vietnam | 495 | 50,4 |
| test_v3 | Teresa X. Nguyen, Lê Nam Thuận An, Do Minh Quan, Lanhraz | 441 | 42,8 |

**Giọng Philippines (mới)** (`training/ted_accent/philipine.xlsx`; người làm đề tài nghe 28 bài TEDx/TED, đánh dấu đoạn giữ, đoạn cắt).
28 bài là 28 người nói, nên đủ để chia cả train lẫn dev/test: dev_v3 4 người, test_v3 4 người (chỉ chọn bài không phải cắt gì), train 20 người.
Mỗi bài lấy tối đa 20 phút theo các đoạn giữ (quyết định của người làm đề tài). Bỏ phần cuối có từ tục, nhạc, đoạn tiếng Tagalog, trích đoạn phim,
và đoạn nhiễu 07:47–07:57 của bài Pepe Diokno. `add_channel_eval.py` nhận nhiều đoạn giữ cho một video.

**The Mo Show thêm 26 tập (train)**: các tập có khách người Ả Rập và nói tiếng Anh, mỗi tập đoạn 3:00–28:00 (25 phút, quyết định của
người làm đề tài). Thêm 26 khách khác nhau. Trong 19 tập ABtalks có khách người Ả Rập, chỉ 3 tập nói tiếng Anh; 3 tập này chờ người
làm đề tài nghe xác nhận giọng.

### Đợt 24 (29/12 – 30/12): train C5 trên dataset v3, chọn C5c

**Lý do.** Dataset đã thêm dữ liệu cho Ấn, Trung Đông (train từ 0 lên khoảng 15 giờ), Philippines (giọng mới), và có dev v3 / test v3 với
nhiều người nói hơn. Hạn: người làm đề tài cần app hoàn chỉnh (exe, nén zip) trước hết 01/01/2027.

**Cách làm** (`training/ted_accent/run_c5_pipeline.py`, chạy tách khỏi phiên lệnh, qua đêm):
1. Kiểm tra dữ liệu trước khi train, bước nào lỗi thì dừng: chuẩn hoá câu và giới hạn 15 phút mỗi bài mới ở dev/test (`cap_eval.py`),
   chấm phụ đề phần train mới, gộp v3 và dò rò rỉ người nói (`check_v3.py`), kiểm tra toàn vẹn (`validate_dataset.py`).
2. Hai bản, cùng công thức C4 (lr 0,002, 15 epoch, chọn epoch có loss thấp nhất, nhưng **trên dev v3**):
   - **C5a**: không giới hạn phút mỗi giọng (như C4).
   - **C5b**: mỗi giọng tối đa 300 phút, kiểm chứng quy tắc "cân bằng số giờ giữa các giọng" của đề tài. Lý do cần kiểm chứng: sau đợt này
     train giọng Trung Đông khoảng 15 giờ, Việt khoảng 10 giờ, trong khi Ý, Anh, Hàn chỉ khoảng 0,5 giờ.
3. Đo C4, C5a, C5b trên dev v2 (so với kết quả cũ), dev v3 (theo giọng) và PhoST (kiểm tra không quên giọng chuẩn).
   Chọn bản tốt nhất trên dev v3, rồi chạy test v3 **một lần** cho bản được chọn.

**Kết quả (30/12, 00:04–05:49).** Kiểm tra dữ liệu: 0 lỗi, không rò rỉ người nói. Train sau lọc: 22.131 câu, 36,6 giờ (C5a).
Epoch chọn theo loss dev v3: C5a epoch 6 (0,218), C5b epoch 7 (0,221); sau đó loss tăng dần (quá khớp), giống C4.

| WER % (thấp hơn là tốt) | C4 (app hiện tại) | C5a (không giới hạn) | C5b (≤ 300 phút/giọng) |
|---|---|---|---|
| **dev v3 (tổng)** | 20,93 | 20,25 | **20,09** |
| dev v2 (bộ cũ) | 16,51 | 16,31 | **16,26** |
| PhoST (giọng Việt, bộ ngoài) | 14,76 | 14,36 | **14,06** |
| dev v3: Trung Đông | 29,39 | 27,63 | **26,95** |
| dev v3: Philippines | 22,62 | **19,60** | 20,02 |
| dev v3: Ấn Độ | 23,14 | 22,22 | **20,76** |
| dev v3: Nhật | 20,39 | 19,73 | **19,36** |
| dev v3: Trung Quốc | 16,01 | **15,99** | 16,78 |
| dev v3: Hàn | **16,00** | 18,28 | 17,99 |
| dev v3: **Việt Nam** | **21,74** | 23,41 | 23,85 |
| dev v3: Anh / Mỹ / Phi / Ý | 8,86 / 18,78 / 22,17 / 18,21 | 8,18 / 18,25 / 21,29 / 17,89 | 7,64 / 17,76 / 21,39 / 17,48 |

**Nhận xét.** C5b tốt nhất trên cả ba bộ tổng, xác nhận quy tắc cân bằng số giờ (C5b hơn C5a dù ít dữ liệu hơn). Các giọng có thêm dữ liệu
(Trung Đông, Ấn, Philippines) giảm 2–3 điểm. Nhưng **giọng Việt trên dev v3 tệ đi khoảng 2 điểm ở cả C5a và C5b** (514 câu, vượt mức dao động
±1,5 giữa các lần chạy), trong khi PhoST (cũng giọng Việt) lại tốt lên. Giả thuyết: C5b cắt giọng Việt từ 523 xuống 300 phút, và ở C5a giọng Việt
bị dữ liệu Trung Đông (676 phút) lấn át. Hàn giảm 2 điểm nhưng chỉ có 78 câu, 1 người nói, nằm trong mức dao động.

**Quyết định.** Chưa đưa C5b vào app ngay vì giọng Việt là ưu tiên số 1. Chạy thêm **C5c**: như C5b nhưng giọng Việt không bị giới hạn
(giữ đủ 523 phút, biến `CAP_EXEMPT=vietnam` trong `prep_ted.py`). Chọn giữa C4, C5b, C5c trên dev v3 (ưu tiên tổng và giọng Việt), rồi chạy
test v3 một lần cho bản được chọn.

**C5c (30/12, 05:53–08:43).** Như C5b, nhưng giọng Việt giữ đủ 523,7 phút; train 18.266 câu, 30,3 giờ, chọn epoch 7 (loss dev v3 0,218).

| WER % | C4 | C5b | **C5c** |
|---|---|---|---|
| **dev v3 (tổng)** | 20,93 | 20,09 | **19,89** |
| dev v2 | 16,51 | 16,26 | **15,77** |
| PhoST | 14,76 | **14,06** | 14,35 |
| dev v3: Việt Nam | **21,74** | 23,85 | 22,49 |
| dev v2: Việt Nam | 14,14 | 15,36 | **14,01** |
| dev v3: Ấn / Trung Đông / Philippines | 23,14 / 29,39 / 22,62 | **20,76** / **26,95** / 20,02 | 21,25 / 28,31 / **19,85** |
| dev v3: Nhật / Hàn / Trung Quốc | 20,39 / **16,00** / **16,01** | 19,36 / 17,99 / 16,78 | **19,11** / **16,00** / 16,84 |

Giữ đủ dữ liệu Việt kéo giọng Việt về gần C4 trên dev v3 (kém 0,75 điểm, trong mức dao động) và tốt hơn C4 trên dev v2; Hàn về lại bằng C4;
đổi lại Ấn và Trung Đông kém C5b khoảng 0,5–1,4 điểm nhưng vẫn hơn C4. **Chọn C5c** (tốt nhất trên dev v3 tổng và dev v2).

**Test v3, chạy một lần (C4 so với C5c, 3.520 câu):**

| WER % | Tổng | Việt | Ấn | Trung Đông | Philippines | Nhật | Trung | Hàn | Phi | Pháp | Anh | Ý | Latin | Mỹ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C4 | 20,91 | 12,75 | 29,38 | 17,57 | 18,44 | 24,77 | 26,13 | 12,38 | 13,71 | 31,09 | **13,81** | **20,11** | **13,50** | 34,65 |
| **C5c** | **19,51** | **12,37** | **26,45** | **15,87** | **14,47** | **24,59** | **25,38** | **11,64** | **12,56** | **29,57** | 14,40 | 20,69 | 13,97 | **33,86** |

C5c tốt hơn C4 ở 10/13 giọng trên test v3 (tổng giảm 1,4 điểm, Philippines giảm 4 điểm, Ấn giảm 2,9 điểm); Anh, Ý, Mỹ Latin kém 0,5–0,6 điểm
(101–323 câu, 1–2 người nói, trong mức dao động; ba giọng này không có thêm dữ liệu ở C5). Giọng Mỹ ở test v3 cao (34%) ở cả hai model; chỉ có 1 người nói, chưa phân tích nguyên nhân.

**Quyết định.** Đưa C5c vào app (`pipeline_a/models/sherpa-onnx-streaming-zipformer-en-ted-c5`; `pick_asr("ted")` và `"auto"` dùng C5c, thiếu thì
quay về C4; `--asr ted_c4` vẫn chọn được C4). Đóng gói lại bằng `packaging/build_app.py`.
Đã kiểm tra: 40/40 test pipeline A; bản đóng gói (1,27 GB, nén zip 955 MB) qua `packaging/check_engines.py` (ba engine ready trong 4,2 s),
model C5c trong Python nhúng nhận dạng đúng câu mẫu; không kèm `appsettings.Local.json` và `backend/data`.

---

## 3b. Chia việc giữa máy và người trong pipeline dữ liệu, và cách kiểm chứng

**Vì sao cần mục này.** Bộ dữ liệu theo giọng được dựng chủ yếu bằng máy (tìm, tải, cắt câu, kiểm tra trùng, chép lời bằng Whisper, lọc).
Nhưng nhiều lần trong đợt 8–13, máy sai mà không tự biết mình sai: đoán giọng theo từ khoá chỉ đúng 44–74%, model nhận dạng giọng tự động sai
cả ở bài biết chắc nhãn, Whisper large-v3 tự bịa vòng lặp chữ, bộ lọc tiếng Anh từng loại oan một bài. Vì vậy mỗi bước tự động có một điểm
kiểm chứng của người, đặt đúng ở chỗ máy hay sai.

**Nếu làm hoàn toàn bằng tay.** Với 161 video có phụ đề người làm (tìm, xác nhận giọng, tải, kiểm tra phụ đề, cắt câu, kiểm tra trùng, chia tập)
và 114 video phải tự chép lời, ước tính mất khoảng **300–500 giờ công**: 1–2 giờ mỗi video có phụ đề, thêm 1–1,5 giờ mỗi video phải chép lời.
Phần tốn nhất là kiểm tra phụ đề (gấp 2–4 lần độ dài video) và chép lời (gấp 4–6 lần). Pipeline tự động làm các bước lặp lại; người chỉ làm những
quyết định cần tai người.

**Nguyên tắc chung cho mọi điểm kiểm chứng:**
1. **Lấy mẫu có quy tắc:** ngẫu nhiên với seed cố định, chia đều theo giọng, để làm lại vẫn ra đúng các mẫu đó.
2. **Chấm theo tiêu chí viết sẵn**, không theo cảm tính.
3. **Ghi kết quả thành con số:** tỉ lệ lỗi theo từng loại, theo từng giọng.
4. **Có quy tắc quyết định từ trước:** lỗi vượt ngưỡng thì sửa bước tự động hoặc loại dữ liệu đó.

**Các điểm kiểm chứng:**

| # | Kiểm chứng gì | Vì sao máy không tự làm được | Cách kiểm | Trạng thái |
|---|---|---|---|---|
| 1 | **Giọng người nói** | đoán theo từ khoá chỉ đúng 44–74%; model CommonAccent sai cả bài biết chắc nhãn (đợt 8) | nghe **toàn bộ** số bài, mỗi bài 10 s ở khoảng 1/3 bài (tránh nhạc và người giới thiệu ở đầu bài); ghi `v`/`x`, giọng thật vào ghi chú. Giọng Việt dùng thêm quy tắc theo tên người nói (`label_vn_names.py`); tên lai, không có họ Việt hoặc không có tên thì nghe tay | **đã làm**: 74 bài (đợt 1), 328 bài (đợt 2–3) |
| 2 | **Bộ lọc "âm thanh có phải tiếng Anh"** có loại oan không | máy chỉ biết điểm WER, không biết vì sao lệch | nghe 10–20 bài bị loại, mỗi bài 10 s: thật sự không phải tiếng Anh, hay bị loại oan | **chưa làm**; đã phát hiện và sửa 1 ca loại oan (TEDxRoma, đợt 13) |
| 3 | **Phụ đề người làm có khớp lời nói** (vòng 2) | phụ đề hay lược lời; mốc thời gian có thể lệch | 10 câu ngẫu nhiên mỗi giọng (seed 42, 120 câu), nghe từng câu (`make_sentence_audit.py`), chấm 3 tiêu chí: lời EN (đúng / rút gọn / sai), thời gian (đúng / cắt đầu / cắt cuối / lệch sang câu khác), bản VI (đúng / thiếu ý / sai / lệch câu) | **chưa làm** (`audit_sentences.csv`) |
| 4 | **Ngưỡng lọc phụ đề lệch** (WER > 0,3) | ngưỡng chọn theo phân bố số liệu, chưa ai nghe các câu sát ngưỡng | nghe 20 câu có WER 0,2–0,4: câu nào phụ đề thật sự sai, câu nào chỉ do Whisper nghe sai | **chưa làm** |
| 5 | **Nhãn Whisper** | Whisper có thể bịa chữ (đã thấy vòng lặp, câu tiếng Tây Ban Nha lúc có nhạc) | (a) so với phụ đề người làm trên 12 bài giọng Việt: lỗi nghe nhầm 2,9% trên đoạn được giữ (đợt 13b); (b) nghe thêm 20 đoạn được giữ và 10 đoạn bị loại, ghi: khớp hoàn toàn / sai vài từ / sai nặng | (a) **đã làm**, (b) **chưa làm** |
| 6 | **Rò rỉ người nói giữa train và test** | một người có thể nói ở nhiều bài; tiêu đề ghi tên khác nhau | xem danh sách tên người nói của các bài dev/test, đối chiếu với tên trong train | **máy đã lập danh sách** (sheet `6_ro_ri_nguoi_noi`, 275 bài, tách được tên ở 243 bài): 1 người nói nằm cả dev lẫn train (xem đợt 14), 1 nhãn giọng mâu thuẫn; **chờ người xác nhận** |
| 7 | **Đầu ra của model cuối** (C4) | WER chỉ cho biết sai bao nhiêu, không cho biết sai kiểu gì | mỗi giọng đọc 20 câu model sai nhiều nhất, xếp loại lỗi: nghe nhầm do giọng / tên riêng / nói nhanh / tiếng ồn / đáp án sai | làm sau khi có C4 |

Ảnh các công cụ kiểm chứng: trang nghe xác nhận giọng (Hình 4), file nhãn người nghe đã điền (Hình 5), trang và file kiểm chứng #2–#6
(Hình 17). Kết quả điểm #1 theo từng giọng: Hình 15.

**Thứ tự ưu tiên cho các điểm còn lại:**

| Ưu tiên | Điểm | Thời gian | Vì sao |
|---|---|---|---|
| 1 | #3 vòng 2 (120 câu) | khoảng 40 phút | phụ đề là đáp án của mọi con số WER, nên ảnh hưởng trực tiếp tới độ tin cậy của toàn bộ kết quả |
| 2 | #6 rò rỉ người nói | khoảng 15 phút | một người nói nằm cả ở train lẫn test làm điểm test cao giả |
| 3 | #7 phân tích lỗi C4 | khoảng 40 phút | giải thích vì sao model còn sai |
| 4 | #5b, #2, #4 | 15–20 phút mỗi điểm | củng cố các bước lọc tự động |

**Điều rút ra:** công sức của người được đặt vào những quyết định cần tai người, đúng chỗ ảnh hưởng tới độ tin cậy của kết quả. Mỗi điểm kiểm
chứng đều có lý do bằng số liệu: một lần máy đã sai ở đúng bước đó, hoặc một con số "trông không hợp lý".

---

## 4. Cấu hình hiện tại của app

| Pipeline | Cấu hình |
|---|---|
| Chung | Glossary G3 (1.102 mục) với cách áp "dịch thường trước", cho cả A, B, C (đợt 10) |
| **A** | Silero VAD → tự cân bằng âm lượng (AGC, mục tiêu RMS 0,07, đợt 11) → Zipformer lớn **finetune trên dataset v3 (C5c, đợt 24)** INT8 → đặt dấu câu → tách câu (≤ 24 từ) → bản tạm: chờ 4 từ, dịch lại mỗi 2 từ mới, bỏ 1 từ cuối, khoá phần trùng qua 2 bản dịch, Marian E7 beam 1 → bản chốt: Whisper small.en beam 3 (đệm 0,4 s), Marian E7 beam 4. Whisper chạy sớm: tắt. Giữ tên riêng: tắt |
| **B** | PP-OCRv4 det + en_PP-OCRv5 rec, phóng ảnh tự động khi chữ < 22 px, gom dòng thành đoạn, chuẩn hoá chữ VIẾT HOA, Marian E7 + token, beam 4 |
| **C** | Whisper small.en (có ngữ cảnh câu trước), câu ≤ 28 từ, Marian E7 + token, beam 4; base.en là lựa chọn cho máy yếu |

## 5. Những điều rút ra

1. **Mốc so sánh phải đúng điều kiện triển khai.** Thiếu token `>>vie<<` làm Marian gốc bị đánh giá thấp 3,5 BLEU, khiến finetune trông
   tốt hơn thực tế nhiều lần.
2. **Model nhỏ dùng đúng cách đủ tốt cho sản phẩm.** Marian 75 MB kém NLLB 636 MB chưa tới 1 điểm COMET.
3. **Cải tiến đúng ở một khâu chưa chắc đúng ở cả hệ thống.** Giữ tên riêng có lợi trên văn bản nhưng hại trên giọng thật.
4. **Dev lạc quan hơn test.** Nhiều cải tiến thấy trên dev không lặp lại trên test; vì vậy test chỉ chạy một lần, ở cuối.
5. **Phải kiểm tra chính cách đo.** Đã tìm và sửa 7 lỗi trong cách đo (3 ở đợt 3, 1 ở đợt 5, 1 ở đợt 10, 2 ở đợt 11), mỗi lỗi đều lộ ra vì một con số "trông không hợp lý".
6. **Model to hơn hay ít nén hơn chưa chắc tốt hơn.** Whisper medium không hơn small; Zipformer fp32 không hơn INT8. Cả hai chỉ chậm hơn.

## 6. Hướng tiếp theo

- **Thêm dữ liệu đúng miền** (văn bản PhoST, phụ đề phim) thay vì train lâu hơn, vì Marian đã gần bão hoà.
- **Bản dịch tạm:** đường cong phẳng cho thấy vấn đề nằm ở cách dịch bản tạm, không phải ở lượng từ đã nghe. Nên thử từng yếu tố một:
  ép bản dịch mới bắt đầu bằng phần đã khoá (bật/tắt), beam của bản tạm (1 / 2 / 4), số từ cuối bị bỏ qua (1 / 0).
- **Giọng Anh của người Việt:** Zipformer sai 26% trên bài TEDx. Có thể chạy so sánh LSTM transducer đã chuẩn bị, và nên lập một bộ dev
  giọng Việt nói tiếng Anh để đo đúng nhóm người dùng của app.
- Bộ đo nhất quán đại từ, xưng hô để đánh giá lại dịch có ngữ cảnh (E9); đo B trên ảnh thật.
