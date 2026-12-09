# Báo cáo thực nghiệm: dịch Anh → Việt chạy local (Pipeline A, B, C)

File này ghi **mọi bước đã làm** để đưa hệ thống tới chất lượng tốt nhất: làm gì, vì sao, tham số, kết quả,
tốt lên hay tệ đi bao nhiêu, giữ hay bỏ. Cập nhật theo thứ tự thời gian, bước sau dựa vào kết quả bước trước.
Số liệu gốc (JSON, log) nằm ở các đường dẫn ghi cạnh từng mục.

## Tóm tắt (đọc phần này trước)

**Bài toán.** Dịch Anh → Việt chạy hoàn toàn trên máy cá nhân, ba đầu vào: giọng nói trực tiếp (A), chữ trong ảnh/màn hình (B),
video tải lên (C). Cả ba dùng chung một lõi dịch. **Yêu cầu sản phẩm:** app nhỏ, người dùng bật thường trực, nên mọi model phải nhẹ
và chạy tốt trên CPU → lõi dịch chỉ dùng **Marian opus-mt-en-vi (75 triệu tham số, 75 MB)** đã finetune (mục 8).

**Cách làm.** Đo hệ thống ban đầu trên dữ liệu thật (giọng TED trong PhoST cho A, C; ảnh phụ đề tự sinh cho B; IWSLT, PhoMT cho lõi
dịch), tìm khâu yếu nhất, đặt giả thuyết, làm thí nghiệm **chỉ đổi một yếu tố mỗi lần**, quyết định trên tập dev, cuối cùng chấm
tập test một lần. Mỗi thay đổi tệ đi cũng được ghi lại cùng lý do.

**Kết quả cuối trên tập test (trước → sau), chỉ dùng Marian:**

| | chỉ số | trước | sau | thay đổi | nhờ đâu |
|---|---|---|---|---|---|
| Lõi dịch, IWSLT tst2013 (văn nói) | BLEU / COMET | 36,79 / 86,18 | **37,49 / 86,60** | +0,70 / +0,42 | finetune (E7) |
| Lõi dịch, PhoMT test (văn viết) | BLEU / COMET | 33,68 / 83,69 | **36,22 / 84,18** | +2,54 / +0,49 | finetune (E7) |
| Lõi dịch, câu thiếu dấu câu (kiểu ASR) | BLEU (IWSLT dev nhiễu) | 11,48 | **29,33** | ×2,6 | train có nhiễu ASR (E6/E7) |
| Pipeline C (PhoST test, 28 bài) | BLEU / COMET | 27,22 / 77,80 | **30,80 / 82,09** | **+3,58 / +4,29** | token đích, ngữ cảnh Whisper, Marian E7 |
| Pipeline B, ảnh khó | BLEU / OCR WER | 29,82 / 13,15% | **32,26 / 10,72%** | +2,44 / −2,4 điểm | phóng ảnh tự động, Marian E7 |
| Pipeline B, ảnh thường | BLEU / COMET | 34,20 / 85,29 | **36,09 / 85,79** | +1,89 / +0,50 | Marian E7 |
| Pipeline A (PhoST test, 28 bài) | BLEU / WER | 31,87 / 5,42% | **32,55 / 5,15%** | +0,68 / −0,27 | Zipformer lớn, beam 3, Marian E7 (mức "chất lượng", 8.5) |

"Trước" của lõi dịch là Marian gốc **có** token đích (đúng cách app ban đầu dùng — mốc trung thực, 2.1b). So với Marian gốc
không token (mốc ngây thơ trong `training/results.csv`), E7 tăng +4,29 COMET IWSLT.

**Những điều học được (cũng là các phát hiện đáng trình bày):**
1. **Mốc so sánh phải đúng điều kiện triển khai.** Marian gốc thiếu token `>>vie<<` bị thấp hơn thực tế 3,5 BLEU; so với mốc sai,
   finetune trông như +4,3 COMET, so với mốc đúng chỉ +0,4 (2.1b, 2.4). Riêng việc thêm token cho Pipeline C đã cho +3,6 BLEU.
2. **Model nhỏ dùng đúng cách đủ tốt cho sản phẩm.** NLLB-600M (đã thử, mục 2.3) chỉ hơn Marian E7 0,18 COMET trên văn nói nhưng
   nặng gấp 8, chậm gấp 4–8 lần và không chạy realtime được → bỏ, chỉ dùng Marian (mục 8).
3. **BLEU và COMET có thể mâu thuẫn**; phân tích lỗi giải thích vì sao (Marian hay "dịch" cả tên riêng lạ, 7.2).
4. **Cải tiến đúng ở một khâu chưa chắc đúng ở cả hệ thống.** Tự giữ tên riêng giảm 58% lỗi tên trên văn bản IWSLT nhưng làm giảm
   BLEU trên giọng thật của A → đã tắt (7.3, 7.5).
5. **Dev thường lạc quan hơn test.** Nhiều cải tiến thấy trên dev (cấu hình A: +0,5 BLEU; train gấp đôi E8: +0,17 COMET) không lặp
   lại trên test (6.3, 7.4). Vì vậy test chỉ chạy một lần, ở cuối.
6. **Kiểm tra chính cách đo.** Đã tìm và sửa 5 lỗi đo: chế độ nhanh của A bỏ qua Whisper (5.2); thí nghiệm A ghi "20M" nhưng chạy
   bản lớn (5.4); ảnh nền B lẫn phụ đề thật (4.3); tham số OCR không có tác dụng (4.4); điểm dev trong lúc train bị xáo thứ tự ở mọi
   lần train (7.3b). Mỗi lỗi đều được tìm ra vì một con số "trông không hợp lý".
7. **Đánh đổi chất lượng và tài nguyên được đo, không đoán.** A có hai mức cấu hình (chất lượng / nhẹ), số đo ở 8.5.

**Đã thử và bỏ (kèm lý do):** làm sạch dữ liệu theo tỉ lệ độ dài (E3: bỏ nhầm câu dịch thoáng), lr 1e-4 (E5: quên kiến thức gốc),
**NLLB-600M** (N1, N2: tốt hơn một chút nhưng quá nặng cho app thường trực), Whisper medium (C2: không hơn, chậm 2–3 lần), câu 20
hoặc 40 từ (C3, C4), unclip 2,0 cho OCR (B5: hại trên ảnh khó), train gấp đôi (E8: không hơn trên văn nói), ngữ cảnh câu trước
(E9: không đo được lợi), tự giữ tên riêng (7.5: hại trên giọng thật).

**Hướng phát triển tiếp (có căn cứ từ kết quả):** Marian đã gần bão hoà khi train lâu hơn (E8), nên bước tiếp theo nên là **thêm dữ
liệu đúng miền** (văn bản train của PhoST, phụ đề phim) thay vì train lâu hơn; một **bộ đo nhất quán đại từ/xưng hô** để đánh giá lại
ngữ cảnh (E9); đo B trên ảnh thật (ICDAR 2015, video có phụ đề cứng thật); và thử các model nhỏ chuyên Anh–Việt khác (ví dụ
VietAI envit5-translation) trong cùng giới hạn dung lượng.

## 0. Quy tắc thực nghiệm

1. **Chỉnh trên dev, báo cáo trên test.** Mọi quyết định (giữ/bỏ một thay đổi, chọn tham số) chỉ dựa vào tập dev. Tập test
   chạy một lần cho baseline và một lần cho cấu hình cuối, để số báo cáo không bị "học" theo test.
2. **Mỗi lần chỉ đổi một yếu tố** so với cấu hình tốt nhất hiện tại, để biết chính xác thay đổi nào gây ra kết quả.
3. **Chỉ số chính cho dịch là COMET** (Unbabel/wmt22-comet-da), vì nó sát với đánh giá của người hơn BLEU. BLEU và
   chrF++ (sacrebleu) ghi kèm để so với các bài báo.
4. Ngưỡng giữ một thay đổi được ghi trước khi chạy (ví dụ: "IWSLT dev COMET tăng và PhoMT dev không giảm quá 0,5").

**Máy:** Windows 11, CPU (chạy app), GPU RTX 4060 8 GB (chỉ dùng để train). App chạy hoàn toàn trên CPU, model INT8 (CTranslate2/onnxruntime).

## 1. Dữ liệu

| Bộ | Vai trò | Kích thước | Ghi chú |
|---|---|---|---|
| IWSLT'15 En–Vi train | train lõi dịch (văn nói TED) | 133.317 cặp | `dataset/iwslt15-en-vi/clean/` |
| PhoMT `detokenization/train` | train lõi dịch (văn viết) | lấy ngẫu nhiên 500.000 / 2.977.999 cặp (seed 42) | train đủ 3 triệu cặp quá lâu với giới hạn thời gian |
| IWSLT tst2012 | **dev chính** của lõi dịch | 1.553 cặp | |
| PhoMT dev | dev phụ (văn viết) | lấy 1.500 / 18.719 cặp | |
| IWSLT tst2013, PhoMT test | **test** lõi dịch | 1.268 / 19.151 cặp | chấm một lần |
| PhoST test (VinAI) | test giọng người thật cho A, C | 28 bài TED, cắt ≤ 3 phút mỗi bài: 81,7 phút, 663 câu | `pipeline_a/samples/phost/test/` |
| PhoST dev | dev cho A, C | 31 bài, cùng cách cắt | `pipeline_a/samples/phost/dev/` |
| Phụ đề cứng tự sinh | dev/test cho B | 100 / 200 ảnh | xem mục 4 |
| FLEURS en_us test | test phụ ngoài TED | 290 MB âm thanh | đã tải, dùng ở mục cuối nếu còn thời gian |

**Cắt clip PhoST** (`pipeline_a/tools/fetch_phost.py`): PhoST chỉ chép lời những câu đã gióng được; trung bình 89% thời
lượng bài có nhãn, có bài chỉ 66% (vỗ tay, đoạn phim chèn, câu bị loại). Nếu cắt nguyên 3 phút liên tục, lời nói không có
nhãn sẽ bị tính là lỗi chèn và làm WER/BLEU sai. **Cách làm:** ghép các câu có nhãn; khoảng hở ≤ 1,5 s (trung vị 0,65 s,
là chỗ ngừng tự nhiên) giữ nguyên âm thanh gốc, khoảng hở dài hơn thay bằng 0,8 s im lặng.

**Phân tích dữ liệu lõi dịch** (`training/reports/step0.md`): 16,5% câu IWSLT dev và 17,1% câu IWSLT test **trùng** với
câu train (TED lặp lại giữa các bộ). Nếu không xoá, điểm dev/test bị thổi phồng vì model đã thấy đáp án. Có 4.353 cặp train
trùng với dev/test.

## 2. Lõi dịch dùng chung (Marian opus-mt-en-vi, finetune)

**Vì sao làm trước:** cả ba pipeline dịch bằng cùng một model, và số đo ở mục 3–5 đều cho thấy khâu dịch là khâu yếu nhất
(OCR của B chỉ làm mất 1,3 BLEU; nhận dạng của C gần như không làm mất BLEU nào). Cải thiện model dịch một lần thì cả A, B, C
cùng tốt lên.

**Thiết lập cố định cho mọi lần train** (`training/README.md`, `training/scripts/train.py`): Hugging Face `Seq2SeqTrainer`,
khởi tạo từ `Helsinki-NLP/opus-mt-en-vi`, lr 5e-5, warmup 500 bước, batch 32, fp16, tối đa 128 token, **10.000 bước**
(rút từ 20.000 cho vừa thời gian, khoảng 23 phút/lần trên RTX 4060), chấm dev mỗi 2.000 bước, giữ checkpoint có chrF++
IWSLT dev cao nhất, seed 42. Giải mã khi chấm: beam 4 (giống app).

### 2.1 Kết quả trên dev (cập nhật sau mỗi lần train)

