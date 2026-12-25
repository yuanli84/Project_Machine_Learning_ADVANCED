import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import type { Caption } from "../types";
import type { FinalLine } from "./useEngine";

const LINE_HEIGHT = 1.35;
const MAX_HISTORY = 30;
const BOX_PAD_Y = 30;   // padding trên + dưới của .cs-box (14 + 16)

interface Props {
  caption: Caption | null;
  finals: FinalLine[];
  liveSrc?: string;
  fontSize: number;
  opacity: number;
  showSource: boolean;
  /** Hiện kích thước khung, số dòng, số câu (lúc mở khoá để chỉnh). */
  showInfo?: boolean;
  emptyText?: string;
}

/** Phụ đề nhiều dòng: câu đầu ở dòng 1, câu mới nối bên dưới, đầy khung thì đẩy câu cũ lên trên từng dòng một. */
export function CaptionStack({ caption, finals, liveSrc, fontSize, opacity, showSource, showInfo, emptyText }: Props) {
  const areaRef = useRef<HTMLDivElement>(null);
  const flowRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ w: 0, h: 0 });
  const srcRef = useRef<HTMLDivElement>(null);
  const [shift, setShift] = useState(0);
  const [visible, setVisible] = useState(0);
  const [contentH, setContentH] = useState(0);
  const [srcH, setSrcH] = useState(0);

  // Dòng cao đúng số px nguyên: mọi câu cao bằng bội số của nó, nên khung cắt luôn trùng ranh giới dòng.
  const lh = Math.round(fontSize * LINE_HEIGHT);
  const lines = Math.max(1, Math.floor((box.h - BOX_PAD_Y - srcH) / lh));
  const viewH = lines * lh;

  useLayoutEffect(() => {
    const el = areaRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setBox({ w: Math.round(e.contentRect.width), h: Math.floor(e.contentRect.height) }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const history = caption ? finals.filter((l) => l.utt < caption.utt).slice(0, MAX_HISTORY).reverse() : [];

  useLayoutEffect(() => {
    setSrcH(srcRef.current ? srcRef.current.offsetHeight + 6 : 0);   // + gap
    const flow = flowRef.current;
    if (!flow) return;
    setContentH(flow.offsetHeight);
    const s = Math.max(0, flow.offsetHeight - viewH);
    setShift(s);
    setVisible(Array.from(flow.children).filter((c) => {
      const el = c as HTMLElement;
      return el.offsetTop + el.offsetHeight > s;
    }).length);
  }, [caption, finals, fontSize, viewH, box.w, showSource, liveSrc]);

  const kind = caption ? (caption.final ? "final" : "draft") : undefined;
  const src = caption?.final ? caption.src : liveSrc || caption?.src;
  const style = { fontSize, ["--cap-op" as string]: opacity } as CSSProperties;

  return (
    <div className="cs-area" ref={areaRef} style={style} aria-live="polite">
      {showInfo && (
        <div className="cs-info">
          {box.w}×{viewH}px · chữ {fontSize}px · {lines} dòng · đang hiện {visible} câu
        </div>
      )}
      <div className="cap cs-box">
        {caption ? (
          <div className="cs-view" style={{ height: Math.min(contentH || lh, viewH) }}>
            <div className="cs-flow" ref={flowRef} style={{ lineHeight: `${lh}px`, transform: `translateY(-${shift}px)` }}>
              {history.map((l) => <div key={l.utt} className="cs-line old">{l.vi}</div>)}
              <div key={caption.utt} className="cs-line cur">
                <span className="lamp" data-k={kind} title={caption.final ? "Bản chốt" : "Bản tạm"} />
                <span>{caption.stable}</span>
                {caption.tail && <span className="tail">{caption.stable ? " " : ""}{caption.tail}</span>}
              </div>
            </div>
          </div>
        ) : (
          <div className="cap-empty">{emptyText ?? "Chưa có phụ đề"}</div>
        )}
        {showSource && src && <div className="cap-src" ref={srcRef}>{src}</div>}
      </div>
    </div>
  );
}
