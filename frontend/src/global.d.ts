import type { OverlayState } from "./types";

declare global {
  interface Window {
    /** Chỉ có khi chạy trong Electron (xem electron/preload.cjs). */
    electronAPI?: {
      overlay: {
        get(): Promise<OverlayState>;
        setVisible(v: boolean): Promise<void>;
        setLocked(v: boolean): Promise<void>;
        onChange(cb: (s: OverlayState) => void): () => void;
      };
    };
  }
}
export {};
