import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { HistoryItem } from "../types";

export function HistoryTab({ saving }: { saving: boolean }) {
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState<number | null>(null);

  const load = useCallback(() => api.history().then(setItems).catch((e) => setError(e instanceof ApiError ? e.message : "Lỗi")), []);
  useEffect(() => { void load(); }, [load]);

  const copy = async (h: HistoryItem) => {
    try { await navigator.clipboard.writeText(h.vietnamese); setCopied(h.id); setTimeout(() => setCopied(null), 1500); }
    catch { setError("Không sao chép được"); }
  };
  const clear = async () => { await api.clearHistory(); await load(); };

  return (
    <div className="page">
      <div className="page-head">
        <h1>Lịch sử</h1>
        <p className="muted">Các câu đã dịch xong từ giọng nói trực tiếp và từ chữ đọc trên màn hình, lưu trên máy này.</p>
      </div>
      {!saving && (
        <div className="card">
          <p>Đang tắt lưu lịch sử, nên câu mới sẽ không được lưu. Bật trong Cài đặt, mục Quyền riêng tư.</p>
        </div>
      )}
      {error && <div className="alert" role="alert">{error}</div>}
      <section className="card">
        <div className="row">
          <h2 className="grow">{items ? `${items.length} câu` : "Câu đã dịch"}</h2>
          <button className="btn small danger" onClick={() => void clear()} disabled={!items?.length}>Xoá toàn bộ lịch sử</button>
        </div>
        {items && items.length === 0 ? (
          <p className="empty">Chưa có câu nào được lưu.</p>
        ) : (
          <div className="lines">
            {(items ?? []).map((h) => (
              <div className="line" key={h.id}>
                <div className="row">
                  <div className="grow">
                    <span className="chip fixed" title={h.utt < 0 ? "Đọc chữ trên màn hình" : "Dịch giọng nói trực tiếp"}>
                      {h.utt < 0 ? "Màn hình" : "Giọng nói"}
                    </span>
                    <div className="vi">{h.vietnamese}</div>
                    <div className="en">{h.source}</div>
                  </div>
                  <button className="btn small ghost" onClick={() => void copy(h)}>{copied === h.id ? "Đã sao chép" : "Sao chép"}</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
