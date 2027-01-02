import { useEffect, useState } from "react";
import type { OverlayState } from "../types";

/** Công tắc bật hoặc tắt cửa sổ phụ đề nổi và khoá vị trí của nó, đặt ở góc dưới bên trái app, dùng được ở mọi tab. */
export function OverlaySwitch() {
  const api = window.electronAPI?.overlay;
  const [st, setSt] = useState<OverlayState | null>(null);

  useEffect(() => {
    if (!api) return;
    void api.get().then(setSt);
    return api.onChange(setSt);
  }, [api]);

  if (!api || !st) return null;
  return (
    <div className="ov-switch">
      <label className="switch">
        <input type="checkbox" role="switch" checked={st.visible} onChange={(e) => void api.setVisible(e.target.checked)} />
        <span className="switch-track" aria-hidden="true"><span className="switch-thumb" /></span>
        <span>Phụ đề nổi</span>
      </label>
      <button type="button" className="btn small ghost" disabled={!st.visible} onClick={() => void api.setLocked(!st.locked)}
        title="Phím tắt Ctrl+Alt+L">
        {st.locked ? "Mở khoá để kéo" : "Khoá vị trí"}
      </button>
    </div>
  );
}
