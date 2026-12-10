export type DurationPreset = "15" | "30" | "45" | "60" | "90" | "custom";

export type CaptionStyle = "hormozi" | "mrbeast" | "neon" | "minimal" | "none";

export type FramingMode = "auto_9_16" | "blur_cinema" | "split_screen";

export type PacingSpeed = 1.0 | 1.05 | 1.1;

export type TargetPlatform = "tiktok" | "reels" | "shorts";

export type MusicPreset =
  | "auto_ai"
  | "phonk_drive"
  | "suspense_story"
  | "luxury_trap"
  | "hype_electro"
  | "lofi_podcast"
  | "none";

export type AppTab = "create" | "clips" | "trends" | "settings";

export interface ClipGenerationConfig {
  youtubeUrl: string;
  durationPreset: DurationPreset;
  minDuration: number;
  maxDuration: number;
  clipCount: number;
  captionStyle: CaptionStyle;
  framingMode: FramingMode;
  pacingSpeed: PacingSpeed;
  addHookBanner: boolean;
  autoZoom: boolean;
  enhanceAudio: boolean;
  targetPlatform: TargetPlatform;
  musicPreset: MusicPreset;
  musicVolume: number; // 0.05 to 0.55
  musicAutoDuck: boolean;
  addSfxHook: boolean;
}

export interface ScoreBreakdown {
  hook: number;
  retention: number;
  emotion: number;
  pacing: number;
}

export interface ClipItem {
  id: string;
  title: string;
  hookText: string;
  viralScore: number;
  scoreBreakdown: ScoreBreakdown;
  startTime: number;
  endTime: number;
  duration: number;
  videoUrl: string | null;
  thumbnailUrl: string;
  sourceTitle: string;
  sourceUrl: string;
  captionText: string;
  hashtags: string[];
  reason: string;
  transcriptExcerpt: string;
  captionStyle: CaptionStyle;
  framingMode: FramingMode;
  musicPreset?: MusicPreset;
  createdAt: string;
  isDemo?: boolean;
}

export interface JobStatus {
  jobId: string;
  status:
    | "queued"
    | "downloading"
    | "transcribing"
    | "analyzing"
    | "rendering"
    | "completed"
    | "failed";
  progress: number;
  stepLabel: string;
  sourceTitle?: string;
  sourceThumbnail?: string;
  sourceChannel?: string;
  clips: ClipItem[];
  error?: string;
}

export interface ViralSuggestion {
  id: string;
  title: string;
  channel: string;
  youtubeUrl: string;
  thumbnail: string;
  durationLabel: string;
  viewsLabel: string;
  niche: string;
  viralPotential: number;
  recommendedDuration: DurationPreset;
  whyItWorks: string;
  suggestedHooks: string[];
}

export interface BackendHealth {
  status: "ok" | "offline";
  ffmpeg: boolean;
  ytDlp: boolean;
  aiProvider: string;
  musicEngine?: boolean;
  version?: string;
}
