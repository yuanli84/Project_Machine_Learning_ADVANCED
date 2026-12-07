"""Đặt dấu câu và chữ hoa cho đầu ra Zipformer (chữ thường, không dấu).

Không có dấu câu thì không biết câu kết thúc ở đâu khi người nói không dừng, và Marian dịch kém
vì nó được train trên câu có chữ hoa, dấu chấm. Model: sherpa-onnx-online-punct-en-2024-08-06
(CNN-BiLSTM, bản INT8 ~7 MB, ~15 ms cho một câu trên CPU).
"""
from __future__ import annotations
import re
from .config import PunctCfg


def _restore_i(words: list[str]) -> list[str]:
    return [re.sub(r"^i(?=$|'|[,.?!;:])", "I", w) for w in words]


class Punctuator:
    """punctuate(list từ thô) → list từ cùng độ dài, đã có dấu câu + chữ hoa."""

    def __init__(self, cfg: PunctCfg):
        import sherpa_onnx as so
        d = cfg.dir
        mc = so.OnlinePunctuationModelConfig(cnn_bilstm=str(d / cfg.model), bpe_vocab=str(d / "bpe.vocab"))
        self._p = so.OnlinePunctuation(so.OnlinePunctuationConfig(model_config=mc))

    def punctuate(self, words: list[str]) -> list[str]:
        if not words:
            return []
        out = self._p.add_punctuation_with_case(" ".join(words)).split()
        if len(out) != len(words):
            # Model đôi khi tách/gộp từ (rất hiếm). Khi đó không ánh xạ được về thời gian từng từ,
            # nên dùng bản không dấu cho an toàn.
            return NullPunctuator().punctuate(words)
        return _restore_i(out)


class NullPunctuator:
    """Dùng khi chưa tải model dấu câu: chỉ viết hoa đầu câu và "I"."""

    def punctuate(self, words: list[str]) -> list[str]:
        if not words:
            return []
        out = _restore_i(list(words))
        out[0] = out[0][:1].upper() + out[0][1:]
        return out


def make_punctuator(cfg: PunctCfg):
    if cfg.enabled and (cfg.dir / cfg.model).exists():
        return Punctuator(cfg)
    return NullPunctuator()
