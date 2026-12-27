# Giải thích báo cáo nộp: hiểu từng mục và chuẩn bị trả lời thầy

## Cách dùng tài liệu này

Tài liệu đi **theo đúng thứ tự mục của bản nộp** (`BAO_CAO_NOP.pdf`): Tóm tắt, rồi mục 1 đến 6. Mỗi mục gồm ba phần:

- **Bản nộp viết gì:** tóm lại ý chính, dùng đúng con số như trong bản nộp.
- **Giải thích:** nghĩa của khái niệm, vì sao làm như vậy, đọc con số thế nào.
- **Thầy có thể hỏi:** câu hỏi kèm gợi ý trả lời, chỉ dựa trên những gì có trong bản nộp và nhật ký thực nghiệm.

**Mọi con số trong tài liệu này đều trùng với bản nộp** (hoặc lấy từ nhật ký đầy đủ `BAO_CAO_TONG_HOP.md`, có ghi rõ). Nếu thấy chỗ nào lệch, bản
nộp là bản chuẩn. Số hình (Hình 1–6) là số hình **trong bản nộp**.

Cuối tài liệu có **từ điển thuật ngữ** và **danh sách câu hỏi tổng hợp** để ôn nhanh.

---

## Tóm tắt

**Bản nộp viết gì.** App dịch Anh → Việt chạy trên máy cá nhân, ba pipeline (A giọng nói, B ảnh, C video) dùng chung lõi dịch Marian. Mọi quyết định
đều qua thực nghiệm. Năm kết quả chính:
1. Finetune Marian: câu không dấu câu từ BLEU 11,48 lên 29,33.
2. Tập test: C tăng BLEU 27,22 → 30,80; B (ảnh khó) tăng 29,82 → 32,26.
3. Tự xây bộ dữ liệu TED chia theo giọng.
4. Tự cân bằng âm lượng + finetune Zipformer: WER dev theo giọng 21,66% → 16,51%; giọng Việt 22,66 → 14,14%.
5. Không làm kém đi trên giọng chuẩn.

**Giải thích.** Tóm tắt trả lời bốn câu: làm cái gì (app dịch local), làm thế nào (thực nghiệm có kiểm soát), kết quả chính (các con số), điểm
mới (bộ dữ liệu theo giọng, cải thiện giọng không chuẩn).

Hai con số đáng nhớ nhất là **11,48 → 29,33** (Marian) và **21,66 → 16,51** (nhận dạng).

**Thầy có thể hỏi:**
- *"Tóm lại đóng góp học máy chính của em là gì?"* → Ba thứ. Một là **finetune có kiểm soát**: Marian, Zipformer, và LoRA cho Whisper. Hai là
  **xây dữ liệu**: bộ TED theo giọng, có nhãn tự sinh (pseudo-labeling) được lọc và kiểm chứng. Ba là **phương pháp đánh giá đúng**: chia
  dev/test, đổi một yếu tố mỗi lần, phát hiện rò rỉ và lỗi đo.

---

## 1. Giới thiệu

**Bản nộp viết gì.** Bài toán: dịch tức thời, chạy cục bộ (không gửi dữ liệu ra ngoài), bật thường trực nên phải **nhẹ** và **trễ thấp**. Bốn đóng
góp: hệ thống 3 pipeline; bộ dữ liệu TED theo giọng; cải thiện giọng không chuẩn; phân tích các thử nghiệm thất bại.

**Giải thích.**
- *Chạy cục bộ (local):* model nằm trên máy người dùng, không cần mạng. Đổi lại phải dùng model nhỏ, chạy được bằng CPU. Đây là ràng buộc chi
  phối mọi lựa chọn về sau, ví dụ chọn Marian 75 MB thay vì NLLB 636 MB.
- *Thử nghiệm thất bại cũng là đóng góp:* trong học máy, biết một hướng **không** hiệu quả, và **vì sao**, cũng có giá trị, vì nó giúp người sau
  khỏi phải thử lại.

**Thầy có thể hỏi:**
- *"Sao không dùng Google Translate hay ChatGPT?"* → Vì cần chạy cục bộ: riêng tư, không cần mạng, không tốn phí, độ trễ ổn định. App bật
  thường trực nên ràng buộc chính là nhẹ.
- *"Ứng dụng thực tế là gì?"* → Xem video, họp trực tuyến hoặc livestream tiếng Anh có phụ đề Việt ngay (A); dịch chữ trên màn hình hay ảnh
  (B); dịch cả video, xuất file phụ đề .srt (C).

---

## 2. Hệ thống

**Bản nộp viết gì.** Bảng model: Marian E7 (75 MB), Silero VAD (2 MB), Zipformer finetune C4 (68 MB), đặt dấu câu CNN-BiLSTM (7 MB),
Whisper small.en (464 MB), OCR PP-OCRv4 + en_PP-OCRv5 (~15 MB). Pipeline A chạy hai lượt: **bản tạm** (Zipformer + Marian beam 1) và **bản chốt**
(Whisper + Marian beam 4). Beam 1 nhanh gấp 3 lần beam 4, kém khoảng 0,6 BLEU; chất lượng bão hoà ở beam 4.

**Giải thích từng thành phần:**

| Thành phần | Làm gì | Vì sao chọn |
|---|---|---|
| **Marian** (opus-mt-en-vi) | Model dịch kiến trúc Transformer encoder–decoder, train sẵn cho Anh → Việt | Nhỏ, nhanh; finetune thêm cho văn nói (bản E7) |
| **CTranslate2 INT8** | Thư viện chạy model nhanh trên CPU; INT8 = lưu trọng số bằng số nguyên 8 bit thay vì số thực 32 bit | Nhỏ đi khoảng 4 lần, nhanh hơn, độ chính xác gần như không đổi |
| **Silero VAD** | Phát hiện đoạn nào có tiếng người nói (Voice Activity Detection) | Không đưa đoạn im lặng hay nhạc vào nhận dạng |
| **Zipformer streaming** | Model nhận dạng giọng nói **ra chữ liên tục** khi đang nghe, kiểu transducer | Đủ nhanh cho realtime trên CPU |
| **Đặt dấu câu** | Thêm dấu chấm, phẩy, chữ hoa cho chữ Zipformer | Zipformer ra chữ thường không dấu; Marian cần câu có dấu để dịch tốt |
| **Whisper small.en** | Model nhận dạng mạnh hơn nhưng chậm hơn, nghe cả đoạn rồi mới ra chữ | Dùng để **chốt** câu chính xác |
| **PP-OCR** | Dò vùng có chữ, rồi đọc chữ trong ảnh | Model đọc chữ bản tiếng Anh (en_PP-OCRv5) |

