# Bước 8. Kết hợp các thay đổi có lợi và kiểm lại bằng âm thanh thật

Bước bổ sung ngoài kế hoạch ban đầu: các bước 2 đến 7 đo riêng từng thay đổi, nhưng app sẽ dùng chúng **cùng nhau**. Bước này đo xem chúng cộng dồn thế nào,
rồi kiểm lại các cấu hình tốt nhất bằng **âm thanh thật** (có Zipformer, Whisper và thời gian chạy thật), vì bộ mô phỏng văn bản không đo được độ trễ bằng mili giây.

## Các cấu hình
Chữ cái trong nhãn: `a` = chốt theo mệnh đề (bước 6, `min4`) + ép prefix khi có thuật ngữ (bước 4); `b` = a + hiện chữ theo độ tin cậy ngưỡng 0,3 (bước 3);
`c` = b + `beam_draft=2` (bước 5); `d` = b + `step=3`; `e` = b + model finetune `ft-full` (bước 7); `f` = a + `ft-full`. Bước 2 (giữ từ chức năng) không đưa vào vì hiệu quả thấp.
```
bash cai-thien-ban-dich-tam/chay-do-van-ban.sh t08          # 6 cấu hình trên 400 câu, mỗi cấu hình khoảng 4 phút
bash cai-thien-ban-dich-tam/chay-do-am-thanh.sh             # kiểm bằng âm thanh thật (a, b, c)
python cai-thien-ban-dich-tam/bang-so-lieu.py <mốc> <nhãn>...
```

## Kết quả trên 400 câu TED (mô phỏng, glossary có cả 17 gói chủ đề; mốc `t04-co-so-tat-ca-chu-de`)

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | Nhảy/100 | Chữ đầu | Trễ (từ) | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| t04-co-so-tat-ca-chu-de | 12.2 | 10.3 | 75.8 | 38.4 | 29.6 | 38.9 | 5 | 3.58 | 35.18 | — | — |
| t08-a-menh-de | 12.4 (+0.2) | 10.8 (+0.5) | 76 (+0.2) | 38.9 (+0.5) | 15.7 (-13.9) | 25.2 (-13.7) | 5 (+0.0) | 3.32 (-0.3) | 35.18 (+0.0) | 129/25 (p=0.0) | 61/66 (p=0.7226) |
| t08-b-menh-de-nguong0.3 | 11.4 (-0.8) | 10.8 (+0.5) | 75.1 (-0.7) | 39.8 (+1.4) | 6.8 (-22.8) | 15.2 (-23.7) | 5.61 (+0.6) | 3.68 (+0.1) | 35.23 (+0.0) | 218/16 (p=0.0) | 98/64 (p=0.0095) |
| t08-c-menh-de-nguong0.3-beam2 | 10.4 (-1.8) | 9.9 (-0.4) | 75.7 (-0.1) | 45.7 (+7.3) | 7.3 (-22.3) | 14.9 (-24.0) | 5.65 (+0.7) | 3.68 (+0.1) | 35.21 (+0.0) | 216/44 (p=0.0) | 131/79 (p=0.0004) |
| t08-d-menh-de-nguong0.3-step3 | 10.7 (-1.5) | 10.5 (+0.2) | 74.4 (-1.4) | 43.5 (+5.1) | 6.9 (-22.7) | 14.5 (-24.4) | 5.76 (+0.8) | 3.94 (+0.4) | 35.21 (+0.0) | 228/31 (p=0.0) | 136/72 (p=0.0) |
| t08-e-menh-de-nguong0.3-ft | 8.8 (-3.4) | 8.1 (-2.2) | 77.4 (+1.6) | 47.3 (+8.9) | 7.5 (-22.1) | 14 (-24.9) | 5.23 (+0.2) | 3.55 (-0.0) | 35.94 (+0.8) | 213/60 (p=0.0) | 167/105 (p=0.0002) |
| t08-f-menh-de-ft | 9.7 (-2.5) | 8.2 (-2.1) | 78 (+2.2) | 46.1 (+7.7) | 12.2 (-17.4) | 19.6 (-19.3) | 5 (+0.0) | 3.34 (-0.2) | 35.98 (+0.8) | 188/83 (p=0.0) | 156/118 (p=0.0254) |

Gộp lại, `c` (không đổi model) giảm độ nhảy gộp (`Nhảy/100`) từ 38,9 xuống 14,9 (−62%) với độ trễ chỉ tăng 0,1 từ Anh; hai thay đổi đầu (chốt mệnh đề) làm nhanh hơn đủ để bù phần chậm đi do ẩn chữ kém chắc.
Thêm model finetune (`e`) cho kết quả tốt nhất về mọi chỉ số, nhưng xem giới hạn của bước 7.

