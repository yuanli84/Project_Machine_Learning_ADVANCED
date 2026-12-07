import { useEffect, useState } from "react";
import { useEngine } from "../shared/useEngine";
import { CaptionBar } from "../shared/CaptionBar";

const IDLE_MS = 7000;   // sau chừng này mà không có chữ mới thì mờ dần

export function Overlay() {
  const { caption, liveSrc, finals, settings } = useEngine();
  const [idle, setIdle] = useState(true);
  const [locked, setLocked] = useState(true);   // ngoài Electron coi như đã khoá

  useEffect(() => {
    document.documentElement.classList.add("overlay");
    const api = window.electronAPI?.overlay;
    if (!api) return;
    void api.get().then((s) => setLocked(s.locked));
    return api.onChange((s) => setLocked(s.locked));
  }, []);

  // Có chữ mới thì hiện lại, và hẹn giờ mờ đi.
  useEffect(() => {
    if (!caption) return;
    setIdle(false);
    const t = setTimeout(() => setIdle(true), IDLE_MS);
    return () => clearTimeout(t);
  }, [caption]);

  const previous = caption ? finals.find((l) => l.utt < caption.utt)?.vi : undefined;   // câu chốt ngay trước câu đang hiện
  const unlocked = !locked;

  return (
    <div className="ov" data-idle={idle && !unlocked} data-unlocked={unlocked}>
      <div className="ov-hint">Kéo để di chuyển, kéo mép để đổi cỡ. Ctrl+Alt+L để khoá.</div>
      {(caption || unlocked) && (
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