**Vì sao A cần hai lượt?** Zipformer nhanh nhưng sai nhiều; Whisper chính xác nhưng phải đợi hết câu. Vì vậy:
- Người xem thấy **bản tạm** gần như ngay lập tức.
- Khoảng 2 giây sau, **bản chốt** chính xác hơn thay vào.

**Beam là gì?** Khi sinh câu từng từ, model giữ song song **k** câu dở dang tốt nhất (beam k). Beam 1 chỉ giữ 1 hướng: nhanh nhưng dễ đi sai.
Beam 4 giữ 4 hướng, chọn câu tổng điểm cao nhất: chậm hơn nhưng chuẩn hơn. Bản tạm cần nhanh nên dùng beam 1; bản chốt cần chuẩn nên dùng beam 4.

**Thầy có thể hỏi:**
- *"Transducer khác Whisper thế nào?"* → Whisper là encoder–decoder: nghe hết đoạn âm thanh rồi mới sinh chữ, nên chính xác nhưng có độ trễ.
  Transducer (Zipformer) xử lý từng khúc âm thanh nhỏ và ra chữ ngay, phù hợp streaming nhưng kém chính xác hơn.
- *"Vì sao beam 4 mà không 8?"* → Đã đo beam 1, 2, 4, 6, 8: chất lượng bão hoà ở 4; tăng nữa chỉ chậm hơn.
- *"INT8 có làm giảm chất lượng không?"* → Đã đo Zipformer INT8 so với fp32 (bản gốc 252 MB): WER chênh 0,01–0,17 điểm, nhưng fp32 chậm hơn
  khoảng 1,5 lần và tốn gấp đôi RAM. (Số này ở nhật ký, đợt 7.)

---

## 3. Dữ liệu và phương pháp đánh giá

### 3.1 Dữ liệu và chỉ số

**Bản nộp viết gì.**
- Dữ liệu: IWSLT'15 (văn nói TED, dev tst2012, test tst2013), PhoMT (văn viết, 500 nghìn cặp train). Đã xoá 4.353 cặp train trùng dev/test.
- Chỉ số: **COMET** là chính, BLEU và chrF++ kèm theo; PhoST đo nhận dạng bằng **WER**.
- Bốn quy tắc thực nghiệm.

**Giải thích các chỉ số:**

| Chỉ số | Đo gì | Cách hiểu |
|---|---|---|
| **BLEU** | Bản dịch máy trùng bao nhiêu cụm từ (1–4 từ) với bản dịch người làm | 0–100, cao là tốt. Nhược điểm: dịch đúng nghĩa nhưng khác chữ vẫn bị trừ điểm |
| **chrF++** | Giống BLEU nhưng so theo **ký tự** và từ | Ổn định hơn BLEU với tiếng Việt (nhiều âm tiết) |
| **COMET** | Một model mạng nơ-ron chấm bản dịch, đã học từ điểm do người chấm | Sát với đánh giá của người nhất, nên làm chỉ số chính |
| **WER** | Tỉ lệ lỗi từ của nhận dạng = (thay + xoá + chèn) / số từ đúng | 0% là hoàn hảo; có thể vượt 100% nếu chèn quá nhiều |

*Ví dụ WER:* đáp án "tôi đi học" (3 từ), model nghe ra "tôi đi chơi rồi": 1 thay ("học" → "chơi") + 1 chèn ("rồi") = 2 lỗi / 3 từ = 66,7%.
- **Thay** (nghe nhầm) phản ánh khả năng nghe giọng.
- **Xoá** (bỏ sót) hay gặp khi âm thanh nhỏ.
- **Chèn** (thêm chữ) hay gặp khi model bịa hoặc khi phụ đề lược bớt lời.

**Bốn quy tắc thực nghiệm, vì sao:**
1. **Dev để chỉnh, test để báo cáo.** Nếu chỉnh nhiều lần trên test, ta vô tình chọn cấu hình "hợp" với test, và số báo cáo sẽ đẹp hơn thực tế.
   Test chỉ chạy cho cấu hình đầu và cuối.
2. **Mỗi lần đổi một yếu tố.** Đổi hai thứ cùng lúc thì không biết thứ nào gây ra kết quả.
3. **Đặt ngưỡng trước khi chạy.** Tránh việc nhìn kết quả rồi mới đặt tiêu chí cho "vừa" kết quả.
4. **Đo đúng điều kiện triển khai.** Model trên GPU có thể tốt, nhưng app chạy INT8 trên CPU; phải đo đúng như app thì số mới có nghĩa.

*Vì sao xoá 4.353 cặp train trùng dev/test?* Nếu model đã thấy câu đó lúc train, thì khi chấm nó chỉ "nhớ" lại, và điểm sẽ cao giả. Đây gọi là
**rò rỉ dữ liệu** (data leakage).

**Thầy có thể hỏi:**
- *"Vì sao chọn COMET làm chỉ số chính?"* → BLEU chỉ đếm trùng chữ nên phạt cả những bản dịch đúng nghĩa nhưng dùng từ khác. COMET là model đã
  học từ điểm người chấm, nên sát với đánh giá của người hơn. BLEU và chrF++ vẫn ghi kèm để so với các nghiên cứu khác.
- *"Khác nhau giữa dev và test?"* → Dev dùng để chọn cấu hình (được nhìn nhiều lần). Test được giữ kín, chỉ chạy một lần ở cuối để báo cáo trung
  thực.

### 3.2 Bộ dữ liệu TED theo giọng (tự xây dựng)

