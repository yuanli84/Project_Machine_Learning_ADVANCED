import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { Settings, WhisperModel } from "../types";

interface SliderProps {
  id: string; label: string; hint: string; value: number; min: number; max: number; step?: number;
  fmt?: (v: number) => string; onChange: (v: number) => void;
}
function Slider({ id, label, hint, value, min, max, step = 1, fmt, onChange }: SliderProps) {
  return (
    <div className="slider">
      <label htmlFor={id} className="label">{label}</label>
      <output htmlFor={id}>{fmt ? fmt(value) : value}</output>
      <input id={id} type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(Number(e.target.value))} style={{ gridColumn: "1 / -1" }} />
      <p className="hint">{hint}</p>
    </div>
  );
}

export function SettingsTab({ current }: { current: Settings }) {
  const [s, setS] = useState<Settings>(current);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [dirty, setDirty] = useState(false);

  // Khi backend gửi cài đặt mới (từ cửa sổ khác) mà mình chưa sửa gì thì lấy theo.
  useEffect(() => { if (!dirty) setS(current); }, [current, dirty]);

  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => { setS({ ...s, [k]: v }); setDirty(true); setSaved(false); };

  const save = async () => {
    setError("");
    try { await api.saveSettings(s); setDirty(false); setSaved(true); }
    catch (e) { setError(e instanceof ApiError ? e.message : "Không lưu được"); }
  };

  return (
    <div className="page">
      <div className="page-head">
        <h1>Cài đặt</h1>
        <p className="muted">Thay đổi có hiệu lực từ câu kế tiếp, không cần dừng phiên dịch.</p>
      </div>

      <section className="card">
        <h2>Tốc độ và độ chính xác</h2>
        <Slider id="k" label="Số từ chờ trước khi dịch" value={s.k} min={1} max={12} onChange={(v) => set("k", v)}
          hint="Nhỏ thì phụ đề hiện sớm nhưng dễ sai nghĩa. Lớn thì chính xác hơn nhưng phụ đề chậm hơn. Nên thử 3 đến 5." />
        <Slider id="step" label="Dịch lại sau mỗi bao nhiêu từ" value={s.step} min={1} max={8} onChange={(v) => set("step", v)}
          hint="Nhỏ thì phụ đề cập nhật dày hơn nhưng máy làm việc nhiều hơn." />
        <Slider id="hold" label="Bỏ qua từ cuối của câu đang nghe" value={s.holdLast} min={0} max={3} onChange={(v) => set("holdLast", v)}
          hint="Máy nghe thường sửa lại những từ cuối, nên bỏ qua vài từ cuối để bản dịch ít nhảy." />
        <Slider id="agree" label="Số lần bản dịch phải giống nhau mới giữ cố định" value={s.agree} min={1} max={4} onChange={(v) => set("agree", v)}
          hint="Lớn thì chữ đã hiện ít bị đổi, nhưng phần chữ cố định xuất hiện chậm hơn." />
      </section>

      <section className="card">
        <h2>Sửa lỗi nghe nhầm</h2>
        <div className="slider">
          <label htmlFor="whisper" className="label">Whisper chốt câu</label>
          <select id="whisper" className="input" value={s.whisper} onChange={(e) => set("whisper", e.target.value as WhisperModel)}
            style={{ gridColumn: "1 / -1" }}>
            <option value="off">Tắt (chỉ dùng bản nhận dạng nhanh)</option>
            <option value="tiny.en">tiny.en: nhanh nhất, sửa được ít</option>
            <option value="base.en">base.en: cân bằng, máy yếu nên chọn</option>
            <option value="small.en">small.en: chính xác nhất (mặc định)</option>
          </select>
          <p className="hint" style={{ gridColumn: "1 / -1" }}>
            Khi hết mỗi câu, Whisper nghe lại đúng đoạn âm thanh của câu đó để sửa từ nghe nhầm, rồi dịch lại.
            Câu chốt hiện ngay, bản đã sửa thay vào sau khoảng 1 đến 2 giây. Lần đầu chọn model mới cần Internet để tải.
          </p>
        </div>
        <div className="slider">
          <label htmlFor="beam" className="label">Độ kỹ khi chốt câu (beam)</label>
          <select id="beam" className="input" value={s.whisperBeam} onChange={(e) => set("whisperBeam", Number(e.target.value) as 1 | 3 | 4)}
            style={{ gridColumn: "1 / -1" }}>
            <option value={1}>1: nhanh nhất, máy yếu nên chọn</option>
            <option value={3}>3: cân bằng (mặc định)</option>
            <option value={4}>4: kỹ nhất, chậm hơn</option>
          </select>
          <p className="hint" style={{ gridColumn: "1 / -1" }}>
            Whisper giữ song song bấy nhiêu phương án câu rồi chọn câu tốt nhất. Số lớn thì chốt câu chính xác hơn nhưng chậm hơn.
          </p>
        </div>
      </section>

      <section className="card">
        <h2>Nhận dạng nhanh (bản tạm)</h2>
        <div className="slider">
          <label htmlFor="asr" className="label">Model nhận dạng</label>
          <select id="asr" className="input" value={s.asr} onChange={(e) => set("asr", e.target.value as "ted" | "small")}
            style={{ gridColumn: "1 / -1" }}>
            <option value="ted">Lớn, đã học giọng Việt, Nhật, Ấn, Trung Đông, Philippines... (mặc định)</option>
            <option value="small">Nhỏ: nhẹ CPU, máy yếu nên chọn</option>
          </select>
          <p className="hint" style={{ gridColumn: "1 / -1" }}>
            Model ra chữ liên tục khi đang nghe. Đổi lúc đang dịch thì áp dụng từ lần bấm Bắt đầu tiếp theo.
          </p>
        </div>
      </section>

      <section className="card">
        <h2>Phụ đề nổi</h2>
        <Slider id="font" label="Cỡ chữ" value={s.fontSize} min={14} max={72} fmt={(v) => `${v} px`} onChange={(v) => set("fontSize", v)}
          hint="" />
        <Slider id="op" label="Độ đậm của nền" value={s.opacity} min={0.2} max={1} step={0.05} fmt={(v) => `${Math.round(v * 100)}%`}
          onChange={(v) => set("opacity", v)} hint="Nền đậm thì dễ đọc trên video sáng." />
        <div className="check">
          <input id="showsrc" type="checkbox" checked={s.showSource} onChange={(e) => set("showSource", e.target.checked)} />
          <div><label htmlFor="showsrc" className="label">Hiện cả câu tiếng Anh gốc</label>
            <p className="hint">Dòng chữ nhỏ bên dưới bản dịch, hữu ích khi bạn đang học tiếng Anh.</p></div>
        </div>
      </section>

      <section className="card">
        <h2>Quyền riêng tư</h2>
        <div className="check">
          <input id="hist" type="checkbox" checked={s.saveHistory} onChange={(e) => set("saveHistory", e.target.checked)} />
          <div><label htmlFor="hist" className="label">Lưu các câu đã dịch trên máy này</label>
            <p className="hint">Mặc định tắt. Chỉ lưu văn bản, không bao giờ lưu âm thanh. Mọi thứ được xử lý trên máy bạn.</p></div>
        </div>
      </section>

      <div className="sticky-save">
        {error && <div className="alert" role="alert" style={{ marginBottom: 10 }}>{error}</div>}
        <div className="row">
          <button className="btn primary" onClick={save} disabled={!dirty}>Lưu thay đổi</button>
          {saved && <span className="ok" role="status">Đã lưu</span>}
        </div>
      </div>
    </div>
  );
}
