# Cải thiện bản dịch tạm (Pipeline A)

Thư mục thử nghiệm: **mỗi cách cải thiện là một thư mục riêng** (`buoc-N-...`), đo bằng cùng một công cụ, và ghi số liệu vào README của bước đó cùng nhật ký tổng ở cuối file này.
Mã chạy thật nằm ở `backend/pipeline_a/`; ở đây chỉ có công cụ đo, mô tả thử nghiệm và kết quả.

## Vấn đề
Bản dịch tạm là chữ Việt hiện dần trong lúc người nói còn đang nói. Marian chưa bao giờ được train trên câu dang dở, và bản tạm lại dịch từ
văn bản của Zipformer (khâu nghe kém nhất), nên bản tạm hay sai rồi bị bản chốt thay, làm phụ đề "nhảy".

## Hai cách đo (công cụ ở bước 1)
| Cách đo | Dữ liệu | Ưu điểm | Hạn chế |
|---|---|---|---|
| `measure_draft.py` (âm thanh) | 2 file wav mẫu, 15 câu, giọng máy, thời gian thực | có Zipformer, Whisper, độ trễ bằng mili giây | mẫu rất nhỏ, mỗi lần đo vài phút |
| `simulate_draft.py` (văn bản) | 400 câu bài nói TED (IWSLT15 tst2013), chạy đúng các thành phần thật của pipeline | đủ câu để kiểm định thống kê, xác định, quét được nhiều cấu hình | không có lỗi nghe, độ trễ tính bằng số từ chứ không phải ms |

Các chỉ số chính: **Đổi %** (chữ đang hiện bị đổi khi chốt câu), **Xoá/100** (chữ đã hiện rồi bị xoá trong lúc đang nói), **Nhảy/100** (gộp hai cái trước: số chữ đã hiện rồi bị rút lại trên 100 chữ bản chốt),
**Giống %** (bản tạm cuối giống bản chốt), **Trễ** (độ chậm của phụ đề, tính bằng số từ Anh hoặc ms). So mỗi thay đổi với mốc **theo từng câu** và kiểm định dấu (cột p), để một cải thiện dồn vào vài câu không đánh lừa.

## Quy ước cho mỗi bước
Thư mục `buoc-N-<tên>/` có `README.md` (giả thuyết, thay đổi cụ thể, lệnh đo, bảng số liệu, kết luận, việc nên làm tiếp) và `results/` (`<nhãn>.json` kèm từng câu để xem tận mắt, và `summary.csv`).
Thay đổi trong `backend/pipeline_a` đặt sau một **tham số trong `engine/config.py`, mặc định tắt**, để mốc cơ sở luôn đo lại được.

```
bash cai-thien-ban-dich-tam/chay-do-van-ban.sh [tiền tố nhãn]    # mọi thí nghiệm trên văn bản (bước 2 đến 6, 8), khoảng 4 phút mỗi lần
bash cai-thien-ban-dich-tam/chay-do-am-thanh.sh                  # kiểm bằng âm thanh thật (bước 8)
python cai-thien-ban-dich-tam/buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/measure_draft.py --compare <mốc> <nhãn>...
python cai-thien-ban-dich-tam/bang-so-lieu.py <mốc> <nhãn>...    # bảng markdown
python -m pytest cai-thien-ban-dich-tam backend/pipeline_a/tests
```
Đo bằng âm thanh phải chạy khi máy rảnh (CPU tranh nhau làm sai độ trễ). Độ trễ ms chỉ so trong cùng phiên đo: cùng cấu hình mà hai phiên lệch tới 250 ms.

## Các bước
| # | Thư mục | Thử nghiệm | Kết quả (400 câu TED, so với mốc) |
|---|---|---|---|
| 1 | [buoc-1-do-truoc-de-lam-ban-goc-doi-chieu](buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/README.md) | Công cụ đo và mốc cơ sở | Mốc: Đổi 12,4%, Xoá 27,1/100, Nhảy 36,5/100, trễ 3,56 từ |
| 2 | [buoc-2-giu-lai-tu-chuc-nang-cuoi-cau](buoc-2-giu-lai-tu-chuc-nang-cuoi-cau/README.md) | Không dịch khi câu đang dở ở từ chức năng | Xoá −12% (p = 0,005), nhưng chậm +0,26 từ; hiệu quả thấp, **để tắt** |
| 3 | [buoc-3-hien-chu-theo-do-tin-cay](buoc-3-hien-chu-theo-do-tin-cay/README.md) | Ẩn chữ kém chắc ở đuôi bản tạm | Xoá −53% ở ngưỡng 0,3, chậm +0,5 từ; **núm đánh đổi hiệu quả nhất** |
| 4 | [buoc-4-ep-prefix-khi-co-thuat-ngu](buoc-4-ep-prefix-khi-co-thuat-ngu/README.md) | Ép prefix cả khi câu có thuật ngữ glossary | Xoá −19% (p = 0,0002), không tốn độ trễ; **nên bật** |
| 5 | [buoc-5-chinh-tham-so-bang-so-lieu](buoc-5-chinh-tham-so-bang-so-lieu/README.md) | Quét k, step, agree, hold_last, beam | Chỉ trượt dọc đường đánh đổi, trừ `beam_draft=2` (đổi khi chốt −1,7 điểm, trễ không đổi) |
| 6 | [buoc-6-chot-theo-menh-de](buoc-6-chot-theo-menh-de/README.md) | Dịch xong mệnh đề thì chốt bằng beam 4 rồi khoá | Nhảy −21%, **nhanh hơn** 0,25 từ; **nên bật** |
| 7 | [buoc-7-finetune-tren-cau-dang-do](buoc-7-finetune-tren-cau-dang-do/README.md) | Finetune Marian trên câu dang dở (prefix-to-prefix) | Finetune có lợi, nhưng nhóm đối chứng (chỉ câu đầy đủ) **ngang hoặc hơn**: phần học câu dang dở không có tác dụng thêm |
| 8 | [buoc-8-ket-hop-va-kiem-lai-bang-am-thanh](buoc-8-ket-hop-va-kiem-lai-bang-am-thanh/README.md) | Kết hợp 3 + 4 + 5 + 6, kiểm bằng âm thanh thật | Nhảy −62% (văn bản); trên âm thanh Xoá 20,5 → 3,7/100, giá +155 ms ở chữ đầu tiên, +15 ms mỗi lần dịch tạm |

