import {
  AbHookOption,
  AutopilotChannel,
  AutopilotSnapshot,
  BackendHealth,
  ClipGenerationConfig,
  ClipItem,
  CoreAudioStatus,
  CoverFrameCandidate,
  CoverStyle,
  CustomMusicSlot,
  DriveExportConfig,
  DriveExportResult,
  EditClipPayload,
  EditCoreConfig,
  FactoryEnqueueItem,
  FactoryQueueItem,
  FactoryQueueSnapshot,
  JobStatus,
  MemeIdea,
  MemePovConfig,
  MoraleGenerationConfig,
  MoraleIdea,
  MusicBreakdownConfig,
  MusicPreset,
  PeakSlot,
  PublishConfig,
  ReportageSeriesConfig,
  SatisfyingConfig,
  ScheduledPost,
  SeriesJobConfig,
  SportCategory,
  SportHighlightsConfig,
  StorageStats,
  StoryGenerationConfig,
  StoryIdea,
  SubtitleLine,
  ViralSuggestion,
  YesterdayHighlightItem,
} from "@/types/clip";
import { VIRAL_SUGGESTIONS } from "@/data/demoData";

const STORAGE_KEY_API_URL = "clippulse_api_url";
const STORAGE_KEY_API_TOKEN = "clippulse_api_token";
const VALID_MUSIC_PRESETS: ReadonlySet<string> = new Set([
  "auto_ai",
  "phonk_drive",
  "suspense_story",
  "luxury_trap",
  "hype_electro",
  "lofi_podcast",
  "none",
]);

function extractErrorMessage(err: unknown, fallback: string): string {
  if (!err || typeof err !== "object") return fallback;
  const detail = (err as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item
          ? String((item as { msg?: unknown }).msg || "").trim()
          : ""
      )
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join(" • ");
  }
  return fallback;
}

function mapHealthFromApi(data: Record<string, any>): BackendHealth {
  return {
    status: "ok",
    ffmpeg: Boolean(data.ffmpeg),
    ytDlp: Boolean(data.yt_dlp),
    aiProvider: data.ai_provider || "heuristic",
    musicEngine: Boolean(data.music_engine ?? true),
    schedulerActive: Boolean(data.scheduler_active ?? true),
    youtubeCookiesBrowser: data.youtube_cookies_browser || "",
    hasYoutubeCookiesFile: Boolean(data.has_youtube_cookies_file),
    version: data.version,
  };
}

export function getApiBaseUrl(): string {
  try {
    const saved = localStorage.getItem(STORAGE_KEY_API_URL);
    if (saved !== null) return saved.trim().replace(/\/+$/, "");
  } catch {}
  const envUrl = import.meta.env.VITE_API_URL as string | undefined;
  return (envUrl || "").trim().replace(/\/+$/, "");
}

export function setApiBaseUrl(url: string): void {
  try {
    localStorage.setItem(STORAGE_KEY_API_URL, url.trim().replace(/\/+$/, ""));
  } catch {}
}

export function getApiToken(): string {
  try {
    const saved = localStorage.getItem(STORAGE_KEY_API_TOKEN);
    if (saved) return saved.trim();
  } catch {}
  return ((import.meta.env.VITE_API_TOKEN as string | undefined) || "").trim();
}

export function setApiToken(token: string): void {
  try {
    const t = token.trim();
    if (t) localStorage.setItem(STORAGE_KEY_API_TOKEN, t);
    else localStorage.removeItem(STORAGE_KEY_API_TOKEN);
  } catch {}
}

/** fetch + en-tête X-API-Key (jeton optionnel, requis si le backend est protégé). */
function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const token = getApiToken();
  if (!token) return fetch(input, init);
  const headers = new Headers(init.headers);
  headers.set("X-API-Key", token);
  return fetch(input, { ...init, headers });
}

function buildApiUrl(path: string, overrideBase?: string): string {
  const base = (
    overrideBase !== undefined ? overrideBase : getApiBaseUrl()
  )
    .trim()
    .replace(/\/+$/, "");
  return base ? `${base}${path}` : path;
}

export function resolveMediaUrl(pathOrUrl: string | null): string | null {
  if (!pathOrUrl) return null;
  if (pathOrUrl.startsWith("http://") || pathOrUrl.startsWith("https://")) {
    return pathOrUrl;
  }
  const base = getApiBaseUrl();
  return base ? `${base}${pathOrUrl}` : pathOrUrl;
}

export async function checkBackendHealth(
  overrideUrl?: string
): Promise<BackendHealth> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 3500);
  try {
    const res = await apiFetch(buildApiUrl("/api/health", overrideUrl), {
      signal: controller.signal,
    });
    if (!res.ok) throw new Error("Health check failed");
    const contentType = res.headers.get("content-type") || "";
    if (!contentType.includes("application/json")) {
      throw new Error("Non-JSON response");
    }
    const data = await res.json();
    if (data.status !== "ok") throw new Error("Unexpected payload");
    return mapHealthFromApi(data);
  } catch {
    return { status: "offline", ffmpeg: false, ytDlp: false, aiProvider: "demo" };
  } finally {
    clearTimeout(timer);
  }
}

function mapClipFromApi(raw: Record<string, any>): ClipItem {
  return {
    id: raw.id,
    title: raw.title,
    hookText: raw.hook_text || raw.hookText || "",
    viralScore: raw.viral_score ?? raw.viralScore ?? 85,
    scoreBreakdown: raw.score_breakdown || raw.scoreBreakdown || {
      hook: 88,
      retention: 85,
      emotion: 84,
      pacing: 86,
    },
    startTime: raw.start_time ?? raw.startTime ?? 0,
    endTime: raw.end_time ?? raw.endTime ?? 30,
    duration: raw.duration ?? 30,
    videoUrl: resolveMediaUrl(raw.video_url || raw.videoUrl || null),
    thumbnailUrl:
      resolveMediaUrl(raw.thumbnail_url || raw.thumbnailUrl || "") || "",
    coverUrl:
      resolveMediaUrl(raw.cover_url || raw.coverUrl || null) || undefined,
    sourceTitle: raw.source_title || raw.sourceTitle || "YouTube",
    sourceUrl: raw.source_url || raw.sourceUrl || "",
    captionText: raw.caption_text || raw.captionText || "",
    hashtags: raw.hashtags || [],
    reason: raw.reason || "",
    transcriptExcerpt: raw.transcript_excerpt || raw.transcriptExcerpt || "",
    captionStyle: raw.caption_style || raw.captionStyle || "hormozi",
    framingMode: raw.framing_mode || raw.framingMode || "auto_9_16",
    musicPreset: raw.music_preset || raw.musicPreset || "auto_ai",
    watermarkText: raw.watermark_text ?? raw.watermarkText ?? "@clip.rd",
    titleOverlayMode: raw.title_overlay_mode || raw.titleOverlayMode || "hook_3s",
    montageMode: raw.montage_mode || raw.montageMode || "best_moments",
    createdAt: raw.created_at || raw.createdAt || new Date().toISOString(),
    isDemo: false,
  };
}

