export type DurationPreset = "15" | "30" | "45" | "60" | "90" | "custom";

export type CaptionStyle =
  | "hormozi"
  | "luxury_white"
  | "mrbeast"
  | "neon"
  | "minimal"
  | "none";

export type ClipVisualLook =
  | "auto"
  | "dark_mindset"
  | "noir_bw"
  | "podcast_card"
  | "natural";

export type ReportageVisualStyle =
  | "viral_white_card"
  | "dark_matte_serie"
  | "docu_immersif";

export type SportVisualStyle =
  | "square_cinema"
  | "dark_arena"
  | "vintage_film"
  | "clean_9_16"
  | "broadcast_live";

export type FramingMode = "auto_9_16" | "blur_cinema" | "split_screen";

export type PacingSpeed = 1.0 | 1.05 | 1.1;

export type TargetPlatform = "tiktok" | "reels" | "shorts";

export type TitleOverlayMode = "hook_3s" | "full_video" | "none";

export type MusicPreset =
  | "auto_ai"
  | "phonk_drive"
  | "suspense_story"
  | "luxury_trap"
  | "hype_electro"
  | "lofi_podcast"
  | "none";

export type AppTab = "create" | "clips" | "schedule" | "trends" | "settings";

export type ScheduleStatus = "scheduled" | "publishing" | "published" | "failed";

export type TikTokPostMode = "inbox_draft" | "direct_post";

export type MontageMode =
  | "best_moments"
  | "reportage_series"
  | "sport_highlights"
  | "edit_core"
  | "satisfying_ball"
  | "meme_pov"
  | "story_voiceover"
  | "music_breakdown"
  | "motion_2d";

export type SportCategory = "boxing" | "football" | "mma" | "basketball" | "all";
export type HighlightSelectionMode =
  | "action_peaks"
  | "continuous_sequence"
  | "moment_focus"
  | "manual_start";

export interface YesterdayHighlightItem {
  id: string;
  title: string;
  url: string;
  channel: string;
  durationSec: number;
  durationLabel: string;
  views: number;
  thumbnail: string;
  sport: SportCategory;
  badge: string;
  suggestedMatchTitle: string;
}

export interface SportHighlightsConfig {
  youtubeUrl: string;
  sport: SportCategory;
  partCount: number;
  partDuration: number;
  selectionMode: HighlightSelectionMode;
  focusMoment: string;
  startTimeInput: string;
  matchTitle: string;
  visualStyle: SportVisualStyle;
  captionStyle: CaptionStyle;
  framingMode: FramingMode;
  pacingSpeed: PacingSpeed;
  titleOverlayMode: TitleOverlayMode;
  showPartBadge: boolean;
  showNextPartCta: boolean;
  watermarkText: string;
  enhanceAudio: boolean;
  faceTracking: boolean;
  activeSpeaker: boolean;
  removeSilences: boolean;
  useWhisper: boolean;
  subtitleEmojis: boolean;
  progressBar: boolean;
  followCta: boolean;
  musicPreset: MusicPreset;
  musicVolume: number;
  musicAutoDuck: boolean;
  retentionBg: RetentionBgPreset;
  retentionBgUrl: string;
  autoSchedule: boolean;
}

export type MemeEffectStyle =
  | "greenscreen_pov"
  | "letterbox_pov"
  | "drop_rage"
  | "split_reaction"
  | "flash_shake"
  | "classic";

export type MemeTextPosition = "center" | "top" | "bottom";
export type MemeTextStyle = "tiktok_classic" | "white_box" | "red_pill" | "impact";

export interface MemeIdea {
  category: string;
  caption: string;
  hook: string;
  style: MemeEffectStyle;
}

export interface MemePovConfig {
  captionText: string;
  autoFindMedia: boolean;
  autoMediaKind: "image" | "video";
  media1Id: string;
  media1Name: string;
  media1Kind: "image" | "video" | "";
  media1PreviewUrl: string;
  media2Id: string;
  media2Name: string;
  media2Kind: "image" | "video" | "";
  media2PreviewUrl: string;
  youtubeUrl1: string;
  youtubeStart1: number;
  youtubeUrl2: string;
  youtubeStart2: number;
  effectStyle: MemeEffectStyle;
  textPosition: MemeTextPosition;
  textStyle: MemeTextStyle;
  targetDuration: number;
  dropRatio: number;
  redRageFilter: boolean;
  bassBoostDrop: boolean;
  musicPreset: MusicPreset;
  musicYoutubeUrl: string;
  audioStartSec: number;
  musicVolume: number;
  watermarkText: string;
}

export type ReportageArcMode = "auto_ai" | "topic_focus" | "manual_start";

