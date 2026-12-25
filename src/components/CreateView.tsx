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

const STUDIO_MODES = [
  {
    id: "best_moments" as const,
    title: "Meilleurs Moments",
    subtitle: "Lien YouTube → Clips 9:16",
    icon: Scissors,
    badge: "Auto-Cut IA",
  },
  {
    id: "reportage_series" as const,
    title: "Série Reportage",
    subtitle: "Docu → Partie 1, 2, 3, 4, 5",
    icon: Layers,
    badge: "Série 1→5 🔥",
  },
  {
    id: "sport_highlights" as const,
    title: "Highlights Sport",
    subtitle: "Boxe, Foot, MMA → Clips 1→5",
    icon: Trophy,
    badge: "Veille 🥊⚽",
  },
  {
    id: "edit_core" as const,
    title: "Edit / Core",
    subtitle: "Maes Core, Velocity, Beat-Drop",
    icon: Film,
    badge: "Beat-Sync ✨",
  },
  {
    id: "satisfying_ball" as const,
    title: "Balle Satisfaisante",
    subtitle: "Spirale Néon 1500 → ?",
    icon: Orbit,
    badge: "Viral ASMR",
  },
  {
    id: "meme_pov" as const,
    title: "Mème POV / Drôle",
    subtitle: "Phrase + Photo/Vidéo Drop",
    icon: Laugh,
    badge: "Humour 💀",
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
    (!memeConfig.youtubeUrl2.trim() || Boolean(extractYoutubeId(memeConfig.youtubeUrl2))) &&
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
      ? `Générer ${config.clipCount} clip${config.clipCount > 1 ? "s" : ""} Pour Toi`
      : montageMode === "reportage_series"
      ? `Découper en ${reportageConfig.partCount} Parties (1 → ${reportageConfig.partCount} • ~${reportageConfig.partDuration}s)`
      : montageMode === "sport_highlights"
      ? `Extraire ${sportHighlightsConfig.partCount} Highlights ${sportBadgePrefix} (1 → ${sportHighlightsConfig.partCount} • ~${sportHighlightsConfig.partDuration}s)`
      : montageMode === "edit_core"
      ? `Créer l'Edit / Core (${editCoreConfig.clipCount} plans • ~${editCoreConfig.targetDuration}s)`
      : montageMode === "satisfying_ball"
      ? `Créer la Spirale (${satisfyingConfig.ringCount} anneaux • ${satisfyingConfig.targetDuration}s)`
      : montageMode === "meme_pov"
      ? `Créer le Mème POV (${memeConfig.targetDuration}s)`
      : montageMode === "story_voiceover"
      ? `Créer l'Histoire Animée (${storyConfig.targetDuration}s)`
      : montageMode === "motion_2d"
      ? `Créer l'Animation 2D Morale (${moraleConfig.targetDuration}s)`
      : `Décrypter le Clip Musical (${breakdownConfig.targetDuration}s)`;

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
  };

  const renderGenerateButton = () => {
    const prog = activeJob ? Math.round(activeJob.progress) : 0;
    const stages = [
      { label: "Script IA", min: 5, done: prog >= 28 },
      { label: "Audio / Voix", min: 28, done: prog >= 55 },
      { label: "Visuels 9:16", min: 55, done: prog >= 85 },
      { label: "Export MP4", min: 85, done: prog >= 99 },
    ];
    const mins = Math.floor(elapsedSec / 60);
    const secs = (elapsedSec % 60).toString().padStart(2, "0");

    return (
      <div className="space-y-2.5">
        {activeJob && isGenerating && (
          <div className="rounded-2xl border border-pulse-cyan/45 bg-gradient-to-br from-pulse-cyan/10 via-[#10101A] to-pulse-pink/10 p-3.5 shadow-neonCyan">
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2.5">
                <Loader2 className="h-4 w-4 shrink-0 animate-spin text-pulse-cyan" />
                <div className="min-w-0">
                  <p className="truncate text-xs font-extrabold text-white">
                    {activeJob.stepLabel}
                  </p>
                  <p className="truncate text-[11px] text-zinc-400">
                    {activeJob.sourceTitle || "Traitement IA + mixage audio..."}
                  </p>
                </div>
              </div>
              <div className="shrink-0 text-right">
                <p className="text-sm font-black tabular-nums text-pulse-cyan">
                  {prog}%
                </p>
                <p className="font-mono text-[10px] text-zinc-400">
                  {mins}:{secs}
                </p>
              </div>
            </div>

            <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-black/60 p-0.5">
              <div
                className="h-full rounded-full bg-gradient-to-r from-pulse-pink via-pulse-violet to-pulse-cyan transition-all duration-500"
                style={{ width: `${Math.max(6, prog)}%` }}
              />
            </div>

            <div className="mt-2.5 grid grid-cols-4 gap-1">
              {stages.map((st) => {
                const active = prog >= st.min && !st.done;
                return (
                  <div
                    key={st.label}
                    className={`flex items-center justify-center gap-1 rounded-lg px-1.5 py-1 text-[9px] font-bold transition ${
                      st.done
                        ? "bg-emerald-500/20 text-emerald-300"
                        : active
                        ? "bg-pulse-cyan/20 text-pulse-cyan ring-1 ring-pulse-cyan/40"
                        : "bg-black/40 text-zinc-500"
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
          className="btn-tiktok flex w-full items-center justify-center gap-2.5 rounded-2xl px-5 py-4 text-[15px] font-extrabold tracking-tight text-white shadow-neonPink disabled:cursor-not-allowed disabled:opacity-40"
        >
          {isGenerating ? (
            <>
              <Loader2 className="h-5 w-5 animate-spin" />
              Production vidéo en cours ({prog}%)...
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
  };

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

        <div className="flex items-center gap-2">
          {isBackendOnline && (
            <button
              type="button"
              onClick={() => setShowFactoryModal(true)}
              className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-xs font-extrabold text-emerald-300 transition hover:bg-emerald-500/25 active:scale-95"
            >
              <Factory className="h-3.5 w-3.5" />
              Usine Auto → Drive
            </button>
          )}
          <button
            type="button"
            onClick={() => setShowMobilePreview((v) => !v)}
            className="flex items-center gap-1.5 rounded-full border border-white/15 bg-white/[0.06] px-3.5 py-2 text-xs font-semibold text-white transition active:scale-95 lg:hidden"
          >
            <Eye className="h-3.5 w-3.5 text-pulse-cyan" />
            {showMobilePreview ? "Masquer aperçu" : "Aperçu 9:16"}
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

      {/* 7-MODE PRO STUDIO SWITCHER */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4">
        {STUDIO_MODES.map((mode) => {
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
                  <span className="text-xs font-black leading-tight text-white sm:text-sm">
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

          {(montageMode === "story_voiceover" || montageMode === "motion_2d") && (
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

        {/* RIGHT COLUMN: Sticky Live iPhone 18 Pro Studio Preview + CTA (Desktop only) */}
        <aside className="hidden lg:sticky lg:top-6 lg:col-span-5 lg:block xl:col-span-4">
          <div className="studio-card space-y-5 rounded-3xl p-5">
            <LivePhonePreview {...previewProps} />
            <div className="border-t border-white/[0.08] pt-4">
              {renderGenerateButton()}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