**Bản nộp viết gì.**
- Các bộ công khai không ghi giọng người nói, nên phải tự xây. Đoán giọng theo từ khoá chỉ đúng **46/74 (62%)** ở vòng 1; phần lớn bài sai là người
  Mỹ (18/28). Model CommonAccent sai cả bài biết chắc nhãn. Vòng 2: Nhật đúng 44%, Việt 61%.
- Nhãn tự sinh bằng Whisper large-v3, có lọc đồng thuận ≤ 20% và lọc vòng lặp: loại 58/62 đoạn lặp, lỗi thay từ còn **2,90%**. Nhãn tự sinh chỉ
  dùng cho train.
- Bảng phân việc máy/người (5 điểm kiểm chứng).
- Quy mô: 161 bài phụ đề người làm (30,5 giờ), 114 bài nhãn Whisper. Chia theo bài. Train cuối 20,8 giờ sau khi bỏ câu có WER(Whisper, phụ đề) > 0,3.

**Giải thích.**

*Một bài trong bộ dữ liệu trông như thế nào* (hình phụ, không có trong bản nộp): file âm thanh cả bài, cộng danh sách câu, mỗi câu có giây bắt
đầu, giây kết thúc, lời tiếng Anh, lời tiếng Việt. Cắt âm thanh theo hai mốc thời gian là ra đúng câu đó.

![Hình phụ A. Một đoạn 22 giây của một bài: dạng sóng âm thanh và 4 câu với mốc thời gian.](hinh_nop/14_cau_truc_du_lieu.png)

*Vì sao đoán giọng theo từ khoá hay sai?* Tìm "TEDxTokyo" vẫn ra nhiều người nước ngoài sống ở Nhật; tìm "người Úc nói TED" vẫn ra người Mỹ, vì người
Mỹ chiếm phần lớn TED. Nếu không có người nghe lại, bộ "cân bằng theo giọng" thực chất vẫn thiên về giọng Mỹ, và mọi kết luận theo giọng sẽ sai.
Hình 1 cho thấy tỉ lệ đúng dao động từ 0% (Úc) đến 100% tuỳ giọng.

*Pseudo-labeling (nhãn tự sinh) là gì?* Dùng một model mạnh (Whisper large-v3, quá nặng để chạy trong app) chép lời cho video **không có phụ đề**, rồi
lấy lời chép đó làm "đáp án" để train model nhỏ hơn. Cách này giống cách làm distil-whisper.

*Rủi ro:* model mạnh cũng sai, ví dụ bịa vòng lặp (một câu cảm ơn khán giả lặp khoảng 30 lần) hoặc bịa câu lúc có nhạc. Vì vậy có hai bộ lọc:
- **Lọc đồng thuận:** chỉ giữ đoạn mà large-v3 và phụ đề tự động của YouTube (một hệ thống độc lập) nghe ra gần giống nhau (lệch ≤ 20%). Hai hệ
  thống độc lập cùng sai giống nhau là hiếm.
- **Lọc vòng lặp:** bỏ đoạn có cụm 2–5 từ lặp từ 3 lần trở lên.

*Đọc Hình 2:*
- Trước lọc, phần lớn lỗi là **chèn** (bịa chữ, 10,51%).
- Sau lọc, chèn giảm còn 5,69%, và lỗi **thay** (nghe nhầm) chỉ 2,90%, ngang mức Whisper small.en trên giọng Việt.
- Xoá tăng lên 5,96% là do ranh giới đoạn của hai cách chia không trùng nhau, chưa chắc là lỗi nhãn.
- Đổi lại, chỉ khoảng 30% số đoạn được giữ.

*Vì sao nhãn tự sinh chỉ dùng cho train?* Đáp án của dev/test phải đáng tin tuyệt đối, nên dùng phụ đề do người làm. Nếu đáp án cũng do máy tạo, thì
model càng giống máy tạo nhãn sẽ càng được điểm cao, dù không đúng hơn.

*Vì sao chia theo bài?* Mỗi bài là một người nói. Nếu chia theo câu, cùng một người sẽ có câu ở train và câu ở test: model đã quen giọng người đó,
điểm test sẽ cao giả.

*Ngưỡng 0,3 nghĩa là gì?* Với mỗi câu train, cho Whisper small.en nghe và so với phụ đề. Lệch quá 30% số từ thì khả năng cao là phụ đề lược lời
hoặc lệch thời gian, nên bỏ câu đó (khoảng 10,9% số câu, theo nhật ký). Ngưỡng chọn theo phân bố số liệu, trước khi train.

*Bảng phân việc máy/người:* máy làm việc lặp lại; người kiểm đúng chỗ máy đã từng sai. "Toàn bộ 402 bài" = 74 bài vòng 1 + 328 bài vòng 2.
"120 câu" = 10 câu ngẫu nhiên mỗi giọng (seed cố định), nghe từng câu và chấm ba tiêu chí: lời tiếng Anh, mốc thời gian, bản tiếng Việt.
Hai trạng thái cần hiểu đúng:
- "**đang làm**": người làm đề tài đang chấm theo tài liệu kiểm chứng đã tạo sẵn.
- "**máy lập danh sách, phát hiện 1 ca**" (rò rỉ người nói): máy đã đối chiếu tên người nói giữa các tập và tìm ra một người nói có bài ở cả dev lẫn
  train (xem mục 4.3).

**Thầy có thể hỏi:**
- *"Nhãn do máy tạo thì tin được không?"* → Đã kiểm chứng trên 12 bài có phụ đề người làm: sau lọc, lỗi nghe nhầm 2,90%. Bộ lọc đồng thuận loại
  58/62 đoạn bị vòng lặp. Nhãn máy chỉ dùng để train, không dùng để chấm.
- *"Vì sao không dùng model tự động để nhận diện giọng?"* → Đã thử CommonAccent: model gần như không phân biệt được, và sai cả bài biết chắc nhãn
  (ví dụ người Nigeria bị đoán giọng Anh). Nhiều khả năng vì model học trên giọng đọc qua micro máy tính (Common Voice), còn TED là giọng diễn
  thuyết trên sân khấu.
- *"Bộ dữ liệu có cân bằng giữa các giọng không?"* → Chưa. Giọng Việt và Nhật nhiều (mục tiêu chính), giọng châu Phi và Ấn ít. Mục 4.3 cho thấy
  hệ quả: giọng ít dữ liệu gần như không cải thiện. Đây là hạn chế đã ghi ở mục 6.
