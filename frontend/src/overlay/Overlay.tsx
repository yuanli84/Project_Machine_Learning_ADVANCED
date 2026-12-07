import { useEffect, useState } from "react";
import { useEngine } from "../shared/useEngine";
import { CaptionBar } from "../shared/CaptionBar";
import { useHubEvent } from "../shared/hub";
import type { ScreenEvent } from "../types";

const IDLE_MS = 7000;   // sau chừng này mà không có chữ mới thì mờ dần

export function Overlay() {
  const { caption, liveSrc, finals, settings } = useEngine();
  const [idle, setIdle] = useState(true);
  const [locked, setLocked] = useState(true);   // ngoài Electron coi như đã khoá
  // Pipeline B: chữ đọc được trên màn hình. Câu mới nhất (của A hoặc B) được hiện.
  const [screen, setScreen] = useState<{ vi: string; en: string; at: number } | null>(null);
  const [captionAt, setCaptionAt] = useState(0);
  useHubEvent<ScreenEvent>("screen", (e) => setScreen(e.blocks.length
    ? { vi: e.blocks.map((b) => b.vi).join(" "), en: e.blocks.map((b) => b.en).join(" "), at: Date.now() } : null));
  useEffect(() => { if (caption) setCaptionAt(Date.now()); }, [caption]);

  useEffect(() => {
    document.documentElement.classList.add("overlay");
    const api = window.electronAPI?.overlay;
    if (!api) return;
    void api.get().then((s) => setLocked(s.locked));
    return api.onChange((s) => setLocked(s.locked));
  }, []);

  // Có chữ mới thì hiện lại, và hẹn giờ mờ đi.
  useEffect(() => {
    if (!caption && !screen) return;
    setIdle(false);
    if (screen) return;                          // chữ trên màn hình còn đó thì không làm mờ
    const t = setTimeout(() => setIdle(true), IDLE_MS);
    return () => clearTimeout(t);
  }, [caption, screen]);
  const fromScreen = screen && screen.at >= captionAt;

  const previous = caption ? finals.find((l) => l.utt < caption.utt)?.vi : undefined;   // câu chốt ngay trước câu đang hiện
  const unlocked = !locked;

  return (
    <div className="ov" data-idle={idle && !unlocked} data-unlocked={unlocked}>
      <div className="ov-hint">Kéo để di chuyển, kéo mép để đổi cỡ. Ctrl+Alt+L để khoá.</div>
      {fromScreen ? (
        <CaptionBar
          caption={{ utt: -1, stable: screen.vi, tail: "", final: true, src: screen.en }}
          fontSize={settings.fontSize}
          opacity={settings.opacity}
          showSource={settings.showSource}
        />
      ) : (caption || unlocked) && (
        <CaptionBar
          caption={caption}
          previous={caption ? previous : undefined}
          liveSrc={liveSrc}
          fontSize={settings.fontSize}
          opacity={settings.opacity}
          showSource={settings.showSource}
          emptyText="Phụ đề sẽ hiện ở đây"
        />
      )}
    </div>
  );
}
