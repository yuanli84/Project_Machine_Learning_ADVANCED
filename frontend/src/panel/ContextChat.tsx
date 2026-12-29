import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { TopicItem, TopicsView } from "../types";

interface Msg { who: "user" | "app"; text: string }

const errText = (e: unknown) => (e instanceof ApiError ? e.message : "Không thực hiện được");

/**
 * Khung chat ngữ cảnh: người dùng gõ mình đang xem gì ("đang xem F1 chặng Monaco"), app chọn glossary chủ đề phù hợp
 * (từ khoá, rồi model embedding đọc nghĩa) và bật nó cho cả ba pipeline. Glossary chung luôn bật.
 * Chủ đề đang bật hiện thành chip: bấm × để tắt, hoặc chọn tay ở danh sách.
 */
export function ContextChat() {
  const [view, setView] = useState<TopicsView | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [error, setError] = useState("");

  useEffect(() => { api.topics().then(setView).catch(() => setView(null)); }, []);

  const byId = new Map<string, TopicItem>((view?.topics ?? []).map((t) => [t.id, t]));
  const label = (id: string) => byId.get(id)?.name ?? id;
  const say = (m: Msg) => setMsgs((xs) => [...xs, m].slice(-4));

  const send = async (ev: React.FormEvent) => {
    ev.preventDefault();
    const q = text.trim();
    if (!q || busy) return;
    setBusy(true); setError(""); setText(""); say({ who: "user", text: q });
    try {
      const r = await api.sendContext(q);
      setView(r.view);
      if (r.picked.length === 0) {
        say({ who: "app", text: "Chưa nhận ra chủ đề, vẫn dùng glossary chung. Bạn có thể chọn chủ đề ở danh sách bên dưới." });
      } else {
        const how = r.result.method === "keyword" ? "nhận ra qua từ khoá" : "model đọc nghĩa câu";
        const parts = r.picked.map((id) => `${label(id)} (${byId.get(id)?.count ?? r.view.topics.find((t) => t.id === id)?.count ?? 0} mục)`);
        say({ who: "app", text: `Đã bật glossary: ${parts.join(", ")}. Glossary chung vẫn bật (${how}).` });
      }
    } catch (e) { setError(errText(e)); }
    setBusy(false);
  };

  const setActive = async (ids: string[]) => {
    setError("");
    try { setView(await api.setActiveTopics(ids)); } catch (e) { setError(errText(e)); }
  };

  const active = view?.active ?? [];
  const groups = new Map<string, TopicItem[]>();
  for (const t of view?.topics ?? []) groups.set(t.parentName, [...(groups.get(t.parentName) ?? []), t]);

  return (
    <section className="card ctx" aria-label="Ngữ cảnh và glossary chủ đề">
      <form className="ctx-row" onSubmit={send}>
        <label htmlFor="ctx-in" className="sr-only">Bạn đang xem gì?</label>
        <input id="ctx-in" className="input" value={text} onChange={(e) => setText(e.target.value)} disabled={busy}
          placeholder="Bạn đang xem gì? Ví dụ: đang xem F1 chặng Monaco, trận LMHT CKTG, bài giảng giải tích..." />
        <button className="btn primary" type="submit" disabled={busy || !text.trim()}>{busy ? "Đang đọc..." : "Gửi"}</button>
      </form>
      {msgs.length > 0 && (
        <div className="ctx-log" aria-live="polite">
          {msgs.map((m, i) => <p key={i} className={`ctx-msg ${m.who}`}>{m.text}</p>)}
        </div>
      )}
      <div className="ctx-chips">
        <span className="chip fixed" title="Tên người, địa danh, thương hiệu... luôn bật">Chung · {view?.general ?? 0} mục</span>
        {active.map((id) => (
          <span key={id} className="chip">
            {label(id)}
            <button type="button" className="chip-x" aria-label={`Tắt glossary ${label(id)}`}
              onClick={() => void setActive(active.filter((x) => x !== id))}>×</button>
          </span>
        ))}
        <select className="input chip-pick" value="" aria-label="Chọn thêm chủ đề"
          onChange={(e) => e.target.value && void setActive([...active, e.target.value])}>
          <option value="">+ Chọn chủ đề</option>
          {[...groups.entries()].map(([g, ts]) => (
            <optgroup key={g} label={g}>
              {ts.filter((t) => !active.includes(t.id)).map((t) => <option key={t.id} value={t.id}>{t.name} ({t.count})</option>)}
            </optgroup>
          ))}
        </select>
        {active.length > 0 && <button type="button" className="btn small ghost" onClick={() => void setActive([])}>Tắt hết</button>}
      </div>
      {error && <div className="alert" role="alert">{error}</div>}
    </section>
  );
}
