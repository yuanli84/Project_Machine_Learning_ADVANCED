"""Cấu hình trung tâm cho Pipeline A. Sửa ở đây, không rải hằng số trong code."""
from dataclasses import dataclass, field
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Bản app đóng gói: ba engine dùng chung một thư mục model (một bản Marian, một bản Whisper), do Electron đặt qua biến môi trường.
from .safepath import ascii_path
# ascii_path: thư viện C++ không mở được đường dẫn có dấu ("App dịch ngôn ngữ...") trên máy không bật UTF-8, xem safepath.py
MODELS = ascii_path(Path(os.environ["TRANSLATOR_MODELS_DIR"]) if os.environ.get("TRANSLATOR_MODELS_DIR") else ROOT / "models")


@dataclass
class AudioCfg:
    sample_rate: int = 16000
    chunk_ms: int = 160          # 100–160ms theo sơ đồ
    denoise: bool = False        # RNNoise: bật sau khi đo WER có/không có


@dataclass
class VadCfg:
    model: Path = MODELS / "silero_vad.onnx"
    threshold: float = 0.5       # ngưỡng bắt đầu nói
    neg_threshold: float = 0.35  # ngưỡng kết thúc (hysteresis)
    min_silence_ms: int = 400    # im lặng bao lâu thì coi là hết câu
    min_speech_ms: int = 150     # bỏ tiếng động quá ngắn
    # VAD giờ chỉ báo "người nói vừa dừng" để chốt câu; luồng ASR chạy liên tục, không bị cắt theo VAD,
    # nên không cần ép "end" khi nói lâu (câu dài do Segmenter tách). 0 = không giới hạn.
    max_utterance_s: float = 0


@dataclass
class AsrCfg:
    # Mặc định dùng model nhỏ để thử nhanh. Model lớn hơn: tools/download_models.py --asr big
    # (nếu thư mục model lớn có sẵn thì engine tự dùng, xem pick_asr()).
    dir: Path = MODELS / "sherpa-onnx-streaming-zipformer-en-20M-2023-02-17"
    suffix: str = "epoch-99-avg-1.int8"   # tên file: encoder-<suffix>.onnx
    num_threads: int = 2
    # Timestamp từ Zipformer streaming đến muộn hơn lúc từ thật sự bắt đầu (đo trên test_wavs so với
    # Whisper: trễ 0,2–0,5 s, trung vị ~0,38 s). Dùng để cắt âm thanh giữa hai câu cho Whisper.
    lag_s: float = 0.38
    # Zipformer 20M bỏ mất ~1 s đầu của mỗi luồng mới ("so today i want" → "day i want"). Mồi luồng bằng
    # 1 s im lặng (số 0) thì nhận đủ. Luồng chỉ được tạo mới khi mở phiên hoặc sau khoảng lặng dài.
    prime_s: float = 1.0
    reset_after_s: float = 120    # luồng dài hơn thì tạo luồng mới ở khoảng lặng kế tiếp (giải phóng bộ nhớ)
    # Tự cân bằng âm lượng trước Zipformer (C1): âm thanh nhỏ (~-40 dBFS) làm Zipformer bỏ phần lớn số từ. Mức RMS
    # mục tiêu của lời nói; 0 = tắt. Chỉ khuếch đại (hệ số 1–agc_max_gain), không giảm. 0,07 = trung vị âm lượng lời nói
    # của 74 bài TED. Đo trên dev TED theo giọng: WER Zipformer 26,47 → 21,94%, không giọng nào kém đi quá 0,6 điểm.
    agc_target: float = 0.07
    agc_max_gain: float = 20.0
    max_stream_s: float = 600     # nói liên tục quá lâu không nghỉ: ép tạo luồng mới


BIG_ASR = AsrCfg(dir=MODELS / "sherpa-onnx-streaming-zipformer-en-2023-06-26",
                 suffix="epoch-99-avg-1-chunk-16-left-128.int8")


