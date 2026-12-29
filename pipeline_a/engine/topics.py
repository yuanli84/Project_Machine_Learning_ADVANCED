"""Chọn glossary chủ đề từ câu ngữ cảnh người dùng gõ (khung chat), ví dụ "đang xem F1 chặng Monaco" -> ["f1"].

Hai bước (lựa chọn của người làm đề tài: kết hợp):
1. Từ khoá: mỗi chủ đề nhỏ có danh sách từ khoá Việt + Anh (glossary/topics.json), so theo ranh giới từ, không phân biệt hoa
   thường. Câu có dấu tiếng Việt thì so CÓ dấu; câu gõ không dấu ("xem bong da") thì so sau khi bỏ dấu. (So bỏ dấu với mọi câu
   từng gây bật nhầm: "ma lúc nửa đêm" khớp "mã lực", "cuộc sống" khớp từ khoá tiếng Anh "song".)
   Khớp được thì dùng luôn: nhanh, giải thích được ("vì có từ 'F1'").
2. Không khớp từ khoá nào: model embedding đa ngôn ngữ (paraphrase-multilingual-MiniLM-L12-v2, ONNX INT8) so nghĩa câu với
   từng chủ đề; lấy chủ đề gần nhất nếu đủ gần (ngưỡng SIM_MIN), cùng các chủ đề sát nút (trong SIM_MARGIN).
   Điểm của một chủ đề = 0,5 × (độ giống cao nhất với từng "mẫu": tên, mô tả, từng từ khoá)
                       + 0,5 × (độ giống với cả đoạn tên + mô tả + từ khoá).
   So trên câu thử (tập dev): chỉ mô tả 166/228 đúng top-1; cách kết hợp này 198/228 (glossary/check_topics.py).
   Model chỉ nạp khi cần lần đầu. Thiếu model thì chỉ dùng từ khoá.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from pathlib import Path

SIM_MIN = 0.48        # chọn theo phân bố điểm của riêng embedding: câu ngoài chủ đề cao nhất 0,46 (ưu tiên không bật nhầm)
SIM_MARGIN = 0.03
MAX_TOPICS = 3


def norm(s: str) -> str:
    """Viết thường, chuẩn NFC, gộp khoảng trắng (giữ dấu)."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s).lower()).strip()


def fold(s: str) -> str:
    """Bỏ dấu tiếng Việt, viết thường: 'Bóng Đá' -> 'bong da'."""
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()


class TopicClassifier:
    def __init__(self, topics_json: Path, model_dir: Path | None = None):
        d = json.loads(Path(topics_json).read_text(encoding="utf-8"))
        self.topics = d["topics"]
        self.names = {t["id"]: t["name"] for t in self.topics}
        self.parents = {p["id"]: p["name"] for p in d.get("parents", [])}
        self._kw = []        # (chủ đề, từ khoá, mẫu so có dấu, mẫu so bỏ dấu)
        for t in self.topics:
            for k in t.get("keywords", []) + t.get("entities", []):
                lk, fk = norm(k), fold(k)
                # từ khoá tiếng Anh khớp cả số nhiều ("vaccine" khớp "vaccines", "flight" khớp "flights")
                plural = r"(?:s|es)?" if fk[-1:].isalpha() and lk == fk else ""
                mk = lambda x: re.compile(r"(?<![\w])" + re.escape(x) + plural + r"(?![\w])")
                self._kw.append((t["id"], lk, mk(lk), mk(fk)))
        self.model_dir = Path(model_dir) if model_dir else None
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._sess_tmp = None
        self._sess = self._tok = self._proto = None

    # ---------- bước 1: từ khoá ----------
    def keyword_hits(self, text: str) -> dict[str, list[str]]:
        n = norm(text)
        accented = n != fold(text)           # câu có dấu tiếng Việt (hoặc chữ đ)
        f = n if accented else fold(text)
        hits: dict[str, list[str]] = {}
        for tid, kw, pat_acc, pat_fold in self._kw:
            if (pat_acc if accented else pat_fold).search(f):
                hits.setdefault(tid, []).append(kw)
        return hits

    # ---------- bước 2: embedding ----------
    def has_model(self) -> bool:
        return bool(self.model_dir) and (self.model_dir / "model.int8.onnx").exists()

    def _load(self) -> None:
        # nạp ngầm (luồng topics-warm) và lệnh classify có thể gọi cùng lúc: khoá riêng, và chỉ gán _sess khi mọi thứ đã sẵn sàng
        with self._load_lock:
            if self._sess is None:
                self._load_inner()

    def _load_inner(self) -> None:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        self._sess_tmp = ort.InferenceSession(str(self.model_dir / "model.int8.onnx"), so, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._sess_tmp.get_inputs()}
        self._tok = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
        self._tok.enable_truncation(128)
        self._tok.enable_padding()
        self._whole = self.embed([f"{t['name']}. {t.get('desc', '')} {', '.join(t.get('keywords', []))}" for t in self.topics])
        self._protos = [self.embed([t["name"], t.get("desc", "")] + list(t.get("keywords", []))) for t in self.topics]
        self._sess = self._sess_tmp

    def embed(self, texts: list[str]):
        import numpy as np
        enc = self._tok.encode_batch(texts)
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = (self._sess or self._sess_tmp).run(None, feed)[0]                       # (n, len, 384): token embeddings
        m = mask[..., None].astype(np.float32)
        v = (hidden * m).sum(1) / np.clip(m.sum(1), 1e-9, None)      # mean pooling như sentence-transformers
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def similarities(self, text: str) -> dict[str, float]:
        with self._lock:
            self._load()
            q = self.embed([text])[0]
        whole = self._whole @ q
        return {t["id"]: float(0.5 * (P @ q).max() + 0.5 * w) for t, P, w in zip(self.topics, self._protos, whole)}

    # ---------- chọn ----------
    def classify(self, text: str) -> dict:
        """-> {"topics": [id...], "method": "keyword"|"embedding"|"none", "why": {...}}"""
        text = (text or "").strip()
        if not text:
            return {"topics": [], "method": "none", "why": {}}
        hits = self.keyword_hits(text)
        if hits:
            score = {tid: sum(len(k.split()) for k in ks) for tid, ks in hits.items()}
            best = max(score.values())
            chosen = sorted((t for t in score if score[t] * 2 >= best), key=lambda t: -score[t])[:MAX_TOPICS]
            return {"topics": chosen, "method": "keyword", "why": {t: hits[t] for t in chosen}}
        if not self.has_model():
            return {"topics": [], "method": "none", "why": {}}
        sims = self.similarities(text)
        top = max(sims.values())
        if top < SIM_MIN:
            return {"topics": [], "method": "none", "why": {"best_sim": round(top, 3)}}
        chosen = sorted((t for t, s in sims.items() if s >= top - SIM_MARGIN), key=lambda t: -sims[t])[:MAX_TOPICS]
        return {"topics": chosen, "method": "embedding", "why": {t: round(sims[t], 3) for t in chosen}}
