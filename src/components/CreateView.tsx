import { useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  Brain,
  CheckCircle2,
  Disc3,
  Eye,
  Factory,
  Film,
  Laugh,
  Layers,
  Loader2,
  Orbit,
  Scissors,
  Sparkles,
  Trophy,
  Zap,
} from "lucide-react";
import { BatchSeriesPanel } from "@/components/BatchSeriesPanel";
import { BestMomentsPanel } from "@/components/BestMomentsPanel";
import { EditCorePanel } from "@/components/EditCorePanel";
import { FactoryQueueModal } from "@/components/FactoryQueueModal";
import { LivePhonePreview } from "@/components/LivePhonePreview";
import { MemePovPanel } from "@/components/MemePovPanel";
import { MoraleStudioPanel } from "@/components/MoraleStudioPanel";
import { MusicBreakdownPanel } from "@/components/MusicBreakdownPanel";
import { ReportageSeriesPanel } from "@/components/ReportageSeriesPanel";
import { SatisfyingStudioPanel } from "@/components/SatisfyingStudioPanel";
import { SportHighlightsPanel } from "@/components/SportHighlightsPanel";
import { StoryStudioPanel } from "@/components/StoryStudioPanel";
import { CREATOR_PRESETS, extractYoutubeId } from "@/data/demoData";
import {
  ClipGenerationConfig,
  EditCoreConfig,
  JobStatus,
  MemePovConfig,
  MontageMode,
  MoraleGenerationConfig,
  MusicBreakdownConfig,
  ReportageSeriesConfig,
  SatisfyingConfig,
  SeriesJobConfig,
  SportHighlightsConfig,
  StoryGenerationConfig,
} from "@/types/clip";

interface CreateViewProps {
  montageMode: MontageMode;
  onChangeMontageMode: (mode: MontageMode) => void;
  config: ClipGenerationConfig;
  onChangeConfig: (next: ClipGenerationConfig) => void;
  reportageConfig: ReportageSeriesConfig;
  onChangeReportageConfig: (next: ReportageSeriesConfig) => void;
  sportHighlightsConfig: SportHighlightsConfig;
  onChangeSportHighlightsConfig: (next: SportHighlightsConfig) => void;
  editCoreConfig: EditCoreConfig;
  onChangeEditCoreConfig: (next: EditCoreConfig) => void;
  satisfyingConfig: SatisfyingConfig;
  onChangeSatisfyingConfig: (next: SatisfyingConfig) => void;
  memeConfig: MemePovConfig;
  onChangeMemeConfig: (next: MemePovConfig) => void;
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
  onClipsChanged?: () => void;
  onOpenSettings?: () => void;
  onNotify?: (msg: string) => void;
}

type ModeCategory = "all" | "video" | "ai" | "viral";