- *"Bản quyền dữ liệu?"* → TED là CC BY-NC-ND: dùng phi thương mại cho đồ án được, nhưng không phát tán lại. Repo chỉ chia sẻ model tự train và
  script.

---

## 4. Thực nghiệm và kết quả

### 4.1 Lõi dịch Marian

**Bản nộp viết gì.**
- Finetune lr 5e-5, 10.000 bước, IWSLT lặp 3 lần + PhoMT, 30% câu thêm nhiễu kiểu ASR.
- Phát hiện: token `>>vie<<` một mình đã tăng 3,5 BLEU, nên so với mốc đúng thì phần lớn mức tăng ban đầu là do mốc thiếu token.
- Bảng: IWSLT 36,79/86,18 → **37,49/86,60**; PhoMT 33,68/83,69 → **36,22/84,18**; câu không dấu câu 11,48 → **29,33**.
- NLLB chỉ hơn 0,18 / 0,95 COMET nhưng nặng 8,5 lần, chậm 4 lần.

**Giải thích.**
- *Finetune:* lấy model đã train sẵn, train tiếp trên dữ liệu của mình với **learning rate (lr) nhỏ**, để model học thêm mà không quên kiến thức cũ.
  Lr quá lớn làm model quên bớt kiến thức gốc; thử lr 1e-4 (E5) cho kết quả kém hơn.
- *IWSLT lặp 3 lần:* IWSLT là văn nói TED (đúng miền của app) nhưng ít câu hơn PhoMT nhiều. Lặp lại để model không bị lấn át bởi văn viết.
- *Nhiễu kiểu ASR:* chữ đưa vào Marian trong app đến từ nhận dạng giọng nói hoặc OCR, thường viết thường và thiếu dấu câu. Train với 30% câu như
  vậy giúp model quen; vì thế câu không dấu câu tăng mạnh nhất (11,48 → 29,33).
- *Token `>>vie<<`:* model opus-mt-en-vi được huấn luyện để nhận một token ở đầu câu báo ngôn ngữ đích. Thiếu token thì nó dịch kém hẳn.
  **Bài học:** so finetune với mốc thiếu token thì finetune trông tốt hơn thực tế. Mốc so sánh phải là model gốc **dùng đúng cách**.
- *Vì sao chọn Marian thay NLLB:* chênh dưới 1 điểm COMET, đổi lại nhẹ hơn 8,5 lần, nhanh hơn 4 lần, và theo kịp realtime. Với app bật thường trực,
  đánh đổi này đáng.

**Thầy có thể hỏi:**
- *"E7 là gì, E1–E6 đâu?"* → Mỗi chữ E là một lần train, mỗi lần đổi một yếu tố. E1 finetune; E2 bỏ câu trùng dev/test; E3 lọc độ dài (bỏ); E4a lặp
  IWSLT 3 lần; E5 lr 1e-4 (bỏ); E6 thêm nhiễu ASR; E7 = E6 có token trong câu nguồn. Bản nộp chỉ trình bày E7 và mốc đúng.
- *"Mức tăng +0,42 COMET trên IWSLT có ý nghĩa không?"* → Trên văn nói IWSLT thì tăng nhỏ, vì Marian gốc (có token) đã tốt. Lợi ích lớn nhất nằm ở
  câu không dấu câu (×2,6 BLEU), đúng loại đầu vào app gặp thường xuyên.

### 4.2 Tối ưu ba pipeline: kết quả trên tập test

**Bản nộp viết gì.**
- B: đổi model đọc chữ sang bản tiếng Anh, WER OCR 31,5% → 1,8% (bản cũ bỏ dấu cách); phóng ảnh tự động khi chữ < 22 px.
- C: Whisper dùng câu trước làm ngữ cảnh; thêm token.
- A: Zipformer lớn, Whisper beam 3.
- Tắt Whisper làm WER chốt tăng 5,2% → 17,0%.
- Hình 3: test trước/sau cho cả ba pipeline.

**Giải thích.**
- *Lỗi OCR 31,5%:* model đọc chữ mặc định train cho tiếng Trung. Tiếng Trung không có dấu cách, nên model ra "thekey" thay vì "the key". Đổi sang
  model tiếng Anh thì lỗi gần như hết.
- *Phóng ảnh tự động:* chữ nhỏ quá thì đọc sai. Phóng ảnh luôn luôn thì chậm gấp đôi, nên chỉ phóng khi chữ thấp hơn 22 px.
- *Hình 3:* mỗi hàng là một phép đo trên **test**, thanh xám là cấu hình ban đầu, thanh xanh là sau tối ưu. Tất cả đều tăng: C tăng nhiều nhất
  (BLEU 27,22 → 30,80, COMET 77,80 → 82,09) vì hưởng cả finetune Marian lẫn token.
- *Lưu ý:* Hình 3 đo **trước** các cải tiến nhận dạng ở mục 4.3 (AGC, C3, C4). Cấu hình cuối cùng chưa chạy test (xem mục 6).

**Thầy có thể hỏi:**
- *"Sao A tăng ít?"* → BLEU A trên PhoST test 31,87 → 32,55 (theo nhật ký). Bản chốt của A dùng Whisper (vốn đã tốt) và Marian; phần cải thiện lớn
  của A nằm ở **bản tạm** và ở các giọng không chuẩn, nên mới có mục 4.3.
- *"Vì sao không dùng Whisper cho cả bản tạm?"* → Whisper mất khoảng 1,7 s mỗi câu (theo nhật ký), không ra chữ liên tục được; bản tạm phải hiện
  trong vài chục mili giây.

### 4.3 Nhận dạng giọng không chuẩn: tự cân bằng âm lượng và finetune Zipformer

**Bản nộp viết gì.**
- Zipformer sai nhiều nhất (WER dev 26,47%).
- **AGC:** giọng Nhật 82,53% là do bài quá nhỏ tiếng (RMS 0,0095, nhỏ hơn trung vị khoảng 8 lần, lỗi xoá 70%). AGC chỉ khuếch đại (×1–20) về
  0,07. WER 26,47 → 21,94%; Nhật 82,53 → 33,43%.