function mapScheduleFromApi(raw: Record<string, any>): ScheduledPost {
  return {
    id: raw.id,
    clipId: raw.clip_id,
    clipTitle: raw.clip_title,
    clipThumbnail: resolveMediaUrl(raw.clip_thumbnail || "") || "",
    clipVideoUrl: resolveMediaUrl(raw.clip_video_url || "") || "",
    captionText: raw.caption_text || "",
    hashtags: raw.hashtags || [],
    scheduledAt: raw.scheduled_at,
    peakLabel: raw.peak_label || "Pic TikTok",
    peakScore: raw.peak_score ?? 95,
    status: raw.status || "scheduled",
    publishedAt: raw.published_at || null,
    deliveryLog: raw.delivery_log || null,
    lastError: raw.last_error || null,
  };
}

function mapPublishConfigFromApi(raw: Record<string, any>): PublishConfig {
  return {
    timezone: raw.timezone || "Europe/Paris",
    postsPerDay: raw.posts_per_day ?? 1,
    publicBaseUrl: raw.public_base_url || "",
    ntfyTopic: raw.ntfy_topic || "",
    webhookUrl: raw.webhook_url || "",
    tiktokEnabled: Boolean(raw.tiktok_enabled),
    tiktokPostMode: raw.tiktok_post_mode || "inbox_draft",
    tiktokAccessTokenSet: Boolean(raw.tiktok_access_token_set),
  };
}

export async function saveAiApiKey(
  provider: "gemini" | "openai" | "huggingface",
  apiKey: string
): Promise<BackendHealth> {
  const res = await apiFetch(buildApiUrl("/api/config/ai-key"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider, api_key: apiKey.trim() }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible d'enregistrer la clé API"));
  }
  const data = await res.json();
  return mapHealthFromApi(data);
}

export async function fetchStorageStats(): Promise<StorageStats | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/storage/stats"));
    if (!res.ok) return null;
    const d = await res.json();
    return {
      diskFreeGb: Number(d.disk_free_gb ?? 0),
      diskTotalGb: Number(d.disk_total_gb ?? 0),
      cacheMb: Number(d.cache_mb ?? 0),
      workMb: Number(d.work_mb ?? 0),
      clipsMb: Number(d.clips_mb ?? 0),
      clipFilesCount: Number(d.clip_files_count ?? 0),
      totalAppMb: Number(d.total_app_mb ?? 0),
    };
  } catch {
    return null;
  }
}

