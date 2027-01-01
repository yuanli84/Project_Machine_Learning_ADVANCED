export type EngineStateName = "starting" | "idle" | "running" | "error" | "stopped";

export interface EngineState {
  state: EngineStateName;
  message: string;
  ready: boolean;
}

/** Sự kiện engine Python gửi qua backend (xem pipeline_a/engine_server.py). */
export type EngineEvent =
  | { type: "src"; utt: number; text: string }
  | { type: "draft"; utt: number; stable: string; tail: string; src: string }
  | { type: "final"; utt: number; text: string; src: string; asr?: string; provisional?: boolean; reason?: string }
  | { type: "metrics"; stages: Record<string, StageStat> }
  | { type: "level"; rms: number };

export interface StageStat { n: number; p50: number; p95: number; max: number }
export type Metrics = Record<string, StageStat>;

/** Một câu phụ đề: đang tạm (draft) hoặc đã chốt (final). */
export interface Caption {
  utt: number;
  stable: string;
  tail: string;
  final: boolean;
  src: string;
}

export type WhisperModel = "off" | "tiny.en" | "base.en" | "small.en";

export interface Settings {
  k: number;
  step: number;
  holdLast: number;
  agree: number;
  whisper: WhisperModel;
  whisperBeam: 1 | 3 | 4;
  asr: "ted" | "small";
  fontSize: number;
  opacity: number;
  showSource: boolean;
  saveHistory: boolean;
}

export const DEFAULT_SETTINGS: Settings = {
  k: 4, step: 2, holdLast: 1, agree: 2, whisper: "small.en", whisperBeam: 3, asr: "ted", fontSize: 28, opacity: 0.85, showSource: false, saveHistory: false,
};

export interface GlossaryEntry { id: number; from: string; to: string; enabled: boolean; topic: string }
export interface GlossaryInput { from: string; to: string; enabled?: boolean; topic?: string }

/** Glossary theo chủ đề: "chung" luôn bật; chủ đề bật khi người dùng chọn hoặc khi khung chat ngữ cảnh nhận ra. */
export interface TopicItem { id: string; name: string; parent: string; parentName: string; count: number; active: boolean }
export interface TopicsView { general: number; active: string[]; topics: TopicItem[] }
export interface ContextReply {
  picked: string[];
  result: { topics: string[]; method: "keyword" | "embedding" | "none"; why: Record<string, unknown>; names?: Record<string, string> };
  view: TopicsView;
}
export interface HistoryItem { id: number; utt: number; source: string; vietnamese: string; at: string }
export interface StartRequest { source: "loopback" | "wav"; path?: string; realtime?: boolean }

export interface OverlayState { visible: boolean; locked: boolean }

// ---- Pipeline C: dịch video tải lên ----
export type VideoStatus = "uploaded" | "queued" | "processing" | "done" | "error" | "cancelled";
export interface Video {
  id: number; name: string; status: VideoStatus; progress: number; duration: number | null;
  message: string; whisper: string; mt: string; createdAt: string; cues: number;
}
export interface Cue { idx: number; start: number; end: number; en: string; vi: string }
export interface VideoDetail { video: Video; cues: Cue[] }
export interface Capabilities { whisper?: string[]; defaultWhisper?: string; mt?: string[] }
export interface ProcessRequest { whisper?: string; mt?: string }

// ---- Pipeline B: dịch chữ trong ảnh, màn hình, camera ----
export interface ImageBlock { box: [number, number, number, number]; en: string; vi: string; score: number; lines: string[] }
export interface ImageResult { w: number; h: number; blocks: ImageBlock[]; ms: Record<string, number> }
export interface ScreenEvent extends ImageResult { seq: number }
export interface Monitor { index: number; left: number; top: number; width: number; height: number }
export interface ImageCaps { monitors?: Monitor[]; regions?: Record<string, number[]> }
export type ImageRegion = "full" | "subtitle";
export interface ScreenStartRequest { monitor: number; region: ImageRegion | number[]; fps: number }
