import type { Capabilities, EngineState, GlossaryEntry, GlossaryInput, HistoryItem, ImageCaps, ImageRegion, ImageResult, ProcessRequest, ScreenStartRequest, Settings, StartRequest, Video, VideoDetail, TopicsView, ContextReply } from "./types";

// Trong Electron: URL backend do main.cjs chọn (có thể khác 5050 nếu port bị chiếm); chạy bằng trình duyệt (Vite dev): biến môi trường.
export const BASE: string = (window as unknown as { electronAPI?: { backendUrl?: string } }).electronAPI?.backendUrl
  ?? import.meta.env.VITE_BACKEND_URL ?? "http://127.0.0.1:5050";

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method,
      headers: body === undefined ? undefined : { "content-type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Không kết nối được backend. Kiểm tra backend đang chạy ở " + BASE, 0);
  }
  let data: unknown = null;
  try { data = await res.json(); } catch { /* 202/204 không có nội dung */ }
  if (!res.ok) {
    const msg = (data as { error?: string } | null)?.error ?? `Lỗi ${res.status}`;
    throw new ApiError(msg, res.status);
  }
  return data as T;
}

export const api = {
  // Pipeline A: dịch giọng nói trực tiếp
  health: () => req<EngineState>("GET", "/api/health"),
  restartEngine: (name: "a" | "b" | "c") => req<{ restarting: string }>("POST", `/api/engines/${name}/restart`),
  start: (r: StartRequest) => req<void>("POST", "/api/session/start", r),
  stop: () => req<void>("POST", "/api/session/stop"),
  settings: () => req<Settings>("GET", "/api/settings"),
  saveSettings: (s: Settings) => req<Settings>("PUT", "/api/settings", s),
  history: () => req<HistoryItem[]>("GET", "/api/history?limit=200"),
  clearHistory: () => req<{ deleted: number }>("DELETE", "/api/history"),
  // Thuật ngữ: dùng chung
  glossary: (topic?: string) => req<GlossaryEntry[]>("GET", topic ? `/api/glossary?topic=${encodeURIComponent(topic)}` : "/api/glossary"),
  topics: () => req<TopicsView>("GET", "/api/topics"),
  setActiveTopics: (topics: string[]) => req<TopicsView>("PUT", "/api/topics/active", { topics }),
  sendContext: (text: string) => req<ContextReply>("POST", "/api/context", { text }),
  addGlossary: (i: GlossaryInput) => req<GlossaryEntry>("POST", "/api/glossary", i),
  updateGlossary: (id: number, i: GlossaryInput) => req<void>("PUT", `/api/glossary/${id}`, i),
  deleteGlossary: (id: number) => req<void>("DELETE", `/api/glossary/${id}`),
  importGlossary: (items: GlossaryInput[]) =>
    req<{ added: number; skipped: number }>("POST", "/api/glossary/import", items),
  // Pipeline B: dịch chữ trong ảnh, màn hình, camera
  imageHealth: () => req<EngineState>("GET", "/api/image/health"),
  imageCapabilities: () => req<ImageCaps>("GET", "/api/image/capabilities"),
  screenStart: (r: ScreenStartRequest) => req<void>("POST", "/api/screen/start", r),
  screenStop: () => req<void>("POST", "/api/screen/stop"),
  // Pipeline C: dịch video tải lên
  videoHealth: () => req<EngineState>("GET", "/api/video/health"),
  capabilities: () => req<Capabilities>("GET", "/api/capabilities"),
  videos: () => req<Video[]>("GET", "/api/videos"),
  video: (id: number) => req<VideoDetail>("GET", `/api/videos/${id}`),
  processVideo: (id: number, r: ProcessRequest) => req<void>("POST", `/api/videos/${id}/process`, r),
  cancelVideo: (id: number) => req<void>("POST", `/api/videos/${id}/cancel`),
  deleteVideo: (id: number) => req<void>("DELETE", `/api/videos/${id}`),
};

export const videoUrl = (id: number) => `${BASE}/api/videos/${id}/file`;
export const exportUrl = (id: number, lang: "en" | "vi" | "both") => `${BASE}/api/videos/${id}/export?lang=${lang}`;

/** Tải video lên backend (gửi nguyên file, có tiến độ). Trả về hàm huỷ. */
export function uploadVideo(file: File, onProgress: (ratio: number) => void): { done: Promise<Video>; abort: () => void } {
  const xhr = new XMLHttpRequest();
  const done = new Promise<Video>((resolve, reject) => {
    xhr.open("PUT", `${BASE}/api/videos?name=${encodeURIComponent(file.name)}`);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    xhr.onload = () => {
      let data: unknown = null;
      try { data = JSON.parse(xhr.responseText); } catch { /* không có nội dung */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as Video);
      else reject(new ApiError((data as { error?: string } | null)?.error ?? `Lỗi ${xhr.status}`, xhr.status));
    };
    xhr.onerror = () => reject(new ApiError("Không kết nối được backend. Kiểm tra backend đang chạy ở " + BASE, 0));
    xhr.onabort = () => reject(new ApiError("Đã huỷ tải lên", 0));
    xhr.send(file);
  });
  return { done, abort: () => xhr.abort() };
}

/** Pipeline B: gửi nguyên ảnh (file, ảnh dán, khung camera) và nhận các đoạn chữ đã dịch. */
export async function translateImage(img: Blob, name: string, region: ImageRegion): Promise<ImageResult> {
  let res: Response;
  try {
    res = await fetch(`${BASE}/api/image/translate?name=${encodeURIComponent(name)}&region=${region}`, {
      method: "POST", headers: { "content-type": img.type || "application/octet-stream" }, body: img,
    });
  } catch {
    throw new ApiError("Không kết nối được backend. Kiểm tra backend đang chạy ở " + BASE, 0);
  }
  let data: unknown = null;
  try { data = await res.json(); } catch { /* không có nội dung */ }
  if (!res.ok) throw new ApiError((data as { error?: string } | null)?.error ?? `Lỗi ${res.status}`, res.status);
  return data as ImageResult;
}
