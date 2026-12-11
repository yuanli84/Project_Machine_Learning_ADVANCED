# Bước 5. Chỉnh tham số bằng số liệu

## Giả thuyết
Các tham số hiện tại (`k=4`, `step=2`, `agree=2`, `hold_last=1`, `beam_draft=1`) do chọn tay. Quét từng tham số sẽ cho thấy chúng đánh đổi độ trễ lấy độ ổn định thế nào,
và có tham số nào đang đặt chưa tốt (đổi mà được lợi, không mất gì) hay không.

## Thay đổi
Không đổi mã. Mỗi lần đo đổi MỘT tham số so với mặc định, qua `--set`, trên bộ mô phỏng 400 câu TED:
```
bash cai-thien-ban-dich-tam/chay-do-van-ban.sh t05
python cai-thien-ban-dich-tam/bang-so-lieu.py t00-co-so t05-k3 t05-k5 ...
```
Cột mới **`Nhảy/100`** là chỉ số gộp: số chữ đã hiện rồi bị rút lại, trên 100 chữ của bản chốt = chữ bị xoá lúc đang nói (`Xoá/100`) + chữ bị đổi lúc chốt câu
(`Đổi %` × số chữ bản tạm / số chữ bản chốt). Dùng nó để so các cấu hình có kiểu rút lại khác nhau (xem `agree` bên dưới). `Trễ (từ)` là độ trễ của phụ đề tính bằng số từ Anh.

## Kết quả (400 câu; chênh lệch so với `t00-co-so`)

| Nhãn | Đổi % | Khoá % | Giống % | Đầu % | Xoá/100 | Nhảy/100 | Chữ đầu | Trễ (từ) | BLEU | Xoá: tốt/tệ hơn (p) | Đổi: tốt/tệ hơn (p) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| t00-co-so | 12.4 | 10.4 | 75.7 | 37.5 | 27.1 | 36.5 | 5 | 3.56 | 35.23 | — | — |
| t05-k3 | 14 (+1.6) | 11.6 (+1.2) | 77.2 (+1.5) | 37.3 (-0.2) | 34.4 (+7.3) | 45.8 (+9.3) | 4 (-1.0) | 2.86 (-0.7) | 35.23 (+0.0) | 108/202 (p=0.0) | 66/150 (p=0.0) |
| t05-k5 | 12.1 (-0.3) | 10.1 (-0.3) | 73.5 (-2.2) | 42.3 (+4.8) | 24.3 (-2.8) | 33 (-3.5) | 6 (+1.0) | 4.23 (+0.7) | 35.23 (+0.0) | 164/105 (p=0.0004) | 112/84 (p=0.0538) |
| t05-k6 | 11.3 (-1.1) | 9.7 (-0.7) | 70.7 (-5.0) | 43.6 (+6.1) | 16.7 (-10.4) | 24.2 (-12.3) | 7 (+2.0) | 4.89 (+1.3) | 35.23 (+0.0) | 230/53 (p=0.0) | 130/21 (p=0.0) |
| t05-step1 | 14.5 (+2.1) | 13.5 (+3.1) | 75.4 (-0.3) | 35.8 (-1.7) | 27 (-0.1) | 38.5 (+2.0) | 5 (+0.0) | 3.23 (-0.3) | 35.23 (+0.0) | 131/149 (p=0.3097) | 55/133 (p=0.0) |
| t05-step3 | 11.7 (-0.7) | 8.7 (-1.7) | 75.1 (-0.6) | 42.5 (+5.0) | 24.5 (-2.6) | 33.2 (-3.3) | 5 (+0.0) | 3.82 (+0.3) | 35.23 (+0.0) | 160/108 (p=0.0018) | 103/76 (p=0.052) |
| t05-agree1 | 17.2 (+4.8) | 17.3 (+6.9) | 71.2 (-4.5) | 32 (-5.5) | 4.6 (-22.5) | 17.6 (-18.9) | 5 (+0.0) | 3.59 (+0.0) | 35.23 (+0.0) | 258/7 (p=0.0) | 49/139 (p=0.0) |
| t05-agree3 | 11.2 (-1.2) | 7.7 (-2.7) | 76.9 (+1.2) | 44 (+6.5) | 47.2 (+20.1) | 55.8 (+19.3) | 5 (+0.0) | 3.55 (-0.0) | 35.23 (+0.0) | 6/142 (p=0.0) | 69/29 (p=0.0001) |
| t05-hold0 | 11.3 (-1.1) | 10.2 (-0.2) | 79.9 (+4.2) | 37.5 (+0.0) | 31.7 (+4.6) | 41 (+4.5) | 4 (-1.0) | 2.77 (-0.8) | 35.23 (+0.0) | 0/92 (p=0.0) | 43/52 (p=0.4118) |
| t05-hold2 | 12.2 (-0.2) | 10.5 (+0.1) | 73 (-2.7) | 38.7 (+1.2) | 24.8 (-2.3) | 33.5 (-3.0) | 6 (+1.0) | 4.28 (+0.7) | 35.23 (+0.0) | 55/0 (p=0.0) | 56/20 (p=0.0001) |
| t05-beam2 | 10.7 (-1.7) | 8.7 (-1.7) | 77.4 (+1.7) | 48.4 (+10.9) | 28.8 (+1.7) | 37 (+0.5) | 5 (+0.0) | 3.57 (+0.0) | 35.23 (+0.0) | 123/138 (p=0.3862) | 109/61 (p=0.0003) |
| t05-beam4 | 10.5 (-1.9) | 9 (-1.4) | 77.5 (+1.8) | 48.1 (+10.6) | 29.6 (+2.5) | 37.6 (+1.1) | 5 (+0.0) | 3.56 (+0.0) | 35.23 (+0.0) | 127/142 (p=0.3933) | 119/78 (p=0.0044) |

