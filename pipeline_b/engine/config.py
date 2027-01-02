"""Cấu hình trung tâm cho Pipeline B (dịch chữ trong hình ảnh). Sửa ở đây, không rải hằng số trong code."""
from __future__ import annotations
from dataclasses import dataclass, field
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Bản app đóng gói: ba engine dùng chung một thư mục model (một bản Marian, một bản Whisper), do Electron đặt qua biến môi trường.
from .safepath import ascii_path
# ascii_path: thư viện C++ không mở được đường dẫn có dấu ("App dịch ngôn ngữ...") trên máy không bật UTF-8, xem safepath.py
MODELS = ascii_path(Path(os.environ["TRANSLATOR_MODELS_DIR"]) if os.environ.get("TRANSLATOR_MODELS_DIR") else ROOT / "models")


@dataclass
class OcrCfg:
    """PP-OCRv4 (PaddleOCR) det + rec chạy bằng onnxruntime qua RapidOCR (model đi kèm gói pip)."""
    det_model: Path | None = None          # None = model đi kèm RapidOCR (ch_PP-OCRv4_det)
    # Model nhận dạng chữ: "ch_v4" = đi kèm RapidOCR (train cho Trung + Anh, hay bỏ dấu cách giữa các từ tiếng Anh),
    # "en_v3" = en_PP-OCRv3_rec, "en_v5" = en_PP-OCRv5_mobile_rec. Tải: python tools/download_models.py
    rec: str = "en_v5"
    rec_model: Path | None = None          # đặt đường dẫn để dùng model rec khác (vd. bản đã finetune), bỏ qua `rec`
    rec_keys: Path | None = None           # bảng ký tự đi kèm rec_model (nếu model không tự chứa)
    # Kích thước ảnh khi tìm chữ: RapidOCR 1.4.4 (limit_type "max") tự chọn 960/1500/2000 theo cạnh dài của ảnh và bỏ qua
    # giá trị đặt vào (đã kiểm chứng: đặt 736 hay 1600 cho kết quả giống hệt), nên không còn là tham số ở đây.
    # Phóng ảnh trước khi OCR: 0 = tự động (mặc định, chọn qua thí nghiệm B13 trên dev_hard: BLEU 27,14 → 27,96, OCR p50
    # 468 → 549 ms; bộ dễ không đổi), 1.0 = giữ nguyên, 2.0 = luôn phóng ×2 (đọc chữ nhỏ tốt nhưng chậm gấp đôi mọi ảnh).
    upscale: float = 0.0
    small_text_px: float = 22.0            # upscale = 0 (tự động): dòng thấp hơn mức này thì đọc lại ở ×auto_factor
    auto_factor: float = 2.0
    box_thresh: float = 0.5                # ngưỡng giữ một vùng chữ phát hiện được
    unclip_ratio: float = 1.6
    min_score: float = 0.6                 # bỏ dòng nhận dạng có độ tin cậy thấp hơn
    threads: int = 4


REC_MODELS = {
    "ch_v4": (None, None),
    "en_v3": (MODELS / "ocr" / "en_v3" / "rec.onnx", None),
    "en_v5": (MODELS / "ocr" / "en_v5" / "rec.onnx", MODELS / "ocr" / "en_v5" / "dict.txt"),
}


@dataclass
class LayoutCfg:
    """Gom các dòng OCR thành đoạn (một đoạn = một đơn vị dịch)."""
    same_line_overlap: float = 0.5         # hai mảnh cùng dòng nếu chồng nhau theo chiều dọc ≥ 50% chiều cao
    same_line_gap: float = 1.2             # ... và cách nhau theo chiều ngang < 1,2 lần chiều cao dòng
    para_gap: float = 0.9                  # dòng kế tiếp cùng đoạn nếu khoảng trống dọc < 0,9 lần chiều cao dòng
    para_height_ratio: float = 1.6         # ... và chiều cao chữ không chênh quá 1,6 lần
    para_min_overlap: float = 0.3          # ... và chồng nhau theo chiều ngang ≥ 30% bề rộng dòng ngắn hơn (chữ lệch hẳn sang
                                           # một bên như tên kênh, nút bấm thì không gộp vào phụ đề)
    min_chars: int = 2                     # bỏ đoạn quá ngắn (thường là rác: icon, số trang)
    # Chỉ dịch dòng trông giống tiếng Anh: bỏ dòng có từ 2 chữ cái có dấu trở lên (chữ tiếng Việt, trong đó có chính bản
    # dịch hiện trên màn hình, bị model đọc chữ tiếng Anh đọc thành chuỗi vô nghĩa) và dòng không có từ nào dài từ 2 chữ cái
    # (số lượt thích, biểu tượng). Một chữ có dấu vẫn giữ (café, naïve).
    english_only: bool = True
    max_words: int = 60                    # đoạn dài hơn thì tách câu rồi dịch từng câu