| ID | Thay đổi so với lần trước | Vì sao thử | IWSLT dev BLEU / chrF++ / COMET | PhoMT dev BLEU / chrF++ / COMET | Quyết định |
|---|---|---|---|---|---|
| E0 | Marian gốc, không train | mốc so sánh | 28,31 / 47,06 / 79,66 | 27,14 / 44,58 / 77,54 | mốc |
| E1 | train IWSLT + PhoMT 500k, không lọc | xem finetune có lợi không | **31,42 / 50,38 / 83,92** | **37,71 / 54,47 / 83,86** | +4,26 COMET IWSLT, +6,32 COMET PhoMT |
| E2 | bỏ 4.353 cặp train trùng dev/test | bắt buộc để số dev/test trung thực | 31,19 / 50,43 / 83,82 | 37,73 / 54,54 / 83,90 | **giữ** (bắt buộc); -0,10 COMET IWSLT là phần "điểm ảo" do rò rỉ |
| E3 | làm sạch: bỏ 7.676 cặp (lặp, EN = VI, > 128 token, tỉ lệ độ dài bất thường) | cặp lỗi dạy model dịch sai | 30,94 / 50,15 / 83,71 | 37,41 / 53,90 / 83,53 | **bỏ**: COMET -0,11 (IWSLT), -0,37 (PhoMT); BLEU -0,25 / -0,32 |
| E4a | dữ liệu e2, lặp IWSLT 3 lần (tỉ lệ văn nói ~44% thay vì ~21%) | app dịch văn nói (TED, video, hội thoại) | 31,28 / 50,72 / **83,99** | 37,31 / 54,13 / 83,69 | **giữ**: IWSLT +0,17 COMET, +0,29 chrF++; PhoMT -0,21 (trong ngưỡng 0,5) |
| E4c | từ E4a, train tiếp 4.000 bước chỉ trên IWSLT, lr 1e-5 | hai giai đoạn: học chung trước, chuyên văn nói sau | 31,37 / 50,83 / **84,08** | 36,73 / 54,02 / 83,61 | **giữ**: IWSLT +0,09 COMET; PhoMT -0,08 COMET, -0,58 BLEU (văn viết kém đi một chút, đúng dự đoán) |
| E6 | như E4a, thêm nhiễu kiểu ASR (viết thường, bỏ dấu câu) cho 30% câu EN | app nhận chữ từ Whisper/Zipformer, thường thiếu dấu câu và chữ hoa | 31,46 / 50,60 / 83,92 | 37,21 / 54,10 / 83,55 | **giữ, CHỐT**: dev nhiễu BLEU 25,80 → **29,33**, chrF++ 46,49 → 48,80; dev sạch chỉ -0,07 COMET |
| E5 | như E4a (một giai đoạn) nhưng lr 1e-4 | xem lr 5e-5 có quá nhỏ với 10.000 bước không | 31,15 / 50,46 / 83,69 | 37,48 / 54,24 / 83,67 | **bỏ**: IWSLT -0,30 COMET so với E4a; lr lớn làm model rời xa Marian gốc nhanh hơn, quên bớt kiến thức đã có |

**E1 so với E0:** finetune tăng mạnh trên cả hai bộ: IWSLT dev +3,11 BLEU, +4,26 COMET; PhoMT dev +10,57 BLEU,
+6,32 COMET. PhoMT tăng nhiều hơn vì model gốc chưa từng thấy văn phong PhoMT (phụ đề phim, Wikipedia).
Phần dev **trùng** với train tăng COMET 82,35 → 85,89, phần **không trùng** tăng 79,13 → 83,53; chênh lệch giữa hai phần
cho thấy có rò rỉ nhẹ, vì vậy E2 phải bỏ câu trùng. (Số chi tiết: `training/results.csv`.)

**E2 so với E1 (kiểm chứng rò rỉ):** bỏ câu trùng làm phần dev **trùng** giảm BLEU 33,49 → 32,75 (-0,74), còn phần **không
trùng** gần như giữ nguyên (31,05 → 30,91, -0,14). Phần trùng giảm mạnh hơn hẳn → E1 đã "thuộc" một phần câu dev. Tổng IWSLT dev
chỉ giảm 0,10 COMET, PhoMT dev tăng 0,04. Từ E2 trở đi mọi số đều sạch rò rỉ.

**E3 so với E2 (làm sạch có hại):** đúng như lo ngại ghi trước khi chạy, bộ lọc "tỉ lệ độ dài VI/EN bất thường" (6.143 cặp,
80% số cặp bị bỏ) loại cả những câu dịch thoáng nhưng đúng, vốn rất hay gặp trong văn nói TED ("Let's find out." →
"Chúng ta hãy cùng nhau khám phá"). Mất những cặp này làm model kém linh hoạt hơn: COMET giảm trên cả hai dev, PhoMT giảm
nhiều hơn (-0,37). Dữ liệu chỉ bỏ câu trùng (e2) được dùng tiếp.

**E6 và độ bền với đầu vào lỗi** (IWSLT dev, câu nguồn bị viết thường và bỏ dấu câu như đầu ra ASR):

| model | BLEU dev nhiễu | chrF++ dev nhiễu | COMET dev sạch |
|---|---|---|---|
| E0 Marian gốc | 11,48 | 33,84 | 79,66 |
| E4a | 25,80 | 46,49 | 83,99 |
| **E6** | **29,33** | **48,80** | 83,92 |

Marian gốc gần như hỏng với câu không dấu câu (BLEU 11,5, thấp hơn một nửa so với câu sạch). Finetune bình thường đã sửa phần
lớn (25,8); thêm nhiễu khi train sửa thêm 3,5 BLEU. **Quy tắc chọn của run_all:** E6 được chọn vì dev nhiễu tăng và dev sạch
giảm ≤ 0,3 COMET (ngưỡng đặt trước). E4c có COMET dev sạch cao hơn một chút (84,08) nhưng là model hai giai đoạn train trên dữ
liệu không nhiễu; E6 được ưu tiên vì app luôn dịch chữ do ASR/OCR tạo ra.

### 2.1a Kết quả trên test (chấm một lần, sau khi đã chọn E6 trên dev)

| model | IWSLT tst2013 BLEU / chrF++ / COMET | PhoMT test BLEU / chrF++ / COMET |
|---|---|---|
| E0 Marian gốc (không token) | 32,69 / 50,80 / 82,31 | 26,99 / 45,02 / 77,50 |
| E1 (chưa bỏ câu trùng) | 36,91 / 54,67 / 86,35 | 36,46 / 53,88 / 84,12 |
| E2 (bỏ câu trùng) | 36,50 / 54,50 / 86,20 | 36,37 / 54,08 / 83,96 |
| **E6 (chốt)** | **37,13 / 55,21 / 86,55** | 36,00 / 53,77 / 83,96 |

E6 so với E0: IWSLT **+4,44 BLEU, +4,24 COMET**; PhoMT **+9,01 BLEU, +6,46 COMET**. (COMET PhoMT test chấm trên tập con cố định
2.000 câu, seed 42.) Thứ tự E1 > E2 trên test giống trên dev: E1 được lợi nhờ thuộc câu trùng, nên E2 mới là số trung thực.
Mốc E0 ở đây chưa có token `>>vie<<` (xem 2.1b); mốc có token (E0v) được chấm ở `run_extra.py`.

### 2.1b Phát hiện: token đích `>>vie<<` (đo ở đúng dạng app dùng: CTranslate2 INT8, CPU, beam 4)

`training/scripts/ct2_check.py` chấm Marian gốc bản INT8 của app:

| | IWSLT dev BLEU / chrF++ | PhoMT dev BLEU / chrF++ |
|---|---|---|
| Marian gốc, không token (như E0 và Pipeline C) | 28,40 / 46,93 | 26,91 / 44,39 |
| Marian gốc + `>>vie<<` (như Pipeline A, B) | **31,88 / 50,42** | **33,41 / 51,05** |

Token đích tăng 3,5 BLEU (IWSLT) và 6,5 BLEU (PhoMT) mà không cần train. Hệ quả:
1. **Mốc E0 ở bảng 2.1 thấp hơn thực tế** đối với app A/B. Model finetune tốt nhất tới giờ (E4c, 31,37 BLEU IWSLT, không token)
   **chưa hơn** Marian gốc có token (31,88) trên IWSLT; trên PhoMT finetune vẫn hơn rõ (36,7 so với 33,4).
2. **Pipeline C chưa dùng token** → thử ngay (C6, mục 3.2).
3. Các model finetune được train **không có** token, trong khi app A/B dịch **có** token. Cần (a) chấm lại model finetune có
   token, (b) **E7**: train lại cấu hình tốt nhất với token trong câu nguồn (train giống hệt lúc dùng). Script
   `run_extra.py` chạy tự động sau NLLB: chấm E0v (gốc + token, có COMET), `<tốt nhất>v` (finetune + token), train E7,
   rồi chọn biến thể có COMET IWSLT dev cao nhất.

**Model finetune với token** (E6 convert INT8, `ct2_check.py`):

| | IWSLT dev BLEU / chrF++ | PhoMT dev BLEU / chrF++ |
|---|---|---|
| Marian gốc + token (app A/B hiện tại) | **31,88** / 50,42 | 33,41 / 51,05 |
| E6, không token | 31,61 / 50,60 | **37,28 / 54,02** |
| E6 + token | 30,27 / 49,72 | 34,89 / 52,64 |

Với model đã finetune (chưa từng thấy token khi train), thêm token **làm hại** (−1,3 BLEU IWSLT, −2,4 PhoMT) → khi triển khai
model finetune phải tắt token trong A/B (`target_token = ""`). Trên văn nói, E6 không token xấp xỉ Marian gốc có token (BLEU −0,27,
chrF++ +0,18); trên văn viết E6 hơn rõ (+3,87 BLEU). E7 (train có token) được kỳ vọng gộp được cả hai lợi thế.

### 2.4 Mốc trung thực có token và E7 (`run_extra.py`, chấm bằng `evaluate.py` có COMET)

| model | IWSLT dev BLEU / chrF++ / COMET | PhoMT dev BLEU / chrF++ / COMET |
|---|---|---|
| E0 Marian gốc, không token | 28,31 / 47,06 / 79,66 | 27,14 / 44,58 / 77,54 |
| **E0v Marian gốc + token** | 31,93 / 50,62 / **83,98** | 33,63 / 51,18 / 83,17 |
| E6 finetune, không token | 31,46 / 50,60 / 83,92 | 37,21 / 54,10 / 83,55 |
| E6v finetune + token | 30,22 / 49,84 / 82,34 | 34,58 / 52,83 / 80,78 |
| N1 NLLB finetune | 29,78 / 49,39 / **84,41** | 39,16 / 56,00 / **84,45** |

**Phát hiện quan trọng:** so với mốc trung thực (Marian gốc **có** token, đúng như app A/B đã dùng), finetune Marian **không cải
thiện** văn nói: E6 kém E0v 0,06 COMET trên IWSLT dev; chỉ văn viết (PhoMT) tăng +0,38 COMET, +3,58 BLEU. Phần lớn "cải thiện"
E0 → E6 ở bảng 2.1 (+4,3 COMET) thực chất chỉ là việc model gốc thiếu token đích. Thêm token cho model đã finetune thì hại nặng
(−1,58 COMET IWSLT, −2,77 PhoMT). NLLB N1 vẫn là model duy nhất vượt E0v rõ ràng trên cả hai bộ (+0,43 IWSLT, +1,28 PhoMT).

| E7 = E6 nhưng train và dùng với token | 31,48 / 50,76 / **84,05** | 37,35 / 54,42 / 83,67 |

**E7** (train lại đúng cấu hình E6, thêm `>>vie<<` vào câu nguồn khi train): gộp được hai lợi thế: COMET IWSLT dev cao nhất trong
các Marian (+0,07 so với E0v, +0,13 so với E6), PhoMT giữ mức của E6. → **chọn E7 làm Marian triển khai**, dùng kèm token.

**So sánh cuối trên test (chấm một lần):**

| model | IWSLT tst2013 BLEU / chrF++ / COMET | PhoMT test BLEU / chrF++ / COMET |
|---|---|---|
| E0 Marian gốc, không token (mốc "ngây thơ") | 32,69 / 50,80 / 82,31 | 26,99 / 45,02 / 77,50 |
| **E0v Marian gốc + token (mốc trung thực = app ban đầu)** | 36,79 / 54,58 / 86,18 | 33,68 / 51,71 / 83,69 |
| **E7 Marian finetune + token** | **37,49 / 55,46** / 86,60 | 36,22 / 54,04 / 84,18 |
| **N1 NLLB-600M finetune** | 35,17 / 53,84 / **86,78** | **37,93 / 55,44 / 85,13** |

