import { useEffect, useRef, useState } from "react";
import { HubConnection, HubConnectionBuilder, LogLevel } from "@microsoft/signalr";
import { BASE } from "../api";

/** Một kết nối SignalR dùng chung cho cả app, tự kết nối lại khi backend khởi động lại. */
export type Link = "connecting" | "connected" | "reconnecting" | "offline";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
let conn: HubConnection | null = null;
let link: Link = "connecting";
const linkSubs = new Set<(l: Link) => void>();
const connectedSubs = new Set<() => void>();

function setLink(l: Link) {
  link = l;
  linkSubs.forEach((f) => f(l));
  if (l === "connected") connectedSubs.forEach((f) => f());
}

async function startLoop(c: HubConnection) {
  for (;;) {
    try { await c.start(); setLink("connected"); return; }
    catch { setLink("offline"); await sleep(2000); }
  }
}

function hub(): HubConnection {
  if (!conn) {
    const c = new HubConnectionBuilder().withUrl(BASE + "/hub")
      .withAutomaticReconnect([0, 1000, 2000, 5000, 10000]).configureLogging(LogLevel.Warning).build();
    c.onreconnecting(() => setLink("reconnecting"));
    c.onreconnected(() => setLink("connected"));
    c.onclose(() => { setLink("offline"); void startLoop(c); });   // hết lượt tự nối lại thì vẫn thử tiếp
    conn = c;
    void startLoop(c);
  }
  return conn;
}

/** Nghe một sự kiện server gửi (handler luôn là bản mới nhất, không cần useCallback). */
export function useHubEvent<T>(name: string, handler: (arg: T) => void) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    const c = hub();
    const h = (arg: T) => ref.current(arg);
    c.on(name, h);
    return () => c.off(name, h);
  }, [name]);
}

/** Gọi mỗi khi kết nối (lần đầu và sau khi nối lại), để tải lại dữ liệu có thể đã lỡ. */
export function useOnConnected(cb: () => void) {
  const ref = useRef(cb);
  ref.current = cb;
  useEffect(() => {
    hub();
    const f = () => ref.current();
    connectedSubs.add(f);
    if (link === "connected") f();
    return () => { connectedSubs.delete(f); };
  }, []);
}

export function useLink(): Link {
  const [l, setL] = useState(link);
  useEffect(() => {
    hub();
    linkSubs.add(setL);
    setL(link);
    return () => { linkSubs.delete(setL); };
  }, []);
  return l;
}
