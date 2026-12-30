# Giải thích báo cáo nộp: hiểu từng mục và chuẩn bị trả lời thầy

## Cách dùng tài liệu này

Tài liệu đi **theo đúng thứ tự mục của bản nộp** (`BAO_CAO_NOP.pdf`): Tóm tắt, rồi mục 1 đến 7. Mỗi mục gồm ba phần:

- **Bản nộp viết gì:** tóm lại ý chính, dùng đúng con số như trong bản nộp.
- **Giải thích:** nghĩa của khái niệm, vì sao làm như vậy, đọc con số thế nào.
- **Thầy có thể hỏi:** câu hỏi kèm gợi ý trả lời, chỉ dựa trên những gì có trong bản nộp và nhật ký thực nghiệm.

**Mọi con số ở đây đều trùng với bản nộp**, hoặc lấy từ nhật ký đầy đủ (`BAO_CAO_TONG_HOP.md`, `BAO_CAO_THUC_NGHIEM.md`, `pipeline_a/README.md`)
và có ghi rõ "theo nhật ký". Nếu thấy chỗ nào lệch, bản nộp là bản chuẩn. Số hình (Hình 1–4) là số hình **trong bản nộp**.

**Mạch của bản nộp:** dữ liệu từ đâu và dùng cho pipeline nào (mục 2), lõi dịch chung (mục 3), hai pipeline đơn giản B và C (mục 4, 5), pipeline A
khó nhất (mục 6), rồi kết luận và chỗ cần cải thiện (mục 7).

---

## Tóm tắt

**Bản nộp viết gì.** App dịch Anh → Việt chạy trên máy cá nhân, ba pipeline dùng chung lõi dịch Marian 75 MB. Kết quả test: B (ảnh khó) BLEU
29,82 → 32,26; C COMET 77,80 → 82,09. A khó nhất: sửa ngắt câu và VAD, ổn định bản tạm, thêm Whisper. Bộ dữ liệu TED theo giọng, AGC và finetune
Zipformer giảm WER 21,66% → 16,51%, giọng Việt 22,66% → 14,14%.

**Giải thích.** Tóm tắt trả lời bốn câu: làm gì (app dịch local, ba pipeline), làm thế nào (thực nghiệm có kiểm soát), kết quả (các con số),
điểm khó nhất (pipeline A và giọng không chuẩn).

**Thầy có thể hỏi:**
- *"Đóng góp học máy chính của em là gì?"* → Ba thứ. Một là **xây dữ liệu**: bộ TED theo giọng có người kiểm chứng, và nhãn tự sinh
  (pseudo-labeling) có lọc. Hai là **finetune có kiểm soát**: Marian, Zipformer, thử LoRA cho Whisper. Ba là **đánh giá đúng**: chia dev/test, đổi
  một yếu tố mỗi lần, phát hiện rò rỉ và lỗi đo.

---

## 1. Giới thiệu và kiến trúc

**Bản nộp viết gì.**
- Chạy cục bộ, không cần mạng; ràng buộc chính là nhẹ và trễ thấp.
- Bảng ba pipeline: B (ảnh → OCR → Marian), C (video → Whisper → Marian), A (âm thanh → VAD, Zipformer, dấu câu, tách câu → bản tạm; Whisper →
  bản chốt).
- Bốn quy tắc thực nghiệm; COMET là chỉ số chính, WER cho nhận dạng.

**Giải thích các khái niệm:**

| Thuật ngữ | Nghĩa |
|---|---|
| Marian (opus-mt-en-vi) | Model dịch kiến trúc Transformer, train sẵn cho Anh → Việt; đề tài finetune thành bản E7 |
| CTranslate2 INT8 | Thư viện chạy model nhanh trên CPU; INT8 = lưu trọng số bằng số nguyên 8 bit, nhỏ hơn khoảng 4 lần mà độ chính xác gần như không đổi |
| OCR | Nhận dạng chữ trong ảnh |
| Whisper | Model nhận dạng giọng nói của OpenAI: nghe cả đoạn rồi mới viết, chính xác nhưng chậm |
| Zipformer | Model nhận dạng giọng nói **streaming**: ra chữ liên tục khi đang nghe, nhanh nhưng sai nhiều hơn |
| VAD | Phát hiện đoạn có tiếng người nói |

**Các chỉ số:**

| Chỉ số | Đo gì | Cách hiểu |
|---|---|---|
| **BLEU** | Bản dịch máy trùng bao nhiêu cụm 1–4 từ với bản dịch người | 0–100, cao là tốt; dịch đúng nghĩa nhưng khác chữ vẫn bị trừ |
| **chrF++** | Giống BLEU nhưng so theo ký tự | Ổn định hơn BLEU với tiếng Việt |
| **COMET** | Một model chấm bản dịch, đã học từ điểm người chấm | Sát đánh giá của người nhất, nên là chỉ số chính |
| **WER** | (thay + xoá + chèn) / số từ đáp án | 0% là hoàn hảo |

*Ví dụ WER:* đáp án "tôi đi học" (3 từ), máy nghe "tôi đi chơi rồi": 1 thay + 1 chèn = 2/3 = 66,7%.

**Bốn quy tắc, vì sao:**
1. **Dev để chỉnh, test để báo cáo.** Chỉnh nhiều lần trên test thì vô tình chọn cấu hình "hợp" test, số báo cáo sẽ đẹp giả.
2. **Mỗi lần một yếu tố.** Đổi hai thứ cùng lúc thì không biết thứ nào gây ra kết quả.
3. **Đặt ngưỡng trước.** Tránh nhìn kết quả rồi mới đặt tiêu chí cho vừa.
4. **Đo đúng điều kiện triển khai.** App chạy INT8 trên CPU thì phải đo như vậy.

**Thầy có thể hỏi:**
- *"Sao không dùng Google Translate hay ChatGPT?"* → Cần chạy cục bộ: riêng tư, không mạng, không phí, độ trễ ổn định; app bật thường trực nên
  phải nhẹ.
- *"Vì sao COMET là chỉ số chính?"* → BLEU chỉ đếm trùng chữ, phạt cả bản dịch đúng nghĩa dùng từ khác. COMET học từ điểm người chấm nên sát
  hơn. BLEU và chrF++ ghi kèm để so với nghiên cứu khác.
- *"App chạy trên máy khác có ổn không?"* → Đã đóng gói thành thư mục chạy ngay và cho người khác dùng thử. Lỗi lớn nhất tìm được: đặt app trong
  thư mục có dấu thì engine không mở được model, vì thư viện C++ (sentencepiece, CTranslate2, sherpa-onnx) hiểu đường dẫn theo bảng mã ANSI của
  Windows, còn máy phát triển bật UTF-8 nên không thấy lỗi. Sửa: thư mục model được đổi sang đường dẫn ASCII (tên ngắn 8.3 hoặc junction). **Bài học:**
  phải thử trên máy khác máy phát triển, vì môi trường của người làm có thể che mất lỗi.

---

## 2. Dữ liệu: nguồn, xử lý và mục đích sử dụng

### 2.1 Tổng quan

