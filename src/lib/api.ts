import {
  AbHookOption,
  BackendHealth,
  ClipGenerationConfig,
  ClipItem,
  CoreAudioStatus,
  CustomMusicSlot,
  EditClipPayload,
  EditCoreConfig,
  JobStatus,
  MoraleGenerationConfig,
  MoraleIdea,
  MusicBreakdownConfig,
  PeakSlot,
  PublishConfig,
  ScheduledPost,
  SeriesJobConfig,
  StorageStats,
  StoryGenerationConfig,
  StoryIdea,
  SubtitleLine,
  ViralSuggestion,
} from "@/types/clip";
import { VIRAL_SUGGESTIONS } from "@/data/demoData";

const STORAGE_KEY_API_URL = "clippulse_api_url";

export function getApiBaseUrl(): string {
  const saved = localStorage.getItem(STORAGE_KEY_API_URL);
  if (saved !== null) return saved.trim().replace(/\/$/, "");
  const envUrl = import.meta.env.VITE_API_URL as string | undefined;
  return (envUrl || "").trim().replace(/\/$/, "");
}

export function setApiBaseUrl(url: string): void {
  localStorage.setItem(STORAGE_KEY_API_URL, url.trim().replace(/\/$/, ""));
}

function buildApiUrl(path: string, overrideBase?: string): string {
  const base = (
    overrideBase !== undefined ? overrideBase : getApiBaseUrl()
  )
    .trim()
    .replace(/\/$/, "");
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
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 3500);
    const res = await fetch(buildApiUrl("/api/health", overrideUrl), {
      signal: controller.signal,
    });
    clearTimeout(timer);
    if (!res.ok) throw new Error("Health check failed");
    const contentType = res.headers.get("content-type") || "";
    if (!contentType.includes("application/json")) {
      throw new Error("Non-JSON response");
    }
    const data = await res.json();
    if (data.status !== "ok") throw new Error("Unexpected payload");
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
  } catch {
    return { status: "offline", ffmpeg: false, ytDlp: false, aiProvider: "demo" };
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
  const res = await fetch(buildApiUrl("/api/config/ai-key"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider, api_key: apiKey.trim() }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Impossible d'enregistrer la clé API");
  }
  const data = await res.json();
  return {
    status: "ok",
    ffmpeg: Boolean(data.ffmpeg),
    ytDlp: Boolean(data.yt_dlp),
    aiProvider: data.ai_provider || "heuristic",
    musicEngine: Boolean(data.music_engine ?? true),
    schedulerActive: Boolean(data.scheduler_active ?? true),
    version: data.version,
  };
}

