"""Cấu hình trung tâm cho Pipeline C (dịch video). Sửa ở đây, không rải hằng số trong code."""
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"


@dataclass
class MtCfg:
    kind: str = "marian"                   # "marian" | "nllb"
    ct2_dir: Path = MODELS / "opus-mt-en-vi-ct2"
    hf_name: str = "Helsinki-NLP/opus-mt-en-vi"   # để lấy tokenizer
    intra_threads: int = 4
    beam: int = 4


NLLB = MtCfg(kind="nllb", ct2_dir=MODELS / "nllb-600m-ct2", hf_name="facebook/nllb-200-distilled-600M")


@dataclass
class WhisperCfg:
    """Nhận dạng cả video bằng faster-whisper."""
    root: Path = MODELS / "whisper"           # model tự tải về đây ở lần dùng đầu tiên
    device: str = "cpu"
    compute_type: str = "int8"
    beam: int = 5
    allowed: tuple = ("tiny.en", "base.en", "small.en", "medium.en", "large-v3")
    default: str = "small.en"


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