## Kết luận chung
1. **Cấu hình khuyến nghị** (đều đang tắt mặc định, đổi ở `engine/config.py`): `policy.clause_lock=True`, `mt.prefix_with_glossary=True`, `mt.draft_min_conf=0.3`, `mt.beam_draft=2`.
   Giảm khoảng 60 đến 80% chữ bị xoá lúc đang nói mà gần như không chậm thêm (chữ Việt đầu tiên muộn hơn khoảng 0,15 s).
2. **Các tham số (k, step, agree, hold_last) chỉ đổi chỗ đứng trên đường đánh đổi** độ trễ và độ ổn định, không cho lợi miễn phí. Phần lợi thật đến từ thay đổi cấu trúc: chốt mệnh đề, ép prefix với thuật ngữ, ẩn chữ kém chắc.
3. **Finetune đem lại cải thiện nhỏ nhưng ổn định** (chữ đổi khi chốt −2,5 điểm, BLEU +0,5 đến 0,8, đo trong miền TED), **phần lớn nhờ thích nghi miền**; dạy dịch câu dang dở không giúp thêm so với đối chứng. Cần kiểm ngoài miền trước khi đưa vào app.
4. **Chỉ một chỉ số là chưa đủ**: `agree=1` có độ nhảy thấp nhất nhưng sai nhiều nhất (chữ sai nằm yên rồi bị thay lúc chốt). Mỗi bước đều báo cả độ giống bản chốt và độ trễ.
5. **Giới hạn chung**: mẫu âm thanh chỉ 15 câu giọng máy; bộ 400 câu là văn bản TED (không có lỗi nghe); các tham số chọn trên TED. Cần ghi âm thật để kết luận cuối cùng.

## Nhật ký số liệu (400 câu TED, mô phỏng)
`Nhảy/100` là số chữ đã hiện rồi bị rút lại, trên 100 chữ bản chốt; `Trễ` là số từ Anh phụ đề chậm so với người nói. Nhỏ hơn là tốt cho cả hai. Số gốc: `*/results/summary.csv`.

| Nhãn | Bước | Thay đổi | Đổi % | Xoá/100 | Nhảy/100 | Trễ |
|---|---|---|---|---|---|---|
| t00-co-so | 1 | mặc định (mốc) | 12,4 | 27,1 | 36,5 | 3,56 |
| t02-giu-tu-chuc-nang | 2 | giữ từ chức năng | 12,3 | 23,8 | 32,9 | 3,82 |
| t03-nguong-0.3 | 3 | ẩn chữ tin cậy dưới 0,3 | 11,2 | 12,6 | 20,6 | 4,10 |
| t05-beam2 | 5 | beam_draft = 2 | 10,7 | 28,8 | 37,0 | 3,57 |
| t06-menh-de-min4 | 6 | chốt mệnh đề (≥ 4 từ) | 12,7 | 19,0 | 28,8 | 3,31 |
| t07-ft-full | 7 | model finetune (đối chứng, chỉ câu đầy đủ) | 9,9 | 20,9 | 28,3 | 3,66 |
| t07-ft-prefix | 7 | model finetune (câu dang dở) | 10,7 | 20,9 | 29,0 | 3,61 |
| t04-co-so-tat-ca-chu-de | 4 | mốc có 17 gói chủ đề | 12,2 | 29,6 | 38,9 | 3,58 |
| t08-c-menh-de-nguong0.3-beam2 | 8 | **cấu hình khuyến nghị** (c) | 10,4 | 7,3 | 14,9 | 3,68 |
| t08-e-menh-de-nguong0.3-ft | 8 | b (chốt mệnh đề + ngưỡng 0,3) + model finetune | 8,8 | 7,5 | 14,0 | 3,55 |

Trên âm thanh thật (15 câu, cùng phiên đo): mốc Xoá 20,5, Đổi 16,1%, chữ Việt đầu tiên 2172 ms; cấu hình `c`: Xoá 3,7, Đổi 13,5%, 2328 ms.