export interface ReportageSeriesConfig {
  youtubeUrl: string;
  partCount: number;
  partDuration: number;
  arcMode: ReportageArcMode;
  focusTopic: string;
  startTimeInput: string;
  seriesTitle: string;
  visualStyle: ReportageVisualStyle;
  captionStyle: CaptionStyle;
  framingMode: FramingMode;
  pacingSpeed: PacingSpeed;
  titleOverlayMode: TitleOverlayMode;
  showPartBadge: boolean;
  showNextPartCta: boolean;
  watermarkText: string;
  enhanceAudio: boolean;
  faceTracking: boolean;
  activeSpeaker: boolean;
  removeSilences: boolean;
  useWhisper: boolean;
  subtitleEmojis: boolean;
  autoBroll: boolean;
  seamlessLoop: boolean;
  progressBar: boolean;
  followCta: boolean;
  musicPreset: MusicPreset;
  musicVolume: number;
  musicAutoDuck: boolean;
  retentionBg: RetentionBgPreset;
  retentionBgUrl: string;
  autoSchedule: boolean;
}

export type SatisfyingPalette =
  | "lecomparo"
  | "cyber_pnl"
  | "gold_ember"
  | "neon_emerald"
  | "rainbow_prism"
  | "obsidian_violet"
  | "ice_crimson";

export type SatisfyingSpiralStyle =
  | "stem_unlocker"
  | "rainbow_evolve"
  | "zigzag_vortex"
  | "double_helix"
  | "pulse_rings"
  | "neon_hexagon"
  | "twin_balls"
  | "gravity_grow";

export interface SatisfyingConfig {
  ringCount: number;
  targetDuration: number;
  palette: SatisfyingPalette;
  spiralStyle: SatisfyingSpiralStyle;
  revealSymbol: string;
  revealText: string;
  hookText: string;
  musicStyle: CoreMusicStyle;
  musicYoutubeUrl: string;
  audioStartSec: number; // -1 = auto refrain/drop
  audioGateEffect: boolean;
  bounceSfx: boolean;
  watermarkText: string;
}

export type CoreVibe =
  | "nostalgie_core"
  | "hard_edit"
  | "funny_core"
  | "dark_street";

export type CoreColorGrade =
  | "auto"
  | "nostalgie_35mm"
  | "dark_cinema"
  | "hdr_gloss"
  | "bw_impact"
  | "vhs_retro"
  | "clean_vibrant";

export type CoreAudioMix = "core_blend" | "edit_drop" | "music_only";

export type CoreMusicStyle =
  | "slowed_reverb"
  | "phonk_drive"
  | "luxury_trap"
  | "suspense_story"
  | "lofi_podcast"
  | "custom_core"
  | "youtube_sound"
  | "none";

export interface EditCoreConfig {
  youtubeUrls: string[];
  vibe: CoreVibe;
  coreTitle: string;
  targetDuration: number;
  clipCount: number;
  colorGrade: CoreColorGrade;
  musicStyle: CoreMusicStyle;
  musicYoutubeUrl: string;
  audioMix: CoreAudioMix;
  musicVolume: number;
  captionStyle: CaptionStyle;
  faceTracking: boolean;
  beatFlash: boolean;
  velocityEffects: boolean;
  cinemaBars: boolean;
  showTitle: boolean;
  transitionSfx: boolean;
  watermarkText: string;
}

export interface CoreAudioStatus {
  hasCustomAudio: boolean;
  filename: string | null;
  sizeMb: number;
}

export type VoiceKey = "henri" | "remy" | "denise" | "vivienne";

export type StoryAnimationStyle =
  | "cartoon_2d"
  | "pixel_retro"
  | "thriller_pov"
  | "ai_cinematic"
  | "animated_character"
  | "comic_dark"
  | "youtube_broll";

export type MoraleVisualStyle =
  | "morale_cachee"
  | "paper_mono"
  | "neon_grid";

export type BreakdownAngle =
  | "all_secrets"
  | "hidden_symbols"
  | "cinema_refs"
  | "story_theory";

export type BreakdownAudioMode = "original_clip_audio" | "royalty_free_bed";

export type BreakdownVisualTheme =
  | "auto"
  | "midnight_navy"
  | "luxury_espresso"
  | "crimson_noir"
  | "sunburst_gold"
  | "cosmic_cyan"
  | "emerald_noir";

export interface StoryIdea {
  id: string;
  category: string;
  title: string;
  hook: string;
  durationRec: number;
  musicRec: MusicPreset;
  why: string;
}

export interface StoryGenerationConfig {
  sourceMode: "suggested" | "custom" | "url";
  topic: string;
  urlAngle?: string;
  youtubeUrl: string;
  targetDuration: number;
  voiceKey: VoiceKey;
  animationStyle: StoryAnimationStyle;
  captionStyle: CaptionStyle;
  musicPreset: MusicPreset;
  musicVolume: number;
  musicAutoDuck: boolean;
  addSfxHook: boolean;
  pacingSpeed: PacingSpeed;
  titleOverlayMode: TitleOverlayMode;
  watermarkText: string;
}