- **Finetune:** model gốc chỉ học LibriSpeech; finetune bằng icefall, lr 0,002, 15 epoch, chọn epoch có loss dev thấp nhất. C3 dùng 4,0 giờ (mỗi
  giọng ≤ 41,4 phút); C4 cùng công thức, 20,8 giờ, tốt nhất ở epoch 9.
- Bảng dev v2: 21,66 / 18,73 / **16,51**. Ba nhận xét: 8/9 giọng tốt lên; PhoST không quên (14,76); rò rỉ người nói, bỏ đi vẫn 16,79 so với 18,67.

**Giải thích.**

*Tên C1, C3, C4:* đây là các thí nghiệm của **hướng cải thiện Zipformer**, không liên quan pipeline C. Chữ C là tên hướng, số là lần thử:
C1 = AGC, C3 = finetune 4 giờ, C4 = finetune 20,8 giờ, C5 = sẽ train lại sau khi người kiểm chứng xong dữ liệu.

*RMS là gì?* Một số đo độ to trung bình của tín hiệu âm thanh (căn bậc hai của trung bình bình phương biên độ). RMS 0,0095 so với trung vị 0,0745
nghĩa là bài này nhỏ hơn bình thường khoảng 8 lần. Hình 4 cho thấy dạng sóng gốc gần như phẳng.

*Vì sao AGC chỉ khuếch đại, không giảm?* Mục tiêu là cứu âm thanh quá nhỏ; âm thanh to bình thường giữ nguyên để không làm hỏng. AGC chỉ đo âm lượng
trên đoạn có tiếng nói, để không khuếch đại tiếng ồn lúc im lặng. Mức 0,07 lấy theo trung vị của bộ dữ liệu, có căn cứ.

*Bài học quan trọng ở đây:* nhìn WER thì tưởng "giọng Nhật khó", nhưng thực ra là **âm lượng bản thu**. Không tách ra thì kết luận theo giọng sẽ sai.

*Vì sao phải dùng icefall và Docker?* File trong app là ONNX INT8: trọng số đã làm tròn và chỉ còn phần tính xuôi, nên không train tiếp được. Phải lấy
checkpoint PyTorch gốc và train bằng icefall trên GPU RTX 4060 (bộ công cụ của tác giả Zipformer), mà icefall chỉ chạy trên Linux, nên dùng Docker. Train xong lại
xuất ra ONNX INT8, cùng cỡ (68 MB), app không phải đổi gì.

*Epoch, loss, học thuộc (overfitting):*
- **1 epoch** = model học qua toàn bộ dữ liệu train một lượt.
- **Loss dev** = mức sai trên dữ liệu model không được học.
- Loss dev giảm nghĩa là model đang học được quy luật chung. Loss dev tăng lại trong khi vẫn train tiếp nghĩa là model bắt đầu **học thuộc** riêng
  dữ liệu train (overfitting). Vì vậy chọn epoch có loss dev thấp nhất: epoch 9 với C4 (hình phụ B).

![Hình phụ B. Loss dev của C4 theo epoch: thấp nhất ở epoch 9, sau đó tăng.](hinh_nop/19_C4_loss.png)

*Dev v2 là gì?* Khi thêm dữ liệu, mỗi giọng có đủ bài mới thì được thêm 1 bài vào dev (Ý, Nhật, Việt), thành **dev v2** (1.392 câu). Cả ba model
(gốc + AGC, C3, C4) đều được đo lại trên **cùng** dev v2, nên so sánh là công bằng. Số AGC 26,47 → 21,94% đo trên dev cũ (988 câu); đó là lý do số
"gốc + AGC" ở bảng là 21,66 chứ không phải 21,94.

*Bảng đầy đủ (giống bản nộp):*

| WER %, dev v2 (1.392 câu) | Gốc + AGC | C3 (4,0 giờ) | C4 (20,8 giờ) |
|---|---|---|---|
| Chung | 21,66 | 18,73 | 16,51 |
| Việt / Hàn / Nhật | 22,66 / 28,22 / 26,44 | 18,75 / 21,31 / 22,70 | 14,14 / 16,00 / 18,22 |
| Châu Phi / Ấn Độ | 25,44 / 22,39 | 22,04 / 19,91 | 22,17 / 19,31 |
| PhoST dev (giọng chuẩn, nguyên bài) | 15,42 (gốc) | 14,59 | 14,76 |

*Đọc bảng và Hình 5:*
- Ba giọng giảm mạnh nhất (Việt −4,61, Hàn −5,31, Nhật −4,48 so với C3) là những giọng có nhiều dữ liệu. Việt có 523 phút train, Nhật 281 phút (theo
  nhật ký). Hàn không có bài mới mà vẫn giảm; nhật ký ghi lý do có thể là nhờ giọng gần nhau và nhờ nhiều giờ hơn nói chung (chưa kiểm chứng).
- Châu Phi đứng yên (22,04 → 22,17) vì chỉ có 18 phút train: **muốn tốt lên giọng nào thì phải có dữ liệu của giọng đó**.
- PhoST (giọng chuẩn) 14,59 → 14,76: chênh rất nhỏ, vẫn tốt hơn bản gốc 15,42. Đây là kiểm tra "model có **quên** giọng chuẩn không" (catastrophic
  forgetting), và câu trả lời là không.

*Rò rỉ người nói:* một người (Hoang Huy Nguyen) có 1 bài ở dev và 2 bài ở train. Model đã nghe giọng người đó lúc train, nên chấm trên bài đó sẽ
được lợi. Cách xử lý trung thực là đo lại sau khi bỏ bài đó:
- C4 vẫn hơn C3: 16,79% so với 18,67%.
- Trên bài dev giọng Việt sạch còn lại: 18,15 → 14,59%.

Kết luận "thêm dữ liệu giúp ích" vẫn đúng; chỉ có độ lớn của mức cải thiện ở giọng Việt bị phóng đại một chút.

**Thầy có thể hỏi:**
- *"C3 và C4 khác nhau ở đâu?"* → **Chỉ khác lượng dữ liệu** (4,0 so với 20,8 giờ); công thức train giữ nguyên. Vì vậy mức giảm 18,73 → 16,51 là do
  dữ liệu.
