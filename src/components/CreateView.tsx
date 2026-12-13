import { useEffect, useMemo, useState } from "react";
import {
  AudioLines,
  AtSign,
  BookOpen,
  Brain,
  CheckCircle2,
  ClipboardPaste,
  Clock,
  Disc3,
  Eye,
  Film,
  Loader2,
  Music2,
  Pause,
  Play,
  Scissors,
  Sliders,
  Sparkles,
  Volume2,
  Wand2,
  Youtube,
  Zap,
} from "lucide-react";
import { EditCorePanel } from "@/components/EditCorePanel";
import { LivePhonePreview } from "@/components/LivePhonePreview";
import { MoraleStudioPanel } from "@/components/MoraleStudioPanel";
import { MusicBreakdownPanel } from "@/components/MusicBreakdownPanel";
import { StoryStudioPanel } from "@/components/StoryStudioPanel";
import {
  CAPTION_STYLES,
  CREATOR_PRESETS,
  DURATION_PRESETS,
  extractYoutubeId,
  MUSIC_TRACKS,
} from "@/data/demoData";
import { playMusicPreview, stopMusicPreview } from "@/lib/audioPreview";
import {
  ClipGenerationConfig,
  EditCoreConfig,
  FramingMode,
  JobStatus,
  MontageMode,
  MoraleGenerationConfig,
  MusicBreakdownConfig,
  MusicPreset,
  PacingSpeed,
  RetentionBgPreset,
  SeriesJobConfig,
  StoryGenerationConfig,
  TargetPlatform,
} from "@/types/clip";

interface CreateViewProps {
  montageMode: MontageMode;
  onChangeMontageMode: (mode: MontageMode) => void;
  config: ClipGenerationConfig;
  onChangeConfig: (next: ClipGenerationConfig) => void;
  editCoreConfig: EditCoreConfig;
  onChangeEditCoreConfig: (next: EditCoreConfig) => void;
  storyConfig: StoryGenerationConfig;
  onChangeStoryConfig: (next: StoryGenerationConfig) => void;
  breakdownConfig: MusicBreakdownConfig;
  onChangeBreakdownConfig: (next: MusicBreakdownConfig) => void;
  moraleConfig: MoraleGenerationConfig;
  onChangeMoraleConfig: (next: MoraleGenerationConfig) => void;
  onGenerate: () => void;
  onStartSeries: (cfg: SeriesJobConfig) => void;
  activeJob: JobStatus | null;
  isGenerating: boolean;
  isBackendOnline: boolean;
  onOpenTrends: () => void;
}

const FRAMING_OPTIONS: Array<{
  id: FramingMode;
  label: string;
  desc: string;
}> = [
  { id: "auto_9_16", label: "Auto 9:16", desc: "Zoom vertical plein écran" },
  { id: "blur_cinema", label: "Flou Cinéma", desc: "16:9 entier + fond flouté" },
  { id: "split_screen", label: "Split Screen", desc: "Double cadre dynamique" },
];

const PACING_OPTIONS: Array<{ value: PacingSpeed; label: string; tag: string }> = [
  { value: 1.0, label: "1.0x", tag: "Naturel" },
  { value: 1.05, label: "1.05x", tag: "TikTok Pro" },
  { value: 1.1, label: "1.10x", tag: "Ultra rythmé" },
];

const PLATFORM_OPTIONS: Array<{ id: TargetPlatform; label: string }> = [
  { id: "tiktok", label: "TikTok FYP" },
  { id: "reels", label: "Instagram Reels" },
  { id: "shorts", label: "YouTube Shorts" },
];

