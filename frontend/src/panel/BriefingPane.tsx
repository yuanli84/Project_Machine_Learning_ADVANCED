import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { TopicPicker } from "../shared/TopicPicker";
import type { Briefing, TermCandidate } from "../types";

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Không thực hiện được");
const KIND: Record<TermCandidate["kind"], string> = { acronym: "viết tắt", name: "tên riêng", phrase: "cụm từ" };

interface Pick { on: boolean; to: string }
interface ChatLine { who: "you" | "app"; text: string }

/**
 * Chuẩn bị phiên, như phiên dịch cabin đọc trước bản phác thảo cuộc họp:
 *  1. chọn chủ đề có sẵn;
 *  2. dán agenda / slide để app tìm tên riêng, từ viết tắt, cụm từ lặp lại, rồi điền bản dịch;
 *  3. gõ nhanh trong lúc họp: "Mr. Minh = ông Minh" thêm thuật ngữ, câu khác là ghi chú.
 * Thuật ngữ của phiên được ưu tiên hơn glossary chủ đề và glossary chung, và được đưa cho Whisper làm gợi ý chính tả.
 */
export function BriefingPane() {
  const [brief, setBrief] = useState<Briefing>({ terms: [], notes: "" });
  const [error, setError] = useState("");
  const [doc, setDoc] = useState("");
  const [cands, setCands] = useState<TermCandidate[] | null>(null);
  const [picks, setPicks] = useState<Record<string, Pick>>({});
  const [busy, setBusy] = useState(false);
  const [chat, setChat] = useState<ChatLine[]>([]);
  const [line, setLine] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const logEnd = useRef<HTMLDivElement>(null);

  useEffect(() => { api.briefing().then(setBrief).catch((e) => setError(msg(e))); }, []);
  useEffect(() => { logEnd.current?.scrollIntoView({ block: "nearest" }); }, [chat]);

  const extract = async () => {
    setError(""); setBusy(true);
    try {
      const list = await api.extractTerms(doc);
      setCands(list);
      // Mục chưa có và đã có gợi ý (tên riêng, từ viết tắt: giữ nguyên) được tick sẵn; cụm từ thì chờ người dùng điền bản dịch.
      setPicks(Object.fromEntries(list.map((c) => [c.term, { on: !c.known && c.suggestion !== null, to: c.suggestion ?? "" }])));
    } catch (e) { setError(msg(e)); } finally { setBusy(false); }
  };

  const readFile = async (f: File | undefined) => {
    if (!f) return;
    setDoc(await f.text());
    if (file.current) file.current.value = "";
  };

  const chosen = (cands ?? []).filter((c) => !c.known && picks[c.term]?.on && picks[c.term].to.trim());
  const addChosen = async () => {
    setError("");
    try {
      const merged = new Map(brief.terms.map((t) => [t.from.toLowerCase(), t]));
      for (const c of chosen) merged.set(c.term.toLowerCase(), { from: c.term, to: picks[c.term].to.trim() });
      setBrief(await api.saveBriefing({ ...brief, terms: [...merged.values()] }));
      setCands(null);
    } catch (e) { setError(msg(e)); }
  };

  const removeTerm = async (from: string) => {
    try { setBrief(await api.saveBriefing({ ...brief, terms: brief.terms.filter((t) => t.from !== from) })); }
    catch (e) { setError(msg(e)); }
  };
  const clearAll = async () => {
    try { setBrief(await api.clearBriefing()); setChat([]); setCands(null); } catch (e) { setError(msg(e)); }
  };

  const send = async (ev: React.FormEvent) => {
    ev.preventDefault();
    const text = line.trim();
    if (!text) return;
    setLine("");
    setChat((c) => [...c, { who: "you", text }]);
    try {
      const r = await api.briefingNote(text);
      setBrief(r.briefing);
      const parts: string[] = [];
      if (r.added.length) parts.push(`Đã thêm: ${r.added.map((t) => `${t.from} → ${t.to}`).join("; ")}. Áp dụng từ câu dịch sau.`);
      if (r.noteSaved) parts.push("Đã ghi chú (chỉ để xem lại, không ảnh hưởng bản dịch).");
      setChat((c) => [...c, { who: "app", text: parts.join(" ") }]);
    } catch (e) { setChat((c) => [...c, { who: "app", text: msg(e) }]); }
  };

  return (
    <aside className="briefing" aria-label="Chuẩn bị phiên">
      <div className="card">
        <div className="row">
          <h2 className="grow">Chuẩn bị phiên</h2>
          {(brief.terms.length > 0 || brief.notes) && (
            <button className="btn small ghost danger" onClick={() => void clearAll()}>Xoá hết</button>
          )}
        </div>
        <p className="hint">Đưa trước nội dung cuộc họp để bản dịch đúng tên và thuật ngữ. Mọi thứ ở đây chỉ áp dụng cho phiên hiện tại.</p>
        <TopicPicker label="Chủ đề cuộc họp" />
        {error && <div className="alert" role="alert">{error}</div>}
      </div>

      <details className="card" open={brief.terms.length === 0}>
        <summary><h2>Tài liệu cuộc họp</h2></summary>
        <div className="stack">
        <div className="field">
          <label htmlFor="b-doc">Dán agenda, slide hoặc ghi chú (tiếng Anh)</label>
          <textarea id="b-doc" className="input" rows={5} value={doc} onChange={(e) => setDoc(e.target.value)}
            placeholder="Agenda: review ARR forecast, Project Apollo, supply chain risks..." />
        </div>
        <div className="row">
          <input ref={file} type="file" accept=".txt,.md,.srt,.csv" className="sr-only" id="b-file"
            onChange={(e) => void readFile(e.target.files?.[0])} />
          <button className="btn small" type="button" onClick={() => file.current?.click()}>Mở file .txt</button>
          <button className="btn small primary" type="button" disabled={!doc.trim() || busy} onClick={() => void extract()}>
            {busy ? "Đang tìm..." : "Tìm thuật ngữ"}
          </button>
        </div>
        {cands && (cands.length === 0 ? <p className="empty">Không thấy tên riêng hay cụm từ lặp lại. Thử văn bản dài hơn.</p> : (
          <>
            <table className="gl cand">
              <thead><tr><th scope="col"><span className="sr-only">Thêm</span></th><th scope="col">Thuật ngữ</th><th scope="col">Bản dịch</th></tr></thead>
              <tbody>
                {cands.map((c) => {
                  const p = picks[c.term] ?? { on: false, to: "" };
                  return (
                    <tr key={c.term} data-off={c.known}>
                      <td><input type="checkbox" checked={p.on && !c.known} disabled={c.known} aria-label={`Thêm "${c.term}"`}
                        onChange={(e) => setPicks({ ...picks, [c.term]: { ...p, on: e.target.checked } })} /></td>
                      <td>{c.term}<span className="muted"> · {KIND[c.kind]}{c.count > 1 ? ` · ${c.count} lần` : ""}</span></td>
                      <td>{c.known ? <span className="muted">đã có: {c.suggestion}</span> : (
                        <input className="input" aria-label={`Bản dịch của ${c.term}`} value={p.to} placeholder="điền bản dịch"
                          onChange={(e) => setPicks({ ...picks, [c.term]: { on: e.target.value.trim() !== "", to: e.target.value } })} />
                      )}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="hint">Tên riêng và từ viết tắt được gợi ý giữ nguyên vì dịch máy hay dịch bậy chúng. Sửa nếu cần.</p>
            <button className="btn primary" type="button" disabled={chosen.length === 0} onClick={() => void addChosen()}>
              Thêm {chosen.length} thuật ngữ vào phiên
            </button>
          </>
        ))}
        </div>
      </details>

      <section className="card" aria-label="Thuật ngữ của phiên">
        <h2>{brief.terms.length} thuật ngữ của phiên</h2>
        {brief.terms.length === 0 ? <p className="empty">Chưa có. Thêm từ tài liệu ở trên hoặc gõ vào ô bên dưới.</p> : (
          <ul className="terms">
            {brief.terms.map((t) => (
              <li key={t.from}>
                <span><b>{t.from}</b> → {t.to}</span>
                <button className="btn small ghost danger" aria-label={`Xoá ${t.from}`} onClick={() => void removeTerm(t.from)}>Xoá</button>
              </li>
            ))}
          </ul>
        )}
        {brief.notes && (
          <details>
            <summary className="muted">Ghi chú ({brief.notes.split("\n").length} dòng)</summary>
            <p className="notes">{brief.notes}</p>
          </details>
        )}
      </section>

      <section className="card chat" aria-label="Nhập nhanh">
        <h2>Nhập nhanh</h2>
        <div className="chat-log" role="log" aria-live="polite">
          {chat.length === 0 && <p className="hint">Gõ <code>Mr. Minh = ông Minh</code> để thêm thuật ngữ ngay lúc đang họp. Dòng không có dấu = là ghi chú.</p>}
          {chat.map((m, i) => <div key={i} className={`bubble ${m.who}`}>{m.text}</div>)}
          <div ref={logEnd} />
        </div>
        <form className="row" onSubmit={send}>
          <input className="input grow" aria-label="Thuật ngữ hoặc ghi chú" value={line} onChange={(e) => setLine(e.target.value)}
            placeholder="từ tiếng Anh = bản dịch" />
          <button className="btn primary" type="submit" disabled={!line.trim()}>Gửi</button>
        </form>
      </section>
    </aside>
  );
}
