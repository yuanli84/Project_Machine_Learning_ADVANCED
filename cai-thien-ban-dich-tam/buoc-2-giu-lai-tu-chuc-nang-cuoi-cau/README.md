# Bước 2. Giữ lại từ chức năng ở cuối câu (không dịch khi câu đang dở)

## Giả thuyết
Tiếng Anh đảo trật tự so với tiếng Việt ("the red car" = "chiếc xe đỏ"). Khi phần nghe được đang dở ở một từ chức năng
(mạo từ, giới từ, liên từ, trợ động từ, từ chỉ mức độ: "the", "of", "and", "is", "very"...), từ sắp tới mới quyết định cách dịch.
Dịch ngay lúc đó là đoán mò, rồi phải sửa khi từ tiếp theo tới. Nếu **đợi thêm** thay vì dịch, bản tạm sẽ ít bị xoá và ít đổi khi chốt, đổi lại hiện chữ trễ hơn một chút.

Dự đoán: `erased_per_100_words` và `final_change_pct` giảm; `lat_first_vi` không tăng đáng kể.

## Thay đổi
- `backend/pipeline_a/engine/policy.py`: thêm `FUNCTION_WORDS` và `trim_function_words()`; `WaitK.visible()` bỏ tối đa `max_function_hold` từ chức năng ở cuối
  (sau khi đã bỏ `hold_last`). Từ có dấu câu đi kèm ("however,") là ranh giới nên không bị giữ lại.
- `backend/pipeline_a/engine/config.py`: tham số `policy.hold_function_words` (**mặc định tắt**) và `policy.max_function_hold = 3`.
- `backend/pipeline_a/tests/test_logic.py`: hai test mới cho phần cắt từ chức năng.

## Cách đo
```
python cai-thien-ban-dich-tam/buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/measure_draft.py --label 02-giu-tu-chuc-nang \
  --set policy.hold_function_words=true --runs 3 --show 6 --out-dir cai-thien-ban-dich-tam/buoc-2-giu-lai-tu-chuc-nang-cuoi-cau/results
python cai-thien-ban-dich-tam/buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/measure_draft.py --compare 00-co-so 02-giu-tu-chuc-nang
```
Số gốc: `results/02-giu-tu-chuc-nang.json` và `results/summary.csv`.

## Kết quả (trung vị 3 lần chạy, 15 câu; ✓ = tốt hơn mốc `00-co-so`)

| Chỉ số | 00-co-so | 02-giu-tu-chuc-nang | Chênh lệch |
|---|---|---|---|
| % chữ đang hiện bị đổi khi chốt | 16,1 | 13,9 | −2,2 ✓ |
| % chữ đã khoá bị đổi khi chốt | 12,5 | 15,0 | +2,5 (tệ hơn) |
| % bản tạm cuối giống bản chốt | 72,7 | 73,8 | +1,1 ✓ |
| % phần đầu trùng đầu bản chốt | 39,0 | 42,8 | +3,8 ✓ |
| Số câu bản tạm cuối = bản chốt | 0/15 | 0/15 | 0 |
| Chữ bị xoá lúc đang nói, /100 chữ | 20,5 | 13,4 | −7,1 ✓ |
| Độ dài bản tạm so với bản chốt (%) | 76,5 | 75,0 | −1,5 |
| Bắt đầu nói → chữ Việt đầu (ms) | 2174 | 2170 | −3 (nhiễu) |
| Chữ Anh mới → bản tạm (ms) | 46 | 42 | −4 (nhiễu) |
| Hết câu → bản chốt tạm (ms) | 72 | 80 | +8 (nhiễu) |
| Chốt câu → bản Whisper (ms) | 1663 | 1628 | −35 (nhiễu, dao động 1613–1728) |
| WER câu tiếng Anh cuối | 0,0 | 0,0 | 0 |

Độ trễ không đổi: bước này không làm chậm chữ Việt đầu tiên, vì `k = 4` từ đã buộc phải đợi, nên chặn từ chức năng ở cuối hiếm khi chạm tới.

### So theo từng câu (quan trọng để biết kết quả có đáng tin không)

| Chữ... | Câu tốt hơn | Câu tệ hơn | Câu bằng nhau | Tổng chênh lệch | Câu lớn nhất chiếm |
|---|---|---|---|---|---|
| bị đổi khi chốt | 4 | 3 | 8 | −5 chữ | 23% |
| bị xoá lúc đang nói | 5 | 4 | 6 | −19 chữ | 43% |

