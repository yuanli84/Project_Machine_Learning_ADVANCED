"""Cấu hình trung tâm cho Pipeline C (dịch video). Sửa ở đây, không rải hằng số trong code."""
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"


# Chỉ dùng Marian GỐC Helsinki-NLP/opus-mt-en-vi (pretrained, 75M tham số, ~75 MB INT8) để app nhẹ, bật được suốt ngày.
# Cả ba pipeline dùng chung một bản convert: tìm ở models/ của C trước, rồi tới của A, B.
def _find_mt_dir(name: str = "opus-mt-en-vi-ct2") -> Path:
    for d in (MODELS / name, ROOT.parent / "pipeline_a" / "models" / name, ROOT.parent / "pipeline_b" / "models" / name):
        if (d / "model.bin").exists():
            return d
    return MODELS / name


@dataclass
class MtCfg:
    kind: str = "marian"
    ct2_dir: Path = field(default_factory=_find_mt_dir)
    hf_name: str = "Helsinki-NLP/opus-mt-en-vi"   # tokenizer; nếu thư mục model có sẵn source.spm thì lấy ở đó (offline)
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
