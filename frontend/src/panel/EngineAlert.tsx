import { useState } from "react";
import { api } from "../api";

/** Thông báo lỗi engine kèm nút "Khởi động lại engine" (a = giọng nói, b = ảnh/màn hình, c = video),
 *  để không phải tắt mở lại cả app khi một engine dừng hẳn (thiếu file model, sập quá 5 lần...). */
export function EngineAlert({ engine, message }: { engine: "a" | "b" | "c"; message: string }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const restart = async () => {
    setBusy(true); setErr("");
    try { await api.restartEngine(engine); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
    finally { setTimeout(() => setBusy(false), 3000); }
  };
  return (
    <div className="alert" role="alert">
      <div style={{ whiteSpace: "pre-line" }}>{message}</div>
      <div style={{ marginTop: 8 }}>
        <button type="button" onClick={restart} disabled={busy}>{busy ? "Đang khởi động lại..." : "Khởi động lại engine"}</button>
        {err && <span style={{ marginLeft: 8 }}>{err}</span>}
      </div>
    </div>
  );
}