**Bản nộp viết gì.** Bảng 5 bộ dữ liệu:
- IWSLT'15 và PhoMT: lõi dịch, phục vụ A, B, C.
- PhoST: đo giọng thật, phục vụ A, C.
- Ảnh phụ đề cứng tự sinh: phục vụ B.
- TED theo giọng tự xây: phục vụ A.

Bộ ảnh B từng bị lẫn phụ đề thật trong khung nền, đã lọc bằng OCR (13/24 khung bị loại) và tạo lại: dev 100, test 200, dev khó 150, test khó 200.

**Giải thích.**
- *Vì sao xoá 4.353 cặp train trùng dev/test?* Nếu model đã thấy câu đó lúc train, lúc chấm nó chỉ "nhớ lại", điểm cao giả. Đây là **rò rỉ dữ
  liệu** (data leakage).
- *IWSLT và PhoMT khác nhau thế nào?* IWSLT là văn nói (phụ đề TED), đúng kiểu nội dung app gặp. PhoMT là văn viết, nhiều câu hơn (lấy 500 nghìn cặp
  để train), giúp model biết rộng.
- *PhoST dùng làm gì?* Có âm thanh thật, lời tiếng Anh và bản dịch, nên đo được cả nhận dạng lẫn dịch: đúng thứ pipeline A và C cần.
- *Vì sao ảnh B phải tự sinh?* Không có bộ công khai gồm ảnh chữ tiếng Anh kèm bản dịch Việt. Tự sinh bằng cách vẽ câu IWSLT (đã có bản dịch
  người làm) lên khung video, nhiều font, cỡ chữ, độ nén khác nhau.
- *Lỗi "lẫn chữ thật":* một số khung nền lấy từ video có sẵn phụ đề. OCR đọc đúng chữ đó nhưng đáp án không có, nên bị chấm sai oan. Cách sửa là dùng
  OCR quét trước từng khung nền, khung nào có chữ thì bỏ.

**Thầy có thể hỏi:**
- *"Dữ liệu nào em tự làm?"* → Bộ ảnh phụ đề cứng cho B (tự sinh) và bộ TED theo giọng cho A (tự thu thập, xử lý, kiểm chứng). Ba bộ còn lại là
  bộ công khai.

### 2.2 Bộ dữ liệu TED theo giọng

**Bản nộp viết gì.**
- Lý do: bộ công khai không ghi giọng người nói.
- Quy trình: chọn video TED/TEDx có phụ đề người làm → Whisper nghe thử 90 s để loại video không nói tiếng Anh → tải âm thanh 16 kHz, ghép phụ đề
  thành câu → kiểm trùng với IWSLT/PhoST → chia theo bài.
- Đoán giọng theo từ khoá đúng 62% (46/74); CommonAccent sai cả bài biết chắc nhãn; người nghe xác nhận đủ 402 bài (Hình 1).
- Nhãn tự sinh: Whisper large-v3 + lọc đồng thuận ≤ 20% + lọc lặp; loại 58/62 đoạn lặp; lỗi nghe nhầm 2,90%; chỉ dùng cho train.
- Quy mô: 161 bài (30,5 giờ) + 114 bài nhãn Whisper (1,6 giờ); train 20,8 giờ.

**Giải thích.**

*Một bài trong bộ dữ liệu trông thế nào:* mỗi bài là một thư mục gồm âm thanh cả bài và danh sách câu, mỗi câu có giây bắt đầu, giây kết thúc, lời
tiếng Anh, lời tiếng Việt. Cắt âm thanh theo hai mốc là ra đúng câu đó (hình phụ A).

![Hình phụ A. Một đoạn 22 giây của một bài: dạng sóng âm thanh và 4 câu với mốc thời gian.](hinh_nop/14_cau_truc_du_lieu.png)

*Vì sao đoán giọng theo từ khoá hay sai?* Tìm "TEDxTokyo" vẫn ra nhiều người nước ngoài sống ở Nhật; tìm "người Úc nói TED" vẫn ra người Mỹ, vì người
Mỹ chiếm phần lớn TED. Không có người nghe lại thì bộ "theo giọng" thực chất thiên về giọng Mỹ, và mọi kết luận theo giọng sẽ sai. Hình 1 cho thấy tỉ
lệ đúng dao động từ 0% đến 100% tuỳ giọng.

*Vì sao chia theo bài?* Mỗi bài là một người nói. Chia theo câu thì cùng một người có câu ở train và ở test: model đã quen giọng người đó, điểm test
cao giả.

*Pseudo-labeling (nhãn tự sinh) là gì?* Dùng model mạnh (Whisper large-v3, quá nặng để chạy trong app) chép lời cho video **không có phụ đề người
làm**, rồi lấy lời chép đó làm đáp án để train. Cách này giống distil-whisper. Vì model mạnh cũng có thể bịa, nên có hai bộ lọc:
- **Lọc đồng thuận:** so lời Whisper với phụ đề tự động của YouTube trong cùng khoảng thời gian (nới 0,3 s mỗi bên); lệch ≤ 20% thì giữ. Hai hệ thống
  độc lập cùng nghe ra giống nhau thì lời đó đáng tin. Khi Whisper bịa vòng lặp, YouTube không lặp theo, nên đoạn đó bị loại.
- **Lọc vòng lặp:** bỏ đoạn có cụm 2–5 từ lặp từ 3 lần trở lên.
- Thêm: chỉ giữ đoạn dài 1–29 giây và có ít nhất 3 từ (theo nhật ký).

*Đánh đổi của bộ lọc:* rất khắt khe, chỉ giữ khoảng 30% số đoạn (theo nhật ký). Nhiều đoạn đúng bị loại oan, ví dụ vì phụ đề YouTube ghi cả tiếng
"uh". Ưu tiên nhãn **đúng** hơn nhãn **nhiều**: nhãn sai làm model học cái sai, còn thiếu dữ liệu chỉ làm model tiến chậm hơn.

*Vì sao nhãn tự sinh chỉ dùng cho train?* Đáp án để chấm điểm phải đáng tin tuyệt đối, nên dev/test luôn là phụ đề người làm.

*30,5 giờ nhưng train chỉ 20,8 giờ?* 30,5 giờ là toàn bộ 161 bài, gồm cả dev và test. Phần train còn bị bỏ câu có phụ đề lệch lời nói (Whisper nghe
lệch phụ đề quá 30%), câu có chữ số, câu quá ngắn hoặc quá dài (theo nhật ký).

**Thầy có thể hỏi:**
- *"Nhãn máy tạo có tin được không?"* → Đã kiểm chứng trên 12 bài có phụ đề người làm: sau lọc, lỗi nghe nhầm 2,90%; bộ lọc loại 58/62 đoạn lặp. Nhãn
  máy chỉ dùng để train, không dùng để chấm.
