"""Khâu 4. ASR streaming: Zipformer transducer (pretrained trên LibriSpeech/GigaSpeech, k2-fsa), chạy bằng sherpa-onnx.

Vì sao streaming chứ không dùng thẳng Whisper:
  Whisper là encoder-decoder nhìn CẢ đoạn 30 s một lúc: muốn kết quả thì phải đợi hết câu. Zipformer streaming chỉ nhìn
  sang phải một khúc nhỏ (chunk 16 khung ≈ 320 ms) và giữ trạng thái bên trái (left 128 khung), nên cứ có âm thanh mới
  là có chữ mới ("partial") — đó là thứ làm phụ đề chạy theo người nói.

Transducer (RNN-T) giải mã thế nào: mỗi khung âm thanh, joiner(encoder, decoder) cho xác suất "token tiếp theo" hoặc
"blank" (chưa có chữ). modified_beam_search giữ vài giả thuyết song song; nhờ vậy cộng được điểm thưởng HOTWORDS:
khi một giả thuyết đang đi theo đúng chuỗi token của một thuật ngữ (▁PY TOR CH) thì được cộng `hotwords_score` mỗi
token, nên thuật ngữ hiếm "thắng" cách nghe phổ biến hơn ("PIE TORCH").

Zipformer ra chữ HOA, không dấu câu: "SO TODAY WE WILL TALK ABOUT". Model thứ hai (CNN-BiLSTM, pretrained) thêm dấu câu
và chữ hoa: "So today, we will talk about". Có dấu câu thì mới tách câu sớm được (khâu Policy) và Marian mới dịch ổn.
"""
from __future__ import annotations
from pathlib import Path

import numpy as np

from .config import AsrCfg, SAMPLE_RATE


def ensure_bpe_vocab(model_dir: Path) -> Path:
    """Hotwords của sherpa-onnx cần bpe.vocab (mỗi dòng: token<TAB>điểm); model chỉ kèm bpe.model → tự tạo."""
    vocab = model_dir / "bpe.vocab"
    if not vocab.exists():
        import sentencepiece as spm
        sp = spm.SentencePieceProcessor(model_file=str(model_dir / "bpe.model"))
        vocab.write_text("".join(f"{sp.id_to_piece(i)}\t{sp.get_score(i)}\n" for i in range(sp.vocab_size())),
                         encoding="utf-8")
    return vocab


class StreamingAsr:
    def __init__(self, cfg: AsrCfg):
        import sherpa_onnx
        d = cfg.dir
        if not (d / "tokens.txt").exists():
            raise FileNotFoundError(f"Chưa có model Zipformer ở {d}. Chạy: python tools/download_models.py")
        kw = {}
        if cfg.decoding == "modified_beam_search":
            kw = dict(hotwords_score=cfg.hotwords_score, modeling_unit="bpe", bpe_vocab=str(ensure_bpe_vocab(d)))
        self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(d / "tokens.txt"),
            encoder=str(d / f"encoder{cfg.suffix}"),
            decoder=str(d / f"decoder{cfg.suffix}"),
            joiner=str(d / f"joiner{cfg.suffix}"),
            num_threads=cfg.threads,
            sample_rate=SAMPLE_RATE,
            decoding_method=cfg.decoding,
            enable_endpoint_detection=False,     # hết câu do Silero VAD quyết định, không dùng endpoint của sherpa
            **kw,
        )
        self.hotwords_ok = bool(kw)
        self._hotwords = ""
        self.stream = self._new_stream()

        p = cfg.punct_dir
        self.punct = None
        if (p / "model.int8.onnx").exists():
            self.punct = sherpa_onnx.OnlinePunctuation(sherpa_onnx.OnlinePunctuationConfig(
                model_config=sherpa_onnx.OnlinePunctuationModelConfig(
                    cnn_bilstm=str(p / "model.int8.onnx"), bpe_vocab=str(p / "bpe.vocab"), num_threads=1)))

    # ------------------------------------------------------------------ hotwords
    def set_hotwords(self, words: list[str]) -> None:
        """Thuật ngữ (chữ HOA, cách nhau bởi '/') áp từ đoạn nói kế tiếp (mỗi đoạn một stream mới)."""
        self._hotwords = "/".join(words)

    def _new_stream(self):
        if self.hotwords_ok and self._hotwords:
            return self.rec.create_stream(hotwords=self._hotwords)
        return self.rec.create_stream()

    # ------------------------------------------------------------------ luồng
    def accept(self, x: np.ndarray) -> None:
        self.stream.accept_waveform(SAMPLE_RATE, x)
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)

    def partial(self) -> str:
        """Chữ của đoạn nói hiện tại tới thời điểm này (chữ HOA, chưa dấu câu)."""
        return self.rec.get_result(self.stream).strip()

    def word_times(self) -> list[tuple[float, float]]:
        """(lúc bắt đầu, lúc kết thúc) của từng từ trong partial, tính bằng giây từ đầu stream.
        Transducer phát token tại khung âm thanh nó "nghe ra" token đó → mốc thời gian gần đúng tới ~40 ms."""
        r = self.rec.get_result_all(self.stream)
        out: list[list[float]] = []
        for tok, t in zip(r.tokens, r.timestamps):
            if tok.startswith(" ") or not out:
                out.append([t, t])
            else:
                out[-1][1] = t
        return [(a, b) for a, b in out]

    def finish_segment(self) -> str:
        """Hết đoạn nói: xả phần âm thanh còn đợi nhìn sang phải, lấy chữ cuối cùng, mở stream mới cho đoạn sau."""
        self.stream.accept_waveform(SAMPLE_RATE, np.zeros(int(0.4 * SAMPLE_RATE), np.float32))
        self.stream.input_finished()
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        text = self.rec.get_result(self.stream).strip()
        self.stream = self._new_stream()
        return text

    # ------------------------------------------------------------------ dấu câu
    def punctuate(self, raw: str) -> str:
        """'SO TODAY WE WILL' → 'So today, we will'. Không có model dấu câu thì chỉ viết thường."""
        raw = " ".join(raw.lower().split())
        if not raw:
            return ""
        if self.punct is None:
            return raw
        return self.punct.add_punctuation_with_case(raw).strip()
