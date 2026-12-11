"""Cấu hình trung tâm cho Pipeline A (dịch âm thanh trực tiếp). Sửa ở đây, không rải hằng số trong code.

Mọi model đều là bản PRETRAINED tải sẵn, không finetune:
  - Silero VAD (silero_vad.onnx)                            phát hiện giọng nói
  - Zipformer streaming tiếng Anh (sherpa-onnx, 2023-06-26) nhận dạng giọng nói luồng (partial)
  - CNN-BiLSTM thêm dấu câu + chữ hoa (sherpa-onnx, 2024-08-06)
  - faster-whisper small.en                                 nghe lại một lần khi hết câu
  - Marian Helsinki-NLP/opus-mt-en-vi (CTranslate2 INT8)    dịch máy
Tải tất cả: python tools/download_models.py && python tools/convert_mt.py
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"

SAMPLE_RATE = 16000          # mọi khâu sau "Tiền xử lý" đều làm việc ở 16 kHz mono float32 [-1, 1]


@dataclass
class CaptureCfg:
    """Khâu 1. Thu âm thanh đang phát trên máy (WASAPI loopback trên Windows)."""
    chunk_ms: int = 120                   # mỗi lần đọc 100–160 ms: nhỏ thì trễ thấp nhưng tốn CPU hơn
    device_rate: int = 48000              # tần số lấy mẫu của card âm thanh (loopback thường là 48 kHz)
    speaker: str | None = None            # None = loa mặc định; hoặc một phần tên loa (xem: python main.py --list)


@dataclass
class PreCfg:
    """Khâu 2. Tiền xử lý: về mono 16 kHz, lọc thông cao, khử nhiễu nhẹ."""
    highpass_hz: float = 80.0             # bỏ tiếng ù tần thấp (quạt, điện) — giọng người > 85 Hz
    rnnoise: bool = False                 # bật RNNoise nếu đã `pip install pyrnnoise` (tắt: chỉ lọc thông cao)
    # Giọng TTS/âm thanh từ video thường đã sạch, RNNoise đôi khi làm mất phụ âm cuối → mặc định tắt.


@dataclass
class VadCfg:
    """Khâu 3. Silero VAD: biết lúc nào có người nói và lúc nào hết một đoạn nói."""
    model: Path = MODELS / "silero_vad.onnx"
    threshold: float = 0.5                # xác suất là tiếng nói > ngưỡng này thì tính là "đang nói"
    min_silence: float = 0.55             # im lặng lâu hơn (giây) thì coi là hết đoạn → chốt câu, gọi Whisper
    min_silence_early: float = 0.30       # khi bật "Whisper chạy sớm": chốt đoạn nhanh hơn
    min_speech: float = 0.25              # đoạn nói ngắn hơn bị coi là tiếng động, bỏ
    max_speech: float = 15.0              # đoạn nói dài hơn thì VAD cắt cưỡng bức (giữ Whisper nhanh)
    window: int = 512                     # Silero nhận từng cửa sổ 512 mẫu (32 ms ở 16 kHz)


@dataclass
class AsrCfg:
    """Khâu 4. Zipformer transducer streaming (k2/icefall, chạy bằng sherpa-onnx)."""
    dir: Path = MODELS / "sherpa-onnx-streaming-zipformer-en-2023-06-26"
    suffix: str = "-epoch-99-avg-1-chunk-16-left-128.int8.onnx"
    threads: int = 2
    # modified_beam_search cho phép "hotwords" (cộng điểm cho chuỗi token của thuật ngữ khi giải mã);
    # greedy_search nhanh hơn một chút nhưng không dùng được hotwords.
    decoding: str = "modified_beam_search"
    hotwords_score: float = 2.5
    # Model thêm dấu câu + chữ hoa cho chữ Zipformer (Zipformer ra chữ HOA, không dấu câu).
    punct_dir: Path = MODELS / "sherpa-onnx-online-punct-en-2024-08-06"


@dataclass
class WhisperCfg:
    """Khâu 4b. Whisper chốt câu: nghe lại đúng đoạn âm thanh của câu một lần khi hết câu."""
    model: str = "small.en"               # off | tiny.en | base.en | small.en | distil-small.en (tải về models/whisper)
    root: Path = MODELS / "whisper"
    compute_type: str = "int8"
    threads: int = 4
    beam: int = 5
    use_context_prompt: bool = True       # đưa 2–3 câu trước làm initial_prompt (tên riêng, văn phong nhất quán)
    # [tối ưu] "sentence": cắt âm thanh của từng câu theo mốc thời gian của Zipformer, gửi Whisper ngay khi câu được chốt.
    #          "segment": đợi VAD báo hết đoạn nói (đoạn có thể dài tới 15 s nếu người nói liền mạch).
    unit: str = "sentence"
    # [tối ưu] encoder Whisper luôn xử lý cửa sổ 30 s dù âm thanh chỉ 3 s → nhiều câu đang chờ thì ghép vào một lần chạy.
    # Ghép quá dài thì Whisper hay bỏ sót cả câu (đo: ghép 23 s mất 2/7 câu) → giới hạn 12 s.
    batch_max_s: float = 12.0             # 0 = không ghép


@dataclass
class CorrectCfg:
    """Khâu 5. Sửa lỗi nghe nhầm theo glossary: "pie torch" → "PyTorch", "get hub" → "GitHub"."""
    min_len: int = 5                      # thuật ngữ ngắn hơn (theo số chữ cái) chỉ sửa khi khớp đúng, không so mờ
    threshold: float = 0.80               # độ giống (0..1) tối thiểu sau khi chuẩn hoá phát âm
    max_hotwords: int = 300               # số thuật ngữ đưa vào Zipformer làm hotwords


@dataclass
class PolicyCfg:
    """Khâu 6. Policy dịch / đợi (wait-k). Các giá trị này đổi được trong tab Cài đặt của app."""
    k: int = 4                            # đợi đủ k từ tiếng Anh rồi mới bắt đầu dịch
    step: int = 2                         # sau đó cứ có thêm `step` từ mới thì dịch lại
    hold_last: int = 1                    # bỏ `hold_last` từ cuối của partial (Zipformer hay sửa từ cuối)
    vi_per_en: float = 1.3                # 1 từ tiếng Anh ≈ 1,3 âm tiết tiếng Việt; dùng để cắt bản dịch theo wait-k
    max_words: int = 40                   # câu chưa có dấu kết thúc mà dài quá thì chốt cưỡng bức
    # [thử nghiệm bước 2] không dịch khi phần nghe được đang dở ở từ chức năng (mạo từ, giới từ, liên từ, trợ động từ):
    # "the red" dịch sớm ra "cái đỏ" rồi đổi thành "chiếc xe đỏ" khi từ "car" tới. Mặc định tắt cho tới khi có số đo.
    hold_function_words: bool = False
    max_function_hold: int = 3            # bỏ tối đa chừng này từ chức năng ở cuối
    # [thử nghiệm bước 6] mệnh đề đã xong (kết thúc bằng , ; :) thì dịch một lần bằng beam của bản chốt rồi khoá luôn,
    # các lần dịch tạm sau chỉ còn phải đoán phần mệnh đề đang nói dở. Mệnh đề phải dài ít nhất `clause_min_words` từ.
    clause_lock: bool = False
    clause_min_words: int = 4


@dataclass
class StabCfg:
    """Khâu 8. Stabilizer: chỉ "khoá" phần đầu bản dịch đã giống nhau ở `agree` lần dịch liên tiếp."""
    agree: int = 2


@dataclass
class MtCfg:
    """Khâu 7. Marian opus-mt-en-vi gốc (pretrained), CTranslate2 INT8, CPU."""
    ct2_dir: Path = MODELS / "opus-mt-en-vi-ct2"   # tools/convert_mt.py chép cả tokenizer vào đây
    hf_name: str = "Helsinki-NLP/opus-mt-en-vi"    # chỉ dùng khi thư mục trên thiếu tokenizer
    # Token ngôn ngữ đích. Marian opus-mt-en-vi gốc dịch tốt hơn hẳn khi câu nguồn bắt đầu bằng ">>vie<<"
    # (không có token thì đôi khi bỏ từ, dịch "Machine learning" → "Việc học").
    target_token: str = ">>vie<<"
    threads: int = 4
    beam_draft: int = 1                   # bản dịch tạm: greedy cho nhanh (dịch lại nhiều lần mỗi câu)
    beam_prov: int = 4                    # bản chốt tạm (khi có Whisper, sẽ bị thay sau 1–3 s)
    beam_final: int = 4                   # bản chốt
    force_prefix: bool = True             # [tối ưu] ép bản tạm bắt đầu bằng phần đã khoá → không bao giờ nhảy chữ đã khoá
    bounded_draft: bool = True            # [tối ưu] bản tạm chỉ giải mã đủ số âm tiết wait-k cho phép
    cache_size: int = 512                 # nhớ bản dịch các prefix vừa dịch (partial lặp lại liên tục)
    # [thử nghiệm bước 3] chữ ở phần ĐUÔI (chưa khoá) của bản tạm mà model kém chắc (xác suất của mảnh kém nhất < ngưỡng này)
    # thì không hiện, cắt từ chữ đó trở đi. 0 = tắt. Tốn thêm một lượt chấm điểm mỗi lần dịch tạm.
    draft_min_conf: float = 0.0
    # [thử nghiệm bước 4] câu có thuật ngữ glossary: đổi thuật ngữ trong phần đã khoá thành đúng chỗ giữ rồi vẫn ép prefix,
    # thay vì bỏ ép prefix (cách cũ, làm câu có thuật ngữ nhảy chữ nhiều hơn câu thường).
    prefix_with_glossary: bool = False


@dataclass
class ContextCfg:
    """Context Manager: nhớ 3–5 câu trước."""
    size: int = 4
    # Marian gốc dịch từng câu độc lập. "concat" = thử dịch "câu trước + câu này" rồi cắt bỏ phần của câu trước
    # (chỉ nhận khi cắt được chắc chắn). Mặc định tắt — xem README mục "Context Manager" để hiểu vì sao.
    mt_mode: str = "off"                  # off | concat


@dataclass
class Cfg:
    capture: CaptureCfg = field(default_factory=CaptureCfg)
    pre: PreCfg = field(default_factory=PreCfg)
    vad: VadCfg = field(default_factory=VadCfg)
    asr: AsrCfg = field(default_factory=AsrCfg)
    whisper: WhisperCfg = field(default_factory=WhisperCfg)
    correct: CorrectCfg = field(default_factory=CorrectCfg)
    policy: PolicyCfg = field(default_factory=PolicyCfg)
    stab: StabCfg = field(default_factory=StabCfg)
    mt: MtCfg = field(default_factory=MtCfg)
    context: ContextCfg = field(default_factory=ContextCfg)
    early_whisper: bool = False           # "Cho Whisper chạy sớm" trong tab Cài đặt
    # [tối ưu] chia nhân CPU cho các khâu chạy song song thay vì để mỗi khâu tự lấy 2–4 luồng rồi tranh nhau
    auto_threads: bool = True
    reuse_same: bool = True               # [tối ưu] Whisper nghe ra đúng như Zipformer → dùng lại bản dịch, không dịch lại

    def __post_init__(self):
        if self.auto_threads:
            self.split_threads()

    def split_threads(self, cores: int | None = None) -> None:
        """Ngân sách luồng: Zipformer chạy liên tục (1 luồng là đủ, RTF ~0,15); Marian bản tạm cần trễ thấp;
        Whisper chạy theo đợt. Tổng số luồng không vượt số nhân, để các khâu không giành CPU của nhau."""
        import os
        n = cores or os.cpu_count() or 2
        self.asr.threads = 1 if n <= 4 else 2
        self.mt.threads = max(1, min(4, n // 2))
        self.whisper.threads = max(1, n - self.asr.threads - self.mt.threads)

    def apply_settings(self, s: dict) -> None:
        """Áp lệnh {"cmd":"config",...} từ backend (tên trường theo AppSettings của .NET)."""
        p = self.policy
        p.k = int(s.get("k", p.k))
        p.step = int(s.get("step", p.step))
        p.hold_last = int(s.get("holdLast", p.hold_last))
        self.stab.agree = int(s.get("agree", self.stab.agree))
        self.whisper.model = str(s.get("whisper", self.whisper.model) or "small.en")
        self.early_whisper = bool(s.get("earlyWhisper", self.early_whisper))
