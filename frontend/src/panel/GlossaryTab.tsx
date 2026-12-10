import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { TopicPicker } from "../shared/TopicPicker";
import type { GlossaryEntry, TopicInfo } from "../types";

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Không thực hiện được");

/** Đọc CSV/TSV đơn giản: mỗi dòng "từ cũ, từ mới" (cũng nhận dấu ; hoặc tab). Bỏ BOM và dòng chú thích bắt đầu bằng #. */
function parseLines(text: string) {
  return text.replace(/^﻿/, "").split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#")).map((l) => {
    const i = l.search(/[,;\t]/);
    return i < 0 ? { from: l, to: "" } : { from: l.slice(0, i).trim(), to: l.slice(i + 1).trim() };
  });
}

export function GlossaryTab() {
  const [items, setItems] = useState<GlossaryEntry[] | null>(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [editId, setEditId] = useState<number | null>(null);
  const [draft, setDraft] = useState({ from: "", to: "" });
  const [topics, setTopics] = useState<TopicInfo[]>([]);
  const [topic, setTopic] = useState("");          // chủ đề cho mục mới và mục nhập từ file ("" = glossary chung)
  const [filter, setFilter] = useState("");        // "*" = tất cả, "" = chung (mặc định, để thấy mục của mình trước), còn lại là id chủ đề
  const file = useRef<HTMLInputElement>(null);
  const topicName = (id: string) => topics.find((t) => t.id === id)?.name ?? id;

  const load = useCallback(() => api.glossary().then(setItems).catch((e) => setError(msg(e))), []);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => { api.topics().then(setTopics).catch(() => setTopics([])); }, []);

  const add = async (ev: React.FormEvent) => {
    ev.preventDefault(); setError(""); setNote("");
    try { await api.addGlossary({ from, to, topic }); setFrom(""); setTo(""); await load(); }
    catch (e) { setError(msg(e)); }
  };
  const save = async (id: number, enabled: boolean) => {
    setError("");
    try { await api.updateGlossary(id, { ...draft, enabled, topic: items?.find((g) => g.id === id)?.topic ?? "" }); setEditId(null); await load(); }
    catch (e) { setError(msg(e)); }
  };
  const toggle = async (g: GlossaryEntry) => {
    try { await api.updateGlossary(g.id, { from: g.from, to: g.to, enabled: !g.enabled, topic: g.topic }); await load(); }
    catch (e) { setError(msg(e)); }
  };
  const remove = async (id: number) => {
    try { await api.deleteGlossary(id); await load(); } catch (e) { setError(msg(e)); }
  };
  const importFile = async (f: File | undefined) => {
    if (!f) return;
    setError(""); setNote("");
    try {
      const r = await api.importGlossary(parseLines(await f.text()).map((x) => ({ ...x, topic })));
      setNote(`Đã thêm ${r.added} mục, bỏ qua ${r.skipped} mục (trống hoặc trùng).`);
      await load();
    } catch (e) { setError(msg(e)); }
    if (file.current) file.current.value = "";
  };

  const shown = (items ?? []).filter((g) => filter === "*" || g.topic === filter);

  return (
    <div className="page">
      <div className="page-head">
        <h1>Thuật ngữ</h1>
        <p className="muted">Ép cách dịch thuật ngữ, hoặc thay từ bạn không muốn thấy trong bản dịch. Vế trái là từ tiếng Anh (ví dụ "machine learning" → "học máy") hoặc từ tiếng Việt trong bản dịch (ví dụ "đèn vàng" → "đèn natri"). Áp dụng cho các câu dịch sau khi lưu. Video đã dịch xong thì bấm Dịch lại để áp dụng.</p>
        <p className="muted">Muốn giữ nguyên tên riêng, thương hiệu (không dịch), nhập hai vế giống nhau, ví dụ "Spotify" → "Spotify".</p>
        <p className="muted">Glossary chung luôn được áp dụng. Thuật ngữ gán vào một chủ đề chỉ áp dụng khi bạn bật chủ đề đó, nên cùng một từ có thể dịch khác nhau theo chủ đề.</p>
      </div>

      <section className="card" aria-label="Chủ đề đang bật">
        <TopicPicker label="Chủ đề đang bật" />
      </section>

      <form className="card" onSubmit={add}>
        <div className="add-row">
          <div className="field">
            <label htmlFor="g-from">Từ tiếng Anh hoặc từ trong bản dịch</label>
            <input id="g-from" className="input" value={from} onChange={(e) => setFrom(e.target.value)} placeholder="machine learning" />
          </div>
          <div className="field">
            <label htmlFor="g-to">Thay bằng</label>
            <input id="g-to" className="input" value={to} onChange={(e) => setTo(e.target.value)} placeholder="học máy" />
          </div>
          <button className="btn primary" type="submit" disabled={!from.trim() || !to.trim()}>Thêm thuật ngữ</button>
        </div>
        <div className="field">
          <label htmlFor="g-topic">Thêm vào (cũng áp dụng cho file CSV nhập vào)</label>
          <select id="g-topic" className="input" value={topic} onChange={(e) => { setTopic(e.target.value); setFilter(e.target.value); }}>
            <option value="">Glossary chung</option>
            {topics.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </div>
        {error && <div className="alert" role="alert">{error}</div>}
        {note && <div className="ok" role="status">{note}</div>}
      </form>

      <section className="card" aria-label="Danh sách thuật ngữ">
        <div className="row">
          <h2 className="grow">{items ? `${shown.length} thuật ngữ` : "Thuật ngữ"}</h2>
          <select className="input auto" aria-label="Lọc theo chủ đề" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="*">Tất cả</option>
            <option value="">Glossary chung</option>
            {topics.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          <input ref={file} type="file" accept=".csv,.tsv,.txt" className="sr-only" id="g-file"
            onChange={(e) => void importFile(e.target.files?.[0])} />
          <button className="btn small" type="button" onClick={() => file.current?.click()}>Nhập từ file CSV</button>
        </div>
        {items && shown.length === 0 ? (
          <p className="empty">{items.length === 0 ? 'Chưa có thuật ngữ nào. Thêm một mục ở trên, hoặc nhập file CSV có mỗi dòng dạng "từ cũ, từ mới".' : "Không có thuật ngữ nào trong mục này."}</p>
        ) : (
          <table className="gl">
            <thead><tr><th scope="col"><span className="sr-only">Bật</span></th><th scope="col">Từ cần thay</th><th scope="col">Thay bằng</th><th scope="col">Chủ đề</th><th scope="col"><span className="sr-only">Thao tác</span></th></tr></thead>
            <tbody>
              {shown.map((g) => (
                <tr key={g.id} data-off={!g.enabled}>
                  <td><input type="checkbox" checked={g.enabled} onChange={() => void toggle(g)} aria-label={`Bật "${g.from}"`} /></td>
                  {editId === g.id ? (
                    <>
                      <td><input className="input" aria-label="Từ cần thay" value={draft.from} onChange={(e) => setDraft({ ...draft, from: e.target.value })} /></td>
                      <td><input className="input" aria-label="Thay bằng" value={draft.to} onChange={(e) => setDraft({ ...draft, to: e.target.value })} /></td>
                      <td className="muted">{g.topic ? topicName(g.topic) : "Chung"}</td>
                      <td className="actions">
                        <button className="btn small primary" onClick={() => void save(g.id, g.enabled)}>Lưu</button>{" "}
                        <button className="btn small ghost" onClick={() => setEditId(null)}>Huỷ</button>
                      </td>
                    </>
                  ) : (
                    <>
                      <td>{g.from}</td>
                      <td>{g.to}{g.from.toLowerCase() === g.to.toLowerCase() && <span className="muted"> (giữ nguyên)</span>}</td>
                      <td className="muted">{g.topic ? topicName(g.topic) : "Chung"}</td>
                      <td className="actions">
                        <button className="btn small ghost" onClick={() => { setEditId(g.id); setDraft({ from: g.from, to: g.to }); setError(""); }}>Sửa</button>{" "}
                        <button className="btn small ghost danger" onClick={() => void remove(g.id)}>Xoá</button>
                      </td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
