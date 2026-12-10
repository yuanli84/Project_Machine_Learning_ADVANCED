import type { CSSProperties } from "react";
import type { Caption } from "../types";
import type { FinalLine } from "./useEngine";

interface Props {
  /** Các câu đã chốt, mới nhất ở đầu (như `finals` của useEngine). */
  finals: FinalLine[];
  /** Câu đang nói (bản tạm). Chỉ phần đã ổn định được hiện, phần đuôi hay đổi thì ẩn. */
  caption: Caption | null;
  liveSrc?: string;
  fontSize: number;
  opacity: number;
  showSource: boolean;
  /** Số câu tối đa xếp trong cột. */
  maxLines?: number;
  emptyText?: string;
}

/**
 * Phụ đề Pipeline A dạng một cột, mỗi câu một khối, câu mới nhất ở dưới cùng.
 * Vì sao: dịch không tức thì nên bản tạm đổi chữ liên tục; để một dòng cứ chạy và bị viết lại thì rất rối.
 * Ở đây câu chỉ xuất hiện khi đã chốt (bản Whisper thay đúng chỗ bản tạm, không nhảy dòng), còn câu đang nói chỉ
 * hiện phần đã ổn định, mờ, ở cuối cột.
 */
export function CaptionColumn({ finals, caption, liveSrc, fontSize, opacity, showSource, maxLines = 4, emptyText }: Props) {
  const style = { fontSize, ["--cap-op" as string]: opacity } as CSSProperties;

  // finals mới nhất ở đầu → đảo lại cho cũ ở trên, mới ở dưới.
  const lines = finals.slice(0, maxLines).reverse();
  const lastFinalUtt = finals[0]?.utt ?? -1;
  const pending = caption && !caption.final && caption.utt > lastFinalUtt && caption.stable ? caption : null;
  const shown = pending ? lines.slice(-(maxLines - 1)) : lines;

  if (shown.length === 0 && !pending) {
    return <div className="cap cap-col" style={style}><div className="cap-empty">{emptyText ?? "Chưa có phụ đề"}</div></div>;
  }
  return (
    <div className="cap cap-col" style={style} aria-live="polite">
      {shown.map((l, i) => (
        <div className="cap-sent" key={l.utt} data-age={shown.length - 1 - i + (pending ? 1 : 0)}>
          <div className="cap-main">{l.vi}</div>
          {showSource && l.en && <div className="cap-src">{l.en}</div>}
        </div>
      ))}
      {pending && (
        <div className="cap-sent pending" key={`p${pending.utt}`} data-age={0}>
          <div className="cap-main">{pending.stable}</div>
          {showSource && (liveSrc || pending.src) && <div className="cap-src">{liveSrc || pending.src}</div>}
        </div>
      )}
    </div>
  );
}
