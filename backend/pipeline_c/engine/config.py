"""Cấu hình trung tâm cho Pipeline C (dịch video). Sửa ở đây, không rải hằng số trong code."""
from dataclasses import dataclass, field
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Bản app đóng gói: ba engine dùng chung một thư mục model (một bản Marian, một bản Whisper), do Electron đặt qua biến môi trường.
from .safepath import ascii_path
# ascii_path: thư viện C++ không mở được đường dẫn có dấu ("App dịch ngôn ngữ...") trên máy không bật UTF-8, xem safepath.py
MODELS = ascii_path(Path(os.environ["TRANSLATOR_MODELS_DIR"]) if os.environ.get("TRANSLATOR_MODELS_DIR") else ROOT / "models")


# Chỉ dùng Marian (75M tham số, ~72 MB INT8) để app nhẹ, bật được suốt ngày. Dùng bản đã finetune (E7: train kèm ">>vie<<",
# có nhiễu ASR; BAO_CAO_THUC_NGHIEM.md mục 2.4, 9) nếu đã triển khai bằng training/scripts/deploy_mt.py, không thì Marian gốc.
_FT = MODELS / "opus-mt-en-vi-ft-ct2"
_HAS_FT = (_FT / "model.bin").exists()


@dataclass
class MtCfg:
    kind: str = "marian"
    ct2_dir: Path = _FT if _HAS_FT else MODELS / "opus-mt-en-vi-ct2"
    hf_name: str = str(_FT) if _HAS_FT else "Helsinki-NLP/opus-mt-en-vi"   # tokenizer (thư mục model triển khai có sẵn)
    intra_threads: int = 4
    beam: int = 4
    # Token đích của Marian opus-mt-en-vi, thêm vào đầu câu nguồn (Pipeline A/B đã dùng). Đo bằng ct2_check.py trên IWSLT dev:
    # Marian gốc 28,40 → 31,88 BLEU; trên PhoST dev (thí nghiệm C6) BLEU câu 24,06 → 27,66. "" = không thêm.
    target_token: str = ">>vie<<"



@dataclass
class WhisperCfg:
    """Nhận dạng cả video bằng faster-whisper."""
    root: Path = MODELS / "whisper"           # model tự tải về đây ở lần dùng đầu tiên
    device: str = "cpu"
    compute_type: str = "int8"
    beam: int = 5
    # App nhẹ: chỉ small.en (mặc định, tốt nhất theo C0/C2: medium.en không hơn mà chậm 2–3 lần) và base.en (nhanh, cho máy yếu).
    allowed: tuple = ("base.en", "small.en")
    default: str = "small.en"
    # Đưa câu vừa nhận dạng làm ngữ cảnh cho đoạn sau: tên riêng và văn phong nhất quán hơn, nhưng dễ lặp chữ khi nhạc nền.
    condition_prev: bool = True             # thí nghiệm C1 trên PhoST dev: WER 3,63 → 3,50%, BLEU câu +0,25
    vad_filter: bool = True
    # Chống kẹt lặp chữ (hay gặp khi nhạc nền + condition_prev): bỏ segment có một cụm 1–4 từ lặp liền >= 4 lần chiếm quá nửa
    # segment, hoặc trùng nguyên văn (>= 3 từ) với một trong 2 segment ngay trước. Lặp thì còn tắt ngữ cảnh ở đoạn sau
    # (faster-whisper tự làm khi phải tăng temperature, prompt_reset_on_temperature). False = tắt bộ lọc.
    drop_repeats: bool = True


@dataclass
class SentenceCfg:
    """Cách gom từ thành câu phụ đề."""
    max_words: int = 28       # dài hơn thì tách (ưu tiên ở dấu phẩy) cho dễ đọc
    min_split: int = 10       # không tách ra mảnh ngắn hơn số từ này
    pause: float = 1.5        # im lặng lâu hơn (giây) giữa hai từ thì coi là hết câu


@dataclass
class Cfg:
    mt: MtCfg = field(default_factory=MtCfg)
    whisper: WhisperCfg = field(default_factory=WhisperCfg)
    sentence: SentenceCfg = field(default_factory=SentenceCfg)
