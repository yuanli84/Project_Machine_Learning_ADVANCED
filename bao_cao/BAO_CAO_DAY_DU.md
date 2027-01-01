# Báo cáo đầy đủ đề tài: Ứng dụng dịch Anh → Việt thời gian thực chạy trên máy cá nhân

<div class="abstract"><b>Tóm tắt.</b> Nhóm 11 xây dựng một ứng dụng desktop dịch tiếng Anh sang tiếng Việt, chạy hoàn toàn trên máy cá nhân bằng CPU,
không cần mạng. Ứng dụng có ba pipeline dùng chung một lõi dịch Marian đã finetune (75 MB): <b>A</b> dịch giọng nói đang phát trên máy theo thời gian
thực, <b>B</b> dịch chữ trong ảnh và trên màn hình, <b>C</b> dịch video tải lên. Báo cáo này trình bày toàn bộ đề tài: dữ liệu và cách chia tập, cách tối
ưu từng pipeline, các vấn đề gặp phải, cách khắc phục, mức cải thiện đo được, những gì chưa giải quyết được và ý nghĩa của đề tài. Kết quả chính trên
tập test: BLEU của B với ảnh khó 29,82 → 32,26; COMET của C 77,80 → 82,09; BLEU cả bài của A 34,49 → 35,73. Với giọng không chuẩn, nhóm tự xây một bộ
dữ liệu chia theo giọng (46 giờ âm thanh thô, 13 giọng, có người nghe xác nhận) và finetune Zipformer: bản cuối C5c giảm WER trên test v3 từ 20,91%
xuống 19,51%, giọng Philippines giảm 4,0 điểm, Ấn Độ 2,9, Trung Đông 1,7, và giọng Việt không bị kém đi.</div>

## 1. Bài toán và mục tiêu

Khi xem video, họp trực tuyến, chơi game hay đọc tài liệu tiếng Anh, người dùng Việt thường cần bản dịch ngay lúc đó. Các dịch vụ dịch trên mạng
phải gửi âm thanh, hình ảnh ra ngoài và cần kết nối ổn định. Đề tài đặt mục tiêu làm một ứng dụng:

- **Chạy cục bộ:** dữ liệu không rời khỏi máy, không cần mạng sau khi cài.
- **Nhẹ:** chạy bằng CPU của máy cá nhân, bật thường trực mà không chiếm nhiều tài nguyên. Vì vậy nhóm chọn model nhỏ và lượng tử INT8.
- **Độ trễ thấp:** với giọng nói trực tiếp, chữ phải hiện gần như ngay khi người nói nói.
- **Dịch được giọng không chuẩn:** người nói tiếng Anh trong video người Việt hay xem thường không phải người bản xứ (người Việt, Nhật, Ấn,
  Trung Đông, Philippines...), trong khi các model nhận dạng giọng nói mã nguồn mở chủ yếu học giọng Mỹ.

## 2. Kiến trúc hệ thống

```
Giao diện Electron + React ──REST + SignalR──► Backend ASP.NET Core (net10, SQLite, chỉ nghe 127.0.0.1)
                                                  │ stdin/stdout, mỗi dòng một JSON
                        ┌─────────────────────────┼─────────────────────────┐
                        ▼                         ▼                         ▼
              Engine A (Python)          Engine B (Python)          Engine C (Python)
              giọng nói trực tiếp        ảnh, màn hình, camera      video tải lên
                        └──────────── lõi dịch chung: Marian E7, CTranslate2 INT8 ────────────┘
```

| Pipeline | Đầu vào | Các bước chính | Hiển thị |
|---|---|---|---|
| A | Âm thanh đang phát trên máy (WASAPI loopback) | VAD → cân bằng âm lượng → Zipformer → đặt dấu câu → tách câu → bản tạm; Whisper nghe lại → bản chốt | Phụ đề nổi trong suốt trên màn hình |
| B | Ảnh tải lên, dán, chụp màn hình, phụ đề cứng, camera | OCR (PP-OCRv4 dò chữ + en_PP-OCRv5 đọc chữ) → gom dòng → chuẩn hoá chữ hoa → Marian | Tab dịch ảnh, overlay |
| C | File video | Whisper small.en (thời gian từng từ) → gom câu → Marian → glossary | Trình xem kiểu karaoke, xuất .srt |

Ba engine dùng chung: lõi dịch Marian E7, bảng thuật ngữ (glossary) chung và glossary theo chủ đề, khung "Bạn đang xem gì?" để chọn chủ đề.
Ứng dụng được đóng gói thành một thư mục chạy ngay (Python nhúng, backend tự chứa, model đi kèm), nén zip khoảng 955 MB, không cần cài thêm gì.

## 3. Cách làm việc và cách đo

### 3.1 Quy tắc thực nghiệm

Nhóm giữ các quy tắc sau trong suốt đề tài, để mỗi con số trong báo cáo đều so sánh được và không bị "chỉnh cho đẹp":

1. **Chỉ chỉnh trên tập dev; tập test chạy một lần** cho cấu hình đầu và cấu hình cuối.
2. **Mỗi lần chỉ đổi một yếu tố**, để biết thay đổi nào gây ra kết quả.
3. **Đặt ngưỡng giữ hay bỏ trước khi chạy** (ví dụ: dịch câu dở dang phải tăng ít nhất 1 điểm mới giữ).
4. **Đo đúng điều kiện triển khai:** model INT8, chạy trên CPU, chạy thời gian thực với pipeline A.
5. **Mốc so sánh phải công bằng:** ví dụ Marian gốc phải có token `>>vie<<` như lúc chạy thật (thiếu token làm mốc thấp đi 3,5 BLEU).
6. **Ghi lại mọi thử nghiệm**, kể cả thử nghiệm thất bại, kèm lý do, cách làm, kết quả và quyết định (nhật ký `BAO_CAO_TONG_HOP.md`, 24 đợt).

### 3.2 Chỉ số

| Chỉ số | Đo gì | Dùng cho |
|---|---|---|
| WER (tỉ lệ lỗi từ) | số từ thay, xoá, chèn so với lời đúng, chia cho số từ đúng | nhận dạng giọng nói (A, C), nhận dạng chữ (B) |
| BLEU, chrF++ | độ trùng từ / ký tự giữa bản dịch máy và bản dịch người | dịch |
| COMET | model chấm độ đúng nghĩa của bản dịch | dịch (chỉ số chính) |
| p50 / p95 độ trễ | trung vị / mức mà 95% câu nhanh hơn | độ trễ bản tạm, bản chốt (A) |
| Số ký tự bị rút lại | bản dịch tạm thay đổi phần đã hiện bao nhiêu | độ ổn định bản tạm (A) |

