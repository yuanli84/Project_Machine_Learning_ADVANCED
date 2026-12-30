# Báo cáo đề tài nhóm 11: Xây dựng ứng dụng dịch ngôn ngữ thời gian thực

<div class="cover-nop">
<div class="t1">Báo cáo đề tài nhóm 11:</div>
<div class="t2">Xây dựng ứng dụng dịch ngôn ngữ thời gian thực</div>
<div>Dịch Anh → Việt cho giọng nói, hình ảnh và video, chạy trên máy cá nhân</div>
<img class="logo" src="hinh_nop/logo_dhxd.png" alt="">
<table>
<tr><th>Thành viên nhóm</th><th>MSSV</th></tr>
<tr><td></td><td></td></tr>
<tr><td></td><td></td></tr>
<tr><td></td><td></td></tr>
<tr><td></td><td></td></tr>
</table>
<table>
<tr><th>Thành viên nhóm</th><th>Hoạt động trong nhóm</th></tr>
<tr><td></td><td></td></tr>
<tr><td></td><td></td></tr>
<tr><td></td><td></td></tr>
<tr><td></td><td></td></tr>
</table>
<div class="gv">Giáo viên hướng dẫn: </div>
</div>

<div class="abstract"><b>Tóm tắt.</b> Nhóm xây dựng một ứng dụng desktop dịch tiếng Anh sang tiếng Việt chạy hoàn toàn trên máy cá nhân bằng CPU, gồm ba
pipeline dùng chung một lõi dịch Marian (75 MB): pipeline B dịch chữ trong ảnh, pipeline C dịch video và pipeline A dịch giọng nói trực tiếp. Mỗi
pipeline được tối ưu bằng các thực nghiệm có kiểm soát, trên cả dữ liệu công khai lẫn dữ liệu nhóm tự xây dựng. Trên tập test, BLEU của B với ảnh khó
tăng từ 29,82 lên 32,26, còn COMET của C tăng từ 77,80 lên 82,09. Pipeline A tốn nhiều công sức nhất: nhóm phải sửa lại cách ngắt câu và cách dùng VAD,
làm cho bản dịch tạm không bị nhảy, và thêm một lượt Whisper nghe lại từng câu. Để xử lý giọng không chuẩn, nhóm tự xây một bộ dữ liệu TED chia theo
giọng người nói, rồi dùng nó để thêm bước tự cân bằng âm lượng và finetune Zipformer. Nhờ đó WER nhận dạng realtime theo giọng giảm từ 21,66% xuống
16,51% (dev v2), riêng giọng Việt giảm từ 22,66% xuống 14,14%; bản cuối C5c, train thêm giọng Trung Đông, Philippines, Ấn, đạt 19,51% trên test v3
(C4: 20,91%).</div>

## 1. Giới thiệu và kiến trúc

Khi xem video, họp trực tuyến hay đọc tài liệu tiếng Anh, người dùng thường cần bản dịch tiếng Việt ngay lúc đó. Ứng dụng của nhóm chạy cục bộ nên không
phải gửi dữ liệu ra ngoài và không cần mạng. Vì ứng dụng được bật thường trực, hai yêu cầu quan trọng nhất là phải nhẹ (chạy bằng CPU, ít RAM) và có độ
trễ thấp.

Giao diện viết bằng Electron + React, gọi xuống backend ASP.NET Core. Mỗi pipeline chạy thành một tiến trình Python riêng, và cả ba dùng chung lõi dịch
Marian đã finetune (bản E7, chạy bằng CTranslate2 INT8). Mã nguồn và nhật ký thực nghiệm đầy đủ nằm trong repo
github.com/yuanli84/Project_Machine_Learning_ADVANCED.

