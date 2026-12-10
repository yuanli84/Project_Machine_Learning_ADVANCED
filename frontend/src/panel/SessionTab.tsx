import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { EngineView } from "../shared/useEngine";
import { CaptionColumn } from "../shared/CaptionColumn";
import { BriefingPane } from "./BriefingPane";
import type { OverlayState } from "../types";

const STAGES: { key: string; label: string }[] = [
  { key: "e2e_draft", label: "Bản tạm" },
  { key: "e2e_final", label: "Bản chốt" },
  { key: "mt_draft", label: "Dịch máy (tạm)" },
  { key: "push", label: "Xử lý mỗi đoạn âm" },
];

export function SessionTab({ engine }: { engine: EngineView }) {
  const { state, link, caption, liveSrc, finals, metrics, settings, level, heardAt } = engine;
  const [source, setSource] = useState<"loopback" | "wav">("loopback");
  const [path, setPath] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [overlay, setOverlay] = useState<OverlayState | null>(null);

  const running = state.state === "running";
  // Đang chạy mà hơn 5 giây không nghe thấy tiếng nào thì gợi ý kiểm tra.
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [running]);
  const [runStart, setRunStart] = useState(0);
  useEffect(() => { if (running) setRunStart(Date.now()); }, [running]);
  const quiet = running && now - Math.max(heardAt, runStart) > 5000;
  const canStart = link === "connected" && state.ready && !running && !busy;

  useEffect(() => {
    const o = window.electronAPI?.overlay;
    if (!o) return;
    void o.get().then(setOverlay);
    return o.onChange(setOverlay);
  }, []);

  const toggle = async () => {
    setBusy(true); setError("");
    try {
      if (running) await api.stop();
      else await api.start({ source, path: source === "wav" ? path.trim() : undefined, realtime: true });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Không thực hiện được");
    } finally { setBusy(false); }
  };

  const why =
    link !== "connected" ? "Chưa kết nối được backend."
    : !state.ready ? "Engine đang nạp model, vui lòng đợi."
    : "";

  return (
    <div className="page">
      <div className="page-head">
        <h1>Phiên dịch</h1>
        <p className="muted">Dịch tiếng Anh đang phát trên máy sang tiếng Việt, hiện thành phụ đề nổi.</p>
      </div>

      <div className="session-grid">
      <div className="session-main">
      <div className="stage">
        <CaptionColumn finals={finals} caption={caption} liveSrc={liveSrc} fontSize={Math.min(settings.fontSize, 26)}
          opacity={settings.opacity} showSource
          emptyText={running ? "Đang nghe..." : "Bấm Bắt đầu dịch rồi phát một video tiếng Anh"} />
      </div>

      <section className="card" aria-label="Điều khiển">
        <div className="row">
          <div className="seg" role="radiogroup" aria-label="Nguồn âm thanh">
            <label><input type="radio" name="src" checked={source === "loopback"} disabled={running}
              onChange={() => setSource("loopback")} />Âm thanh máy tính</label>
            <label><input type="radio" name="src" checked={source === "wav"} disabled={running}
              onChange={() => setSource("wav")} />File wav (thử)</label>
          </div>
          <button className="btn primary" onClick={toggle} disabled={running ? busy : !canStart}>
            {running ? "Dừng dịch" : "Bắt đầu dịch"}
          </button>
          {why && <span className="hint">{why}</span>}
        </div>

        {source === "wav" && !running && (
          <div className="field">
            <label htmlFor="wav">Đường dẫn file wav 16-bit trên máy chạy backend</label>
            <input id="wav" className="input" value={path} onChange={(e) => setPath(e.target.value)}
              placeholder="C:\video\bai-giang.wav" />
          </div>
        )}
        {source === "loopback" && !running && (
          <p className="hint">Dịch mọi âm thanh đang phát ra loa. Chỉ có trên Windows.</p>
        )}

        {running && (
          <div className="meter-wrap">
            <div className="meter" role="meter" aria-label="Mức âm thanh đang nghe" aria-valuemin={0} aria-valuemax={100}
              aria-valuenow={Math.round(level * 100)}><i style={{ width: `${Math.round(level * 100)}%` }} /></div>
            <span className="hint">{state.message}</span>
          </div>
        )}
        {quiet && (
          <div className="note" role="status">
            Chưa nghe thấy âm thanh nào. Hãy phát video và kiểm tra video đang phát ra đúng loa hoặc tai nghe
            đang là thiết bị phát mặc định của Windows. Nếu dùng nhiều thiết bị, xem hướng dẫn chọn thiết bị trong README.
          </div>
        )}
        {state.state === "error" && <div className="alert" role="alert">{state.message}</div>}
        {error && <div className="alert" role="alert">{error}</div>}

        {overlay && (
          <div className="row">
            <button className="btn" onClick={() => window.electronAPI!.overlay.setVisible(!overlay.visible)}>
              {overlay.visible ? "Ẩn phụ đề nổi" : "Hiện phụ đề nổi"}
            </button>
            <button className="btn" onClick={() => window.electronAPI!.overlay.setLocked(!overlay.locked)}
              disabled={!overlay.visible}>
              {overlay.locked ? "Mở khoá để kéo phụ đề" : "Khoá vị trí phụ đề"}
            </button>
            <span className="hint">Phím tắt Ctrl+Alt+L để khoá hoặc mở khoá.</span>
          </div>
        )}
      </section>

      <div className="split">
        <section className="card" aria-label="Bản dịch đã chốt">
          <h2>Đã chốt</h2>
          {finals.length === 0 ? (
            <p className="empty">Các câu đã dịch xong sẽ hiện ở đây.</p>
          ) : (
            <div className="lines">
              {finals.slice(0, 12).map((l) => (
                <div className="line" key={l.utt}>
                  <div className="vi">{l.vi}</div>
                  <div className="en">{l.en}</div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card" aria-label="Độ trễ">
          <h2>Độ trễ</h2>
          {Object.keys(metrics).length === 0 ? (
            <p className="hint">Số đo xuất hiện sau vài câu đầu tiên.</p>
          ) : (
            <table className="stats">
              <thead><tr><th>Khâu</th><th>Thường</th><th>Chậm</th></tr></thead>
              <tbody>
                {STAGES.filter((s) => metrics[s.key]).map((s) => (
                  <tr key={s.key}>
                    <td>{s.label}</td>
                    <td>{Math.round(metrics[s.key].p50)} ms</td>
                    <td>{Math.round(metrics[s.key].p95)} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="hint">Tính từ lúc engine nhận âm thanh. "Chậm" là mức 95% số lần nhanh hơn.</p>
        </section>
      </div>
      </div>
      <BriefingPane />
      </div>
    </div>
  );
}