**Mức dao động:** train lại cùng dữ liệu, WER chung lệch khoảng ±0,5 điểm, WER một giọng ít câu lệch tới khoảng ±1,5 điểm. Chênh lệch nhỏ hơn
mức này không được dùng để kết luận.

## 4. Dữ liệu

### 4.1 Các bộ dữ liệu dùng trong đề tài

| Bộ dữ liệu | Nguồn | Xử lý | Dùng để | Pipeline |
|---|---|---|---|---|
| IWSLT'15 En–Vi | phụ đề TED có bản dịch, công khai | xoá 4.353 cặp train trùng dev/test | train và đo lõi dịch (dev tst2012, test tst2013) | A, B, C |
| PhoMT | văn bản song ngữ, công khai | lấy 500 nghìn cặp làm train | train lõi dịch | A, B, C |
| PhoST | bài TED có âm thanh và bản dịch, công khai | cắt mỗi bài ≤ 3 phút; dev 31 bài, test 28 bài | đo nhận dạng + dịch trên giọng thật | A, C |
| Ảnh phụ đề cứng | nhóm tự sinh | vẽ câu IWSLT lên khung video: 16 font, cỡ 18–48 px, nén JPEG; bộ khó có chữ nhỏ, mờ | đo OCR và dịch ảnh | B |
| **TED / YouTube theo giọng** | nhóm tự xây | mục 4.2–4.5 | đo và cải thiện nhận dạng theo giọng | A |

**Bộ ảnh cho B phải tự sinh** vì chưa có bộ công khai nào gồm ảnh chữ tiếng Anh kèm bản dịch tiếng Việt. Khi xem lại ảnh mẫu, nhóm thấy một số
khung nền lấy từ video đã có sẵn phụ đề thật mà đáp án không có, nên OCR đọc đúng vẫn bị chấm sai. Nhóm cho OCR quét trước các khung nền, bỏ khung có
chữ (13/24 khung bị loại), rồi tạo lại: dev 100 ảnh, test 200 ảnh, dev khó 150 ảnh, test khó 200 ảnh.

**Tránh rò rỉ giữa train và test của lõi dịch:** PhoMT có chứa câu TED trùng với IWSLT dev/test, nên mọi câu train trùng dev/test bị xoá trước
khi finetune.

### 4.2 Vì sao phải tự xây bộ dữ liệu theo giọng

Khi dùng thử, ứng dụng dịch tốt giọng chuẩn nhưng kém hẳn với giọng không chuẩn. Muốn cải thiện có chủ đích thì phải đo được vấn đề này theo từng
giọng, nhưng các bộ công khai (IWSLT, PhoST, LibriSpeech) đều không ghi người nói thuộc giọng nào. Vì không đủ người để tự ghi âm, nhóm lấy video
có phụ đề do người làm: bài TED/TEDx, rồi mở rộng sang phỏng vấn, podcast, vlog trên YouTube khi TED không đủ bài cho một giọng.

### 4.3 Quy trình thu thập và gán nhãn

| Bước | Làm gì | Vì sao |
|---|---|---|
| 1. Tìm bài | tìm theo từ khoá riêng cho từng giọng (TEDx ở nước đó, tên người nói...); về sau người làm đề tài tự chọn và gửi link | máy chỉ đoán giọng theo từ khoá |
| 2. Kiểm tra tiếng Anh | Whisper nghe 90 giây, so với phụ đề EN; lệch quá nhiều thì loại | TEDx địa phương hay nói tiếng bản xứ, khi đó phụ đề EN chỉ là bản dịch |
| 3. Tải | âm thanh 16 kHz mono (đúng dạng app nghe), luôn chọn luồng âm thanh gốc | YouTube có video lồng tiếng tự động sang 20 thứ tiếng |
| 4. Ghép câu | nối dòng phụ đề tới dấu kết câu; câu dài quá 15–20 s thì ngắt ở ranh giới dòng | Whisper chỉ nghe 30 s mỗi lần; model dịch cần câu hoàn chỉnh |
| 5. Kiểm tra trùng | so từng câu với IWSLT train/test và PhoST dev/test | bài nằm trong tập đánh giá cũ không được đưa vào train |
| 6. **Người nghe xác nhận giọng** | mỗi bài nghe khoảng 10 giây ở 1/3 bài, ghi đúng / sai và giọng thật | máy đoán sai nhiều (bảng dưới) |
| 7. Chấm phụ đề | Whisper nghe từng câu train, câu lệch phụ đề quá 30% (WER > 0,3) thì bỏ | phụ đề đôi khi lược lời hoặc lệch thời gian |

**Bước người nghe là không thể bỏ.** Đoán giọng theo từ khoá chỉ đúng 62% ở vòng đầu (46/74 bài) và 44–74% ở các vòng sau; phần lớn bài đoán sai
hoá ra là người Mỹ (tìm "TEDxDubai" vẫn ra người Mỹ). Nhóm đã thử model nhận diện giọng tự động CommonAccent, nhưng model này sai cả ở bài biết chắc
nhãn (người Nigeria, người Malawi bị đoán là giọng Anh), nên không dùng được. Tổng cộng người làm đề tài đã nghe xác nhận hơn 400 bài.

![Hình 1. Tỉ lệ máy đoán đúng giọng theo từ khoá, theo kết quả người nghe xác nhận.](hinh_nop/11_xac_nhan_giong.png)

**Ba nguồn nhãn, mỗi nguồn có quy tắc riêng:**

| Nguồn nhãn | Là gì | Được dùng ở |
|---|---|---|
| Phụ đề người làm (`human_ted`, `human_upload`) | phụ đề TED hoặc phụ đề chủ kênh tự tải lên | train, dev, test |
| Phụ đề tự động đã kiểm (`auto_verified`) | phụ đề tự động YouTube của video mà người làm đề tài đã nghe và xác nhận là đúng | train và dev/test (ngoại lệ có ghi rõ nguồn) |
| Nhãn Whisper (pseudo-label) | Whisper large-v3 chép lời video chỉ có phụ đề tự động; chỉ giữ đoạn mà large-v3 và phụ đề tự động lệch nhau ≤ 20% và không có cụm từ lặp | chỉ train |