- **Lợi ích thật của finetune Marian** (E7 so với E0v): IWSLT +0,70 BLEU, +0,88 chrF++, +0,42 COMET; PhoMT +2,54 BLEU, +2,33 chrF++,
  +0,49 COMET. Nhỏ hơn nhiều so với con số so với mốc không token (+4,3 COMET), vì phần lớn khoảng cách đó là do thiếu token.
- **NLLB finetune** có COMET cao nhất trên cả hai bộ (+0,60 / +1,44 so với E0v) nhưng chậm hơn ~6 lần trên CPU.
- **Triển khai** (theo quy tắc đặt trước ở 2.1b): A dùng E7 (realtime); B và C dùng N1 (COMET cao nhất; B được đo cả với E7 ở mục 6.1
  để so tốc độ). **[Đã thay đổi ở mục 8: app chỉ dùng Marian E7 cho cả ba pipeline vì yêu cầu app nhẹ, bật thường trực.]**

Bài học: phải chấm model ở **đúng điều kiện triển khai** (định dạng INT8, cách tiền xử lý câu như app); chấm ở điều kiện khác
có thể dẫn tới kết luận sai về việc finetune có lợi hay không.

**Quy tắc chọn model dịch cho từng pipeline (đặt trước khi có kết quả):** C (offline) lấy model COMET dev cao nhất bất kể tốc
độ; A (realtime, bản tạm dịch liên tục) chỉ dùng Marian vì NLLB quá chậm trên CPU (xem A5); B lấy model tốt nhất nếu OCR + dịch
một ảnh vẫn dưới ~2 s.

### 2.3 Finetune NLLB-200-distilled-600M (N1)

**Vì sao:** NLLB gốc hơn Marian gốc (không token) ~2,7 BLEU trên PhoST dev (C5). Cần biết sau finetune model nào tốt hơn.

**Trở ngại và cách xử lý:**
1. **Bộ nhớ:** 600M tham số với AdamW cần ≈ 9,6 GB (trọng số + gradient + 2 trạng thái) > 8 GB VRAM → dùng Adafactor.
2. **Lỗi khi train:** `You cannot specify both decoder_input_ids and decoder_inputs_embeds`. Tìm nguyên nhân bằng cách chạy một
   batch riêng: khi bật label smoothing, Trainer tách `labels` trước khi gọi model; Marian có sẵn `decoder_input_ids` do collator
   tạo từ labels, NLLB (M2M100) thì không → decoder thiếu đầu vào. Sửa: collator tự dịch labels sang phải cho NLLB.
3. **Tốc độ** (đo thử 30–40 bước): batch 16 + gradient checkpointing 0,145 bước/s (VRAM đầy, tràn sang RAM); batch 8 × cộng dồn
   4: 0,227; thêm đóng băng embedding dùng chung (256k từ × 1024 ≈ 262M tham số, phần lớn là từ của ngôn ngữ khác) và bỏ
   gradient checkpointing: 0,278 bước/s → 10.000 bước mất ~10 giờ (Marian: 23 phút). NLLB chậm hơn ~25 lần vì lớn hơn 8 lần
   và bộ từ vựng lớn hơn 5 lần.

4. **Hết VRAM khi chấm dev trong lúc train** (bước 500): chấm dùng batch 64 và tính loss trên 256k từ (~7,8 GB) → thêm tuỳ chọn
   batch chấm riêng (8 cho NLLB). Mất ~22 phút train.
5. **Số chấm dev trong Trainer sai với NLLB:** ở bước 500 Trainer báo IWSLT dev BLEU 0,59. Nạp checkpoint đó ra dịch thử thì câu
   dịch hoàn toàn đúng ("Hôm nay tôi muốn nói với các bạn về việc học máy."), kể cả khi sinh ở bf16 và khi đi qua đúng hàm giải
   mã của `compute_metrics`. Vậy lỗi nằm trong vòng chấm của Trainer với M2M100, không phải ở model. Vì Trainer dùng số này để
   **chọn checkpoint tốt nhất**, để nguyên sẽ có nguy cơ giữ nhầm checkpoint. **Cách xử lý:** với NLLB tắt chấm trong lúc train
   (`--no-dev-eval`), giữ checkpoint cuối, chấm bằng `evaluate.py` (cùng công cụ đã chấm mọi model Marian). Phải train lại từ đầu
   (mất ~30 phút).

**Quyết định:** train N1 với **2.000 bước** (64.000 cặp, ~2 giờ, ít hơn Marian 5 lần), batch hiệu dụng 32, lr 5e-5, dữ liệu
giống E6, chấm dev mỗi 500 bước để xem đường cong đã bão hoà chưa. So sánh với Marian vì vậy **thiên vị cho Marian** (nhiều bước
hơn); nếu NLLB vẫn thắng thì kết luận càng chắc.

**Kết quả N1 trên dev** (chấm bằng `evaluate.py`, beam 4):

| model | IWSLT dev BLEU / chrF++ / COMET | PhoMT dev BLEU / chrF++ / COMET |
|---|---|---|
| Marian E6 (chốt Marian, không token) | 31,46 / 50,60 / 83,92 | 37,21 / 54,10 / 83,55 |
| N0 NLLB gốc | 28,91 / 48,33 / 83,66 | 38,68 / 55,03 / 84,07 |
| **N1 NLLB finetune 2.000 bước** | 29,78 / 49,39 / **84,41** | **39,16 / 56,00 / 84,45** |

- N1 so với N0: +0,75 COMET IWSLT, +0,38 COMET PhoMT dù chỉ 2.000 bước.
- N1 có **COMET cao nhất trong mọi model** trên cả hai dev, nhưng BLEU IWSLT thấp hơn Marian E6 1,7 điểm. Nghĩa là NLLB dịch đúng
  ý hơn nhưng chọn từ khác bản dịch mẫu của TED (BLEU chỉ đếm từ trùng). Theo quy tắc ở mục 0, COMET là chỉ số chính.
- So sánh với Marian **có token** (cách app dùng) ở mục 2.4 (run_extra).

**N1 trên test** (chấm một lần):

| model | IWSLT test BLEU / chrF++ / COMET | PhoMT test BLEU / chrF++ / COMET |
|---|---|---|
| E0 Marian gốc (không token) | 32,69 / 50,80 / 82,31 | 26,99 / 45,02 / 77,50 |
| E6 Marian finetune | **37,13 / 55,21** / 86,55 | 36,00 / 53,77 / 83,96 |
| N0 NLLB gốc | 34,20 / 52,82 / 86,25 | 37,09 / 54,62 / 84,59 |
| **N1 NLLB finetune** | 35,17 / 53,84 / **86,78** | **37,93 / 55,44 / 85,13** |

Thứ tự trên test giống dev: N1 có COMET cao nhất trên cả hai bộ (+0,23 IWSLT, +1,17 PhoMT so với E6); Marian E6 có BLEU/chrF++
cao nhất trên IWSLT (văn nói TED, vì train trên chính phong cách dịch của IWSLT).

**Tốc độ ở dạng app dùng** (CTranslate2 INT8, CPU, beam 4, `ct2_check.py`): N1 0,25 s/câu, Marian 0,04 s/câu (chậm hơn ~6 lần).
N1 INT8 cho kết quả khớp bản PyTorch (IWSLT dev BLEU 29,89 so với 29,78).

### 2.2 Các bước tiếp theo đã lên kế hoạch (chạy tự động bằng `training/scripts/run_all.py`)

| ID | Thay đổi | Lý do | Điều kiện giữ |
|---|---|---|---|
| E3 | làm sạch: bỏ cặp lặp, EN = VI, > 128 token, tỉ lệ độ dài VI/EN ngoài [0,59; 1,79] | cặp lỗi dạy model dịch sai | COMET IWSLT dev không giảm |
| E4a | lặp IWSLT 3 lần trong dữ liệu | app dịch văn nói, IWSLT là văn nói | COMET IWSLT tăng, PhoMT giảm ≤ 0,5 |
| E4c | train tiếp chỉ trên IWSLT, lr 1e-5, 4.000 bước | hai giai đoạn: chung trước, chuyên văn nói sau | như trên |
| E5 | lr 1e-4 | xem lr 5e-5 có quá nhỏ không | COMET IWSLT tăng |
| E6 | thêm nhiễu kiểu ASR (viết thường, bỏ dấu câu) cho 30% câu EN | app nhận chữ từ Whisper/Zipformer, thường thiếu dấu câu | chrF++ trên dev nhiễu tăng, dev sạch giảm ≤ 0,3 COMET |

Lưu ý trước khi chạy E3: một số cặp bị lọc vì "tỉ lệ độ dài bất thường" thực ra là dịch thoáng nhưng đúng
("Let's find out." → "Chúng ta hãy cùng nhau khám phá"), nên E3 có thể không giúp; kết quả dev sẽ quyết định.

## 3. Pipeline C: dịch video tải lên

Engine: faster-whisper (thời gian từng từ) → gom từ thành câu → Marian (CTranslate2 INT8, beam 4) → thuật ngữ.

### 3.1 Baseline trên PhoST test (trước finetune)

`backend/pipeline_c/tools/eval_phost.py`: âm thanh mỗi bài đưa vào như một video; câu máy tạo được gán vào câu mẫu trùng
thời gian nhiều nhất rồi chấm. Kèm BLEU cấp bài (không phụ thuộc cách tách câu) và "trần" (dịch thẳng câu chép lời mẫu).

| chỉ số | Whisper small.en + Marian gốc |
|---|---|
| WER (%) | 4,44 |
| BLEU / chrF++ (gióng theo câu) | 27,22 / 46,28 |
| BLEU cấp bài | 30,87 |
| trần (dịch từ chép lời mẫu) BLEU / chrF++ | 30,79 / 49,29 |
| lệch đầu câu / cuối câu p50 (ms) | 80 / 170 |
| RTF | 0,179 |

**Nhận xét:** BLEU cấp bài bằng trần, tức là lỗi nhận dạng (WER 4,4%) gần như không làm mất điểm dịch. Muốn C tốt hơn phải
cải thiện model dịch (mục 2). WER cao nhất ở bài 39095 (31%) và 266 (16%); 26 bài còn lại dưới 9%.

**Số tham khảo (chạy trên test trước khi đặt quy tắc ở mục 0, không dùng để ra quyết định):** đổi Marian gốc sang
NLLB-600M gốc (cùng Whisper small.en) → BLEU gióng câu 27,22 → **30,77**, chrF++ 46,28 → **50,32**, BLEU cấp bài
30,87 → **34,08**; RTF 0,179 → 0,249. NLLB chưa finetune đã hơn Marian gốc khoảng 3,2 BLEU. Hệ quả cho kế hoạch: sau
chuỗi finetune Marian, cần finetune cả NLLB trên cùng dữ liệu rồi so trên dev (mục 2.3).

### 3.2 Thí nghiệm trên PhoST dev (15 bài, 447 câu mẫu)

| ID | thay đổi so với C0 | vì sao thử | WER % | BLEU / chrF++ (gióng câu) | BLEU cấp bài | lệch đầu câu p90 (ms) | quyết định |
|---|---|---|---|---|---|---|---|
| C0 | small.en + Marian gốc, mỗi đoạn Whisper độc lập | mốc | 3,63 | 23,81 / 42,75 | 27,73 | 938 | |
| C1 | Whisper dùng câu trước làm ngữ cảnh (`condition_on_previous_text`) | tên riêng, văn phong nhất quán giữa các đoạn | **3,50** | **24,06 / 42,87** | 27,54 | **645** | **giữ**: tốt hơn nhẹ ở WER, BLEU câu và mốc thời gian; xử lý chậm hơn ~35% (chấp nhận được cho dịch offline) |
| C2 | Whisper medium.en | model lớn hơn thường nhận dạng tốt hơn | 3,46* | 23,64* / 42,62* | | | **bỏ**: không hơn small.en (*so trên 14 bài chung, C0 = 3,51 / 23,68), chậm hơn 2–3 lần |

| C3 | câu tối đa 20 từ (thay vì 28) | phụ đề ngắn dễ đọc hơn | 3,63 | 23,25 / 42,57 | 26,95 | 804 | **bỏ**: −0,56 BLEU câu, −0,78 BLEU bài; câu bị cắt vụn nên model dịch mất ngữ cảnh |
| C4 | câu tối đa 40 từ | thêm ngữ cảnh cho model dịch | 3,63 | 23,73 / 42,53 | 28,07 | 884 | **bỏ**: BLEU câu −0,08, BLEU bài +0,34 (không rõ ràng); câu 40 từ quá dài để đọc trên màn hình; 9,6% câu mẫu không có câu máy (gộp nhiều câu) |

