"""Dịch EN→VI bằng CTranslate2 INT8 (cùng lõi Marian/NLLB với Pipeline A và C), thêm bộ nhớ bản dịch.

Chữ trên màn hình/phụ đề cứng lặp lại qua nhiều khung, và OCR có thể đọc lệch 1–2 ký tự giữa các khung.
Nhớ bản dịch theo đoạn chữ (khớp gần đúng) giúp không dịch lại và bản dịch trên màn hình không nhảy.
"""
from __future__ import annotations
import difflib
import threading
from collections import OrderedDict
from .config import MtCfg, find_mt_dir

_END = (".", "?", "!", "…", ":", ";")


def prepare(text: str) -> str:
    """Marian cần chữ hoa đầu câu và dấu kết câu, thiếu thì hay lặp từ hoặc dịch dở."""
    text = " ".join(text.split())
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    if not text.endswith(_END) and len(text.split()) >= 3:
        text += "."
    return text


class Translator:
    def __init__(self, cfg: MtCfg):
        import ctranslate2
        from transformers import AutoTokenizer
        self.cfg = cfg
        self.ct2 = ctranslate2.Translator(str(find_mt_dir(cfg)), device="cpu", compute_type="int8",
                                          inter_threads=1, intra_threads=cfg.intra_threads)
        if cfg.kind == "nllb":
            self.tok = AutoTokenizer.from_pretrained(cfg.hf_name, src_lang="eng_Latn")
            self._prefix = ["vie_Latn"]
        else:
            self.tok = AutoTokenizer.from_pretrained(cfg.hf_name)
            self._prefix = None
        tt = cfg.target_token if cfg.kind == "marian" else ""
        self._lang = tt if tt and tt in self.tok.get_vocab() else ""

    def translate_batch(self, texts: list[str]) -> list[str]:
        if not texts:
            return []
        srcs = []
        for t in texts:
            s = prepare(t)
            if self._lang:
                s = self._lang + " " + s
            srcs.append(self.tok.convert_ids_to_tokens(self.tok.encode(s)))
        res = self.ct2.translate_batch(srcs, target_prefix=[self._prefix] * len(srcs) if self._prefix else None,
                                       beam_size=self.cfg.beam, max_decoding_length=256, repetition_penalty=1.1)
        out = []
        for t, r in zip(texts, res):
            toks = r.hypotheses[0][1:] if self._prefix else r.hypotheses[0]
            vi = self.tok.decode(self.tok.convert_tokens_to_ids(toks), skip_special_tokens=True).strip()
            added_dot = prepare(t).endswith(".") and not t.rstrip().endswith(_END)
            if added_dot and vi.endswith("."):
                vi = vi[:-1]                     # dấu chấm do ta tự thêm thì bỏ khỏi bản dịch
            out.append(vi)
        return out

    def translate(self, text: str) -> str:
        return self.translate_batch([text])[0] if text.strip() else ""


class CachedTranslator:
    """Bọc Translator: nhớ bản dịch theo đoạn chữ; đoạn mới gần giống đoạn đã gặp thì dùng lại."""

    def __init__(self, mt, cfg: MtCfg):
        self.mt, self.cfg = mt, cfg
        self._cache: OrderedDict[str, str] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = self.misses = 0

    @staticmethod
    def _key(text: str) -> str:
        return " ".join(text.lower().split())

    def lookup(self, text: str) -> str | None:
        k = self._key(text)
        with self._lock:
            if k in self._cache:
                self._cache.move_to_end(k)
                return self._cache[k]
            # khớp gần đúng với ~50 đoạn mới nhất (OCR đọc lệch vài ký tự giữa các khung)
            for old in list(self._cache.keys())[-50:][::-1]:
                if abs(len(old) - len(k)) <= max(3, len(k) // 10) and \
                        difflib.SequenceMatcher(None, old, k).ratio() >= self.cfg.fuzzy_ratio:
                    return self._cache[old]
        return None

    def store(self, text: str, vi: str) -> None:
        with self._lock:
            self._cache[self._key(text)] = vi
            while len(self._cache) > self.cfg.cache_size:
                self._cache.popitem(last=False)

    def translate_many(self, texts: list[str], translate_one=None) -> list[str]:
        """Dịch nhiều đoạn; chỉ gọi model cho đoạn chưa có trong bộ nhớ.
        `translate_one(text, fn)`: dùng để chen glossary (giữ chỗ thuật ngữ) quanh lời gọi model."""
        out: list[str | None] = [self.lookup(t) for t in texts]
        todo = [i for i, v in enumerate(out) if v is None]
        self.hits += len(texts) - len(todo); self.misses += len(todo)
        if todo:
            if translate_one is None:
                vis = self.mt.translate_batch([texts[i] for i in todo])
            else:
                vis = [translate_one(texts[i], self.mt.translate) for i in todo]
            for i, vi in zip(todo, vis):
                out[i] = vi
                self.store(texts[i], vi)
        return [v or "" for v in out]

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