- *"Sao không dùng model tự nhận diện giọng?"* → Đã thử CommonAccent: sai cả bài biết chắc nhãn, ví dụ người Nigeria bị đoán giọng Anh (theo nhật ký).
- *"Video có phụ đề rồi sao còn gán nhãn bằng Whisper?"* → Phụ đề thấy trên YouTube thường là phụ đề tự động, tức là đầu ra của một model khác, và nó sai nhiều nhất
  đúng ở giọng khó. Cả 10 video giọng Ấn chọn tay đều chỉ có loại này, nên chỉ giữ đoạn mà Whisper large-v3 và phụ đề tự động nghe gần giống nhau (lệch không quá 20%).
  Bộ lọc khắt khe: 7,5 giờ âm thanh chỉ còn 25,8 phút (đợt 22).
- *"Thêm dữ liệu giọng Ấn sao không tốt lên?"* → C4i chỉ thêm 18 phút, so với khoảng 500 phút đã giúp giọng Việt ở C4. Bộ lọc đồng thuận lại chỉ giữ đoạn mà
  hai model đều nghe dễ, tức là đoạn Zipformer vốn đã nghe tốt. Chênh +0,16 điểm nằm trong mức dao động giữa hai lần train: ngay cả các giọng không
  đổi dữ liệu cũng lệch tới 1,5 điểm (Anh −1,29, Hàn +1,52). Dev giọng Ấn cũng chỉ có một người nói.
- *"Bộ dữ liệu có cân bằng giữa các giọng không?"* → Chưa. Việt và Nhật nhiều, châu Phi và Ấn ít. Mục 7 cho thấy hệ quả: giọng ít dữ liệu gần như
  không cải thiện.
- *"Bản quyền?"* → TED là CC BY-NC-ND: dùng phi thương mại cho đồ án được, không phát tán lại; repo chỉ chia sẻ model tự train và script.

---

## 3. Lõi dịch dùng chung: Marian finetune

**Bản nộp viết gì.**
- Finetune trên IWSLT + PhoMT, 30% câu thêm nhiễu kiểu ASR/OCR.
- Token `>>vie<<` một mình tăng 3,5 BLEU.
- Bảng E7: IWSLT 36,79/86,18 → **37,49/86,60**; PhoMT 33,68/83,69 → **36,22/84,18**; câu không dấu câu 11,48 → **29,33**.
- Qua các thử nghiệm, E7 tốt nhất. NLLB hơn dưới 1 COMET nhưng nặng 8,5 lần, chậm 4 lần. Glossary ban đầu gây hại (55,58 → 55,12); sửa thành "dịch
  thường trước" và bỏ 70 mục thì không còn hại (55,90).

**Giải thích.**
- *Finetune:* train tiếp model có sẵn trên dữ liệu của mình với **learning rate nhỏ**, để học thêm mà không quên kiến thức cũ.
- *Nhiễu kiểu ASR/OCR:* chữ đưa vào Marian trong app đến từ nhận dạng, thường viết thường, thiếu dấu câu. Train với loại câu này giúp model quen, nên
  câu không dấu câu tăng mạnh nhất (gấp 2,6 lần).
- *Token `>>vie<<`:* model opus-mt-en-vi cần một token đầu câu báo ngôn ngữ đích. **Bài học:** nếu so finetune với Marian gốc thiếu token, finetune
  trông tốt hơn thực tế nhiều. Mốc so sánh phải là model gốc **dùng đúng cách**.
- *"Qua các thử nghiệm":* lọc câu theo độ dài (lọc nhầm câu dịch thoáng nhưng đúng), lr lớn hơn (model quên kiến thức gốc), train gấp đôi số bước (dev
  tăng 0,17 COMET nhưng test văn nói không hơn), dịch kèm câu trước (−0,02 COMET) (theo nhật ký). Không cái nào hơn E7 đủ rõ.
- *Glossary:* bảng thuật ngữ do người làm đề tài soạn (1.172 mục). Cách áp cũ thay thuật ngữ bằng một chỗ giữ trong câu nguồn, làm câu méo đi. Ví dụ
  "Poland → Ba Lan" vẫn làm giảm điểm dù Marian vốn dịch đúng (theo nhật ký). Cách mới: dịch bình thường trước, chỉ khi bản dịch thiếu thuật ngữ mới áp.
- *Glossary chung + theo chủ đề:* một bảng lớn áp cho mọi video sẽ ép sai từ nhiều nghĩa ("set" là "chuyền hai" trong bóng chuyền nhưng là "đặt" ở
  chỗ khác). Vì vậy bảng chung luôn bật, còn 38 bảng chủ đề chỉ bật khi người dùng gõ ngữ cảnh. Bộ chọn chủ đề làm hai bước: dò từ khoá và tên riêng (0,5 ms),
  không khớp thì so nghĩa bằng model embedding MiniLM (3 ms; lần đầu 4,2 s để nạp model, việc nạp chạy ngầm khi mở app). Ngưỡng 0,48 được giữ vì hạ
  xuống thì câu đời thường bị bật nhầm tăng từ 4 lên 15/26.
- *Vì sao có hai tập giữ kín:* 6 câu thử mỗi chủ đề đã dùng để chỉnh nên đúng 227/228, nhưng tập giữ kín đầu chỉ đúng 54%, tức là đã quá khớp vào tập
  dev. Nhóm sửa (thêm 396 tên riêng, sửa lỗi so khớp không dấu "ma lúc" thành "mã lực") rồi viết tập giữ kín **mới** để đo lại: 65/73, 0/14 bật nhầm.
  Câu còn sai là câu kỹ thuật không có từ khoá ("pick and roll", "P/E ratio").
- *Hạn chế:* 574/1.413 mục chủ đề có dưới 3 câu PhoMT để kiểm tra, nên "không gây hại" ở đây nghĩa là chưa thấy bằng chứng gây hại.

**Thầy có thể hỏi:**
- *"Sao chọn Marian thay NLLB?"* → Chênh dưới 1 COMET, đổi lại nhẹ hơn 8,5 lần (75 so với 636 MB), nhanh hơn 4 lần, và theo kịp bản chốt realtime. App bật thường trực
  nên đánh đổi này đáng.
- *"E7 là gì?"* → Lần train thứ 7, mỗi lần đổi một yếu tố. E7 = nhiễu ASR + lặp dữ liệu văn nói 3 lần + train kèm token.

---

## 4. Pipeline B: dịch chữ trong ảnh

**Bản nộp viết gì.**
- Luồng: dò chữ → đọc chữ → gom dòng → chuẩn hoá chữ hoa → Marian.
- Bốn vấn đề: OCR dính chữ (31,5% → 1,8%); bộ đo quá dễ (bộ khó lật ngược kết luận, −1,69 BLEU); chữ nhỏ (phóng ảnh tự động khi chữ < 22 px, chậm thêm
  81 ms); chữ VIẾT HOA (BLEU câu hoa 13,5 → 25,9).
- Test: ảnh khó OCR WER/BLEU 13,15%/29,82 → **10,72%/32,26**; ảnh thường BLEU/COMET 34,20/85,29 → **36,09/85,79**.

**Giải thích.**
- *OCR dính chữ:* model mặc định train cho tiếng Trung, mà tiếng Trung không có dấu cách, nên đọc "the key" thành "thekey". Điều đáng chú ý là lỗi ký tự
  thấp nhưng WER cao bất thường; xem mẫu mới thấy nguyên nhân (theo nhật ký).
