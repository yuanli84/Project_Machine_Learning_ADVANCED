# Bước 1. Đo trước để làm bản gốc đối chiếu

Mọi bước sau đều so với số đo ở đây. Thư mục này chứa công cụ đo và kết quả mốc cơ sở `00-co-so`.

| File | Việc |
|---|---|
| `measure_draft.py` | chạy hai file wav theo thời gian thực qua Pipeline A, ghi sự kiện kèm thời điểm, tính các chỉ số |
| `metrics.py` | các phép đo (thuần Python, không cần model), gồm so theo từng câu và kiểm định dấu |
| `simulate_draft.py` | bộ mô phỏng trên **văn bản**: 400 câu TED chạy qua các thành phần thật của pipeline (WaitK, DraftEngine, Stabilizer), nhanh và đủ câu để kiểm định |
| `textdata.py`, `prepare_text_data.py`, `data/tst2013.{en,vi}` | dữ liệu IWSLT15 tst2013 đã làm sạch (1268 câu), nguồn Hugging Face `mt_eng_vietnamese` |
| `test_metrics.py` | test các phép đo: `python -m pytest cai-thien-ban-dich-tam` |
| `results/00-co-so.json` | số đo mốc cơ sở, kèm từng câu (bản tạm, bản chốt, số chữ đổi) để xem tận mắt |
| `results/summary.csv` | một dòng tóm tắt mỗi lần đo của bước này |

## Cách đo
Hai file wav mẫu `backend/pipeline_a/samples/test_continuous.wav` (43 s, 10 câu) và `test_long.wav` (27 s, 5 câu), chạy đúng thời gian thực.
Cấu hình mặc định của app, glossary chung `glossary.csv`, chưa bật chủ đề nào. So **bản tạm cuối** (thứ người xem đang đọc ngay trước khi câu được chốt)
với **bản chốt** (thứ họ thấy cuối cùng). So sánh làm trên từ đã bỏ dấu câu và chữ hoa, nên dấu chấm và chữ hoa đầu câu không bị tính là "đổi".

```
python cai-thien-ban-dich-tam/buoc-1-do-truoc-de-lam-ban-goc-doi-chieu/measure_draft.py --label 00-co-so --runs 3 --show 6
python .../measure_draft.py --label <nhãn> --set policy.k=4 --out-dir <thư mục bước>/results     # thử nghiệm khác
python .../measure_draft.py --compare 00-co-so <nhãn>                                           # tự tìm kết quả trong mọi bước
```

| Chỉ số | Ý nghĩa | Tốt hơn |
|---|---|---|
| `final_change_pct` | % chữ đang hiện bị đổi hoặc biến mất khi câu được chốt | nhỏ hơn |
| `final_change_stable_pct` | như trên nhưng chỉ tính phần đã "khoá" (đáng lẽ không bao giờ đổi) | nhỏ hơn |
| `similarity_pct` | bản tạm cuối giống bản chốt bao nhiêu % (khớp dài nhất theo thứ tự) | lớn hơn |
| `prefix_agree_pct` | % phần đầu của bản tạm trùng đúng với đầu bản chốt | lớn hơn |
| `exact_match_pct` | % câu mà bản tạm cuối giống hệt bản chốt | lớn hơn |
| `coverage_pct` | độ dài bản tạm cuối so với bản chốt | tham khảo |
| `erased_per_100_words` | chữ đã hiện rồi bị xoá hoặc đổi trong lúc đang nói, trên 100 chữ của bản chốt | nhỏ hơn |
| `lat_first_vi` | bắt đầu nói một câu → chữ Việt đầu tiên hiện ra (ms, p50) | nhỏ hơn |
| `lat_draft_lag` | có chữ Anh mới → bản tạm tương ứng hiện ra (ms, p50) | nhỏ hơn |
| `lat_prov_delay` | hết câu → bản chốt tạm hiện ra (ms, p50) | nhỏ hơn |
| `lat_final_wait` | chốt câu → bản Whisper của chính câu đó hiện ra (ms, p50) | nhỏ hơn |
| `draft_visible_ms_p50` | bản tạm hiện trên màn hình bao lâu trước khi bị bản chốt thay | tham khảo |
| `wer_final` | tỉ lệ lỗi từ của câu tiếng Anh cuối, để chắc một thay đổi không làm hỏng khâu nghe | nhỏ hơn |

Hai số chẩn đoán: `asr_changed_*` (câu mà Whisper sửa lại tiếng Anh trong phần bản tạm đã dựa vào) và `asr_same_*` (Whisper giữ nguyên).

## Kết quả mốc cơ sở `00-co-so` (3 lần chạy, 15 câu, 205 chữ bản tạm, 268 chữ bản chốt)