export async function cleanupStorage(
  target: "cache" | "old_clips" = "cache"
): Promise<{ freedMb: number; removedClips: number; stats: StorageStats }> {
  const res = await apiFetch(buildApiUrl("/api/storage/cleanup"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Échec du nettoyage du stockage"));
  }
  const d = await res.json();
  return {
    freedMb: Number(d.freed_mb ?? 0),
    removedClips: Number(d.removed_clips ?? 0),
    stats: {
      diskFreeGb: Number(d.disk_free_gb ?? 0),
      diskTotalGb: Number(d.disk_total_gb ?? 0),
      cacheMb: Number(d.cache_mb ?? 0),
      workMb: Number(d.work_mb ?? 0),
      clipsMb: Number(d.clips_mb ?? 0),
      clipFilesCount: Number(d.clip_files_count ?? 0),
      totalAppMb: Number(d.total_app_mb ?? 0),
    },
  };
}

export async function fetchMoraleIdeas(category = "all"): Promise<MoraleIdea[]> {
  try {
    const res = await apiFetch(
      buildApiUrl(`/api/morale/ideas?category=${encodeURIComponent(category)}`)
    );
    if (!res.ok) return [];
    const data = await res.json();
    return (data.ideas || []).map((i: Record<string, any>) => ({
      id: i.id || `m-${Math.random().toString(36).slice(2, 8)}`,
      category: i.category || "psycho",
      title: i.title || "",
      hook: i.hook || "",
      durationRec: Number(i.duration_rec ?? 50),
      why: i.why || "",
    }));
  } catch {
    return [];
  }
}

export async function startMoraleJob(
  config: MoraleGenerationConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/morale"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: config.sourceMode === "url" ? "" : config.topic,
      youtube_url: config.sourceMode === "url" ? config.youtubeUrl : "",
      target_duration: config.targetDuration,
      voice_key: config.voiceKey,
      visual_style: config.visualStyle || "morale_cachee",
      music_preset: config.musicPreset,
      music_volume: config.musicVolume,
      music_auto_duck: config.musicAutoDuck,
      pacing_speed: config.pacingSpeed,
      watermark_text: config.watermarkText,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur serveur (${res.status})`));
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function startEditCoreJob(
  config: EditCoreConfig
): Promise<{ jobId: string }> {
  const cleanUrls = config.youtubeUrls.map((u) => u.trim()).filter(Boolean);
  const res = await apiFetch(buildApiUrl("/api/jobs/edit-core"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_urls: cleanUrls,
      vibe: config.vibe,
      core_title: config.coreTitle.trim(),
      target_duration: config.targetDuration,
      clip_count: config.clipCount,
      color_grade: config.colorGrade,
      music_style: config.musicStyle,
      music_youtube_url:
        config.musicStyle === "youtube_sound" ? config.musicYoutubeUrl.trim() : "",
      audio_mix: config.audioMix,
      music_volume: config.musicVolume,
      caption_style: config.captionStyle,
      face_tracking: config.faceTracking,
      beat_flash: config.beatFlash,
      velocity_effects: config.velocityEffects,
      cinema_bars: config.cinemaBars,
      show_title: config.showTitle,
      transition_sfx: config.transitionSfx,
      watermark_text: config.watermarkText,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur serveur (${res.status})`));
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function startSatisfyingJob(
  config: SatisfyingConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/satisfying"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ring_count: config.ringCount,
      target_duration: config.targetDuration,
      palette: config.palette,
      spiral_style: config.spiralStyle,
      reveal_symbol: config.revealSymbol.trim() || "?",
      reveal_text: config.revealText.trim(),
      hook_text: config.hookText.trim(),
      music_style: config.musicStyle,
      music_youtube_url:
        config.musicStyle === "youtube_sound"
          ? config.musicYoutubeUrl.trim()
          : "",
      audio_start_sec: config.audioStartSec,
      audio_gate_effect: config.audioGateEffect,
      bounce_sfx: config.bounceSfx,
      watermark_text: config.watermarkText,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur serveur (${res.status})`));
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function fetchCoreAudioStatus(): Promise<CoreAudioStatus | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/assets/core-audio"));
    if (!res.ok) return null;
    const d = await res.json();
    return {
      hasCustomAudio: Boolean(d.has_custom_audio),
      filename: d.filename || null,
      sizeMb: Number(d.size_mb ?? 0),
    };
  } catch {
    return null;
  }
}

export async function uploadCoreAudioFile(file: File): Promise<CoreAudioStatus> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await apiFetch(buildApiUrl("/api/assets/core-audio/upload"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Échec de l'import du son MP3"));
  }
  const d = await res.json();
  return {
    hasCustomAudio: Boolean(d.has_custom_audio),
    filename: d.filename || null,
    sizeMb: Number(d.size_mb ?? 0),
  };
}

export async function deleteCoreAudioFile(): Promise<CoreAudioStatus> {
  const res = await apiFetch(buildApiUrl("/api/assets/core-audio"), {
    method: "DELETE",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de supprimer le son perso"));
  }
  const d = await res.json();
  return {
    hasCustomAudio: Boolean(d.has_custom_audio),
    filename: d.filename || null,
    sizeMb: Number(d.size_mb ?? 0),
  };
}

export async function fetchStoryIdeas(category = "all"): Promise<StoryIdea[]> {
  try {
    const res = await apiFetch(
      buildApiUrl(`/api/story/ideas?category=${encodeURIComponent(category)}`)
    );
    if (!res.ok) return [];
    const data = await res.json();
    return (data.ideas || []).map((i: Record<string, any>) => {
      const rawMusic = String(i.music_rec || "");
      const safeMusic: MusicPreset = VALID_MUSIC_PRESETS.has(rawMusic)
        ? (rawMusic as MusicPreset)
        : "suspense_story";
      return {
        id: i.id || `idea-${Math.random().toString(36).slice(2, 8)}`,
        category: i.category || "mystere",
        title: i.title || "",
        hook: i.hook || "",
        durationRec: Number(i.duration_rec ?? 45),
        musicRec: safeMusic,
        why: i.why || "",
      };
    });
  } catch {
    return [];
  }
}

export async function startStoryJob(
  config: StoryGenerationConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/story"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: config.sourceMode === "url" ? (config.urlAngle || "") : config.topic,
      youtube_url: config.sourceMode === "url" ? config.youtubeUrl : "",
      target_duration: config.targetDuration,
      voice_key: config.voiceKey,
      animation_style:
        config.sourceMode !== "url" && config.animationStyle === "youtube_broll"
          ? "ai_cinematic"
          : config.animationStyle,
      caption_style: config.captionStyle,
      music_preset: config.musicPreset,
      music_volume: config.musicVolume,
      music_auto_duck: config.musicAutoDuck,
      add_sfx_hook: config.addSfxHook,
      pacing_speed: config.pacingSpeed,
      title_overlay_mode: config.titleOverlayMode,
      watermark_text: config.watermarkText,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur serveur (${res.status})`));
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function startMusicBreakdownJob(
  config: MusicBreakdownConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/music-breakdown"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_url: config.youtubeUrl,
      angle: config.angle,
      custom_focus: config.customFocus,
      target_duration: config.targetDuration,
      voice_key: config.voiceKey,
      audio_mode: config.audioMode,
      visual_theme: config.visualTheme || "auto",
      include_subscribe_cta: config.includeSubscribeCta ?? true,
      music_preset: config.musicPreset,
      music_volume: config.musicVolume,
      caption_style: config.captionStyle,
      pacing_speed: config.pacingSpeed,
      title_overlay_mode: config.titleOverlayMode,
      watermark_text: config.watermarkText,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur serveur (${res.status})`));
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function startClipJob(
  config: ClipGenerationConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_url: config.youtubeUrl,
      min_duration: config.minDuration,
      max_duration: config.maxDuration,
      clip_count: config.clipCount,
      caption_style: config.captionStyle,
      visual_look: config.visualLook || "auto",
      framing_mode: config.framingMode,
      pacing_speed: config.pacingSpeed,
      add_hook_banner: config.addHookBanner,
      title_overlay_mode: config.addHookBanner ? config.titleOverlayMode : "none",
      watermark_text: config.watermarkText,
      auto_zoom: config.autoZoom,
      enhance_audio: config.enhanceAudio,
      target_platform: config.targetPlatform,
      music_preset: config.musicPreset,
      music_volume: config.musicVolume,
      music_auto_duck: config.musicAutoDuck,
      add_sfx_hook: config.addSfxHook,
      face_tracking: config.faceTracking,
      active_speaker: config.activeSpeaker,
      remove_silences: config.removeSilences,
      use_whisper: config.useWhisper,
      subtitle_emojis: config.subtitleEmojis,
      auto_broll: config.autoBroll,
      seamless_loop: config.seamlessLoop,
      progress_bar: config.progressBar,
      follow_cta: config.followCta,
      retention_bg: config.retentionBg,
      retention_bg_url: config.retentionBgUrl,
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur serveur (${res.status})`));
  }

  const data = await res.json();
  return { jobId: data.job_id };
}

