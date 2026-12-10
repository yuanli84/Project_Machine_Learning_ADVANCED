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

export type WhisperModel = "off" | "tiny.en" | "base.en" | "small.en" | "distil-small.en";

export interface Settings {
  k: number;
  step: number;
  holdLast: number;
  agree: number;
  whisper: WhisperModel;
  whisperEarly: boolean;
  fontSize: number;
  opacity: number;
  showSource: boolean;
  saveHistory: boolean;
}

export const DEFAULT_SETTINGS: Settings = {
  k: 4, step: 2, holdLast: 1, agree: 2, whisper: "small.en", whisperEarly: false, fontSize: 28, opacity: 0.85, showSource: true, saveHistory: false,
};

/** topic = "" là glossary chung (luôn áp dụng), khác rỗng là id một chủ đề. */
export interface GlossaryEntry { id: number; from: string; to: string; enabled: boolean; topic: string }
export interface GlossaryInput { from: string; to: string; enabled?: boolean; topic?: string }

// ---- Chủ đề và "Chuẩn bị phiên" ----
export interface TopicInfo { id: string; name: string; description: string; terms: number; active: boolean }
export interface BriefingTerm { from: string; to: string }
/** notes chỉ để xem lại, không ảnh hưởng bản dịch. */
export interface Briefing { terms: BriefingTerm[]; notes: string }
export interface TermCandidate { term: string; count: number; kind: "acronym" | "name" | "phrase"; suggestion: string | null; known: boolean }
export interface NoteResult { briefing: Briefing; added: BriefingTerm[]; noteSaved: boolean }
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
export interface ScreenStartRequest { monitor: number; region: ImageRegion; fps: number }
