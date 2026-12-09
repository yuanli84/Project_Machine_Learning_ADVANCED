import { useEffect, useRef, useState } from "react";
import { api, ApiError, uploadVideo } from "../api";
import { useVideos } from "../shared/useVideos";
import type { Video } from "../types";

const WHISPER_NOTE: Record<string, string> = {
  "tiny.en": "nhanh nhất, kém chính xác",
  "base.en": "nhanh",
  "small.en": "cân bằng (khuyên dùng)",
  "medium.en": "chính xác hơn, chậm",
  "large-v3": "chính xác nhất, rất chậm trên CPU",
};
const MT_LABEL: Record<string, string> = { marian: "Marian (nhanh hơn)", nllb: "NLLB-200 đã finetune (khuyên dùng, tốt hơn)" };

const load = (k: string, d: string) => { try { return localStorage.getItem(k) ?? d; } catch { return d; } };
const save = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* bỏ qua */ } };

export function fmtTime(s: number): string {
  const t = Math.max(0, Math.floor(s));
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), sec = t % 60;
  const mm = String(m).padStart(2, "0"), ss = String(sec).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function statusText(v: Video): string {
  switch (v.status) {
    case "uploaded": return "Chưa dịch";
    case "queued": return "Đang chờ";
    case "processing": return v.duration ? `Đang dịch ${Math.round(v.progress * 100)}%` : "Đang chuẩn bị...";
    case "done": return `Xong, ${v.cues} câu`;
    case "error": return "Lỗi";
    case "cancelled": return "Đã huỷ";
  }
}

export function VideoTab({ ready, onOpen }: { ready: boolean; onOpen: (id: number) => void }) {
  const { videos, caps, loaded } = useVideos();
  const whisperList = caps.whisper ?? [];
  const mtList = caps.mt ?? ["marian"];
  const [whisper, setWhisper] = useState(() => load("whisper", ""));
  // Mặc định NLLB: COMET trên PhoST test 83,42 so với 82,09 của Marian finetune (BAO_CAO_THUC_NGHIEM.md 6.2).
  const [mt, setMt] = useState(() => load("mt", "nllb"));
  const [error, setError] = useState("");
  const [up, setUp] = useState<{ name: string; ratio: number } | null>(null);
  const [drag, setDrag] = useState(false);
  const abortRef = useRef<(() => void) | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const effWhisper = whisperList.includes(whisper) ? whisper : (caps.defaultWhisper ?? whisperList[0] ?? "");
  const effMt = mtList.includes(mt) ? mt : mtList.includes("nllb") ? "nllb" : "marian";

  useEffect(() => () => abortRef.current?.(), []);

  async function start(id: number) {
    setError("");
    try { await api.processVideo(id, { whisper: effWhisper, mt: effMt }); }
    catch (e) { setError((e as Error).message); }
  }

  async function upload(file: File | undefined) {
    if (!file || up) return;
    setError("");
    setUp({ name: file.name, ratio: 0 });
    const u = uploadVideo(file, (ratio) => setUp({ name: file.name, ratio }));
    abortRef.current = u.abort;
    try {
      const v = await u.done;
      abortRef.current = null;
      setUp(null);
      if (ready) await start(v.id);
      onOpen(v.id);
    } catch (e) {
      abortRef.current = null;
      setUp(null);
      if (!(e instanceof ApiError && e.message === "Đã huỷ tải lên")) setError((e as Error).message);
    }
  }

  const act = async (fn: () => Promise<unknown>) => { setError(""); try { await fn(); } catch (e) { setError((e as Error).message); } };

  return (
    <div className="stack">
      <h1>Dịch video</h1>

      <section className="card">
        <div className="row-opts">
          <label className="field">Model nhận dạng tiếng Anh
            <select className="input" value={effWhisper} disabled={!whisperList.length}
              onChange={(e) => { setWhisper(e.target.value); save("whisper", e.target.value); }}>
              {whisperList.map((w) => <option key={w} value={w}>{w} — {WHISPER_NOTE[w] ?? ""}</option>)}
            </select>
          </label>
          <label className="field">Model dịch
            <select className="input" value={effMt} onChange={(e) => { setMt(e.target.value); save("mt", e.target.value); }}>
              {mtList.map((m) => <option key={m} value={m}>{MT_LABEL[m] ?? m}</option>)}
            </select>
          </label>
        </div>

        <div className="drop" data-drag={drag}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); void upload(e.dataTransfer.files[0]); }}>
          {up ? (
            <>
              <div>Đang tải lên <b>{up.name}</b> ({Math.round(up.ratio * 100)}%)</div>
              <progress value={up.ratio} max={1} aria-label="Tiến độ tải lên" />
              <button className="btn" onClick={() => abortRef.current?.()}>Huỷ tải lên</button>
            </>
          ) : (
            <>
              <div>Kéo video vào đây hoặc</div>
              <button className="btn primary" onClick={() => fileRef.current?.click()}>Chọn video</button>
              <input ref={fileRef} type="file" hidden data-testid="file"
                accept="video/*,audio/*,.mkv,.mp4,.webm,.mov,.avi,.mp3,.wav,.m4a,.flac,.ogg"
                onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ""; }} />
              <div className="hint">mp4, mkv, webm, mov, avi, mp3, wav, m4a. Tiếng Anh sang tiếng Việt.</div>
            </>
          )}
        </div>
        {!ready && <div className="note">Engine chưa sẵn sàng. Video vẫn tải lên được, bấm Dịch khi engine báo "Sẵn sàng".</div>}
        {error && <div className="alert" role="alert">{error}</div>}
      </section>

      <section className="card">
        <h2>Thư viện</h2>
        {loaded && videos.length === 0 && <div className="empty">Chưa có video nào. Chọn một video ở trên để bắt đầu.</div>}
        <ul className="vlist">
          {videos.map((v) => (
            <li key={v.id} className="vitem" data-status={v.status}>
              <div className="vmain">
                <button className="vname" onClick={() => onOpen(v.id)} title="Mở để xem">{v.name}</button>
                <div className="hint">
                  {statusText(v)}{v.duration ? `, dài ${fmtTime(v.duration)}` : ""}
                  {v.whisper && v.status !== "uploaded" ? `, ${v.whisper} + ${v.mt}` : ""}
                </div>
                {(v.status === "processing" || v.status === "queued") && (
                  <progress value={v.status === "processing" && v.duration ? v.progress : undefined} max={1} aria-label="Tiến độ dịch" />
                )}
                {(v.status === "error" || (v.status === "processing" && !v.duration)) && v.message &&
                  <div className={v.status === "error" ? "alert" : "hint"}>{v.message}</div>}
              </div>
              <div className="vact">
                <button className="btn primary" onClick={() => onOpen(v.id)}>Xem</button>
                {(v.status === "processing" || v.status === "queued")
                  ? <button className="btn" onClick={() => act(() => api.cancelVideo(v.id))}>Huỷ</button>
                  : <button className="btn" disabled={!ready} onClick={() => start(v.id)}>{v.status === "done" ? "Dịch lại" : "Dịch"}</button>}
                <button className="btn ghost danger" onClick={() => {
                  if (confirm(`Xoá "${v.name}" và bản dịch?`)) void act(() => api.deleteVideo(v.id));
                }}>Xoá</button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
