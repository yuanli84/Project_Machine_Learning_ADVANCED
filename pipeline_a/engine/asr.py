"""ASR streaming bằng sherpa-onnx Zipformer (transducer)."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import sherpa_onnx
from .config import AsrCfg


@dataclass
class AsrWord:
    text: str        # chữ thường, không dấu câu (đầu ra thô của Zipformer)
    t: float         # giây, tính từ đầu luồng ASR hiện tại (lúc từ được nhận ra, trễ hơn thực tế ~lag_s)


def _to_words(tokens, timestamps) -> list[AsrWord]:
    """Gộp token BPE thành từ: token bắt đầu bằng khoảng trắng / '▁' là đầu một từ mới."""
    words: list[AsrWord] = []
    for tok, ts in zip(tokens, timestamps):
        new = tok.startswith((" ", "▁"))
        piece = tok.replace("▁", " ").strip().lower()
        if not piece:
            continue
        if new or not words:
            words.append(AsrWord(piece, float(ts)))
        else:
            words[-1].text += piece
    return words


class Agc:
    """Tự cân bằng âm lượng cho Zipformer: ước lượng mức lời nói bằng trung bình trượt (chỉ trên chunk có tiếng, để không
    khuếch đại tiếng ồn lúc im lặng), rồi nhân hệ số target / mức đó, giới hạn trong [1, max_gain]."""

    FLOOR = 0.002          # ~ -54 dBFS: dưới mức này coi là im lặng, không cập nhật ước lượng

    def __init__(self, target: float, max_gain: float):
        self.target, self.max_gain, self.level = target, max_gain, 0.0

    def __call__(self, x: np.ndarray) -> np.ndarray:
        rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
        if rms > self.FLOOR:
            self.level = rms if self.level == 0 else 0.9 * self.level + 0.1 * rms
        if self.level == 0:
            return x
        g = min(self.max_gain, max(1.0, self.target / self.level))
        return np.clip(x * g, -1.0, 1.0).astype(np.float32) if g > 1.0 else x


class StreamingAsr:
    def __init__(self, cfg: AsrCfg, sample_rate: int = 16000, hotwords_file: str = ""):
        d, s = cfg.dir, cfg.suffix
        kw = dict(
            tokens=str(d / "tokens.txt"),
            encoder=str(d / f"encoder-{s}.onnx"),
            decoder=str(d / f"decoder-{s}.onnx"),
            joiner=str(d / f"joiner-{s}.onnx"),
            num_threads=cfg.num_threads,
            sample_rate=sample_rate,
            feature_dim=80,
            enable_endpoint_detection=False,   # hết câu do Silero VAD + Segmenter quyết định
        )
        if hotwords_file and (d / "bpe.model").exists():
            # Hotwords chỉ hoạt động với modified_beam_search và cần bpe.model (model lớn mới có).
            kw.update(decoding_method="modified_beam_search", hotwords_file=hotwords_file,
                      hotwords_score=1.5, modeling_unit="bpe", bpe_vocab=str(d / "bpe.model"))
        else:
            kw["decoding_method"] = "greedy_search"   # greedy: từ đã ra không bao giờ bị sửa lại
        self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(**kw)
        self.sr = sample_rate
        self.prime_s = cfg.prime_s
        self.agc = Agc(cfg.agc_target, cfg.agc_max_gain) if cfg.agc_target > 0 else None
        self.stream = self._new_stream()
        self._last = ""
        self.final_words: list[AsrWord] = []

    def _new_stream(self):
        st = self.rec.create_stream()
        if self.prime_s > 0:
            st.accept_waveform(self.sr, np.zeros(int(self.prime_s * self.sr), dtype=np.float32))
        return st

    def words(self) -> list[AsrWord]:
        r = self.rec.get_result_all(self.stream)
        return _to_words(r.tokens, [t - self.prime_s for t in r.timestamps])   # thời gian tính từ âm thanh thật

    def _text(self) -> str:
        return " ".join(w.text for w in self.words())

    def feed(self, samples: np.ndarray) -> str | None:
        """Đưa âm thanh vào. Trả về partial mới nếu có thay đổi, ngược lại None."""
        samples = samples.astype(np.float32, copy=False)
        if self.agc:
            samples = self.agc(samples)
        self.stream.accept_waveform(self.sr, samples)
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        t = self._text()
        if t and t != self._last:
            self._last = t
            return t
        return None

    def finish(self) -> str:
        """Hết luồng: đệm im lặng để đẩy hết token, lấy bản cuối rồi reset.

        Danh sách từ kèm thời gian của bản cuối nằm ở `final_words`.
        """
        pad = np.zeros(int(0.4 * self.sr), dtype=np.float32)
        self.stream.accept_waveform(self.sr, pad)
        self.stream.input_finished()
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        self.final_words = self.words()
        self.stream = self._new_stream()
        self._last = ""
        return " ".join(w.text for w in self.final_words)
