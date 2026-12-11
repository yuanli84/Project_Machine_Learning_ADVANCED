"""Khâu 7. Dịch máy EN→VI: Marian Helsinki-NLP/opus-mt-en-vi GỐC (pretrained, không finetune), CTranslate2 INT8, CPU.

Marian = Transformer encoder-decoder cỡ base (6+6 lớp, ~75 triệu tham số), train trên OPUS. CTranslate2 chạy lại đúng
trọng số đó nhưng lượng tử hoá INT8 → ~75 MB, nhanh gấp vài lần PyTorch trên CPU, đủ để dịch lại prefix mỗi 2 từ.

Hai chi tiết quan trọng khi dùng Marian gốc:
  - Thêm token ">>vie<<" vào đầu câu nguồn: model này có nhiều ngôn ngữ đích trong vocab; có token thì dịch đầy đủ hơn
    hẳn (thử: không token "Machine learning is changing the world." → "Việc học là thay đổi thế giới.";
    có token → "Máy học đang thay đổi thế giới.").
  - Bản chốt: viết hoa chữ đầu + thêm dấu chấm nếu thiếu — Marian dễ lặp từ / dịch dở với câu cụt.
    Bản tạm (prefix chưa hết câu) thì KHÔNG thêm dấu chấm, để model không "đóng" câu quá sớm.
"""
from __future__ import annotations
import math
import threading
from collections import OrderedDict

from .config import MtCfg

_END = (".", "?", "!", "…")


def prepare(text: str, complete: bool) -> str:
    text = " ".join(text.split())
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    text = text.replace(" i ", " I ").replace(" i'", " I'")
    if complete and not text.endswith(_END):
        text += "."
    return text


class Translator:
    def __init__(self, cfg: MtCfg):
        import ctranslate2
        from transformers import AutoTokenizer
        if not (cfg.ct2_dir / "model.bin").exists():
            raise FileNotFoundError(f"Chưa có model dịch ở {cfg.ct2_dir}. Chạy: python tools/convert_mt.py")
        self.cfg = cfg
        self.ct2 = ctranslate2.Translator(str(cfg.ct2_dir), device="cpu", compute_type="int8",
                                          inter_threads=1, intra_threads=cfg.threads)
        tok_dir = cfg.ct2_dir if (cfg.ct2_dir / "source.spm").exists() else cfg.hf_name
        self.tok = AutoTokenizer.from_pretrained(str(tok_dir))
        tt = cfg.target_token
        self._lang = tt if tt and tt in self.tok.get_vocab() else ""
        self._lock = threading.Lock()
        self._cache: OrderedDict[tuple, str] = OrderedDict()

    def translate(self, text: str, beam: int = 4, complete: bool = True,
                  prefix: str = "", max_words: int = 0) -> str:
        """prefix: chữ Việt BẮT BUỘC ở đầu bản dịch (đã khoá trên màn hình) — model chỉ phải sinh tiếp phần sau.
        max_words: chỉ cần chừng này âm tiết (wait-k cắt bớt phần sau) → dừng giải mã sớm."""
        return self._run(text, beam, complete, prefix, max_words, False)[0]

    def translate_conf(self, text: str, beam: int = 1, complete: bool = False,
                       prefix: str = "", max_words: int = 0) -> tuple[str, list[float] | None]:
        """Như translate, kèm độ tin cậy từng chữ Việt (xác suất model gán cho mảnh kém chắc nhất của chữ đó, 0..1).
        Trả None cho độ tin cậy nếu không ghép được mảnh với chữ. Tốn thêm một lượt chấm điểm (score_batch)."""
        return self._run(text, beam, complete, prefix, max_words, True)

    def _run(self, text: str, beam: int, complete: bool, prefix: str, max_words: int, conf: bool):
        s = prepare(text, complete)
        if not s:
            return "", ([] if conf else None)
        key = (s, beam, prefix, max_words, conf)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
            src = (self._lang + " " + s) if self._lang else s
            tokens = self.tok.convert_ids_to_tokens(self.tok.encode(src))
            kw = {}
            n_prefix = 0
            if prefix:
                ids = self.tok(text_target=prefix)["input_ids"]
                ids = [i for i in ids if i != self.tok.eos_token_id]
                kw["target_prefix"] = [self.tok.convert_ids_to_tokens(ids)]
                n_prefix = len(ids)
            max_len = 256
            if max_words:
                # ~1,6 mảnh SentencePiece mỗi âm tiết tiếng Việt, +2 cho dấu câu; không cần sinh hết câu
                max_len = min(256, n_prefix + int(max_words * 1.6) + 2)
            hyp = self.ct2.translate_batch([tokens], beam_size=beam, max_decoding_length=max_len,
                                           repetition_penalty=1.1, **kw)[0].hypotheses[0]
            out = self.tok.decode(self.tok.convert_tokens_to_ids(hyp), skip_special_tokens=True).strip()
            truncated = bool(max_words) and len(hyp) >= max_len
            if truncated:                              # bị cắt giữa chừng: bỏ âm tiết cuối có thể còn dở
                out = " ".join(out.split()[:-1])
            confs = self._word_confidences(tokens, hyp, out) if conf else None
            self._cache[key] = (out, confs)
            if len(self._cache) > self.cfg.cache_size:
                self._cache.popitem(last=False)
            return out, confs

    def _word_confidences(self, src_tokens: list[str], hyp: list[str], out: str) -> list[float] | None:
        """Chấm điểm lại bản dịch vừa sinh (teacher forcing) để lấy xác suất từng mảnh, rồi gộp thành xác suất từng chữ
        (lấy mảnh kém chắc nhất). Mảnh bắt đầu bằng "▁" mở một chữ mới."""
        res = self.ct2.score_batch([src_tokens], [hyp])[0]
        probs = [math.exp(lp) for lp in res.log_probs[:len(hyp)]]        # bỏ mảnh kết thúc câu
        words: list[float] = []
        for tok, p in zip(hyp, probs):
            if tok.startswith("▁") or not words:
                words.append(p)
            elif any(c.isalnum() for c in tok):               # mảnh dấu câu dính vào chữ (",", ".") không tính vào độ tin cậy của chữ
                words[-1] = min(words[-1], p)
        n = len(out.split())
        return words[:n] if len(words) >= n else None

    def draft(self, text: str, prefix: str = "", max_words: int = 0) -> str:
        return self.translate(text, beam=self.cfg.beam_draft, complete=False, prefix=prefix, max_words=max_words)

    def draft_conf(self, text: str, prefix: str = "", max_words: int = 0) -> tuple[str, list[float] | None]:
        return self.translate_conf(text, beam=self.cfg.beam_draft, complete=False, prefix=prefix, max_words=max_words)

    def provisional(self, text: str) -> str:
        return self.translate(text, beam=self.cfg.beam_prov, complete=True)

    def final(self, text: str) -> str:
        return self.translate(text, beam=self.cfg.beam_final, complete=True)