Nhóm đóng gói ứng dụng thành một thư mục chạy ngay (khoảng 1,5 GB, kèm sẵn Python và model), không cần cài gì thêm. Khi đưa cho người khác dùng thử,
nhóm phát hiện một lỗi mà máy phát triển không bao giờ gặp: nếu đặt app trong thư mục có dấu tiếng Việt, cả ba engine đều không mở được model. Nguyên
nhân là các thư viện C++ hiểu đường dẫn theo bảng mã của Windows, còn máy phát triển lại bật sẵn chế độ UTF-8. Nhóm sửa bằng cách đổi thư mục model
sang đường dẫn chỉ gồm chữ không dấu. Ngoài ra nhóm thêm phần kiểm tra file model khi khởi động, ghi log ra file, tự chọn port khi port mặc định bị
chiếm, và nút khởi động lại từng engine.

| Pipeline | Đầu vào | Các bước chính | Hiển thị |
|---|---|---|---|
| B | Ảnh, màn hình, phụ đề cứng | OCR (PP-OCR) → gom dòng → Marian | Tab dịch ảnh, overlay |
| C | Video tải lên | Whisper small.en → gom câu → Marian | Trình xem kiểu karaoke, file .srt |
| A | Âm thanh đang phát trên máy | VAD → Zipformer → dấu câu → tách câu → bản tạm; Whisper → bản chốt | Phụ đề trong suốt nổi trên màn hình |

Trong suốt quá trình làm, nhóm giữ bốn quy tắc: chỉ chỉnh tham số trên tập dev, còn tập test chỉ chạy cho cấu hình đầu và cấu hình cuối; mỗi lần chỉ
đổi một yếu tố; ngưỡng để giữ hay bỏ một thay đổi được đặt trước khi chạy; và luôn đo đúng điều kiện triển khai (INT8, CPU). Chất lượng dịch được đo
bằng COMET là chính, kèm BLEU và chrF++; nhận dạng giọng nói và nhận dạng chữ đo bằng WER.

## 2. Dữ liệu: nguồn, xử lý và mục đích sử dụng

### 2.1 Tổng quan

Bảng dưới tóm tắt các bộ dữ liệu nhóm dùng, mỗi bộ phục vụ pipeline nào.

| Bộ dữ liệu | Nguồn | Xử lý | Dùng để | Pipeline |
|---|---|---|---|---|
| IWSLT'15 En–Vi | Phụ đề TED có bản dịch, công khai | Xoá 4.353 cặp train trùng dev/test | Train và đo lõi dịch (dev tst2012, test tst2013) | A, B, C |
| PhoMT | Văn bản song ngữ, công khai | Lấy 500 nghìn cặp làm train | Train lõi dịch (văn viết) | A, B, C |
| PhoST | Bài TED có âm thanh và bản dịch, công khai | Cắt mỗi bài ≤ 3 phút; dev 31 bài, test 28 bài | Đo nhận dạng và dịch trên giọng thật | A, C |
| Ảnh phụ đề cứng | Nhóm tự sinh | Vẽ câu IWSLT lên khung video (16 font, cỡ 18–48 px, nén JPEG); có thêm bộ khó với chữ nhỏ, mờ | Đo OCR và dịch ảnh | B |
| TED theo giọng | Nhóm tự xây dựng từ YouTube | Xem mục 2.2 | Đo và cải thiện nhận dạng theo từng giọng | A |

Bộ ảnh cho pipeline B phải tự sinh vì hiện chưa có bộ công khai nào gồm ảnh chữ tiếng Anh kèm bản dịch tiếng Việt. Trong lúc xem lại ảnh mẫu, nhóm
phát hiện một số khung nền lấy từ video đã có sẵn phụ đề thật mà đáp án không có, nên OCR đọc đúng vẫn bị chấm là sai. Nhóm xử lý bằng cách cho chính OCR
quét trước các khung nền và bỏ những khung có chữ (13/24 khung bị loại), sau đó tạo lại toàn bộ: dev 100 ảnh, test 200 ảnh, dev khó 150 ảnh và test khó
200 ảnh.

### 2.2 Bộ dữ liệu TED theo giọng

Khi dùng thử, nhóm thấy ứng dụng dịch tốt với giọng chuẩn nhưng kém hẳn với giọng không chuẩn. Tuy vậy các bộ dữ liệu công khai đều không ghi người
nói thuộc giọng nào, nên không có cách đo được vấn đề này. Vì thế nhóm tự xây một bộ dữ liệu chia theo giọng.

