# Kết quả đánh giá

Điểm trên tập test của cấu hình cuối, so với cấu hình ban đầu. Mỗi tập test chỉ chấm một lần sau khi đã chốt tham số trên tập dev.
Các file chỉ chứa điểm số, không chứa câu chữ của dữ liệu gốc.

| File | Nội dung |
|---|---|
| `loi_dich.csv` | Lõi dịch Marian gốc và Marian tinh chỉnh trên IWSLT'15 tst2013 và PhoMT test: BLEU, chrF++, COMET |
| `pipeline_a_phost.csv` | Pipeline A trên PhoST test: 28 bài chạy nhanh và 5 bài chạy thời gian thực, gồm WER, BLEU, chrF++ và độ trễ |
| `pipeline_b_anh_kho.csv` | Pipeline B trên 200 ảnh khó: lỗi OCR, tỉ lệ gom dòng đúng, BLEU, chrF++, COMET |
| `pipeline_c_phost.csv` | Pipeline C trên 28 bài PhoST test: WER, BLEU, chrF++, COMET, RTF |
| `nhan_dang_theo_giong.csv` | WER của Zipformer trên 3.520 câu test, chia theo 13 giọng và theo tốc độ nói |
| `hinh/` | Biểu đồ đã dùng trong báo cáo |

## Tóm tắt

| Thành phần | Tập test | Chỉ số | Ban đầu | Cấu hình cuối |
|---|---|---|---|---|
| Lõi dịch | IWSLT'15 tst2013, 1.268 câu | BLEU / COMET | 36,79 / 86,18 | 37,49 / 86,60 |
| Lõi dịch | PhoMT test, 19.151 câu | BLEU / COMET | 33,68 / 83,69 | 36,22 / 84,18 |
| Pipeline A | PhoST, 5 bài thời gian thực | BLEU | 34,49 | 35,73 |
| Pipeline B | 200 ảnh khó | BLEU | 29,82 | 32,26 |
| Pipeline C | PhoST, 28 bài | COMET | 77,80 | 82,09 |
| Nhận dạng theo giọng | 3.520 câu, 13 giọng | WER | 20,91% | 19,51% |

Ghi chú:

- COMET của PhoMT test tính trên 2.000 câu chọn ngẫu nhiên với seed 42.
- Ở dòng nhận dạng theo giọng, cột "Ban đầu" là bản Zipformer đã tinh chỉnh ở vòng trước, không phải bản gốc. Tiến trình qua các vòng
  tinh chỉnh nằm trong `hinh/wer_qua_cac_vong_tinh_chinh.png`.
- Ba giọng Italy, Latin và UK có WER tăng nhẹ ở bản cuối; số liệu đầy đủ trong `nhan_dang_theo_giong.csv`.
- Độ trễ bản chốt của pipeline A tăng từ khoảng 1,7 s lên 2,2 s vì cấu hình cuối dùng Zipformer lớn hơn và Whisper beam 3.
