# Ứng dụng dịch Anh → Việt chạy cục bộ cho giọng nói, hình ảnh và video: tối ưu dựa trên dữ liệu và cải thiện nhận dạng giọng không chuẩn

<div class="info"><b>Môn:</b> Học máy nâng cao &nbsp;·&nbsp; <b>Sinh viên:</b> ………………………… &nbsp;·&nbsp; <b>MSSV:</b> ……………… &nbsp;·&nbsp; <b>Giảng viên:</b> …………………………<br>
<b>Mã nguồn:</b> github.com/yuanli84/Project_Machine_Learning_ADVANCED &nbsp;·&nbsp; <b>Nhật ký thực nghiệm đầy đủ:</b> BAO_CAO_TONG_HOP.md trong repo</div>

<div class="abstract"><b>Tóm tắt.</b> Đề tài xây dựng ứng dụng desktop dịch tiếng Anh sang tiếng Việt chạy hoàn toàn trên máy cá nhân (CPU), gồm ba
pipeline dùng chung một lõi dịch: dịch giọng nói trực tiếp (A), dịch chữ trong ảnh (B) và dịch video (C). Mọi thay đổi được quyết định bằng
thực nghiệm có kiểm soát: chỉnh trên tập dev, mỗi lần đổi một yếu tố, báo cáo trên tập test. Finetune Marian (75 MB) tăng COMET và tăng mạnh
BLEU với câu không dấu câu (11,48 → 29,33). Trên tập test, BLEU của C tăng 27,22 → 30,80 và của B (ảnh khó) tăng 29,82 → 32,26. Để xử lý giọng
không chuẩn, đề tài tự xây dựng bộ dữ liệu TED chia theo giọng người nói, có người nghe xác nhận nhãn và có nhãn tự sinh bằng Whisper large-v3
được lọc đồng thuận. Tự cân bằng âm lượng cùng finetune Zipformer trên 20,8 giờ dữ liệu đưa WER nhận dạng realtime trên tập dev theo giọng từ
21,66% xuống 16,51% (giọng Việt 22,66 → 14,14%), không làm kém đi trên giọng chuẩn.</div>

## 1. Giới thiệu

**Bài toán.** Người dùng xem video, họp trực tuyến hoặc đọc tài liệu tiếng Anh cần bản dịch tiếng Việt tức thời. Các dịch vụ đám mây đòi gửi dữ
liệu ra ngoài. Ứng dụng của đề tài chạy cục bộ và bật thường trực, nên ràng buộc chính là **nhẹ** (ít RAM, chạy được bằng CPU) và **độ trễ thấp**.

**Đóng góp.** (1) Hệ thống ba pipeline với lõi dịch chung, mỗi thành phần được chọn bằng đo đạc trong đúng điều kiện triển khai (INT8, CPU).
(2) Bộ dữ liệu TED theo giọng tự xây dựng, kèm quy trình kiểm chứng phân việc giữa máy và người. (3) Cải thiện nhận dạng giọng không chuẩn bằng
tự cân bằng âm lượng và finetune Zipformer. (4) Phân tích các thử nghiệm thất bại: LoRA cho Whisper, dạy Marian dịch câu dở dang, glossary.

## 2. Hệ thống

Giao diện Electron + React gọi backend ASP.NET Core. Mỗi pipeline là một tiến trình Python trao đổi JSON theo dòng.

| Thành phần | Model | Dung lượng |
|---|---|---|
| Lõi dịch (A, B, C) | Marian opus-mt-en-vi **finetune E7**, CTranslate2 INT8 | 75 MB |
| A: phát hiện tiếng nói / nhận dạng realtime | Silero VAD / **Zipformer transducer streaming finetune C4**, INT8 | 2 MB / 68 MB |
| A: đặt dấu câu | CNN-BiLSTM (sherpa-onnx), INT8 | 7 MB |
| A, C: nhận dạng chính xác (chốt câu) | Whisper small.en (faster-whisper, INT8) | 464 MB |
| B: OCR | PP-OCRv4 (dò chữ) + en_PP-OCRv5 (đọc chữ) | ~15 MB |