Nhóm chỉ lấy video TED và TEDx có phụ đề tiếng Anh do người làm, tìm theo từ khoá riêng cho từng giọng (Việt, Nhật, Hàn, Trung, Ấn, châu Phi, Ý...).
Mỗi video được cho Whisper nghe thử 90 giây và so với phụ đề để loại những video thực ra nói tiếng bản xứ. Sau đó nhóm tải âm thanh 16 kHz, ghép các dòng
phụ đề thành câu có mốc thời gian, bỏ những bài trùng với các tập đánh giá cũ (IWSLT, PhoST), rồi chia tập theo bài để một người nói không nằm ở cả
train lẫn test.

Bước người nghe kiểm chứng là không thể bỏ. Ở vòng đầu, đoán giọng theo từ khoá chỉ đúng 62% (46/74 bài), và phần lớn bài đoán sai hoá ra là người Mỹ.
Nhóm có thử một model tự động nhận diện giọng (CommonAccent), nhưng model này sai cả ở những bài biết chắc nhãn. Vì vậy mọi bài đều được nghe lại
khoảng 10 giây để xác nhận, tổng cộng 402 bài (Hình 1).

![Hình 1. Tỉ lệ máy đoán đúng giọng theo từ khoá, theo kết quả người nghe xác nhận.](hinh_nop/11_xac_nhan_giong.png)

Riêng giọng Việt, rất ít video có phụ đề tiếng Anh do người làm, nên nhóm dùng thêm pseudo-labeling (tự gán nhãn). Whisper large-v3 chép lời cho các
video chỉ có phụ đề tự động của YouTube; nhóm chỉ giữ những đoạn mà lời chép lệch không quá 20% so với phụ đề tự động, tức là hai hệ thống độc lập
cùng nghe ra gần như một lời, và bỏ những đoạn có cụm từ lặp lại. Kiểm tra trên 12 bài có phụ đề người làm cho thấy bộ lọc loại được 58/62 đoạn bị
vòng lặp chữ, và lỗi nghe nhầm trên các đoạn được giữ chỉ còn 2,90%. Nhãn tự sinh chỉ được dùng cho tập train; dev và test luôn là phụ đề người làm. Sau đó nhóm dùng cùng cách này cho 10 video giọng Ấn chọn tay (cả 10 chỉ có
phụ đề tự động): từ khoảng 7,5 giờ âm thanh giữ được 25,8 phút. Dữ liệu được xếp theo giọng: `accent_<giọng>/phu_de_nguoi` và `accent_<giọng>/nhan_whisper`.
Train lại Zipformer với phần này (C4i: giọng Ấn từ 27,7 lên 45,8 phút) không cải thiện: WER giọng Ấn trên dev 19,31% → 19,47%, chung 16,51% → 16,74%,
đều trong mức dao động giữa hai lần train. Lý do có thể là lượng thêm quá ít, và bộ lọc đồng thuận chỉ giữ đoạn dễ nghe. App giữ C4 (sau đó thay bằng C5c, xem mục 6.5).

Cuối cùng bộ dữ liệu có 161 bài phụ đề người làm (30,5 giờ) và 114 bài nhãn Whisper (1,6 giờ). Sau khi bỏ các câu có phụ đề lệch với lời nói, tập
train dùng để finetune còn 20,8 giờ.

## 3. Lõi dịch dùng chung: Marian finetune

Nhóm finetune model `Helsinki-NLP/opus-mt-en-vi` trên IWSLT và PhoMT. Vì chữ đưa vào lõi dịch trong ứng dụng luôn do máy nhận dạng ra, 30% câu train
được thêm nhiễu giống đầu ra ASR/OCR (viết thường, bỏ dấu câu).

Một điều nhóm phát hiện ra là Marian gốc cần có token `>>vie<<` ở đầu câu: chỉ thêm token này, không cần train gì, đã tăng 3,5 BLEU. Do đó mốc để so
sánh phải là Marian gốc có token, và model cuối (E7) cũng được train kèm token như lúc chạy thật.