**Kiểm chứng nhãn Whisper** trên 12 bài giọng Việt có phụ đề người làm: Whisper large-v3 có bịa chữ thật (một câu lặp khoảng 30 lần, câu tiếng Tây
Ban Nha lúc có nhạc). Bộ lọc đồng thuận loại được 58/62 đoạn bị lặp, bộ lọc lặp loại nốt phần còn lại; trên đoạn được giữ, lỗi nghe nhầm chỉ còn
2,90%. Đổi lại chỉ khoảng 30% số đoạn được giữ.

**Cấu trúc lưu trữ:** mỗi bài là một thư mục `dataset/ted_accent/accent_<giọng>/<nguồn nhãn>/<mã video>/` gồm `audio.wav` (cả bài, 16 kHz),
phụ đề gốc và `segments.jsonl` (mỗi dòng một câu: giây bắt đầu, giây kết thúc, câu EN, câu VI nếu có). Bài chờ xác nhận nằm ở `_cho_xac_nhan/`,
bài bị loại nằm ở `_bi_loai/` (không xoá, để kiểm tra lại được).

![Hình 2. Một đoạn 22 giây của một bài: dạng sóng audio.wav và các câu trong segments.jsonl.](hinh_nop/14_cau_truc_du_lieu.png)

### 4.4 Chia train / dev / test

**Nguyên tắc chia (áp dụng cho mọi phiên bản):**

1. **Chia theo người nói, không chia theo câu.** Mọi câu của một bài nằm trọn trong một tập. Một người nói, hoặc một kênh có cùng người dẫn, chỉ
   được nằm ở **một** trong ba tập train / dev / test. Nếu chia theo câu, model được nghe chính giọng người đó lúc train rồi được chấm trên giọng đó,
   điểm sẽ cao giả. Ví dụ: cả 34 tập The Mo Show đều có người dẫn Mo Islam nên cả kênh chỉ nằm trong train; kênh HaVN-life là một người nói nên chỉ
   giữ 2 video cho dev, bỏ 11 video còn lại.
2. **Dev và test không trùng tập đánh giá cũ** (IWSLT, PhoST), và dev/test luôn có nhãn do người làm hoặc đã được người kiểm.
3. **Nhãn Whisper chỉ vào train**, không bao giờ vào dev/test.
4. **Dev/test giới hạn 15 phút lời nói mỗi bài mới**, để một bài dài không quyết định điểm của cả giọng.
5. **Cân bằng số giờ giữa các giọng trong train** (mục 4.5), để model không thiên về giọng có nhiều dữ liệu.
6. **Dò rò rỉ người nói tự động** sau mỗi lần thêm bài (`check_v3.py`: tách tên người nói từ tiêu đề, so không dấu giữa các tập) và kiểm tra toàn
   vẹn (`validate_dataset.py`: định dạng 16 kHz mono, mốc thời gian nằm trong audio, không câu rỗng, không mã HTML, không bài nằm ở hai tập).
   Hai lỗi rò rỉ đã bắt được: Shah Rukh Khan có bài ở test mới và ở dev cũ (bỏ bài mới); Hoang Huy Nguyen có bài ở dev cũ và 2 bài ở train (không
   đưa bài đó vào dev v3).

**Ba phiên bản tập đánh giá** (giữ nguyên phiên bản cũ để so được với kết quả cũ):

| Phiên bản | Dev | Test | Dùng cho |
|---|---|---|---|
| v1 | mỗi giọng 1 bài | mỗi giọng 1–2 bài | C1, C3 |
| v2 | 11 bài, 1.392 câu, 139 phút | 18 bài, 2.227 câu, 214 phút | C4, C4i |
| **v3** | **25 bài, 2.571 câu, 299 phút** | **28 bài, 3.520 câu, 350 phút** | C5 (bản cuối) |

v3 = v2 cộng thêm bài mới với người nói mới, tập trung vào các giọng người làm đề tài ưu tiên: châu Á (Việt Nam > Nhật > Hàn > Trung), Trung Đông /
Ả Rập, Ấn Độ, và giọng Philippines mới. Nguồn nhãn của dev v3: 10 bài phụ đề TED, 5 bài phụ đề chủ kênh, 10 bài phụ đề tự động đã kiểm; test v3:
18 / 3 / 7 bài.

| Giọng | Train C5c (phút thực dùng) | Dev v3: người nói / phút | Test v3: người nói / phút |
|---|---|---|---|
| Việt Nam | 523,7 | 4 / 49,5 | 4 / 42,8 |
| Trung Đông | 300,0 (từ 888 phút thô) | 1 / 14,9 | 2 / 26,6 |
| Nhật | 282,5 | 3 / 32,5 | 3 / 37,9 |
| Philippines | 236,8 | 4 / 58,2 | 4 / 58,0 |
| Mỹ | 236,4 | 1 / 11,7 | 1 / 11,8 |
| Ấn Độ | 60,4 | 4 / 44,8 | 3 / 38,8 |
| Ý | 47,5 | 1 / 13,5 | 2 / 34,2 |
| Trung Quốc | 28,7 | 3 / 37,1 | 3 / 34,6 |
| Anh | 28,7 | 1 / 9,9 | 1 / 12,9 |
| Hàn | 27,5 | 1 / 8,7 | 1 / 10,0 |
| Châu Phi | 18,5 | 1 / 18,3 | 1 / 16,6 |
| Pháp | 15,8 | | 1 / 14,6 |
| Mỹ Latin | 11,1 | | 1 / 11,2 |
| **Tổng** | **1.818 phút (30,3 giờ), 18.266 câu** | **25 bài** | **28 bài** |

![Hình 3. Số phút lời nói theo giọng: train của C5c và dev v3 / test v3.](hinh_nop/20_dataset_v3.png)

**Dữ liệu thô trước lọc:** 132 bài phụ đề TED (1.476 phút), 55 bài gán tay vào train (1.187 phút: 34 tập The Mo Show giọng Trung Đông, 20 bài TEDx
Philippines, 1 bài giọng Ấn), 116 bài nhãn Whisper (120 phút). Tổng khoảng 46 giờ. Sau khi bỏ câu ngắn hơn 1 s hoặc dài hơn 20 s, câu có phụ đề lệch
lời nói (WER > 0,3) và cắt giọng Trung Đông về 300 phút, còn 30,3 giờ để train.