export async function fetchStorageStats(): Promise<StorageStats | null> {
  try {
    const res = await fetch(buildApiUrl("/api/storage/stats"));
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
): Promise<{ freedMb: number; removedClips: number; stats: StorageStats } | null> {
  const res = await fetch(buildApiUrl("/api/storage/cleanup"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target }),
  });
  if (!res.ok) return null;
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
    const res = await fetch(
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
  const res = await fetch(buildApiUrl("/api/jobs/morale"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: config.topic,
      youtube_url: config.sourceMode === "url" ? config.youtubeUrl : "",
      target_duration: config.targetDuration,
      voice_key: config.voiceKey,
      music_preset: config.musicPreset,
      music_volume: config.musicVolume,
      music_auto_duck: config.musicAutoDuck,
      pacing_speed: config.pacingSpeed,
      watermark_text: config.watermarkText,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur serveur (${res.status})`);
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function startEditCoreJob(
  config: EditCoreConfig
): Promise<{ jobId: string }> {
  const cleanUrls = config.youtubeUrls.map((u) => u.trim()).filter(Boolean);
  const res = await fetch(buildApiUrl("/api/jobs/edit-core"), {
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
      audio_mix: config.audioMix,
      music_volume: config.musicVolume,
      caption_style: config.captionStyle,
      face_tracking: config.faceTracking,
      beat_flash: config.beatFlash,
      watermark_text: config.watermarkText,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur serveur (${res.status})`);
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function fetchCoreAudioStatus(): Promise<CoreAudioStatus | null> {
  try {
    const res = await fetch(buildApiUrl("/api/assets/core-audio"));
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
  const res = await fetch(buildApiUrl("/api/assets/core-audio/upload"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Échec de l'import du son MP3");
  }
  const d = await res.json();
  return {
    hasCustomAudio: Boolean(d.has_custom_audio),
    filename: d.filename || null,
    sizeMb: Number(d.size_mb ?? 0),
  };
}

export async function deleteCoreAudioFile(): Promise<CoreAudioStatus | null> {
  try {
    const res = await fetch(buildApiUrl("/api/assets/core-audio"), {
      method: "DELETE",
    });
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

export async function fetchStoryIdeas(category = "all"): Promise<StoryIdea[]> {
  try {
    const res = await fetch(
      buildApiUrl(`/api/story/ideas?category=${encodeURIComponent(category)}`)
    );
    if (!res.ok) return [];
    const data = await res.json();
    return (data.ideas || []).map((i: Record<string, any>) => ({
      id: i.id || `idea-${Math.random().toString(36).slice(2, 8)}`,
      category: i.category || "mystere",
      title: i.title || "",
      hook: i.hook || "",
      durationRec: Number(i.duration_rec ?? 45),
      musicRec: i.music_rec || "suspense_story",
      why: i.why || "",
    }));
  } catch {
    return [];
  }
}

export async function startStoryJob(
  config: StoryGenerationConfig
): Promise<{ jobId: string }> {
  const res = await fetch(buildApiUrl("/api/jobs/story"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic: config.topic,
      youtube_url: config.sourceMode === "url" ? config.youtubeUrl : "",
      target_duration: config.targetDuration,
      voice_key: config.voiceKey,
      animation_style: config.animationStyle,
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
    throw new Error(err.detail || `Erreur serveur (${res.status})`);
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function startMusicBreakdownJob(
  config: MusicBreakdownConfig
): Promise<{ jobId: string }> {
  const res = await fetch(buildApiUrl("/api/jobs/music-breakdown"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_url: config.youtubeUrl,
      angle: config.angle,
      custom_focus: config.customFocus,
      target_duration: config.targetDuration,
      voice_key: config.voiceKey,
      audio_mode: config.audioMode,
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
    throw new Error(err.detail || `Erreur serveur (${res.status})`);
  }
  const data = await res.json();
  return { jobId: data.job_id };
}

export async function startClipJob(
  config: ClipGenerationConfig
): Promise<{ jobId: string }> {
  const res = await fetch(buildApiUrl("/api/jobs"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_url: config.youtubeUrl,
      min_duration: config.minDuration,
      max_duration: config.maxDuration,
      clip_count: config.clipCount,
      caption_style: config.captionStyle,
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
      remove_silences: config.removeSilences,
      use_whisper: config.useWhisper,
      retention_bg: config.retentionBg,
      retention_bg_url: config.retentionBgUrl,
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur serveur (${res.status})`);
  }

  const data = await res.json();
  return { jobId: data.job_id };
}

export async function editServerClip(
  clipId: string,
  payload: EditClipPayload
): Promise<ClipItem> {
  const res = await fetch(buildApiUrl(`/api/clips/${clipId}/edit`), {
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
    throw new Error(err.detail || `Erreur lors de l'édition (${res.status})`);
  }

  const data = await res.json();
  return mapClipFromApi(data.clip);
}

export async function saveYoutubeCookiesBrowser(
  browser: string
): Promise<BackendHealth> {
  const res = await fetch(buildApiUrl("/api/config/youtube-cookies"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ browser }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Erreur de configuration session YouTube");
  }
  const d = await res.json();
  return {
    status: "ok",
    ffmpeg: Boolean(d.ffmpeg),
    ytDlp: Boolean(d.yt_dlp),
    aiProvider: d.ai_provider || "heuristic",
    musicEngine: Boolean(d.music_engine ?? true),
    schedulerActive: Boolean(d.scheduler_active ?? true),
    youtubeCookiesBrowser: d.youtube_cookies_browser || "",
    hasYoutubeCookiesFile: Boolean(d.has_youtube_cookies_file),
    version: d.version,
  };
}

export async function uploadYoutubeCookiesFile(
  file: File
): Promise<BackendHealth> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(buildApiUrl("/api/config/youtube-cookies-file"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Erreur d'import cookies.txt");
  }
  const d = await res.json();
  return {
    status: "ok",
    ffmpeg: Boolean(d.ffmpeg),
    ytDlp: Boolean(d.yt_dlp),
    aiProvider: d.ai_provider || "heuristic",
    musicEngine: Boolean(d.music_engine ?? true),
    schedulerActive: Boolean(d.scheduler_active ?? true),
    youtubeCookiesBrowser: d.youtube_cookies_browser || "",
    hasYoutubeCookiesFile: Boolean(d.has_youtube_cookies_file),
    version: d.version,
  };
}

export async function deleteYoutubeCookiesFile(): Promise<BackendHealth> {
  const res = await fetch(buildApiUrl("/api/config/youtube-cookies-file"), {
    method: "DELETE",
  });
  const d = await res.json();
  return {
    status: "ok",
    ffmpeg: Boolean(d.ffmpeg),
    ytDlp: Boolean(d.yt_dlp),
    aiProvider: d.ai_provider || "heuristic",
    musicEngine: Boolean(d.music_engine ?? true),
    schedulerActive: Boolean(d.scheduler_active ?? true),
    youtubeCookiesBrowser: d.youtube_cookies_browser || "",
    hasYoutubeCookiesFile: Boolean(d.has_youtube_cookies_file),
    version: d.version,
  };
}

export async function fetchClipSubtitles(clipId: string): Promise<SubtitleLine[]> {
  try {
    const res = await fetch(buildApiUrl(`/api/clips/${clipId}/subtitles`));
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
  const res = await fetch(buildApiUrl(`/api/clips/${clipId}/hooks`), {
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

export function getClipCoverUrl(clipId: string): string {
  return buildApiUrl(`/api/clips/${clipId}/cover`);
}

export function getClipQrUrl(clipId: string): string {
  return buildApiUrl(`/api/clips/${clipId}/qr`);
}

export function getClipDownloadUrl(clipId: string): string {
  return buildApiUrl(`/api/clips/${clipId}/download`);
}

export async function fetchCustomMusicSlots(): Promise<CustomMusicSlot[]> {
  try {
    const res = await fetch(buildApiUrl("/api/music/custom"));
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
  const res = await fetch(buildApiUrl("/api/music/upload"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Erreur d'import audio");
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
  const res = await fetch(buildApiUrl(`/api/music/custom/${preset}`), {
    method: "DELETE",
  });
  if (!res.ok) return [];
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
    const res = await fetch(buildApiUrl("/api/retention/status"));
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
  const res = await fetch(buildApiUrl("/api/retention/upload"), {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Erreur d'import vidéo gameplay");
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
  const res = await fetch(buildApiUrl("/api/jobs/series"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode: cfg.mode,
      theme: cfg.theme,
      episode_count: cfg.episodeCount,
      target_duration: cfg.targetDuration,
      voice_key: cfg.voiceKey,
      animation_style: cfg.animationStyle,
      music_preset: cfg.musicPreset,
      music_volume: cfg.musicVolume,
      watermark_text: cfg.watermarkText,
      auto_schedule: cfg.autoSchedule,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur serveur (${res.status})`);
  }
  const d = await res.json();
  return { jobId: d.job_id };
}

export async function getJobStatus(jobId: string): Promise<JobStatus> {
  const res = await fetch(buildApiUrl(`/api/jobs/${jobId}`));
  if (!res.ok) {
    throw new Error("Impossible de récupérer l'avancement du job");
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

export async function fetchServerClips(): Promise<ClipItem[]> {
  try {
    const res = await fetch(buildApiUrl("/api/clips"));
    if (!res.ok) return [];
    const data = await res.json();
    return (data.clips || []).map(mapClipFromApi);
  } catch {
    return [];
  }
}

export async function deleteServerClip(clipId: string): Promise<void> {
  await fetch(buildApiUrl(`/api/clips/${clipId}`), {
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
    const res = await fetch(buildApiUrl("/api/schedule"));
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
  const res = await fetch(buildApiUrl("/api/schedule"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      clip_id: clipId,
      scheduled_at: scheduledAt || null,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Impossible de programmer ce clip");
  }
  const data = await res.json();
  return mapScheduleFromApi(data.item);
}

export async function autoQueueClipsOnServer(
  clipIds: string[] = []
): Promise<ScheduledPost[]> {
  const res = await fetch(buildApiUrl("/api/schedule/auto-queue"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clip_ids: clipIds }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Erreur lors de la programmation auto");
  }
  const data = await res.json();
  return (data.items || []).map(mapScheduleFromApi);
}

export async function updateScheduledPostOnServer(
  itemId: string,
  scheduledAt: string
): Promise<ScheduledPost> {
  const res = await fetch(buildApiUrl(`/api/schedule/${itemId}`), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scheduled_at: scheduledAt }),
  });
  if (!res.ok) {
    throw new Error("Impossible de modifier ce créneau");
  }
  const data = await res.json();
  return mapScheduleFromApi(data.item);
}

export async function publishScheduledNowOnServer(
  itemId: string
): Promise<ScheduledPost> {
  const res = await fetch(buildApiUrl(`/api/schedule/${itemId}/publish-now`), {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Échec de l'envoi immédiat");
  }
  const data = await res.json();
  return mapScheduleFromApi(data.item);
}

export async function deleteScheduledPostOnServer(itemId: string): Promise<void> {
  await fetch(buildApiUrl(`/api/schedule/${itemId}`), {
    method: "DELETE",
  }).catch(() => {});
}

export async function updatePublishConfigOnServer(payload: {
  publicBaseUrl?: string;
  ntfyTopic?: string;
  webhookUrl?: string;
  tiktokEnabled?: boolean;
  tiktokPostMode?: "inbox_draft" | "direct_post";
  tiktokAccessToken?: string;
}): Promise<PublishConfig> {
  const res = await fetch(buildApiUrl("/api/publish/config"), {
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
    throw new Error("Impossible de sauvegarder la configuration");
  }
  const data = await res.json();
  return mapPublishConfigFromApi(data);
}

export async function testPublishChannelsOnServer(): Promise<{
  ok: boolean;
  message: string;
}> {
  const res = await fetch(buildApiUrl("/api/publish/test"), { method: "POST" });
  return res.json();
}

export async function fetchViralSuggestions(
  niche: string,
  query = ""
): Promise<{ suggestions: ViralSuggestion[]; isLive: boolean }> {
  try {
    const params = new URLSearchParams({ niche });
    if (query.trim()) params.set("query", query.trim());
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    const res = await fetch(buildApiUrl(`/api/trends?${params.toString()}`), {
      signal: controller.signal,
    });
    clearTimeout(timer);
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