| Tập test | Marian gốc + token | E7 |
|---|---|---|
| IWSLT tst2013 BLEU / COMET | 36,79 / 86,18 | 37,49 / 86,60 |
| PhoMT test BLEU / COMET | 33,68 / 83,69 | 36,22 / 84,18 |
| Câu không dấu câu (dev), BLEU | 11,48 | 29,33 |

Qua các thử nghiệm khác (lọc câu theo độ dài, tăng learning rate, train lâu gấp đôi, dịch kèm câu trước, thử model NLLB-600M), nhóm thấy E7 là lựa chọn
phù hợp nhất cho ứng dụng. NLLB chỉ hơn E7 dưới 1 điểm COMET nhưng nặng gấp 8,5 lần (636 so với 75 MB) và chậm gấp 4 lần. Bảng thuật ngữ (glossary)
ban đầu thậm chí còn làm bản dịch kém đi (chrF++ từ 55,58 xuống 55,12), vì cách thay thuật ngữ làm méo câu nguồn. Sau khi đổi sang cách "dịch bình
thường trước, chỉ áp thuật ngữ khi bản dịch thiếu" và bỏ 70 mục có hại, glossary không còn gây hại nữa (55,90).

Sau đó nhóm tách glossary thành một bảng **chung** luôn bật (tên người, địa danh, thương hiệu; 907 mục) và **38 bảng theo chủ đề** (bóng đá, bóng
rổ, F1, LMHT, chứng khoán, y tế...). Người dùng gõ ngữ cảnh vào khung "Bạn đang xem gì?", app dò từ khoá và tên riêng trước, không khớp thì dùng model
embedding MiniLM đa ngôn ngữ (INT8, 113 MB) để bật chủ đề phù hợp. Mọi bảng chủ đề đều phải đạt 5 yêu cầu đặt trước, trong đó có yêu cầu không làm
giảm chrF++ trên câu PhoMT thật. Trên tập câu thử giữ kín, bộ chọn đúng 65/73 câu và không bật nhầm câu đời thường nào (0/14). Lần đo giữ kín đầu
tiên chỉ đúng 54% vì câu thật hay chỉ nhắc tên riêng; bổ sung 396 tên riêng thì cải thiện rõ. Bật chủ đề làm câu có thuật ngữ dịch chậm thêm khoảng
60 ms (105 → 164 ms/câu), câu không có thuật ngữ thì gần như không đổi.

## 4. Pipeline B: dịch chữ trong ảnh

Pipeline B dò vùng có chữ bằng PP-OCRv4, đọc chữ, gom các dòng thành đoạn, chuẩn hoá chữ viết hoa rồi đưa sang Marian. Nhóm gặp bốn vấn đề chính.

Vấn đề đầu tiên là OCR đọc dính chữ: model đọc chữ mặc định được train cho tiếng Trung nên bỏ mất dấu cách giữa các từ tiếng Anh ("thekey"), WER lên
tới 31,5%. Đổi sang model tiếng Anh en_PP-OCRv5 thì WER chỉ còn 1,8%. Vấn đề thứ hai là bộ đo ban đầu quá dễ, mọi tham số đều cho cùng một kết quả, nên
nhóm phải tạo thêm bộ ảnh khó. Trên bộ khó, một tham số vốn tốt ở bộ dễ (nới rộng khung chữ) lại làm giảm 1,69 BLEU. Vấn đề thứ ba là chữ nhỏ bị đọc
sai. Nhóm đã thử đổi cỡ ảnh, đổi ngưỡng dò chữ, phóng ảnh ×1,5 và ×2 cho mọi ảnh, và thấy cách tốt nhất là phóng ảnh tự động, chỉ khi chữ cao dưới
22 px: BLEU cao nhất mà chỉ chậm thêm 81 ms ở trung vị. Vấn đề cuối là chữ viết hoa toàn bộ, thứ Marian dịch rất kém; chuẩn hoá chữ hoa trước khi dịch
giúp BLEU của các câu này tăng từ 13,5 lên 25,9.