## Kết luận: chưa đủ bằng chứng, **chưa bật mặc định**
- Các chỉ số gộp đều nghiêng về phía tốt hơn, mạnh nhất là chữ bị xoá lúc đang nói (−35% so với mốc). Nhưng **so theo từng câu thì hầu như hòa**: 5 câu tốt hơn, 4 câu tệ hơn, 6 câu bằng nhau.
  Gần một nửa mức giảm chữ bị xoá (16 trên 19 chữ) đến từ một câu (`test_continuous.wav` câu 1), và ở câu đó bản tạm cũng khác hẳn về nội dung
  ("rồi một tiếng" so với "từ loa"), nghĩa là thời điểm dịch lệch đi nên Zipformer đưa ra giả thuyết khác, không hẳn do luật mới.
- **Phần đã khoá bị đổi khi chốt lại tăng** (12,5 → 15,0%), dù với mẫu này chỉ là vài chữ.
- Có một lỗi lạ ở bản đo mới: `test_long.wav` câu 4 ra "dùng pytorch pytorch" (lặp từ), bản mốc không có. Chưa rõ nguyên nhân (có thể do chỗ giữ thuật ngữ của glossary), cần xem lại nếu bật luật này.
- Cơ chế hợp lý và rẻ (không tốn thêm độ trễ), nhưng 15 câu chưa đủ để khẳng định. Hai file wav còn là giọng máy sạch.

## Việc nên làm tiếp
1. **Thêm dữ liệu đo trước khi kết luận** (cho cả các bước sau): vài đoạn ghi âm thật (bài giảng, TED) hoặc thêm câu giọng máy bằng `backend/pipeline_a/tools/make_test_wav.py`
   (cần tải giọng Piper). Đủ chừng 50–100 câu thì so theo từng câu mới có ý nghĩa.
2. Nếu muốn thử lại luật này: đo trên bộ dữ liệu lớn hơn, thử `max_function_hold = 1, 2` và bỏ bớt lớp từ (ví dụ chỉ mạo từ và giới từ).
3. Điều tra lỗi lặp "pytorch pytorch".

---

## Bổ sung: đo lại trên 400 câu (bộ mô phỏng văn bản)
Kết luận ở trên dựa trên 15 câu nên "chưa đủ bằng chứng". Sau khi có bộ mô phỏng 400 câu TED (xem bước 1), mình đo lại luật này, thử cả giới hạn số từ giữ lại:
```
bash cai-thien-ban-dich-tam/chay-do-van-ban.sh t02
python cai-thien-ban-dich-tam/bang-so-lieu.py t00-co-so t02-giu-tu-chuc-nang t02-giu-toi-da-1 t02-giu-toi-da-2
```

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | Chữ đầu | Trễ (từ) | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|---|---|
| t00-co-so | 12.4 | 10.4 | 75.7 | 37.5 | 27.1 | 5 | 3.56 | 35.23 | — | — |
| t02-giu-tu-chuc-nang (tối đa 3 từ) | 12.3 (-0.1) | 9.7 (-0.7) | 74.4 (-1.3) | 41.4 (+3.9) | 23.8 (-3.3) | 5.49 (+0.5) | 3.82 (+0.3) | 35.23 (+0.0) | 149/103 (p=0.0046) | 93/70 (p=0.0849) |
| t02-giu-toi-da-1 | 12.4 (+0.0) | 10 (-0.4) | 74.8 (-0.9) | 41 (+3.5) | 25.6 (-1.5) | 5.36 (+0.4) | 3.75 (+0.2) | 35.23 (+0.0) | 131/97 (p=0.0289) | 80/69 (p=0.4127) |
| t02-giu-toi-da-2 | 12.3 (-0.1) | 9.8 (-0.6) | 74.4 (-1.3) | 41.2 (+3.7) | 24 (-3.1) | 5.47 (+0.5) | 3.81 (+0.2) | 35.23 (+0.0) | 147/102 (p=0.0053) | 92/70 (p=0.099) |

**Kết luận sửa lại**: với 400 câu, hiệu ứng thật nhưng nhỏ. Chữ bị xoá giảm 12% (27,1 → 23,8; p = 0,005, 149 câu tốt hơn so với 103 tệ hơn), chữ đổi khi chốt gần như không đổi (12,4 → 12,3; p = 0,08),
đổi lại phụ đề chậm hơn 0,26 từ Anh và chữ Việt đầu tiên hiện muộn hơn 0,5 từ. Việc một câu trong 15 câu chiếm gần nửa mức giảm ở lần đo âm thanh là nhiễu của mẫu nhỏ, đúng như đã nghi ngờ.
Về hiệu quả trên mỗi từ chậm thêm (khoảng 13 chữ bớt bị xoá cho mỗi từ chậm), luật này **kém hơn hẳn** bước 3 (khoảng 27 đến 33), nên **vẫn để tắt**; chỉ đáng thử lại nếu kết hợp với bước 3 mà vẫn có lợi thêm (bước 8).
