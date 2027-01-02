import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { api, ApiError, translateImage } from "../api";
import type { EngineState, ImageCaps, ImageRegion, ImageResult, ScreenEvent } from "../types";
import { EngineAlert } from "./EngineAlert";

const msg = (e: unknown) => (e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Không thực hiện được");
const MODES = [
  { id: "image", label: "Ảnh" },
  { id: "screen", label: "Màn hình" },
  { id: "camera", label: "Camera" },
] as const;
type Mode = (typeof MODES)[number]["id"];

/** Ảnh hoặc video kèm các hộp bản dịch phủ đúng chỗ chữ gốc (toạ độ quy ra phần trăm nên tự co theo khung). */
function Annotated({ result, showVi, children }: { result: ImageResult | null; showVi: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || !result?.w) return;
    const ro = new ResizeObserver(() => setScale(el.clientWidth / result.w));
    ro.observe(el);
    return () => ro.disconnect();
  }, [result?.w]);
  return (
    <div className="annot" ref={ref}>
      {children}
      {showVi && result && result.w > 0 && result.blocks.map((b, i) => {
        const [x0, y0, x1, y1] = b.box;
        const lineH = (y1 - y0) / Math.max(1, b.lines.length);
        return (
          <div key={i} className="ibox" title={b.en} style={{
            left: `${(x0 / result.w) * 100}%`, top: `${(y0 / result.h) * 100}%`,
            width: `${((x1 - x0) / result.w) * 100}%`, minHeight: `${((y1 - y0) / result.h) * 100}%`,
            fontSize: Math.max(10, Math.min(40, lineH * scale * 0.72)),
          }}>{b.vi}</div>
        );
      })}
    </div>
  );
}

function Blocks({ result, empty }: { result: ImageResult | null; empty: string }) {
  if (!result) return <p className="empty">{empty}</p>;
  if (!result.blocks.length) return <p className="empty">Không thấy chữ tiếng Anh nào.</p>;
  return (
    <>
      <ol className="iblocks">
        {result.blocks.map((b, i) => (
          <li key={i}><div className="vi">{b.vi}</div><div className="en">{b.en}</div></li>
        ))}
      </ol>
      {result.ms?.total !== undefined && (
        <div className="hint">Đọc chữ {Math.round(result.ms.ocr)} ms, dịch {Math.round(result.ms.mt)} ms, tổng {Math.round(result.ms.total)} ms</div>
      )}
    </>
  );
}

function RegionSelect({ value, onChange, id }: { value: ImageRegion; onChange: (r: ImageRegion) => void; id: string }) {
  return (
    <label className="field" htmlFor={id}>Dịch chữ ở đâu
      <select id={id} className="input" value={value} onChange={(e) => onChange(e.target.value as ImageRegion)}>
        <option value="full">Toàn bộ ảnh</option>
        <option value="subtitle">Chỉ dải phụ đề phía dưới ảnh</option>
      </select>
    </label>
  );
}

