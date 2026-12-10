import { useState } from "react";
import { api } from "../api";
import { useHubEvent, useLink, useOnConnected } from "./hub";
import type { Link } from "./hub";
import type { EngineState, ImageCaps, ScreenEvent } from "../types";

/** Trạng thái engine Pipeline B, danh sách màn hình, và chữ đọc được trên màn hình (cập nhật qua SignalR). */
export function useImageEngine(): { link: Link; state: EngineState; caps: ImageCaps; screen: ScreenEvent | null } {
  const link = useLink();
  const [state, setState] = useState<EngineState>({ state: "starting", message: "Đang kết nối backend...", ready: false });
  const [caps, setCaps] = useState<ImageCaps>({});
  const [screen, setScreen] = useState<ScreenEvent | null>(null);
  const loadCaps = () => { void api.imageCapabilities().then(setCaps).catch(() => {}); };
  useHubEvent<EngineState>("imageState", (s) => { setState(s); if (s.ready) loadCaps(); });
  useHubEvent<ScreenEvent>("screen", (e) => setScreen(e.blocks.length ? e : null));
  useOnConnected(() => { void api.imageHealth().then(setState).catch(() => {}); loadCaps(); });
  return { link, state, caps, screen };
}