- *Bộ đo quá dễ:* chữ to, rõ thì mọi tham số cho cùng kết quả, không phân biệt được cái nào tốt hơn. Trên bộ khó (chữ nhỏ, mờ, nén mạnh), "nới khung
  chữ" vốn tốt ở bộ dễ lại làm khung dính sang chữ bên cạnh. **Bài học:** kết luận trên dữ liệu dễ có thể sai trên dữ liệu thật.
- *Phóng ảnh tự động:* phóng ×2 luôn luôn thì đọc chữ nhỏ tốt hơn nhưng chậm gấp đôi cho mọi ảnh, kể cả ảnh chữ to không cần. Phóng tự động chỉ áp với
  ảnh chữ nhỏ, nên vừa tốt vừa nhanh.
- *Chữ VIẾT HOA:* Marian học chủ yếu chữ thường, gặp "HELLO WORLD" dịch rất kém. Đổi về chữ thường hợp lý trước khi dịch.
- *Đọc bảng test:* ảnh thường tăng chủ yếu nhờ lõi dịch E7; ảnh khó tăng nhờ cả OCR (phóng ảnh) lẫn dịch.

**Thầy có thể hỏi:**
- *"Một ảnh mất bao lâu?"* → Khoảng 0,4–0,5 s ở trung vị (theo nhật ký); ảnh chữ nhỏ phải đọc hai lần nên lâu hơn.
- *"Khâu nào là khâu yếu của B?"* → Trên ảnh thường, OCR chỉ làm mất khoảng 1,3 BLEU so với dịch thẳng câu chuẩn (theo nhật ký), nên khâu yếu là dịch.
  Trên ảnh khó thì OCR cũng đáng kể.

---

## 5. Pipeline C: dịch video

**Bản nộp viết gì.**
- Luồng: Whisper chép cả video → gom câu (≤ 28 từ) → Marian.
- Phát hiện: WER 4,4%; BLEU cả bài 30,87 ≈ trần 30,79, nên khâu cần cải thiện là dịch.
- Bỏ: medium.en (không hơn, chậm 2–3 lần), câu 20 hoặc 40 từ. Giữ: ngữ cảnh câu trước (lệch đầu câu p90 938 → 645 ms), token + E7.
- Test: BLEU/COMET 27,22/77,80 → **30,80/82,09**.

**Giải thích.**
- *"Trần" là gì?* Dịch thẳng lời chép **chuẩn** của người (giả sử nhận dạng hoàn hảo). Nếu hệ thống thật đạt gần trần, thì nhận dạng không phải là thứ
  kéo điểm xuống. Đây là cách xác định **khâu yếu** trước khi tối ưu, để không tốn công cải thiện sai chỗ.
- *p90 938 → 645 ms:* 90% câu có điểm bắt đầu phụ đề lệch với thời điểm nói không quá mức này. Giảm nghĩa là phụ đề hiện đúng lúc hơn.
- *Câu 20 từ kém hơn:* câu bị cắt vụn, model dịch mất ngữ cảnh. Câu 40 từ thì quá dài để đọc trên màn hình.
- *Vì sao C dễ hơn A:* C có cả video từ đầu, Whisper được nghe hết rồi mới viết, không có áp lực thời gian thực.

**Thầy có thể hỏi:**
- *"Whisper lớn hơn sao không tốt hơn?"* → WER của small.en đã rất thấp (3,5% trên dev, theo nhật ký) và lỗi nhận dạng gần như không ảnh hưởng tới dịch,
  nên model lớn hơn chỉ chậm hơn.

---

## 6. Pipeline A: dịch giọng nói trực tiếp

**Vì sao A khó nhất:** phải nghe, ngắt câu và dịch trong lúc người nói **vẫn đang nói**, trên CPU, không biết trước câu sẽ kết thúc ở đâu.

### 6.1 Kiến trúc hai lượt

**Bản nộp viết gì.** Âm thanh chia hai nhánh: Zipformer ra chữ liên tục → dấu câu → tách câu; VAD chỉ báo "vừa dừng". Bản tạm khoảng 0,1 s (Marian
beam 1, khoá phần ổn định); bản chốt khoảng 2 s (Whisper nghe lại, Marian beam 4).

**Giải thích.**
- *Vì sao hai lượt?* Zipformer nhanh nhưng sai nhiều; Whisper chính xác nhưng phải đợi hết câu. Người xem thấy bản tạm gần như ngay, khoảng 2 giây sau
  bản chốt chính xác hơn thay vào.
- *Beam là gì?* Khi sinh câu từng từ, model giữ song song k phương án câu tốt nhất (beam k). Beam 1 chỉ giữ một hướng: nhanh nhưng dễ sai. Beam 4 giữ 4
  hướng rồi chọn câu tổng điểm cao nhất. Đo theo nhật ký: chất lượng bão hoà ở beam 4; beam 1 nhanh gấp 3 nhưng kém khoảng 0,6 BLEU. Bản tạm cần nhanh
  nên dùng beam 1, bản chốt cần chuẩn nên dùng beam 4.
- *Transducer và Whisper:* Zipformer là kiểu transducer, xử lý từng khúc âm thanh nhỏ (160 ms) và ra chữ ngay. Whisper là encoder–decoder, nghe cả đoạn
  rồi mới sinh chữ.

### 6.2 Vấn đề ngắt câu và VAD

**Bản nộp viết gì.** Hệ thống ban đầu dùng VAD để ngắt câu và khởi động lại nhận dạng ở mỗi khoảng lặng. Bảng ba vấn đề:
1. Không ngắt được câu khi nói liên tục (câu 40 từ cắt cứng) → thêm model đặt dấu câu + bộ tách câu (chốt ở dấu kết câu khi đã nghe thêm 2 từ; quá 24
   từ thì cắt ở dấu phẩy, từ nối, cuối cùng cắt cứng).
2. Mất vài từ đầu câu ("then you can start with" → "t with") → luồng nhận dạng chạy liên tục, VAD chỉ là tín hiệu "vừa dừng", mồi 1 s im lặng.
3. Bản tạm nhảy → khoá phần trùng qua 2 bản dịch, ép bản mới bắt đầu bằng phần đã khoá; chữ khoá bị rút lại 14,5 → 0 trên 100 ký tự.

Có dấu câu thì 5/10 câu được tách đúng ở dấu kết câu.

**Giải thích.**

*VAD hoạt động thế nào:* Silero VAD cho mỗi khúc âm thanh một xác suất "có tiếng người". Theo cấu hình hiện tại (`pipeline_a/engine/config.py`):
- Vượt 0,5 là bắt đầu nói; dưới 0,35 là kết thúc. Hai ngưỡng khác nhau để tránh bật tắt liên tục.
- Im lặng 400 ms thì coi là hết câu.
- Tiếng động ngắn hơn 150 ms thì bỏ qua.

*Vấn đề 1, vì sao chỉ dựa vào VAD không đủ:* khi người nói nói liền mạch, không ngừng đủ 400 ms giữa các câu, thì VAD không báo hết câu. Zipformer lại
ra chữ thường không có dấu chấm. Vì vậy câu cứ dài mãi tới giới hạn 40 từ rồi bị cắt cứng giữa chừng, và câu bị cắt sai chỗ thì dịch sai.