| Test B | Ban đầu | Sau tối ưu |
|---|---|---|
| Ảnh khó: OCR WER / BLEU | 13,15% / 29,82 | 10,72% / 32,26 |
| Ảnh thường: BLEU / COMET | 34,20 / 85,29 | 36,09 / 85,79 |

## 5. Pipeline C: dịch video

Pipeline C cho Whisper small.en chép lời cả video kèm thời gian từng từ, gom các từ thành câu (tối đa 28 từ), dịch bằng Marian rồi xuất phụ đề.

Khi đo hệ thống ban đầu, nhóm thấy WER của Whisper chỉ 4,4%, và BLEU tính trên cả bài (30,87) gần như bằng "trần" khi dịch thẳng lời chép mẫu
(30,79). Nói cách khác, lỗi nhận dạng gần như không làm mất điểm dịch, nên khâu cần cải thiện ở C là dịch chứ không phải nhận dạng.

Nhóm thử dùng Whisper medium.en lớn hơn nhưng không tốt hơn mà chậm gấp 2–3 lần, và thử giới hạn câu 20 hoặc 40 từ thì kết quả kém hơn hoặc không rõ
ràng. Hai thay đổi được giữ lại là cho Whisper dùng câu trước làm ngữ cảnh, giúp mốc thời gian phụ đề chính xác hơn (độ lệch đầu câu p90 giảm từ 938
xuống 645 ms trên dev), và thêm token `>>vie<<` cùng lõi dịch E7.

| Test C (PhoST, 28 bài) | Ban đầu | Sau tối ưu |
|---|---|---|
| BLEU / COMET | 27,22 / 77,80 | 30,80 / 82,09 |

## 6. Pipeline A: dịch giọng nói trực tiếp

Đây là pipeline khó nhất, vì ứng dụng phải vừa nghe, vừa ngắt câu, vừa dịch trong lúc người nói vẫn đang nói, và tất cả chạy trên CPU.

### 6.1 Kiến trúc hai lượt

```
âm thanh ─┬─► Zipformer (ra chữ liên tục) ─► đặt dấu câu ─► tách câu ─┬─► BẢN TẠM (~0,1 s)
          │                                                         │    Marian beam 1, khoá phần ổn định
          └─► Silero VAD (báo "người nói vừa dừng")                 └─► BẢN CHỐT (~2 s)
                                                                         Whisper nghe lại câu → Marian beam 4
```

Zipformer nhận dạng nhanh nhưng sai nhiều, nên được dùng cho bản tạm để người xem thấy chữ gần như ngay lập tức. Whisper chính xác hơn nhưng chậm, nên
được dùng để nghe lại từng câu và tạo bản chốt thay cho bản tạm.

### 6.2 Vấn đề ngắt câu và VAD

Ở phiên bản đầu, hệ thống dùng VAD (phát hiện tiếng nói) để ngắt câu, và mỗi khi gặp khoảng lặng lại khởi động lại luồng nhận dạng. Cách làm này gây
ra hai lỗi đầu trong bảng dưới; lỗi thứ ba (bản tạm bị nhảy) đến từ việc bản tạm được dịch lại liên tục.

| Vấn đề | Nguyên nhân | Cách giải quyết |
|---|---|---|
| Không ngắt được câu khi người nói nói liên tục; câu dài tới 40 từ rồi bị cắt cứng | Chỉ ngắt khi VAD thấy im lặng, trong khi chữ Zipformer không có dấu chấm | Thêm model đặt dấu câu (7 MB). Bộ tách câu chốt câu ở dấu kết câu khi đã nghe thêm 2 từ sau nó; câu dài quá 24 từ thì cắt ở dấu phẩy, rồi trước từ nối ("and", "but"), cuối cùng mới cắt cứng |
| Mất vài từ đầu mỗi câu ("then you can start with" → "t with") | VAD vừa reset báo bắt đầu nói muộn; Zipformer bỏ khoảng 1 s đầu của mỗi luồng mới | Cho luồng nhận dạng chạy liên tục, không cắt theo VAD. VAD chỉ còn là tín hiệu "vừa dừng" để chốt câu. Luồng mới được mồi bằng 1 s im lặng |
| Bản dịch tạm nhảy liên tục | Mỗi lần dịch lại, phần đầu bản dịch bị thay đổi | Chỉ khoá phần trùng nhau qua 2 bản dịch liên tiếp, và ép bản dịch mới bắt đầu bằng phần đã khoá. Số ký tự đã khoá bị rút lại giảm từ 14,5 xuống 0 trên 100 ký tự |

