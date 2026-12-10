import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, exportUrl, videoUrl } from "../api";
import { useVideoDetail } from "../shared/useVideos";
import { fmtTime } from "./VideoTab";
import type { Cue } from "../types";

/** Chỉ số câu cuối có start <= t (tìm nhị phân), -1 nếu chưa tới câu nào. */
export function cueIndexAt(cues: Cue[], t: number): number {
  let lo = 0, hi = cues.length - 1, ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (cues[mid].start <= t) { ans = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return ans;
}

export function Player({ id, ready, onBack }: { id: number; ready: boolean; onBack: () => void }) {
  const { video, cues, error } = useVideoDetail(id);
  const vref = useRef<HTMLVideoElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLOListElement>(null);
  const [t, setT] = useState(0);
  const [showEn, setShowEn] = useState(true);
  const [showVi, setShowVi] = useState(true);
  const [follow, setFollow] = useState(true);
  const [playErr, setPlayErr] = useState("");
  const [menu, setMenu] = useState(false);

  // Cập nhật thời gian mượt khi đang phát (timeupdate chỉ ~4 lần/giây).
  useEffect(() => {
    const v = vref.current;
    if (!v) return;
    let raf = 0;
    const tick = () => { setT(v.currentTime); raf = requestAnimationFrame(tick); };
    const play = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(tick); };
    const stop = () => { cancelAnimationFrame(raf); setT(v.currentTime); };
    v.addEventListener("play", play); v.addEventListener("pause", stop);
    v.addEventListener("seeked", stop); v.addEventListener("ended", stop);
    return () => { cancelAnimationFrame(raf); v.removeEventListener("play", play); v.removeEventListener("pause", stop);
      v.removeEventListener("seeked", stop); v.removeEventListener("ended", stop); };
  }, []);

  const active = useMemo(() => cueIndexAt(cues, t), [cues, t]);
  const shown = active >= 0 && t <= cues[active].end + 0.5 ? cues[active] : null;

  // Cuộn danh sách theo câu đang nói.
  useEffect(() => {
    if (!follow || active < 0) return;
    listRef.current?.querySelector<HTMLElement>(`[data-idx="${cues[active].idx}"]`)
      ?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [active, follow, cues]);

  const seek = useCallback((time: number) => {
    const v = vref.current;
    if (v) { v.currentTime = time; setT(time); }
  }, []);

  const toggleFull = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void stageRef.current?.requestFullscreen();
  };

  const busy = video?.status === "processing" || video?.status === "queued";
  const pct = video && video.duration ? Math.round(video.progress * 100) : 0;

  return (
    <div className="player">
      <header className="pbar">
        <button className="btn ghost" onClick={onBack}>Quay lại</button>
        <h1 className="ptitle" title={video?.name}>{video?.name ?? "Đang tải..."}</h1>
        {busy && <span className="pstat" role="status">{video?.status === "queued" ? "Đang chờ" : video?.duration ? `Đang dịch ${pct}%` : "Đang chuẩn bị"}</span>}
        <div className="pright">
          <label className="chk"><input type="checkbox" checked={showEn} onChange={(e) => setShowEn(e.target.checked)} />Tiếng Anh</label>
          <label className="chk"><input type="checkbox" checked={showVi} onChange={(e) => setShowVi(e.target.checked)} />Tiếng Việt</label>
          <div className="menu">
            <button className="btn" aria-haspopup="menu" aria-expanded={menu} disabled={!cues.length} onClick={() => setMenu((m) => !m)}>Xuất phụ đề</button>
            {menu && (
              <div className="menu-list" role="menu" onClick={() => setMenu(false)}>
                <a role="menuitem" href={exportUrl(id, "both")} download>Song ngữ (.srt)</a>
                <a role="menuitem" href={exportUrl(id, "en")} download>Chỉ tiếng Anh (.srt)</a>
                <a role="menuitem" href={exportUrl(id, "vi")} download>Chỉ tiếng Việt (.srt)</a>
              </div>
            )}
          </div>
        </div>
      </header>
      {busy && <progress className="pprog" value={video?.duration ? video.progress : undefined} max={1} aria-label="Tiến độ dịch" />}

      <div className="pgrid">
        <div className="stage-col">
          <div className="vstage" ref={stageRef} data-testid="stage">
            <video ref={vref} src={videoUrl(id)} controls controlsList="nofullscreen" playsInline preload="metadata"
              onError={() => setPlayErr("Không phát được video này trong trình phát. Hãy đổi sang MP4 (H.264 + AAC) rồi tải lại. Bản dịch vẫn tạo được bình thường.")}
              onLoadedMetadata={() => setPlayErr("")} />
            {(showEn || showVi) && shown && (
              <div className="vcap" data-testid="overlay" aria-live="off">
                {showEn && <div className="vcap-en" lang="en">{shown.en}</div>}
                {showVi && <div className="vcap-vi" lang="vi">{shown.vi || "Đang dịch..."}</div>}
              </div>
            )}
            <button className="fsbtn" onClick={toggleFull} aria-label="Toàn màn hình">Toàn màn hình</button>
          </div>
          {playErr && <div className="alert" role="alert">{playErr}</div>}
          {error && <div className="alert" role="alert">{error}</div>}
          {video?.status === "error" && <div className="alert" role="alert">{video.message}</div>}
          {video && (video.status === "uploaded" || video.status === "cancelled") && (
            <div className="note">
              {video.status === "cancelled" ? "Đã huỷ dịch. " : "Video chưa được dịch. "}
              <button className="btn primary" disabled={!ready} onClick={() => void api.processVideo(id, {}).catch(() => {})}>Dịch video này</button>
            </div>
          )}
        </div>

        <aside className="tcol" aria-label="Bản dịch">
          <div className="thead">
            <h2>Bản dịch</h2>
            <label className="chk"><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} />Tự cuộn</label>
          </div>
          {cues.length === 0 && <div className="empty">{busy ? "Câu đầu tiên sẽ hiện ở đây khi nhận dạng xong." : "Chưa có bản dịch."}</div>}
          <ol className="cues" ref={listRef} data-testid="cues">
            {cues.map((c, i) => (
              <li key={c.idx} data-idx={c.idx} data-active={i === active}>
                <button className="cue" onClick={() => seek(c.start)} aria-current={i === active}>
                  <span className="ctime">{fmtTime(c.start)}</span>
                  {showEn && <span className="cen" lang="en">{c.en}</span>}
                  {showVi && <span className={c.vi ? "cvi" : "cvi pending"} lang="vi">{c.vi || "Đang dịch..."}</span>}
                </button>
              </li>
            ))}
          </ol>
        </aside>
      </div>
    </div>
  );
}