| Chỉ số | Giá trị |
|---|---|
| % chữ đang hiện bị đổi khi chốt | **16,1%** (trung bình 2,2 chữ mỗi câu) |
| % chữ đã khoá bị đổi khi chốt | **12,5%** |
| Bản tạm cuối giống bản chốt (khớp dài nhất) | **72,7%** |
| Phần đầu bản tạm trùng đúng đầu bản chốt | **39,0%** |
| Số câu bản tạm cuối giống hệt bản chốt | **0/15** |
| Độ dài bản tạm so với bản chốt | 76,5% |
| Chữ bị xoá trong lúc đang nói, trên 100 chữ | **20,5** |
| Bắt đầu nói → chữ Việt đầu tiên | 2174 ms |
| Có chữ Anh mới → bản tạm hiện | 46 ms |
| Hết câu → bản chốt tạm | 72 ms |
| Chốt câu → bản Whisper | 1663 ms (1469–1728) |
| Bản tạm hiện trước khi bị thay | 3227 ms (p50), 5624 ms (p95) |
| WER câu tiếng Anh cuối | 0,0 |

Tách theo wav: `test_continuous.wav` đổi 13,9% và xoá 28,1 chữ/100; `test_long.wav` đổi 20,6% và xoá 7,2 chữ/100.

## Nhận xét từ số đo
- **Không câu nào bản tạm cuối giống hệt bản chốt** (0/15), và chỉ 39% phần đầu trùng khớp. Chữ đầu câu là chỗ hay đổi nhất.
- **Phần đã "khoá" vẫn bị đổi 12,5% khi chốt.** Stabilizer chỉ ngăn đổi *trong lúc đang nói*; khi bản chốt thay cả dòng thì vẫn đổi. Vì vậy ép prefix chặt hơn không giải quyết hết.
- **11/15 câu là Whisper sửa lại tiếng Anh** trong phần bản tạm đã dựa vào. Ví dụ Zipformer nghe "near and old networks", Whisper nghe "neural networks"; Zipformer nghe "hullo", Whisper nghe "hello". Nhóm này bản tạm đổi 17,0%, nhóm Whisper giữ nguyên tiếng Anh đổi 12,5%. Vậy **một phần lớn lỗi nằm ở khâu nghe**, nhưng ngay cả khi tiếng Anh không đổi vẫn có 12,5% chữ bị đổi, tức khâu dịch cũng đóng góp.
- **Độ trễ bản tạm rất thấp** (46 ms từ chữ Anh mới đến chữ Việt), nên cải thiện chất lượng bản tạm không bị độ trễ của Marian cản trở. Chỗ chậm là chờ Whisper (1,7 s) và bản tạm đầu tiên (2,2 s từ lúc bắt đầu nói, vì phải đợi đủ k từ).

## Giới hạn của số đo
- **Mẫu nhỏ**: 15 câu, 205 chữ. Hai file wav là giọng tổng hợp sạch (WER 0), nên ASR nghe tốt hơn so với video đời thực. Chênh lệch dưới khoảng 3 điểm phần trăm chưa nên coi là cải thiện thật.
- **Ba lần chạy cho cùng số về nội dung** (min = max), vì cùng một đoạn âm thanh. Chỉ độ trễ dao động. Nên ba lần chạy chỉ cho biết nhiễu về thời gian, chưa cho biết nhiễu do mẫu. Muốn kiểm chứng thật, bước sau nên thêm vài đoạn âm thanh khác.
- Đây là bản tạm so với bản chốt, không phải so với bản dịch chuẩn của người. Bản chốt cũng có thể sai.

## Bổ sung: bộ mô phỏng văn bản (làm sau khi thấy 15 câu là quá ít)
Mốc trên chỉ có 15 câu nên khó kết luận, nên thêm `simulate_draft.py`: cho 400 câu TED "được nói" từng từ một (giữ chữ hoa và dấu câu như partial thật của Pipeline A), chạy đúng `WaitK`, `DraftEngine`
(Marian + glossary, `engine/draft.py` tách ra từ pipeline để dùng chung, đã kiểm hành vi không đổi: 15 câu âm thanh cho số y hệt) và `Stabilizer`, rồi so bản tạm cuối với bản chốt (Marian beam 4 trên cả câu).
Mốc trên văn bản `t00-co-so` (400 câu, 6919 chữ bản tạm, 9085 chữ bản chốt): **Đổi 12,4%, Khoá 10,4%, Giống 75,7%, Xoá 27,1/100, Nhảy 36,5/100, trễ 3,56 từ Anh, BLEU bản chốt 35,23**.
Khớp với đo bằng âm thanh (Đổi 16,1%, Xoá 20,5/100) về cỡ lớn, nên bộ mô phỏng đủ tin để quét cấu hình; kết quả cuối vẫn phải kiểm lại bằng âm thanh (bước 8).
Khác biệt: không có lỗi nghe, độ trễ tính bằng số từ Anh (một từ nói mất khoảng 0,3 đến 0,4 s) thay vì ms.
