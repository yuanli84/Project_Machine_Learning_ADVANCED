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

**Kết luận hướng B:**
1. Vòng lặp chữ cần **hai điều kiện cùng lúc** mới hết: mép đoạn train sạch, **và** không sửa decoder. Thiếu một trong hai là lặp. Sửa decoder trên
   chỉ khoảng 4 giờ dữ liệu làm hỏng khả năng biết khi nào dừng của Whisper; còn encoder (phần nghe) thì sửa được an toàn.
2. Cấu hình đúng (B5) **ngang** base.en gốc (14,63 so với 14,37), và nghe nhầm ít hơn ở 5/7 giọng, nhưng **chưa vượt được**. Với lượng dữ liệu hiện
   có, mục tiêu "base.en đạt gần small.en (11,50%)" chưa đạt. **Không đưa model nào của hướng B vào app**; bản chốt vẫn dùng small.en gốc.
3. Hướng tiếp theo nếu tiếp tục B: **thêm dữ liệu** (cấu hình B5 đã đúng, vấn đề còn lại là lượng dữ liệu: 2–4 người nói mỗi giọng), rồi chạy lại B5.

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

---

## 4. Cấu hình hiện tại của app

| Pipeline | Cấu hình |
|---|---|
| Chung | Glossary G3 (1.102 mục) với cách áp "dịch thường trước", cho cả A, B, C (đợt 10) |
| **A** | Silero VAD → tự cân bằng âm lượng (AGC, mục tiêu RMS 0,07, đợt 11) → Zipformer lớn **finetune TED theo giọng (C3, đợt 12)** INT8 → đặt dấu câu → tách câu (≤ 24 từ) → bản tạm: chờ 4 từ, dịch lại mỗi 2 từ mới, bỏ 1 từ cuối, khoá phần trùng qua 2 bản dịch, Marian E7 beam 1 → bản chốt: Whisper small.en beam 3 (đệm 0,4 s), Marian E7 beam 4. Whisper chạy sớm: tắt. Giữ tên riêng: tắt |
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