export interface MusicBreakdownConfig {
  youtubeUrl: string;
  angle: BreakdownAngle;
  customFocus: string;
  targetDuration: number;
  voiceKey: VoiceKey;
  audioMode: BreakdownAudioMode;
  visualTheme: BreakdownVisualTheme;
  includeSubscribeCta: boolean;
  musicPreset: MusicPreset;
  musicVolume: number;
  captionStyle: CaptionStyle;
  pacingSpeed: PacingSpeed;
  titleOverlayMode: TitleOverlayMode;
  watermarkText: string;
}

export interface MoraleIdea {
  id: string;
  category: string;
  title: string;
  hook: string;
  durationRec: number;
  why: string;
}

export interface MoraleGenerationConfig {
  sourceMode: "suggested" | "custom" | "url";
  topic: string;
  youtubeUrl: string;
  targetDuration: number;
  voiceKey: VoiceKey;
  visualStyle: MoraleVisualStyle;
  musicPreset: MusicPreset;
  musicVolume: number;
  musicAutoDuck: boolean;
  pacingSpeed: PacingSpeed;
  watermarkText: string;
}

export type RetentionBgPreset =
  | "none"
  | "gta_drive"
  | "minecraft_parkour"
  | "drift_night"
  | "custom_file"
  | "custom_url";

export interface SubtitleLine {
  start: number;
  end: number;
  text: string;
}

export interface AbHookOption {
  angle: string;
  hookText: string;
  score: number;
  why: string;
}

export interface CustomMusicSlot {
  preset: MusicPreset;
  hasCustom: boolean;
  filename: string | null;
  sizeMb: number;
}

export interface SeriesJobConfig {
  mode: "story_voiceover" | "motion_2d";
  theme: string;
  episodeCount: number;
  targetDuration: number;
  voiceKey: VoiceKey;
  animationStyle: StoryAnimationStyle;
  musicPreset: MusicPreset;
  musicVolume: number;
  watermarkText: string;
  autoSchedule: boolean;
}

export interface ClipGenerationConfig {
  youtubeUrl: string;
  durationPreset: DurationPreset;
  minDuration: number;
  maxDuration: number;
  clipCount: number;
  captionStyle: CaptionStyle;
  visualLook: ClipVisualLook;
  framingMode: FramingMode;
  pacingSpeed: PacingSpeed;
  addHookBanner: boolean;
  titleOverlayMode: TitleOverlayMode;
  watermarkText: string;
  autoZoom: boolean;
  enhanceAudio: boolean;
  targetPlatform: TargetPlatform;
  musicPreset: MusicPreset;
  musicVolume: number;
  musicAutoDuck: boolean;
  addSfxHook: boolean;
  faceTracking: boolean;
  activeSpeaker: boolean;
  removeSilences: boolean;
  useWhisper: boolean;
  subtitleEmojis: boolean;
  autoBroll: boolean;
  seamlessLoop: boolean;
  progressBar: boolean;
  followCta: boolean;
  retentionBg: RetentionBgPreset;
  retentionBgUrl: string;
}

export interface StorageStats {
  diskFreeGb: number;
  diskTotalGb: number;
  cacheMb: number;
  workMb: number;
  clipsMb: number;
  clipFilesCount: number;
  totalAppMb: number;
}

export interface EditClipPayload {
  title: string;
  hookText: string;
  titleOverlayMode: TitleOverlayMode;
  watermarkText: string;
  captionText: string;
  hashtags: string[];
  captionStyle: CaptionStyle;
  framingMode: FramingMode;
  musicPreset: MusicPreset;
  musicVolume: number;
  musicAutoDuck: boolean;
  pacingSpeed: PacingSpeed;
  startTime: number;
  endTime: number;
  rerenderVideo: boolean;
  retentionBg?: RetentionBgPreset;
  retentionBgUrl?: string;
  customSubtitles?: SubtitleLine[];
}

export interface ScoreBreakdown {
  hook: number;
  retention: number;
  emotion: number;
  pacing: number;
}

export type CoverStyle =
  | "cinema"
  | "impact"
  | "clean"
  | "reportage"
  | "mindset"
  | "foot_neon"
  | "balle_neon";

export interface CoverFrameCandidate {
  index: number;
  pct: number;
  timeSec: number;
  score: number;
  isBest: boolean;
  url: string;
}

export type FactoryMode =
  | "best_moments"
  | "reportage_series"
  | "edit_core"
  | "satisfying_ball";

