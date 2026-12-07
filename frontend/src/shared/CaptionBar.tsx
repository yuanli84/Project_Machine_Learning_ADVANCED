import type { CSSProperties } from "react";
import type { Caption } from "../types";

interface Props {
  caption: Caption | null;
  /** Câu đã chốt ngay trước đó, hiện mờ ở trên. */
  previous?: string;
  liveSrc?: string;
  fontSize: number;
  opacity: number;
  showSource: boolean;
  emptyText?: string;
}

/** Thanh phụ đề: phần đã ổn định hiện đậm, phần còn đổi được hiện mờ nghiêng. */
export function CaptionBar({ caption, previous, liveSrc, fontSize, opacity, showSource, emptyText }: Props) {
  const style = { fontSize, ["--cap-op" as string]: opacity } as CSSProperties;
  const kind = caption ? (caption.final ? "final" : "draft") : undefined;
  const src = caption?.final ? caption.src : liveSrc || caption?.src;
  return (
    <div className="cap" style={style} aria-live="polite">
      {previous && <div className="cap-prev">{previous}</div>}
      {caption ? (
        <div className="cap-row">
          <span className="lamp" data-k={kind} title={caption.final ? "Bản chốt" : "Bản tạm"} />
          <div className="cap-main">
            <span>{caption.stable}</span>
            {caption.tail && <span className="tail">{caption.stable ? " " : ""}{caption.tail}</span>}
          </div>
        </div>
      ) : (
        <div className="cap-empty">{emptyText ?? "Chưa có phụ đề"}</div>
      )}
      {showSource && src && <div className="cap-src">{src}</div>}
    </div>
  );
}