| C5 | dịch bằng NLLB-600M gốc (thay Marian gốc) | trên test (số tham khảo) NLLB hơn ~3 BLEU | 3,63 | **26,47 / 46,21** | **30,37** | | **NLLB gốc tốt hơn Marian gốc rõ rệt**: +2,66 BLEU câu, +3,46 chrF++, +2,64 BLEU bài; trần +3,01 (27,14 → 30,15). Chọn model dịch cuối cùng ở mục 2 (so cả hai sau finetune) |

| C6 | C1 + token `>>vie<<` cho Marian (mục 2.1b) | token tăng 3,5 BLEU khi chấm riêng lõi dịch | 3,50 | **27,66 / 47,14** | **31,09** | | **giữ**: so với C1 +3,60 BLEU câu, +4,27 chrF++, +3,55 BLEU bài; trần 27,14 → 31,87. Hơn cả NLLB gốc (C5: 26,47) mà không chậm hơn |

**Độ lặp lại:** chạy lại đúng cấu hình C6 lần thứ hai (C7) cho kết quả giống hệt đến chữ số thứ hai (Whisper temperature 0,
beam search, không lấy mẫu ngẫu nhiên). Vì vậy chênh lệch giữa các thí nghiệm C, dù nhỏ (như C1 so với C0: +0,25 BLEU), là do
thay đổi tạo ra chứ không phải dao động ngẫu nhiên. (Pipeline A thì khác: luồng và thời điểm xử lý ảnh hưởng tới việc tách câu,
nên chênh lệch dưới ~0,2 BLEU / 0,1 WER ở A coi là không phân biệt được.)

(*) C2 lỗi tải model ở bài đầu tiên (mất mạng giữa chừng), nên so trên 14 bài còn lại; C0 tính lại trên đúng 14 bài đó.
Nhận xét: WER của C đã rất thấp (3,5%), lỗi nhận dạng gần như không ảnh hưởng tới dịch (BLEU cấp bài ≈ trần), nên đổi model
nhận dạng lớn hơn không giúp gì. Phần cải thiện còn lại của C phải đến từ model dịch.

## 4. Pipeline B: dịch chữ trong hình ảnh

Engine: PP-OCRv4 det → PP-OCR rec → gom dòng thành đoạn → chuẩn hoá chữ hoa → Marian (bộ nhớ bản dịch) → thuật ngữ.

**Dữ liệu đo:** chưa có bộ công khai gồm ảnh chữ Anh kèm bản dịch Việt, nên tự sinh (`pipeline_b/tools/make_hardsub.py`):
câu IWSLT (dev = tst2012, test = tst2013) vẽ lên khung hình (khung video thật hoặc nền tự sinh), 16 font, cỡ 18–48 px,
viền / hộp nền / bóng / không viền, nén JPEG 45–92; 15% ảnh kiểu "màn hình", 10% câu VIẾT HOA.

### 4.1 Chọn model nhận dạng chữ (dev 100 ảnh)

| model rec | CER % | WER % | BLEU | quyết định |
|---|---|---|---|---|
| ch_PP-OCRv4 (mặc định RapidOCR) | 4,51 | 31,53 | 27,87 | bỏ: đọc dính chữ ("thekey", "anoise") |
| en_PP-OCRv3 | 0,94 | 7,10 | 29,54 | bỏ |
| **en_PP-OCRv5** | **0,33** | **1,77** | **30,11** | **giữ** |

**Lý do thử:** CER thấp mà WER cao bất thường; xem mẫu thì thấy model mặc định (train cho tiếng Trung) bỏ dấu cách giữa các
từ tiếng Anh. Model rec tiếng Anh sửa được lỗi này.

### 4.2 Kết quả trên test 200 ảnh (rec en_v5)

| cấu hình | det F1 % | CER / WER % | gom đúng % | BLEU / chrF++ | BLEU câu VIẾT HOA | ms/ảnh p50 |
|---|---|---|---|---|---|---|
| cả khung, không chuẩn hoá hoa | 87,1 | 5,41 / 5,98 | 79,0 | 32,79 / 49,69 | 13,51 | 1022 |
| cả khung + chuẩn hoá hoa | 87,1 | 5,41 / 5,98 | 79,0 | 33,81 / 50,99 | 25,85 | 898 |
| **dải phụ đề + chuẩn hoá hoa** | **99,9** | **0,27 / 1,44** | **99,5** | **33,85 / 51,33** | **28,27** | **479** |
| (so sánh) rec ch_v4, dải phụ đề | 99,9 | 4,29 / 32,70 | 99,5 | 29,94 / 47,50 | 21,35 | 751 |
| (so sánh) rec en_v3, dải phụ đề | 99,9 | 0,77 / 5,62 | 99,5 | 33,18 / 50,82 | 27,01 | 755 |

_(Bảng 4.1 và 4.2 đo trên bộ v1; xem 4.3 về lỗi của bộ v1. Hướng của các kết luận không đổi, số tuyệt đối sẽ đo lại trên v2.)_

Trần (dịch thẳng câu chuẩn): BLEU 35,15. **Nhận xét:** chuẩn hoá chữ hoa đưa BLEU câu viết hoa từ 13,5 lên 25,9 (Marian dịch
chữ hoa toàn bộ rất kém). Đọc dải phụ đề nhanh gấp 2. Precision "cả khung" thấp vì app đọc thêm chữ thật có trong khung nền
(không có trong đáp án), nên số này bị tính thấp hơn thực tế. OCR chỉ làm mất 1,3 BLEU so với trần → khâu yếu là dịch.

### 4.3 Quét tham số trên dev (100 ảnh, bộ v1) và phát hiện lỗi dữ liệu

| ID | thay đổi | CER / WER % | gom đúng % | BLEU / chrF++ | BLEU câu VIẾT HOA | quyết định |
|---|---|---|---|---|---|---|
| B0 | baseline (det cạnh 960, min_score 0,6, unclip 1,6, para_gap 0,9, beam 4) | 0,33 / 1,77 | 100 | 30,29 / 49,10 | 36,74 | mốc |
| B1 | det cạnh 736 | giống B0 | 100 | giống B0 | | không phân biệt được |
| B2 | det cạnh 1280 | giống B0 | 100 | giống B0 | | không phân biệt được |
| B3 | min_score 0,5 | giống B0 | 100 | giống B0 | | không phân biệt được |
| B4 | min_score 0,75 | giống B0 | 100 | giống B0 | | không phân biệt được |
| B5 | unclip 2,0 (khung chữ rộng hơn) | **0,20 / 0,89** | 100 | 30,36 / 49,14 | 37,31 | tốt hơn: không cắt mất nét ở mép chữ |
| B6 | para_gap 0,6 | 0,33 / 1,77 | **97,0** | 29,93 / 48,80 | 34,92 | **tệ hơn**: tách nhầm một câu thành hai đoạn, dịch rời rạc (-0,36 BLEU) |
| B7 | dịch beam 1 | 0,33 / 1,77 | 100 | **28,14** / 47,72 | 30,98 | **tệ hơn**: -2,15 BLEU, câu viết hoa -5,8; nhanh hơn không đáng kể vì OCR mới là phần chậm |

(F1 phát hiện của B5 giảm 100 → 98,25 chỉ vì khung rộng hơn khung đáp án làm IoU < 0,5 ở vài dòng, không phải đọc sai.)

**Vấn đề 1: bộ dev quá dễ.** B1–B4 cho kết quả giống hệt nhau: chữ to, rõ nên OCR đã gần như hoàn hảo, không phân biệt được
tham số. **Cách xử lý:** thêm chế độ `--hard` cho `make_hardsub.py`: chữ nhỏ (11–18 px kiểu màn hình, 16–26 px kiểu phụ đề),
tương phản thấp, mờ nhiều hơn, JPEG 25–70, 40% ảnh bị giảm rồi phóng lại độ phân giải, 50% ảnh kiểu màn hình.

**Vấn đề 2: dữ liệu v1 bị lẫn chữ thật.** Xem ảnh mẫu thấy một số khung nền lấy từ video đã tải lên có **sẵn phụ đề cứng và
tiêu đề** ("You just answer, it's like a reflex", "Listen and Repeat"). Chữ này không có trong đáp án nên OCR đọc đúng vẫn bị
tính là sai (precision cả khung 77% ở 4.2 chủ yếu do đây). **Cách xử lý:** khi tạo dữ liệu, dùng chính OCR quét từng khung nền
và bỏ khung có chữ → 13/24 khung bị loại. Tạo lại mọi bộ thành **v2**: dev 100, test 200, dev_hard 150, test_hard 200 ảnh.
Bộ v1 giữ ở `samples/hardsub_v1/` để đối chiếu.

### 4.4 Quét tham số trên dev_hard v2 (150 ảnh khó; trần BLEU 32,06)

| ID | thay đổi | P / R phát hiện % | CER / WER % | gom đúng % | BLEU / chrF++ | OCR p50 ms | quyết định |
|---|---|---|---|---|---|---|---|
| B0 | baseline | 88,95 / 89,89 | 5,99 / 9,94 | 96,0 | 27,14 / 44,96 | 468 | mốc |
| B1, B2, B2b | cạnh ảnh khi tìm chữ 736 / 1280 / 1600 | giống B0 | giống B0 | | giống B0 | | **tham số vô hiệu** (xem dưới) |
| B3 | min_score 0,5 | 88,48 / 89,89 | 6,08 / 9,99 | 96,0 | 27,14 / 44,96 | | không khác |
| B4 | min_score 0,75 | 89,42 / 89,89 | 6,10 / 9,94 | 95,3 | 27,12 / 44,96 | | không khác |
| B5 | unclip 2,0 | 74,07 / 74,47 | 7,37 / 12,58 | 95,3 | **25,45** / 42,79 | | **bỏ**: −1,69 BLEU |
| B8 | box_thresh 0,4 | giống B0 | | | giống B0 | | không khác |
| B9 | rec en_PP-OCRv3 | 91,4 / 90,4 | 9,70 / 22,46 | 96,0 | 24,16 / 41,98 | | bỏ: −2,98 BLEU |
| B10 | rec ch_PP-OCRv4 | 91,4 / 89,9 | 15,05 / 53,76 | 95,3 | 19,63 / 37,35 | | bỏ: −7,51 BLEU |
| B11 | phóng ảnh ×1,5 trước OCR | 91,8 / 95,2 | 3,38 / 7,74 | 97,3 | **27,85** / 45,86 | 924 | tốt hơn (+0,71) nhưng chậm gấp đôi |
| B12 | phóng ảnh ×2 | 93,3 / 96,8 | **2,73 / 6,86** | 98,0 | 27,72 / 45,88 | 925 | tốt hơn (+0,58), chậm gấp đôi |

- **B1/B2 vô hiệu:** kiểm tra mã RapidOCR 1.4.4 thấy với `limit_type = "max"` thư viện tự chọn 960/1500/2000 theo cạnh dài
  của ảnh và bỏ qua giá trị đặt vào. Tham số đã được bỏ khỏi `config.py` để khỏi gây hiểu nhầm.
- **B5 đảo chiều so với bộ dễ** (bộ dễ: tốt hơn; bộ khó: −1,69 BLEU): với chữ nhỏ, khung nới rộng dính sang dòng/từ bên cạnh.
  Đây là lý do cần bộ khó: kết luận trên bộ dễ có thể sai.
- **Model rec:** trên bộ khó khoảng cách giữa các model rõ hơn hẳn bộ dễ (WER 9,9 / 22,5 / 53,8) → giữ en_PP-OCRv5.
- **Phóng ảnh (B11, B12):** đọc được thêm chữ nhỏ (recall 89,9 → 95–97%), nhưng OCR chậm gấp đôi cho mọi ảnh, kể cả phụ đề
  chữ to vốn không cần. → thử **B13: phóng tự động**: đọc ở cỡ gốc, chỉ đọc lại ở ×2 khi không thấy chữ hoặc chiều cao dòng
  trung vị < 22 px.

