import type {
  Capabilities, EngineState, GlossaryEntry, GlossaryInput, HistoryItem, ProcessRequest, Settings, StartRequest, Video, VideoDetail,
} from "./types";

export const BASE: string = import.meta.env.VITE_BACKEND_URL ?? "http://127.0.0.1:5050";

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
  start: (r: StartRequest) => req<void>("POST", "/api/session/start", r),
  stop: () => req<void>("POST", "/api/session/stop"),
  settings: () => req<Settings>("GET", "/api/settings"),
  saveSettings: (s: Settings) => req<Settings>("PUT", "/api/settings", s),
  history: () => req<HistoryItem[]>("GET", "/api/history?limit=200"),
  clearHistory: () => req<{ deleted: number }>("DELETE", "/api/history"),
  // Thuật ngữ: dùng chung
  glossary: () => req<GlossaryEntry[]>("GET", "/api/glossary"),
  addGlossary: (i: GlossaryInput) => req<GlossaryEntry>("POST", "/api/glossary", i),
  updateGlossary: (id: number, i: GlossaryInput) => req<void>("PUT", `/api/glossary/${id}`, i),
  deleteGlossary: (id: number) => req<void>("DELETE", `/api/glossary/${id}`),
  importGlossary: (items: GlossaryInput[]) =>
    req<{ added: number; skipped: number }>("POST", "/api/glossary/import", items),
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