// ---------------- Ảnh: tải lên, kéo thả, dán ----------------
function ImageMode({ ready }: { ready: boolean }) {
  const [url, setUrl] = useState<string | null>(null);
  const [result, setResult] = useState<ImageResult | null>(null);
  const [region, setRegion] = useState<ImageRegion>("full");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [drag, setDrag] = useState(false);
  const [showVi, setShowVi] = useState(true);
  const fileRef = useRef<HTMLInputElement>(null);
  const last = useRef<{ blob: Blob; name: string } | null>(null);

  const run = useCallback(async (blob: Blob, name: string, r: ImageRegion) => {
    setError(""); setBusy(true); setResult(null);
    try { setResult(await translateImage(blob, name, r)); }
    catch (e) { setError(msg(e)); }
    finally { setBusy(false); }
  }, []);

  const open = useCallback((f: File | Blob | null | undefined, name = "anh.png") => {
    if (!f) return;
    if (!f.type.startsWith("image/")) { setError("Chỉ nhận file ảnh (png, jpg, webp, bmp)."); return; }
    setUrl((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(f); });
    const n = f instanceof File ? f.name : name;
    last.current = { blob: f, name: n };
    void run(f, n, region);
  }, [region, run]);

  // Dán ảnh (Ctrl+V), ví dụ ảnh chụp màn hình bằng Win+Shift+S
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const item = [...(e.clipboardData?.items ?? [])].find((i) => i.type.startsWith("image/"));
      if (item) { e.preventDefault(); open(item.getAsFile(), "anh-dan.png"); }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [open]);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);

  return (
    <div className="stack">
      <section className="card">
        <div className="row-opts">
          <RegionSelect id="img-region" value={region} onChange={(r) => {
            setRegion(r); if (last.current) void run(last.current.blob, last.current.name, r);
          }} />
          <label className="chk"><input type="checkbox" checked={showVi} onChange={(e) => setShowVi(e.target.checked)} />
            Phủ bản dịch lên ảnh</label>
        </div>
        <div className="drop" data-drag={drag}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); open(e.dataTransfer.files[0]); }}>
          <div>Kéo ảnh vào đây, dán bằng <kbd>Ctrl</kbd>+<kbd>V</kbd>, hoặc</div>
          <button className="btn primary" onClick={() => fileRef.current?.click()} disabled={busy}>Chọn ảnh</button>
          <input ref={fileRef} type="file" hidden accept="image/png,image/jpeg,image/webp,image/bmp"
            onChange={(e) => { open(e.target.files?.[0]); e.target.value = ""; }} />
          <div className="hint">Ảnh chụp màn hình, biển hiệu, tài liệu, khung phim có phụ đề cứng. Chữ tiếng Anh sang tiếng Việt.</div>
        </div>
        {!ready && <div className="note">Engine ảnh chưa sẵn sàng, đợi đèn "Ảnh" báo Sẵn sàng.</div>}
        {error && <div className="alert" role="alert">{error}</div>}
      </section>
      {url && (
        <section className="isplit">
          <div className="card">
            <Annotated result={result} showVi={showVi}><img src={url} alt="Ảnh cần dịch" /></Annotated>
          </div>
          <div className="card" aria-live="polite">
            <h2>Bản dịch</h2>
            {busy ? <p className="hint">Đang đọc chữ và dịch...</p> : <Blocks result={result} empty="" />}
          </div>
        </section>
      )}
    </div>
  );
}

