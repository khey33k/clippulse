import {
  BackendHealth,
  ClipGenerationConfig,
  ClipItem,
  EditClipPayload,
  JobStatus,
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
    createdAt: raw.created_at || raw.createdAt || new Date().toISOString(),
    isDemo: false,
  };
}

export async function saveAiApiKey(
  provider: "gemini" | "openai",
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
    version: data.version,
  };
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
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur lors de l'édition (${res.status})`);
  }

  const data = await res.json();
  return mapClipFromApi(data.clip);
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