### 4.5 Cân bằng số giờ giữa các giọng: đo bằng thực nghiệm

Quy tắc "cân bằng số giờ" được kiểm chứng bằng ba bản train cùng công thức, chỉ khác cách giới hạn:

| Bản | Cách giới hạn | WER dev v3 | Giọng Việt dev v3 |
|---|---|---|---|
| C5a | không giới hạn: Trung Đông 676 phút lấn át | 20,25 | 23,41 |
| C5b | mỗi giọng ≤ 300 phút: Việt bị cắt 523 → 300 phút | 20,09 | 23,85 |
| **C5c** | mỗi giọng ≤ 300 phút, **trừ giọng Việt** (giữ đủ 523 phút) | **19,89** | **22,49** |

C5b ít dữ liệu hơn C5a mà vẫn tốt hơn, nên cân bằng là có ích. Nhưng cắt giọng Việt, giọng của nhóm người dùng chính, làm giọng Việt kém đi; giữ đủ giọng
Việt (C5c) cho kết quả tốt nhất cả ở tổng lẫn giọng Việt.

![Hình 4. WER theo giọng trên dev v3 của C4 và ba cách cân bằng dữ liệu C5a, C5b, C5c.](hinh_nop/23_C5abc_dev_v3.png)

### 4.6 Lỗi dữ liệu đã phát hiện và sửa

| Lỗi | Phát hiện thế nào | Sửa | Ảnh hưởng tới kết quả cũ |
|---|---|---|---|
| Mã HTML `&nbsp;` trong phụ đề chủ kênh thành từ "nbsp" trong nhãn, câu bị gộp dài | đọc câu nghi sai của một kênh có WER 41% | đổi mã HTML thành ký tự ở mọi chỗ đọc phụ đề, tạo lại câu cho 24 bài, chấm lại 9 bài train | dev v2 không bị ảnh hưởng, nên kết quả cũ vẫn đúng |
| Câu dài 30–48 s trong dev/test (Whisper chỉ nghe 30 s, WER tăng giả) | quét độ dài câu | ngắt câu ở ranh giới dòng phụ đề (tối đa 15–20 s) | dev cũ không có câu > 29 s |
| Phụ đề tự động sai ở một kênh giọng Việt | Whisper base.en lệch 41% | Whisper large-v3 nghe lại từng câu, chỉ giữ câu đồng thuận (giữ 66/108 và 68/142 câu) | |
| Video tiếng Hindi có phụ đề "en" là bản máy dịch | YouTube không có `en-orig` | tự bỏ video không có phụ đề gốc tiếng Anh | |
| Câu kết thúc trễ hơn audio, câu chồng thời gian | lhotse báo lỗi khi train | cắt đuôi câu về độ dài audio, bỏ câu chồng | |
| 8 bài nhãn Whisper rỗng | `validate_dataset.py` | bỏ khỏi train | |

## 5. Lõi dịch dùng chung: Marian

Nhóm finetune `Helsinki-NLP/opus-mt-en-vi` trên IWSLT và PhoMT bằng Hugging Face `Seq2SeqTrainer`, rồi chuyển sang CTranslate2 INT8. Vì chữ đưa vào
lõi dịch trong app luôn do máy nhận dạng ra, 30% câu train được thêm nhiễu giống đầu ra ASR/OCR (viết thường, bỏ dấu câu).

| Tập test | Marian gốc + token | **E7 (dùng trong app)** |
|---|---|---|
| IWSLT tst2013 BLEU / COMET | 36,79 / 86,18 | 37,49 / 86,60 |
| PhoMT test BLEU / COMET | 33,68 / 83,69 | 36,22 / 84,18 |
| Câu không dấu câu (dev), BLEU | 11,48 | 29,33 |

**Các hướng đã thử và bỏ:** lọc câu theo độ dài, tăng learning rate, train lâu gấp đôi (Marian gần bão hoà); NLLB-600M (chỉ hơn dưới 1 điểm COMET nhưng
nặng gấp 8,5 lần và chậm gấp 4 lần); dịch kèm câu trước (E9: xưng hô nhất quán hơn, 39,9 → 28,7 lần đổi trên 100 cặp câu, nhưng E9 không có ngữ cảnh
cũng đạt 29,0, nên lợi ích đến từ model chứ không từ ngữ cảnh).

**Glossary.** Bản đầu làm bản dịch kém đi (chrF++ 55,58 → 55,12) vì thay thuật ngữ trên câu nguồn làm méo câu. Đổi sang "dịch thường trước, chỉ áp
thuật ngữ khi bản dịch thiếu" và bỏ 70 mục có hại thì hết gây hại (55,90). Sau đó glossary được tách thành bảng **chung** luôn bật (907 mục: tên người,
địa danh, thương hiệu) và **38 bảng theo chủ đề** (bóng đá, F1, esports, chứng khoán, y tế...). Người dùng gõ ngữ cảnh vào khung "Bạn đang xem gì?";
app dò từ khoá và tên riêng, không khớp thì dùng model embedding MiniLM đa ngôn ngữ (INT8, 113 MB). Mỗi chủ đề phải đạt 5 yêu cầu đặt trước, trong
đó có yêu cầu không làm giảm chrF++ trên câu PhoMT thật. Trên tập câu giữ kín, bộ chọn đúng 65/73 câu và không bật nhầm câu đời thường nào (0/14).

## 6. Pipeline B: dịch chữ trong ảnh

| Vấn đề | Nguyên nhân | Cách khắc phục | Kết quả |
|---|---|---|---|
| OCR đọc dính chữ ("thekey"), WER 31,5% | model đọc chữ mặc định học tiếng Trung, bỏ dấu cách tiếng Anh | đổi sang en_PP-OCRv5 | WER 1,8% |
| Bộ đo quá dễ, mọi tham số cho cùng kết quả | ảnh chữ to, rõ | tạo thêm bộ ảnh khó (chữ nhỏ, mờ) | một tham số "tốt" ở bộ dễ hoá ra làm giảm 1,69 BLEU ở bộ khó |
| Chữ nhỏ đọc sai | model dò chữ bỏ sót chữ thấp | phóng ảnh tự động khi chữ cao dưới 22 px (đã thử phóng mọi ảnh ×1,5, ×2, đổi ngưỡng) | BLEU cao nhất, chậm thêm 81 ms ở trung vị |
| Chữ VIẾT HOA dịch rất kém | Marian ít gặp câu viết hoa toàn bộ | chuẩn hoá chữ hoa trước khi dịch | BLEU câu viết hoa 13,5 → 25,9 |