- *"Sao C3 giới hạn 41,4 phút mỗi giọng mà C4 bỏ?"* → C3 ít dữ liệu nên giới hạn để không giọng nào lấn át. Giữ giới hạn ở C4 thì phải bỏ gần hết
  dữ liệu mới; ảnh hưởng tới giọng ít dữ liệu được đo riêng từng giọng.
- *"Chọn lr 0,002 thế nào?"* → Tác giả dùng 0,005 trên GigaSpeech, bộ lớn hơn nhiều. Dữ liệu của đề tài ít nên chọn nhỏ hơn, theo bài học từ thử
  nghiệm Whisper (lr lớn trên ít dữ liệu làm model học thuộc).
- *"Rò rỉ có làm sai kết luận không?"* → Không. Bỏ bài bị rò rỉ, C4 vẫn hơn C3 1,88 điểm. Phát hiện này còn cho thấy vì sao cần bước kiểm chứng
  rò rỉ.
- *"Có chạy test chưa?"* → Chưa. Theo quy tắc, test chỉ chạy một lần cho cấu hình cuối, sau C5. Các số ở mục 4.3 đều là dev.

### 4.4 LoRA cho Whisper base.en (không đưa vào ứng dụng)

**Bản nộp viết gì.**
- Mục tiêu: base.en (nhanh gấp đôi small.en) chính xác hơn với giọng không chuẩn. Base.en gốc 14,37%.
- Đổi lr (B2), lọc nhãn (B3), chỉ sửa encoder (B4) đều không hết lặp chữ.
- Nguyên nhân: mẩu lời thiếu nhãn ở mép đoạn train. Phải có **đồng thời** mép sạch và LoRA chỉ encoder (B5: 14,63%).
- B5 nghe nhầm ít hơn ở 5/7 giọng nhưng tổng WER ngang bản gốc, nên chưa dùng.

**Giải thích.**

*LoRA (Low-Rank Adaptation):* thay vì sửa toàn bộ trọng số (hàng chục triệu tham số), ta "gắn" thêm vài ma trận nhỏ (hạng thấp) vào một số lớp và
chỉ train chúng. Ở đây chỉ khoảng 1,6% tham số (theo nhật ký). Lợi ích: ít học thuộc, train được trên GPU 8 GB. Train xong, gộp LoRA vào trọng số,
nên model vẫn cùng cỡ, cùng tốc độ.

*Encoder và decoder của Whisper:*
- **Encoder** là phần "nghe": biến âm thanh thành biểu diễn. Giọng lạ là vấn đề của phần này.
- **Decoder** là phần "viết": sinh chữ từng token, và quyết định **khi nào dừng**.

*Lặp chữ là gì?* Model sinh mãi một cụm ("you know, you know, you know…") không dừng, khiến lỗi chèn tăng vọt.

*Vì sao mép đoạn gây lặp?* App đưa vào Whisper đoạn âm thanh có đệm 0,4 s hai đầu, nên luôn có nửa đầu câu kế tiếp. Lúc train, mẩu lời ở mép đó
**không có nhãn**. Model học rằng "có tiếng mà không viết gì", rồi khi gặp lúc chạy thì rối và lặp. Sửa (B5): chỉ cắt đoạn train ở chỗ người nói ngừng
≥ 0,6 s, để không còn mẩu lời nào thiếu nhãn.

*Đọc Hình 6:* thanh cam là lần thử còn lặp chữ, xanh là không lặp, đường chấm là bản gốc.
- B4 (65,55%) cực tệ: chỉ sửa encoder nhưng mép đoạn còn bẩn.
- B6 (18,35%): mép sạch nhưng sửa cả decoder, nên lặp quay lại.
- Chỉ B5 hết lặp.

Bảng hai điều kiện (theo nhật ký): mép bẩn + cả hai phần = B3 lặp; mép bẩn + chỉ encoder = B4 lặp nặng; mép sạch + cả hai phần = B6 lặp; mép sạch + chỉ
encoder = **B5 hết lặp**.

*Bài học về phương pháp:* mỗi lần chỉ đổi một yếu tố, nên loại trừ được từng giả thuyết: lr (B2), nhãn nhiễu (B3), decoder (B4). Nhưng chính việc
**đọc tận mắt đầu ra** mới chỉ ra nguyên nhân thật, điều mà con số tổng không cho thấy.

**Thầy có thể hỏi:**
- *"Thất bại thì sao lại đưa vào báo cáo?"* → Vì tìm ra **nguyên nhân** và **điều kiện để LoRA hoạt động** (mép sạch + chỉ encoder). B5 đã hết lặp và
  nghe nhầm ít hơn ở 5/7 giọng; thứ còn thiếu là dữ liệu, giống kết luận của Zipformer.
- *"Sao không finetune toàn bộ Whisper?"* → Dữ liệu chỉ vài giờ và GPU 8 GB. Finetune toàn bộ dễ học thuộc hơn, và ngay cả sửa decoder bằng LoRA
  đã làm hỏng khả năng dừng.
- *"Vì sao số base.en ở đây (14,37%) cao hơn Zipformer C4 (16,51%) không nhiều?"* → Hai số đo trên hai tập và hai cách đo khác nhau, không so trực
  tiếp. Cách đo Whisper giống app có một "sàn" lỗi xoá chung 6–9% do mốc thời gian phụ đề không khớp chính xác (theo nhật ký). Sàn này như nhau với
  mọi model Whisper nên vẫn so được giữa các bản Whisper với nhau.

### 4.5 Các thử nghiệm khác

**Bản nộp viết gì.** Bảng bốn thử nghiệm:
- E10 (dạy Marian dịch câu dở dang): +0,68 / +0,25 ở 25% / 50%, nhưng −0,48 / −0,58 ở 75% / 100%; ngưỡng đặt trước là +1. Bỏ.
- Glossary G0 làm giảm chrF++ (55,58 → 55,12). G3 (dịch thường trước, bỏ 70 mục) đạt 55,90 / 53,82. Giữ.
- Giữ tên riêng: văn bản tốt (lỗi tên −58%), giọng thật BLEU −0,36. Tắt.
- Phát hiện phụ: bản tạm trên chữ sạch tăng 70,6 → 89,2, trên cả pipeline gần như phẳng 56,4 → 60,2, nên vấn đề nằm ở khâu nghe.