| ID | bộ | P / R % | CER / WER % | gom đúng % | BLEU / chrF++ | OCR p50 / p95 ms |
|---|---|---|---|---|---|---|
| B0 | dev_hard | 88,95 / 89,89 | 5,99 / 9,94 | 96,0 | 27,14 / 44,96 | 468 / – |
| B12 (×2 luôn) | dev_hard | 93,3 / 96,8 | 2,73 / 6,86 | 98,0 | 27,72 / 45,88 | 925 / – |
| **B13 (tự động)** | dev_hard | 89,6 / 92,0 | 3,03 / 7,47 | 97,3 | **27,96 / 46,00** | **549** / 2001 |
| B0 | dev v2 (dễ) | 100 / 100 | 0,26 / 1,21 | 100 | 29,56 / 48,60 | 498 / 917 |
| **B13 (tự động)** | dev v2 (dễ) | 100 / 100 | 0,26 / 1,21 | 100 | 29,56 / 48,60 | 420 / 745 |

**Quyết định: giữ B13 làm mặc định** (`ocr.upscale = 0`). Trên bộ khó BLEU cao nhất (+0,82 so với B0), OCR trung vị chỉ chậm
thêm 81 ms (ảnh chữ to không bị phóng; p95 2 s là các ảnh chữ nhỏ phải đọc hai lần). Trên bộ dễ không đổi gì. Recall của B13
thấp hơn B12 vì ảnh có cả chữ to lẫn chữ nhỏ không được phóng (trung vị chiều cao dòng ≥ 22 px), nhưng BLEU vẫn cao hơn vì
câu chính (chữ to) được đọc ở cỡ gốc, ít bị khung dính chữ.

## 5. Pipeline A: dịch giọng nói trực tiếp

Engine: Zipformer streaming 20M + Silero VAD → đặt dấu câu → tách câu → wait-k + Marian + Stabilizer (bản tạm) →
Whisper small.en nghe lại từng câu → Marian beam 4 (bản chốt).

### 5.1 Trên giọng đọc máy (TTS, 33 s) — chỉ để so các thay đổi kiến trúc

| chỉ số | chỉ VAD | + dấu câu | + Whisper chốt câu |
|---|---|---|---|
| WER câu chốt (%) | 6,47 | 6,47 | 0,0 |
| số câu (lý do tách) | 8 (từ nối 5, cắt cứng 1, lặng 2) | 10 (dấu câu 5, ...) | 10 |
| bản chốt p50 (ms) | 89 | 74 | 2003 |

Ép giữ phần đã khoá của bản tạm: ký tự đậm bị rút lại 14,5 → 0 trên 100 ký tự (đổi lại bản chốt sửa nhiều hơn: 26 → 51).

### 5.2 Trên giọng người thật: phát hiện lỗi trong cách đo

Lần đo đầu (PhoST test bài 1188, chế độ `--fast`) cho WER chốt 20,5%, gần bằng Zipformer (23,8%), nghĩa là lượt Whisper
gần như không giúp gì. Trong khi đó Whisper nghe cả bài ở Pipeline C chỉ sai 3,9%.

**Kiểm tra nguyên nhân** (bài dev 1191): đếm số lần Whisper được gọi → chỉ **7 / 33 câu**. Lý do: `--fast` đẩy âm thanh
nhanh hơn thời gian thực, hàng đợi Whisper dài ra, và cơ chế `max_backlog = 3` (bỏ lượt hai của câu cũ để máy yếu đuổi kịp)
bỏ qua 26 câu. Đây là lỗi của **cách đo**, không phải của Whisper.

**Sửa:** khi đo chất lượng bằng `--fast`, `tools/eval_phost_a.py` tự đặt `whisper.max_backlog` rất lớn để mọi câu đều qua
Whisper. Đo lại bài 1191: **WER 17,3% → 6,25%**, BLEU 27,70 → 29,98. Số độ trễ và tỉ lệ câu bị bỏ lượt hai thật chỉ đo
được khi chạy thời gian thực; sẽ đo ở cấu hình cuối. Số 20,5% ở trên không dùng cho báo cáo.

### 5.3 Thí nghiệm trên PhoST dev (10 bài, đo chất lượng bằng `--fast`)

| ID | Thay đổi so với A0 | Vì sao thử |
|---|---|---|
| A0 | Zipformer 20M + dấu câu + Whisper small.en + Marian | mốc |
| A1 | tắt Whisper | đo đóng góp của lượt hai |
| A2 | Zipformer lớn (2023-06-26) | bản tạm và điểm cắt câu đến từ Zipformer |
| A3 | Whisper base.en | nhanh gấp ~2 lần, xem mất bao nhiêu chất lượng |
| A4 | đệm 0,8 s mỗi bên khi đưa câu cho Whisper (thay vì 0,4 s) | thêm ngữ cảnh âm thanh cho Whisper |
| A5 | bản chốt dịch bằng NLLB-600M | so model dịch |

**Kết quả** (10 bài dev, 4.019 từ mẫu; WER gộp, BLEU/chrF++ cấp bài):

| ID | WER chốt % | WER Zipformer % | thay / xoá / chèn | BLEU | chrF++ | so với A0 | quyết định |
|---|---|---|---|---|---|---|---|
| A0 | **5,21** | 17,54 | 91 / 101 / 34 | **30,09** | **55,36** | mốc | |
| A1 tắt Whisper | 17,01 | 17,01 | 464 / 96 / 177 | 25,84 | 53,18 | **WER +11,8; BLEU −4,25** | Whisper bắt buộc phải có |
| A2 Zipformer lớn | 6,69 | 18,85 | 88 / 168 / 34 | 29,56 | 54,72 | WER +1,5; BLEU −0,53 | **bỏ** |
| A3 Whisper base.en | 5,91 | 16,98 | 142 / 67 / 47 | 30,23 | 55,37 | WER +0,7; BLEU ≈ (+0,14); Whisper mỗi câu 2,3 s → **1,0 s** | giữ small.en làm mặc định; base.en là lựa chọn cho máy yếu |
| A4 đệm Whisper 0,8 s | 5,56 | 16,98 | 96 / 103 / 42 | 29,64 | 55,07 | WER +0,35; BLEU −0,45 | **bỏ**: đệm dài lẫn thêm từ của câu bên cạnh (lỗi chèn 34 → 42) |
| A5 bản chốt dịch bằng NLLB | (7,66) | (19,68) | 89 / 209 / 34 | (27,85) | (53,54) | **không hợp lệ** | NLLB quá chậm cho bản chốt trên CPU |
| A6 Whisper beam 3 (thay beam 1) | **4,64** | 17,01 | 93 / 74 / 34 | **30,74** | **55,98** | WER −0,57; BLEU +0,65; Whisper mỗi câu p50 2,2 s (không chậm hơn đáng kể) | **giữ** |
| A7 câu tối đa 30 từ (thay 24), beam 1 | 4,59 | 16,98 | 93 / 73 / 33 | 30,38 | 55,75 | WER −0,62; BLEU +0,29; cắt cứng/từ nối/phẩy 37 → 13 câu | tốt; thử kết hợp với A6 (A8, A9) |
| A8 beam 3 + câu 30 từ | 4,57 | 17,01 | 93 / 71 / 34 | 30,56 | 55,98 | so với A6: WER −0,07, BLEU −0,18 | không cộng dồn |
| A9 beam 3 + câu 36 từ | 4,55 | 17,01 | 95 / 69 / 33 | 30,51 | 55,95 | so với A6: WER −0,09, BLEU −0,23 | không cộng dồn |

> **⚠ Sửa sai (phát hiện lúc 04:35):** kiểm tra cấu hình thật được ghi trong từng file kết quả thì **mọi thí nghiệm A0–A9 đều
> chạy Zipformer bản lớn**, không phải 20M như nhãn ghi. Lý do: mặc định `--asr auto` tự chọn bản lớn khi đã tải về (đã tải trước
> loạt A). Hệ quả:
> 1. **A0 và A2 là cùng một cấu hình.** Chênh lệch giữa chúng (WER 5,21 so với 6,69; Zipformer 17,54 so với 18,85; BLEU 30,09
>    so với 29,56) là **dao động giữa hai lần chạy giống hệt nhau** ở chế độ `--fast`. Kết luận "Zipformer lớn tệ hơn" là sai.
> 2. Mức dao động này (~1,5 điểm WER, ~0,5 BLEU) **lớn hơn** phần lớn chênh lệch giữa A3–A9, nên các kết luận A3–A9 chưa tin
>    được. Nguyên nhân dao động: đặt dấu câu chạy ở luồng riêng, thời điểm xử lý khác nhau làm điểm cắt câu khác nhau.
> 3. **Cách sửa:** chạy lại các so sánh chính với model chỉ định rõ (`--asr small` / `--asr big`), **mỗi cấu hình 2 lần**, và chỉ
>    tin chênh lệch lớn hơn khoảng dao động đo được (mục 5.4). Mốc "trước" trên test cũng chạy lại với bản 20M (bản gốc của hệ thống).

### 5.4 Chạy lại có kiểm soát (model chỉ định rõ, mỗi cấu hình 2 lần, 10 bài dev, `--fast`)

| cấu hình | lần 1: WER / BLEU / chrF++ | lần 2: WER / BLEU / chrF++ | WER Zipformer |
|---|---|---|---|
| Zipformer 20M + Whisper beam 1 (hệ thống gốc) | 4,41 / 30,25 / 55,40 | 4,41 / 30,25 / 55,40 | 18,85 |
| Zipformer 20M + beam 3 | 4,61 / 30,36 / 55,45 | 4,61 / 30,36 / 55,45 | 18,85 |
| **Zipformer lớn + beam 3** | 4,64 / **30,74 / 55,98** | 4,64 / **30,71 / 55,93** | 17,01 |
| (cũ) Zipformer lớn + beam 1: A0 / A2 | 5,21 / 30,09 / 55,36 | 6,69 / 29,56 / 54,72 | 17,54 / 18,85 |

- **Lặp lại được:** khi máy không quá tải, hai lần chạy cho kết quả giống hệt (20M) hoặc lệch ≤ 0,03 BLEU (bản lớn). Lệch lớn
  giữa A0 và A2 xảy ra lúc CPU đang chạy song song loạt C và train: với bản lớn (chậm hơn) và CPU quá tải, thời điểm xử lý giữa các
  luồng thay đổi làm điểm cắt câu thay đổi. Bài học: đo A khi máy rảnh, và lặp lại để kiểm tra.
- **Beam 3 với bản 20M gần như không giúp** (+0,11 BLEU, WER còn tăng 0,2 do chèn thêm từ). Lợi ích của "A6" trước đây phần lớn
  đến từ bản lớn chứ không phải beam.
- **Zipformer lớn + beam 3 có BLEU và chrF++ cao nhất** (+0,49 BLEU, +0,58 chrF++ so với hệ thống gốc); WER chốt cao hơn 0,23 nhưng
  WER Zipformer thấp hơn 1,8 (bản tạm hiển thị đúng hơn). Kiểm tra thời gian thực ở 5.3 (cũng chạy bản lớn + beam 3): bản chốt cuối
  p50 2,0 s, Whisper theo kịp.

**Chốt cấu hình A: Zipformer lớn + dấu câu + Whisper small.en beam 3, câu tối đa 24 từ** (đúng mặc định hiện tại của app: `--asr
auto` chọn bản lớn khi đã tải, `whisper.beam = 3`).

**(Bản cũ, đã thay bằng 5.4) Chốt cấu hình A (trên dev): A6 = Zipformer 20M + dấu câu + Whisper small.en beam 3, câu tối đa 24 từ.** A7 cho thấy câu dài
hơn giúp Whisper khi beam 1; khi đã beam 3 thì cái lợi đó gần như biến mất (A8, A9 lệch A6 trong khoảng ±0,1 WER, ±0,2 BLEU,
tức là mức dao động). Câu ngắn hơn được ưu tiên vì bản chốt hiện sớm hơn và dễ đọc trên overlay.
Tổng cải thiện trên dev so với A0: WER 5,21 → 4,64% (−11%), BLEU 30,09 → 30,74.

**Kiểm tra thời gian thực** (3 bài dev, âm thanh phát đúng tốc độ thật, mọi cơ chế đuổi kịp bật như trong app):

| | WER % | BLEU | bản tạm p50 | bản chốt tạm p50 | bản chốt cuối p50 / p95 | Whisper mỗi câu p50 / p95 |
|---|---|---|---|---|---|---|
| beam 1 | 6,58 | 32,43 | | | 1,80 s / 2,98 s | 1,69 s / 2,38 s |
| **beam 3** | **6,43** | **33,38** | 77 ms | 136 ms | 1,99 s / 3,08 s | 1,84 s / 2,06 s |