# Zipformer lớn đã finetune trên bộ TED theo giọng (C3, BAO_CAO_TONG_HOP.md đợt 12): cùng kiến trúc, cùng tên file, cùng cỡ.
# Dev TED theo giọng WER 21,94 → 18,98% (mọi giọng đều tốt lên), PhoST dev 15,42 → 14,59% (không quên giọng chuẩn).
TED_C3_ASR = AsrCfg(dir=MODELS / "sherpa-onnx-streaming-zipformer-en-ted-c3", suffix=BIG_ASR.suffix)
# C4 (đợt 14): cùng công thức C3, dữ liệu 4,0 → 20,8 giờ. Dev v2 WER 18,73 → 16,51% (C3), PhoST dev 14,59 → 14,76%.
TED_C4_ASR = AsrCfg(dir=MODELS / "sherpa-onnx-streaming-zipformer-en-ted-c4", suffix=BIG_ASR.suffix)
# C5c (đợt 24): dataset v3 (thêm Trung Đông, Philippines, Ấn), mỗi giọng ≤ 300 phút trừ giọng Việt (đủ 523 phút), 30,3 giờ.
# Dev v3 WER 20,93 → 19,89% (C4), dev v2 16,51 → 15,77%, PhoST 14,76 → 14,35%.
TED_ASR = AsrCfg(dir=MODELS / "sherpa-onnx-streaming-zipformer-en-ted-c5", suffix=BIG_ASR.suffix)


def pick_asr(name: str = "auto") -> AsrCfg:
    """"small" | "big" | "ted" (C5c, thiếu thì C4) | "ted_c4" | "ted_c3" | "auto" (bản finetune TED mới nhất có trên máy, rồi bản lớn gốc)."""
    have = lambda c: (c.dir / f"encoder-{c.suffix}.onnx").exists()
    if name == "ted_c3":
        return TED_C3_ASR
    if name == "ted_c4":
        return TED_C4_ASR
    if name in ("ted", "auto") and have(TED_ASR):
        return TED_ASR
    if name == "ted" or (name == "auto" and have(TED_C4_ASR)):
        return TED_C4_ASR
    if name == "auto" and have(TED_C3_ASR):
        return TED_C3_ASR
    if name == "big" or (name == "auto" and have(BIG_ASR)):
        return BIG_ASR
    return AsrCfg()


@dataclass
class PunctCfg:
    """Đặt dấu câu + chữ hoa cho chữ ASR (sherpa-onnx online punct, CNN-BiLSTM, ~7 MB)."""
    dir: Path = MODELS / "sherpa-onnx-online-punct-en-2024-08-06"
    model: str = "model.int8.onnx"
    enabled: bool = True


@dataclass
class SegCfg:
    """Tách câu ngay khi người nói chưa dừng (VAD chưa báo hết câu)."""
    right_ctx: int = 2      # dấu chấm chỉ tin được khi đã nghe thêm ít nhất n từ sau nó
    min_words: int = 3      # câu ngắn hơn thì gộp vào câu sau ("Yes. So ..." → không tách)
    max_words: int = 24     # câu dài hơn thì cắt mềm: dấu phẩy, rồi từ nối, rồi cắt cứng
    min_split: int = 8      # không cắt mềm ra mảnh ngắn hơn số từ này
    # VAD báo dừng xong thì đợi thêm vài chunk rồi mới chốt, để Zipformer kịp nhả các từ cuối
    # (timestamp của nó trễ ~0,4 s).
    end_wait_chunks: int = 2


_FT_DIR = MODELS / "opus-mt-en-vi-ft-ct2"
_MT_DIR = _FT_DIR if (_FT_DIR / "model.bin").exists() else MODELS / "opus-mt-en-vi-ct2"
_MT_TOK = str(_FT_DIR) if (_FT_DIR / "model.bin").exists() else "Helsinki-NLP/opus-mt-en-vi"


