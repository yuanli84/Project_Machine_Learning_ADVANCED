import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import type { TopicInfo } from "../types";

/** Nạp danh mục chủ đề và đổi chủ đề đang bật. Đổi xong backend gửi lại thuật ngữ cho engine, áp dụng từ câu dịch sau. */
export function useTopics() {
  const [topics, setTopics] = useState<TopicInfo[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api.topics().then(setTopics).catch((e) => setError(e instanceof ApiError ? e.message : "Không tải được chủ đề")); }, []);
  const toggle = useCallback(async (id: string) => {
    if (!topics) return;
    const ids = topics.filter((t) => t.active !== (t.id === id)).map((t) => t.id);   // đảo trạng thái chủ đề được bấm
    setTopics(topics.map((t) => (t.id === id ? { ...t, active: !t.active } : t)));    // hiện ngay, không đợi backend
    try { setTopics(await api.setActiveTopics(ids)); setError(""); }
    catch (e) { setError(e instanceof ApiError ? e.message : "Không đổi được chủ đề"); setTopics(await api.topics().catch(() => topics)); }
  }, [topics]);
  return { topics, toggle, error };
}

/**
 * Ô chọn chủ đề dạng cuộn xuống: bấm vào thì mở bảng các chủ đề có sẵn, tick để bật nhiều chủ đề cùng lúc.
 * Glossary chung luôn áp dụng, không cần chọn.
 */
export function TopicPicker({ label = "Chủ đề" }: { label?: string }) {
  const { topics, toggle, error } = useTopics();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  const active = (topics ?? []).filter((t) => t.active);
  const summary = active.length === 0 ? "Chỉ glossary chung" : active.map((t) => t.name).join(", ");

  return (
    <div className="topic-picker" ref={box}>
      <span className="label" id="topic-label">{label}</span>
      <button type="button" className="topic-btn" aria-haspopup="listbox" aria-expanded={open} aria-labelledby="topic-label"
        onClick={() => setOpen(!open)}>
        <span className="topic-sum">{summary}</span>
        <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div className="topic-pop" role="group" aria-label="Chọn chủ đề">
          {(topics ?? []).map((t) => (
            <label key={t.id} className="topic-opt">
              <input type="checkbox" checked={t.active} onChange={() => void toggle(t.id)} />
              <span>
                <b>{t.name}</b> <span className="muted">· {t.terms} thuật ngữ</span>
                <span className="topic-desc">{t.description}</span>
              </span>
            </label>
          ))}
          <p className="hint">Glossary chung luôn được áp dụng. Chủ đề bật ở đây chỉ thêm thuật ngữ của chủ đề đó.</p>
        </div>
      )}
      {error && <div className="alert" role="alert">{error}</div>}
    </div>
  );
}
