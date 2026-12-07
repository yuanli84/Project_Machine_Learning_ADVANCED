"""Policy dịch / đợi (wait-k theo cụm).

Nhận partial tiếng Anh (toàn bộ giả thuyết của câu hiện tại) và quyết định
có dịch lúc này không, và dịch đoạn nào.
"""
from __future__ import annotations
from .config import PolicyCfg

# Ranh giới cụm nghĩa: nếu có, ưu tiên cắt tại đó cho bản dịch sạch hơn.
_BOUNDARY_PUNCT = (",", ";", ":", ".", "?", "!")


class WaitKPolicy:
    def __init__(self, cfg: PolicyCfg):
        self.cfg = cfg
        self.reset()

    def reset(self) -> None:
        self._sent_words = 0   # số từ đã gửi đi dịch ở lần gần nhất

    def decide(self, partial: str) -> str | None:
        """Trả về đoạn tiếng Anh cần dịch, hoặc None nếu chưa nên dịch."""
        words = partial.split()
        # Từ cuối của partial hay bị ASR sửa, nên coi là chưa ổn định.
        stable = words[: max(0, len(words) - self.cfg.hold_last)]
        n = len(stable)
        if n < self.cfg.k:
            return None
        if self._sent_words and n - self._sent_words < self.cfg.step:
            # Trừ khi vừa gặp ranh giới cụm mới thì dịch luôn.
            if not stable[-1].endswith(_BOUNDARY_PUNCT) or n == self._sent_words:
                return None
        self._sent_words = n
        if n > self.cfg.max_words:
            stable = stable[-self.cfg.max_words:]
        return " ".join(stable)
