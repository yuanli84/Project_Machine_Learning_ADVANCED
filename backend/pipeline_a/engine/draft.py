"""Khâu 7b. Dịch bản TẠM của một câu đang nói: gom phần việc từng nằm rải trong vòng lặp dịch của pipeline vào một chỗ,
để pipeline thật và bộ mô phỏng (cai-thien-ban-dich-tam/.../simulate_draft.py) chạy CÙNG một đoạn mã.

Một lần dịch tạm gồm:
  1. ép bản dịch bắt đầu bằng phần Stabilizer đã khoá (`force_prefix`), để chữ đã hiện không đổi;
  2. áp glossary (đổi thuật ngữ trong câu Anh thành chỗ giữ, dịch, rồi đổi lại);
  3. cắt theo ngân sách âm tiết của wait-k.
Việc cập nhật Stabilizer (khoá thêm chữ) do bên gọi làm, vì pipeline phải kiểm tra "câu đã được chốt chưa" ở giữa hai việc đó.
"""
from __future__ import annotations

from .config import Cfg
from .glossary import Glossary
from .stabilizer import Stabilizer
from .translate import Translator


class DraftEngine:
    def __init__(self, cfg: Cfg, mt: Translator, glossary: Glossary):
        self.cfg, self.mt, self.glossary = cfg, mt, glossary

    def candidate(self, stab: Stabilizer, en: str, budget: int) -> tuple[list[str], list[float] | None]:
        """(các chữ Việt của bản dịch tạm cho phần tiếng Anh `en` đã nghe được, tối đa `budget` âm tiết;
        độ tin cậy từng chữ hoặc None nếu không đo được / không bật `draft_min_conf`)."""
        mc = self.cfg.mt
        if self.cfg.policy.clause_lock:
            self._lock_clause(stab, en)
        prefix = " ".join(stab.stable) if mc.force_prefix else ""
        limit = budget if mc.bounded_draft else 0
        want_conf = mc.draft_min_conf > 0
        seen: dict = {}

        def fn(s: str, p: str) -> str:
            # Có thuật ngữ thì glossary thay bằng chỗ giữ trước khi dịch (s != en); p là prefix glossary cho phép ép
            if want_conf and s == en:
                out, seen["confs"] = self.mt.draft_conf(s, p, limit)
                seen["raw"] = out
                return out
            return self.mt.draft(s, p, limit)

        vi = self.glossary.translate_prefixed(en, fn, prefix, mc.prefix_with_glossary)
        words = vi.split()[:budget]
        confs = seen.get("confs")
        # Độ tin cậy chỉ dùng được khi glossary không đổi gì trong bản dịch (số chữ còn khớp)
        if confs is None or " ".join(vi.split()) != " ".join(seen.get("raw", "").split()) or len(confs) < len(words):
            return words, None
        return words, confs[:len(words)]

    def gate_tail(self, n_stable: int, words: list[str], confs: list[float] | None) -> list[str]:
        """Phần đuôi (words[n_stable:]) bị cắt từ chữ đầu tiên có độ tin cậy dưới `draft_min_conf`. Phần đã khoá giữ nguyên."""
        tau = self.cfg.mt.draft_min_conf
        tail = words[n_stable:]
        if tau <= 0 or confs is None:
            return tail
        for j in range(len(tail)):
            if confs[n_stable + j] < tau:
                return tail[:j]
        return tail

    def _lock_clause(self, stab: Stabilizer, en: str) -> None:
        """Bước 6: nếu trong phần đã nghe có mệnh đề mới xong (từ kết thúc bằng , ; :) thì dịch riêng phần đầu câu tới đó bằng beam
        của bản chốt, ép nối tiếp phần đã khoá, rồi khoá luôn. Các lần dịch tạm sau chỉ còn phải đoán đuôi."""
        words = en.split()
        cuts = [i + 1 for i, w in enumerate(words) if w.endswith((",", ";", ":"))]
        cuts = [c for c in cuts if c >= stab.locked_src + self.cfg.policy.clause_min_words]
        if not cuts:
            return
        b = cuts[-1]
        mc = self.cfg.mt
        prefix = " ".join(stab.stable)
        fn = lambda s, p: self.mt.translate(s, beam=mc.beam_final, complete=False, prefix=p)
        vi = self.glossary.translate_prefixed(" ".join(words[:b]), fn, prefix, mc.prefix_with_glossary)
        if stab.lock(vi.split()):
            stab.locked_src = b