**Giải thích.**
- *Prefix augmentation (E10):* bản tạm dịch câu khi mới nghe một phần. Marian chỉ học câu hoàn chỉnh, nên có thể đoán bừa phần đuôi. E10 thêm vào dữ
  liệu train các cặp "đầu câu → đầu bản dịch". Kết quả tăng ít hơn ngưỡng đã đặt trước (+1 điểm), nên bỏ, **dù có tăng chút ít**. Đó chính là lý do
  đặt ngưỡng trước: tránh giữ những thay đổi nhỏ nằm trong mức dao động.
- *Phát hiện phụ quan trọng hơn chính E10:* trên chữ sạch, Marian dịch nửa câu đã khá tốt và tốt dần khi nghe thêm. Trên giọng thật thì đường gần như
  phẳng, nghĩa là cái kéo bản tạm xuống là **chữ Zipformer nghe sai**. Kết luận này chuyển hướng công sức sang cải thiện Zipformer (mục 4.3).
- *Glossary (bảng thuật ngữ):* danh sách 1.172 mục "thuật ngữ tiếng Anh → cách dịch" do người làm đề tài soạn. Cách áp cũ thay thuật ngữ trong câu nguồn bằng
  một chỗ giữ, làm câu méo đi, nên bản dịch kém hơn. Ví dụ "Poland → Ba Lan" vẫn làm giảm điểm, dù Marian vốn dịch đúng "Ba Lan" (theo nhật ký).
  Cách mới: **dịch thường trước**, chỉ khi bản dịch thiếu thuật ngữ mới áp lại. Mục có hại thật (dịch khác thói quen người dịch, hoặc khớp nhầm như
  "Unity") bị bỏ.
- *Đọc số glossary:* chrF++ G3 55,90 so với không glossary 55,58 trên TED, ngang nhau trên IWSLT (53,82 so với 53,93). Hai bộ này ít thuật ngữ, nên
  mục tiêu hợp lý là "không làm hại"; G3 đạt mục tiêu đó và có ích cho nội dung nhiều tên riêng.
- *Giữ tên riêng:* trên văn bản giảm 58% lỗi dịch tên, nhưng trên giọng thật lại giữ nhầm những từ không phải tên (theo nhật ký: "King Babur",
  "Hindu"), làm BLEU −0,36. **Đúng ở một khâu chưa chắc đúng ở cả hệ thống.**

**Thầy có thể hỏi:**
- *"E10 tăng mà sao bỏ?"* → Ngưỡng giữ (+1 điểm ở mức 25% và 50%) được đặt trước khi chạy. Thực tế chỉ +0,68 và +0,25, còn ở 75–100% lại giảm.
  Giữ thay đổi dưới ngưỡng là tự lừa mình bằng dao động.