export interface FactoryEnqueueItem {
  mode: FactoryMode;
  youtubeUrl: string;
  label?: string;
  clipCount: number;
  targetDuration: number;
  coverStyle: CoverStyle;
  watermarkText: string;
  captionStyle: CaptionStyle;
  subtitleEmojis: boolean;
  activeSpeaker: boolean;
  autoBroll: boolean;
  seamlessLoop: boolean;
  progressBar?: boolean;
  followCta?: boolean;
  autoSchedule?: boolean;
  autoExportDrive: boolean;
  organizeByDay: boolean;
}

export interface FactoryQueueItem {
  id: string;
  mode: FactoryMode;
  youtubeUrl: string;
  label: string;
  clipCount: number;
  targetDuration: number;
  coverStyle: CoverStyle;
  dayLabel: string;
  status: "queued" | "running" | "completed" | "failed";
  progress: number;
  stepLabel: string;
  clipIds: string[];
  scheduledCount?: number;
  source?: string;
  driveExported: boolean;
  driveFolderName: string;
  driveFolderUrl: string;
  error: string | null;
  createdAt: string;
  finishedAt: string | null;
}

export interface FactoryQueueSnapshot {
  items: FactoryQueueItem[];
  running: boolean;
  paused?: boolean;
  activeItemId: string | null;
  autoCleanupCacheGb: number;
  minFreeGb: number;
  lastCleanup: {
    timestamp: string;
    freedMb: number;
    diskFreeGb: number;
  } | null;
  diskFreeGb: number;
  cacheMb: number;
  driveReady: boolean;
  driveFolderName: string;
  driveMode: string;
}

export interface AutopilotChannel {
  id: string;
  channelUrl: string;
  label: string;
  mode: "best_moments" | "reportage_series" | "edit_core";
  clipCount: number;
  targetDuration: number;
  coverStyle: CoverStyle;
  autoSchedule: boolean;
  autoExportDrive: boolean;
  minDurationSec: number;
  lastVideoId: string;
  lastVideoTitle: string;
  lastChecked: string | null;
  lastEnqueuedAt: string | null;
  lastError: string | null;
}

export interface AutopilotSnapshot {
  enabled: boolean;
  intervalHours: number;
  maxPerDay: number;
  enqueuedLast24h: number;
  channels: AutopilotChannel[];
  log: { ts: string; kind: string; text: string }[];
}

export interface DetectedCloudDir {
  provider: string;
  label: string;
  path: string;
}

export interface DriveExportConfig {
  folderName: string;
  driveFolderId: string;
  localSyncDir: string;
  effectiveLocalDir: string;
  detectedCloudDirs: DetectedCloudDir[];
  googleApiConnected: boolean;
  googleOauthClientConfigured: boolean;
  rcloneInstalled?: boolean;
  rcloneRemote?: string;
  activeMode: "google_api" | "rclone" | "local_sync" | "none";
  ready: boolean;
}

export interface DriveExportResult {
  status: string;
  method: "google_api" | "rclone" | "local_sync";
  folderName: string;
  folderId?: string;
  folderPath?: string;
  folderUrl?: string;
  uploadedClips: number;
  filesCount: number;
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
  coverUrl?: string;
  sourceTitle: string;
  sourceUrl: string;
  captionText: string;
  hashtags: string[];
  reason: string;
  transcriptExcerpt: string;
  captionStyle: CaptionStyle;
  framingMode: FramingMode;
  musicPreset?: MusicPreset;
  watermarkText?: string;
  titleOverlayMode?: TitleOverlayMode;
  montageMode?: MontageMode;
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

export interface ScheduledPost {
  id: string;
  clipId: string;
  clipTitle: string;
  clipThumbnail: string;
  clipVideoUrl: string;
  captionText: string;
  hashtags: string[];
  scheduledAt: string;
  peakLabel: string;
  peakScore: number;
  status: ScheduleStatus;
  publishedAt?: string | null;
  deliveryLog?: string | null;
  lastError?: string | null;
}

export interface PeakSlot {
  date: string;
  scheduledAt: string;
  timeLabel: string;
  peakLabel: string;
  peakScore: number;
  occupied: boolean;
}

export interface PublishConfig {
  timezone: string;
  postsPerDay: number;
  publicBaseUrl: string;
  ntfyTopic: string;
  webhookUrl: string;
  tiktokEnabled: boolean;
  tiktokPostMode: TikTokPostMode;
  tiktokAccessTokenSet: boolean;
}

export interface BackendHealth {
  status: "ok" | "offline";
  ffmpeg: boolean;
  ytDlp: boolean;
  aiProvider: string;
  musicEngine?: boolean;
  schedulerActive?: boolean;
  youtubeCookiesBrowser?: string;
  hasYoutubeCookiesFile?: boolean;
  version?: string;
}