Beam 3 chỉ làm bản chốt cuối chậm thêm ~0,2 s (p50) và Whisper vẫn theo kịp tốc độ nói, nên lợi ích chất lượng (+0,95 BLEU trên
3 bài này) giữ được khi chạy thật. (WER ở đây cao hơn số --fast vì là 3 bài khác tập 10 bài, và khi chạy thật một số câu cuối
bài có thể chưa kịp qua Whisper.)

- **A6:** beam 1 được chọn lúc đầu dựa trên giọng đọc máy ("WER gần như không đổi trên câu ngắn"). Trên giọng thật, beam 3 giảm
  số từ bị bỏ sót 101 → 74 và tăng 0,65 BLEU. Bài học: kết luận trên dữ liệu dễ (TTS) không chuyển sang được dữ liệu thật.
  Độ trễ thật của beam 3 sẽ kiểm lại khi chạy thời gian thực ở bước cuối.

- **A5 không hợp lệ:** chỉ đổi model dịch nhưng WER lại đổi (số từ bị xoá 101 → 209) và độ trễ bản chốt p50 tới 56 s. NLLB-600M
  trên CPU (chạy cùng Whisper) chậm tới mức luồng bản chốt không theo kịp; câu chưa kịp chốt lúc kết thúc phép đo bị mất, nên
  số WER/BLEU bị kéo xuống. Kết luận dùng được: **NLLB gốc không dùng được cho bản chốt realtime trên CPU máy này**. Chọn model
  dịch cho A sẽ dựa trên so sánh lõi dịch (mục 2, Marian finetune so với NLLB finetune) cộng đo độ trễ thật ở bước cuối.

- **A1:** lượt hai Whisper giảm WER từ 17,0% xuống 5,2% (−69%) và tăng 4,25 BLEU. Lỗi thay từ giảm 464 → 91. Đây là thành phần
  quan trọng nhất của A.
- **A2:** Zipformer lớn (`2023-06-26`) **tệ hơn** bản 20M trên giọng TED: WER Zipformer 17,54 → 18,85, số từ bị xoá tăng
  101 → 168 (bỏ sót từ ở đầu/cuối câu). Lý do có thể: các tham số `lag_s = 0,38` và mồi 1 s im lặng được chỉnh cho bản 20M; bản
  lớn còn chậm hơn. Không đáng đổi.

## 6. Kết quả cuối trên tập test (trước / sau tối ưu)

Ba cột: **Trước** = hệ thống ban đầu; **Giữa** = cấu hình pipeline đã tối ưu trên dev nhưng vẫn dùng Marian gốc (tách phần lợi do
pipeline); **Sau** = cấu hình tối ưu + model dịch đã finetune (phần còn lại là lợi do lõi dịch). Mỗi tập test chỉ chạy cho đúng các
cấu hình này.

### 6.1 Pipeline B (phụ đề cứng tự sinh v2)

| bộ | chỉ số | Trước | Giữa (phóng ảnh tự động) | Sau (+ NLLB N1) |
|---|---|---|---|---|
| test (200 ảnh, chữ to) | P / R phát hiện % | 100 / 99,73 | 100 / 99,73 | 100 / 99,73 |
| | CER / WER % | 0,36 / 1,83 | 0,36 / 1,83 | 0,36 / 1,83 |
| | BLEU / chrF++ | 34,20 / 51,58 | 34,20 / 51,58 | 32,63 / 50,88 |
| | **COMET** | 85,29 | 85,29 | **85,97** |
| | ms/ảnh p50 / p95 | 385 / 634 | 388 / 648 | 858 / 1441 |
| test_hard (200 ảnh khó) | P / R phát hiện % | 85,17 / 84,53 | 87,23 / 90,19 | 87,23 / 90,19 |
| | CER / WER % | 8,32 / 13,15 | **5,48 / 10,72** | 5,48 / 10,72 |
| | gom đúng 1 đoạn % | 94,0 | 96,0 | 96,0 |
| | BLEU / chrF++ | 29,82 / 46,53 | **31,53 / 48,15** | 30,01 / 47,83 |
| | **COMET** | (≈ 80,4*) | 80,40 | **82,06** |
| | ms/ảnh p50 / p95 | 363 / 606 | 491 / 1412 | 974 / 1904 |

(*) Lần chạy "Trước" không lưu đủ bản dịch để chấm COMET; "Giữa" dùng cùng model dịch nên COMET khác "Trước" chỉ do OCR.

**Tổng cải thiện B:** ảnh khó: OCR WER 13,15 → 10,72%, recall 84,5 → 90,2%, COMET 80,40 → 82,06 (+1,66 tính từ "Giữa"); ảnh thường:
COMET +0,68. Đổi lại thời gian mỗi ảnh tăng từ ~0,4 s lên ~0,9 s (vẫn dưới ngưỡng 2 s).

**Chọn model dịch cho B** (cùng OCR mới, chấm thêm COMET trên toàn bộ bản dịch):

| bộ | model dịch | BLEU / chrF++ | **COMET** | dịch / tổng mỗi ảnh p50 (ms) |
|---|---|---|---|---|
| test | Marian gốc + token (Giữa) | 34,20 / 51,58 | 85,29 | 72 / 355 |
| test | Marian E7 | **36,09 / 53,16** | 85,79 | 72 / 357 |
| test | **NLLB N1 (Sau)** | 32,63 / 50,88 | **85,97** | 576 / 858 |
| test_hard | Marian gốc + token (Giữa) | 31,53 / 48,15 | 80,40 | 69 / 417 |
| test_hard | Marian E7 | **32,26 / 49,17** | 81,04 | 72 / 419 |
| test_hard | **NLLB N1 (Sau)** | 30,01 / 47,83 | **82,06** | 552 / 974 |

BLEU và COMET **mâu thuẫn**: BLEU xếp E7 nhất (câu thử lấy từ IWSLT tst2013, đúng văn phong E7 được train), COMET xếp N1 nhất, nhất
là trên ảnh khó (+1,02 so với E7, +1,66 so với Marian gốc): NLLB chịu chữ OCR lỗi tốt hơn. Theo quy tắc ở mục 0 (COMET là chỉ số
chính) và 2.1b (B lấy model tốt nhất nếu dưới ~2 s/ảnh): **B dùng N1** (tổng p50 < 1 s). E7 là lựa chọn khi cần đọc màn hình nhanh
trên máy yếu (nhanh gấp ~2,5 lần, COMET kém 0,2–1,0). **[Đã thay đổi ở mục 8: app chỉ dùng Marian E7 cho cả ba pipeline vì yêu cầu app nhẹ, bật thường trực.]**

Trước = rec en_PP-OCRv5 + Marian gốc có token (cấu hình lúc làm xong B), không phóng ảnh. Phóng ảnh tự động: bộ thường không đổi
(không ảnh nào bị phóng), bộ khó +1,71 BLEU, đổi lại chậm thêm 128 ms ở trung vị.

### 6.2 Pipeline C (PhoST test, 28 bài, 81,7 phút, 663 câu)

| chỉ số | Trước | Giữa (ngữ cảnh Whisper + token) | Sau (+ NLLB finetune N1) |
|---|---|---|---|
| WER % | 4,44 | 4,43 | 4,43 |
| BLEU / chrF++ gióng câu | 27,22 / 46,28 | 30,41 / 50,11 | **30,80 / 50,60** |
| **COMET** (gióng câu) | 77,80 | 81,94 | **83,42** |
| BLEU cấp bài | 30,87 | 34,05 | **34,46** |
| trần (dịch từ chép lời mẫu) BLEU / COMET | 30,79 / 79,68 | 34,77 / 84,71 | 34,19 / 85,58 |
| lệch đầu câu p50 / p90 (ms) | 80 / 680 | | 90 / **440** |
| RTF | 0,179 | 0,203 | 0,306 |

(Tham khảo: NLLB **gốc** với cấu hình cũ: BLEU 30,77, COMET 83,18.)

**Kiểm chứng lựa chọn model dịch cho C** (cùng cấu hình mới, PhoST test):

| model dịch | BLEU / chrF++ | COMET | BLEU cấp bài | RTF |
|---|---|---|---|---|
| Marian gốc + token (Giữa) | 30,41 / 50,11 | 81,94 | 34,05 | 0,20 |
| Marian E7 | 30,80 / 50,29 | 82,09 | 34,59 | 0,24 |
| **NLLB N1 (Sau)** | 30,80 / **50,60** | **83,42** | 34,46 | 0,31 |

Trên giọng thật của C, finetune Marian chỉ thêm +0,15 COMET so với Marian gốc có token (khớp nhận định ở 2.4), còn NLLB N1 hơn
E7 1,33 COMET với cùng BLEU. Xác nhận chọn N1 cho C là đúng. **[Đã thay đổi ở mục 8: app chỉ dùng Marian E7 cho cả ba pipeline vì yêu cầu app nhẹ, bật thường trực.]**

**Tổng cải thiện C: +3,58 BLEU, +4,32 chrF++, +5,62 COMET**; mốc thời gian phụ đề chính xác hơn (lệch đầu câu p90 680 → 440 ms). Chia
phần: cấu hình pipeline (token + ngữ cảnh Whisper) +4,14 COMET; đổi sang NLLB finetune +1,48 COMET. BLEU chỉ tăng 0,39 ở bước
thứ hai trong khi COMET tăng 1,48: NLLB dịch đúng ý hơn nhưng dùng từ khác bản mẫu, đúng như đã thấy trên dev. Đổi lại xử lý chậm
hơn ~50% (RTF 0,20 → 0,31; video 10 phút mất ~3 phút).

### 6.3 Pipeline A (PhoST test, 28 bài, `--fast` để đo chất lượng)

| chỉ số | Trước (Zipformer 20M, beam 1, Marian gốc + token) | Giữa (Zipformer lớn, beam 3) | Sau |
|---|---|---|---|
| WER chốt % | 5,42 | **5,15** | 5,15 |
| WER Zipformer (bản tạm) % | 17,06 | **15,35** | 15,35 |
| thay / xoá / chèn | 292 / 258 / 123 | 280 / 216 / 143 | 280 / 216 / 143 |
| BLEU / chrF++ cấp bài | 31,87 / 57,01 | 31,87 / 57,15 | **32,55 / 58,04** |

Sau = cấu hình mới + Marian E7 (train kèm token). **Tổng cải thiện A: WER chốt −0,27, bản tạm −1,71 điểm WER, BLEU +0,68, chrF++
+1,03**. Phần dịch (E7 so với Marian gốc + token, cùng chữ tiếng Anh) đóng góp +0,68 BLEU, +0,89 chrF++, khớp với mức E7 hơn E0v trên
IWSLT test (+0,70 BLEU).

**Chạy thời gian thực** (5 bài test đầu, âm thanh phát đúng tốc độ thật, mỗi cấu hình chạy một mình trên máy):

| chỉ số | Trước (20M, beam 1, Marian gốc + token) | Sau (Zipformer lớn, beam 3, E7) |
|---|---|---|
| WER chốt / bản tạm % | 5,14 / 19,22 | **4,68 / 17,66** |
| BLEU / chrF++ cấp bài | 34,49 / 59,28 | **35,73 / 60,76** |
| bản tạm p50 / p95 | 59 / 111 ms | 80 / 212 ms |
| bản chốt tạm (Zipformer) p50 / p95 | 108 / 176 ms | 145 / 456 ms |
| **bản chốt cuối p50 / p95** | **1,72 / 2,67 s** | 2,22 / **6,00 s** |
| Whisper mỗi câu p50 / p95 | 1,61 / 1,76 s | 1,76 / 4,13 s |
| phần chữ đậm bị rút lại / 100 ký tự | 0,3 | 0,3 |

**Đánh đổi:** chất lượng tăng (+1,24 BLEU, +1,48 chrF++, WER −0,46) nhưng **độ trễ bản chốt ở 5% câu chậm nhất tăng từ 2,7 s lên 6,0 s**:
Zipformer lớn và beam 3 cùng làm CPU nặng hơn, Whisper có lúc không theo kịp. Bản tạm vẫn hiện dưới 0,2 s nên người xem luôn thấy chữ
ngay. Với máy yếu hơn máy thử nghiệm, nên dùng cấu hình nhẹ: Zipformer 20M (`--asr small`) + beam 1 + E7 (vẫn giữ được phần lợi
của E7: dịch +0,7 BLEU).

