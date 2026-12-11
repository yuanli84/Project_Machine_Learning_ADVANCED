# Bước 6. Chốt theo mệnh đề

## Giả thuyết
Mỗi lần có thêm từ, bản tạm dịch lại cả phần đã nghe bằng greedy, nên phần đầu câu bị dịch lại nhiều lần và có thể đổi. Nhưng khi một mệnh đề đã xong (kết thúc bằng dấu phẩy,
chấm phẩy hay hai chấm, các dấu này do model dấu câu của Pipeline A cung cấp), phần đó đã đủ ngữ cảnh để dịch một lần cho tốt. Dịch mệnh đề đó **một lần bằng beam 4** (như bản chốt),
nối tiếp phần đã khoá, rồi **khoá luôn**; các lần dịch tạm sau chỉ còn phải đoán phần mệnh đề đang nói dở. Dự đoán: ít chữ bị xoá, và vì mệnh đề khoá được hiện đầy đủ ngay nên phụ đề còn nhanh hơn.

## Thay đổi
- `backend/pipeline_a/engine/draft.py`: `DraftEngine._lock_clause()`. Tìm mệnh đề mới xong (từ kết thúc bằng `, ; :`, cách mốc khoá trước ít nhất `clause_min_words` từ), dịch phần đầu câu tới đó bằng beam của bản chốt
  với `target_prefix` là phần đã khoá, rồi khoá nếu kết quả kéo dài đúng phần đã khoá (không bao giờ sửa hay rút ngắn). Qua `Glossary.translate_prefixed` nên cũng xử lý câu có thuật ngữ.
- `backend/pipeline_a/engine/stabilizer.py`: `Stabilizer.lock(words)` và `locked_src`.
- `backend/pipeline_a/engine/config.py`: `policy.clause_lock` (**mặc định tắt**), `policy.clause_min_words = 4`.
- `backend/pipeline_a/tests/test_logic.py`: test khoá mệnh đề với model giả (mệnh đề ngắn không khoá, khoá bằng beam bản chốt, phần khoá không rút ngắn, không dịch lại khi không có dấu phẩy mới).

## Cách đo
```
bash cai-thien-ban-dich-tam/chay-do-van-ban.sh t06
python cai-thien-ban-dich-tam/bang-so-lieu.py t00-co-so t06-menh-de-min3 t06-menh-de-min4 t06-menh-de-min6
```

## Kết quả (400 câu; chênh lệch so với `t00-co-so`)

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | Nhảy/100 | Chữ đầu | Trễ (từ) | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| t00-co-so | 12.4 | 10.4 | 75.7 | 37.5 | 27.1 | 36.5 | 5 | 3.56 | 35.23 | — | — |
| t06-menh-de-min3 | 12.9 (+0.5) | 11.1 (+0.7) | 75.7 (+0.0) | 38.6 (+1.1) | 18.9 (-8.2) | 28.8 (-7.7) | 5 (+0.0) | 3.29 (-0.3) | 35.23 (+0.0) | 108/25 (p=0.0) | 48/69 (p=0.0645) |
| t06-menh-de-min4 | 12.7 (+0.3) | 10.8 (+0.4) | 75.8 (+0.1) | 38.8 (+1.3) | 19 (-8.1) | 28.8 (-7.7) | 5 (+0.0) | 3.31 (-0.2) | 35.23 (+0.0) | 103/25 (p=0.0) | 48/58 (p=0.382) |
| t06-menh-de-min6 | 12.5 (+0.1) | 10.5 (+0.1) | 75.9 (+0.2) | 39 (+1.5) | 21.6 (-5.5) | 31.2 (-5.3) | 5 (+0.0) | 3.39 (-0.2) | 35.23 (+0.0) | 71/25 (p=0.0) | 34/39 (p=0.6397) |

## Kết luận: lợi lớn cho độ ổn định mà **không tốn độ trễ**, nên bật (sau khi kiểm bằng âm thanh)
- **Chữ bị xoá lúc đang nói giảm 30%** (27,1 → 19,0 với `min4`) và độ nhảy gộp giảm 21% (36,5 → 28,8), có ý nghĩa thống kê (103 câu tốt hơn so với 25 tệ hơn).
- **Độ trễ giảm** (3,56 → 3,31 từ), vì mệnh đề đã khoá được hiện đầy đủ ngay thay vì bị cắt theo ngân sách wait-k. Đây hiếm khi gặp: vừa ổn định hơn vừa nhanh hơn.
- **Giá phải trả**: chữ đổi khi chốt nhích lên nhẹ (12,4 → 12,7%) và chữ đã khoá bị đổi khi chốt nhích lên (10,4 → 10,8%), vì phần mệnh đề được khoá bằng beam trên **mệnh đề đứng riêng**,
  còn bản chốt dịch **cả câu**, hai bản có thể khác nhau. Sự khác biệt chưa có ý nghĩa với `min4` (p = 0,38) nhưng gần ngưỡng với `min3` (p = 0,06).
- **`clause_min_words`**: 3 giảm xoá nhiều nhất nhưng đổi lúc chốt tệ nhất; 6 an toàn hơn nhưng lợi ít hơn (xoá −5,5). **4 là lựa chọn cân bằng.**
- Chưa kiểm trên âm thanh thật: mỗi mệnh đề tốn thêm một lần dịch beam 4 (vài chục ms), cần đo bằng mili giây (bước 8).
- Giới hạn: chỉ có tác dụng với câu có dấu phẩy, chấm phẩy hay hai chấm do model dấu câu cung cấp. Câu nói liền một mạch không có dấu thì giống như cũ.

## Việc nên làm tiếp
- Mở rộng ranh giới mệnh đề bằng liên từ ("and", "but", "because", "which") khi model dấu câu không đặt dấu.
- Khoá mệnh đề **trễ hơn một từ** để tránh khoá khi dấu phẩy bị model dấu câu đổi ý ở lần sau.
