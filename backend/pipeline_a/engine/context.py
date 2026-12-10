"""Context Manager: nhớ 3–5 câu trước (tiếng Anh + bản dịch).

Ngữ cảnh được dùng ở hai chỗ:

1. Cho Whisper (CÓ TÁC DỤNG RÕ): 2–3 câu trước làm `initial_prompt`. Whisper là model ngôn ngữ có điều kiện nên
   thấy "PyTorch" ở câu trước thì câu sau dễ viết đúng "PyTorch", giữ văn phong / cách viết hoa nhất quán.

2. Cho Marian (THỬ NGHIỆM, mặc định tắt, `ContextCfg.mt_mode = "concat"`): Marian gốc được train trên từng câu độc lập,
   không có đầu vào "ngữ cảnh". Mẹo duy nhất không cần finetune là dịch "câu trước + câu này" rồi cắt bỏ phần đầu
   bản dịch ứng với câu trước. Cắt chỉ chắc chắn khi phần đầu giống bản dịch cũ của câu trước (≥ 80%); không thì
   bỏ, dùng bản dịch từng câu. Cái giá: dịch dài gấp đôi, và thường không đổi gì — vì vậy tắt. Giữ lại để thấy
   giới hạn: muốn model dịch thật sự dùng ngữ cảnh (xưng hô "anh/em", đại từ "it" → "nó/cái đó") thì phải train
   model trên dữ liệu có ngữ cảnh — ngoài phạm vi bản pretrained này.
"""
from __future__ import annotations
import difflib
import threading
from collections import deque
from typing import Callable

from .config import ContextCfg


class ContextManager:
    def __init__(self, cfg: ContextCfg):
        self.cfg = cfg
        self._items: deque[tuple[str, str]] = deque(maxlen=cfg.size)
        self._keywords: list[str] = []      # từ khoá của buổi họp (tab "Chuẩn bị phiên"), giữ qua các phiên nghe
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def add(self, en: str, vi: str) -> None:
        if en.strip():
            with self._lock:
                self._items.append((en.strip(), vi.strip()))

    def set_keywords(self, terms: list[str]) -> None:
        """Từ khoá tiếng Anh của buổi họp (tên riêng, từ viết tắt, thuật ngữ) do người dùng chuẩn bị trước."""
        clean = [" ".join(t.split()) for t in terms if t and t.strip()]
        with self._lock:
            self._keywords = clean

    def keywords_prompt(self, max_chars: int = 300) -> str:
        """Đầu initial_prompt cho Whisper: "Glossary: PyTorch, ARR, ...". Whisper hay viết đúng chính tả tên riêng
        khi đã thấy chúng trong prompt (nghe "pie torch" vẫn viết "PyTorch"). Cắt ở ranh giới từ khoá, không cắt giữa chừng."""
        with self._lock:
            kw = list(self._keywords)
        out, used = [], len("Glossary: .")
        for t in kw:
            if used + len(t) + 2 > max_chars:
                break
            out.append(t)
            used += len(t) + 2
        return f"Glossary: {', '.join(out)}." if out else ""

    def whisper_prompt(self, max_chars: int = 220) -> str:
        with self._lock:
            text = " ".join(en for en, _ in list(self._items)[-3:])
        head = self.keywords_prompt()
        return (head + " " + text[-max_chars:]).strip() if head else text[-max_chars:]

    def translate(self, en: str, mt: Callable[[str], str]) -> str:
        with self._lock:
            last = self._items[-1] if self._items else None
        if self.cfg.mt_mode != "concat" or last is None:
            return mt(en)
        prev_en, prev_vi = last
        both = mt(prev_en + " " + en).split()
        pv = prev_vi.split()
        best_j, best = 0, 0.0
        for j in range(max(1, len(pv) - 3), min(len(both), len(pv) + 4)):
            r = difflib.SequenceMatcher(None, pv, both[:j]).ratio()
            if r > best:
                best_j, best = j, r
        rest = " ".join(both[best_j:])
        if best >= 0.8 and rest:
            return rest[0].upper() + rest[1:]
        return mt(en)