export function CreateView({
  montageMode,
  onChangeMontageMode,
  config,
  onChangeConfig,
  editCoreConfig,
  onChangeEditCoreConfig,
  storyConfig,
  onChangeStoryConfig,
  breakdownConfig,
  onChangeBreakdownConfig,
  moraleConfig,
  onChangeMoraleConfig,
  onGenerate,
  onStartSeries,
  activeJob,
  isGenerating,
  isBackendOnline,
  onOpenTrends,
}: CreateViewProps) {
  const [playingTrack, setPlayingTrack] = useState<MusicPreset | null>(null);
  const [showMobilePreview, setShowMobilePreview] = useState(false);
  const [seriesOpen, setSeriesOpen] = useState(false);
  const [seriesTheme, setSeriesTheme] = useState("");
  const [seriesCount, setSeriesCount] = useState(3);
  const [seriesAutoSchedule, setSeriesAutoSchedule] = useState(true);

  const youtubeId = useMemo(
    () => extractYoutubeId(config.youtubeUrl),
    [config.youtubeUrl]
  );

  const breakdownYoutubeId = useMemo(
    () => extractYoutubeId(breakdownConfig.youtubeUrl),
    [breakdownConfig.youtubeUrl]
  );

  const storyReady =
    storyConfig.sourceMode === "url"
      ? Boolean(extractYoutubeId(storyConfig.youtubeUrl))
      : Boolean(storyConfig.topic.trim());

  const moraleReady =
    moraleConfig.sourceMode === "url"
      ? Boolean(extractYoutubeId(moraleConfig.youtubeUrl))
      : Boolean(moraleConfig.topic.trim());

  const editCoreReady = useMemo(
    () =>
      editCoreConfig.youtubeUrls.some((u) => Boolean(extractYoutubeId(u))) &&
      editCoreConfig.youtubeUrls.every(
        (u) => !u.trim() || Boolean(extractYoutubeId(u))
      ),
    [editCoreConfig.youtubeUrls]
  );

  const editCorePrimaryUrl = useMemo(
    () =>
      editCoreConfig.youtubeUrls.find((u) => Boolean(extractYoutubeId(u))) ||
      editCoreConfig.youtubeUrls[0] ||
      "",
    [editCoreConfig.youtubeUrls]
  );

  const retentionUrlOk =
    config.retentionBg !== "custom_url" ||
    Boolean(extractYoutubeId(config.retentionBgUrl));

  const canGenerate =
    montageMode === "best_moments"
      ? Boolean(youtubeId) && retentionUrlOk
      : montageMode === "edit_core"
      ? editCoreReady
      : montageMode === "story_voiceover"
      ? storyReady
      : montageMode === "motion_2d"
      ? moraleReady
      : Boolean(breakdownYoutubeId);

  const ctaLabel =
    montageMode === "best_moments"
      ? `Générer ${config.clipCount} clip${config.clipCount > 1 ? "s" : ""} Pour Toi`
      : montageMode === "edit_core"
      ? `Créer l'Edit / Core (${editCoreConfig.clipCount} plans • ~${editCoreConfig.targetDuration}s)`
      : montageMode === "story_voiceover"
      ? `Créer l'Histoire Animée (${storyConfig.targetDuration}s)`
      : montageMode === "motion_2d"
      ? `Créer l'Animation 2D Morale (${moraleConfig.targetDuration}s)`
      : `Décrypter le Clip Musical (${breakdownConfig.targetDuration}s)`;

  useEffect(() => {
    return () => stopMusicPreview();
  }, []);

  const handleTogglePreviewTrack = (preset: MusicPreset) => {
    if (preset === "none") {
      stopMusicPreview();
      setPlayingTrack(null);
      return;
    }
    if (playingTrack === preset) {
      stopMusicPreview();
      setPlayingTrack(null);
      return;
    }
    setPlayingTrack(preset);
    playMusicPreview(preset, config.musicVolume, () => {
      setPlayingTrack(null);
    });
  };

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        onChangeConfig({ ...config, youtubeUrl: text.trim() });
      }
    } catch {
      // Clipboard API requires HTTPS / permission
    }
  };

  const handleSelectDurationPreset = (
    presetId: ClipGenerationConfig["durationPreset"]
  ) => {
    const found = DURATION_PRESETS.find((p) => p.id === presetId);
    if (!found) return;
    onChangeConfig({
      ...config,
      durationPreset: presetId,
      minDuration: found.min,
      maxDuration: found.max,
    });
  };

  const renderGenerateButton = () => (
    <div className="space-y-2.5">
      {activeJob && isGenerating && (
        <div className="rounded-2xl border border-pulse-cyan/40 bg-pulse-cyan/5 p-3.5 shadow-neonCyan">
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2.5">
              <Loader2 className="h-4 w-4 shrink-0 animate-spin text-pulse-cyan" />
              <div className="min-w-0">
                <p className="truncate text-xs font-bold text-white">
                  {activeJob.stepLabel}
                </p>
                <p className="truncate text-[11px] text-zinc-400">
                  {activeJob.sourceTitle || "Traitement IA + mixage audio..."}
                </p>
              </div>
            </div>
            <span className="shrink-0 text-sm font-black tabular-nums text-pulse-cyan">
              {Math.round(activeJob.progress)}%
            </span>
          </div>
          <div className="mt-2.5 h-1.5 overflow-hidden rounded-full bg-black/50">
            <div
              className="h-full rounded-full bg-gradient-to-r from-pulse-pink via-pulse-violet to-pulse-cyan transition-all duration-500"
              style={{ width: `${Math.max(6, activeJob.progress)}%` }}
            />
          </div>
        </div>
      )}

      <button
        type="button"
        disabled={!canGenerate || isGenerating}
        onClick={onGenerate}
        className="btn-tiktok flex w-full items-center justify-center gap-2.5 rounded-2xl px-5 py-4 text-[15px] font-extrabold tracking-tight text-white shadow-neonPink disabled:cursor-not-allowed disabled:opacity-40"
      >
        {isGenerating ? (
          <>
            <Loader2 className="h-5 w-5 animate-spin" />
            Production vidéo en cours...
          </>
        ) : (
          <>
            <Sparkles className="h-5 w-5" />
            {ctaLabel}
          </>
        )}
      </button>

      {!isBackendOnline && (
        <p className="text-center text-[11px] leading-relaxed text-zinc-500">
          Mode Démo actif. Connecte ton serveur FFmpeg dans{" "}
          <span className="font-medium text-zinc-300">Studio / Moteur</span> pour
          exporter les vrais MP4 9:16 avec musique mixée.
        </p>
      )}
    </div>
  );

  return (
    <div className="space-y-5">
      {/* Desktop Page Title + Mobile Quick Preview Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-black tracking-tight text-white lg:text-2xl">
            Studio de Création Virale
          </h2>
          <p className="text-xs text-zinc-400 lg:text-sm">
            Colle un lien YouTube : découpage IA, sous-titres karaoké &amp; musique
            qui retient l&apos;attention.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowMobilePreview((v) => !v)}
          className="flex items-center gap-1.5 rounded-full border border-white/15 bg-white/[0.06] px-3.5 py-2 text-xs font-semibold text-white transition active:scale-95 lg:hidden"
        >
          <Eye className="h-3.5 w-3.5 text-pulse-cyan" />
          {showMobilePreview ? "Masquer aperçu" : "Aperçu 9:16"}
        </button>
      </div>

      {/* Collapsible Live iPhone 18 Pro Preview on Mobile */}
      {showMobilePreview && (
        <div className="studio-card rounded-3xl p-4 lg:hidden">
          <LivePhonePreview
            config={config}
            compact
            montageMode={montageMode}
            overrideYoutubeUrl={
              montageMode === "edit_core"
                ? editCorePrimaryUrl
                : montageMode === "music_breakdown"
                ? breakdownConfig.youtubeUrl
                : montageMode === "story_voiceover"
                ? storyConfig.youtubeUrl
                : montageMode === "motion_2d"
                ? moraleConfig.youtubeUrl
                : config.youtubeUrl
            }
            overrideTitle={
              montageMode === "edit_core"
                ? editCoreConfig.coreTitle || undefined
                : montageMode === "story_voiceover"
                ? storyConfig.topic
                : montageMode === "motion_2d"
                ? moraleConfig.topic
                : undefined
            }
            overrideWatermark={
              montageMode === "edit_core"
                ? editCoreConfig.watermarkText
                : montageMode === "story_voiceover"
                ? storyConfig.watermarkText
                : montageMode === "motion_2d"
                ? moraleConfig.watermarkText
                : montageMode === "music_breakdown"
                ? breakdownConfig.watermarkText
                : config.watermarkText
            }
            overrideDuration={
              montageMode === "edit_core"
                ? editCoreConfig.targetDuration
                : montageMode === "story_voiceover"
                ? storyConfig.targetDuration
                : montageMode === "motion_2d"
                ? moraleConfig.targetDuration
                : montageMode === "music_breakdown"
                ? breakdownConfig.targetDuration
                : undefined
            }
          />
        </div>
      )}

      {/* 5-MODE PRO STUDIO SWITCHER */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-5">
        {[
          {
            id: "best_moments" as const,
            title: "Meilleurs Moments",
            subtitle: "Lien YouTube → Clips 9:16",
            icon: Scissors,
            badge: "Auto-Cut IA",
          },
          {
            id: "edit_core" as const,
            title: "Edit / Core",
            subtitle: "Maes Core, Beat-Drop, Série",
            icon: Film,
            badge: "Beat-Sync ✨",
          },
          {
            id: "motion_2d" as const,
            title: "Morale 2D Animée",
            subtitle: "Style MoraleCachée 30fps",
            icon: Brain,
            badge: "2D Vector",
          },
          {
            id: "story_voiceover" as const,
            title: "Histoire + Voix Off",
            subtitle: "Illustrations IA + Narration",
            icon: BookOpen,
            badge: "Voix Neurale",
          },
          {
            id: "music_breakdown" as const,
            title: "Décryptage Clip",
            subtitle: "PNL, Rap → Secrets & Zooms",
            icon: Disc3,
            badge: "Gemini Vision",
          },
        ].map((mode) => {
          const Icon = mode.icon;
          const active = montageMode === mode.id;
          return (
            <button
              key={mode.id}
              type="button"
              onClick={() => onChangeMontageMode(mode.id)}
              className={`group flex items-start gap-3 rounded-3xl border p-3.5 text-left transition active:scale-[0.99] ${
                active
                  ? "border-pulse-cyan/70 bg-gradient-to-br from-pulse-pink/15 via-[#131320] to-pulse-cyan/15 shadow-neonCyan"
                  : "border-white/10 bg-white/[0.03] hover:border-white/20"
              }`}
            >
              <div
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl transition ${
                  active
                    ? "bg-gradient-to-tr from-pulse-pink to-pulse-cyan text-white shadow"
                    : "bg-white/[0.06] text-zinc-400 group-hover:text-white"
                }`}
              >
                <Icon className="h-5 w-5" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-1">
                  <span className="truncate text-sm font-black text-white">
                    {mode.title}
                  </span>
                </div>
                <p className="mt-0.5 text-[11px] text-zinc-400">
                  {mode.subtitle}
                </p>
                <span
                  className={`mt-1.5 inline-block rounded-full px-2 py-0.5 text-[9px] font-bold uppercase tracking-wider ${
                    active
                      ? "bg-pulse-cyan/20 text-pulse-cyan"
                      : "bg-white/[0.06] text-zinc-500"
                  }`}
                >
                  {mode.badge}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* 1-Click Pro Creator Presets Rail (for Best Moments mode) */}
      {montageMode === "best_moments" && (
      <div className="no-scrollbar flex snap-x snap-mandatory gap-2 overflow-x-auto pb-1">
        {CREATOR_PRESETS.map((preset) => (
          <button
            key={preset.id}
            type="button"
            onClick={() => onChangeConfig({ ...config, ...preset.patch })}
            className="flex shrink-0 snap-start items-center gap-2 rounded-2xl border border-white/10 bg-white/[0.04] px-3.5 py-2 text-left transition hover:border-pulse-cyan/40 hover:bg-white/[0.08] active:scale-95"
          >
            <Zap className="h-3.5 w-3.5 text-pulse-cyan" />
            <div>
              <p className="text-xs font-bold text-white">{preset.label}</p>
              <p className="text-[10px] text-zinc-400">{preset.badge}</p>
            </div>
          </button>
        ))}
      </div>
      )}

      {/* Responsive 2-Column Desktop Studio / Single-Column iPhone 18 Pro */}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* LEFT COLUMN: Controls (8 cols on Desktop) */}
        <div className="space-y-5 lg:col-span-7 xl:col-span-8">
          {montageMode === "edit_core" && (
            <EditCorePanel
              config={editCoreConfig}
              onChange={onChangeEditCoreConfig}
            />
          )}

          {montageMode === "motion_2d" && (
            <MoraleStudioPanel
              config={moraleConfig}
              onChange={onChangeMoraleConfig}
            />
          )}

          {montageMode === "story_voiceover" && (
            <StoryStudioPanel
              config={storyConfig}
              onChange={onChangeStoryConfig}
            />
          )}

          {/* V3.0: Batch Series Mode (3-7 Episodes -> Auto-Schedule 1/day) for Story & Morale 2D */}
          {(montageMode === "story_voiceover" || montageMode === "motion_2d") && (
            <section className="studio-card rounded-3xl border border-pulse-violet/30 bg-gradient-to-br from-pulse-violet/10 via-black/40 to-pulse-cyan/10 p-4 sm:p-5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-violet/25 text-pulse-cyan">
                    <Sparkles className="h-4 w-4" />
                  </div>
                  <div>
                    <h3 className="text-sm font-black text-white">
                      Mode Série Auto (Batch 3–7 Jours)
                    </h3>
                    <p className="text-[11px] text-zinc-400">
                      Crée toute une semaine d&apos;épisodes numérotés &amp; planifie-les 1/jour aux heures de pic
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setSeriesOpen((v) => !v)}
                  className="shrink-0 rounded-xl border border-pulse-cyan/40 bg-pulse-cyan/15 px-3 py-1.5 text-xs font-bold text-pulse-cyan hover:bg-pulse-cyan/25"
                >
                  {seriesOpen ? "Fermer" : "Créer une série"}
                </button>
              </div>

              {seriesOpen && (
                <div className="mt-4 space-y-3 border-t border-white/10 pt-4">
                  <input
                    type="text"
                    value={seriesTheme}
                    onChange={(e) => setSeriesTheme(e.target.value)}
                    placeholder={
                      montageMode === "motion_2d"
                        ? "Ex : 5 lois psychologiques cachées qui contrôlent tes choix"
                        : "Ex : Les 5 braquages les plus impossibles de l'histoire"
                    }
                    className="w-full rounded-2xl border border-white/15 bg-black/55 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
                  />

                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-1.5">
                      {[3, 5, 7].map((n) => (
                        <button
                          key={n}
                          type="button"
                          onClick={() => setSeriesCount(n)}
                          className={`rounded-xl px-3 py-1.5 text-xs font-bold transition ${
                            seriesCount === n
                              ? "bg-pulse-pink text-white shadow"
                              : "border border-white/10 bg-black/40 text-zinc-400 hover:text-white"
                          }`}
                        >
                          {n} épisodes
                        </button>
                      ))}
                    </div>

                    <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-zinc-200">
                      <input
                        type="checkbox"
                        checked={seriesAutoSchedule}
                        onChange={(e) => setSeriesAutoSchedule(e.target.checked)}
                        className="h-4 w-4 accent-pulse-cyan"
                      />
                      Planifier auto 1/jour (Pics TikTok FR)
                    </label>
                  </div>

                  <button
                    type="button"
                    disabled={isGenerating || !seriesTheme.trim() || !isBackendOnline}
                    onClick={() =>
                      onStartSeries({
                        mode: montageMode === "motion_2d" ? "motion_2d" : "story_voiceover",
                        theme: seriesTheme.trim(),
                        episodeCount: seriesCount,
                        targetDuration:
                          montageMode === "motion_2d"
                            ? moraleConfig.targetDuration
                            : storyConfig.targetDuration,
                        voiceKey:
                          montageMode === "motion_2d"
                            ? moraleConfig.voiceKey
                            : storyConfig.voiceKey,
                        animationStyle:
                          storyConfig.animationStyle === "youtube_broll"
                            ? "ai_cinematic"
                            : storyConfig.animationStyle,
                        musicPreset:
                          montageMode === "motion_2d"
                            ? moraleConfig.musicPreset
                            : storyConfig.musicPreset,
                        musicVolume: 0.2,
                        watermarkText:
                          montageMode === "motion_2d"
                            ? moraleConfig.watermarkText
                            : storyConfig.watermarkText,
                        autoSchedule: seriesAutoSchedule,
                      })
                    }
                    className="btn-tiktok flex w-full items-center justify-center gap-2 rounded-2xl py-3 text-xs font-black text-white shadow-neonPink disabled:opacity-40"
                  >
                    <Sparkles className="h-4 w-4" />
                    Lancer la série ({seriesCount} vidéos d&apos;un coup)
                  </button>
                </div>
              )}
            </section>
          )}

          {montageMode === "music_breakdown" && (
            <MusicBreakdownPanel
              config={breakdownConfig}
              onChange={onChangeBreakdownConfig}
            />
          )}

          {montageMode === "best_moments" && (
          <>
          {/* 1. YouTube Source Card */}
          <section className="studio-card rounded-3xl p-4 sm:p-5">
            <div className="mb-3.5 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-red-500/15 text-red-400 ring-1 ring-red-500/20">
                  <Youtube className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white">
                    1. Lien vidéo YouTube
                  </h3>
                  <p className="text-[11px] text-zinc-400">
                    Podcast, interview, storytelling, vlog ou gaming
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onOpenTrends}
                className="rounded-full border border-pulse-cyan/30 bg-pulse-cyan/10 px-3 py-1 text-[11px] font-semibold text-pulse-cyan transition hover:bg-pulse-cyan/20"
              >
                Idées virales →
              </button>
            </div>

            <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/45 p-1.5 transition focus-within:border-pulse-cyan/70 focus-within:ring-2 focus-within:ring-pulse-cyan/20">
              <input
                type="url"
                inputMode="url"
                value={config.youtubeUrl}
                onChange={(e) =>
                  onChangeConfig({ ...config, youtubeUrl: e.target.value })
                }
                placeholder="https://youtube.com/watch?v=..."
                className="w-full bg-transparent px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={handlePaste}
                className="flex shrink-0 items-center gap-1.5 rounded-xl bg-white/10 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-white/15 active:scale-95"
              >
                <ClipboardPaste className="h-3.5 w-3.5 text-pulse-cyan" />
                Coller
              </button>
            </div>

            {youtubeId && (
              <div className="mt-3 flex items-center gap-3 rounded-2xl border border-emerald-500/25 bg-emerald-500/[0.06] p-2.5">
                <img
                  src={`https://img.youtube.com/vi/${youtubeId}/hqdefault.jpg`}
                  alt="Aperçu YouTube"
                  className="h-14 w-24 rounded-xl object-cover ring-1 ring-white/10"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5 text-xs font-bold text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Vidéo prête pour l&apos;analyse IA
                  </div>
                  <p className="mt-0.5 truncate text-xs text-zinc-300">
                    YouTube ID : <code className="text-white">{youtubeId}</code>
                  </p>
                  <p className="mt-0.5 text-[11px] text-zinc-400">
                    {config.clipCount} clip{config.clipCount > 1 ? "s" : ""} ciblés (
                    {config.minDuration}s – {config.maxDuration}s)
                  </p>
                </div>
              </div>
            )}
          </section>

          {/* 2. Duration & Target Platform */}
          <section className="studio-card rounded-3xl p-4 sm:p-5">
            <div className="mb-3.5 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Clock className="h-4 w-4 text-pulse-pink" />
                <h3 className="text-sm font-bold text-white">
                  2. Durée des clips &amp; format
                </h3>
              </div>
              <span className="rounded-full bg-pulse-pink/15 px-2.5 py-0.5 text-xs font-bold tabular-nums text-pulse-pink">
                {config.minDuration}s – {config.maxDuration}s
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
              {DURATION_PRESETS.map((preset) => {
                const active = config.durationPreset === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => handleSelectDurationPreset(preset.id)}
                    className={`flex flex-col items-start rounded-2xl border p-2.5 text-left transition active:scale-95 ${
                      active
                        ? "border-pulse-pink bg-pulse-pink/15 shadow-neonPink"
                        : "border-white/[0.08] bg-white/[0.03] hover:border-white/20"
                    }`}
                  >
                    <span className="text-sm font-black tabular-nums text-white">
                      {preset.label}
                    </span>
                    <span
                      className={`mt-0.5 line-clamp-1 text-[10px] font-semibold ${
                        active ? "text-pulse-cyan" : "text-zinc-400"
                      }`}
                    >
                      {preset.tag}
                    </span>
                  </button>
                );
              })}
            </div>

            {config.durationPreset === "custom" && (
              <div className="mt-4 grid grid-cols-1 gap-3 rounded-2xl border border-white/10 bg-black/40 p-3.5 sm:grid-cols-2">
                <div>
                  <div className="mb-1 flex justify-between text-xs">
                    <span className="text-zinc-400">Durée min</span>
                    <span className="font-bold tabular-nums text-white">
                      {config.minDuration}s
                    </span>
                  </div>
                  <input
                    type="range"
                    min={10}
                    max={120}
                    step={5}
                    value={config.minDuration}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      onChangeConfig({
                        ...config,
                        minDuration: val,
                        maxDuration: Math.max(val + 5, config.maxDuration),
                      });
                    }}
                    className="w-full"
                  />
                </div>
                <div>
                  <div className="mb-1 flex justify-between text-xs">
                    <span className="text-zinc-400">Durée max</span>
                    <span className="font-bold tabular-nums text-white">
                      {config.maxDuration}s
                    </span>
                  </div>
                  <input
                    type="range"
                    min={15}
                    max={180}
                    step={5}
                    value={config.maxDuration}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      onChangeConfig({
                        ...config,
                        maxDuration: val,
                        minDuration: Math.min(config.minDuration, val - 5),
                      });
                    }}
                    className="w-full"
                  />
                </div>
              </div>
            )}

            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
                <div className="mb-1.5 flex items-center justify-between text-xs">
                  <span className="text-zinc-400">Nombre de clips générés</span>
                  <span className="font-bold tabular-nums text-pulse-cyan">
                    {config.clipCount} clips
                  </span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={6}
                  step={1}
                  value={config.clipCount}
                  onChange={(e) =>
                    onChangeConfig({ ...config, clipCount: Number(e.target.value) })
                  }
                  className="w-full"
                />
              </div>

              <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
                <span className="mb-2 block text-xs text-zinc-400">
                  Algorithme cible
                </span>
                <div className="grid grid-cols-3 gap-1.5">
                  {PLATFORM_OPTIONS.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() =>
                        onChangeConfig({ ...config, targetPlatform: p.id })
                      }
                      className={`rounded-xl px-2 py-1.5 text-[11px] font-bold transition ${
                        config.targetPlatform === p.id
                          ? "bg-white text-black shadow"
                          : "bg-white/[0.06] text-zinc-400 hover:text-white"
                      }`}
                    >
                      {p.label.split(" ")[0]}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </section>

          {/* 3. NEW: Attention-Grabbing Background Music & Sound Design */}
          <section className="studio-card rounded-3xl p-4 sm:p-5">
            <div className="mb-3.5 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-pulse-violet/20 text-pulse-cyan">
                  <Music2 className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white">
                    3. Musique de fond &amp; Sound Design
                  </h3>
                  <p className="text-[11px] text-zinc-400">
                    Ambiance qui capte l&apos;attention dès la 1ère seconde (libre de
                    droits)
                  </p>
                </div>
              </div>
              {config.musicPreset !== "none" && (
                <span className="hidden rounded-full bg-pulse-cyan/15 px-2.5 py-0.5 text-[10px] font-bold text-pulse-cyan sm:inline-flex">
                  Auto-Ducking prêt
                </span>
              )}
            </div>

            {/* Music Track Grid / Horizontal Rail on Mobile */}
            <div className="no-scrollbar flex snap-x snap-mandatory gap-2.5 overflow-x-auto pb-1 sm:grid sm:grid-cols-2 sm:overflow-visible xl:grid-cols-3">
              {MUSIC_TRACKS.map((track) => {
                const active = config.musicPreset === track.id;
                const isPlaying = playingTrack === track.id;
                return (
                  <div
                    key={track.id}
                    role="button"
                    tabIndex={0}
                    onClick={() =>
                      onChangeConfig({ ...config, musicPreset: track.id })
                    }
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onChangeConfig({ ...config, musicPreset: track.id });
                      }
                    }}
                    className={`group flex w-48 shrink-0 snap-start cursor-pointer flex-col justify-between rounded-2xl border bg-gradient-to-br p-3 transition sm:w-auto ${
                      track.accent
                    } ${
                      active
                        ? "ring-2 ring-pulse-cyan/80 shadow-neonCyan"
                        : "opacity-80 hover:opacity-100"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <span className="inline-block rounded-md bg-black/40 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-zinc-200">
                          {track.bestFor}
                        </span>
                        <p className="mt-1.5 truncate text-xs font-extrabold text-white">
                          {track.name}
                        </p>
                      </div>

                      {track.id !== "none" && (
                        <button
                          type="button"
                          aria-label={isPlaying ? "Arrêter" : "Écouter l'extrait"}
                          onClick={(e) => {
                            e.stopPropagation();
                            onChangeConfig({ ...config, musicPreset: track.id });
                            handleTogglePreviewTrack(track.id);
                          }}
                          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full transition active:scale-90 ${
                            isPlaying
                              ? "bg-pulse-cyan text-black shadow"
                              : "bg-black/55 text-white hover:bg-black/80"
                          }`}
                        >
                          {isPlaying ? (
                            <Pause className="h-3.5 w-3.5 fill-current" />
                          ) : (
                            <Play className="ml-0.5 h-3.5 w-3.5 fill-current" />
                          )}
                        </button>
                      )}
                    </div>

                    <div className="mt-2.5 flex items-center justify-between gap-2 text-[10px] text-zinc-300">
                      <span className="line-clamp-1">{track.vibe}</span>
                      <span className="shrink-0 font-bold tabular-nums text-white/80">
                        {track.bpm}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Volume + Auto-Ducking + Hook SFX */}
            {config.musicPreset !== "none" && (
              <div className="mt-4 space-y-2.5 rounded-2xl border border-white/[0.08] bg-black/35 p-3.5">
                <div>
                  <div className="mb-1.5 flex items-center justify-between text-xs">
                    <span className="flex items-center gap-1.5 text-zinc-300">
                      <AudioLines className="h-3.5 w-3.5 text-pulse-cyan" />
                      Volume de la musique de fond
                    </span>
                    <span className="font-bold tabular-nums text-white">
                      {Math.round(config.musicVolume * 100)}%
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0.08}
                    max={0.5}
                    step={0.02}
                    value={config.musicVolume}
                    onChange={(e) =>
                      onChangeConfig({
                        ...config,
                        musicVolume: Number(e.target.value),
                      })
                    }
                    className="w-full"
                  />
                </div>

                <div className="grid grid-cols-1 gap-2 pt-1 sm:grid-cols-2">
                  <button
                    type="button"
                    onClick={() =>
                      onChangeConfig({
                        ...config,
                        musicAutoDuck: !config.musicAutoDuck,
                      })
                    }
                    className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-left"
                  >
                    <div className="pr-2">
                      <p className="text-xs font-bold text-white">
                        Auto-Ducking IA
                      </p>
                      <p className="text-[10px] text-zinc-400">
                        Baisse la musique pendant la voix
                      </p>
                    </div>
                    <div
                      className={`flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition ${
                        config.musicAutoDuck
                          ? "justify-end bg-pulse-cyan"
                          : "justify-start bg-zinc-700"
                      }`}
                    >
                      <div className="h-4 w-4 rounded-full bg-white shadow" />
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      onChangeConfig({
                        ...config,
                        addSfxHook: !config.addSfxHook,
                      })
                    }
                    className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-left"
                  >
                    <div className="pr-2">
                      <p className="text-xs font-bold text-white">
                        Sound FX Hook
                      </p>
                      <p className="text-[10px] text-zinc-400">
                        Impact / Whoosh d&apos;accroche à 0:00
                      </p>
                    </div>
                    <div
                      className={`flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition ${
                        config.addSfxHook
                          ? "justify-end bg-pulse-pink"
                          : "justify-start bg-zinc-700"
                      }`}
                    >
                      <div className="h-4 w-4 rounded-full bg-white shadow" />
                    </div>
                  </button>
                </div>
              </div>
            )}
          </section>

          {/* 4. Montage Génération TikTok */}
          <section className="studio-card rounded-3xl p-4 sm:p-5">
            <div className="mb-3.5 flex items-center gap-2">
              <Wand2 className="h-4 w-4 text-pulse-cyan" />
              <h3 className="text-sm font-bold text-white">
                4. Montage Génération TikTok
              </h3>
            </div>

            {/* Caption Styles */}
            <div className="mb-4">
              <p className="mb-2 text-xs font-medium text-zinc-400">
                Sous-titres karaoké mot-à-mot
              </p>
              <div className="no-scrollbar flex snap-x snap-mandatory gap-2.5 overflow-x-auto pb-1 sm:grid sm:grid-cols-5 sm:overflow-visible">
                {CAPTION_STYLES.map((style) => {
                  const active = config.captionStyle === style.id;
                  return (
                    <button
                      key={style.id}
                      type="button"
                      onClick={() =>
                        onChangeConfig({ ...config, captionStyle: style.id })
                      }
                      className={`flex w-32 shrink-0 snap-start flex-col justify-between rounded-2xl border bg-gradient-to-br p-2.5 text-left transition active:scale-95 sm:w-auto ${
                        style.bg
                      } ${
                        active
                          ? "border-pulse-cyan shadow-neonCyan"
                          : "border-white/10 hover:border-white/25"
                      }`}
                    >
                      <div className="flex h-12 flex-wrap items-center justify-center gap-1 rounded-xl bg-black/55 px-1.5 text-[10px]">
                        {style.previewWords.map((w, idx) => (
                          <span
                            key={w}
                            className={`${style.wordClass} ${
                              idx === style.highlightIndex
                                ? style.highlightClass
                                : ""
                            }`}
                          >
                            {w}
                          </span>
                        ))}
                      </div>
                      <span className="mt-2 text-center text-[11px] font-bold text-white">
                        {style.name}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Framing & Pacing side by side on desktop */}
            <div className="mb-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
              <div>
                <p className="mb-2 flex items-center gap-1.5 text-xs font-medium text-zinc-400">
                  <Film className="h-3.5 w-3.5" /> Recadrage vertical 9:16
                </p>
                <div className="grid grid-cols-3 gap-2">
                  {FRAMING_OPTIONS.map((f) => {
                    const active = config.framingMode === f.id;
                    return (
                      <button
                        key={f.id}
                        type="button"
                        onClick={() =>
                          onChangeConfig({ ...config, framingMode: f.id })
                        }
                        className={`rounded-2xl border p-2.5 text-left transition ${
                          active
                            ? "border-pulse-cyan bg-pulse-cyan/10"
                            : "border-white/[0.08] bg-white/[0.03] hover:border-white/20"
                        }`}
                      >
                        <div className="text-xs font-bold text-white">
                          {f.label}
                        </div>
                        <div className="mt-0.5 text-[10px] leading-tight text-zinc-400">
                          {f.desc}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <p className="mb-2 flex items-center gap-1.5 text-xs font-medium text-zinc-400">
                  <Sliders className="h-3.5 w-3.5" /> Rythme &amp; vitesse
                </p>
                <div className="grid grid-cols-3 gap-2">
                  {PACING_OPTIONS.map((opt) => {
                    const active = config.pacingSpeed === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() =>
                          onChangeConfig({ ...config, pacingSpeed: opt.value })
                        }
                        className={`rounded-2xl border p-2.5 text-center transition ${
                          active
                            ? "border-pulse-violet bg-pulse-violet/20 text-white"
                            : "border-white/[0.08] bg-white/[0.03] text-zinc-400"
                        }`}
                      >
                        <div className="text-xs font-extrabold tabular-nums">
                          {opt.label}
                        </div>
                        <div className="mt-0.5 text-[10px] opacity-80">
                          {opt.tag}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Signature / Watermark (@clip.rd) + Title Overlay Mode */}
            <div className="mb-4 grid grid-cols-1 gap-3 rounded-2xl border border-white/[0.08] bg-black/35 p-3.5 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-white">
                  <AtSign className="h-3.5 w-3.5 text-pulse-cyan" />
                  Watermark en bas au milieu
                </label>
                <input
                  type="text"
                  value={config.watermarkText}
                  onChange={(e) =>
                    onChangeConfig({ ...config, watermarkText: e.target.value })
                  }
                  placeholder="@clip.rd"
                  className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs font-semibold text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
                />
              </div>

              <div>
                <span className="mb-1.5 block text-xs font-bold text-white">
                  Affichage du titre en haut
                </span>
                <div className="grid grid-cols-3 gap-1.5">
                  {[
                    { id: "hook_3s" as const, label: "Hook 3,5s" },
                    { id: "full_video" as const, label: "Permanent" },
                    { id: "none" as const, label: "Aucun" },
                  ].map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() =>
                        onChangeConfig({
                          ...config,
                          titleOverlayMode: m.id,
                          addHookBanner: m.id !== "none",
                        })
                      }
                      className={`rounded-xl py-2 text-[11px] font-bold transition ${
                        config.titleOverlayMode === m.id
                          ? "bg-pulse-pink text-white shadow"
                          : "bg-white/[0.06] text-zinc-400 hover:text-white"
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Pro Toggles (V2: Face Tracking + Jump-Cuts + Local Whisper!) */}
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {[
                {
                  key: "faceTracking" as const,
                  icon: Eye,
                  title: "Suivi Visage IA",
                  desc: "Centre visage / Split 2 pers.",
                },
                {
                  key: "removeSilences" as const,
                  icon: Scissors,
                  title: "Jump-Cuts Silences",
                  desc: "Coupe blancs + punch-ins",
                },
                {
                  key: "useWhisper" as const,
                  icon: AudioLines,
                  title: "Whisper Local 0 €",
                  desc: "Synchro mots ultra-précise",
                },
                {
                  key: "addHookBanner" as const,
                  icon: Zap,
                  title: "Bannière Hook 3s",
                  desc: "Titre choc en haut",
                },
                {
                  key: "autoZoom" as const,
                  icon: Sparkles,
                  title: "Zoom dynamique",
                  desc: "Mouvement anti-ennui",
                },
                {
                  key: "enhanceAudio" as const,
                  icon: Volume2,
                  title: "Mastering voix",
                  desc: "Son clair iPhone",
                },
              ].map((toggle) => {
                const Icon = toggle.icon;
                const enabled = config[toggle.key];
                return (
                  <button
                    key={toggle.key}
                    type="button"
                    onClick={() => {
                      const nextVal = !enabled;
                      if (toggle.key === "addHookBanner") {
                        onChangeConfig({
                          ...config,
                          addHookBanner: nextVal,
                          titleOverlayMode: nextVal
                            ? config.titleOverlayMode === "none"
                              ? "hook_3s"
                              : config.titleOverlayMode
                            : "none",
                        });
                      } else {
                        onChangeConfig({ ...config, [toggle.key]: nextVal });
                      }
                    }}
                    className={`flex items-center justify-between rounded-2xl border px-3 py-2.5 text-left transition ${
                      enabled
                        ? "border-pulse-pink/35 bg-pulse-pink/[0.07]"
                        : "border-white/[0.08] bg-black/35"
                    }`}
                  >
                    <div className="flex items-center gap-2 pr-2">
                      <Icon className="h-4 w-4 shrink-0 text-pulse-cyan" />
                      <div>
                        <p className="text-xs font-bold text-white">
                          {toggle.title}
                        </p>
                        <p className="text-[10px] text-zinc-400">
                          {toggle.desc}
                        </p>
                      </div>
                    </div>
                    <div
                      className={`flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition ${
                        enabled
                          ? "justify-end bg-pulse-pink"
                          : "justify-start bg-zinc-700"
                      }`}
                    >
                      <div className="h-4 w-4 rounded-full bg-white shadow" />
                    </div>
                  </button>
                );
              })}
            </div>

            {/* V3.0: Split-Screen Retention Background (Satisfying Gameplay / Drift bottom half) */}
            <div className="mt-4 rounded-2xl border border-white/[0.08] bg-black/35 p-3.5">
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-xs font-bold text-white">
                  <Film className="h-3.5 w-3.5 text-pulse-pink" />
                  Split-Screen Rétention (vidéo satisfaisante en bas)
                </span>
                <span className="rounded-full bg-pulse-pink/15 px-2 py-0.5 text-[9px] font-bold text-pulse-pink">
                  Boost Watch-Time
                </span>
              </div>
              <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-6">
                {(
                  [
                    { id: "none", label: "Désactivé" },
                    { id: "gta_drive", label: "GTA Ramp" },
                    { id: "minecraft_parkour", label: "Parkour" },
                    { id: "drift_night", label: "Drift Nuit" },
                    { id: "custom_file", label: "Mon MP4" },
                    { id: "custom_url", label: "Lien YT" },
                  ] as Array<{ id: RetentionBgPreset; label: string }>
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() =>
                      onChangeConfig({ ...config, retentionBg: opt.id })
                    }
                    className={`rounded-xl py-2 text-[11px] font-bold transition ${
                      config.retentionBg === opt.id
                        ? "bg-pulse-cyan text-black shadow"
                        : "bg-white/[0.06] text-zinc-400 hover:text-white"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
              {config.retentionBg === "custom_url" && (
                <input
                  type="url"
                  value={config.retentionBgUrl}
                  onChange={(e) =>
                    onChangeConfig({ ...config, retentionBgUrl: e.target.value })
                  }
                  placeholder="Colle un lien YouTube de gameplay (GTA, Subway, Drift...)"
                  className="mt-2.5 w-full rounded-xl border border-white/15 bg-black/60 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
                />
              )}
              {config.retentionBg === "custom_file" && (
                <p className="mt-2 text-[10px] text-zinc-400">
                  Importe ton MP4 gameplay une seule fois dans{" "}
                  <strong className="text-white">Moteur &amp; App → Vidéo Gameplay Perso</strong>.
                </p>
              )}
            </div>
          </section>
          </>
          )}

          {/* Mobile CTA (visible on iPhone / tablet only) */}
          <div className="pb-2 lg:hidden">{renderGenerateButton()}</div>
        </div>

        {/* RIGHT COLUMN: Sticky Live iPhone 18 Pro Studio Preview + CTA (Desktop only) */}
        <aside className="hidden lg:sticky lg:top-6 lg:col-span-5 lg:block xl:col-span-4">
          <div className="studio-card space-y-5 rounded-3xl p-5">
            <LivePhonePreview
              config={config}
              montageMode={montageMode}
              overrideYoutubeUrl={
                montageMode === "edit_core"
                  ? editCorePrimaryUrl
                  : montageMode === "music_breakdown"
                  ? breakdownConfig.youtubeUrl
                  : montageMode === "story_voiceover"
                  ? storyConfig.youtubeUrl
                  : montageMode === "motion_2d"
                  ? moraleConfig.youtubeUrl
                  : config.youtubeUrl
              }
              overrideTitle={
                montageMode === "edit_core"
                  ? editCoreConfig.coreTitle || undefined
                  : montageMode === "story_voiceover"
                  ? storyConfig.topic
                  : montageMode === "motion_2d"
                  ? moraleConfig.topic
                  : undefined
              }
              overrideWatermark={
                montageMode === "edit_core"
                  ? editCoreConfig.watermarkText
                  : montageMode === "story_voiceover"
                  ? storyConfig.watermarkText
                  : montageMode === "motion_2d"
                  ? moraleConfig.watermarkText
                  : montageMode === "music_breakdown"
                  ? breakdownConfig.watermarkText
                  : config.watermarkText
              }
              overrideDuration={
                montageMode === "edit_core"
                  ? editCoreConfig.targetDuration
                  : montageMode === "story_voiceover"
                  ? storyConfig.targetDuration
                  : montageMode === "motion_2d"
                  ? moraleConfig.targetDuration
                  : montageMode === "music_breakdown"
                  ? breakdownConfig.targetDuration
                  : undefined
              }
            />
            <div className="border-t border-white/[0.08] pt-4">
              {renderGenerateButton()}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