export async function editServerClip(
  clipId: string,
  payload: EditClipPayload
): Promise<ClipItem> {
  const res = await apiFetch(buildApiUrl(`/api/clips/${clipId}/edit`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: payload.title,
      hook_text: payload.hookText,
      title_overlay_mode: payload.titleOverlayMode,
      watermark_text: payload.watermarkText,
      caption_text: payload.captionText,
      hashtags: payload.hashtags,
      caption_style: payload.captionStyle,
      framing_mode: payload.framingMode,
      music_preset: payload.musicPreset,
      music_volume: payload.musicVolume,
      music_auto_duck: payload.musicAutoDuck,
      pacing_speed: payload.pacingSpeed,
      start_time: payload.startTime,
      end_time: payload.endTime,
      rerender_video: payload.rerenderVideo,
      retention_bg: payload.retentionBg || "none",
      retention_bg_url: payload.retentionBgUrl || "",
      custom_subtitles: payload.customSubtitles,
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur lors de l'édition (${res.status})`));
  }

  const data = await res.json();
  return mapClipFromApi(data.clip);
}

export async function saveYoutubeCookiesBrowser(
  browser: string
): Promise<BackendHealth> {
  const res = await apiFetch(buildApiUrl("/api/config/youtube-cookies"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ browser }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Erreur de configuration session YouTube"));
  }
  return mapHealthFromApi(await res.json());
}

export async function uploadYoutubeCookiesFile(
  file: File
): Promise<BackendHealth> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await apiFetch(buildApiUrl("/api/config/youtube-cookies-file"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Erreur d'import cookies.txt"));
  }
  return mapHealthFromApi(await res.json());
}

export async function deleteYoutubeCookiesFile(): Promise<BackendHealth> {
  const res = await apiFetch(buildApiUrl("/api/config/youtube-cookies-file"), {
    method: "DELETE",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de retirer cookies.txt"));
  }
  return mapHealthFromApi(await res.json());
}

export async function fetchClipSubtitles(clipId: string): Promise<SubtitleLine[]> {
  try {
    const res = await apiFetch(buildApiUrl(`/api/clips/${clipId}/subtitles`));
    if (!res.ok) return [];
    const data = await res.json();
    return (data.subtitles || []).map((s: Record<string, any>) => ({
      start: Number(s.start ?? 0),
      end: Number(s.end ?? 0.5),
      text: String(s.text || ""),
    }));
  } catch {
    return [];
  }
}

export async function generateClipAbHooks(
  clipId: string
): Promise<{ hooks: AbHookOption[]; firstComment: string }> {
  const res = await apiFetch(buildApiUrl(`/api/clips/${clipId}/hooks`), {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error("Impossible de générer les hooks A/B");
  }
  const data = await res.json();
  return {
    hooks: (data.hooks || []).map((h: Record<string, any>) => ({
      angle: String(h.angle || "Viral"),
      hookText: String(h.hook_text || h.hookText || ""),
      score: Number(h.score ?? 95),
      why: String(h.why || ""),
    })),
    firstComment: String(data.first_comment || ""),
  };
}

export function getClipCoverUrl(clipId: string, style?: CoverStyle): string {
  const qs = style && style !== "cinema" ? `?style=${encodeURIComponent(style)}` : "";
  return buildApiUrl(`/api/clips/${clipId}/cover${qs}`);
}

export function getClipPackUrl(clipId: string): string {
  return buildApiUrl(`/api/clips/${clipId}/pack`);
}

export function getClipQrUrl(clipId: string): string {
  return buildApiUrl(`/api/clips/${clipId}/qr`);
}

export function getClipDownloadUrl(clipId: string): string {
  return buildApiUrl(`/api/clips/${clipId}/download`);
}

export async function fetchClipCoverFrames(
  clipId: string
): Promise<CoverFrameCandidate[]> {
  const res = await apiFetch(buildApiUrl(`/api/clips/${clipId}/cover/frames`));
  if (!res.ok) return [];
  const data = await res.json();
  return Array.isArray(data.frames)
    ? data.frames.map((f: Record<string, any>) => ({
        index: Number(f.index ?? 0),
        pct: Number(f.pct ?? 0.4),
        timeSec: Number(f.time_sec ?? 0),
        score: Number(f.score ?? 0),
        isBest: Boolean(f.is_best),
        url: resolveMediaUrl(String(f.url || "")) || "",
      }))
    : [];
}

export async function regenerateClipCover(
  clipId: string,
  headline: string,
  style: CoverStyle = "cinema",
  framePct?: number | null
): Promise<{ clip: ClipItem; coverUrl: string }> {
  const res = await apiFetch(buildApiUrl(`/api/clips/${clipId}/cover/regenerate`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      headline,
      style,
      frame_pct: framePct ?? null,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de régénérer la miniature"));
  }
  const data = await res.json();
  const mapped = mapClipFromApi(data.clip);
  return {
    clip: mapped,
    coverUrl: mapped.coverUrl || resolveMediaUrl(data.cover_url || null) || getClipCoverUrl(clipId),
  };
}

export async function downloadBatchPackZip(
  clipIds: string[],
  packName = ""
): Promise<void> {
  const res = await apiFetch(buildApiUrl("/api/clips/export-pack"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clip_ids: clipIds, pack_name: packName }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de créer le dossier ZIP"));
  }
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") || "";
  const match = cd.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || `ClipPulse_Pack_${clipIds.length}_clips.zip`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10000);
}

function mapDriveConfigFromApi(data: Record<string, any>): DriveExportConfig {
  return {
    folderName: String(data.folder_name || "clip.rd54"),
    driveFolderId: String(data.drive_folder_id || ""),
    localSyncDir: String(data.local_sync_dir || ""),
    effectiveLocalDir: String(data.effective_local_dir || ""),
    detectedCloudDirs: Array.isArray(data.detected_cloud_dirs)
      ? data.detected_cloud_dirs.map((d: Record<string, any>) => ({
          provider: String(d.provider || ""),
          label: String(d.label || ""),
          path: String(d.path || ""),
        }))
      : [],
    googleApiConnected: Boolean(data.google_api_connected),
    googleOauthClientConfigured: Boolean(data.google_oauth_client_configured),
    rcloneInstalled: Boolean(data.rclone_installed),
    rcloneRemote: String(data.rclone_remote || ""),
    activeMode: (data.active_mode || "none") as DriveExportConfig["activeMode"],
    ready: Boolean(data.ready),
  };
}

export async function connectGoogleDriveQuick(): Promise<{ authUrl: string }> {
  const res = await apiFetch(buildApiUrl("/api/drive/rclone/connect"), {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      extractErrorMessage(err, "Impossible de lancer la connexion Google Drive")
    );
  }
  const data = await res.json();
  return { authUrl: String(data.auth_url || "") };
}

export async function disconnectGoogleDriveQuick(): Promise<DriveExportConfig> {
  const res = await apiFetch(buildApiUrl("/api/drive/rclone/disconnect"), {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error("Impossible de déconnecter Google Drive");
  }
  return mapDriveConfigFromApi(await res.json());
}

export async function fetchDriveConfig(): Promise<DriveExportConfig | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/config/drive"));
    if (!res.ok) return null;
    return mapDriveConfigFromApi(await res.json());
  } catch {
    return null;
  }
}

export async function saveDriveConfig(payload: {
  folderName?: string;
  driveFolderId?: string;
  localSyncDir?: string;
  googleClientId?: string;
  googleClientSecret?: string;
  googleAccessToken?: string;
  clearGoogleTokens?: boolean;
}): Promise<DriveExportConfig> {
  const res = await apiFetch(buildApiUrl("/api/config/drive"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      folder_name: payload.folderName,
      drive_folder_id: payload.driveFolderId,
      local_sync_dir: payload.localSyncDir,
      google_client_id: payload.googleClientId,
      google_client_secret: payload.googleClientSecret,
      google_access_token: payload.googleAccessToken,
      clear_google_tokens: payload.clearGoogleTokens ?? false,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible d'enregistrer la config Google Drive"));
  }
  return mapDriveConfigFromApi(await res.json());
}

export async function startDriveOAuth(): Promise<{
  authUrl: string;
  redirectUri: string;
}> {
  const res = await apiFetch(buildApiUrl("/api/drive/oauth/start"));
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de lancer la connexion Google Drive"));
  }
  const data = await res.json();
  return {
    authUrl: String(data.auth_url || ""),
    redirectUri: String(data.redirect_uri || ""),
  };
}

export async function exportClipsToDrive(
  clipIds: string[],
  folderLabel = ""
): Promise<DriveExportResult> {
  const res = await apiFetch(buildApiUrl("/api/clips/export-drive"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clip_ids: clipIds, folder_label: folderLabel }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Export Google Drive impossible"));
  }
  const data = await res.json();
  return {
    status: String(data.status || "ok"),
    method: (data.method || "local_sync") as DriveExportResult["method"],
    folderName: String(data.folder_name || ""),
    folderId: data.folder_id ? String(data.folder_id) : undefined,
    folderPath: data.folder_path ? String(data.folder_path) : undefined,
    folderUrl: data.folder_url ? String(data.folder_url) : undefined,
    uploadedClips: Number(data.uploaded_clips ?? clipIds.length),
    filesCount: Number(data.files_count ?? 0),
  };
}

export async function fetchCustomMusicSlots(): Promise<CustomMusicSlot[]> {
  try {
    const res = await apiFetch(buildApiUrl("/api/music/custom"));
    if (!res.ok) return [];
    const data = await res.json();
    return (data.tracks || []).map((t: Record<string, any>) => ({
      preset: t.preset,
      hasCustom: Boolean(t.has_custom),
      filename: t.filename || null,
      sizeMb: Number(t.size_mb ?? 0),
    }));
  } catch {
    return [];
  }
}

export async function uploadCustomMusicFile(
  preset: string,
  file: File
): Promise<CustomMusicSlot[]> {
  const fd = new FormData();
  fd.append("preset", preset);
  fd.append("file", file);
  const res = await apiFetch(buildApiUrl("/api/music/upload"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Erreur d'import audio"));
  }
  const data = await res.json();
  return (data.tracks || []).map((t: Record<string, any>) => ({
    preset: t.preset,
    hasCustom: Boolean(t.has_custom),
    filename: t.filename || null,
    sizeMb: Number(t.size_mb ?? 0),
  }));
}

export async function deleteCustomMusicFile(
  preset: string
): Promise<CustomMusicSlot[]> {
  const res = await apiFetch(buildApiUrl(`/api/music/custom/${preset}`), {
    method: "DELETE",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de retirer le son personnalisé"));
  }
  const data = await res.json();
  return (data.tracks || []).map((t: Record<string, any>) => ({
    preset: t.preset,
    hasCustom: Boolean(t.has_custom),
    filename: t.filename || null,
    sizeMb: Number(t.size_mb ?? 0),
  }));
}

export async function fetchRetentionStatus(): Promise<{
  hasCustomFile: boolean;
  customSizeMb: number;
} | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/retention/status"));
    if (!res.ok) return null;
    const d = await res.json();
    return {
      hasCustomFile: Boolean(d.has_custom_file),
      customSizeMb: Number(d.custom_size_mb ?? 0),
    };
  } catch {
    return null;
  }
}

export async function uploadRetentionVideoFile(
  file: File
): Promise<{ hasCustomFile: boolean; customSizeMb: number }> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await apiFetch(buildApiUrl("/api/retention/upload"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Erreur d'import vidéo gameplay"));
  }
  const d = await res.json();
  return {
    hasCustomFile: Boolean(d.has_custom_file),
    customSizeMb: Number(d.custom_size_mb ?? 0),
  };
}

export async function startSeriesJob(
  cfg: SeriesJobConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/series"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode: cfg.mode,
      theme: cfg.theme,
      episode_count: cfg.episodeCount,
      target_duration: cfg.targetDuration,
      voice_key: cfg.voiceKey,
      animation_style:
        cfg.animationStyle === "youtube_broll" ? "ai_cinematic" : cfg.animationStyle,
      music_preset: cfg.musicPreset,
      music_volume: cfg.musicVolume,
      watermark_text: cfg.watermarkText,
      auto_schedule: cfg.autoSchedule,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, `Erreur serveur (${res.status})`));
  }
  const d = await res.json();
  return { jobId: d.job_id };
}