| Test B | Ban đầu | Sau tối ưu |
|---|---|---|
| Ảnh khó: OCR WER / BLEU | 13,15% / 29,82 | **10,72% / 32,26** |
| Ảnh thường: BLEU / COMET | 34,20 / 85,29 | **36,09 / 85,79** |

## 7. Pipeline C: dịch video

Khi đo hệ thống ban đầu, WER của Whisper chỉ 4,4%, và BLEU cả bài (30,87) gần bằng "trần" khi dịch thẳng lời chép mẫu (30,79). Nghĩa là lỗi nhận
dạng gần như không làm mất điểm dịch, nên khâu cần sửa ở C là **dịch**, không phải nhận dạng. Phân tích này giúp nhóm không tốn công vào model nhận dạng
lớn hơn: Whisper medium.en không tốt hơn mà chậm gấp 2–3 lần.

Hai thay đổi được giữ: cho Whisper dùng câu trước làm ngữ cảnh (độ lệch đầu câu p90 938 → 645 ms trên dev, phụ đề khớp thời gian hơn), và dùng lõi
dịch E7 kèm token `>>vie<<`. Thêm bộ lọc chống lặp chữ khi có nhạc nền; trên 5 bài PhoST dev bật hay tắt bộ lọc cho kết quả giống hệt, tức không gây hại.

| Test C (PhoST, 28 bài) | Ban đầu | Sau tối ưu |
|---|---|---|
| BLEU / COMET | 27,22 / 77,80 | **30,80 / 82,09** |

## 8. Pipeline A: dịch giọng nói trực tiếp

Đây là pipeline khó nhất: vừa nghe, vừa ngắt câu, vừa dịch trong lúc người nói vẫn đang nói, tất cả trên CPU.

### 8.1 Kiến trúc hai lượt

```
âm thanh ─┬─► AGC ─► Zipformer (ra chữ liên tục) ─► đặt dấu câu ─► tách câu ─┬─► BẢN TẠM (~0,1 s)
          │                                                                │    Marian beam 1, khoá phần ổn định
          └─► Silero VAD (báo "người nói vừa dừng")                        └─► BẢN CHỐT (~2 s)
                                                                                Whisper nghe lại câu → Marian beam 4
```

Zipformer streaming nhận dạng nhanh nhưng sai nhiều, dùng cho bản tạm để chữ hiện gần như ngay. Whisper chính xác hơn nhưng chậm, dùng để nghe lại
từng câu và thay bản tạm bằng bản chốt. Tắt Whisper thì WER câu chốt tăng từ 5,2% lên 17,0% và BLEU giảm 4,25, nên lượt hai là bắt buộc.

### 8.2 Các vấn đề và cách khắc phục

| Vấn đề | Nguyên nhân | Cách khắc phục | Kết quả |
|---|---|---|---|
| Không ngắt được câu khi nói liên tục; câu dài 40 từ rồi bị cắt cứng | chỉ ngắt khi VAD thấy im lặng, chữ Zipformer không có dấu chấm | thêm model đặt dấu câu (7 MB); chốt câu ở dấu kết câu khi đã nghe thêm 2 từ; câu > 24 từ cắt ở dấu phẩy, rồi từ nối, cuối cùng mới cắt cứng | 5/10 câu tách đúng ở dấu kết câu (trước: 0) |
| Mất vài từ đầu câu ("then you can start with" → "t with") | khởi động lại luồng nhận dạng ở mỗi khoảng lặng; VAD báo muộn | luồng nhận dạng chạy liên tục, VAD chỉ là tín hiệu "vừa dừng"; luồng mới mồi 1 s im lặng | hết mất từ đầu |
| Bản dịch tạm nhảy liên tục | mỗi lần dịch lại, phần đầu bản dịch đổi | chỉ khoá phần trùng nhau qua 2 bản dịch liên tiếp, ép bản mới bắt đầu bằng phần đã khoá | ký tự bị rút lại 14,5 → 0 trên 100 ký tự |
| Giọng Nhật WER 82,53% | bài thu âm nhỏ hơn trung vị 8 lần, Zipformer gần như không ra chữ (lỗi xoá 70%) | tự cân bằng âm lượng (AGC) về RMS 0,07, hệ số 1–20, chỉ tính trên đoạn có tiếng | WER chung 26,47 → 21,94%; Nhật 82,53 → 33,43% |
| Zipformer kém với giọng không chuẩn | model gốc chỉ học LibriSpeech (người Mỹ đọc sách) | finetune trên bộ dữ liệu theo giọng (mục 8.4) | test v3 20,91 → 19,51% (so với C4) |
| Bản chốt trễ tới 6 s ở 5% câu chậm nhất trên máy yếu | Whisper small.en chiếm CPU | thêm chế độ Whisper base.en cho máy yếu | p95 trên máy 4 luồng 6,4 → 2,2 s, đổi lại BLEU −1,7 |

![Hình 5. 8 giây của bài dev giọng Nhật trước và sau khi tự cân bằng âm lượng.](hinh_nop/13_agc_minh_hoa.png)

Ngưỡng VAD được quét có kiểm soát (7 cấu hình trên 5 bài PhoST dev, chạy lại cấu hình mặc định để đo dao động): không cấu hình nào tốt hơn mặc định ở
cả WER lẫn BLEU, chênh lệch đều dưới 0,4 BLEU, nên giữ mặc định.

### 8.3 Bản tạm kém do nghe hay do dịch?