## Kết luận
Các tham số chỉ **trượt dọc một đường đánh đổi** giữa độ trễ và độ nhảy; không tham số nào cho lợi miễn phí, trừ `beam_draft`:

| Tham số | Tác dụng |
|---|---|
| `k` (đợi k từ) | 3 → 6: độ nhảy 45,8 → 24,2 nhưng trễ 2,86 → 4,89 từ, chữ Việt đầu tiên hiện ở từ thứ 4 → 7. Mặc định 4 nằm giữa. |
| `step` (dịch lại mỗi step từ) | `step=1` tệ hơn mà gần như không nhanh hơn (độ nhảy +2,0 để bớt 0,3 từ trễ). `step=3` bớt nhảy 3,3 và chữ khoá đổi khi chốt 1,7 điểm, trễ thêm 0,26 từ: hiệu quả thấp (khoảng 13 chữ bớt nhảy cho mỗi từ chậm thêm). |
| `agree` (số lần dịch phải giống nhau mới khoá) | Hai cực: `agree=1` khoá ngay bản mới nhất nên **gần như không bao giờ xoá chữ** (4,6/100) nhưng khoá cả chữ sai: chữ đã khoá bị đổi khi chốt 17,3% (mặc định 10,4%), độ giống bản chốt thấp nhất (71,2%). `agree=3` ngược lại: xoá 47,2/100 nhưng chữ khoá đúng hơn (7,7%). Chỉ số `Nhảy/100` gộp thấp nhất ở `agree=1` (17,6) nhưng **không nên coi đó là tốt hơn**: chữ sai nằm yên trên màn hình lâu hơn rồi bị thay một lần lúc chốt. Đây là ví dụ vì sao phải xem cả độ giống bản chốt, không chỉ một chỉ số. |
| `hold_last` (bỏ từ cuối của partial) | `0` nhanh hơn 0,8 từ nhưng nhảy hơn 4,5; `2` chậm hơn 0,7 từ, bớt nhảy 3,0. Cùng đường đánh đổi như `k`. |
| `beam_draft` (độ rộng beam của bản tạm) | **Lợi gần như miễn phí**: `beam_draft=2` làm chữ đổi khi chốt giảm 1,7 điểm (p = 0,0003, 109 câu tốt hơn so với 61 tệ hơn), độ giống +1,7, phần đầu trùng bản chốt **+10,9 điểm** (37,5 → 48,4), mà **trễ không đổi** (3,57 so với 3,56 từ) và độ nhảy gộp gần như không đổi (+0,5). `beam_draft=4` gần như y hệt `2`, nên 2 là điểm đáng chọn. |

Điểm yếu của phép đo này: `beam_draft` chỉ đo trên văn bản và tính độ trễ bằng số từ, **chưa tính thời gian chạy thật** (beam 2 chậm hơn greedy). Cần đo mili giây ở bước 8.

## Việc nên làm tiếp
- Đưa `beam_draft=2` vào cấu hình kết hợp (bước 8) và đo `draft_lag` bằng mili giây trên âm thanh thật.
- Không đổi `k`, `step`, `agree`, `hold_last` mặc định: đang nằm hợp lý trên đường đánh đổi. Nếu muốn một núm vặn "ổn định hơn, chậm hơn", dùng ngưỡng tin cậy của bước 3 vì hiệu quả hơn hẳn trên mỗi từ chậm thêm.
- Giữ `agree=2`. `agree=1` làm phụ đề trông "yên" nhưng sai nhiều hơn.
