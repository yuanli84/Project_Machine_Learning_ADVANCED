# Quy trình thực nghiệm (theo đúng thứ tự đã làm)

Thư mục này sắp xếp lại toàn bộ phần thực nghiệm của đồ án thành 8 bước, đúng thứ tự một người làm: chuẩn bị dữ liệu → phân tích
→ đo mốc → train và thí nghiệm → đánh giá trên test → phân tích lỗi → triển khai. Mỗi bước là một file Python chạy được, đọc thông số
từ `thong_so/`, ghi kết quả về `ket_qua/`. Lập luận đầy đủ cho từng quyết định ở **[BAO_CAO_THUC_NGHIEM.md](../BAO_CAO_THUC_NGHIEM.md)**.

```
quy_trinh/
├── 01_chuan_bi_du_lieu.py       bước 1: dữ liệu train/dev/test, cắt clip PhoST, tạo ảnh phụ đề
├── 02_phan_tich_du_lieu.py      bước 2: độ dài câu, câu dev/test trùng train, dữ liệu bẩn
├── 03_do_baseline.py            bước 3: đo hệ thống ban đầu, tìm khâu yếu nhất
├── 04_thi_nghiem_loi_dich.py    bước 4: thí nghiệm train lõi dịch E1–E9 (+ N1–N2: thử NLLB rồi bỏ)
├── 05_thi_nghiem_pipeline.py    bước 5: thí nghiệm A, B, C trên dev (chạy theo --id)
├── 06_danh_gia_test.py          bước 6: chấm cấu hình cuối trên test (một lần)
├── 07_phan_tich_loi.py          bước 7: phân loại lỗi, quét beam, thử giữ tên riêng
├── 08_trien_khai.py             bước 8: đưa model đã chọn vào app
├── tong_hop_ket_qua.py          gom log của mọi lần chạy thành bảng CSV trong ket_qua/
├── _chung.py                    đường dẫn hai môi trường Python, hàm chạy lệnh
├── thong_so/
│   ├── thi_nghiem_loi_dich.json     từng thí nghiệm lõi dịch: câu hỏi, giả thuyết, tham số, điều kiện giữ, quyết định
│   ├── thi_nghiem_pipeline.json     từng thí nghiệm A/B/C: câu hỏi, lệnh đo, quyết định
│   └── cau_hinh_cuoi.json           cấu hình đang chạy trong app
└── ket_qua/
    ├── loi_dich_dev.csv, loi_dich_test.csv   BLEU / chrF++ / COMET mọi model lõi dịch
    ├── pipeline_a.csv, pipeline_b.csv, pipeline_c.csv
    ├── cham_int8_va_beam.csv        chấm ở dạng app dùng (INT8), có/không token, quét beam
    ├── duong_cong_hoc_E8.png        điểm dev theo số bước (đường cong đúng)
    ├── duong_cong_hoc_E1-E7_LOI_DO.png   bản vẽ lúc điểm dev trong Trainer còn bị lỗi (minh chứng cho mục 7.3b)
    ├── error_analysis_iwslt_dev.md  phân loại lỗi kèm ví dụ
    ├── step0.md, step0_lengths.png  phân tích dữ liệu (bước 2)
    └── decisions.md, e3_removed_examples.md
```

Ở thư mục gốc còn có **`train.py`** (train lại model dịch với cấu hình tốt nhất, một file đọc thẳng từ trên xuống) và **`test.py`**
(chấm model dịch hoặc từng pipeline trên test). Các bước trong `quy_trinh/` gọi tới chúng hoặc tới script chi tiết trong
`training/scripts/` và `pipeline_*/tools/`.

## Hai môi trường Python

| môi trường | dùng cho | đường dẫn (sửa trong `_chung.py` nếu máy khác) |
|---|---|---|
| app | chạy engine A/B/C và bộ đo pipeline (sherpa-onnx, faster-whisper, rapidocr, ctranslate2) | `Python310\python.exe` |
| train | train và chấm lõi dịch trên GPU (torch CUDA, transformers 4.57, COMET), vẽ biểu đồ | `training\.venv\Scripts\python.exe` |

Các file trong `quy_trinh/` tự gọi đúng môi trường; chỉ cần chạy bằng Python nào cũng được, ví dụ `python quy_trinh/04_thi_nghiem_loi_dich.py --list`.

## Các bước