- *"Glossary sao lại làm kém bản dịch?"* → Vì cách áp làm méo câu nguồn, và vì một số mục trái với cách người dịch thật vẫn dùng ("United States →
  Hoa Kỳ" trong khi người dịch thường viết "Mỹ", theo nhật ký).

---

## 5. Thảo luận

**Bản nộp viết gì.** Năm bài học: (1) mốc so sánh phải đúng điều kiện triển khai; (2) phải kiểm tra chính phép đo (7 lỗi trong cách đo);
(3) dữ liệu quan trọng hơn mô hình; (4) máy làm, người kiểm ở đúng chỗ máy hay sai; (5) dev lạc quan hơn test.

**Giải thích từng bài học, kèm ví dụ để nói khi được hỏi:**
1. *Mốc đúng:* ví dụ token `>>vie<<` (mục 4.1).
2. *7 lỗi trong cách đo* (theo nhật ký):
   - Ba lỗi ở pipeline A: chế độ chạy nhanh làm bỏ qua 26/33 câu của Whisper; nhãn "Zipformer 20M" thật ra chạy bản lớn; dao động khi CPU bận việc
     khác.
   - Một lỗi khi train Marian: thư viện xáo thứ tự tập dev khi chấm.
   - Một lỗi ở glossary: "Thụy Điển" và "Thuỵ Điển" là cùng một chữ, chỉ khác chỗ đặt dấu thanh.
   - Hai lỗi ở bộ đo Whisper: không cố định temperature 0, và không lọc từ theo thời gian như app.

   Mỗi lỗi lộ ra vì một con số "trông không hợp lý".
3. *Dữ liệu hơn mô hình:* C3 → C4 chỉ đổi dữ liệu, WER giảm 2,22. Whisper medium không hơn small; Zipformer fp32 không hơn INT8.
4. *Người kiểm đúng chỗ:* đoán giọng sai 38% (100% − 62%), large-v3 bịa vòng lặp, rò rỉ làm WER giọng Việt trông tốt hơn khoảng 0,45 điểm (14,14 so với
   14,59).
5. *Dev lạc quan hơn test:* một cấu hình A tăng +0,49 BLEU trên dev nhưng không lặp lại trên test.

**Thầy có thể hỏi:**
- *"Em học được gì nhất từ đồ án?"* → Gợi ý chọn bài học 2 hoặc 4: số liệu chỉ đáng tin khi chính cách đo được kiểm tra, và dữ liệu do máy làm cần người
  kiểm đúng chỗ. Có ví dụ cụ thể cho từng ý.

---

## 6. Hạn chế và hướng phát triển

**Bản nộp viết gì.** C4 mới đo trên dev; giọng ít dữ liệu chưa cải thiện; các điểm kiểm chứng đang làm, sau đó train C5 để đo giá trị của bước
kiểm chứng; dữ liệu không phát tán lại.

**Giải thích.**
- *Vì sao chưa có test cho C4:* theo quy tắc (mục 3.1), test chỉ chạy cho cấu hình cuối. C5 có thể thay đổi cấu hình cuối, nên chờ C5 xong mới chạy test
  một lần.
- *C5 là gì:* đúng công thức C4, chỉ khác là dữ liệu đã được sửa theo kết quả người kiểm chứng: bỏ rò rỉ người nói, sửa nhãn giọng mâu thuẫn, điều chỉnh
  ngưỡng lọc nếu cần. So C4 với C5 trả lời câu hỏi "công người kiểm chứng đáng bao nhiêu điểm WER".
- *Hướng tiếp:* thêm dữ liệu cho giọng châu Phi, Ấn, Mỹ Latin; train lại B5 khi có thêm dữ liệu.

**Thầy có thể hỏi:**
- *"Nếu có thêm thời gian em làm gì?"* → Hoàn thành kiểm chứng rồi train C5 và chạy test một lần; thu thêm dữ liệu cho giọng ít; thử lại LoRA B5 với
  nhiều dữ liệu hơn.

---

## Từ điển thuật ngữ

| Thuật ngữ | Nghĩa ngắn gọn |
|---|---|
| AGC | Tự cân bằng âm lượng: khuếch đại âm thanh nhỏ về mức chuẩn trước khi nhận dạng |
| ASR | Nhận dạng giọng nói tự động (âm thanh → chữ) |
| Beam (beam search) | Số phương án câu giữ song song khi sinh câu; lớn thì chuẩn hơn, chậm hơn |
| BLEU / chrF++ / COMET | Các chỉ số chấm bản dịch (xem mục 3.1); COMET sát đánh giá người nhất |
| Checkpoint | File trọng số của model tại một thời điểm train |
| CTranslate2, INT8 | Thư viện chạy model nhanh trên CPU; lưu trọng số bằng số nguyên 8 bit |
| Data leakage (rò rỉ) | Thông tin của tập đánh giá lọt vào train (câu trùng, cùng người nói), làm điểm cao giả |
| Dev / test | Tập để chỉnh cấu hình / tập giữ kín để báo cáo, chạy một lần |
| Encoder / decoder | Phần "nghe/hiểu" đầu vào / phần "sinh" đầu ra của model |
| Epoch | Một lượt học qua toàn bộ dữ liệu train |
| Finetune | Train tiếp model có sẵn trên dữ liệu riêng, lr nhỏ |
| Glossary | Bảng thuật ngữ ép cách dịch |
| Learning rate (lr) | Bước cập nhật trọng số mỗi lần học; lớn quá dễ quên kiến thức cũ hoặc học thuộc |
| LoRA | Chỉ train vài ma trận nhỏ gắn thêm vào model thay vì toàn bộ trọng số |
| Loss | Mức sai mà model tối ưu khi train; loss dev đo trên dữ liệu không học |
| Overfitting (học thuộc) | Model nhớ dữ liệu train thay vì học quy luật chung; loss dev tăng lại |
| Pseudo-labeling | Dùng model mạnh tạo nhãn cho dữ liệu chưa có nhãn, rồi lọc và dùng để train |
| Prefix augmentation | Thêm cặp "đầu câu → đầu bản dịch" vào dữ liệu train |
| RMS | Độ to trung bình của tín hiệu âm thanh |
| Streaming / transducer | Nhận dạng ra chữ liên tục khi đang nghe / kiểu model dùng cho streaming (Zipformer) |
| VAD | Phát hiện đoạn có tiếng người nói |
| WER | Tỉ lệ lỗi từ = (thay + xoá + chèn) / số từ đáp án |

## Câu hỏi tổng hợp để ôn nhanh

| Câu hỏi | Ý chính để trả lời | Mục |
|---|---|---|
| Đóng góp học máy chính? | Finetune có kiểm soát; xây dữ liệu có kiểm chứng; phương pháp đánh giá đúng | Tóm tắt |
| Sao chạy local? | Riêng tư, không mạng, trễ ổn định; ràng buộc là nhẹ, chạy CPU | 1 |
| Sao A có hai lượt? | Zipformer nhanh cho bản tạm, Whisper chuẩn cho bản chốt | 2 |
| Beam 1 và 4? | Beam 1 nhanh gấp 3, kém 0,6 BLEU; bão hoà ở 4 | 2 |
| Sao COMET là chỉ số chính? | Sát đánh giá người; BLEU phạt bản dịch khác chữ | 3.1 |
| Dev và test? | Dev để chỉnh, test chạy một lần ở cuối | 3.1 |
| Sao chia theo bài? | Một người nói chỉ thuộc một tập, tránh điểm cao giả | 3.2 |
| Nhãn máy tin được không? | Lọc đồng thuận + lọc lặp; thay từ 2,90%; chỉ dùng cho train | 3.2 |
| Token `>>vie<<`? | Thêm token đã +3,5 BLEU; mốc phải dùng đúng cách | 4.1 |
| Sao chọn Marian thay NLLB? | Chênh < 1 COMET, nhẹ 8,5 lần, nhanh 4 lần | 4.1 |
| Giọng Nhật 82,53%? | Do âm lượng nhỏ (RMS 0,0095), không phải do giọng; AGC sửa còn 33,43% | 4.3 |
| C3 và C4 khác gì? | Chỉ khác dữ liệu: 4,0 và 20,8 giờ; dev v2 18,73 → 16,51 | 4.3 |
| Sao chọn epoch 9? | Loss dev thấp nhất, sau đó tăng (học thuộc) | 4.3 |
| Có quên giọng chuẩn? | PhoST 14,59 → 14,76, vẫn tốt hơn gốc 15,42 | 4.3 |
| Rò rỉ người nói? | Bỏ bài rò rỉ C4 vẫn hơn C3 (16,79 so với 18,67) | 4.3 |
| Sao châu Phi không cải thiện? | Chỉ 18 phút train; cần dữ liệu đúng giọng | 4.3 |
| LoRA thất bại vì sao? | Mép đoạn thiếu nhãn + sửa decoder gây lặp; B5 hết lặp nhưng chỉ ngang gốc | 4.4 |
| E10 tăng mà bỏ? | Dưới ngưỡng +1 đặt trước; 75–100% còn giảm | 4.5 |
| Glossary hại vì sao? | Cách áp làm méo câu nguồn; sửa bằng "dịch thường trước" | 4.5 |
| Có kết quả test của C4? | Chưa; test chạy một lần cho cấu hình cuối, sau C5 | 6 |