@dataclass
class MtCfg:
    kind: str = "marian"
    # Marian đã finetune (E7: IWSLT + PhoMT, nhiễu ASR, train kèm ">>vie<<"; BAO_CAO_THUC_NGHIEM.md mục 2.4) nếu đã triển khai
    # bằng training/scripts/deploy_mt.py; không thì Marian gốc. A chỉ dùng Marian: đã thử NLLB nhưng quá chậm cho realtime trên CPU (A5, báo cáo mục 8).
    ct2_dir: Path = _MT_DIR
    hf_name: str = _MT_TOK                  # tokenizer (thư mục model đã triển khai có sẵn tokenizer)
    # Marian opus-mt-en-vi dịch tốt hơn khi có token ngôn ngữ đích ở đầu câu (đo trên 300 câu IWSLT dev:
    # BLEU ~23,2 → ~27,6; hay giữ được trạng từ thời gian, thuật ngữ mà bản không có token bỏ mất).
    target_token: str = ">>vie<<"
    intra_threads: int = 4
    # Tự giữ nguyên tên riêng khi dịch bản chốt (engine/names.py). TẮT mặc định: trên IWSLT dev giảm lỗi tên riêng 3,09 → 1,29%
    # mà không hại BLEU/COMET, nhưng trên giọng thật (PhoST dev, cả pipeline A) BLEU 32,24 → 31,88 vì giữ nhầm cụm lẽ ra phải dịch
    # ("King Babur", "Tinkering School"); BAO_CAO_THUC_NGHIEM.md mục 7.5.
    protect_names: bool = False
    draft_beam: int = 1                    # bản tạm: nhanh
    final_beam: int = 4                    # bản chốt: chất lượng


@dataclass
class WhisperCfg:
    """Lượt hai: nhận dạng lại âm thanh của từng câu đã tách để sửa lỗi nghe nhầm của Zipformer."""
    model: str = "small.en"                # "off" | "tiny.en" | "base.en" | "small.en" | "medium.en"
    root: Path = MODELS / "whisper"        # model tự tải về đây ở lần dùng đầu (cần Internet một lần)
    compute_type: str = "int8"
    cpu_threads: int = 4
    # beam 3 (thí nghiệm A6 trên PhoST dev): WER 5,21 → 4,64%, BLEU +0,65 so với beam 1; beam 1 chỉ đủ tốt trên giọng đọc máy.
    beam: int = 3
    allowed: tuple = ("off", "tiny.en", "base.en", "small.en", "medium.en")
    # Đưa Whisper thêm `pad_s` âm thanh mỗi bên điểm cắt, rồi chỉ giữ từ có điểm giữa nằm trong câu.
    # Điểm cắt ước lượng từ timestamp Zipformer lệch ±0,15 s; cắt sát thì Whisper nhận nửa từ của câu bên cạnh.
    pad_s: float = 0.4
    # Máy yếu: nếu câu đến nhanh hơn Whisper xử lý, hàng đợi dài dần và bản chốt trễ mãi. Khi còn từ
    # `max_backlog` câu chờ trở lên thì bỏ lượt hai cho câu cũ nhất (dùng bản Zipformer) để đuổi kịp.
    max_backlog: int = 3


@dataclass
class PolicyCfg:
    k: int = 4            # đợi tối thiểu k từ ổn định mới dịch lần đầu
    step: int = 2         # sau đó cứ thêm >= step từ mới thì dịch lại
    hold_last: int = 1    # bỏ n từ cuối của partial (ASR hay sửa từ cuối)
    max_words: int = 40   # an toàn: câu đang mở đã được Segmenter giữ dưới SegCfg.max_words
    # Ép bản dịch tạm mới bắt đầu bằng phần đã khoá (target_prefix của CTranslate2): phần chữ đậm trên
    # màn hình không bao giờ bị rút lại. Bản chốt vẫn dịch lại cả câu nên lỗi khoá sớm sẽ được sửa.
    force_prefix: bool = True


@dataclass
class StabilizerCfg:
    agree: int = 2        # prefix phải trùng qua N bản dịch liên tiếp mới khoá (LocalAgreement-N)


@dataclass
class Cfg:
    audio: AudioCfg = field(default_factory=AudioCfg)
    vad: VadCfg = field(default_factory=VadCfg)
    asr: AsrCfg = field(default_factory=pick_asr)
    punct: PunctCfg = field(default_factory=PunctCfg)
    seg: SegCfg = field(default_factory=SegCfg)
    mt: MtCfg = field(default_factory=MtCfg)
    whisper: WhisperCfg = field(default_factory=WhisperCfg)
    policy: PolicyCfg = field(default_factory=PolicyCfg)
    stab: StabilizerCfg = field(default_factory=StabilizerCfg)
