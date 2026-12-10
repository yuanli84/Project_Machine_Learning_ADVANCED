import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useHubEvent, useLink, useOnConnected } from "./hub";
import type { Link } from "./hub";
import type { Capabilities, Cue, EngineState, Video } from "../types";

const byNewest = (a: Video, b: Video) => b.id - a.id;

/** Trạng thái engine dịch video (đang nạp model, sẵn sàng, lỗi) và kết nối tới backend. */
export function useVideoEngineState(): { link: Link; state: EngineState } {
  const link = useLink();
  const [state, setState] = useState<EngineState>({ state: "starting", message: "Đang kết nối backend...", ready: false });
  useHubEvent<EngineState>("videoState", setState);
  useOnConnected(() => { void api.videoHealth().then(setState).catch(() => {}); });
  return { link, state };
}

/** Danh sách video và khả năng của engine, cập nhật theo thời gian thực. */
export function useVideos() {
  const [videos, setVideos] = useState<Video[]>([]);
  const [caps, setCaps] = useState<Capabilities>({});
  const [loaded, setLoaded] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setVideos((await api.videos()).sort(byNewest));
      setCaps(await api.capabilities());
      setLoaded(true);
    } catch { /* backend chưa chạy: thử lại khi kết nối */ }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);
  useOnConnected(() => void refresh());
  useHubEvent<Video>("video", (v) => setVideos((l) => [v, ...l.filter((x) => x.id !== v.id)].sort(byNewest)));
  useHubEvent<number>("videoDeleted", (id) => setVideos((l) => l.filter((x) => x.id !== id)));
  useHubEvent<EngineState>("videoState", () => { void api.capabilities().then(setCaps).catch(() => {}); });

  return { videos, caps, loaded };
}

/** Một video: chi tiết và danh sách câu, câu mới đến theo thời gian thực. */
export function useVideoDetail(id: number) {
  const [video, setVideo] = useState<Video | null>(null);
  const [cues, setCues] = useState<Cue[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(() => api.video(id)
    .then((d) => { setVideo(d.video); setCues(d.cues); setError(""); })
    .catch((e: Error) => setError(e.message)), [id]);

  useEffect(() => { void load(); }, [load]);
  useOnConnected(() => void load());
  useHubEvent<Video>("video", (v) => { if (v.id === id) setVideo(v); });
  useHubEvent<{ videoId: number; cue: Cue }>("cue", (m) => {
    if (m.videoId !== id) return;
    setCues((l) => {
      const i = l.findIndex((c) => c.idx === m.cue.idx);
      if (i < 0) return [...l, m.cue].sort((a, b) => a.idx - b.idx);
      const n = l.slice(); n[i] = m.cue; return n;
    });
  });
  useHubEvent<number>("videoDeleted", (d) => { if (d === id) setError("Video đã bị xoá"); });

  return { video, cues, error };
}
