import { useState } from "react";
import { useEngine } from "../shared/useEngine";
import type { EngineView, Link } from "../shared/useEngine";
import { useVideoEngineState } from "../shared/useVideos";
import type { EngineState } from "../types";
import { SessionTab } from "./SessionTab";
import { VideoTab } from "./VideoTab";
import { Player } from "./Player";
import { GlossaryTab } from "./GlossaryTab";
import { SettingsTab } from "./SettingsTab";
import { HistoryTab } from "./HistoryTab";

const TABS = [
  { id: "session", label: "Dịch trực tiếp" },   // Pipeline A
  { id: "video", label: "Dịch video" },          // Pipeline C
  { id: "glossary", label: "Thuật ngữ" },
  { id: "settings", label: "Cài đặt" },
  { id: "history", label: "Lịch sử" },
] as const;
type TabId = (typeof TABS)[number]["id"];

/** Gộp trạng thái kết nối backend và một engine thành một đèn và một câu dễ hiểu. */
function status(link: Link, e: EngineView["state"] | EngineState): { lamp: string; text: string } {
  if (link === "offline") return { lamp: "offline", text: "Chưa kết nối backend" };
  if (link === "connecting" || link === "reconnecting") return { lamp: "connecting", text: "Đang kết nối..." };
  const text = ({ starting: "Đang nạp model", idle: "Sẵn sàng", running: "Đang dịch", error: "Có lỗi", stopped: "Đã dừng" } as Record<string, string>)[e.state] ?? e.state;
  return { lamp: e.state, text };
}

export function Panel() {
  const engine = useEngine();
  const video = useVideoEngineState();
  const [tab, setTab] = useState<TabId>("session");
  const [playing, setPlaying] = useState<number | null>(null);
  const live = status(engine.link, engine.state);
  const vid = status(video.link, video.state);
  const st = tab === "video" ? vid : live;

  if (playing !== null) {
    return <Player id={playing} ready={video.state.ready} onBack={() => setPlaying(null)} />;
  }

  return (
    <div className="app">
      <nav className="rail" aria-label="Chức năng">
        <div className="brand"><span className="lamp" data-s={st.lamp} />Dịch Anh–Việt</div>
        <div className="tabs" role="tablist" aria-orientation="vertical">
          {TABS.map((t) => (
            <button key={t.id} role="tab" className="tab" aria-selected={tab === t.id}
              aria-controls={`panel-${t.id}`} id={`tab-${t.id}`} onClick={() => setTab(t.id)}>
              {t.label}
            </button>
          ))}
        </div>
        <div className="rail-foot">
          <div><span className="lamp" data-s={live.lamp} /> Trực tiếp: {live.text}</div>
          <div><span className="lamp" data-s={vid.lamp} /> Video: {vid.text}</div>
        </div>
      </nav>
      <main className="main" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "session" && <SessionTab engine={engine} />}
        {tab === "video" && (
          <>
            {video.state.state === "error" && video.link === "connected" && <div className="alert" role="alert">{video.state.message}</div>}
            <VideoTab ready={video.state.ready} onOpen={setPlaying} />
          </>
        )}
        {tab === "glossary" && <GlossaryTab />}
        {tab === "settings" && <SettingsTab current={engine.settings} />}
        {tab === "history" && <HistoryTab saving={engine.settings.saveHistory} />}
      </main>
    </div>
  );
}
