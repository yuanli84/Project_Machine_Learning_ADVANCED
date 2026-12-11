# Bước 3. Hiện chữ theo độ tin cậy

## Giả thuyết
Phần "đuôi" của bản tạm (chưa khoá) là chỗ hay bị xoá. Marian biết mình kém chắc ở đâu: xác suất nó gán cho từng mảnh chữ thấp ở đúng những chỗ sau này bị sửa.
Nếu **không hiện** các chữ kém chắc (cắt đuôi từ chữ đầu tiên có xác suất thấp), người xem ít thấy chữ sai rồi biến mất. Đổi lại phụ đề chậm hơn một chút. Đây là
một núm vặn đánh đổi giữa ổn định và độ trễ, chứ không phải cải thiện miễn phí; số đo cần cho thấy giá phải trả.

## Thay đổi
- `backend/pipeline_a/engine/translate.py`: `Translator.translate_conf()` / `draft_conf()` trả bản dịch kèm độ tin cậy từng chữ. Sinh bản dịch như cũ, rồi chấm điểm lại bằng
  `score_batch` của CTranslate2 (teacher forcing) để lấy xác suất từng mảnh; chữ lấy mảnh kém nhất (mảnh dấu câu không tính).
- `backend/pipeline_a/engine/draft.py`: `DraftEngine.gate_tail()` cắt phần đuôi từ chữ đầu tiên có độ tin cậy dưới ngưỡng. Phần đã khoá không bị đụng.
  Khi glossary đổi bản dịch (số chữ không còn khớp) thì bỏ qua việc cắt cho lần đó.
- `backend/pipeline_a/engine/config.py`: `mt.draft_min_conf` (**mặc định 0 = tắt**).
- `backend/pipeline_a/tests/test_logic.py`: test cắt đuôi và test gộp mảnh thành chữ.

## Cách đo
Bộ mô phỏng trên 400 câu TED (xem bước 1), quét ngưỡng 0,2 đến 0,5:
```
bash cai-thien-ban-dich-tam/chay-do-van-ban.sh t03
python cai-thien-ban-dich-tam/bang-so-lieu.py t00-co-so t03-nguong-0.2 t03-nguong-0.3 t03-nguong-0.4 t03-nguong-0.5
```

## Kết quả (400 câu; trong ngoặc là chênh lệch so với `t00-co-so`)

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | Chữ đầu | Trễ (từ) | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|---|---|
| t00-co-so | 12.4 | 10.4 | 75.7 | 37.5 | 27.1 | 5 | 3.56 | 35.23 | — | — |
| t03-nguong-0.2 | 11.7 (-0.7) | 10.4 (+0.0) | 75.3 (-0.4) | 38 (+0.5) | 19.8 (-7.3) | 5.26 (+0.3) | 3.78 (+0.2) | 35.25 (+0.0) | 107/0 (p=0.0) | 33/0 (p=0.0) |
| t03-nguong-0.3 | 11.2 (-1.2) | 10.4 (+0.0) | 74.1 (-1.6) | 39 (+1.5) | 12.6 (-14.5) | 5.72 (+0.7) | 4.1 (+0.5) | 35.27 (+0.0) | 180/0 (p=0.0) | 60/1 (p=0.0) |
| t03-nguong-0.4 | 10.9 (-1.5) | 10.4 (+0.0) | 72.9 (-2.8) | 39.8 (+2.3) | 8.1 (-19.0) | 6.23 (+1.2) | 4.42 (+0.9) | 35.3 (+0.1) | 216/0 (p=0.0) | 88/0 (p=0.0) |
| t03-nguong-0.5 | 10.7 (-1.7) | 10.3 (-0.1) | 71.9 (-3.8) | 40.5 (+3.0) | 5.9 (-21.2) | 6.59 (+1.6) | 4.64 (+1.1) | 35.3 (+0.1) | 231/0 (p=0.0) | 107/0 (p=0.0) |

Đọc bảng: `Xoá/100` = chữ đã hiện rồi bị xoá trong lúc đang nói (trên 100 chữ bản chốt). `Chữ đầu` = chữ Việt đầu tiên hiện khi đã nghe bao nhiêu từ Anh.
`Trễ` = phụ đề đang chậm bao nhiêu từ Anh so với người nói (một từ khoảng 0,3 đến 0,4 s). `Khoá %` (chữ đã khoá bị đổi khi chốt) không đổi vì phần đã khoá không bị cắt.

## Kết luận: hiệu quả rõ, nhưng là đánh đổi, nên **chưa bật mặc định**
- **Độ nhảy giảm mạnh và đều khắp.** Ngưỡng 0,3 giảm chữ bị xoá từ 27,1 xuống 12,6 trên 100 chữ (−53%); ở ngưỡng 0,5 còn 5,9 (−78%). Không có câu nào tệ hơn về chữ bị xoá
  (điều này gần như hiển nhiên vì ẩn chữ không thể làm tăng chữ bị xoá, nên p = 0 ở đây không nói nhiều ngoài việc hiệu ứng nhất quán).
- **Giá phải trả**: phụ đề chậm hơn 0,2 từ (ngưỡng 0,2), 0,5 từ (0,3), 0,9 từ (0,4), 1,1 từ (0,5), tức khoảng 0,1 đến 0,4 giây; chữ Việt đầu tiên hiện muộn hơn 0,3 đến 1,6 từ Anh;
  bản tạm ngắn hơn 2 đến 9 điểm phần trăm; và vài câu không hiện bản tạm nào (4 câu ở ngưỡng 0,3, 7 câu ở ngưỡng 0,5, trên 400 câu).
- **Chữ đổi khi chốt** giảm ít hơn (−1,2 điểm ở ngưỡng 0,3) và độ giống bản chốt thậm chí giảm nhẹ (vì bản tạm ngắn đi). Cải thiện chính là **ổn định lúc đang nói**, không phải **đúng hơn**.
- **Hiệu quả trên mỗi từ chậm thêm**: ngưỡng 0,2 và 0,3 hiệu quả nhất (khoảng 27 đến 33 chữ bớt bị xoá cho mỗi từ chậm thêm), cao hơn hẳn bước 2 (khoảng 13). Ngưỡng 0,3 là điểm gập hợp lý.
- Chưa kiểm trên âm thanh thật: `score_batch` thêm một lượt chạy model mỗi lần dịch tạm, cần đo độ trễ bằng mili giây (xem bước 8).

## Việc nên làm tiếp
1. Kiểm trên âm thanh thật (bước 8) để biết `draft_lag` tăng bao nhiêu ms.
2. Làm mờ thay vì ẩn hẳn chữ kém chắc (hiện đuôi mờ hơn), giữ độ trễ bằng bản gốc mà vẫn báo cho người xem biết chỗ nào chưa chắc. Cần thêm trường vào sự kiện `draft` và giao diện.
3. Ngưỡng theo vị trí: chữ càng gần cuối đuôi càng dễ đổi, có thể dùng ngưỡng cao hơn ở đó và thấp hơn ở đầu đuôi.