## Kết quả trên âm thanh thật (2 file wav, 15 câu, thời gian thực)
Mốc là `a08-0-co-so-cung-dieu-kien`: cấu hình mặc định đo **lại trong cùng phiên** với các lần dưới đây (3 lần chạy). Lần đo mốc ban đầu `00-co-so` có "chốt câu → Whisper" là 1663 ms, lần này 1417 ms với cùng cấu hình,
nên độ trễ giữa các phiên đo có thể lệch hơn 200 ms vì trạng thái máy; chỉ so độ trễ trong cùng phiên. Glossary là `glossary.csv` chung (chưa bật chủ đề).

| Chỉ số | Mốc | a: chốt mệnh đề | b: a + ngưỡng 0,3 | c: b + beam 2 |
|---|---|---|---|---|
| % chữ đang hiện bị đổi khi chốt | 16,1 | 17,2 | 15,2 | **13,5** |
| % chữ đã khoá bị đổi khi chốt | 12,5 | 11,4 | 11,4 | 11,0 |
| % bản tạm cuối giống bản chốt | 72,7 | 72,5 | 69,0 | 72,5 |
| Chữ bị xoá lúc đang nói, /100 chữ | 20,5 | 16,8 | 10,8 | **3,7** |
| Độ dài bản tạm so với bản chốt (%) | 76,5 | 78,0 | 68,7 | 72,0 |
| Chữ Anh mới → bản tạm (ms) | 34,2 | 36,5 | 43,4 | 49,5 |
| **Bắt đầu nói → chữ Việt đầu tiên (ms)** | 2172 | 2167 | **2316** | **2328** |
| Hết câu → bản chốt tạm (ms) | 60,8 | 61,5 | 59,6 | 62,1 |
| Chốt câu → bản Whisper (ms) | 1417 | 1423 | 1416 | 1405 |
| WER câu tiếng Anh cuối | 0,0 | 0,0 | 0,0 | 0,0 |

So theo từng câu với mốc (15 câu): `c` có 11 câu bớt chữ bị xoá, 2 câu tệ hơn, 2 câu bằng (p = 0,02, có ý nghĩa dù mẫu nhỏ); chữ đổi khi chốt 6 câu tốt hơn, 3 tệ hơn (p = 0,51, chưa có ý nghĩa).

## Kết luận
- **Bản tạm bớt "nhảy" rất nhiều mà gần như không chậm thêm**, đúng như mô phỏng dự đoán. Cấu hình `c`: chữ bị xoá lúc đang nói giảm từ 20,5 xuống 3,7 trên 100 chữ (−82%) trên âm thanh thật, chữ đổi khi chốt giảm 16,1 → 13,5%.
- **Giá phải trả đo được bằng mili giây**: chữ Việt đầu tiên hiện muộn hơn **khoảng 155 ms** (2172 → 2328 ms, do ngưỡng tin cậy ẩn chữ kém chắc ở đầu câu), mỗi lần dịch tạm tốn thêm **khoảng 15 ms** (34 → 50 ms: chấm điểm lại cho độ tin cậy và beam 2), bản tạm ngắn hơn 4,5 điểm phần trăm.
  Các độ trễ còn lại (bản chốt tạm, bản Whisper) không đổi.
- **Giữ nguyên độ chính xác của khâu nghe**: WER không đổi (các thay đổi chỉ nằm ở khâu dịch tạm và hiển thị).
- Riêng ngưỡng tin cậy làm độ giống bản chốt tụt 3,7 điểm ở `b` (vì ẩn bớt chữ), được `beam_draft=2` bù lại ở `c`.

## Cấu hình khuyến nghị (chưa bật mặc định trong code)
```
policy.clause_lock        = True     # bước 6
policy.clause_min_words   = 4
mt.prefix_with_glossary   = True     # bước 4
mt.draft_min_conf         = 0.3      # bước 3
mt.beam_draft             = 2        # bước 5
```
Toàn bộ các tham số này đang **tắt mặc định** để mốc đối chiếu luôn đo lại được. Muốn dùng trong app, đổi mặc định trong `backend/pipeline_a/engine/config.py` (một chỗ cho mỗi tham số).
Chưa đổi vì đây là quyết định về trải nghiệm: ẩn chữ kém chắc làm phụ đề "hiện chữ muộn hơn một chút nhưng yên hơn".

## Giới hạn
- **Mẫu âm thanh rất nhỏ**: 15 câu giọng máy sạch. Kết quả mô phỏng (400 câu) và âm thanh cùng chiều, nhưng chưa có ghi âm thật (bài giảng, họp, giọng có tạp âm); ASR kém hơn thì bản tạm sai nhiều hơn và có thể cần ngưỡng khác.
- **Ngưỡng 0,3 và các tham số chọn trên văn bản TED**, chưa chắc tối ưu cho miền khác.
- **Giao diện chưa đổi**: ẩn chữ kém chắc là cách đơn giản nhất. Làm mờ chữ kém chắc (thay vì ẩn) sẽ giữ độ trễ bản gốc mà vẫn báo chỗ chưa chắc, nhưng cần sửa sự kiện `draft` và giao diện.
- Model finetune chưa đo ngoài miền TED và chưa đo trên âm thanh (xem bước 7), nên không nằm trong cấu hình khuyến nghị.