Nhóm tách nguồn lỗi bằng cách so ba phiên bản của mỗi câu (3 bài PhoST, 112 câu): bản tạm so với bản chốt chrF++ 58,8 (tổng lỗi); bản tạm so với bản
dịch cả câu từ cùng chữ Zipformer 69,9 (lỗi do dịch khi câu còn dở); bản dịch cả câu từ chữ Zipformer so với bản chốt 71,5 (lỗi do Zipformer nghe
sai). Hai nguồn cỡ ngang nhau. Thử dạy Marian dịch câu dở dang (E10) chỉ tăng 0,68 điểm, dưới ngưỡng +1 đặt trước, nên bỏ. Trên giọng thật, bản tạm gần
như không tốt lên khi nghe thêm (56,4 → 60,2), nên nhóm kết luận chỗ cần sửa là **nhận dạng của Zipformer với giọng không chuẩn**, dẫn tới mục 8.4.

### 8.4 Finetune Zipformer theo giọng: C3 → C4 → C5c

Finetune từ checkpoint PyTorch bằng icefall trên GPU RTX 4060: learning rate 0,002, 15 epoch, chọn epoch có loss dev thấp nhất (sau đó loss tăng do học
thuộc), xuất lại INT8 cùng kích thước 68 MB, nên app không nặng thêm. Mỗi bản chỉ đổi **dữ liệu**, giữ nguyên công thức:

| WER % | Gốc + AGC | C3 (4,0 giờ) | C4 (20,8 giờ) | **C5c (30,3 giờ)** |
|---|---|---|---|---|
| dev v2 (1.392 câu) | 21,66 | 18,73 | 16,51 | **15,77** |
| dev v3 (2.571 câu) | | | 20,93 | **19,89** |
| PhoST dev (giọng chuẩn) | 15,42 (gốc) | 14,59 | 14,76 | **14,35** |
| **test v3 (3.520 câu, chạy một lần)** | | | 20,91 | **19,51** |

![Hình 6. WER của Zipformer qua mọi lần cải thiện, kể cả các bản không được chọn (C4i, C5a, C5b).](hinh_nop/22_zipformer_tien_trinh.png)

![Hình 7. WER theo giọng trên test v3 của C4 và C5c.](hinh_nop/21_C5c_test_v3.png)

**Đọc kết quả:**
- **Thêm dữ liệu đúng giọng thì giọng đó tốt lên:** Philippines (giọng mới, 237 phút train) giảm 4,0 điểm, Ấn Độ (thêm người nói) 2,9, Trung Đông
  (từ 0 lên 300 phút) 1,7.
- **Giọng không thêm dữ liệu thì đứng yên:** Anh, Ý, Mỹ Latin dao động 0,5–0,6 điểm, trong mức dao động. C4i (thêm 18 phút nhãn Whisper giọng Ấn) không
  cải thiện gì, cho thấy cần hàng giờ chứ không phải vài chục phút, và nhãn Whisper (chỉ giữ đoạn dễ) giá trị thấp hơn phụ đề người làm.
- **Không quên giọng chuẩn:** PhoST 14,35%, tốt hơn bản gốc 15,42%.
- **Rò rỉ người nói làm số đẹp hơn thật:** bài dev bị rò rỉ ở C4 giảm 5,46 điểm, bài sạch chỉ 3,56. Không kiểm thì giọng Việt bị báo tốt hơn thực tế
  khoảng 0,45 điểm. Đây là lý do có bước dò rò rỉ tự động ở mục 4.4.

### 8.5 Thử finetune Whisper bằng LoRA (không thành công)

Mục tiêu là dùng Whisper base.en nhỏ hơn cho bản chốt nhanh gấp đôi. Sau 6 lần thử, nhóm tìm ra nguyên nhân Whisper lặp chữ: mẩu lời thiếu nhãn ở mép
đoạn train, cộng với việc sửa phần sinh chữ (decoder). Cấu hình đúng (chỉ sửa encoder, mép đoạn sạch) chỉ ngang bản gốc. Chạy lại trên khoảng 20 giờ
dữ liệu thì lặp lại (WER 80%) vì train lâu làm decoder gốc mất khả năng dừng; loss dev vẫn giảm đều nên không báo được lỗi. Nhóm dừng hướng này; bản chốt
giữ Whisper small.en gốc.

| Test A (5 bài PhoST, chạy thời gian thực) | Ban đầu | Sau tối ưu |
|---|---|---|
| WER câu chốt / bản tạm | 5,14% / 19,22% | 4,68% / 17,66% |
| BLEU cả bài | 34,49 | **35,73** |
| Bản tạm hiện sau (p50) | 59 ms | 80 ms |
| Bản chốt hiện sau (p50 / p95) | 1,72 / 2,67 s | 2,22 / 6,00 s |

(Bảng test A đo trước khi có AGC và finetune Zipformer; phần cải thiện theo giọng được đo riêng ở mục 8.4.)

## 9. Đóng gói và chạy trên máy khác

| Vấn đề | Nguyên nhân | Cách khắc phục |
|---|---|---|
| App nặng (Python đầy đủ, torch, transformers) | thư viện chỉ cần lúc phát triển | Python nhúng, chỉ cài thư viện engine dùng; thay bộ tách từ của transformers (97 MB) bằng bản dùng sentencepiece, kiểm 0 chỗ lệch trên 2.826 câu; chỉ đóng gói model cấu hình mặc định dùng |
| Engine C treo vĩnh viễn khi nạp Whisper | nạp DLL numpy ở luồng phụ trong khi luồng chính chặn đọc stdin (lỗi Windows) | nạp trước thư viện có DLL ở luồng chính |
| Đặt app trong thư mục có dấu tiếng Việt thì cả 3 engine sập | thư viện C++ hiểu đường dẫn theo bảng mã ANSI; máy phát triển bật UTF-8 nên không thấy lỗi | đường dẫn model đổi sang dạng chỉ có ký tự ASCII (tên ngắn 8.3 hoặc junction) |
| Port 5050 bị chiếm, tắt app để lại tiến trình chạy ngầm | | tự chọn port trống; backend theo dõi tiến trình giao diện, tắt cả cây tiến trình |
| Thiếu model thì engine sập liên tục, khó hiểu | | kiểm tra file model khi khởi động, báo đúng tên file; ghi log ra file; nút khởi động lại từng engine |

Bản cuối: thư mục 1,27 GB (model 744 MB, Python 466 MB), nén zip 955 MB. Ba engine khởi động trong 0,5–4,2 s; model C5c trong bản đóng gói nhận dạng
đúng câu thử; 40/40 test của pipeline A qua.

## 10. Tổng hợp: vấn đề, cách khắc phục, đã cải thiện chưa