const STUDIO_MODES: Array<{
  id: MontageMode;
  title: string;
  shortTitle: string;
  subtitle: string;
  icon: typeof Scissors;
  badge: string;
  category: Exclude<ModeCategory, "all">;
}> = [
  {
    id: "best_moments",
    title: "Meilleurs Moments",
    shortTitle: "Clips IA",
    subtitle: "Lien YouTube → Clips 9:16",
    icon: Scissors,
    badge: "Auto-Cut IA",
    category: "video",
  },
  {
    id: "reportage_series",
    title: "Série Reportage",
    shortTitle: "Reportage",
    subtitle: "Docu → Partie 1, 2, 3, 4, 5",
    icon: Layers,
    badge: "Série 1→5",
    category: "video",
  },
  {
    id: "sport_highlights",
    title: "Highlights Sport",
    shortTitle: "Sport",
    subtitle: "Boxe, Foot, MMA → Clips 1→5",
    icon: Trophy,
    badge: "Veille",
    category: "video",
  },
  {
    id: "edit_core",
    title: "Edit / Core",
    shortTitle: "Edit Core",
    subtitle: "Velocity, HDR & Beat-Drop",
    icon: Film,
    badge: "Beat-Sync",
    category: "viral",
  },
  {
    id: "satisfying_ball",
    title: "Balle Satisfaisante",
    shortTitle: "Balle ASMR",
    subtitle: "Stem Unlocker, Arc-en-Ciel & 1500",
    icon: Orbit,
    badge: "ASMR Viral",
    category: "viral",
  },
  {
    id: "meme_pov",
    title: "Mème POV / Drôle",
    shortTitle: "Mème POV",
    subtitle: "Phrase + Réaction Détourée / Drop",
    icon: Laugh,
    badge: "Humour",
    category: "viral",
  },
  {
    id: "motion_2d",
    title: "Morale 2D Animée",
    shortTitle: "Morale 2D",
    subtitle: "MoraleCachée, Paper Mono, Neon Grid",
    icon: Brain,
    badge: "2D Studio",
    category: "ai",
  },
  {
    id: "story_voiceover",
    title: "Histoire + Voix Off",
    shortTitle: "Histoire IA",
    subtitle: "Cartoon 2D, Pixel Rétro & Thriller",
    icon: BookOpen,
    badge: "Voix Neurale",
    category: "ai",
  },
  {
    id: "music_breakdown",
    title: "Décryptage Clip",
    shortTitle: "Décryptage",
    subtitle: "PNL, Rap → Secrets & Vinyle",
    icon: Disc3,
    badge: "Gemini Vision",
    category: "ai",
  },
];

const MODE_CATEGORIES: Array<{ id: ModeCategory; label: string }> = [
  { id: "all", label: "Tous (9)" },
  { id: "video", label: "Vidéo & Clips" },
  { id: "viral", label: "Viral & Edits" },
  { id: "ai", label: "Studio IA" },
];