**Pipeline A** dùng hai lượt. Âm thanh đi qua VAD, rồi tự cân bằng âm lượng (AGC), rồi Zipformer ra chữ liên tục. Chữ được đặt dấu câu và tách
câu. **Bản tạm** dịch ngay phần đã nghe (Marian beam 1) và khoá phần đã ổn định. Hết câu thì ra **bản chốt**: Whisper nghe lại đúng đoạn âm thanh
của câu, Marian dịch lại với beam 4. Beam 1 nhanh gấp 3 lần beam 4 nhưng kém khoảng 0,6 BLEU; chất lượng bão hoà ở beam 4.

## 3. Dữ liệu và phương pháp đánh giá

### 3.1 Dữ liệu và chỉ số

- **Dịch:** IWSLT'15 En–Vi (văn nói TED; dev tst2012, test tst2013), PhoMT (văn viết, 500 nghìn cặp dùng để train). Đã xoá 4.353 cặp train
  trùng dev/test. Chỉ số chính là **COMET**; BLEU và chrF++ ghi kèm.
- **Giọng nói:** PhoST (giọng TED thật; dev 31 bài, test 28 bài). Nhận dạng đo bằng **WER**, tách thành lỗi thay, xoá, chèn.
- **Ảnh (B):** bộ ảnh phụ đề cứng tự sinh, có thêm bộ khó (chữ nhỏ, nền phức tạp).

**Quy tắc thực nghiệm:** (1) chỉnh trên dev, test chỉ chạy cho cấu hình đầu và cuối; (2) mỗi lần đổi **một** yếu tố; (3) ngưỡng giữ hay bỏ đặt
**trước** khi chạy; (4) đo đúng điều kiện triển khai (INT8, CPU, tiền xử lý như app).

### 3.2 Bộ dữ liệu TED theo giọng (tự xây dựng)

Các bộ công khai không ghi người nói thuộc giọng nào, nên không đo được câu hỏi "app kém với giọng nào". Bộ dữ liệu mới lấy video TED/TEDx có phụ
đề do người làm, mỗi bài gồm âm thanh 16 kHz và các câu có mốc thời gian.

**Kiểm chứng của người là bắt buộc:**
- Đoán giọng theo từ khoá tìm kiếm chỉ đúng **46/74 bài (62%)** ở vòng 1. Phần lớn bài đoán sai hoá ra là người Mỹ (18/28).
- Model nhận dạng giọng tự động CommonAccent sai cả ở bài biết chắc nhãn, nên không dùng được để thay người.
- Ở vòng 2, đoán đúng 44% với giọng Nhật, 61% với giọng Việt (phụ đề người làm).

Vì vậy mọi bài đều được người nghe xác nhận (10 giây mỗi bài) trước khi dùng (Hình 1).

![Hình 1. Tỉ lệ máy đoán đúng giọng theo từ khoá, theo kết quả người nghe xác nhận (vòng 1: 74 bài; vòng 2: 328 bài).](hinh_nop/11_xac_nhan_giong.png)

**Nhãn tự sinh cho giọng Việt.** Rất ít video giọng Việt có phụ đề tiếng Anh do người làm, nên đề tài dùng **pseudo-labeling**. Whisper large-v3
chép lời, rồi chỉ giữ đoạn mà lời chép lệch ≤ 20% so với phụ đề tự động của YouTube (lọc đồng thuận), và bỏ đoạn có cụm từ lặp. Kiểm chứng
trên 12 bài có phụ đề người làm:
- Bộ lọc loại 58/62 đoạn bị vòng lặp chữ.
- Lỗi thay từ trên đoạn được giữ chỉ còn **2,90%**.

Nhãn tự sinh chỉ dùng cho tập train; dev và test luôn là phụ đề người làm.

![Hình 2. Thành phần lỗi của nhãn Whisper large-v3 so với phụ đề người làm (12 bài giọng Việt), trước và sau bộ lọc.](hinh_nop/10_nhan_whisper.png)

**Phân việc giữa máy và người.** Máy làm các bước lặp lại (tìm, tải, cắt câu, kiểm trùng với tập đánh giá cũ, chép lời, lọc). Người kiểm chứng
đúng những chỗ máy đã từng sai, theo mẫu ngẫu nhiên có seed cố định và tiêu chí chấm viết sẵn:

| Điểm kiểm chứng | Vì sao cần người | Trạng thái |
|---|---|---|
| Giọng người nói | đoán theo từ khoá đúng 44–74% | đã làm, toàn bộ 402 bài |
| Bộ lọc "âm thanh là tiếng Anh" | từng loại oan một bài | đang làm (15 bài bị loại) |
| Phụ đề khớp lời nói, mốc thời gian | phụ đề hay lược lời | đang làm (120 câu, 10 câu mỗi giọng) |
| Nhãn Whisper | large-v3 tự bịa vòng lặp chữ | đã so 12 bài; đang nghe 30 đoạn |
| Rò rỉ người nói giữa train và dev/test | một người có thể nói ở nhiều bài | máy lập danh sách, phát hiện 1 ca |

**Quy mô.** 161 bài phụ đề người làm (30,5 giờ) và 114 bài nhãn Whisper. Chia **theo bài** (một người nói chỉ thuộc một tập) để tránh điểm cao
giả. Tập train của lần finetune cuối là **20,8 giờ** sau khi lọc câu có phụ đề lệch lời nói (WER giữa Whisper và phụ đề > 0,3).

## 4. Thực nghiệm và kết quả

### 4.1 Lõi dịch Marian

Finetune từ `Helsinki-NLP/opus-mt-en-vi` (lr 5e-5, 10.000 bước) trên IWSLT (lặp 3 lần) + PhoMT. 30% câu được thêm nhiễu kiểu đầu ra ASR (viết
thường, bỏ dấu câu), vì app luôn dịch chữ từ ASR/OCR.

**Phát hiện quan trọng:** Marian gốc cần token đích `>>vie<<`. Chỉ thêm token, không train, đã tăng 3,5 BLEU. So với mốc **đã có token**, phần
lớn mức tăng ban đầu của finetune thực chất là do mốc thiếu token. Vì vậy model cuối (E7) được train với token, đúng như lúc dùng.

| Test | Marian gốc + token | **E7** |
|---|---|---|
| IWSLT tst2013 BLEU / COMET | 36,79 / 86,18 | **37,49 / 86,60** |
| PhoMT test BLEU / COMET | 33,68 / 83,69 | **36,22 / 84,18** |
| Câu không dấu câu (dev), BLEU | 11,48 | **29,33** |

NLLB-200-600M finetune có COMET cao hơn E7 chỉ 0,18 (IWSLT) và 0,95 (PhoMT), nhưng nặng gấp 8,5 lần (636 so với 75 MB), chậm gấp 4 lần, và
không theo kịp bản chốt realtime. Vì vậy E7 được chọn.

### 4.2 Tối ưu ba pipeline: kết quả trên tập test

Các thay đổi chính:
- **B:** đổi model đọc chữ từ bản tiếng Trung sang bản tiếng Anh (WER OCR 31,5% → 1,8%; bản cũ bỏ dấu cách giữa các từ tiếng Anh), và phóng ảnh
  tự động khi chữ cao dưới 22 px.
- **C:** Whisper dùng câu trước làm ngữ cảnh, thêm token cho Marian.
- **A:** Zipformer lớn, Whisper beam 3.

Tắt Whisper ở A làm WER câu chốt tăng từ 5,2% lên 17,0%, nên lượt nghe lại là bắt buộc.

![Hình 3. Tập test, chạy một lần cho cấu hình ban đầu và cấu hình sau tối ưu (trước các cải tiến nhận dạng ở mục 4.3).](hinh_nop/02_test_truoc_sau.png)

### 4.3 Nhận dạng giọng không chuẩn: tự cân bằng âm lượng và finetune Zipformer

Đo theo giọng (mỗi câu cắt theo mốc thời gian, nghe như lượt hai của app) cho thấy Zipformer, khâu tạo bản tạm, sai nhiều nhất: WER dev 26,47%.

**Tự cân bằng âm lượng (AGC).** Giọng Nhật có WER **82,53%**. Phân tích cho thấy nguyên nhân không phải giọng: bài dev giọng Nhật có âm lượng
RMS 0,0095, nhỏ hơn trung vị của bộ dữ liệu khoảng 8 lần, và Zipformer gần như không ra chữ (lỗi xoá 70%). AGC ước lượng âm lượng lời nói
trên các đoạn có tiếng và chỉ khuếch đại (hệ số 1–20) về mức mục tiêu 0,07. Mức này là trung vị của bộ dữ liệu, không chọn tuỳ ý. Kết quả: WER
26,47 → **21,94%**, giọng Nhật 82,53 → 33,43%, các giọng khác không đổi.

![Hình 4. 8 giây của bài dev giọng Nhật trước và sau khi tự cân bằng âm lượng.](hinh_nop/13_agc_minh_hoa.png)