Cấu hình A mới giảm lỗi nhận dạng trên test (WER chốt −0,27, bản tạm −1,71), nhưng **BLEU không đổi**: phần +0,49 BLEU thấy trên dev
không lặp lại trên test. Đây đúng là lý do tách dev/test: chọn trên dev luôn có phần lạc quan. Lợi ích chắc chắn của cấu hình mới là
bản tạm và bản chốt tiếng Anh đúng hơn.

## 7. Vòng tối ưu thứ hai: đặt câu hỏi từ kết quả, rồi làm thí nghiệm trả lời

Sau khi có model tốt nhất, các câu hỏi tiếp theo nảy ra từ chính kết quả đã đo. Mỗi mục dưới đây: câu hỏi → giả thuyết →
thí nghiệm → kết quả → kết luận. Mọi phép đo trên dev.

### 7.1 Beam search cần to bao nhiêu? (`ct2_check.py --beam`, IWSLT dev, CPU INT8)

**Câu hỏi:** app dùng beam 1 cho bản tạm và beam 4 cho bản chốt; con số đó có hợp lý không, tăng beam có lợi thêm không?

| beam | 1 | 2 | 4 | 6 | 8 |
|---|---|---|---|---|---|
| Marian E7 BLEU / chrF++ | 30,86 / 49,73 | 31,26 / 50,27 | **31,49 / 50,59** | 31,54 / 50,59 | 31,51 / 50,58 |
| Marian E7 thời gian (1.553 câu) | 28 s | 48 s | 81 s | 121 s | 159 s |
| NLLB N1 BLEU / chrF++ | 29,32 / 48,70 | 29,61 / 48,90 | 29,89 / 49,23 | | |
| NLLB N1 thời gian | 141 s | 215 s | 328 s | | |

**Kết luận:** chất lượng bão hoà ở beam 4 (beam 6/8 chỉ +0,05 BLEU mà chậm hơn 50–100%). Beam 1 nhanh gấp ~3 lần, mất ~0,6 BLEU:
hợp lý cho bản tạm (cần nhanh, sẽ được thay), không hợp lý cho bản chốt. → Giữ nguyên beam 1 / beam 4. NLLB beam 1 vẫn chậm hơn
Marian beam 4 (141 s so với 81 s), nên NLLB không có cách nào nhanh đủ cho bản tạm realtime.

### 7.2 Model sai ở đâu? (phân tích lỗi theo loại, `error_analysis.py`, IWSLT dev)

**Câu hỏi:** điểm số chỉ cho biết sai bao nhiêu; muốn cải thiện có chủ đích thì phải biết sai **kiểu gì**. Phân loại tự động 1.553
câu theo 5 loại lỗi (luật ở đầu `error_analysis.py`), rồi đọc tay ví dụ để kiểm tra luật.

| model | sai số liệu | sai tên riêng | sót từ tiếng Anh | bỏ ý | lặp/bịa | câu có ≥ 1 lỗi |
|---|---|---|---|---|---|---|
| E0 Marian gốc | 1,0 | 5,1 | 2,2 | 1,9 | 2,6 | 12,1 |
| E0v gốc + token | 0,3 | 2,6 | 2,6 | 1,5 | 2,1 | 8,7 |
| E7 finetune | 0,6 | 3,0 | 2,9 | **0,6** | 2,3 | 9,1 |
| N1 NLLB | **0,1** | **0,3** | 3,5 | **0,5** | 2,7 | **6,8** |

(% số câu.) **Sửa luật giữa chừng:** lần đầu luật "tên riêng" đếm mọi từ viết hoa bị mất (cho 10–15%); đọc ví dụ thấy đếm nhầm
"Mama", "Friday" (dịch đúng sang tiếng Việt). Sửa: chỉ tính tên mà **bản dịch mẫu giữ nguyên** nhưng máy làm mất. Ví dụ lỗi thật:
"This is Bjorn Sundin." → "Đây là dung mạo."; "an app called Citizens Connect" → "được gọi là Công dân Kết nối".

**Kết luận:** (1) finetune giảm lỗi bỏ ý của Marian 1,5 → 0,6%; (2) điểm yếu lớn nhất còn lại của Marian là **dịch cả tên riêng**
(3,0% câu), NLLB gần như không mắc (0,3%) — đây là một phần lý do NLLB có COMET cao hơn dù BLEU thấp hơn. → Câu hỏi 7.3.

### 7.3 Tự động giữ nguyên tên riêng có sửa được lỗi của Marian không? (`name_protect.py`)

**Giả thuyết:** nếu phát hiện tên riêng và cho qua cơ chế giữ chỗ của Glossary (thay tạm bằng tên Marian luôn chép nguyên, dịch,
rồi điền lại), Marian sẽ bớt lỗi tên riêng mà không chậm đi.
**Khó khăn:** không phải từ viết hoa nào cũng nên giữ ("America" → "Mỹ"). **Cách chọn dựa trên dữ liệu:** thống kê 13.365 từ viết
hoa giữa câu trong IWSLT train, mỗi từ được người dịch giữ nguyên bao nhiêu %; giữ chỗ cho từ có tỉ lệ ≥ 50% và từ chưa gặp (tên lạ).

| E7 | IWSLT dev BLEU / chrF++ | lỗi tên riêng | PhoMT dev BLEU / chrF++ | lỗi tên riêng | thời gian |
|---|---|---|---|---|---|
| dịch thường | 31,51 / 50,59 | 3,09% | 37,65 / 54,39 | 6,33% | như nhau |
| **tự giữ tên riêng** | 31,39 / 50,51 | **1,29%** | 37,78 / 54,38 | **2,67%** | như nhau |

Giả thuyết đúng: lỗi tên riêng giảm 58%, tốc độ không đổi, BLEU/chrF++ gần như không đổi (tên riêng chỉ vài từ trong câu nên
BLEU ít nhạy với loại lỗi này). COMET IWSLT dev (chấm trên CPU vì GPU đang train): 84,08 → 84,09, không đổi: chỉ ~2% số câu có
lỗi tên riêng được sửa nên trung bình toàn tập gần như không nhúc nhích.

**Quyết định ban đầu (sau đó đảo ngược ở 7.5): đưa vào Pipeline A** (`engine/names.py`, `MtCfg.protect_names = True`, chỉ áp cho bản chốt và khi model dịch là
Marian; B và C dùng NLLB vốn ít lỗi này). Lý do: sửa đúng loại lỗi mục tiêu, không làm hại chỉ số nào, không chậm hơn, và với
người xem một cái tên bị "dịch" thành từ khác là lỗi rất dễ thấy. Danh sách 2.081 từ viết hoa "thường được dịch" lưu ở
`engine/name_translate.json`. Ví dụ sau khi áp dụng: "an app called Citizens Connect" → "... được gọi là Citizens Connect"
(trước: "Công dân kết nối"); "lives in America" vẫn → "sống ở Mỹ".

### 7.5 Kiểm tra lại "giữ tên riêng" ở mức cả hệ thống (Pipeline A, PhoST dev 10 bài, giọng thật)

**Câu hỏi:** 7.3 chứng minh cải tiến có lợi khi đo riêng lõi dịch trên văn bản IWSLT. Trên đầu ra thật của Whisper, nó còn có lợi
không? (Đây là bước kiểm tra mà lúc quyết định ở 7.3 đã bỏ qua.)

| Pipeline A cuối (Zipformer lớn, beam 3, E7) | WER % | BLEU | chrF++ |
|---|---|---|---|
| tắt giữ tên riêng | 4,64 | **32,24** | **57,73** |
| bật giữ tên riêng | 4,64 | 31,88 | 57,33 |

**Kết quả ngược với kỳ vọng: BLEU −0,36, chrF++ −0,40.** Tìm nguyên nhân: trên 10 bài dev có 90 cụm được giữ nguyên, nhưng chỉ
**62%** là cụm người dịch mẫu cũng giữ nguyên. Số còn lại lẽ ra phải dịch: "King Babur" → "Vua Babur", "Tinkering School" (người
dịch dịch tên trường), "Hindu" → "đạo Hindu"; thêm một lỗi của luật: "I'm Hindu" bị coi là tên riêng vì "I'm" viết hoa. Bài nói
TED trong PhoST có nhiều tên văn hoá, tôn giáo, tổ chức có cách gọi tiếng Việt quen thuộc, khác IWSLT dev.

**Quyết định: tắt mặc định** (`protect_names = False`), giữ tính năng như tuỳ chọn (ví dụ cho nội dung kỹ thuật có nhiều tên sản
phẩm). **Bài học:** một cải tiến chứng minh có lợi ở một khâu (lõi dịch trên văn bản) vẫn phải kiểm tra lại trên toàn hệ thống
với dữ liệu thật trước khi đưa vào; ở đây kiểm tra lại đã đảo ngược quyết định.

### 7.3b Phát hiện khi vẽ đường cong học: điểm dev trong lúc train sai ở MỌI lần train

Khi gom điểm dev (chấm trong lúc train, mỗi 2.000 bước) của E1–E7 vào một hình (`reports/learning_curves.png`) để xem model đã
hội tụ chưa, thấy chrF++ chỉ ~9,7 và BLEU ~0,5 ở mọi bước, trong khi chrF++ thật của chính các model đó (chấm bằng `evaluate.py`)
là ~50. Đây cũng là lỗi đã gặp với NLLB (2.3, điểm 5), hoá ra **xảy ra với cả Marian** nhưng trước đó không để ý.

**Tìm nguyên nhân:** đọc mã `transformers` 4.57: khi bật `group_by_length=True` (gom câu dài ngắn gần nhau để train nhanh), thư
viện dùng `LengthGroupedSampler` cho **cả tập dev khi chấm**, tức là xáo thứ tự; câu dịch bị so với câu mẫu của câu khác (ghép
ngẫu nhiên cho đúng ~10 chrF++).
**Hệ quả:** (1) các số dev/test trong báo cáo **vẫn đúng** vì luôn chấm lại bằng `evaluate.py` theo đúng thứ tự; (2) nhưng
checkpoint "tốt nhất" của mỗi lần train bị chọn gần như ngẫu nhiên (E1, E2: bước 6.000; E3: 4.000; E4a, E5, E6, E7: 8.000; E4c:
2.000 trên 4.000), nên so sánh E1–E7 có lẫn một phần may rủi về checkpoint (thường lệch < 0,1–0,2 COMET vì điểm dev giữa các bước
gần nhau).
**Sửa:** chấm dev theo thứ tự gốc (`SequentialSampler`). Kiểm tra bằng 200 bước train: điểm trong lúc train ra 51,1 chrF++,
khớp điểm thật. E8 đang chạy dở với lỗi → dừng, train lại từ đầu với bản sửa (để có đường cong học thật).

### 7.4 Train lâu hơn có tốt hơn không? (E8, N2)

**Câu hỏi:** mọi lần train Marian dùng 10.000 bước (~0,5 epoch dữ liệu); NLLB chỉ 2.000 bước. Model đã bão hoà chưa?
- **E8:** cấu hình E7 nhưng 20.000 bước (≈ 1 epoch). Đường cong học thật (đã sửa lỗi chấm ở 7.3b), chrF++ dev:

| bước | 2k | 4k | 6k | 8k | 10k | 12k | 14k | 16k | **18k** | 20k |
|---|---|---|---|---|---|---|---|---|---|---|
| IWSLT dev | 50,55 | 50,46 | 50,46 | 50,60 | 50,64 | 50,77 | 50,76 | 50,96 | **51,04** | 50,90 |
| PhoMT dev | 53,00 | 53,43 | 53,81 | 54,30 | 54,33 | 54,46 | 54,61 | 54,82 | 54,80 | 54,83 |

  Nhận xét: **văn viết (PhoMT) học đều** (+1,8 chrF++ từ 2k tới 20k) vì đây là phong cách model gốc ít gặp; **văn nói (IWSLT) gần
  như đã đạt ngay từ 2.000 bước** (chỉ +0,5) vì Marian gốc vốn đã train nhiều trên dữ liệu kiểu này; cả hai chững lại sau ~16k.
  Checkpoint tốt nhất: bước 18.000. Chấm bằng `evaluate.py`: IWSLT dev BLEU / chrF++ / COMET **31,85 / 51,00 / 84,22** (E7: 31,48 /
  50,76 / 84,05); PhoMT **38,22 / 54,88 / 84,02** (E7: 37,35 / 54,42 / 83,67). → **Train gấp đôi có lợi thêm** (+0,17 COMET IWSLT,
  +0,35 PhoMT), nhưng nhỏ hơn nhiều so với lợi ích của 10.000 bước đầu: đã gần bão hoà.

  **Trên test:** E8 IWSLT 37,21 / 55,19 / 86,56 (E7: 37,49 / 55,46 / 86,60), PhoMT 37,04 / 54,56 / 84,29 (E7: 36,22 / 54,04 /
  84,18). Phần tăng trên dev của văn nói **không lặp lại** trên test (−0,04 COMET, coi như bằng nhau); văn viết tăng nhẹ (+0,11 COMET,
  +0,82 BLEU). **Quyết định: giữ E7** cho Pipeline A (app dịch văn nói; train gấp đôi không đem lại gì trên văn nói). Kết luận
  chung: với dữ liệu này, Marian đã gần bão hoà ở ~10.000 bước; muốn tốt hơn nữa phải đổi dữ liệu hoặc model (như NLLB), không phải
  train lâu hơn.
- **N2:** train tiếp N1 thêm 2.000 bước (tổng 4.000), lr 3e-5. Dev: IWSLT BLEU / chrF++ / COMET 29,94 / 49,56 / **84,46** (N1:
  29,78 / 49,39 / 84,41); PhoMT 39,66 / 56,17 / **84,56** (N1: 39,16 / 56,00 / 84,45). Tăng rất nhỏ (+0,05 COMET IWSLT, +0,11
  PhoMT), dưới ngưỡng +0,1 đặt trước cho văn nói, và loss khi train gần như không giảm thêm (~2,9). → **Không chấm test, giữ N1.**
  Kết luận giống E8: cả Marian lẫn NLLB đều đã gần bão hoà với dữ liệu này; train lâu hơn không phải là hướng cải thiện tiếp.

### 7.6 Dịch có ngữ cảnh câu trước có giúp không? (E9, khối "Context Manager" trong sơ đồ báo cáo)

**Câu hỏi:** app dịch từng câu riêng lẻ, nên xưng hô và đại từ dễ không nhất quán giữa các câu ("anh"/"bạn"/"các bạn"). Đưa câu
trước vào làm ngữ cảnh có giúp không?
**Thí nghiệm:** như E7, thêm bản IWSLT có ngữ cảnh "câu trước ||| câu hiện tại" (131.062 cặp, đích chỉ là câu hiện tại) vào dữ liệu
train, cùng 10.000 bước; chấm dev cả khi có và không có ngữ cảnh.

| model | IWSLT dev COMET | PhoMT dev COMET |
|---|---|---|
| E7 (không ngữ cảnh) | 84,05 | 83,67 |
| E9 dịch **có** ngữ cảnh | 84,03 | 82,73* |
| E9 dịch **không** ngữ cảnh | 83,99 | |

(*) PhoMT dev là 1.500 câu lấy ngẫu nhiên, "câu trước" không liên quan tới câu hiện tại nên chỉ thêm nhiễu; chỉ số IWSLT (các câu
nối tiếp trong cùng bài nói) mới có ý nghĩa.

**Kết quả: không có lợi** (−0,02 COMET, trong mức dao động). **Giải thích:** (1) COMET và BLEU chấm **từng câu riêng lẻ**, không đo
được sự nhất quán **giữa** các câu, vốn là thứ ngữ cảnh giúp; muốn thấy tác dụng cần bộ kiểm tra riêng về đại từ/xưng hô (ví dụ
đếm số lần đổi cách xưng hô trong một bài); (2) cách ghép đơn giản bằng "|||" có thể chưa đủ để model 75M tham số học dùng ngữ cảnh.
**Quyết định:** không đưa vào app; ghi lại là hướng phát triển cần bộ đo phù hợp hơn.

## 8. Quyết định cuối: chỉ dùng Marian (app nhỏ, bật suốt ngày)

**Yêu cầu sản phẩm:** đây là một app nhỏ, người dùng bật thường trực để dịch bất cứ lúc nào, nên model phải nhẹ (ít RAM, ít CPU,
khởi động nhanh). Vì vậy **bỏ NLLB-600M khỏi app, cả ba pipeline chỉ dùng Marian** (bản finetune E7). NLLB vẫn được giữ trong báo
cáo (mục 2.3, N1, N2) như một thí nghiệm so sánh: nó cho biết bỏ NLLB thì mất bao nhiêu chất lượng.

### 8.1 Cái giá của NLLB so với Marian (đo trên máy thử nghiệm)

| | Marian (E7) | NLLB-600M (N1) | NLLB / Marian |
|---|---|---|---|
| số tham số | 75 triệu | 600 triệu | ×8 |
| dung lượng model INT8 | 75 MB | 636 MB | ×8,5 |
| dịch 1.553 câu IWSLT dev (CPU, beam 4) | 81 s (0,05 s/câu) | 328 s (0,21 s/câu) | ×4 |
| Pipeline B: thời gian dịch / tổng mỗi ảnh (p50) | 72 / 357 ms | 576 / 858 ms | ×8 / ×2,4 |
| Pipeline C: RTF (thời gian xử lý / độ dài video) | 0,24 | 0,31 | ×1,3 |
| Pipeline A: dịch bản chốt realtime | được | **không theo kịp** (trễ tới 56 s, A5) | |

### 8.2 Điểm mạnh của Marian khi CHƯA train

1. **Nhỏ và nhanh** (bảng trên): chạy tốt trên CPU, phù hợp app thường trực.
2. **Có token đích `>>vie<<` là đã rất mạnh:** IWSLT dev COMET **83,98**, nhỉnh hơn cả NLLB-600M gốc chưa train (83,66). Trên văn nói
   TED, Marian gốc đúng cách dùng không thua model lớn gấp 8 lần.
3. **Chép nguyên tên riêng quen thuộc** (Twitter, Google, Paris...): đặc điểm này được dùng làm "chỗ giữ" cho thuật ngữ trong Glossary.

Điểm yếu của Marian gốc (phát hiện qua đo): (a) **rất kém với câu không dấu câu, viết thường** (đúng dạng chữ do nhận dạng giọng
nói tạo ra): IWSLT dev nhiễu BLEU chỉ **11,48**; (b) kém văn viết: PhoMT dev BLEU 33,63 (có token); (c) hay bỏ ý (1,5% câu) và hay
"dịch" cả tên riêng lạ (2,6% câu).

### 8.3 Điểm mạnh của Marian SAU khi train (E7)

| | Marian gốc + token | **Marian E7** | thay đổi |
|---|---|---|---|
| IWSLT dev nhiễu ASR, BLEU* | 11,48 | **29,33** | **×2,6**: chịu được chữ thiếu dấu câu |
| IWSLT dev COMET | 83,98 | **84,05** | +0,07 |
| PhoMT dev BLEU / COMET | 33,63 / 83,17 | **37,35 / 83,67** | +3,72 / +0,50 |
| IWSLT test BLEU / chrF++ / COMET | 36,79 / 54,58 / 86,18 | **37,49 / 55,46 / 86,60** | +0,70 / +0,88 / +0,42 |
| PhoMT test BLEU / chrF++ / COMET | 33,68 / 51,71 / 83,69 | **36,22 / 54,04 / 84,18** | +2,54 / +2,33 / +0,49 |
| câu bị bỏ ý (IWSLT dev) | 1,5% | **0,6%** | −60% |
| dung lượng, tốc độ | 72 MB | 75 MB | không đổi |

(*) Dòng này đo trên dev nhiễu ở chuỗi E0–E6 (không token): Marian gốc E0 so với E6 (cùng dữ liệu train với E7, E7 thêm token).

**Tóm lại:** finetune giữ nguyên độ nhẹ của Marian, cải thiện rõ nhất ở chỗ app cần: **chịu được đầu vào lỗi từ nhận dạng giọng
nói/OCR** (BLEU ×2,6 trên câu nhiễu), văn viết (+2,5 BLEU test), bớt bỏ ý; văn nói sạch chỉ nhích nhẹ vì Marian gốc vốn đã tốt.
**Khoảng cách còn lại so với NLLB** (COMET, test): IWSLT 86,60 so với 86,78 (−0,18), PhoMT 84,18 so với 85,13 (−0,95). Đổi lại nhẹ
hơn 8 lần, nhanh hơn 4–8 lần.

### 8.4 Cấu hình tối ưu từng pipeline khi chỉ dùng Marian

| pipeline | cấu hình chọn | kết quả trên test (Marian E7) | so với ban đầu |
|---|---|---|---|
| **B** (ảnh, màn hình, camera) | PP-OCRv4 det + **en_PP-OCRv5 rec**, **phóng ảnh tự động** khi chữ < 22 px, gom dòng thành đoạn, chuẩn hoá chữ VIẾT HOA, bộ nhớ bản dịch, Marian E7 + token, beam 4 | ảnh thường: BLEU **36,09**, COMET 85,79, 357 ms/ảnh; ảnh khó: BLEU **32,26**, COMET **81,04**, OCR WER 10,72%, 419 ms/ảnh | ảnh thường BLEU 34,20 → 36,09 (+1,89); ảnh khó BLEU 29,82 → 32,26 (+2,44), OCR WER 13,15 → 10,72% |
| **C** (video tải lên) | Whisper small.en (beam 5, **dùng câu trước làm ngữ cảnh**), câu ≤ 28 từ, Marian E7 + **token `>>vie<<`**, beam 4 | WER 4,43%, BLEU câu **30,80**, chrF++ 50,29, COMET **82,09**, BLEU bài 34,59, lệch đầu câu p90 440 ms, RTF 0,24 | BLEU 27,22 → 30,80 (+3,58), COMET 77,80 → 82,09 (**+4,29**), lệch thời gian p90 680 → 440 ms |
| **A** (giọng nói trực tiếp) | xem 8.5 (hai mức: chất lượng / nhẹ) | | |

Phần lớn cải thiện của C đến từ **cấu hình** (token đích + ngữ cảnh Whisper: +4,14 COMET), finetune Marian thêm +0,15. Của B chia đều
cho OCR (phóng ảnh tự động) và model dịch.

**Model Whisper của C:** chỉ giữ **small.en** (464 MB, mặc định) và cho chọn thêm **base.en** (~140 MB, tải khi cần) cho máy yếu.
Đã xoá large-v3 (2,9 GB) và medium.en (1,5 GB) khỏi app: thí nghiệm C2 cho thấy medium.en không tốt hơn small.en trên PhoST dev
mà chậm gấp 2–3 lần trên CPU; large-v3 còn chậm hơn nữa. Tiết kiệm 4,4 GB ổ đĩa.

### 8.5 Pipeline A: chọn giữa chất lượng và độ nhẹ

_Đang đo cấu hình nhẹ (Zipformer 20M) trên PhoST test; điền khi có số._

## 9. Nhật ký

- 2026-12-07: hợp nhất A + C vào một repo; hoàn thiện A (mục 5.1); làm B (mục 4).
- 2026-12-08: tải PhoST, FLEURS, Zipformer lớn, NLLB-600M; cắt clip PhoST; baseline C trên PhoST test (mục 3.1);
  bắt đầu chuỗi finetune E1 → E6 (mục 2).
- 2026-12-09 đêm: chuỗi Marian E1 → E6 và chấm test xong (03:00); các loạt thí nghiệm A, B, C trên dev; NLLB N1 (sau 3 lần sửa
  lỗi, mục 2.3) xong 06:04; phát hiện lỗi đo của A (mục 5.4) và chạy lại có kiểm soát.
- 2026-12-09 ~07:22 → 10:57: máy ngủ rồi khởi động lại, mọi tiến trình nền dừng giữa chừng (N1 đang chấm PhoMT test, A "giữa" đang
  chạy). Không mất kết quả đã ghi; các script tự bỏ qua bước đã xong nên chạy lại từ 11:20.
- 2026-12-09 chiều: triển khai E7 (A), N1 (B, C); đo trước/sau trên test cho cả ba pipeline (mục 6); vòng tối ưu thứ hai theo câu hỏi
  từ kết quả: beam, phân tích lỗi, giữ tên riêng, sửa lỗi điểm dev trong Trainer, E8, E9, N2 (mục 7). Xong 18:54.