export async function getJobStatus(jobId: string): Promise<JobStatus> {
  const res = await apiFetch(buildApiUrl(`/api/jobs/${jobId}`));
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(
      extractErrorMessage(err, "Impossible de récupérer l'avancement du job")
    ) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }
  const raw = await res.json();
  return {
    jobId: raw.job_id,
    status: raw.status,
    progress: raw.progress,
    stepLabel: raw.step_label,
    sourceTitle: raw.source_title,
    sourceThumbnail: raw.source_thumbnail,
    sourceChannel: raw.source_channel,
    clips: (raw.clips || []).map(mapClipFromApi),
    error: raw.error,
  };
}

export async function fetchServerClips(): Promise<ClipItem[] | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/clips"));
    if (!res.ok) return null;
    const data = await res.json();
    return (data.clips || []).map(mapClipFromApi);
  } catch {
    return null;
  }
}

export async function deleteServerClip(clipId: string): Promise<void> {
  await apiFetch(buildApiUrl(`/api/clips/${clipId}`), {
    method: "DELETE",
  }).catch(() => {});
}

// --- Auto-Publish Scheduler API ---

export async function fetchScheduleState(): Promise<{
  items: ScheduledPost[];
  upcomingPeaks: PeakSlot[];
  config: PublishConfig;
} | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/schedule"));
    if (!res.ok) return null;
    const data = await res.json();
    return {
      items: (data.items || []).map(mapScheduleFromApi),
      upcomingPeaks: (data.upcoming_peaks || []).map((p: Record<string, any>) => ({
        date: p.date,
        scheduledAt: p.scheduled_at,
        timeLabel: p.time_label,
        peakLabel: p.peak_label,
        peakScore: p.peak_score,
        occupied: Boolean(p.occupied),
      })),
      config: mapPublishConfigFromApi(data.config || {}),
    };
  } catch {
    return null;
  }
}

export async function scheduleClipOnServer(
  clipId: string,
  scheduledAt?: string
): Promise<ScheduledPost> {
  const res = await apiFetch(buildApiUrl("/api/schedule"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      clip_id: clipId,
      scheduled_at: scheduledAt || null,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de programmer ce clip"));
  }
  const data = await res.json();
  return mapScheduleFromApi(data.item);
}

export async function autoQueueClipsOnServer(
  clipIds: string[] = []
): Promise<ScheduledPost[]> {
  const res = await apiFetch(buildApiUrl("/api/schedule/auto-queue"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clip_ids: clipIds }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Erreur lors de la programmation auto"));
  }
  const data = await res.json();
  return (data.items || []).map(mapScheduleFromApi);
}

export async function updateScheduledPostOnServer(
  itemId: string,
  scheduledAt: string
): Promise<ScheduledPost> {
  const res = await apiFetch(buildApiUrl(`/api/schedule/${itemId}`), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scheduled_at: scheduledAt }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de modifier ce créneau"));
  }
  const data = await res.json();
  return mapScheduleFromApi(data.item);
}

