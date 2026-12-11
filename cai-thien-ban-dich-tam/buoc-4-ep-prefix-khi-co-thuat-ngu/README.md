# Bước 4. Ép prefix cả khi câu có thuật ngữ glossary

## Giả thuyết
Để chữ đã khoá không bao giờ đổi, bản tạm ép bản dịch bắt đầu bằng phần Stabilizer đã khoá (`force_prefix`). Nhưng khi câu chứa thuật ngữ glossary, glossary đổi thuật ngữ thành một
tên giữ chỗ trước khi dịch, nên câu nguồn bị đổi và phần đã khoá (đã có thuật ngữ đã dịch) không còn khớp: code cũ **bỏ ép prefix** cho những câu này
(`pipeline.py`, đoạn "Có thuật ngữ thì ... không ép prefix"). Hệ quả dự đoán: câu có thuật ngữ nhảy chữ nhiều hơn câu thường, đúng phần vừa làm ở phần chủ đề.
Cách sửa: đổi thuật ngữ trong phần đã khoá về đúng chỗ giữ đang dùng rồi mới ép; kết quả dịch được đổi chỗ giữ trở lại như cũ.

## Thay đổi
- `backend/pipeline_a/engine/glossary.py`: `Glossary.translate_prefixed(text, translate, prefix, map_prefix)`. `translate()` cũ gọi lại hàm này, hành vi không đổi.
  Khi `map_prefix=True`, prefix được đổi thuật ngữ (vế phải) thành chỗ giữ trước khi đưa cho Marian.
- `backend/pipeline_a/engine/draft.py`: dùng `translate_prefixed` với `mt.prefix_with_glossary`.
- `backend/pipeline_a/engine/config.py`: `mt.prefix_with_glossary` (**mặc định tắt**).
- `backend/pipeline_a/tests/test_glossary.py`: test prefix được đổi sang chỗ giữ và đổi lại ở kết quả.

## Cách đo
Cần nhiều câu chứa thuật ngữ, nên nạp cả 17 gói chủ đề (5.101 mục) vào glossary. Trong 400 câu TED có 108 câu chứa ít nhất một thuật ngữ. Hai lần đo chỉ khác cờ `prefix_with_glossary`:
```
bash cai-thien-ban-dich-tam/chay-do-van-ban.sh t04
python cai-thien-ban-dich-tam/bang-so-lieu.py t04-co-so-tat-ca-chu-de t04-ep-prefix-tat-ca-chu-de
```
Mốc ở đây là `t04-co-so-tat-ca-chu-de` (cùng glossary lớn, cờ tắt), không phải `t00-co-so`, vì glossary khác nhau.

## Kết quả (400 câu, 108 câu chứa thuật ngữ)

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | Chữ đầu | Trễ (từ) | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|---|---|
| t04-co-so-tat-ca-chu-de | 12.2 | 10.3 | 75.8 | 38.4 | 29.6 | 5 | 3.58 | 35.18 | — | — |
| t04-ep-prefix-tat-ca-chu-de | 12.3 (+0.1) | 10.7 (+0.4) | 75.7 (-0.1) | 37.5 (-0.9) | 24 (-5.6) | 5 (+0.0) | 3.57 (-0.0) | 35.18 (+0.0) | 35/10 (p=0.0002) | 17/14 (p=0.7201) |

Số chữ bị xoá lúc đang nói giảm 508 chữ (−19%) trên 400 câu, tập trung ở 45 câu bị ảnh hưởng (35 tốt hơn, 10 tệ hơn, 355 không đổi, vì chỉ câu chứa thuật ngữ mới khác).

## Kết luận: có lợi cho độ nhảy, trung tính với phần còn lại, **nên bật**
- Giả thuyết đúng: ép được prefix cho câu có thuật ngữ làm chữ bị xoá giảm có ý nghĩa thống kê (p = 0,0002), không tốn độ trễ (3,58 → 3,57 từ) và không đổi BLEU bản chốt.
- Không cải thiện chữ đổi khi chốt (p = 0,72), và phần đã khoá bị đổi khi chốt nhích nhẹ (+0,4 điểm, chưa có ý nghĩa). Lợi ích là ổn định lúc đang nói, không phải đúng hơn.
- Phạm vi nhỏ theo thiết kế: chỉ ảnh hưởng câu có thuật ngữ. Càng bật nhiều chủ đề (glossary lớn) thì càng có lợi.
- Giới hạn: kiểm bằng văn bản TED, glossary là các gói chủ đề chung, chưa kiểm với briefing riêng của một buổi họp. Còn cần kiểm bằng âm thanh thật (bước 8).

## Việc nên làm tiếp
- Đổi mặc định `mt.prefix_with_glossary = True` khi đã kiểm bằng âm thanh thật (bước 8 đã gộp cùng các bước khác).
- Chỗ giữ vẫn chỉ có 9 tên (`Twitter`, `Berlin`...): câu có nhiều hơn 9 thuật ngữ vẫn rơi về dịch thường. Hiếm gặp nhưng nên đo.
