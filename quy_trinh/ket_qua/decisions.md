E1 so với E0: IWSLT dev COMET 79.66 → 83.92; PhoMT dev 77.54 → 83.86.

E2 bắt buộc giữ (điều kiện để kết quả hợp lệ). So sánh phần dev trùng / không trùng của E1 và E2 trong results.csv để kiểm chứng rò rỉ. IWSLT dev COMET E1 83.92, E2 83.82.

E3 (làm sạch) 83.71 so với E2 83.82 → BỎ làm sạch. Dữ liệu dùng tiếp: e2.

E4a (IWSLT×3): IWSLT dev 83.99 vs 83.82, PhoMT dev 83.69 vs 83.90 → GIỮ.

E4c (hai giai đoạn): IWSLT dev 84.08 vs 83.99, PhoMT dev 83.61 vs 83.69 → GIỮ.

E5 (lr 1e-4) 83.69 ≤ E4a (lr 5e-5) 83.99 → giữ lr 5e-5.

E6 (nhiễu ASR): chrF++ dev nhiễu 46.49 → 48.80; dev sạch COMET 83.99 → 83.92 → GIỮ. (Ứng dụng nhận đầu ra Whisper nên khả năng chịu nhiễu có giá trị thực tế.)

CHỐT: E6 (IWSLT dev COMET 83.92, PhoMT dev 83.55).

N1 (NLLB finetune): IWSLT dev COMET 83.66 → 84.41, PhoMT dev 84.07 → 84.45; Marian tốt nhất (E6) IWSLT dev 83.92, PhoMT dev 83.55.

N1 (NLLB finetune): IWSLT dev COMET 83.66 → 84.41, PhoMT dev 84.07 → 84.45; Marian tốt nhất (E6) IWSLT dev 83.92, PhoMT dev 83.55.

Token >>vie<<: Marian gốc IWSLT dev COMET 79,66 (không token) → 83.98 (có token); E6: 83.92 (không token) → 82.34 (có token).

E7 (train có token) IWSLT dev COMET 84.05, PhoMT 83.67. Chọn Marian để triển khai: E7 (IWSLT dev COMET 84.05, tiền tố '>>vie<<').

E8 (20.000 bước) IWSLT dev COMET 84.22 vs E7 (10.000) 84.05; PhoMT 84.02 vs 83.67.

E8 (20.000 bước) IWSLT dev COMET 84.22 vs E7 (10.000) 84.05; PhoMT 84.02 vs 83.67.

E9 (ngữ cảnh câu trước) IWSLT dev COMET có ngữ cảnh 84.03, không ngữ cảnh 83.99; E7 84.05. PhoMT có ngữ cảnh 82.73 vs E7 83.67.

N2 (NLLB 4.000 bước) IWSLT dev COMET 84.46 vs N1 (2.000) 84.41; PhoMT 84.56 vs 84.45.