export function CreateView({
  montageMode,
  onChangeMontageMode,
  config,
  onChangeConfig,
  reportageConfig,
  onChangeReportageConfig,
  sportHighlightsConfig,
  onChangeSportHighlightsConfig,
  editCoreConfig,
  onChangeEditCoreConfig,
  satisfyingConfig,
  onChangeSatisfyingConfig,
  memeConfig,
  onChangeMemeConfig,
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
  onClipsChanged,
  onOpenSettings,
  onNotify,
}: CreateViewProps) {
  const [showMobilePreview, setShowMobilePreview] = useState(false);
  const [showFactoryModal, setShowFactoryModal] = useState(false);
  const [modeCategory, setModeCategory] = useState<ModeCategory>("all");
  const [elapsedSec, setElapsedSec] = useState(0);

  useEffect(() => {
    if (!isGenerating) {
      setElapsedSec(0);
      return;
    }
    const start = Date.now();
    const t = window.setInterval(() => {
      setElapsedSec(Math.floor((Date.now() - start) / 1000));
    }, 1000);
    return () => window.clearInterval(t);
  }, [isGenerating]);

  const activeModeMeta = useMemo(
    () => STUDIO_MODES.find((m) => m.id === montageMode) || STUDIO_MODES[0],
    [montageMode]
  );

  const visibleModes = useMemo(
    () =>
      modeCategory === "all"
        ? STUDIO_MODES
        : STUDIO_MODES.filter((m) => m.category === modeCategory),
    [modeCategory]
  );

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
      ) &&
      (editCoreConfig.musicStyle !== "youtube_sound" ||
        Boolean(extractYoutubeId(editCoreConfig.musicYoutubeUrl))),
    [
      editCoreConfig.youtubeUrls,
      editCoreConfig.musicStyle,
      editCoreConfig.musicYoutubeUrl,
    ]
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

  const satisfyingReady =
    satisfyingConfig.musicStyle !== "youtube_sound" ||
    Boolean(extractYoutubeId(satisfyingConfig.musicYoutubeUrl));

  const reportageReady =
    Boolean(extractYoutubeId(reportageConfig.youtubeUrl)) &&
    (reportageConfig.retentionBg !== "custom_url" ||
      Boolean(extractYoutubeId(reportageConfig.retentionBgUrl))) &&
    (reportageConfig.arcMode !== "topic_focus" ||
      Boolean(reportageConfig.focusTopic.trim()));

  const sportHighlightsReady =
    Boolean(extractYoutubeId(sportHighlightsConfig.youtubeUrl)) &&
    (sportHighlightsConfig.retentionBg !== "custom_url" ||
      Boolean(extractYoutubeId(sportHighlightsConfig.retentionBgUrl))) &&
    (sportHighlightsConfig.selectionMode !== "moment_focus" ||
      Boolean(sportHighlightsConfig.focusMoment.trim()));

  const sportBadgePrefix =
    sportHighlightsConfig.sport === "boxing"
      ? "BOXE"
      : sportHighlightsConfig.sport === "football"
      ? "FOOT"
      : sportHighlightsConfig.sport === "mma"
      ? "MMA"
      : sportHighlightsConfig.sport === "basketball"
      ? "NBA"
      : "SPORT";

  const memeReady =
    Boolean(memeConfig.captionText.trim()) &&
    (memeConfig.autoFindMedia ||
      Boolean(memeConfig.media1Id) ||
      Boolean(extractYoutubeId(memeConfig.youtubeUrl1))) &&
    (!memeConfig.youtubeUrl2.trim() ||
      Boolean(extractYoutubeId(memeConfig.youtubeUrl2))) &&
    (!memeConfig.musicYoutubeUrl.trim() ||
      Boolean(extractYoutubeId(memeConfig.musicYoutubeUrl)));

  const canGenerate =
    montageMode === "best_moments"
      ? Boolean(youtubeId) && retentionUrlOk
      : montageMode === "reportage_series"
      ? reportageReady
      : montageMode === "sport_highlights"
      ? sportHighlightsReady
      : montageMode === "edit_core"
      ? editCoreReady
      : montageMode === "satisfying_ball"
      ? satisfyingReady
      : montageMode === "meme_pov"
      ? memeReady
      : montageMode === "story_voiceover"
      ? storyReady
      : montageMode === "motion_2d"
      ? moraleReady
      : Boolean(breakdownYoutubeId);

  const ctaLabel =
    montageMode === "best_moments"
      ? `Générer ${config.clipCount} clip${config.clipCount > 1 ? "s" : ""} 9:16`
      : montageMode === "reportage_series"
      ? `Découper ${reportageConfig.partCount} Parties (~${reportageConfig.partDuration}s)`
      : montageMode === "sport_highlights"
      ? `Extraire ${sportHighlightsConfig.partCount} Highlights ${sportBadgePrefix}`
      : montageMode === "edit_core"
      ? `Créer l'Edit / Core (${editCoreConfig.clipCount} plans • ${editCoreConfig.targetDuration}s)`
      : montageMode === "satisfying_ball"
      ? `Créer la Spirale (${satisfyingConfig.ringCount} • ${satisfyingConfig.targetDuration}s)`
      : montageMode === "meme_pov"
      ? `Créer le Mème POV (${memeConfig.targetDuration}s)`
      : montageMode === "story_voiceover"
      ? `Créer l'Histoire IA (${storyConfig.targetDuration}s)`
      : montageMode === "motion_2d"
      ? `Créer la Morale 2D (${moraleConfig.targetDuration}s)`
      : `Décrypter le Clip (${breakdownConfig.targetDuration}s)`;

  const previewProps = {
    config,
    montageMode,
    overrideYoutubeUrl:
      montageMode === "reportage_series"
        ? reportageConfig.youtubeUrl
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.youtubeUrl
        : montageMode === "edit_core"
        ? editCorePrimaryUrl
        : montageMode === "music_breakdown"
        ? breakdownConfig.youtubeUrl
        : montageMode === "story_voiceover"
        ? storyConfig.youtubeUrl
        : montageMode === "motion_2d"
        ? moraleConfig.youtubeUrl
        : config.youtubeUrl,
    overrideTitle:
      montageMode === "reportage_series"
        ? reportageConfig.seriesTitle || undefined
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.matchTitle || undefined
        : montageMode === "edit_core"
        ? editCoreConfig.coreTitle || undefined
        : montageMode === "story_voiceover"
        ? storyConfig.topic
        : montageMode === "motion_2d"
        ? moraleConfig.topic
        : undefined,
    overrideWatermark:
      montageMode === "reportage_series"
        ? reportageConfig.watermarkText
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.watermarkText
        : montageMode === "edit_core"
        ? editCoreConfig.watermarkText
        : montageMode === "satisfying_ball"
        ? satisfyingConfig.watermarkText
        : montageMode === "meme_pov"
        ? memeConfig.watermarkText
        : montageMode === "story_voiceover"
        ? storyConfig.watermarkText
        : montageMode === "motion_2d"
        ? moraleConfig.watermarkText
        : montageMode === "music_breakdown"
        ? breakdownConfig.watermarkText
        : config.watermarkText,
    overrideDuration:
      montageMode === "reportage_series"
        ? reportageConfig.partDuration
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.partDuration
        : montageMode === "edit_core"
        ? editCoreConfig.targetDuration
        : montageMode === "satisfying_ball"
        ? satisfyingConfig.targetDuration
        : montageMode === "meme_pov"
        ? memeConfig.targetDuration
        : montageMode === "story_voiceover"
        ? storyConfig.targetDuration
        : montageMode === "motion_2d"
        ? moraleConfig.targetDuration
        : montageMode === "music_breakdown"
        ? breakdownConfig.targetDuration
        : undefined,
    overrideFramingMode:
      montageMode === "reportage_series"
        ? reportageConfig.framingMode
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.framingMode
        : undefined,
    overrideCaptionStyle:
      montageMode === "reportage_series"
        ? reportageConfig.captionStyle
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.captionStyle
        : undefined,
    hideTitle:
      (montageMode === "edit_core" && !editCoreConfig.showTitle) ||
      (montageMode === "reportage_series" &&
        reportageConfig.titleOverlayMode === "none") ||
      (montageMode === "sport_highlights" &&
        sportHighlightsConfig.titleOverlayMode === "none"),
    showCinemaBars: montageMode === "edit_core" && editCoreConfig.cinemaBars,
    satisfyingCount: satisfyingConfig.ringCount,
    satisfyingReveal: satisfyingConfig.revealText || "DEVINE LE SON ?",
    reportagePartCount:
      montageMode === "sport_highlights"
        ? sportHighlightsConfig.partCount
        : reportageConfig.partCount,
    reportageShowPartBadge:
      montageMode === "sport_highlights"
        ? sportHighlightsConfig.showPartBadge
        : reportageConfig.showPartBadge,
    reportageShowNextCta:
      montageMode === "sport_highlights"
        ? sportHighlightsConfig.showNextPartCta
        : reportageConfig.showNextPartCta,
    sportBadgePrefix,
    showProgressBar:
      montageMode === "reportage_series"
        ? reportageConfig.progressBar
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.progressBar
        : montageMode === "best_moments"
        ? config.progressBar
        : false,
    showFollowCta:
      montageMode === "reportage_series"
        ? reportageConfig.followCta
        : montageMode === "sport_highlights"
        ? sportHighlightsConfig.followCta
        : montageMode === "best_moments"
        ? config.followCta
        : false,
    memeConfig,
    satisfyingConfig,
    bestVisualLook: config.visualLook,
    reportageVisualStyle: reportageConfig.visualStyle,
    sportVisualStyle: sportHighlightsConfig.visualStyle,
    editCoreColorGrade: editCoreConfig.colorGrade,
    storyAnimationStyle: storyConfig.animationStyle,
    moraleVisualStyle: moraleConfig.visualStyle,
    breakdownVisualTheme: breakdownConfig.visualTheme,
  };

  const renderGenerateButton = () => {
    const prog = activeJob ? Math.round(activeJob.progress) : 0;
    const stages = [
      { label: "Script IA", min: 5, done: prog >= 28 },
      { label: "Audio", min: 28, done: prog >= 55 },
      { label: "Rendu 9:16", min: 55, done: prog >= 85 },
      { label: "Export MP4", min: 85, done: prog >= 99 },
    ];
    const mins = Math.floor(elapsedSec / 60);
    const secs = (elapsedSec % 60).toString().padStart(2, "0");

    return (
      <div className="space-y-3">
        {activeJob && isGenerating && (
          <div className="rounded-2xl border border-pulse-cyan/30 bg-[#0A0D14] p-3.5 shadow-neonCyan">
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
              <div className="shrink-0 text-right">
                <p className="font-mono text-sm font-bold tabular-nums text-pulse-cyan">
                  {prog}%
                </p>
                <p className="font-mono text-[10px] text-zinc-500">
                  {mins}:{secs}
                </p>
              </div>
            </div>

            <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/[0.08]">
              <div
                className="h-full rounded-full bg-gradient-to-r from-pulse-pink to-pulse-cyan transition-all duration-500"
                style={{ width: `${Math.max(6, prog)}%` }}
              />
            </div>

            <div className="mt-2.5 grid grid-cols-4 gap-1">
              {stages.map((st) => {
                const active = prog >= st.min && !st.done;
                return (
                  <div
                    key={st.label}
                    className={`flex items-center justify-center gap-1 rounded-lg px-1.5 py-1 text-[9px] font-semibold transition ${
                      st.done
                        ? "bg-emerald-500/15 text-emerald-300"
                        : active
                        ? "bg-pulse-cyan/15 text-pulse-cyan ring-1 ring-pulse-cyan/30"
                        : "bg-white/[0.03] text-zinc-500"
                    }`}
                  >
                    {st.done && <CheckCircle2 className="h-2.5 w-2.5 shrink-0" />}
                    <span className="truncate">{st.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <button
          type="button"
          disabled={!canGenerate || isGenerating}
          onClick={onGenerate}
          className="btn-tiktok flex w-full items-center justify-center gap-2 rounded-2xl px-5 py-3.5 text-[14px] font-bold tracking-tight text-white disabled:cursor-not-allowed disabled:opacity-35"
        >
          {isGenerating ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Production en cours ({prog}%)...
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4" />
              {ctaLabel}
            </>
          )}
        </button>

        {!isBackendOnline && (
          <p className="text-center text-[11px] leading-relaxed text-zinc-500">
            Mode Démo actif. Connecte le serveur dans{" "}
            <span className="font-medium text-zinc-300">Moteur &amp; App</span>{" "}
            pour exporter les vrais MP4 9:16.
          </p>
        )}
      </div>
    );
  };

  const ActiveIcon = activeModeMeta.icon;

  return (
    <div className="space-y-6">
      {/* Studio Top Bar */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-2xl font-extrabold tracking-tight text-white lg:text-[26px]">
              Studio Créatif
            </h2>
            <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-zinc-400">
              9 formats entraînés
            </span>
          </div>
          <p className="mt-1 text-xs text-zinc-400 lg:text-[13px]">
            Choisis ton format viral, ajuste le style visuel et lance le rendu
            9:16 haute définition.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {isBackendOnline && (
            <button
              type="button"
              onClick={() => setShowFactoryModal(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/20 active:scale-95"
            >
              <Factory className="h-3.5 w-3.5" />
              Usine Auto → Drive
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowMobilePreview((v) => !v)}
            className="flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.05] px-3.5 py-2 text-xs font-semibold text-zinc-100 transition hover:bg-white/10 active:scale-95 lg:hidden"
          >
            <Eye className="h-3.5 w-3.5 text-pulse-cyan" />
            {showMobilePreview ? "Masquer" : "Aperçu 9:16"}
          </button>
        </div>
      </div>

      {showFactoryModal && (
        <FactoryQueueModal
          onClose={() => setShowFactoryModal(false)}
          onClipsChanged={onClipsChanged}
          onOpenSettings={onOpenSettings}
          onNotify={onNotify}
        />
      )}

      {/* Collapsible Live iPhone 18 Pro Preview on Mobile */}
      {showMobilePreview && (
        <div className="studio-card rounded-3xl p-4 lg:hidden">
          <LivePhonePreview {...previewProps} compact />
        </div>
      )}

      {/* ARCHITECTURAL 9-MODE STUDIO MATRIX */}
      <section className="studio-card rounded-3xl p-3.5 sm:p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 px-1">
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500">
              Format de montage
            </span>
            <span className="hidden h-1 w-1 rounded-full bg-zinc-700 sm:inline-block" />
            <span className="hidden text-xs font-medium text-zinc-300 sm:inline-flex sm:items-center sm:gap-1.5">
              <ActiveIcon className="h-3.5 w-3.5 text-pulse-pink" />
              {activeModeMeta.title}
            </span>
          </div>

          {/* Sleek Category Filter Segmented Control */}
          <div className="no-scrollbar flex w-full items-center justify-between gap-1 overflow-x-auto rounded-xl border border-white/[0.06] bg-black/40 p-1 sm:w-auto sm:justify-start">
            {MODE_CATEGORIES.map((cat) => {
              const selected = modeCategory === cat.id;
              return (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => setModeCategory(cat.id)}
                  className={`flex-1 shrink-0 rounded-lg px-2 py-1 text-center text-[10.5px] font-semibold transition sm:flex-none sm:px-2.5 sm:text-[11px] ${
                    selected
                      ? "bg-white/[0.11] text-white shadow-sm"
                      : "text-zinc-500 hover:text-zinc-200"
                  }`}
                >
                  {cat.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Balanced 3x3 Matrix (zero orphan cards) */}
        <div className="grid grid-cols-3 gap-2">
          {visibleModes.map((mode) => {
            const Icon = mode.icon;
            const active = montageMode === mode.id;
            return (
              <button
                key={mode.id}
                type="button"
                onClick={() => onChangeMontageMode(mode.id)}
                className={`group relative flex flex-col items-start gap-2 rounded-2xl border p-2.5 text-left transition-all duration-150 active:scale-[0.985] sm:flex-row sm:items-center sm:gap-3 sm:p-3 ${
                  active
                    ? "border-pulse-pink/55 bg-white/[0.075] shadow-[inset_0_1px_0_rgba(255,255,255,0.12)] ring-1 ring-pulse-pink/25"
                    : "border-white/[0.06] bg-white/[0.02] hover:border-white/[0.14] hover:bg-white/[0.045]"
                }`}
              >
                <div
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl transition-colors sm:h-9 sm:w-9 ${
                    active
                      ? "bg-pulse-pink text-white shadow-neonPink"
                      : "bg-white/[0.05] text-zinc-400 group-hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                </div>

                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-1.5">
                    <span className="truncate text-[11px] font-bold leading-tight text-white sm:text-[13px]">
                      <span className="sm:hidden">{mode.shortTitle}</span>
                      <span className="hidden sm:inline">{mode.title}</span>
                    </span>
                    <span
                      className={`hidden shrink-0 rounded-md px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wide xl:inline-block ${
                        active
                          ? "bg-pulse-pink/20 text-rose-200"
                          : "bg-white/[0.05] text-zinc-500"
                      }`}
                    >
                      {mode.badge}
                    </span>
                  </div>
                  <p className="mt-0.5 hidden truncate text-[11px] text-zinc-400 sm:block">
                    {mode.subtitle}
                  </p>
                </div>
              </button>
            );
          })}
        </div>

        {/* 1-Click Pro Creator Presets Rail (for Best Moments mode) */}
        {montageMode === "best_moments" && (
          <div className="mt-3 border-t border-white/[0.06] pt-3">
            <div className="no-scrollbar flex snap-x snap-mandatory items-center gap-2 overflow-x-auto pb-0.5">
              <span className="shrink-0 font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                Presets :
              </span>
              {CREATOR_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => onChangeConfig({ ...config, ...preset.patch })}
                  className="flex shrink-0 snap-start items-center gap-2 rounded-xl border border-white/[0.08] bg-black/35 px-3 py-1.5 text-left transition hover:border-white/20 hover:bg-white/[0.06] active:scale-95"
                >
                  <Zap className="h-3 w-3 text-pulse-cyan" />
                  <span className="text-xs font-semibold text-zinc-100">
                    {preset.label}
                  </span>
                  <span className="hidden text-[10px] text-zinc-500 sm:inline">
                    • {preset.badge}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Responsive 2-Column Desktop Studio / Single-Column iPhone 18 Pro */}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* LEFT COLUMN: Controls (8 cols on Desktop) */}
        <div className="space-y-5 lg:col-span-7 xl:col-span-8">
          {montageMode === "reportage_series" && (
            <ReportageSeriesPanel
              config={reportageConfig}
              onChange={onChangeReportageConfig}
            />
          )}

          {montageMode === "sport_highlights" && (
            <SportHighlightsPanel
              config={sportHighlightsConfig}
              onChange={onChangeSportHighlightsConfig}
              isBackendOnline={isBackendOnline}
              onNotify={onNotify}
            />
          )}

          {montageMode === "edit_core" && (
            <EditCorePanel
              config={editCoreConfig}
              onChange={onChangeEditCoreConfig}
            />
          )}

          {montageMode === "satisfying_ball" && (
            <SatisfyingStudioPanel
              config={satisfyingConfig}
              onChange={onChangeSatisfyingConfig}
            />
          )}

          {montageMode === "meme_pov" && (
            <MemePovPanel
              config={memeConfig}
              onChange={onChangeMemeConfig}
              isBackendOnline={isBackendOnline}
              onNotify={onNotify}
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

          {(montageMode === "story_voiceover" ||
            montageMode === "motion_2d") && (
            <BatchSeriesPanel
              mode={montageMode}
              storyConfig={storyConfig}
              moraleConfig={moraleConfig}
              isGenerating={isGenerating}
              isBackendOnline={isBackendOnline}
              onStartSeries={onStartSeries}
            />
          )}

          {montageMode === "music_breakdown" && (
            <MusicBreakdownPanel
              config={breakdownConfig}
              onChange={onChangeBreakdownConfig}
            />
          )}

          {montageMode === "best_moments" && (
            <BestMomentsPanel
              config={config}
              onChange={onChangeConfig}
              youtubeId={youtubeId}
              onOpenTrends={onOpenTrends}
            />
          )}

          {/* Mobile CTA (visible on iPhone / tablet only) */}
          <div className="pb-2 lg:hidden">{renderGenerateButton()}</div>
        </div>

        {/* RIGHT COLUMN: Sticky Live iPhone 18 Pro Studio Monitor + CTA (Desktop only) */}
        <aside className="hidden lg:sticky lg:top-6 lg:col-span-5 lg:block xl:col-span-4">
          <div className="studio-card space-y-5 rounded-3xl p-5">
            <LivePhonePreview {...previewProps} />
            <div className="border-t border-white/[0.07] pt-4">
              {renderGenerateButton()}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