@dataclass
class GateCfg:
    """Bỏ qua OCR khi khung hình gần như không đổi (màn hình đứng yên)."""
    width: int = 160                       # thu nhỏ ảnh xám về rộng 160 px rồi so
    threshold: float = 1.5                 # trung bình |khác biệt| (0..255) dưới ngưỡng này = không đổi
    force_every: int = 10                  # dù không đổi, cứ 10 khung OCR lại một lần (phòng khi bỏ sót)


# Model dịch của B: Marian đã finetune (E7, train kèm ">>vie<<") nếu đã triển khai, không thì Marian gốc + ">>vie<<".
# Chỉ dùng Marian để app nhẹ: ~72 MB, dịch ~0,07 s/ảnh (NLLB-600M: ~0,6 s, COMET chỉ hơn 0,2 trên ảnh thường; báo cáo mục 8).
_FT = MODELS / "opus-mt-en-vi-ft-ct2"
_HAS_FT = (_FT / "model.bin").exists()


@dataclass
class MtCfg:
    kind: str = "marian"
    ct2_dir: Path = _FT if _HAS_FT else MODELS / "opus-mt-en-vi-ct2"
    hf_name: str = str(_FT) if _HAS_FT else "Helsinki-NLP/opus-mt-en-vi"
    target_token: str = ">>vie<<"
    intra_threads: int = 4
    beam: int = 4
    cache_size: int = 2000                 # nhớ bản dịch của các đoạn đã gặp (phụ đề lặp lại qua nhiều khung)
    fuzzy_ratio: float = 0.92              # đoạn mới giống đoạn đã dịch ≥ 92% (OCR lệch 1–2 ký tự) thì dùng lại bản dịch cũ


@dataclass
class ScreenCfg:
    monitor: int = 1                       # 1 = màn hình chính (theo mss)
    fps: float = 2.0
    # Vùng đọc, tính theo tỉ lệ màn hình (x0, y0, x1, y1). "subtitle": dải dưới, nơi có phụ đề cứng.
    regions: dict = field(default_factory=lambda: {
        "full": (0.0, 0.0, 1.0, 1.0),
        "subtitle": (0.05, 0.62, 0.95, 0.98),
    })
    clear_after: int = 3                   # không thấy chữ trong 3 lần đọc liên tiếp thì xoá phụ đề
    # Chữ nền: dòng chữ hiện liên tục quá số giây này mà không đổi (logo, tên kênh, watermark, nút bấm) thì không dịch nữa.
    # Phụ đề thường đổi câu sau 2 đến 4 giây; câu nào hiện lâu hơn thì đã kịp dịch và lên phụ đề nổi trước đó. 0 = tắt.
    static_after: float = 4.0
    # Chữ nền lọt vào khung từng lúc khi camera di chuyển hay đổi góc: dòng ngắn (tối đa `repeat_words` từ) xuất hiện riêng rẽ
    # từ `repeat_times` lần trở lên trong `repeat_window` giây thì cũng coi là chữ nền. Các cách đọc sai của cùng một chữ
    # (AnDinh, TanDinh, DXTanDinh, TEDxTanDinh) được gom làm một. repeat_times = 0 để tắt.
    repeat_words: int = 2
    repeat_times: int = 3
    repeat_window: float = 120.0


@dataclass
class Cfg:
    ocr: OcrCfg = field(default_factory=OcrCfg)
    layout: LayoutCfg = field(default_factory=LayoutCfg)
    gate: GateCfg = field(default_factory=GateCfg)
    mt: MtCfg = field(default_factory=MtCfg)
    screen: ScreenCfg = field(default_factory=ScreenCfg)


def find_mt_dir(cfg: MtCfg) -> Path:
    """Model dịch của B; nếu chưa convert riêng thì dùng chung bản của Pipeline A hoặc C (cùng một model)."""
    base = Path(cfg.ct2_dir)
    if not base.is_absolute():
        base = MODELS / base
    for d in (base, ROOT.parent / "pipeline_a" / "models" / base.name,
              ROOT.parent / "backend" / "pipeline_c" / "models" / base.name):
        if (d / "model.bin").exists():
            return d
    raise FileNotFoundError(f"Chưa có model dịch {base.name}. Chạy: python tools/convert_mt.py --kind {cfg.kind}")