// ---------------- Màn hình: đọc liên tục ----------------
function ScreenMode({ state, caps, screen }: { state: EngineState; caps: ImageCaps; screen: ScreenEvent | null }) {
  const monitors = caps.monitors ?? [];
  const [monitor, setMonitor] = useState(1);
  const picker0 = window.electronAPI?.region;
  // Dịch chữ ở đâu: trong vùng tự khoanh (mặc định khi chạy trong app), dải phụ đề phía dưới, hoặc toàn bộ màn hình.
  const [where, setWhere] = useState<"custom" | ImageRegion>(picker0 ? "custom" : "subtitle");
  // Vùng người dùng tự khoanh, theo tỉ lệ 0..1 của màn hình.
  const [custom, setCustom] = useState<number[] | null>(null);
  const [fps, setFps] = useState(2);
  const [error, setError] = useState("");
  const running = state.state === "running";
  const overlay = window.electronAPI?.overlay;
  const picker = window.electronAPI?.region;

  const pick = async () => {
    setError("");
    try {
      const r = await picker?.pick(monitors.find((m) => m.index === monitor) ?? null);
      if (r) setCustom(r);
    } catch (e) { setError(msg(e)); }
  };
  const chooseWhere = (w: "custom" | ImageRegion) => {
    setWhere(w);
    if (w === "custom" && !custom) void pick();     // chọn khoanh vùng mà chưa có khung: mở màn hình khoanh luôn
  };
  const region: ImageRegion | number[] | null = where === "custom" ? custom : where;

  const start = async () => {
    if (!region) return;
    await window.electronAPI?.capture?.exclude(true);   // không đọc lại chữ của chính cửa sổ app
    await api.screenStart({ monitor, region, fps });
  };
  const stop = async () => {
    await api.screenStop();
    await window.electronAPI?.capture?.exclude(false);
  };
  // Engine dừng hoặc lỗi thì cho chụp lại cửa sổ app như bình thường.
  useEffect(() => { if (!running) void window.electronAPI?.capture?.exclude(false); }, [running]);
  const pct = (v: number) => `${Math.round(v * 100)}%`;

  const act = async (f: () => Promise<void>) => {
    setError("");
    try { await f(); } catch (e) { setError(msg(e)); }
  };

  return (
    <div className="stack">
      <section className="card">
        <div className="row-opts">
          <label className="field" htmlFor="scr-mon">Màn hình
            <select id="scr-mon" className="input" value={monitor} disabled={running} onChange={(e) => { setMonitor(+e.target.value); setCustom(null); }}>
              {(monitors.length ? monitors : [{ index: 1, width: 0, height: 0, left: 0, top: 0 }]).map((m) => (
                <option key={m.index} value={m.index}>Màn hình {m.index}{m.width ? ` (${m.width}×${m.height})` : ""}</option>
              ))}
            </select>
          </label>
          <label className="field" htmlFor="scr-where">Dịch chữ ở đâu
            <select id="scr-where" className="input" value={where} disabled={running}
              onChange={(e) => chooseWhere(e.target.value as "custom" | ImageRegion)}>
              {picker && <option value="custom">Chỉ trong vùng tôi khoanh trên màn hình</option>}
              <option value="subtitle">Dải phụ đề phía dưới màn hình</option>
              <option value="full">Toàn bộ màn hình</option>
            </select>
          </label>
          <label className="field" htmlFor="scr-fps">Tốc độ đọc
            <select id="scr-fps" className="input" value={fps} disabled={running} onChange={(e) => setFps(+e.target.value)}>
              <option value={1}>1 lần/giây (nhẹ máy)</option>
              <option value={2}>2 lần/giây</option>
              <option value={4}>4 lần/giây (phụ đề đổi nhanh)</option>
            </select>
          </label>
        </div>
        <div className="where-note">
          {where === "custom" && (custom ? (
            <>
              <span>Chỉ chữ nằm trong khung đã khoanh được dịch, chữ ngoài khung được bỏ qua. Khung đang chọn: ngang
                {" "}{pct(custom[0])} đến {pct(custom[2])}, dọc {pct(custom[1])} đến {pct(custom[3])} màn hình.</span>
              <button className="btn small" disabled={running} onClick={() => void pick()}>Khoanh lại</button>
            </>
          ) : (
            <>
              <span>Chưa khoanh vùng. Bấm nút bên cạnh rồi kéo chuột quanh chỗ có chữ cần dịch; chỉ chữ trong khung đó được dịch.</span>
              <button className="btn small primary" disabled={running} onClick={() => void pick()}>Khoanh vùng trên màn hình</button>
            </>
          ))}
          {where === "subtitle" && <span>Chỉ đọc dải phía dưới màn hình, chỗ phụ đề gắn cứng của video thường xuất hiện; chữ ở phần trên màn hình được bỏ qua.</span>}
          {where === "full" && <span>Đọc và dịch mọi chữ trên cả màn hình, hợp với trang web, tài liệu, game; chậm hơn và dễ dịch cả chữ không cần thiết.</span>}
        </div>
        <div className="row">
          {running
            ? <button className="btn primary" onClick={() => act(stop)}>Dừng đọc màn hình</button>
            : <button className="btn primary" disabled={!state.ready || !region} title={!region ? "Khoanh vùng trước khi bắt đầu" : undefined}
                onClick={() => act(start)}>Bắt đầu đọc màn hình</button>}
          {overlay && <button className="btn" onClick={() => void overlay.setVisible(true)}>Hiện cửa sổ phụ đề nổi</button>}
        </div>
        <p className="hint">
          App chụp màn hình vài lần mỗi giây, chỉ đọc lại khi hình thay đổi và chỉ dịch câu mới. Bản dịch hiện ở dưới và
          trên cửa sổ phụ đề nổi, câu cũ được đẩy lên trên để đọc lại. Khung khoanh càng sát chỗ có chữ thì đọc càng nhanh.
          Đặt cửa sổ phụ đề nổi ra ngoài khung để app không đọc lại chính bản dịch.
        </p>
        {error && <div className="alert" role="alert">{error}</div>}
      </section>
      <section className="card" aria-live="polite">
        <h2>{running ? "Đang đọc màn hình" : "Chữ đọc được"}</h2>
        <Blocks result={screen} empty={running ? "Chưa thấy chữ tiếng Anh trong vùng đã chọn." : "Bấm Bắt đầu để đọc màn hình."} />
      </section>
    </div>
  );
}