export async function publishScheduledNowOnServer(
  itemId: string
): Promise<ScheduledPost> {
  const res = await apiFetch(buildApiUrl(`/api/schedule/${itemId}/publish-now`), {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Échec de l'envoi immédiat"));
  }
  const data = await res.json();
  return mapScheduleFromApi(data.item);
}

export async function deleteScheduledPostOnServer(itemId: string): Promise<void> {
  const res = await apiFetch(buildApiUrl(`/api/schedule/${itemId}`), {
    method: "DELETE",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de retirer ce créneau"));
  }
}

export async function updatePublishConfigOnServer(payload: {
  publicBaseUrl?: string;
  ntfyTopic?: string;
  webhookUrl?: string;
  tiktokEnabled?: boolean;
  tiktokPostMode?: "inbox_draft" | "direct_post";
  tiktokAccessToken?: string;
}): Promise<PublishConfig> {
  const res = await apiFetch(buildApiUrl("/api/publish/config"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      public_base_url: payload.publicBaseUrl,
      ntfy_topic: payload.ntfyTopic,
      webhook_url: payload.webhookUrl,
      tiktok_enabled: payload.tiktokEnabled,
      tiktok_post_mode: payload.tiktokPostMode,
      tiktok_access_token: payload.tiktokAccessToken,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de sauvegarder la configuration"));
  }
  const data = await res.json();
  return mapPublishConfigFromApi(data);
}

export async function testPublishChannelsOnServer(): Promise<{
  ok: boolean;
  message: string;
}> {
  const res = await apiFetch(buildApiUrl("/api/publish/test"), { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Échec du test des canaux"));
  }
  return res.json();
}

export function parseTimecodeToSeconds(raw: string): number {
  const txt = (raw || "").trim();
  if (!txt) return 0;
  if (txt.includes(":")) {
    const parts = txt
      .split(":")
      .map((p) => Number(p.trim()))
      .filter((n) => Number.isFinite(n) && n >= 0);
    if (parts.length === 2) return parts[0] * 60 + parts[1];
    if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
    return 0;
  }
  const num = Number(txt.replace(",", "."));
  return Number.isFinite(num) && num >= 0 ? num : 0;
}

export async function startReportageSeriesJob(
  config: ReportageSeriesConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/reportage-series"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_url: config.youtubeUrl.trim(),
      part_count: config.partCount,
      part_duration: config.partDuration,
      arc_mode: config.arcMode,
      focus_topic: config.focusTopic.trim(),
      start_time_sec:
        config.arcMode === "manual_start"
          ? parseTimecodeToSeconds(config.startTimeInput)
          : 0,
      series_title: config.seriesTitle.trim(),
      visual_style: config.visualStyle || "viral_white_card",
      caption_style: config.captionStyle,
      framing_mode: config.framingMode,
      pacing_speed: config.pacingSpeed,
      title_overlay_mode: config.titleOverlayMode,
      show_part_badge: config.showPartBadge,
      show_next_part_cta: config.showNextPartCta,
      watermark_text: config.watermarkText.trim(),
      enhance_audio: config.enhanceAudio,
      face_tracking: config.faceTracking,
      active_speaker: config.activeSpeaker,
      remove_silences: config.removeSilences,
      use_whisper: config.useWhisper,
      subtitle_emojis: config.subtitleEmojis,
      auto_broll: config.autoBroll,
      seamless_loop: config.seamlessLoop,
      progress_bar: config.progressBar,
      follow_cta: config.followCta,
      music_preset: config.musicPreset,
      music_volume: config.musicVolume,
      music_auto_duck: config.musicAutoDuck,
      retention_bg: config.retentionBg,
      retention_bg_url: config.retentionBgUrl.trim(),
      auto_schedule: config.autoSchedule,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      extractErrorMessage(
        err,
        "Impossible de lancer le découpage en Série Reportage"
      )
    );
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function fetchYesterdayHighlights(
  sport: SportCategory = "all",
  query = ""
): Promise<{ referenceDate: string; items: YesterdayHighlightItem[] }> {
  const params = new URLSearchParams({ sport });
  if (query.trim()) params.set("query", query.trim());
  const res = await apiFetch(
    buildApiUrl(`/api/highlights/yesterday?${params.toString()}`)
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      extractErrorMessage(err, `Erreur radar sport (${res.status})`)
    );
  }
  const data = await res.json();
  return {
    referenceDate: String(data.reference_date || ""),
    items: Array.isArray(data.items)
      ? data.items.map((x: Record<string, any>) => ({
          id: String(x.id || ""),
          title: String(x.title || ""),
          url: String(x.url || ""),
          channel: String(x.channel || "YouTube"),
          durationSec: Number(x.duration_sec ?? 0),
          durationLabel: String(x.duration_label || "Résumé"),
          views: Number(x.views ?? 0),
          thumbnail: String(x.thumbnail || ""),
          sport: (x.sport || "all") as SportCategory,
          badge: String(x.badge || "SPORT"),
          suggestedMatchTitle: String(x.suggested_match_title || ""),
        }))
      : [],
  };
}

export async function startSportHighlightsJob(
  config: SportHighlightsConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/sport-highlights"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_url: config.youtubeUrl.trim(),
      sport: config.sport,
      part_count: config.partCount,
      part_duration: config.partDuration,
      selection_mode: config.selectionMode,
      focus_moment: config.focusMoment.trim(),
      start_time_sec:
        config.selectionMode === "manual_start"
          ? parseTimecodeToSeconds(config.startTimeInput)
          : 0,
      match_title: config.matchTitle.trim(),
      visual_style: config.visualStyle || "square_cinema",
      caption_style: config.captionStyle,
      framing_mode: config.framingMode,
      pacing_speed: config.pacingSpeed,
      title_overlay_mode: config.titleOverlayMode,
      show_part_badge: config.showPartBadge,
      show_next_part_cta: config.showNextPartCta,
      watermark_text: config.watermarkText.trim(),
      enhance_audio: config.enhanceAudio,
      face_tracking: config.faceTracking,
      active_speaker: config.activeSpeaker,
      remove_silences: config.removeSilences,
      use_whisper: config.useWhisper,
      subtitle_emojis: config.subtitleEmojis,
      progress_bar: config.progressBar,
      follow_cta: config.followCta,
      music_preset: config.musicPreset,
      music_volume: config.musicVolume,
      music_auto_duck: config.musicAutoDuck,
      retention_bg: config.retentionBg,
      retention_bg_url: config.retentionBgUrl.trim(),
      auto_schedule: config.autoSchedule,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      extractErrorMessage(
        err,
        "Impossible de lancer la génération Highlights Sport"
      )
    );
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function fetchViralSuggestions(
  niche: string,
  query = ""
): Promise<{ suggestions: ViralSuggestion[]; isLive: boolean }> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const params = new URLSearchParams({ niche });
    if (query.trim()) params.set("query", query.trim());
    const res = await apiFetch(buildApiUrl(`/api/trends?${params.toString()}`), {
      signal: controller.signal,
    });
    if (res.ok) {
      const contentType = res.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        const data = await res.json();
        if (Array.isArray(data.suggestions) && data.suggestions.length > 0) {
          return {
            isLive: true,
            suggestions: data.suggestions.map((s: Record<string, any>) => ({
              id: s.id,
              title: s.title,
              channel: s.channel,
              youtubeUrl: s.youtube_url,
              thumbnail: s.thumbnail,
              durationLabel: s.duration_label,
              viewsLabel: s.views_label,
              niche: s.niche,
              viralPotential: s.viral_potential,
              recommendedDuration: s.recommended_duration || "30",
              whyItWorks: s.why_it_works,
              suggestedHooks: s.suggested_hooks || [],
            })),
          };
        }
      }
    }
  } catch {
    // Fall back smoothly to curated viral ideas
  } finally {
    clearTimeout(timer);
  }

  const filtered = VIRAL_SUGGESTIONS.filter((s) => {
    const matchNiche = niche === "all" || s.niche === niche;
    const matchQuery =
      !query.trim() ||
      s.title.toLowerCase().includes(query.toLowerCase()) ||
      s.whyItWorks.toLowerCase().includes(query.toLowerCase());
    return matchNiche && matchQuery;
  });

  return { suggestions: filtered, isLive: false };
}