| # | Vấn đề | Cách khắc phục | Kết quả | Trạng thái |
|---|---|---|---|---|
| 1 | Không có dữ liệu đo theo giọng | tự xây bộ dữ liệu theo giọng, người nghe xác nhận, chia theo người nói | 13 giọng, dev v3 25 bài, test v3 28 bài | **Đã giải quyết** |
| 2 | Máy đoán giọng sai 26–56% | người nghe xác nhận mọi bài | nhãn giọng đúng | **Đã giải quyết** (tốn công người) |
| 3 | Lỗi nhãn (mã HTML, câu dài, phụ đề tự động sai, rò rỉ người nói) | sửa parser, ngắt câu, lọc đồng thuận, dò rò rỉ và kiểm tra toàn vẹn tự động | 0 lỗi, 0 rò rỉ trước khi train C5 | **Đã giải quyết** |
| 4 | OCR dính chữ, chữ nhỏ, chữ hoa (B) | đổi model, phóng ảnh tự động, chuẩn hoá chữ hoa | BLEU ảnh khó +2,44 | **Đã giải quyết** |
| 5 | Dịch video chưa tốt (C) | ngữ cảnh Whisper, token, E7 | COMET +4,29 | **Đã giải quyết** |
| 6 | Ngắt câu, mất từ đầu, bản tạm nhảy (A) | dấu câu, luồng liên tục, khoá phần ổn định | rút lại 14,5 → 0 ký tự/100 | **Đã giải quyết** |
| 7 | Âm lượng nhỏ làm Zipformer không ra chữ | AGC | Nhật 82,53 → 33,43% | **Đã giải quyết** |
| 8 | Giọng không chuẩn (A) | finetune Zipformer C3 → C4 → C5c | test v3 20,91 → 19,51%; giọng có dữ liệu giảm 1,7–4,0 | **Cải thiện một phần** |
| 9 | Bản tạm vẫn kém bản chốt nhiều | thử dạy dịch câu dở dang (E10) | không đạt ngưỡng | **Chưa** |
| 10 | Bản chốt trễ 6 s ở p95 trên máy yếu | chế độ base.en, thử LoRA | base.en nhanh gấp 3 nhưng BLEU −1,7; LoRA thất bại | **Một phần** (có lựa chọn cho máy yếu) |
| 11 | Giọng ít dữ liệu (Hàn, Anh, châu Phi, Pháp, Latin) | | chỉ 11–48 phút train, 1 người nói ở dev | **Chưa** |
| 12 | Giọng Mỹ trên test v3 WER 34% | | 1 người nói, chưa phân tích | **Chưa rõ nguyên nhân** |
| 13 | App không chạy ở thư mục có dấu | đường dẫn ASCII | chạy được | **Đã giải quyết** (chưa thử trên máy không bật UTF-8) |

**WER còn lại theo giọng (C5c, test v3):** Mỹ 33,86%, Pháp 29,57%, Ấn 26,45%, Trung 25,38%, Nhật 24,59%, Ý 20,69%, Trung Đông 15,87%, Philippines
14,47%, Anh 14,40%, Mỹ Latin 13,97%, Châu Phi 12,56%, Việt Nam 12,37%, Hàn 11,64%.

## 11. Những gì chưa cải thiện được và hướng tiếp theo

**Vì sao còn chưa tốt:**
- **Thiếu dữ liệu ở nhiều giọng:** giọng nào có hàng trăm phút train thì tốt lên rõ; giọng chỉ có 11–48 phút gần như đứng yên. Video có phụ đề tiếng
  Anh do người làm rất hiếm ngoài TED, nhất là giọng Việt, Ả Rập, Trung.
- **Tập đánh giá vẫn ít người nói ở một số giọng:** Hàn, Anh, Mỹ, Pháp, Latin, châu Phi mới có 1 người nói mỗi tập, nên WER của các giọng đó phản ánh một
  người hơn là cả giọng, và dao động tới ±1,5 điểm.
- **Nhãn Whisper chỉ giữ đoạn dễ:** bộ lọc đồng thuận làm nhãn chính xác nhưng bỏ đúng những đoạn khó mà model cần học.
- **Phụ đề tự động đã kiểm và podcast nhiều người nói:** không biết câu nào của ai; giọng người dẫn và khách cùng được tính là một giọng.

**Hướng cải thiện tiếp, xếp theo khả năng có lợi:**

| Hướng | Cách làm | Lý do kỳ vọng |
|---|---|---|
| Thêm dữ liệu giọng ít | mỗi giọng ít nhất vài giờ phụ đề người làm, nhiều người nói; ưu tiên Ấn, Trung, Hàn | quan hệ rõ giữa phút train và mức cải thiện (C4, C5c) |
| Thêm người nói vào dev/test | mỗi giọng ít nhất 3–4 người nói mỗi tập | giảm dao động, kết luận đáng tin hơn |
| Tách người nói trong podcast | diarization (sherpa-onnx) để gán câu cho đúng người, chỉ giữ câu của người đúng giọng | nhãn giọng chính xác hơn |
| Lọc nhãn Whisper theo độ tin cậy thay vì đồng thuận | giữ cả đoạn khó khi large-v3 tự tin | dữ liệu nhãn máy có giá trị hơn |
| Tăng cường dữ liệu | thêm nhiễu, tiếng vang, đổi tốc độ khi train Zipformer | model chịu được điều kiện thu âm khác nhau |
| Bản chốt nhanh hơn | distil-whisper hoặc Whisper INT8 chọn điểm dừng bằng WER giải mã thật (không theo loss) | loss dev không báo được lỗi lặp (mục 8.5) |
| Bản tạm tốt hơn | thử từng yếu tố: beam bản tạm, số từ cuối bỏ qua, ép tiền tố | bản tạm hiện là phần người xem thấy đầu tiên |
| Dịch nhất quán xưng hô | đo lại E9 trên IWSLT/PhoMT và câu dở dang trước khi thay E7 | E9 giảm đổi xưng hô 39,9 → 29,0 lần/100 cặp |
| Giảm RAM | chỉ bật engine khi mở tab tương ứng | app bật thường trực |

## 12. Ý nghĩa của đề tài

**Ý nghĩa thực tiễn.**
- Một ứng dụng dịch **chạy được ngay trên máy cá nhân, không cần mạng, không gửi dữ liệu ra ngoài**, dùng được cho ba nhu cầu thường gặp: xem video, đọc
  chữ trên màn hình/ảnh, và nghe nội dung đang phát (họp, livestream, game). Toàn bộ chạy bằng CPU, đóng gói thành một file zip.
