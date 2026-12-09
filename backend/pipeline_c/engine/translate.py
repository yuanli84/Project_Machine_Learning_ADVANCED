"""Dịch máy EN→VI bằng CTranslate2 INT8 (Marian hoặc NLLB)."""
from __future__ import annotations
import ctranslate2
from transformers import AutoTokenizer
from .config import MtCfg


_END = (".", "?", "!", "…")


def prepare(text: str) -> str:
    """Chuẩn hoá câu trước khi dịch.

    Marian en-vi sinh rác/lặp từ nếu câu không có chữ hoa đầu câu và dấu kết câu
    (hay gặp khi câu bị tách ở dấu phẩy); thêm hai thứ này là đủ để nó dịch ổn định.
    """
    text = " ".join(text.split())
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    text = text.replace(" i ", " I ").replace(" i'", " I'")
    if not text.endswith(_END):
        text += "."
    return text


class Translator:
    def __init__(self, cfg: MtCfg):
        self.cfg = cfg
        self.ct2 = ctranslate2.Translator(str(cfg.ct2_dir), device="cpu", compute_type="int8",
                                          inter_threads=1, intra_threads=cfg.intra_threads)
        if cfg.kind == "nllb":
            self.tok = AutoTokenizer.from_pretrained(cfg.hf_name, src_lang="eng_Latn")
            self._prefix = [["vie_Latn"]]
        else:
            self.tok = AutoTokenizer.from_pretrained(cfg.hf_name)
            self._prefix = None
        tt = cfg.target_token if cfg.kind == "marian" else ""
        self._lang = tt if tt and tt in self.tok.get_vocab() else ""

    def translate(self, text: str) -> str:
        text = text.strip()
        if not text:
            return ""
        s = prepare(text)
        if self._lang:
            s = self._lang + " " + s
        src = self.tok.convert_ids_to_tokens(self.tok.encode(s))
        res = self.ct2.translate_batch(
            [src],
            target_prefix=self._prefix,
            beam_size=self.cfg.beam,
            max_decoding_length=256,
            repetition_penalty=1.1,
        )[0].hypotheses[0]
        if self._prefix:
            res = res[1:]                        # bỏ token ngôn ngữ đích
        return self.tok.decode(self.tok.convert_tokens_to_ids(res), skip_special_tokens=True).strip()