**Finetune Zipformer.** Model gốc chỉ được train trên LibriSpeech (người Mỹ đọc sách). Bản ONNX INT8 trong app không train tiếp được, nên
finetune từ checkpoint PyTorch bằng icefall (Docker, GPU RTX 4060), giữ nguyên kiến trúc streaming, rồi xuất lại INT8 cùng cỡ.
- Lr 0,002, 15 epoch; chọn epoch có loss dev thấp nhất.
- **C3** dùng 4,0 giờ dữ liệu, mỗi giọng tối đa 41,4 phút.
- **C4** giữ nguyên công thức, **chỉ tăng dữ liệu lên 20,8 giờ**. Loss dev thấp nhất ở epoch 9, sau đó tăng (bắt đầu học thuộc).

| WER %, dev v2 (1.392 câu) | Gốc + AGC | C3 (4,0 giờ) | **C4 (20,8 giờ)** |
|---|---|---|---|
| **Chung** | 21,66 | 18,73 | **16,51** |
| Việt / Hàn / Nhật | 22,66 / 28,22 / 26,44 | 18,75 / 21,31 / 22,70 | **14,14 / 16,00 / 18,22** |
| Châu Phi / Ấn Độ | 25,44 / 22,39 | 22,04 / 19,91 | 22,17 / 19,31 |
| PhoST dev (giọng chuẩn, nguyên bài) | 15,42 (gốc) | 14,59 | 14,76 |

![Hình 5. WER theo giọng trên dev v2 của Zipformer gốc + AGC, C3 và C4.](hinh_nop/18_C4_so_sanh.png)

**Nhận xét:**
1. Thêm dữ liệu giảm WER ở 8/9 giọng, mạnh nhất ở các giọng có nhiều dữ liệu mới. Giọng ít dữ liệu (châu Phi 18 phút, Ấn 28 phút) gần như
   đứng yên.
2. Không quên giọng chuẩn: trên PhoST, C4 chênh C3 0,17 điểm và vẫn tốt hơn bản gốc.
3. **Rò rỉ người nói:** kiểm tra tên người nói phát hiện một bài dev giọng Việt có cùng người nói với 2 bài train. Bỏ bài này, C4 vẫn hơn C3:
   16,79% so với 18,67%. Trên bài dev giọng Việt còn lại, WER giảm 18,15 → 14,59%.

C4 được đưa vào ứng dụng.

### 4.4 LoRA cho Whisper base.en (không đưa vào ứng dụng)

Mục tiêu: base.en (nhanh gấp đôi small.en) đạt độ chính xác tốt hơn trên giọng không chuẩn. Đo theo đúng cách app gọi Whisper, base.en gốc có
WER 14,37%. Sáu lần thử, mỗi lần đổi một yếu tố (Hình 6):
- Đổi lr (B2): không hết lặp chữ.
- Lọc nhãn nhiễu (B3): không hết lặp chữ.
- Chỉ sửa encoder (B4): lặp nặng hơn.

Đọc trực tiếp đầu ra của model mới tìm ra nguyên nhân: những mẩu lời thiếu nhãn ở mép đoạn train làm model mất khả năng biết khi nào dừng.
Vòng lặp chỉ hết khi có **đồng thời** mép đoạn sạch và LoRA chỉ ở encoder (B5: 14,63%). B5 nghe nhầm ít hơn ở 5/7 giọng nhưng tổng WER chỉ
ngang bản gốc, nên chưa dùng.

![Hình 6. WER tập dev của các lần LoRA cho Whisper base.en; đường chấm là base.en gốc.](hinh_nop/08_whisper_lora.png)

### 4.5 Các thử nghiệm khác

| Thử nghiệm | Kết quả | Quyết định |
|---|---|---|
| Dạy Marian dịch câu dở dang (prefix augmentation, E10) | Độ chính xác bản tạm +0,68 / +0,25 ở mức nghe 25% / 50% câu, −0,48 / −0,58 ở 75% / 100%; ngưỡng đặt trước là +1 | Bỏ |
| Glossary 1.172 mục soạn tay (G0) | Làm giảm chrF++ (TED 55,58 → 55,12), vì cách áp thay thuật ngữ làm méo câu nguồn | Sửa |
| Glossary G3: dịch thường trước, chỉ áp khi bản dịch thiếu thuật ngữ; bỏ 70 mục có hại | TED 55,90, IWSLT 53,82 (không glossary: 55,58 / 53,93) | Giữ |
| Tự giữ nguyên tên riêng | Văn bản: lỗi tên −58%; giọng thật PhoST: BLEU −0,36 | Tắt |

