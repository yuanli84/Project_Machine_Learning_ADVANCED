import { useEffect, useRef, useState } from "react";
import { useEngine, type FinalLine } from "../shared/useEngine";
import { CaptionStack } from "../shared/CaptionStack";
import { OverlayContext } from "./OverlayContext";
import { useHubEvent } from "../shared/hub";
import type { Caption, ScreenEvent } from "../types";

const IDLE_MS = 7000;   // sau chừng này mà không có chữ mới thì mờ dần
const SCREEN_HISTORY = 30;

/** So sánh hai câu đọc từ màn hình, bỏ qua khác biệt nhỏ về hoa thường, dấu câu, khoảng trắng do OCR. */
const norm = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

export function Overlay() {
  const { caption, liveSrc, finals, settings } = useEngine();
  const [idle, setIdle] = useState(true);
  const [locked, setLocked] = useState(true);   // ngoài Electron coi như đã khoá

  // Pipeline B: chữ đọc được trên màn hình. Mỗi lần chữ đổi sang câu mới thì câu cũ được đẩy lên trên,
  // giống phụ đề nổi của pipeline A, để người xem đọc lại được câu trước và câu trước nữa.
  const [screen, setScreen] = useState<Caption | null>(null);
  const [screenHist, setScreenHist] = useState<FinalLine[]>([]);   // mới nhất đứng đầu
  const [screenAt, setScreenAt] = useState(0);
  const seq = useRef(0);
  const screenRef = useRef<Caption | null>(null);
  useHubEvent<ScreenEvent>("screen", (e) => {
    if (!e.blocks.length) return;                // vùng đọc tạm hết chữ: giữ nguyên các câu đang hiện
    const vi = e.blocks.map((b) => b.vi).join(" ");
    const en = e.blocks.map((b) => b.en).join(" ");
    const cur = screenRef.current;
    const a = cur ? norm(cur.src) : "", n = norm(en);
    // Lần đọc mới chỉ là một phần của dòng đang hiện (vd. còn mỗi chữ nền): giữ nguyên dòng đang hiện.
    const partOfCurrent = !!cur && n.length > 0 && a !== n && a.includes(n);
    if (!partOfCurrent && (!cur || a !== n)) {
      // Cùng câu nhưng đọc thêm vài chữ (phụ đề hiện dần, chữ nền lọt vào khung): cập nhật dòng hiện tại,
      // không đẩy thành một dòng mới, để phụ đề nổi không lặp lại cùng một câu.
      const sameSentence = !!cur && a.length > 0 && n.includes(a);
      if (cur && !sameSentence) {
        const old: FinalLine = { utt: cur.utt, vi: cur.stable, en: cur.src };
        setScreenHist((h) => [old, ...h].slice(0, SCREEN_HISTORY));
      }
      if (!sameSentence) seq.current += 1;
      const next: Caption = { utt: seq.current, stable: vi, tail: "", final: true, src: en };
      screenRef.current = next;
      setScreen(next);
    }
    setScreenAt(Date.now());                     // chữ còn trên màn hình thì overlay không mờ đi
  });

  const [captionAt, setCaptionAt] = useState(0);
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
    const t = setTimeout(() => setIdle(true), IDLE_MS);
    return () => clearTimeout(t);
  }, [caption, screen, screenAt]);
  const fromScreen = !!screen && screenAt >= captionAt;

  const unlocked = !locked;
  const [ctxOpen, setCtxOpen] = useState(false);

  return (
    <div className="ov" data-idle={idle && !unlocked && !ctxOpen} data-unlocked={unlocked}>
      <div className="ov-hint">Kéo để di chuyển, kéo mép để đổi cỡ. Ctrl+Alt+L để khoá, Ctrl+Alt+K để đổi ngữ cảnh.</div>
      <OverlayContext unlocked={unlocked} onOpenChange={setCtxOpen} />
      {fromScreen ? (
        <CaptionStack
          caption={screen}
          finals={screenHist}
          fontSize={settings.fontSize}
          opacity={settings.opacity}
          showSource={settings.showSource}
          showInfo={unlocked}
        />
      ) : (caption || unlocked) && (
        <CaptionStack
          caption={caption}
          finals={finals}
          liveSrc={liveSrc}
          fontSize={settings.fontSize}
          opacity={settings.opacity}
          showSource={settings.showSource}
          showInfo={unlocked}
          emptyText="Phụ đề sẽ hiện ở đây"
        />
      )}
    </div>
  );
}
