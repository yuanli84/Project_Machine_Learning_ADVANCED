"""Dịch máy EN→VI bằng CTranslate2 INT8 (Marian hoặc NLLB)."""
from __future__ import annotations
import ctranslate2
from transformers import AutoTokenizer
from .config import MtCfg


_END = (".", "?", "!", "…")


def prepare(text: str) -> str:
    """Chuẩn hoá đầu vào ASR (chữ thường, không dấu câu) cho model dịch.

    Marian en-vi sinh rác/lặp từ nếu câu không có chữ hoa đầu câu và dấu kết
    câu; thêm hai thứ này là đủ để nó dịch ổn định.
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
        # Token ngôn ngữ đích của Marian (">>vie<<"), chỉ thêm nếu tokenizer biết token đó.
        tt = cfg.target_token if cfg.kind == "marian" else ""
        self._lang = tt if tt and tt in self.tok.get_vocab() else ""

    def _target_tokens(self, text: str) -> list[str]:
        ids = self.tok(text_target=text).input_ids
        return [t for t in self.tok.convert_ids_to_tokens(ids) if t not in ("</s>", "<pad>")]

    def translate(self, text: str, final: bool = False, prefix: str = "") -> str:
        """Dịch một câu. `prefix`: phần bản dịch bắt buộc giữ nguyên ở đầu (bản tạm đã khoá),
        model chỉ dịch tiếp phần sau, nên chữ đã khoá trên màn hình không bao giờ bị đổi."""
        text = text.strip()
        if not text:
            return ""
        src_text = prepare(text)
        if self._lang:
            src_text = self._lang + " " + src_text
        src = self.tok.convert_ids_to_tokens(self.tok.encode(src_text))
        tp = list(self._prefix[0]) if self._prefix else []
        if prefix.strip():
            tp += self._target_tokens(prefix.strip())
        res = self.ct2.translate_batch(
            [src],
            target_prefix=[tp] if tp else None,
            beam_size=self.cfg.final_beam if final else self.cfg.draft_beam,
            max_decoding_length=256,
            repetition_penalty=1.1,
        )[0].hypotheses[0]
        if self._prefix:
            res = res[1:]                        # bỏ token ngôn ngữ đích
        out = self.tok.decode(self.tok.convert_tokens_to_ids(res), skip_special_tokens=True).strip()
        if not final:
            out = out.rstrip(".")      # bản tạm: câu chưa xong nên bỏ dấu chấm ta tự thêm
        return out