Thí nghiệm E10 cho một phát hiện phụ: trên chữ sạch, bản tạm tốt dần khi nghe thêm (70,6 → 89,2), nhưng trên cả pipeline với giọng thật thì gần như
phẳng (56,4 → 60,2). Phần lớn khoảng cách của bản tạm nằm ở **khâu nghe**, không ở khâu dịch. Kết luận này dẫn đến hướng cải thiện Zipformer ở
mục 4.3.

## 5. Thảo luận

1. **Mốc so sánh phải đúng điều kiện triển khai.** Thiếu token `>>vie<<` làm mốc thấp 3,5 BLEU, khiến finetune trông tốt hơn thực tế.
2. **Phải kiểm tra chính phép đo.** Đề tài tìm và sửa 7 lỗi trong cách đo, ví dụ bộ đo Whisper không gọi Whisper giống như app. Mỗi lỗi đều lộ ra vì một
   con số "trông không hợp lý".
3. **Dữ liệu quan trọng hơn mô hình.** Cùng công thức train, tăng dữ liệu từ 4 lên 20,8 giờ giảm thêm 2,22 điểm WER. Model lớn hơn hoặc ít nén
   hơn (Whisper medium, Zipformer fp32) không tốt hơn, chỉ chậm hơn.
4. **Máy làm, người kiểm ở đúng chỗ máy hay sai.** Đoán nhãn bằng từ khoá sai 38%, Whisper large-v3 tự bịa vòng lặp, và rò rỉ người nói làm WER
   giọng Việt trông tốt hơn thực tế khoảng 0,45 điểm. Mỗi điểm kiểm chứng của người được đặt tại một chỗ máy đã từng sai.
5. **Dev lạc quan hơn test.** Lợi ích +0,49 BLEU của một cấu hình A trên dev không lặp lại trên test. Vì vậy test chỉ chạy một lần, ở cuối.

## 6. Hạn chế và hướng phát triển

- Kết quả C4 mới đo trên **dev**. Tập test theo giọng sẽ chỉ chạy một lần cho cấu hình cuối.
- Các giọng ít dữ liệu (châu Phi, Ấn Độ, Mỹ Latin) chưa cải thiện. Cần thu thập thêm đúng các giọng này.
- Các điểm người kiểm chứng chất lượng phụ đề, ngưỡng lọc và nhãn Whisper đang thực hiện. Sau đó sẽ train lại (C5) đúng công thức C4 để đo
  riêng giá trị của bước kiểm chứng.
- Dữ liệu TED (CC BY-NC-ND) và video khác chỉ dùng nội bộ cho đồ án, không phát tán lại; repo chỉ chia sẻ model tự train và script.

## Tài liệu tham khảo

1. Tiedemann J., Thottingal S. *OPUS-MT: Building open translation services for the World.* EAMT 2020.
2. Radford A. et al. *Robust Speech Recognition via Large-Scale Weak Supervision* (Whisper). ICML 2023.
3. Yao Z. et al. *Zipformer: A faster and better encoder for automatic speech recognition.* ICLR 2024; bộ công cụ k2/icefall, sherpa-onnx.
4. Hu E. et al. *LoRA: Low-Rank Adaptation of Large Language Models.* ICLR 2022.
5. Gandhi S. et al. *Distil-Whisper: Robust knowledge distillation via large-scale pseudo labelling.* 2023.
6. Arivazhagan N. et al. *Re-translation versus streaming for simultaneous translation.* IWSLT 2020.
7. Rei R. et al. *COMET: A Neural Framework for MT Evaluation.* EMNLP 2020.
8. Doan L. et al. *PhoMT: A high-quality and large-scale benchmark dataset for Vietnamese-English machine translation.* EMNLP 2021.
9. Nguyen L. et al. *A High-Quality and Large-Scale Dataset for English-Vietnamese Speech Translation* (PhoST). Interspeech 2022.
10. Cettolo M. et al. *Overview of the IWSLT 2015 Evaluation Campaign.* IWSLT 2015.
11. NLLB Team. *No Language Left Behind: Scaling Human-Centered Machine Translation.* 2022.