*Cách sửa:* thêm một model nhỏ đặt dấu câu và chữ hoa (CNN-BiLSTM, 7 MB, khoảng 10 ms mỗi lần, theo nhật ký). Bộ tách câu dùng nhiều tín hiệu: dấu kết
câu, khoảng lặng của VAD, và độ dài.
- "Đã nghe thêm 2 từ sau dấu chấm" là vì model đặt dấu câu hay đổi ý khi nghe thêm. Chờ 2 từ thì dấu chấm mới đáng tin.
- Câu quá 24 từ được cắt mềm theo thứ tự ưu tiên: dấu phẩy, rồi trước từ nối ("and", "but", "so"), cuối cùng mới cắt cứng. Cách này giữ được các mảnh
  có nghĩa.

*Vấn đề 2, vì sao mất từ đầu câu:* bản cũ, mỗi lần VAD thấy im lặng thì tạo luồng nhận dạng mới và reset VAD. Hai việc gây hại:
- VAD vừa reset cần một chút thời gian mới nhận ra người bắt đầu nói, nên báo muộn, và phần âm thanh giữ lại trước đó chỉ còn 1–2 khúc.
- Zipformer bỏ khoảng 1 giây đầu của mỗi luồng mới.

Kết quả là "then you can start with" chỉ còn "t with".

*Cách sửa:* đổi **vai trò** của VAD. Luồng nhận dạng chạy liên tục suốt, không bị cắt theo VAD; VAD chỉ còn báo "người nói vừa dừng" để bộ tách câu
chốt câu. Khi buộc phải tạo luồng mới (lúc mở phiên, hoặc sau khoảng lặng dài), luồng được "mồi" bằng 1 giây im lặng để Zipformer không bỏ mất từ thật.

*Điểm cần nói rõ nếu thầy hỏi:* vấn đề không nằm ở **ngưỡng** của VAD, nên không phải chỉnh tham số. Vấn đề nằm ở **cách dùng** VAD trong kiến trúc. Các
ngưỡng hiện tại (0,5 / 0,35 / 400 ms / 150 ms) là giá trị đang dùng, **chưa được quét thử** như các tham số khác.

*Vấn đề 3, bản tạm nhảy:* mỗi khi nghe thêm 2 từ, bản tạm được dịch lại, và Marian có thể đổi cả phần đầu câu. Người xem thấy chữ nhảy liên tục.
- Cách khoá: phần đầu bản dịch trùng nhau qua 2 lần dịch liên tiếp thì khoá lại, hiện chữ đậm (kỹ thuật LocalAgreement-2).
- Lần dịch sau bị **ép** bắt đầu bằng đúng phần đã khoá (tính năng `target_prefix` của CTranslate2).
- Kết quả: chữ đậm không bao giờ bị rút lại. Bản chốt vẫn dịch lại cả câu, nên nếu khoá sớm bị sai thì bản chốt sửa.

*"5/10 câu":* đo trên một đoạn giọng đọc máy 33 giây (theo nhật ký). Khi chỉ có VAD, 8 câu đều phải tách ở từ nối, cắt cứng hoặc khoảng lặng. Khi có dấu
câu, 10 câu, trong đó 5 câu tách đúng ở dấu kết câu.

**Thầy có thể hỏi:**
- *"VAD có vấn đề gì, em sửa thế nào?"* → Dùng VAD làm cách **duy nhất** để ngắt câu thì câu không ngắt được khi người ta nói liền, và reset luồng
  ở mỗi khoảng lặng làm mất từ đầu câu. Em đổi kiến trúc: nhận dạng chạy liên tục, VAD chỉ báo dừng; ngắt câu chủ yếu bằng dấu câu.
- *"Có chỉnh ngưỡng VAD không?"* → Chưa quét ngưỡng; vấn đề chính nằm ở cách dùng VAD chứ không ở ngưỡng. Quét ngưỡng là việc có thể làm thêm.

### 6.3 Lượt hai Whisper và độ trễ