// ---------------- Camera ----------------
function CameraMode({ ready }: { ready: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const [on, setOn] = useState(false);
  const [live, setLive] = useState(false);
  const [result, setResult] = useState<ImageResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const stopCam = useCallback(() => {
    const s = video.current?.srcObject as MediaStream | null;
    s?.getTracks().forEach((t) => t.stop());
    if (video.current) video.current.srcObject = null;
    setOn(false); setLive(false); setResult(null);
  }, []);
  useEffect(() => stopCam, [stopCam]);

  const startCam = async () => {
    setError("");
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      if (video.current) { video.current.srcObject = s; await video.current.play(); }
      setOn(true);
    } catch (e) { setError("Không mở được camera: " + msg(e)); }
  };

  const snap = useCallback(async () => {
    const v = video.current;
    if (!v || !v.videoWidth || busyRef.current) return;
    busyRef.current = true; setBusy(true);
    try {
      const c = document.createElement("canvas");
      c.width = v.videoWidth; c.height = v.videoHeight;
      c.getContext("2d")!.drawImage(v, 0, 0);
      const blob = await new Promise<Blob | null>((r) => c.toBlob(r, "image/jpeg", 0.9));
      if (blob) setResult(await translateImage(blob, "camera.jpg", "full"));
      setError("");
    } catch (e) { setError(msg(e)); }
    finally { busyRef.current = false; setBusy(false); }
  }, []);

  // Dịch liên tục: chụp lại ngay khi lần trước xong, cách nhau tối thiểu 1,5 giây
  useEffect(() => {
    if (!live) return;
    let stop = false;
    void (async () => {
      while (!stop) {
        const t = Date.now();
        await snap();
        await new Promise((r) => setTimeout(r, Math.max(300, 1500 - (Date.now() - t))));
      }
    })();
    return () => { stop = true; };
  }, [live, snap]);

  return (
    <div className="stack">
      <section className="card">
        <div className="row">
          {on ? <button className="btn" onClick={stopCam}>Tắt camera</button>
            : <button className="btn primary" onClick={() => void startCam()}>Bật camera</button>}
          <button className="btn primary" disabled={!on || !ready || busy || live} onClick={() => void snap()}>Chụp và dịch</button>
          <label className="chk"><input type="checkbox" disabled={!on || !ready} checked={live} onChange={(e) => setLive(e.target.checked)} />
            Dịch liên tục</label>
        </div>
        <p className="hint">Hướng camera vào biển hiệu, sách, màn hình khác. Giữ yên tay và đủ sáng để đọc chữ tốt hơn.</p>
        {error && <div className="alert" role="alert">{error}</div>}
      </section>
      <section className="isplit">
        <div className="card">
          <Annotated result={result} showVi>
            <video ref={video} muted playsInline aria-label="Hình camera" />
          </Annotated>
          {!on && <p className="empty">Camera đang tắt.</p>}
        </div>
        <div className="card" aria-live="polite">
          <h2>Bản dịch</h2>
          <Blocks result={result} empty={on ? "Bấm Chụp và dịch." : ""} />
        </div>
      </section>
    </div>
  );
}

export function ImageTab({ state, caps, screen }: { state: EngineState; caps: ImageCaps; screen: ScreenEvent | null }) {
  const [mode, setMode] = useState<Mode>("image");
  return (
    <div className="page">
      <div className="page-head">
        <h1>Dịch hình ảnh</h1>
        <p className="muted">Đọc chữ tiếng Anh trong ảnh, trên màn hình hoặc qua camera (OCR), rồi dịch sang tiếng Việt.</p>
      </div>
      <div className="seg" role="tablist" aria-label="Nguồn ảnh">
        {MODES.map((m) => (
          <button key={m.id} role="tab" aria-selected={mode === m.id} className="seg-btn" onClick={() => setMode(m.id)}>{m.label}</button>
        ))}
      </div>
      {state.state === "error" && <EngineAlert engine="b" message={state.message} />}
      {mode === "image" && <ImageMode ready={state.ready} />}
      {mode === "screen" && <ScreenMode state={state} caps={caps} screen={screen} />}
      {mode === "camera" && <CameraMode ready={state.ready} />}
    </div>
  );
}
