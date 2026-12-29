"""Bộ tách từ Marian gọn, chỉ cần `sentencepiece` (thay cho `transformers`, 97 MB) trong bản app đóng gói.

Làm đúng như `transformers.MarianTokenizer` (bản 5.17) ở những hàm mà translate.py dùng:
- câu nguồn: tách mã ngôn ngữ ">>xx<<" ở đầu ra riêng, phần còn lại qua source.spm, mảnh không có trong vocab thành <unk>, thêm </s>;
- `text_target=`: như trên nhưng dùng target.spm;
- giải mã: bỏ token đặc biệt, ghép mảnh bằng source.spm khi từ vựng dùng chung (separate_vocabs = false), không thì target.spm.
Đã kiểm trên toàn bộ IWSLT dev: token nguồn, token đích và câu giải mã trùng khớp hoàn toàn với transformers
(packaging/check_marian_tok.py).
"""
from __future__ import annotations

import json
from pathlib import Path

import sentencepiece as spm


class _Enc:
    def __init__(self, ids):
        self.input_ids = ids


class MarianTokenizerLite:
    def __init__(self, folder: str | Path):
        d = Path(folder)
        cfg = json.loads((d / "tokenizer_config.json").read_text(encoding="utf-8")) if (d / "tokenizer_config.json").exists() else {}
        self.separate = bool(cfg.get("separate_vocabs", False))
        self.vocab: dict[str, int] = json.loads((d / "vocab.json").read_text(encoding="utf-8"))
        self.inv = {v: k for k, v in self.vocab.items()}
        # đọc file bằng Python rồi nạp từ bytes: sentencepiece (C++) không mở được đường dẫn có dấu trên máy không bật UTF-8
        self.src = spm.SentencePieceProcessor(model_proto=(d / "source.spm").read_bytes())
        self.tgt = spm.SentencePieceProcessor(model_proto=(d / "target.spm").read_bytes())
        self.unk, self.eos, self.pad = cfg.get("unk_token", "<unk>"), cfg.get("eos_token", "</s>"), cfg.get("pad_token", "<pad>")
        self.special_ids = {self.vocab[t] for t in (self.unk, self.eos, self.pad) if t in self.vocab}

    @classmethod
    def from_pretrained(cls, folder):
        return cls(folder)

    def get_vocab(self) -> dict[str, int]:
        return self.vocab

    @staticmethod
    def _split_code(text: str):
        if text.startswith(">>") and (end := text.find("<<")) != -1:
            return [text[: end + 2]], text[end + 2:]
        return [], text

    def _ids(self, text: str, sp) -> list[int]:
        code, rest = self._split_code(text)
        toks = code + sp.encode(rest, out_type=str)
        u = self.vocab[self.unk]
        return [self.vocab.get(t, u) for t in toks] + [self.vocab[self.eos]]

    def encode(self, text: str) -> list[int]:
        return self._ids(text, self.src)

    def __call__(self, text: str | None = None, text_target: str | None = None):
        return _Enc(self._ids(text_target, self.tgt) if text_target is not None else self._ids(text, self.src))

    def convert_ids_to_tokens(self, ids):
        return [self.inv.get(i, self.unk) for i in ids]

    def convert_tokens_to_ids(self, tokens):
        u = self.vocab[self.unk]
        return [self.vocab.get(t, u) for t in tokens]

    def decode(self, ids, skip_special_tokens: bool = False) -> str:
        sp = self.tgt if self.separate else self.src
        if skip_special_tokens:
            ids = [i for i in ids if i not in self.special_ids]
        return sp.decode_pieces([self.inv.get(i, self.unk) for i in ids]).replace("\u2581", " ").strip()
