import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import type { TopicsView } from "../types";

const CLOSE_AFTER_MS = 2500;   // báo kết quả xong thì tự đóng ô nhập

function names(v: TopicsView | null): string[] {
  if (!v) return [];
  const byId = new Map(v.topics.map((t) => [t.id, t.name]));
  return v.active.map((id) => byId.get(id) ?? id);
}

/**
 * Nhập ngữ cảnh ngay trên overlay, không cần mở cửa sổ app: mở bằng Ctrl+Alt+K hoặc nút nhỏ khi overlay mở khoá.
 * Gõ "đang xem F1 chặng Monaco" rồi Enter: app bật glossary chủ đề phù hợp cho cả ba pipeline, giống khung
 * "Bạn đang xem gì?" trong các tab dịch. Esc để đóng. Khi mở khoá, overlay hiện nhãn ngữ cảnh đang dùng.
 */
export function OverlayContext({ unlocked, onOpenChange }: { unlocked: boolean; onOpenChange: (open: boolean) => void }) {
  const api2 = window.electronAPI?.overlay;
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState("");
  const [view, setView] = useState<TopicsView | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const closeTimer = useRef<number>();

  const refresh = useCallback(() => { api.topics().then(setView).catch(() => undefined); }, []);

  const show = useCallback(() => {
    window.clearTimeout(closeTimer.current);
    setOpen(true); setReply(""); setText(""); refresh();
    setTimeout(() => input.current?.focus(), 30);
  }, [refresh]);

  const close = useCallback(() => {
    window.clearTimeout(closeTimer.current);
    setOpen(false); setBusy(false);
    void api2?.contextDone();
  }, [api2]);

  useEffect(() => { onOpenChange(open); }, [open, onOpenChange]);
  useEffect(() => api2?.onContext(show), [api2, show]);
  useEffect(() => { if (unlocked) refresh(); }, [unlocked, refresh]);

  const send = async (ev: React.FormEvent) => {
    ev.preventDefault();
    const q = text.trim();
    if (!q || busy) return;
    setBusy(true); setReply("");
    try {
      const r = await api.sendContext(q);
      setView(r.view);
      const picked = names({ ...r.view, active: r.picked });
      setReply(picked.length ? `Đã bật glossary: ${picked.join(", ")}` : "Chưa nhận ra chủ đề, vẫn dùng glossary chung");
    } catch (e) {
      setReply(e instanceof ApiError ? e.message : "Không thực hiện được");
    }
    setBusy(false);
    closeTimer.current = window.setTimeout(close, CLOSE_AFTER_MS);
  };

  const active = names(view);

  if (open) {
    return (
      <form className="ov-ctx" onSubmit={send} onKeyDown={(e) => { if (e.key === "Escape") close(); }}>
        <input ref={input} className="ov-ctx-in" value={text} disabled={busy} onChange={(e) => setText(e.target.value)}
          aria-label="Bạn đang xem gì?" placeholder="Bạn đang xem gì? Ví dụ: trận bóng Ngoại hạng Anh, F1 chặng Monaco" />
        <div className="ov-ctx-note" aria-live="polite">
          {busy ? "Đang đọc ngữ cảnh..." : reply || "Enter để áp dụng · Esc để đóng"}
        </div>
      </form>
    );
  }

  if (!unlocked) return null;
  return (
    <div className="ov-ctx-bar">
      <span className="ov-ctx-chip" title="Glossary chủ đề đang bật">
        Ngữ cảnh: {active.length ? active.join(", ") : "chưa chọn chủ đề"}
      </span>
      <button type="button" className="ov-ctx-btn" onClick={() => void api2?.contextOpen()}>Đổi ngữ cảnh · Ctrl+Alt+K</button>
    </div>
  );
}
