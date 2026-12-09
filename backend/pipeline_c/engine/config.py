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
    # Token đích của Marian opus-mt-en-vi, thêm vào đầu câu nguồn (Pipeline A/B đã dùng). Đo bằng ct2_check.py trên IWSLT dev:
    # Marian gốc 28,40 → 31,88 BLEU; trên PhoST dev (thí nghiệm C6) BLEU câu 24,06 → 27,66. "" = không thêm.
    target_token: str = ">>vie<<"


# NLLB: dùng bản đã finetune (N1, training/runs/N1, tokenizer đi kèm thư mục) nếu đã triển khai, không thì bản gốc.
# N1 so với NLLB gốc trên dev: COMET IWSLT 83,66 → 84,41, PhoMT 84,07 → 84,45 (BAO_CAO_THUC_NGHIEM.md mục 2.3).
_NLLB_FT = MODELS / "nllb-600m-ft-ct2"
NLLB = (MtCfg(kind="nllb", ct2_dir=_NLLB_FT, hf_name=str(_NLLB_FT)) if (_NLLB_FT / "model.bin").exists()
        else MtCfg(kind="nllb", ct2_dir=MODELS / "nllb-600m-ct2", hf_name="facebook/nllb-200-distilled-600M"))


@dataclass
class WhisperCfg:
    """Nhận dạng cả video bằng faster-whisper."""
    root: Path = MODELS / "whisper"           # model tự tải về đây ở lần dùng đầu tiên
    device: str = "cpu"
    compute_type: str = "int8"
    beam: int = 5
    allowed: tuple = ("tiny.en", "base.en", "small.en", "medium.en", "large-v3")
    default: str = "small.en"
    # Đưa câu vừa nhận dạng làm ngữ cảnh cho đoạn sau: tên riêng và văn phong nhất quán hơn, nhưng dễ lặp chữ khi nhạc nền.
    condition_prev: bool = True             # thí nghiệm C1 trên PhoST dev: WER 3,63 → 3,50%, BLEU câu +0,25
    vad_filter: bool = True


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