Thử trên một đoạn giọng đọc máy dài 33 giây: khi chỉ dùng VAD, mọi câu đều phải cắt ở từ nối, cắt cứng hoặc ở khoảng lặng; khi có thêm dấu câu, 5/10 câu
được tách đúng ở dấu kết câu.

Nhóm cũng quét các ngưỡng của VAD (độ nhạy, thời gian lặng và thời gian nói tối thiểu) trên 5 bài PhoST dev. Không cấu hình nào tốt hơn mặc định ở cả
WER lẫn BLEU, chênh lệch đều dưới 0,4 BLEU, nên app giữ ngưỡng mặc định của Silero.

### 6.3 Lượt hai Whisper và độ trễ

Nếu tắt Whisper, WER của câu chốt tăng từ 5,2% lên 17,0% và BLEU giảm 4,25, nên lượt nghe lại là bắt buộc. Qua các thử nghiệm, cấu hình nhóm chọn là
Whisper small.en với beam 3, đệm thêm 0,4 s ở mỗi bên câu và chỉ giữ những từ nằm trong câu. Những phương án bị bỏ gồm: đệm 0,8 s (lẫn từ của câu bên
cạnh), đưa câu trước làm gợi ý cho Whisper (Whisper bỏ từ và bịa chữ), cho Whisper chạy sớm (chỉ nhanh hơn 3% ở trung vị mà còn chậm hơn ở p95), và
dịch bản chốt bằng NLLB (quá chậm, có câu trễ tới 56 s).

| Test A (5 bài PhoST, chạy thời gian thực) | Ban đầu | Sau tối ưu |
|---|---|---|
| WER câu chốt / bản tạm | 5,14% / 19,22% | 4,68% / 17,66% |
| BLEU cả bài | 34,49 | 35,73 |
| Bản tạm hiện sau (p50) | 59 ms | 80 ms |
| Bản chốt hiện sau (p50 / p95) | 1,72 / 2,67 s | 2,22 / 6,00 s |

Trong bảng, p50 là trung vị, còn p95 là mức mà 95% số câu nhanh hơn. Chất lượng tăng lên, nhưng với 5% câu chậm nhất thì bản chốt đến muộn hơn, do model
lớn hơn làm CPU nặng hơn. Bản tạm vẫn hiện trong vòng 0,2 s.

### 6.4 Bản tạm kém ở đâu: khâu nghe hay khâu dịch?

Để biết bản tạm kém do đâu, nhóm so ba phiên bản của mỗi câu (3 bài PhoST, 112 câu):

| So sánh (chrF++) | Điểm | Nguồn lỗi được tách ra |
|---|---|---|
| Bản tạm với bản chốt | 58,8 | Tổng |
| Bản tạm với bản dịch cả câu từ cùng chữ Zipformer | 69,9 | Dịch khi câu còn dở dang |
| Bản dịch cả câu từ chữ Zipformer với bản chốt | 71,5 | Zipformer nghe sai |

Hai nguồn lỗi có cỡ gần như nhau. Nhóm đã thử dạy Marian dịch câu dở dang bằng cách thêm các cặp "đầu câu → đầu bản dịch" vào dữ liệu train, nhưng độ
chính xác chỉ tăng 0,68 ở mức nghe 25% câu, thấp hơn ngưỡng +1 đặt ra từ trước, nên nhóm bỏ hướng này. Thêm vào đó, trên chữ sạch thì bản tạm tốt dần
khi nghe thêm (70,6 lên 89,2), còn trên giọng thật thì gần như đứng yên (56,4 lên 60,2). Từ đó nhóm kết luận chỗ cần sửa là nhận dạng của Zipformer,
đặc biệt với giọng không chuẩn.