function mapFactoryItem(raw: Record<string, any>): FactoryQueueItem {
  return {
    id: String(raw.id || ""),
    mode: (raw.mode || "best_moments") as FactoryQueueItem["mode"],
    youtubeUrl: String(raw.youtube_url || ""),
    label: String(raw.label || "Lot"),
    clipCount: Number(raw.clip_count ?? 3),
    targetDuration: Number(raw.target_duration ?? 40),
    coverStyle: (raw.cover_style || "cinema") as CoverStyle,
    dayLabel: String(raw.day_label || ""),
    status: (raw.status || "queued") as FactoryQueueItem["status"],
    progress: Number(raw.progress ?? 0),
    stepLabel: String(raw.step_label || ""),
    clipIds: Array.isArray(raw.clip_ids) ? raw.clip_ids.map(String) : [],
    scheduledCount: Number(raw.scheduled_count ?? 0),
    source: raw.source ? String(raw.source) : "manual",
    driveExported: Boolean(raw.drive_exported),
    driveFolderName: String(raw.drive_folder_name || ""),
    driveFolderUrl: String(raw.drive_folder_url || ""),
    error: raw.error ? String(raw.error) : null,
    createdAt: String(raw.created_at || ""),
    finishedAt: raw.finished_at ? String(raw.finished_at) : null,
  };
}

function mapFactorySnapshot(data: Record<string, any>): FactoryQueueSnapshot {
  const lc = data.last_cleanup;
  return {
    items: Array.isArray(data.items) ? data.items.map(mapFactoryItem) : [],
    running: Boolean(data.running),
    paused: Boolean(data.paused),
    activeItemId: data.active_item_id ? String(data.active_item_id) : null,
    autoCleanupCacheGb: Number(data.auto_cleanup_cache_gb ?? 1.5),
    minFreeGb: Number(data.min_free_gb ?? 6.0),
    lastCleanup: lc
      ? {
          timestamp: String(lc.timestamp || ""),
          freedMb: Number(lc.freed_mb ?? 0),
          diskFreeGb: Number(lc.disk_free_gb ?? 0),
        }
      : null,
    diskFreeGb: Number(data.disk_free_gb ?? 0),
    cacheMb: Number(data.cache_mb ?? 0),
    driveReady: Boolean(data.drive_ready),
    driveFolderName: String(data.drive_folder_name || "clip.rd54"),
    driveMode: String(data.drive_mode || "none"),
  };
}

export async function fetchFactoryQueue(): Promise<FactoryQueueSnapshot | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/factory/queue"));
    if (!res.ok) return null;
    return mapFactorySnapshot(await res.json());
  } catch {
    return null;
  }
}