**Bản nộp viết gì.**
- Tắt Whisper: WER chốt 5,2% → 17,0% (BLEU −4,25), nên Whisper bắt buộc.
- Cấu hình tốt nhất: small.en beam 3, đệm 0,4 s, chỉ giữ từ trong câu.
- Bỏ: đệm 0,8 s, gợi ý câu trước, chạy Whisper sớm, NLLB cho bản chốt.
- Bảng test 5 bài thời gian thực: WER chốt/tạm 5,14/19,22 → **4,68/17,66**; BLEU 34,49 → **35,73**; bản tạm p50 59 → 80 ms; bản chốt p50/p95 1,72/2,67 s
  → 2,22/**6,00 s**.

**Giải thích.**
- *Vì sao đệm 0,4 s và chỉ giữ từ trong câu?* Điểm cắt câu ước lượng từ thời gian của Zipformer, lệch khoảng ±0,15 s (theo nhật ký). Cắt sát thì Whisper
  nghe nửa từ. Đệm thêm 0,4 s cho chắc, rồi chỉ giữ những từ Whisper nghe được có điểm giữa nằm trong câu. Đệm 0,8 s thì lẫn cả từ của câu bên cạnh.
- *Gợi ý câu trước (initial_prompt):* đưa câu trước làm ngữ cảnh cho Whisper; thực tế Whisper lại bỏ từ và bịa chữ, ví dụ "…in the real world" thành
  "World." (theo nhật ký).
- *Chạy Whisper sớm:* bắt đầu nghe lại ngay khi thấy dấu kết câu. Whisper mất khoảng 1,7 s mỗi câu, lâu hơn nhiều so với khoảng 1 s tiết kiệm được, lại
  tranh CPU với Zipformer. Kết quả p50 chỉ nhanh hơn 3%, p95 còn chậm hơn.
- *p50 và p95:* xếp độ trễ của mọi câu từ nhanh đến chậm. p50 (trung vị) là trải nghiệm điển hình; p95 là mức mà chỉ 5% câu chậm hơn, tức trải nghiệm lúc
  tệ.
- *Đánh đổi:* cấu hình mới chính xác hơn, nhưng 5% câu chậm nhất phải đợi bản chốt 6 s thay vì 2,7 s, vì Zipformer lớn và beam 3 làm CPU nặng hơn. Bù
  lại bản tạm vẫn hiện dưới 0,2 s, nên người xem luôn thấy chữ ngay. Máy yếu có thể dùng cấu hình nhẹ (Zipformer nhỏ, beam 1).
- *Cơ chế máy yếu:* nếu có từ 3 câu đang chờ Whisper trở lên, app bỏ lượt hai cho câu cũ nhất để đuổi kịp (theo nhật ký).

**Thầy có thể hỏi:**
- *"Whisper beam 3 có làm chậm không?"* → Theo nhật ký, Whisper mỗi câu p50 khoảng 1,8 s với beam 3, gần như không chậm hơn beam 1, mà WER giảm và BLEU
  tăng.

### 6.4 Bản tạm kém ở đâu: khâu nghe hay khâu dịch?

**Bản nộp viết gì.** Bảng chrF++: bản tạm so với bản chốt 58,8 (tổng); bản tạm so với dịch cả câu từ cùng chữ Zipformer 69,9 (lỗi do dịch dở dang); dịch
cả câu từ chữ Zipformer so với bản chốt 71,5 (lỗi do nghe sai). Thử dạy Marian dịch câu dở dang: +0,68, dưới ngưỡng +1, bỏ. Chữ sạch 70,6 → 89,2;
giọng thật 56,4 → 60,2. Kết luận: cần sửa nhận dạng.

**Giải thích.**
- Đo trên 3 bài PhoST, 112 câu, chạy thời gian thực. Mỗi câu có ba phiên bản: (a) **bản tạm**, dịch từ chữ Zipformer lúc câu còn dở; (b) **dịch cả câu** từ chữ Zipformer khi đã đủ câu; (c) **bản chốt**,
  dịch từ chữ Whisper.
  - So (a) với (b): chỉ khác "dịch nửa câu" hay "dịch cả câu", nên đo lỗi do dịch dở dang.
  - So (b) với (c): chỉ khác chữ Zipformer hay chữ Whisper, nên đo lỗi do nghe sai.
- 69,9 và 71,5 gần bằng nhau, nghĩa là hai nguồn lỗi cỡ ngang nhau.
- *Lưu ý:* đáp án ở đây là bản chốt của chính hệ thống, không phải bản dịch người làm. Bảng đo bản tạm **khác** bản chốt bao nhiêu.
- *Dạy dịch câu dở dang (prefix augmentation):* thêm cặp "đầu câu → đầu bản dịch", ví dụ "We realized that we" → "Chúng tôi nhận ra mình" (theo nhật
  ký). Tăng ít hơn ngưỡng đặt trước nên bỏ, dù có tăng chút ít: giữ thay đổi dưới ngưỡng là tự lừa mình bằng dao động.
- *Phát hiện quan trọng:* trên chữ sạch, nghe càng nhiều bản tạm càng tốt (70,6 → 89,2), tức Marian dịch nửa câu đã ổn. Trên giọng thật thì gần như phẳng,
  vậy cái kéo bản tạm xuống là chữ Zipformer nghe sai. Kết luận này chuyển công sức sang cải thiện Zipformer (mục 6.5).

### 6.5 Giọng không chuẩn: tự cân bằng âm lượng và finetune Zipformer

**Bản nộp viết gì.**
- Zipformer WER 26,47%, giọng Nhật 82,53%.
- AGC: bài Nhật nhỏ hơn trung vị khoảng 8 lần (RMS 0,0095), lỗi xoá 70%; khuếch đại ×1–20 về 0,07; WER 26,47 → 21,94%, Nhật 82,53 → 33,43% (Hình 2).
- Finetune: model gốc chỉ học LibriSpeech; icefall, RTX 4060, lr 0,002; xuất INT8 68 MB. C3 4,0 giờ, C4 20,8 giờ.
- Bảng dev: 21,66 / 18,73 / **16,51**; Việt/Hàn/Nhật; PhoST 15,42 / 14,59 / 14,76 (Hình 3).
- 8/9 giọng tốt lên; không quên giọng chuẩn; bỏ bài rò rỉ vẫn 16,79 so với 18,67; C4 vào app.
- C5 (dev v3 / test v3 nhiều người nói hơn, thêm Trung Đông, Philippines, Ấn): C5a không giới hạn, C5b ≤ 300 phút mỗi giọng (Việt kém 2 điểm),
  **C5c** ≤ 300 phút trừ giọng Việt → vào app. dev v3 20,93 → 19,89; dev v2 16,51 → 15,77; PhoST 14,76 → 14,35; test v3 (một lần) 20,91 → 19,51.
- LoRA cho Whisper base.en: 6 lần thử, nguyên nhân lặp chữ là mẩu lời thiếu nhãn ở mép đoạn + sửa decoder; cấu hình đúng chỉ ngang gốc (14,63 so với
  14,37); không dùng.
- Thử lại trên khoảng 20 giờ dữ liệu: lặp lại (WER 80%); giới hạn cỡ dữ liệu như cũ còn 18,65%, kém gốc 13,95. Train lâu (khoảng 1000 bước) làm decoder
  gốc mất khả năng dừng; dừng hướng LoRA.

**Giải thích.**

*Tên C1, C3, C4:* là các thí nghiệm của **hướng cải thiện Zipformer** (không liên quan pipeline C): C1 = AGC, C3 = finetune 4 giờ, C4 = finetune 20,8 giờ,
C5 = sẽ train lại sau khi kiểm chứng dữ liệu.

*RMS:* số đo độ to trung bình của âm thanh. 0,0095 so với trung vị 0,0745 (theo nhật ký) là nhỏ hơn khoảng 8 lần. Hình 2 cho thấy dạng sóng gốc gần như
phẳng.

*Bài học của AGC:* nhìn WER thì tưởng "giọng Nhật khó", nhưng thực ra là **âm lượng bản thu**. Không tách ra thì kết luận theo giọng sai. AGC chỉ khuếch
đại, không giảm, để không làm hỏng âm thanh bình thường; chỉ đo trên đoạn có tiếng để không khuếch đại tiếng ồn lúc im lặng. Mức 0,07 là trung vị của bộ
dữ liệu, có căn cứ.

*Vì sao phải dùng icefall?* File trong app là ONNX INT8: trọng số đã làm tròn và chỉ còn phần tính xuôi, nên không train tiếp được. Phải train từ checkpoint
PyTorch gốc bằng icefall (bộ công cụ của tác giả Zipformer, chạy trên Linux nên dùng Docker), rồi xuất lại ONNX INT8 cùng cỡ.

*Epoch, loss, học thuộc:* 1 epoch là học qua toàn bộ dữ liệu một lượt. Loss dev là mức sai trên dữ liệu không học. Loss dev tăng lại trong khi vẫn train
nghĩa là model bắt đầu **học thuộc** (overfitting). Vì vậy chọn epoch có loss dev thấp nhất: epoch 9 với C4 (hình phụ B).

![Hình phụ B. Loss dev của C4 theo epoch: thấp nhất ở epoch 9, sau đó tăng.](hinh_nop/19_C4_loss.png)

*Bảng đầy đủ (giống bản nộp):*

| WER %, dev theo giọng (1.392 câu) | Gốc + AGC | C3 (4,0 giờ) | C4 (20,8 giờ) |
|---|---|---|---|
| Chung | 21,66 | 18,73 | 16,51 |
| Việt / Hàn / Nhật | 22,66 / 28,22 / 26,44 | 18,75 / 21,31 / 22,70 | 14,14 / 16,00 / 18,22 |
| PhoST dev (giọng chuẩn) | 15,42 (gốc) | 14,59 | 14,76 |

*Đọc bảng và Hình 3:*
- Cả ba model được đo trên **cùng** tập dev (1.392 câu), nên so sánh công bằng. Số "gốc + AGC" là 21,66 chứ không phải 21,94, vì tập dev đã được mở rộng
  (21,94 đo trên tập dev cũ 988 câu, theo nhật ký).
- C3 và C4 **chỉ khác lượng dữ liệu**, nên mức giảm 18,73 → 16,51 là do dữ liệu.
- Việt, Hàn, Nhật giảm mạnh nhất (−4,61, −5,31, −4,48 so với C3). Việt và Nhật là hai giọng có nhiều dữ liệu train nhất (523 và 281 phút, theo nhật ký).
- PhoST 14,59 → 14,76: rất nhỏ, vẫn tốt hơn gốc. Đây là kiểm tra model có **quên** giọng chuẩn không, và câu trả lời là không.

*Rò rỉ người nói:* một người có 1 bài ở dev và 2 bài ở train (nhãn Whisper). Model đã nghe giọng người đó lúc train nên được lợi khi chấm bài đó. Đo lại
sau khi bỏ bài đó, C4 vẫn hơn C3, nên kết luận "thêm dữ liệu giúp" vẫn đúng.

*LoRA là gì?* Thay vì sửa toàn bộ trọng số, chỉ train vài ma trận nhỏ gắn thêm vào model (khoảng 1,6% số tham số, theo nhật ký). Ít học thuộc, chạy được
trên GPU 8 GB, train xong gộp vào nên model vẫn cùng cỡ.
- *Vì sao làm với base.en mà không làm với small.en?* Mục tiêu là **giảm độ trễ** bản chốt: base.en nhanh gấp đôi (khoảng 1,0 s so với 2,3 s mỗi câu,
  theo nhật ký). LoRA cho small.en có thể chính xác hơn nhưng vẫn chậm.
- *Lặp chữ:* model sinh mãi một cụm ("you know, you know…"). Nguyên nhân: app đưa vào Whisper đoạn có đệm, nên luôn có nửa câu kế tiếp ở mép; lúc train,
  mẩu lời ở mép đó không có nhãn, model học sai cách dừng. Sửa decoder (phần "viết", quyết định khi nào dừng) trên ít dữ liệu cũng gây lặp. Chỉ khi mép
  đoạn sạch **và** chỉ sửa encoder (phần "nghe") thì mới hết lặp.

**Thầy có thể hỏi:**
- *"C3 và C4 khác gì?"* → Chỉ khác dữ liệu: 4,0 và 20,8 giờ, cùng công thức train.
- *"Sao chọn lr 0,002?"* → Tác giả dùng 0,005 trên bộ lớn hơn nhiều (theo nhật ký); dữ liệu của em ít nên chọn nhỏ hơn để tránh học thuộc.
- *"Rò rỉ có làm sai kết luận không?"* → Không; bỏ bài rò rỉ C4 vẫn hơn C3 1,88 điểm.
- *"LoRA thất bại sao vẫn đưa vào?"* → Vì tìm ra nguyên nhân và điều kiện để nó hoạt động. Em đã thử thêm dữ liệu (20 giờ) và thấy thêm dữ liệu không
  cứu được: train lâu thì lặp lại, train ngắn thì không hơn gốc. Đó là kết luận có số đo, nên em dừng hướng này.
- *"Sao không dừng sớm theo loss?"* → Có dừng theo loss dev, nhưng loss vẫn giảm (0,83 → 0,39) khi WER tăng lên 80%, vì loss đo lúc đã cho sẵn câu đúng,
  còn lặp chữ chỉ hiện khi model tự sinh.

---

## 7. Kết luận và những chỗ cần cải thiện

**Bản nộp viết gì.**
- B và C cải thiện nhờ sửa đúng khâu yếu; A sửa về kiến trúc và dữ liệu.
- Ba bài học: mốc đúng điều kiện triển khai; kiểm tra cả cách đo (7 lỗi); dữ liệu đúng miền giúp hơn model lớn.
- Hình 4: test trước/sau cả ba pipeline.
- Bảng cần cải thiện theo giọng: châu Phi 22,17% (18 phút), Ấn 19,31% (28), Mỹ 18,78% (236), Nhật/Ý 18,22/18,21% (281/48), Mỹ Latin/Trung Đông chưa có trong
  dev (11/0 phút), Việt/Hàn/Anh/Trung đã tốt hơn rõ (14,14/16,00/8,86/6,00%).
- Bảng cần cải thiện theo C5c trên test v3: Mỹ 33,86% (1 người nói), Ấn 26,45%, Trung/Nhật 25,38/24,59%, Trung Đông/Philippines 15,87/14,47%.
- Ngoài giọng: p95 bản chốt 6 s; dữ liệu TED và video YouTube không phát tán.

**Giải thích.**
- *Hình 4:* đo **trước** các cải tiến ở mục 6.5 (AGC, C3, C4), nên phản ánh tối ưu pipeline và lõi dịch, chưa gồm cải thiện giọng.
- *7 lỗi trong cách đo* (theo nhật ký):
  - Ba lỗi ở A: chế độ chạy nhanh bỏ qua 26/33 câu của Whisper; nhãn "Zipformer 20M" thật ra chạy bản lớn; dao động khi CPU bận việc khác.
  - Một lỗi khi train Marian: thư viện xáo thứ tự tập dev khi chấm.
  - Một lỗi ở glossary: "Thụy Điển" và "Thuỵ Điển" là một chữ, chỉ khác chỗ đặt dấu thanh.
  - Hai lỗi ở bộ đo Whisper: không cố định temperature 0, và không lọc từ theo thời gian như app.
- *Đọc bảng cần cải thiện:* có quan hệ rõ giữa **phút train** và **mức cải thiện**. Giọng có nhiều phút (Việt 523, Nhật 281) giảm mạnh; giọng ít phút
  (châu Phi 18, Ấn 28) gần như đứng yên (châu Phi +0,13, Ấn −0,60 so với C3). Muốn tốt lên giọng nào thì phải có dữ liệu giọng đó.
- *Mỹ có 236 phút mà vẫn 18,78%?* Lỗi chèn cao (model ra từ không có trong phụ đề), dấu hiệu phụ đề người làm đã lược bớt lời nói. Tức là một phần "lỗi"
  có thể nằm ở đáp án; điểm kiểm chứng phụ đề sẽ xác nhận.
- *Mỹ Latin, Trung Đông:* quá ít bài sau khi người nghe xác nhận (đoán sai nhiều), chưa đủ để có bài dev, nên chưa đo được.
- *C5:* đúng công thức C4 (lr 0,002, 15 epoch, chọn epoch theo loss dev v3), chỉ đổi dữ liệu. Ba bản cho thấy **cách cân bằng** quan trọng:
  - C5a không giới hạn: Trung Đông 676 phút lấn át, giọng Việt dev v3 21,74 → 23,41.
  - C5b mỗi giọng ≤ 300 phút: tổng tốt hơn C5a (cân bằng giờ có ích) nhưng cắt giọng Việt 523 → 300 phút, Việt còn 23,85.
  - C5c như C5b nhưng giữ đủ giọng Việt: tốt nhất dev v3 (19,89) và dev v2 (15,77); Việt 22,49 trên dev v3 (trong mức dao động ±1,5), 14,01 trên dev v2.
  - Chọn trên dev, test v3 chạy **một lần** cho C5c (kèm C4 làm mốc): 20,91 → 19,51, tốt hơn ở 10/13 giọng (Anh, Ý, Mỹ Latin kém 0,5–0,6, trong mức dao động).

**Thầy có thể hỏi:**
- *"Nếu có thêm thời gian em làm gì?"* → Thu thêm dữ liệu cho châu Phi, Ấn, Mỹ Latin, Trung Quốc; thêm người nói cho dev Trung Đông, Hàn, Anh;
  giảm độ trễ p95 bản chốt. (Đã thử lại LoRA với nhiều dữ liệu hơn: không cải thiện, đợt 20. Đã quét ngưỡng VAD: 7 cấu hình, chênh nhau dưới 0,4 BLEU,
  giữ mặc định, đợt 21. Đã thêm 10 video giọng Ấn chọn tay, giữ được 25,8 phút nhãn Whisper,
  train lại thành C4i nhưng không cải thiện: Ấn 19,31 → 19,47%, đợt 22. Cần phụ đề người làm, cỡ hàng giờ.)
- *"Em học được gì nhất?"* → Số liệu chỉ đáng tin khi kiểm tra cả cách đo, và dữ liệu do máy làm cần người kiểm đúng chỗ. Ví dụ: đoán giọng sai 38%,
  giọng Nhật "khó" hoá ra là do âm lượng.

---

## Từ điển thuật ngữ

| Thuật ngữ | Nghĩa ngắn gọn |
|---|---|
| AGC | Tự cân bằng âm lượng: khuếch đại âm thanh nhỏ về mức chuẩn trước khi nhận dạng |
| ASR | Nhận dạng giọng nói tự động (âm thanh → chữ) |
| Beam | Số phương án câu giữ song song khi sinh câu; lớn thì chuẩn hơn, chậm hơn |
| BLEU / chrF++ / COMET | Chỉ số chấm bản dịch; COMET sát đánh giá người nhất |
| Checkpoint | File trọng số của model tại một thời điểm train |
| Data leakage (rò rỉ) | Thông tin tập đánh giá lọt vào train (câu trùng, cùng người nói), làm điểm cao giả |
| Dev / test | Tập để chỉnh cấu hình / tập giữ kín, chạy một lần để báo cáo |
| Encoder / decoder | Phần "nghe/hiểu" / phần "sinh" đầu ra của model |
| Epoch | Một lượt học qua toàn bộ dữ liệu train |
| Finetune | Train tiếp model có sẵn trên dữ liệu riêng với lr nhỏ |
| Glossary | Bảng thuật ngữ ép cách dịch |
| INT8 | Lưu trọng số bằng số nguyên 8 bit: nhỏ, nhanh |
| LocalAgreement | Chỉ khoá phần bản dịch trùng nhau qua nhiều lần dịch liên tiếp |
| LoRA | Chỉ train vài ma trận nhỏ gắn thêm thay vì toàn bộ trọng số |
| Loss | Mức sai mà model tối ưu; loss dev đo trên dữ liệu không học |
| OCR | Nhận dạng chữ trong ảnh |
| Overfitting (học thuộc) | Model nhớ dữ liệu train thay vì học quy luật chung |
| p50 / p95 | Mức mà 50% / 95% trường hợp nhanh hơn |
| Pseudo-labeling | Dùng model mạnh tạo nhãn cho dữ liệu chưa có nhãn, lọc rồi dùng để train |
| RMS | Độ to trung bình của tín hiệu âm thanh |
| Streaming / transducer | Nhận dạng ra chữ liên tục khi đang nghe / kiểu model dùng cho streaming |
| Trần | Điểm dịch khi giả sử nhận dạng hoàn hảo; dùng để tìm khâu yếu |
| VAD | Phát hiện đoạn có tiếng người nói |
| WER | Tỉ lệ lỗi từ = (thay + xoá + chèn) / số từ đáp án |

## Câu hỏi tổng hợp để ôn nhanh

| Câu hỏi | Ý chính để trả lời | Mục |
|---|---|---|
| Đóng góp học máy chính? | Xây dữ liệu có kiểm chứng; finetune có kiểm soát; đánh giá đúng | Tóm tắt |
| Sao chạy local? | Riêng tư, không mạng, trễ ổn định; phải nhẹ, chạy CPU | 1 |
| Sao COMET là chỉ số chính? | Sát đánh giá người; BLEU phạt bản dịch khác chữ | 1 |
| Dữ liệu nào tự làm? | Ảnh phụ đề cứng (B), TED theo giọng (A) | 2.1 |
| Sao chia theo bài? | Một người nói chỉ thuộc một tập | 2.2 |
| Nhãn máy tin được không? | Lọc đồng thuận + lọc lặp; nghe nhầm 2,90%; chỉ train | 2.2 |
| Token `>>vie<<`? | +3,5 BLEU; mốc phải dùng đúng cách | 3 |
| Sao Marian thay NLLB? | Chênh < 1 COMET, nhẹ 8,5 lần, nhanh 4 lần | 3 |
| B gặp vấn đề gì? | OCR dính chữ; bộ đo quá dễ; chữ nhỏ; chữ hoa | 4 |
| Sao C không cần Whisper lớn hơn? | BLEU cả bài ≈ trần, khâu yếu là dịch | 5 |
| Sao A có hai lượt? | Zipformer nhanh cho bản tạm, Whisper chuẩn cho bản chốt | 6.1 |
| VAD có vấn đề gì? | Chỉ dựa VAD không ngắt được câu; reset luồng mất từ đầu; đổi vai trò VAD | 6.2 |
| Bản tạm nhảy sửa thế nào? | Khoá phần trùng qua 2 bản dịch, ép bản mới giữ phần khoá | 6.2 |
| p50, p95? | Trung vị / mức mà 95% câu nhanh hơn | 6.3 |
| Bản tạm kém do đâu? | Dịch dở dang và nghe sai ngang nhau; trên giọng thật do nghe | 6.4 |
| Giọng Nhật 82,53%? | Do âm lượng nhỏ, không do giọng; AGC sửa còn 33,43% | 6.5 |
| C3 và C4 khác gì? | Chỉ khác dữ liệu; 18,73 → 16,51 | 6.5 |
| Có quên giọng chuẩn? | PhoST 14,76, vẫn tốt hơn gốc 15,42 | 6.5 |
| LoRA sao không dùng? | Hết lặp nhưng chỉ ngang gốc; thêm 20 giờ dữ liệu thì lặp lại (80%) hoặc kém gốc (18,65 so với 13,95) | 6.5 |
| Cần cải thiện ở đâu? | Châu Phi, Ấn, Mỹ Latin, Trung Đông (ít dữ liệu); p95 bản chốt 6 s | 7 |
| Kết quả test của bản cuối? | C5c trên test v3: 19,51% (C4 20,91%), chạy một lần | 6.5, 7 |
| Sao không dùng C5b? | Giọng Việt (ưu tiên số 1) kém 2 điểm vì bị cắt dữ liệu; C5c sửa được | 6.5 |
