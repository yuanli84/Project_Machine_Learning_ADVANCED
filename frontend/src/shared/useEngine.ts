import { useEffect, useRef, useState } from "react";
import { HubConnectionBuilder, LogLevel } from "@microsoft/signalr";
import { api, BASE } from "../api";
import { DEFAULT_SETTINGS } from "../types";
import type { Caption, EngineEvent, EngineState, Metrics, Settings } from "../types";

export type Link = "connecting" | "connected" | "reconnecting" | "offline";

export interface FinalLine { utt: number; vi: string; en: string }

export interface EngineView {
  link: Link;
  state: EngineState;
  /** Câu đang hiển thị (tạm hoặc đã chốt). */
  caption: Caption | null;
  /** Tiếng Anh đang nghe được của câu hiện tại. */
  liveSrc: string;
  /** Các câu đã chốt, mới nhất ở đầu. */
  finals: FinalLine[];
  metrics: Metrics;
  settings: Settings;
  /** Mức âm thanh engine đang nghe được, 0 đến 1 (theo dB, từ -60 đến 0). */
  level: number;
  /** Lần cuối nghe thấy tiếng, tính bằng ms từ epoch; 0 nếu chưa. */
  heardAt: number;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Kết nối SignalR tới backend và gom sự kiện của engine thành trạng thái cho giao diện. */
export function useEngine(): EngineView {
  const [link, setLink] = useState<Link>("connecting");
  const [state, setState] = useState<EngineState>({ state: "starting", message: "Đang kết nối backend...", ready: false });
  const [caption, setCaption] = useState<Caption | null>(null);
  const [liveSrc, setLiveSrc] = useState("");
  const [finals, setFinals] = useState<FinalLine[]>([]);
  const [metrics, setMetrics] = useState<Metrics>({});
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  const [level, setLevel] = useState(0);
  const [heardAt, setHeardAt] = useState(0);
  const finalUtt = useRef(-1);   // câu đã chốt: bỏ bản tạm đến muộn của câu đó

  useEffect(() => {
    let cancelled = false;
    const hub = new HubConnectionBuilder()
      .withUrl(BASE + "/hub")
      .withAutomaticReconnect([0, 1000, 2000, 5000, 10000])
      .configureLogging(LogLevel.Warning)
      .build();

    hub.on("state", (s: EngineState) => setState(s));
    hub.on("settings", (s: Settings) => setSettings(s));
    hub.on("event", (e: EngineEvent) => {
      switch (e.type) {
        case "src":
          if (e.utt > finalUtt.current) setLiveSrc(e.text);
          break;
        case "draft":
          if (e.utt <= finalUtt.current) break;
          setCaption({ utt: e.utt, stable: e.stable, tail: e.tail, final: false, src: e.src });
          break;
        case "final": {
          // Mỗi câu có thể có hai bản chốt: bản tạm (provisional, Zipformer, ra ngay khi tách câu) rồi bản Whisper
          // (ra sau ~1–2 s). Khi bản Whisper tới, người nói có thể đã sang câu sau: chỉ thay dòng của đúng câu đó,
          // không kéo phụ đề đang hiện lùi về câu cũ.
          const isNewer = e.utt > finalUtt.current;
          finalUtt.current = Math.max(finalUtt.current, e.utt);
          if (!e.text) {                       // câu rỗng (tiếng ồn bị loại): bỏ khỏi danh sách nếu đã có bản tạm
            setFinals((f) => f.filter((l) => l.utt !== e.utt));
            break;
          }
          setCaption((c) => (!c || c.utt <= e.utt ? { utt: e.utt, stable: e.text, tail: "", final: true, src: e.src } : c));
          if (isNewer) setLiveSrc("");
          setFinals((f) => {
            const line = { utt: e.utt, vi: e.text, en: e.src };
            const i = f.findIndex((l) => l.utt === e.utt);
            if (i >= 0) return f.map((l, k) => (k === i ? line : l));
            return [line, ...f].sort((a, b) => b.utt - a.utt).slice(0, 100);
          });
          break;
        }
        case "metrics":
          setMetrics(e.stages);
          break;
        case "level": {
          const db = 20 * Math.log10(Math.max(e.rms, 1e-6));
          const v = Math.min(1, Math.max(0, (db + 60) / 60));
          setLevel(v);
          if (v > 0.08) setHeardAt(Date.now());
          break;
        }
      }
    });
    hub.onreconnecting(() => setLink("reconnecting"));
    hub.onreconnected(() => { setLink("connected"); api.settings().then(setSettings).catch(() => {}); });
    hub.onclose(() => setLink("offline"));

    // Hoãn một nhịp: React StrictMode (khi dev) gắn rồi gỡ ngay, nếu start ngay thì kết nối bị huỷ giữa chừng và báo lỗi.
    const kickoff = setTimeout(() => void (async () => {
      while (!cancelled) {
        try {
          await hub.start();
          if (cancelled) return;
          setLink("connected");
          api.settings().then(setSettings).catch(() => {});
          return;
        } catch {
          setLink("offline");
          await sleep(2000);
        }
      }
    })(), 0);

    return () => { cancelled = true; clearTimeout(kickoff); void hub.stop(); };
  }, []);

  // Bắt đầu phiên mới thì xoá phụ đề cũ.
  useEffect(() => {
    if (state.state === "running") { finalUtt.current = -1; setCaption(null); setLiveSrc(""); setHeardAt(0); }
    else setLevel(0);
  }, [state.state]);

  return { link, state, caption, liveSrc, finals, metrics, settings, level, heardAt };
}