### 6.5 Giọng không chuẩn: tự cân bằng âm lượng và finetune Zipformer

Đo trên bộ TED theo giọng ở mục 2.2, Zipformer có WER 26,47%, riêng giọng Nhật lên tới 82,53%.

Khi phân tích kỹ, nhóm thấy giọng Nhật sai nhiều không phải vì giọng. Bài dev giọng Nhật có âm lượng nhỏ hơn trung vị của bộ dữ liệu khoảng 8 lần (RMS
0,0095), khiến Zipformer gần như không ra chữ (lỗi xoá 70%). Nhóm thêm bước tự cân bằng âm lượng (AGC): khuếch đại phần lời nói (hệ số 1–20, chỉ tính
trên đoạn có tiếng) về mức trung vị 0,07. Kết quả là WER giảm từ 26,47% xuống 21,94%, giọng Nhật từ 82,53% xuống 33,43% (Hình 2).

![Hình 2. 8 giây của bài dev giọng Nhật trước và sau khi tự cân bằng âm lượng.](hinh_nop/13_agc_minh_hoa.png)

Model Zipformer gốc chỉ được train trên LibriSpeech, tức giọng người Mỹ đọc sách. Nhóm finetune nó từ checkpoint PyTorch bằng icefall trên GPU RTX 4060,
với learning rate 0,002, chọn epoch có loss dev thấp nhất, rồi xuất lại ra INT8 cùng kích thước 68 MB. Lần finetune C3 dùng 4,0 giờ dữ liệu; lần C4 giữ
nguyên công thức, chỉ tăng dữ liệu lên 20,8 giờ.

| WER %, dev theo giọng (1.392 câu) | Gốc + AGC | C3 (4,0 giờ) | C4 (20,8 giờ) |
|---|---|---|---|
| Chung | 21,66 | 18,73 | 16,51 |
| Việt / Hàn / Nhật | 22,66 / 28,22 / 26,44 | 18,75 / 21,31 / 22,70 | 14,14 / 16,00 / 18,22 |
| PhoST dev (giọng chuẩn) | 15,42 (gốc) | 14,59 | 14,76 |

![Hình 3. WER theo giọng trên dev của Zipformer gốc + AGC, C3 và C4.](hinh_nop/18_C4_so_sanh.png)

Thêm dữ liệu giúp WER giảm ở 8/9 giọng, giảm mạnh nhất ở những giọng có nhiều dữ liệu, và model không quên giọng chuẩn (PhoST 14,76% so với 15,42% của
bản gốc). Khi đối chiếu tên người nói, nhóm phát hiện một bài dev giọng Việt có cùng người nói với 2 bài trong tập train. Bỏ bài đó ra thì C4 vẫn tốt
hơn C3 (16,79% so với 18,67%), nên nhóm đưa C4 vào ứng dụng.

Sau đó nhóm dựng dev v3 / test v3 nhiều người nói hơn (dev 18 bài, test 25 bài; mỗi người nói chỉ nằm ở một tập) và thêm dữ liệu train cho
Trung Đông, Philippines, Ấn (lần C5). Không giới hạn số phút (C5a) thì giọng Trung Đông (676 phút) lấn át; giới hạn mỗi giọng 300 phút (C5b) tốt hơn
nhưng làm giọng Việt kém đi 2 điểm vì bị cắt từ 523 xuống 300 phút. Bản **C5c** giới hạn 300 phút trừ giọng Việt (30,3 giờ) là tốt nhất trên dev và được
đưa vào ứng dụng. Test v3 chỉ chạy một lần cho bản này:

| WER % | dev v3 | dev v2 | PhoST | test v3 | test v3: Việt / Ấn / Trung Đông / Philippines |
|---|---|---|---|---|---|
| C4 | 20,93 | 16,51 | 14,76 | 20,91 | 12,75 / 29,38 / 17,57 / 18,44 |
| C5c | **19,89** | **15,77** | **14,35** | **19,51** | **12,37 / 26,45 / 15,87 / 14,47** |

Trên test v3, C5c tốt hơn C4 ở 10/13 giọng; Anh, Ý, Mỹ Latin kém 0,5–0,6 điểm, trong mức dao động giữa các lần train (khoảng ±1,5 điểm mỗi giọng).

Với bản chốt, nhóm cũng thử finetune Whisper base.en bằng LoRA, nhằm cho bản chốt đến nhanh gấp đôi. Sau 6 lần thử, nhóm tìm ra nguyên nhân khiến
Whisper bị lặp chữ: những mẩu lời thiếu nhãn ở mép đoạn train, cộng với việc sửa phần sinh chữ (decoder). Tuy nhiên cấu hình đúng cũng chỉ ngang bản gốc
(14,63% so với 14,37%). Khi chạy lại trên khoảng 20 giờ dữ liệu mở rộng, vòng lặp quay lại (WER 80%). Giới hạn lại cỡ dữ liệu như cũ thì
gần hết lặp nhưng còn 18,65%, kém base.en gốc (13,95%). Vậy với cách chỉ sửa encoder, lượng sửa phải nhỏ, và sửa nhỏ thì chưa vượt được bản gốc.
Nhóm dừng hướng này; bản chốt vẫn dùng Whisper small.en gốc.

## 7. Kết luận và những chỗ cần cải thiện

Nhóm đã xây dựng được ứng dụng dịch chạy cục bộ trên CPU với ba pipeline. Pipeline B và C cải thiện rõ trên tập test, chủ yếu nhờ tìm và sửa đúng khâu
yếu: model OCR, cách chuẩn hoá chữ và lõi dịch. Pipeline A được sửa cả về kiến trúc (ngắt câu, cách dùng VAD, ổn định bản tạm) lẫn về dữ liệu (bộ TED
theo giọng, AGC, finetune). Qua đề tài, nhóm rút ra ba bài học: mốc so sánh phải đúng điều kiện triển khai; phải kiểm tra cả cách đo (nhóm đã tìm và
sửa 7 lỗi trong cách đo); và dữ liệu đúng miền giúp nhiều hơn là dùng model lớn hơn.

![Hình 4. Kết quả trên tập test của ba pipeline, cấu hình ban đầu và sau tối ưu (đo trước các cải tiến nhận dạng ở mục 6.5).](hinh_nop/02_test_truoc_sau.png)

Bảng dưới liệt kê những giọng còn cần cải thiện, theo WER của C5c trên test v3.

| Giọng | WER C5c (test v3) | Phút train | Nhận định | Hướng cải thiện |
|---|---|---|---|---|
| Mỹ | 33,86% | 236 | Chỉ 1 người nói ở test, cả C4 và C5c đều cao | Thêm người nói vào test, kiểm chứng phụ đề |
| Ấn Độ | 26,45% | 60 | Giảm 2,9 điểm nhưng còn cao | Thu thêm dữ liệu |
| Trung / Nhật | 25,38% / 24,59% | 29 / 283 | Gần như không đổi so với C4 | Thêm dữ liệu giọng Trung; kiểm tra bài test Nhật |
| Trung Đông / Philippines | 15,87% / 14,47% | 300 / 237 | Giảm 1,7 và 4 điểm nhờ dữ liệu mới | Thêm người nói cho dev Trung Đông |
| Việt / Hàn / Phi / Anh | 12,37 / 11,64 / 12,56 / 14,40% | | Đã tốt | Hàn, Phi, Anh mới có 1 người nói ở dev |

Ngoài giọng nói, độ trễ bản chốt ở p95 vẫn còn 6 s, nên cần một cấu hình nhẹ hơn cho máy yếu. Dữ liệu TED và video YouTube chỉ được dùng nội bộ cho
đề tài và không phát tán lại.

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