- Tập trung vào **nhóm người nghe thật của người Việt**: người nói tiếng Anh giọng Việt, Nhật, Ấn, Trung Đông, Philippines. Các model mã nguồn mở thường được
  đánh giá trên giọng Mỹ, nên lỗi với các giọng này không hiện ra trong số liệu công bố. Đề tài đo được lỗi đó và giảm được nó ở các giọng có dữ liệu.

**Ý nghĩa về phương pháp.**
- **Dữ liệu đúng miền giúp nhiều hơn model lớn hơn:** model 68 MB finetune trên 30 giờ dữ liệu đúng giọng tốt lên rõ, trong khi Whisper medium hay NLLB lớn
  hơn nhiều lần chỉ chậm hơn mà không tốt hơn bao nhiêu.
- **Kiểm tra cả cách đo:** nhóm đã tìm và sửa 7 lỗi trong cách đo và nhiều lỗi dữ liệu (mã HTML, rò rỉ người nói, câu dài). Mỗi lỗi lộ ra vì một con
  số "trông không hợp lý"; nếu bỏ qua thì kết luận sẽ sai.
- **Máy và người chia việc đúng chỗ:** máy làm các bước lặp lại (tải, cắt câu, chấm phụ đề, dò rò rỉ), người làm các quyết định cần tai người (xác nhận
  giọng, kiểm phụ đề). Ước tính làm tay hoàn toàn mất 300–500 giờ công.
- **Kết quả âm tính cũng có giá trị:** LoRA cho Whisper, dịch câu dở dang, dịch kèm câu trước, model nhận diện giọng tự động đều không đạt và đều được ghi
  lại với lý do, để người làm sau không lặp lại.

**Giới hạn của ý nghĩa.** Đề tài chưa so với các dịch vụ dịch trên mạng; bộ dữ liệu theo giọng chỉ dùng nội bộ vì giấy phép TED (CC BY-NC-ND) và video
YouTube không cho phép phát tán lại; một số giọng còn quá ít người nói để kết luận chắc chắn.

## 13. Kết luận

Nhóm đã xây dựng hoàn chỉnh một ứng dụng dịch Anh → Việt chạy cục bộ với ba pipeline, đóng gói chạy ngay. Pipeline B và C cải thiện rõ trên tập test nhờ
tìm đúng khâu yếu (model OCR, chuẩn hoá chữ, lõi dịch). Pipeline A được sửa cả về kiến trúc (ngắt câu, VAD, ổn định bản tạm) lẫn dữ liệu (AGC, bộ dữ liệu
theo giọng, finetune Zipformer). Với giọng không chuẩn, bộ dữ liệu theo giọng được chia chặt chẽ theo người nói, kiểm chứng bằng người và kiểm tra tự
động, giúp bản cuối C5c giảm WER trên test v3 từ 20,91% xuống 19,51% mà không làm kém giọng Việt. Phần còn lại cần làm chủ yếu là **thêm dữ liệu và
người nói** cho các giọng còn ít, và làm bản chốt nhanh hơn trên máy yếu.

## Phụ lục A. Cấu hình cuối của ứng dụng

| Pipeline | Cấu hình |
|---|---|
| Chung | Marian E7 (CTranslate2 INT8, token `>>vie<<`); glossary chung + 38 chủ đề, cách áp "dịch thường trước"; chọn chủ đề bằng từ khoá + MiniLM |
| A | Silero VAD → AGC (RMS 0,07) → Zipformer C5c INT8 → đặt dấu câu → tách câu ≤ 24 từ → bản tạm Marian beam 1 (khoá phần ổn định) → bản chốt Whisper small.en beam 3 (đệm 0,4 s) + Marian beam 4; tuỳ chọn base.en cho máy yếu |
| B | PP-OCRv4 dò chữ + en_PP-OCRv5 đọc chữ, phóng ảnh khi chữ < 22 px, gom dòng, chuẩn hoá chữ hoa, Marian beam 4 |
| C | Whisper small.en có ngữ cảnh câu trước, câu ≤ 28 từ, chống lặp chữ, Marian beam 4, xuất .srt |

## Phụ lục B. Mã nguồn và tài liệu đi kèm

- Mã nguồn: github.com/yuanli84/Project_Machine_Learning_ADVANCED.
- Nhật ký 24 đợt thử nghiệm: `BAO_CAO_TONG_HOP.md`. Báo cáo nộp rút gọn: `bao_cao/BAO_CAO_NOP.md`.
- Script dữ liệu: `training/ted_accent/` (thu thập, gán nhãn, chia tập, kiểm tra). Train Zipformer: `training/zipformer_ft/`, chuỗi C5:
  `training/ted_accent/run_c5_pipeline.py`. Đóng gói: `packaging/build_app.py`.

## Tài liệu tham khảo

1. Tiedemann J., Thottingal S. *OPUS-MT: Building open translation services for the World.* EAMT 2020.
2. Radford A. et al. *Robust Speech Recognition via Large-Scale Weak Supervision* (Whisper). ICML 2023.
3. Yao Z. et al. *Zipformer: A faster and better encoder for automatic speech recognition.* ICLR 2024; k2/icefall, sherpa-onnx.
4. Hu E. et al. *LoRA: Low-Rank Adaptation of Large Language Models.* ICLR 2022.
5. Gandhi S. et al. *Distil-Whisper: Robust knowledge distillation via large-scale pseudo labelling.* 2023.
6. Arivazhagan N. et al. *Re-translation versus streaming for simultaneous translation.* IWSLT 2020.
7. Rei R. et al. *COMET: A Neural Framework for MT Evaluation.* EMNLP 2020.
8. Doan L. et al. *PhoMT: A high-quality and large-scale benchmark dataset for Vietnamese-English machine translation.* EMNLP 2021.
9. Nguyen L. et al. *A High-Quality and Large-Scale Dataset for English-Vietnamese Speech Translation* (PhoST). Interspeech 2022.
10. Cettolo M. et al. *Overview of the IWSLT 2015 Evaluation Campaign.* IWSLT 2015.
11. Du Y. et al. *PP-OCR: A Practical Ultra Lightweight OCR System.* 2020.