export async function enqueueFactoryBatch(
  items: FactoryEnqueueItem[],
  autoCleanupCacheGb = 1.5
): Promise<FactoryQueueSnapshot> {
  const res = await apiFetch(buildApiUrl("/api/factory/queue"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      auto_cleanup_cache_gb: autoCleanupCacheGb,
      items: items.map((it) => ({
        mode: it.mode,
        youtube_url: it.youtubeUrl,
        label: it.label || "",
        clip_count: it.clipCount,
        target_duration: it.targetDuration,
        cover_style: it.coverStyle,
        watermark_text: it.watermarkText,
        caption_style: it.captionStyle,
        subtitle_emojis: it.subtitleEmojis,
        active_speaker: it.activeSpeaker,
        auto_broll: it.autoBroll,
        seamless_loop: it.seamlessLoop,
        progress_bar: it.progressBar ?? false,
        follow_cta: it.followCta ?? false,
        auto_schedule: it.autoSchedule ?? false,
        auto_export_drive: it.autoExportDrive,
        organize_by_day: it.organizeByDay,
      })),
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible d'ajouter à l'Usine Auto"));
  }
  const data = await res.json();
  return mapFactorySnapshot(data.queue || data);
}

export async function removeFactoryItem(
  itemId: string
): Promise<FactoryQueueSnapshot> {
  const res = await apiFetch(buildApiUrl(`/api/factory/queue/${itemId}`), {
    method: "DELETE",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de retirer cet élément"));
  }
  return mapFactorySnapshot(await res.json());
}

export async function clearFactoryQueue(): Promise<FactoryQueueSnapshot> {
  const res = await apiFetch(buildApiUrl("/api/factory/queue/clear"), {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error("Impossible de vider l'historique");
  }
  const data = await res.json();
  return mapFactorySnapshot(data.queue || data);
}

export async function setFactoryPaused(
  paused: boolean
): Promise<FactoryQueueSnapshot> {
  const res = await apiFetch(buildApiUrl("/api/factory/pause"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ paused }),
  });
  if (!res.ok) throw new Error("Impossible de modifier l'état de la file");
  return mapFactorySnapshot(await res.json());
}

export async function retryFactoryItem(
  itemId: string
): Promise<FactoryQueueSnapshot> {
  const res = await apiFetch(buildApiUrl(`/api/factory/queue/${itemId}/retry`), {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Relance impossible"));
  }
  return mapFactorySnapshot(await res.json());
}

export async function triggerFactoryDiskGuard(): Promise<{
  freedMb: number;
  queue: FactoryQueueSnapshot;
}> {
  const res = await apiFetch(buildApiUrl("/api/factory/cleanup-now"), {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error("Nettoyage disque impossible");
  }
  const data = await res.json();
  return {
    freedMb: Number(data.freed_mb ?? 0),
    queue: mapFactorySnapshot(data.queue || data),
  };
}

function mapAutopilotSnapshot(data: Record<string, any>): AutopilotSnapshot {
  const channels: AutopilotChannel[] = Array.isArray(data.channels)
    ? data.channels.map((c: Record<string, any>) => ({
        id: String(c.id || ""),
        channelUrl: String(c.channel_url || ""),
        label: String(c.label || "Chaîne"),
        mode: (c.mode || "best_moments") as AutopilotChannel["mode"],
        clipCount: Number(c.clip_count ?? 3),
        targetDuration: Number(c.target_duration ?? 40),
        coverStyle: (c.cover_style || "mindset") as CoverStyle,
        autoSchedule: Boolean(c.auto_schedule),
        autoExportDrive: Boolean(c.auto_export_drive),
        minDurationSec: Number(c.min_duration_sec ?? 240),
        lastVideoId: String(c.last_video_id || ""),
        lastVideoTitle: String(c.last_video_title || ""),
        lastChecked: c.last_checked ? String(c.last_checked) : null,
        lastEnqueuedAt: c.last_enqueued_at ? String(c.last_enqueued_at) : null,
        lastError: c.last_error ? String(c.last_error) : null,
      }))
    : [];
  return {
    enabled: Boolean(data.enabled),
    intervalHours: Number(data.interval_hours ?? 3),
    maxPerDay: Number(data.max_per_day ?? 2),
    enqueuedLast24h: Number(data.enqueued_last_24h ?? 0),
    channels,
    log: Array.isArray(data.log)
      ? data.log.map((l: Record<string, any>) => ({
          ts: String(l.ts || ""),
          kind: String(l.kind || "info"),
          text: String(l.text || ""),
        }))
      : [],
  };
}

export async function fetchAutopilot(): Promise<AutopilotSnapshot | null> {
  try {
    const res = await apiFetch(buildApiUrl("/api/autopilot"));
    if (!res.ok) return null;
    return mapAutopilotSnapshot(await res.json());
  } catch {
    return null;
  }
}

export async function updateAutopilotSettings(payload: {
  enabled?: boolean;
  intervalHours?: number;
  maxPerDay?: number;
}): Promise<AutopilotSnapshot> {
  const res = await apiFetch(buildApiUrl("/api/autopilot/settings"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      enabled: payload.enabled,
      interval_hours: payload.intervalHours,
      max_per_day: payload.maxPerDay,
    }),
  });
  if (!res.ok) throw new Error("Impossible de mettre à jour Autopilot");
  return mapAutopilotSnapshot(await res.json());
}

export async function addAutopilotChannel(payload: {
  url: string;
  label?: string;
  mode: AutopilotChannel["mode"];
  clipCount: number;
  targetDuration: number;
  coverStyle: CoverStyle;
  autoSchedule: boolean;
  autoExportDrive: boolean;
  processLatestNow?: boolean;
}): Promise<AutopilotSnapshot> {
  const res = await apiFetch(buildApiUrl("/api/autopilot/channels"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      url: payload.url.trim(),
      label: payload.label?.trim() || "",
      mode: payload.mode,
      clip_count: payload.clipCount,
      target_duration: payload.targetDuration,
      cover_style: payload.coverStyle,
      auto_schedule: payload.autoSchedule,
      auto_export_drive: payload.autoExportDrive,
      process_latest_now: payload.processLatestNow ?? false,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible d'ajouter cette chaîne"));
  }
  return mapAutopilotSnapshot(await res.json());
}

export async function removeAutopilotChannel(
  channelId: string
): Promise<AutopilotSnapshot> {
  const res = await apiFetch(buildApiUrl(`/api/autopilot/channels/${channelId}`), {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Impossible de retirer cette chaîne");
  return mapAutopilotSnapshot(await res.json());
}

export async function checkAutopilotNow(): Promise<AutopilotSnapshot> {
  const res = await apiFetch(buildApiUrl("/api/autopilot/check-now"), {
    method: "POST",
  });
  if (!res.ok) throw new Error("Vérification impossible");
  return mapAutopilotSnapshot(await res.json());
}

export async function uploadMemeMedia(file: File): Promise<{
  id: string;
  filename: string;
  kind: "image" | "video";
  sizeMb: number;
}> {
  const form = new FormData();
  form.append("file", file);
  const res = await apiFetch(buildApiUrl("/api/assets/meme-media"), {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Upload photo/vidéo impossible."));
  }
  const data = await res.json();
  return {
    id: data.id,
    filename: data.filename,
    kind: data.kind === "video" ? "video" : "image",
    sizeMb: Number(data.size_mb ?? 0),
  };
}

export async function fetchMemeIdeas(category = "all"): Promise<MemeIdea[]> {
  try {
    const res = await apiFetch(
      buildApiUrl(`/api/meme/ideas?category=${encodeURIComponent(category)}`)
    );
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data.ideas) ? data.ideas : [];
  } catch {
    return [];
  }
}

export async function autoFindMemeMedia(payload: {
  captionText: string;
  preferKind: "image" | "video";
  effectStyle: MemePovConfig["effectStyle"];
}): Promise<{
  media1: {
    id: string;
    filename: string;
    kind: "image" | "video";
    previewUrl: string;
    query: string;
  } | null;
  media2: {
    id: string;
    filename: string;
    kind: "image" | "video";
    previewUrl: string;
    query: string;
  } | null;
}> {
  const res = await apiFetch(buildApiUrl("/api/meme/auto-media"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      caption_text: payload.captionText.trim(),
      prefer_kind: payload.preferKind,
      effect_style: payload.effectStyle,
      need_second: payload.effectStyle !== "classic",
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      extractErrorMessage(err, "Impossible de trouver des visuels automatiquement.")
    );
  }
  const data = await res.json();
  const mapSlot = (raw: any) =>
    raw && raw.id
      ? {
          id: String(raw.id),
          filename: String(raw.filename || raw.id),
          kind: raw.kind === "video" ? ("video" as const) : ("image" as const),
          previewUrl: buildApiUrl(String(raw.preview_url || "")),
          query: String(raw.query || ""),
        }
      : null;
  return {
    media1: mapSlot(data.media_1),
    media2: mapSlot(data.media_2),
  };
}

export async function startMemePovJob(
  config: MemePovConfig
): Promise<{ jobId: string }> {
  const res = await apiFetch(buildApiUrl("/api/jobs/meme"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      caption_text: config.captionText.trim(),
      auto_find_media: config.autoFindMedia,
      auto_media_kind: config.autoMediaKind,
      media_1_id: config.media1Id,
      media_2_id: config.media2Id,
      youtube_url_1: config.youtubeUrl1.trim(),
      youtube_start_1: config.youtubeStart1,
      youtube_url_2: config.youtubeUrl2.trim(),
      youtube_start_2: config.youtubeStart2,
      effect_style: config.effectStyle,
      text_position: config.textPosition,
      text_style: config.textStyle,
      target_duration: config.targetDuration,
      drop_ratio: config.dropRatio,
      red_rage_filter: config.redRageFilter,
      bass_boost_drop: config.bassBoostDrop,
      music_preset: config.musicPreset,
      music_youtube_url: config.musicYoutubeUrl.trim(),
      audio_start_sec: config.audioStartSec,
      music_volume: config.musicVolume,
      watermark_text: config.watermarkText.trim(),
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractErrorMessage(err, "Impossible de lancer le mème."));
  }
  const data = await res.json();
  return { jobId: data.job_id };
}