| bước | câu hỏi cần trả lời | lệnh | kết quả chính |
|---|---|---|---|
| 1. Chuẩn bị dữ liệu | dùng bộ nào cho việc gì, chia train/dev/test ra sao | `python quy_trinh/01_chuan_bi_du_lieu.py --kiem-tra` | IWSLT + PhoMT 500k cho train; PhoST (giọng TED thật) đo A, C; ảnh phụ đề tự sinh đo B |
| 2. Phân tích dữ liệu | có câu dev/test lẫn trong train không? câu dài bao nhiêu? | `python quy_trinh/02_phan_tich_du_lieu.py` | 16,5% câu IWSLT dev trùng train → phải bỏ (E2) |
| 3. Đo baseline | hệ thống ban đầu đạt bao nhiêu, khâu nào yếu nhất? | `python quy_trinh/03_do_baseline.py` | khâu yếu chung là lõi dịch → ưu tiên finetune |
| 4. Thí nghiệm lõi dịch | mỗi thay đổi (dữ liệu, lr, nhiễu, token, model lớn hơn...) tốt hay tệ bao nhiêu? | `python quy_trinh/04_thi_nghiem_loi_dich.py --list` rồi `--id E7` | chọn Marian E7 cho cả A, B, C (NLLB hơn rất ít mà nặng gấp 8 → bỏ, báo cáo mục 8) |
| 5. Thí nghiệm pipeline | tham số nào của A, B, C tốt nhất trên dev? | `python quy_trinh/05_thi_nghiem_pipeline.py --list` rồi `--id B13` | A: Zipformer lớn + beam 3; B: phóng ảnh tự động; C: token + ngữ cảnh Whisper |
| 6. Đánh giá test | cải thiện thật bao nhiêu trên dữ liệu chưa dùng để chọn? | `python quy_trinh/06_danh_gia_test.py` | C: COMET 77,80 → 82,09; A: BLEU 31,87 → 32,55; B ảnh khó: BLEU 29,82 → 32,26, OCR WER 13,15 → 10,72% |
| 7. Phân tích lỗi | model sai kiểu gì? beam bao nhiêu đủ? | `python quy_trinh/07_phan_tich_loi.py` | Marian dịch nhầm tên riêng 3,0% câu (sửa bằng thuật ngữ); beam bão hoà ở 4 |
| 8. Triển khai | app dùng đúng model đã chọn | `python quy_trinh/08_trien_khai.py` | Marian E7 INT8 (~75 MB) trong `models/opus-mt-en-vi-ft-ct2` của cả ba pipeline |

Sau mỗi lần chạy thí nghiệm: `training\.venv\Scripts\python quy_trinh/tong_hop_ket_qua.py` để cập nhật bảng trong `ket_qua/`.

## Nguyên tắc (giống mục 0 của báo cáo)

1. Mỗi thí nghiệm chỉ đổi **một** yếu tố so với cấu hình tốt nhất trước đó.
2. Điều kiện giữ một thay đổi được viết **trước** khi chạy (ghi trong `thong_so/*.json`, trường `dieu_kien_giu`).
3. Quyết định trên **dev**; **test** chỉ chạy ở bước 6.
4. Chỉ số chính của dịch là **COMET** (sát đánh giá của người); BLEU và chrF++ ghi kèm. Khi BLEU và COMET mâu thuẫn thì xem phân tích lỗi.
5. Thay đổi tệ đi cũng được ghi lại, kèm lý do (cột `quyet_dinh`).
6. Chạy lại phải ra cùng số: các thí nghiệm A, B được ghim lại đúng model dịch và tham số lúc làm (`co_dinh_luc_thi_nghiem` trong
   `thi_nghiem_pipeline.json`), vì mặc định của app đã đổi sau khi chọn cấu hình cuối. Kiểm tra: chạy lại B0 ra đúng BLEU 29,56 đã báo cáo.

## Thời gian chạy (RTX 4060 8 GB, CPU 12 luồng)

| việc | thời gian |
|---|---|
| train một model Marian 10.000 bước + chấm dev có COMET | ~30 phút |
| train NLLB-600M 2.000 bước + chấm (thí nghiệm N1, chỉ để so sánh) | ~1,5 giờ |
| một thí nghiệm A (10 bài dev, `--fast`) / C (15 bài dev) / B (100–150 ảnh) | ~12–25 / ~10–20 / ~2–4 phút |
| bước 6 đầy đủ | ~2,5 giờ |
