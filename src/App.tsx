import { useCallback, useEffect, useRef, useState } from "react";
import { Sparkles, WifiOff, X } from "lucide-react";
import { BottomNav } from "@/components/BottomNav";
import { ClipsView } from "@/components/ClipsView";
import { CreateView } from "@/components/CreateView";
import { IphoneInstallBanner } from "@/components/IphoneInstallBanner";
import { LegalPage } from "@/components/LegalPage";
import { ScheduleView } from "@/components/ScheduleView";
import { SettingsView } from "@/components/SettingsView";
import { SidebarNav } from "@/components/SidebarNav";
import { TrendsView } from "@/components/TrendsView";
import { buildDemoClips, DURATION_PRESETS } from "@/data/demoData";
import {
  checkBackendHealth,
  deleteServerClip,
  editServerClip,
  fetchScheduleState,
  fetchServerClips,
  getJobStatus,
  scheduleClipOnServer,
  startClipJob,
  startEditCoreJob,
  startMemePovJob,
  startMoraleJob,
  startMusicBreakdownJob,
  startReportageSeriesJob,
  startSatisfyingJob,
  startSeriesJob,
  startSportHighlightsJob,
  startStoryJob,
} from "@/lib/api";
import {
  AppTab,
  BackendHealth,
  ClipGenerationConfig,
  ClipItem,
  DurationPreset,
  EditClipPayload,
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

const STORAGE_KEY_CLIPS = "clippulse_saved_clips_v1";

const DEFAULT_CONFIG: ClipGenerationConfig = {
  youtubeUrl: "",
  durationPreset: "30",
  minDuration: 25,
  maxDuration: 35,
  clipCount: 3,
  captionStyle: "luxury_white",
  visualLook: "auto",
  framingMode: "auto_9_16",
  pacingSpeed: 1.05,
  addHookBanner: true,
  titleOverlayMode: "hook_3s",
  watermarkText: "@clip.rd54",
  autoZoom: true,
  enhanceAudio: true,
  targetPlatform: "tiktok",
  musicPreset: "auto_ai",
  musicVolume: 0.22,
  musicAutoDuck: true,
  addSfxHook: true,
  faceTracking: true,
  activeSpeaker: true,
  removeSilences: true,
  useWhisper: false,
  subtitleEmojis: true,
  autoBroll: false,
  seamlessLoop: false,
  progressBar: false,
  followCta: false,
  retentionBg: "none",
  retentionBgUrl: "",
};

const DEFAULT_STORY_CONFIG: StoryGenerationConfig = {
  sourceMode: "suggested",
  topic: "Chaque nuit, ce prisonnier s'évade de sa cellule... pour rentrer dormir avant l'aube",
  urlAngle: "",
  youtubeUrl: "",
  targetDuration: 55,
  voiceKey: "henri",
  animationStyle: "cartoon_2d",
  captionStyle: "hormozi",
  musicPreset: "suspense_story",
  musicVolume: 0.22,
  musicAutoDuck: true,
  addSfxHook: true,
  pacingSpeed: 1.05,
  titleOverlayMode: "none",
  watermarkText: "@clip.rd54",
};

const DEFAULT_BREAKDOWN_CONFIG: MusicBreakdownConfig = {
  youtubeUrl: "",
  angle: "all_secrets",
  customFocus: "",
  targetDuration: 90,
  voiceKey: "henri",
  audioMode: "original_clip_audio",
  visualTheme: "auto",
  includeSubscribeCta: true,
  musicPreset: "luxury_trap",
  musicVolume: 0.2,
  captionStyle: "hormozi",
  pacingSpeed: 1.05,
  titleOverlayMode: "full_video",
  watermarkText: "@clip.rd54",
};

const DEFAULT_MORALE_CONFIG: MoraleGenerationConfig = {
  sourceMode: "suggested",
  topic: "Le robot aspirateur carré et le rond : pourquoi la perfection n'existe pas",
  youtubeUrl: "",
  targetDuration: 50,
  voiceKey: "henri",
  visualStyle: "morale_cachee",
  musicPreset: "suspense_story",
  musicVolume: 0.18,
  musicAutoDuck: true,
  pacingSpeed: 1.0,
  watermarkText: "@clip.rd54",
};

const DEFAULT_EDIT_CORE_CONFIG: EditCoreConfig = {
  youtubeUrls: [""],
  vibe: "nostalgie_core",
  coreTitle: "",
  targetDuration: 28,
  clipCount: 12,
  colorGrade: "auto",
  musicStyle: "slowed_reverb",
  musicYoutubeUrl: "",
  audioMix: "edit_drop",
  musicVolume: 0.48,
  captionStyle: "minimal",
  faceTracking: true,
  beatFlash: true,
  velocityEffects: true,
  cinemaBars: false,
  showTitle: true,
  transitionSfx: false,
  watermarkText: "@clip.rd54",
};

const DEFAULT_SATISFYING_CONFIG: SatisfyingConfig = {
  ringCount: 1500,
  targetDuration: 30,
  palette: "lecomparo",
  spiralStyle: "zigzag_vortex",
  revealSymbol: "?",
  revealText: "",
  hookText: "",
  musicStyle: "youtube_sound",
  musicYoutubeUrl: "",
  audioStartSec: -1,
  audioGateEffect: true,
  bounceSfx: false,
  watermarkText: "@clip.rd",
};

const DEFAULT_MEME_CONFIG: MemePovConfig = {
  captionText: "ta eu le malheur de reveiller ta mere en plein milieu de la nuit",
  autoFindMedia: true,
  autoMediaKind: "image",
  media1Id: "",
  media1Name: "",
  media1Kind: "",
  media1PreviewUrl: "",
  media2Id: "",
  media2Name: "",
  media2Kind: "",
  media2PreviewUrl: "",
  youtubeUrl1: "",
  youtubeStart1: 0,
  youtubeUrl2: "",
  youtubeStart2: 0,
  effectStyle: "split_reaction",
  textPosition: "center",
  textStyle: "tiktok_classic",
  targetDuration: 8,
  dropRatio: 0.42,
  redRageFilter: true,
  bassBoostDrop: true,
  musicPreset: "phonk_drive",
  musicYoutubeUrl: "",
  audioStartSec: 0,
  musicVolume: 0.75,
  watermarkText: "@clip.rd54",
};

const DEFAULT_REPORTAGE_CONFIG: ReportageSeriesConfig = {
  youtubeUrl: "",
  partCount: 5,
  partDuration: 60,
  arcMode: "auto_ai",
  focusTopic: "",
  startTimeInput: "10:00",
  seriesTitle: "",
  visualStyle: "viral_white_card",
  captionStyle: "hormozi",
  framingMode: "blur_cinema",
  pacingSpeed: 1.0,
  titleOverlayMode: "full_video",
  showPartBadge: true,
  showNextPartCta: true,
  watermarkText: "@clip.rd54",
  enhanceAudio: true,
  faceTracking: true,
  activeSpeaker: true,
  removeSilences: false,
  useWhisper: false,
  subtitleEmojis: true,
  autoBroll: false,
  seamlessLoop: false,
  progressBar: false,
  followCta: false,
  musicPreset: "none",
  musicVolume: 0.14,
  musicAutoDuck: true,
  retentionBg: "none",
  retentionBgUrl: "",
  autoSchedule: false,
};

const DEFAULT_SPORT_HIGHLIGHTS_CONFIG: SportHighlightsConfig = {
  youtubeUrl: "",
  sport: "boxing",
  partCount: 5,
  partDuration: 35,
  selectionMode: "action_peaks",
  focusMoment: "",
  startTimeInput: "05:00",
  matchTitle: "",
  visualStyle: "square_cinema",
  captionStyle: "none",
  framingMode: "blur_cinema",
  pacingSpeed: 1.0,
  titleOverlayMode: "hook_3s",
  showPartBadge: false,
  showNextPartCta: false,
  watermarkText: "@clip.rd54",
  enhanceAudio: true,
  faceTracking: true,
  activeSpeaker: false,
  removeSilences: false,
  useWhisper: false,
  subtitleEmojis: true,
  progressBar: false,
  followCta: false,
  musicPreset: "none",
  musicVolume: 0.14,
  musicAutoDuck: true,
  retentionBg: "none",
  retentionBgUrl: "",
  autoSchedule: false,
};

export default function App() {
  const [routePath, setRoutePath] = useState<string>(() =>
    window.location.pathname.replace(/\/+$/, "") || "/"
  );
  const [activeTab, setActiveTab] = useState<AppTab>("create");
  const [montageMode, setMontageMode] = useState<MontageMode>("best_moments");
  const [config, setConfig] = useState<ClipGenerationConfig>(DEFAULT_CONFIG);
  const [reportageConfig, setReportageConfig] = useState<ReportageSeriesConfig>(
    DEFAULT_REPORTAGE_CONFIG
  );
  const [sportHighlightsConfig, setSportHighlightsConfig] =
    useState<SportHighlightsConfig>(DEFAULT_SPORT_HIGHLIGHTS_CONFIG);
  const [editCoreConfig, setEditCoreConfig] = useState<EditCoreConfig>(
    DEFAULT_EDIT_CORE_CONFIG
  );
  const [satisfyingConfig, setSatisfyingConfig] = useState<SatisfyingConfig>(
    DEFAULT_SATISFYING_CONFIG
  );
  const [memeConfig, setMemeConfig] = useState<MemePovConfig>(
    DEFAULT_MEME_CONFIG
  );
  const [storyConfig, setStoryConfig] = useState<StoryGenerationConfig>(
    DEFAULT_STORY_CONFIG
  );
  const [breakdownConfig, setBreakdownConfig] = useState<MusicBreakdownConfig>(
    DEFAULT_BREAKDOWN_CONFIG
  );
  const [moraleConfig, setMoraleConfig] = useState<MoraleGenerationConfig>(
    DEFAULT_MORALE_CONFIG
  );
  const [clips, setClips] = useState<ClipItem[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY_CLIPS);
      if (!saved) return [];
      const parsed = JSON.parse(saved);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  });
  const [health, setHealth] = useState<BackendHealth>({
    status: "offline",
    ffmpeg: false,
    ytDlp: false,
    aiProvider: "demo",
  });
  const [activeJob, setActiveJob] = useState<JobStatus | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [scheduledCount, setScheduledCount] = useState(0);
  const [toast, setToast] = useState<string | null>(null);

  const toastTimerRef = useRef<number | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const isMountedRef = useRef(true);
  const schedulingIdsRef = useRef<Set<string>>(new Set());

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
      toastTimerRef.current = null;
    }, 3500);
  }, []);

  const mergeUniqueClips = useCallback((incoming: ClipItem[], prev: ClipItem[]) => {
    const incomingIds = new Set(incoming.map((c) => c.id));
    return [...incoming, ...prev.filter((c) => !incomingIds.has(c.id))];
  }, []);

  const syncFromBackend = useCallback(async () => {
    const [remoteClips, schedState] = await Promise.all([
      fetchServerClips(),
      fetchScheduleState(),
    ]);
    if (!isMountedRef.current) return;
    if (schedState) {
      setScheduledCount(
        schedState.items.filter((i) => i.status === "scheduled").length
      );
    }
    if (remoteClips !== null) {
      setClips((prev) => {
        const existingIds = new Set(remoteClips.map((c) => c.id));
        return [
          ...remoteClips,
          ...prev.filter((p) => !existingIds.has(p.id) && p.isDemo),
        ];
      });
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    const onPopState = () => {
      setRoutePath(window.location.pathname.replace(/\/+$/, "") || "/");
    };
    window.addEventListener("popstate", onPopState);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      const tabByKey: Record<string, AppTab> = {
        "1": "create",
        "2": "clips",
        "3": "schedule",
        "4": "trends",
        "5": "settings",
      };
      const next = tabByKey[e.key];
      if (next) {
        setActiveTab(next);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      isMountedRef.current = false;
      window.removeEventListener("popstate", onPopState);
      window.removeEventListener("keydown", onKeyDown);
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
  }, [activeTab]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY_CLIPS, JSON.stringify(clips));
    } catch {
      // Ignore quota / Safari private mode errors
    }
  }, [clips]);

  useEffect(() => {
    checkBackendHealth().then(async (h) => {
      if (!isMountedRef.current) return;
      setHealth(h);
      if (h.status === "ok") {
        await syncFromBackend();
      }
    });
  }, [syncFromBackend]);

  const handleHealthUpdated = useCallback(
    (nextHealth: BackendHealth) => {
      setHealth(nextHealth);
      if (nextHealth.status === "ok") {
        void syncFromBackend();
      }
    },
    [syncFromBackend]
  );

  const runDemoGeneration = async () => {
    setIsGenerating(true);
    const steps: Array<{ progress: number; label: string }> = [
      { progress: 18, label: "Analyse de la source..." },
      { progress: 42, label: "Extraction du rythme & des moments clés..." },
      { progress: 65, label: "Détection IA des scènes les plus virales..." },
      {
        progress: 86,
        label: "Mixage musique de fond + Auto-Ducking voix...",
      },
      { progress: 96, label: "Montage 9:16, hooks & sous-titres TikTok..." },
    ];

    for (const s of steps) {
      if (!isMountedRef.current) return;
      setActiveJob({
        jobId: "demo-job",
        status: "rendering",
        progress: s.progress,
        stepLabel: s.label,
        clips: [],
      });
      await new Promise((r) => setTimeout(r, 420));
    }
    if (!isMountedRef.current) return;

    let generated: ClipItem[];
    if (montageMode === "best_moments") {
      generated = buildDemoClips(config);
    } else if (montageMode === "reportage_series") {
      const n = reportageConfig.partCount;
      const d = reportageConfig.partDuration;
      const sTitle =
        reportageConfig.seriesTitle.trim().toUpperCase() ||
        "ENQUÊTE EXCLUSIVE — PASSAGE CHOC";
      const demoBase = buildDemoClips({
        ...config,
        youtubeUrl: reportageConfig.youtubeUrl,
        clipCount: 1,
        minDuration: d,
        maxDuration: d,
        watermarkText: reportageConfig.watermarkText,
      })[0];
      const nowMs = Date.now();
      generated = Array.from({ length: n }).map((_, idx) => {
        const p = idx + 1;
        return {
          ...demoBase,
          id: `demo-rep-${nowMs}-${p}`,
          title: `Partie ${p}/${n} — ${sTitle}`,
          hookText: sTitle,
          startTime: 420 + idx * d,
          endTime: 420 + (idx + 1) * d,
          duration: d,
          captionText:
            p < n
              ? `Partie ${p}/${n} — ${sTitle}. La suite dans la Partie ${p + 1} 👇`
              : `Partie ${p}/${n} (FIN) — ${sTitle}. Dis-moi ton avis 👇`,
          hashtags: [`#partie${p}`, "#reportage", "#enquete", "#pourtoi", "#fyp"],
          framingMode: reportageConfig.framingMode,
          captionStyle: reportageConfig.captionStyle,
          musicPreset: reportageConfig.musicPreset,
          titleOverlayMode: reportageConfig.titleOverlayMode,
          montageMode: "reportage_series",
          createdAt: new Date(nowMs + (n - idx) * 1000).toISOString(),
        };
      });
    } else if (montageMode === "sport_highlights") {
      const n = sportHighlightsConfig.partCount;
      const d = sportHighlightsConfig.partDuration;
      const spBadge =
        sportHighlightsConfig.sport === "boxing"
          ? "BOXE"
          : sportHighlightsConfig.sport === "football"
          ? "FOOT"
          : sportHighlightsConfig.sport === "mma"
          ? "MMA"
          : sportHighlightsConfig.sport === "basketball"
          ? "NBA"
          : "SPORT";
      const mTitle =
        sportHighlightsConfig.matchTitle.trim().toUpperCase() ||
        "COMBAT / MATCH DE LA VEILLE";
      const demoBase = buildDemoClips({
        ...config,
        youtubeUrl: sportHighlightsConfig.youtubeUrl,
        clipCount: 1,
        minDuration: d,
        maxDuration: d,
        watermarkText: sportHighlightsConfig.watermarkText,
      })[0];
      const nowMs = Date.now();
      generated = Array.from({ length: n }).map((_, idx) => {
        const p = idx + 1;
        return {
          ...demoBase,
          id: `demo-hl-${nowMs}-${p}`,
          title: `${spBadge} ${p}/${n} — ${mTitle}`,
          hookText: `${mTitle} • ACTION ${p}/${n}`,
          startTime: 60 + idx * (d + 35),
          endTime: 60 + idx * (d + 35) + d,
          duration: d,
          captionText:
            p < n
              ? `${spBadge} ${p}/${n} — ${mTitle} ! L'action ${p + 1}/${n} est sur le profil 👇🔥`
              : `${spBadge} ${p}/${n} — ${mTitle} ! Note ce moment sur 10 en commentaire 👇`,
          hashtags: [`#partie${p}`, `#${spBadge.toLowerCase()}`, "#highlights", "#pourtoi", "#fyp"],
          framingMode: sportHighlightsConfig.framingMode,
          captionStyle: sportHighlightsConfig.captionStyle,
          musicPreset: sportHighlightsConfig.musicPreset,
          titleOverlayMode: sportHighlightsConfig.titleOverlayMode,
          montageMode: "sport_highlights",
          createdAt: new Date(nowMs + (n - idx) * 1000).toISOString(),
        };
      });
    } else {
      const modeUrl =
        montageMode === "edit_core"
          ? editCoreConfig.youtubeUrls.find((u) => u.trim()) || ""
          : montageMode === "music_breakdown"
          ? breakdownConfig.youtubeUrl
          : montageMode === "story_voiceover"
          ? storyConfig.youtubeUrl
          : moraleConfig.youtubeUrl;
      const modeTitle =
        montageMode === "edit_core"
          ? editCoreConfig.coreTitle.trim() || "Edit / Core — Aperçu Démo"
          : montageMode === "meme_pov"
          ? memeConfig.captionText.trim() || "Mème POV — Aperçu Démo"
          : montageMode === "story_voiceover"
          ? storyConfig.topic.trim() || "Histoire Animée — Aperçu Démo"
          : montageMode === "motion_2d"
          ? moraleConfig.topic.trim() || "Morale 2D — Aperçu Démo"
          : "Décryptage Clip — Aperçu Démo";
      const modeDur =
        montageMode === "edit_core"
          ? editCoreConfig.targetDuration
          : montageMode === "meme_pov"
          ? memeConfig.targetDuration
          : montageMode === "story_voiceover"
          ? storyConfig.targetDuration
          : montageMode === "motion_2d"
          ? moraleConfig.targetDuration
          : breakdownConfig.targetDuration;
      const modeWm =
        montageMode === "edit_core"
          ? editCoreConfig.watermarkText
          : montageMode === "story_voiceover"
          ? storyConfig.watermarkText
          : montageMode === "motion_2d"
          ? moraleConfig.watermarkText
          : breakdownConfig.watermarkText;
      const base = buildDemoClips({
        ...config,
        youtubeUrl: modeUrl,
        clipCount: 1,
        minDuration: modeDur,
        maxDuration: modeDur,
        watermarkText: modeWm,
      })[0];
      generated = [
        {
          ...base,
          title: modeTitle,
          hookText: modeTitle.slice(0, 48).toUpperCase(),
          duration: modeDur,
          startTime: 0,
          endTime: modeDur,
          montageMode,
        },
      ];
    }

    setClips((prev) => mergeUniqueClips(generated, prev));
    setActiveJob(null);
    setIsGenerating(false);
    setActiveTab("clips");
    showToast(`${generated.length} clip(s) prêts (Mode Démo) !`);
  };

  const handleGenerate = async () => {
    if (isGenerating) return;

    if (health.status !== "ok") {
      await runDemoGeneration();
      return;
    }

    const activeMode = montageMode;
    setIsGenerating(true);
    setActiveJob({
      jobId: "starting",
      status: "queued",
      progress: 5,
      stepLabel: "Lancement du moteur vidéo & audio...",
      clips: [],
    });

    try {
      const { jobId } =
        activeMode === "reportage_series"
          ? await startReportageSeriesJob(reportageConfig)
          : activeMode === "sport_highlights"
          ? await startSportHighlightsJob(sportHighlightsConfig)
          : activeMode === "edit_core"
          ? await startEditCoreJob(editCoreConfig)
          : activeMode === "satisfying_ball"
          ? await startSatisfyingJob(satisfyingConfig)
          : activeMode === "meme_pov"
          ? await startMemePovJob(memeConfig)
          : activeMode === "story_voiceover"
          ? await startStoryJob(storyConfig)
          : activeMode === "motion_2d"
          ? await startMoraleJob(moraleConfig)
          : activeMode === "music_breakdown"
          ? await startMusicBreakdownJob(breakdownConfig)
          : await startClipJob(config);

      let pollErrors = 0;
      const poll = async () => {
        if (!isMountedRef.current) return;
        try {
          const status = await getJobStatus(jobId);
          if (!isMountedRef.current) return;
          pollErrors = 0;
          setActiveJob(status);

          if (status.status === "completed") {
            setClips((prev) => mergeUniqueClips(status.clips, prev));
            setIsGenerating(false);
            setActiveJob(null);
            setActiveTab("clips");
            if (
              (activeMode === "reportage_series" &&
                reportageConfig.autoSchedule) ||
              (activeMode === "sport_highlights" &&
                sportHighlightsConfig.autoSchedule)
            ) {
              void syncFromBackend();
            }
            showToast(
              activeMode === "reportage_series"
                ? `Série Reportage prête : ${status.clips.length} parties (1 → ${status.clips.length}) !`
                : activeMode === "sport_highlights"
                ? `Highlights Sport prêts : ${status.clips.length} actions (1 → ${status.clips.length}) !`
                : activeMode === "edit_core"
                ? "Ton Edit / Core viral est prêt !"
                : activeMode === "satisfying_ball"
                ? "Ta vidéo Balle Satisfaisante est prête !"
                : activeMode === "meme_pov"
                ? "Ton Mème POV viral est prêt !"
                : activeMode === "story_voiceover"
                ? "Ton histoire animée + voix off est prête !"
                : activeMode === "motion_2d"
                ? "Ton animation 2D Morale Cachée est prête !"
                : activeMode === "music_breakdown"
                ? "Ton décryptage visuel du clip est prêt !"
                : `${status.clips.length} clips MP4 9:16 générés !`
            );
            return;
          }

          if (status.status === "failed") {
            setIsGenerating(false);
            setActiveJob(null);
            showToast(status.error || "Erreur lors de la génération.");
            return;
          }

          pollTimerRef.current = window.setTimeout(poll, 1800);
        } catch (pollErr) {
          if (!isMountedRef.current) return;
          const httpStatus = (pollErr as { status?: number })?.status;
          pollErrors += 1;
          if (httpStatus === 404 || pollErrors >= 3) {
            setIsGenerating(false);
            setActiveJob(null);
            showToast(
              httpStatus === 404
                ? "Le moteur vidéo a redémarré pendant le montage. Relance la génération."
                : pollErr instanceof Error
                ? pollErr.message
                : "Connexion perdue avec le serveur vidéo."
            );
            return;
          }
          pollTimerRef.current = window.setTimeout(poll, 2200);
        }
      };

      pollTimerRef.current = window.setTimeout(poll, 1000);
    } catch (err) {
      setIsGenerating(false);
      setActiveJob(null);
      const message = err instanceof Error ? err.message : "Erreur réseau";
      showToast(message);
    }
  };

  const handleStartSeries = async (seriesCfg: SeriesJobConfig) => {
    if (isGenerating) return;
    if (health.status !== "ok") {
      showToast("Connecte le serveur local pour lancer une série multi-épisodes.");
      return;
    }
    setIsGenerating(true);
    setActiveJob({
      jobId: "starting-series",
      status: "queued",
      progress: 5,
      stepLabel: `Planification de ta série (${seriesCfg.episodeCount} épisodes)...`,
      clips: [],
    });
    try {
      const { jobId } = await startSeriesJob(seriesCfg);
      let pollErrors = 0;
      const poll = async () => {
        if (!isMountedRef.current) return;
        try {
          const status = await getJobStatus(jobId);
          if (!isMountedRef.current) return;
          pollErrors = 0;
          setActiveJob(status);
          if (status.status === "completed") {
            setClips((prev) => mergeUniqueClips(status.clips, prev));
            setIsGenerating(false);
            setActiveJob(null);
            if (seriesCfg.autoSchedule) {
              fetchScheduleState().then(
                (st) =>
                  st &&
                  setScheduledCount(
                    st.items.filter((i) => i.status === "scheduled").length
                  )
              );
            }
            setActiveTab(seriesCfg.autoSchedule ? "schedule" : "clips");
            showToast(
              seriesCfg.autoSchedule
                ? `Série de ${status.clips.length} épisodes prête & planifiée (1/jour) !`
                : `Série de ${status.clips.length} épisodes générée !`
            );
            return;
          }
          if (status.status === "failed") {
            setIsGenerating(false);
            setActiveJob(null);
            showToast(status.error || "Échec de la génération de série.");
            return;
          }
          pollTimerRef.current = window.setTimeout(poll, 2200);
        } catch (pollErr) {
          if (!isMountedRef.current) return;
          const httpStatus = (pollErr as { status?: number })?.status;
          pollErrors += 1;
          if (httpStatus === 404 || pollErrors >= 3) {
            setIsGenerating(false);
            setActiveJob(null);
            showToast(
              httpStatus === 404
                ? "Le serveur vidéo a redémarré pendant la série. Relance la génération."
                : pollErr instanceof Error
                ? pollErr.message
                : "Connexion perdue pendant la génération de série."
            );
            return;
          }
          pollTimerRef.current = window.setTimeout(poll, 2500);
        }
      };
      pollTimerRef.current = window.setTimeout(poll, 1200);
    } catch (err) {
      setIsGenerating(false);
      setActiveJob(null);
      showToast(err instanceof Error ? err.message : "Erreur série");
    }
  };

  const handleDeleteClip = (id: string) => {
    const target = clips.find((c) => c.id === id);
    setClips((prev) => prev.filter((c) => c.id !== id));
    if (target && !target.isDemo) {
      deleteServerClip(id);
    }
  };

  const handleEditClip = async (id: string, payload: EditClipPayload) => {
    const target = clips.find((c) => c.id === id);
    if (!target) return;

    if (target.isDemo || health.status !== "ok") {
      setClips((prev) =>
        prev.map((c) =>
          c.id === id
            ? {
                ...c,
                title: payload.title,
                hookText: payload.hookText,
                titleOverlayMode: payload.titleOverlayMode,
                watermarkText: payload.watermarkText,
                captionText: payload.captionText,
                hashtags: payload.hashtags,
                captionStyle: payload.captionStyle,
                framingMode: payload.framingMode,
                musicPreset: payload.musicPreset,
                startTime: payload.startTime,
                endTime: payload.endTime,
                duration: Math.max(
                  1,
                  Math.round(
                    (payload.endTime - payload.startTime) / payload.pacingSpeed
                  )
                ),
              }
            : c
        )
      );
      showToast("Modifications enregistrées !");
      return;
    }

    const updated = await editServerClip(id, payload);
    setClips((prev) => prev.map((c) => (c.id === id ? updated : c)));
    showToast(
      payload.rerenderVideo
        ? "Vidéo MP4 re-montée avec ton nouveau titre & @clip.rd !"
        : "Texte & hashtags mis à jour !"
    );
  };

  const handleScheduleClip = async (clip: ClipItem) => {
    if (clip.isDemo || health.status !== "ok") {
      showToast("Connecte le moteur backend pour programmer l'envoi auto.");
      return;
    }
    if (schedulingIdsRef.current.has(clip.id)) return;
    schedulingIdsRef.current.add(clip.id);
    try {
      const scheduled = await scheduleClipOnServer(clip.id);
      setScheduledCount((c) => c + 1);
      showToast(`Programmé : ${scheduled.peakLabel} !`);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Erreur de programmation");
    } finally {
      schedulingIdsRef.current.delete(clip.id);
    }
  };

  const handlePickTrendVideo = (
    youtubeUrl: string,
    recommendedDuration: DurationPreset
  ) => {
    const preset = DURATION_PRESETS.find((p) => p.id === recommendedDuration);
    setConfig((prev) => ({
      ...prev,
      youtubeUrl,
      durationPreset: recommendedDuration,
      minDuration: preset ? preset.min : prev.minDuration,
      maxDuration: preset ? preset.max : prev.maxDuration,
    }));
    setMontageMode("best_moments");
    setActiveTab("create");
    showToast("Vidéo et durée idéale pré-remplies !");
  };

  const handleBackHome = () => {
    window.history.pushState({}, "", "/");
    setRoutePath("/");
  };

  if (routePath === "/terms") {
    return (
      <div className="min-h-screen bg-[#07070B]">
        <LegalPage mode="terms" onBackHome={handleBackHome} />
      </div>
    );
  }

  if (routePath === "/privacy") {
    return (
      <div className="min-h-screen bg-[#07070B]">
        <LegalPage mode="privacy" onBackHome={handleBackHome} />
      </div>
    );
  }

  if (routePath === "/auth/tiktok/callback") {
    return (
      <div className="min-h-screen bg-[#07070B]">
        <LegalPage mode="tiktok_callback" onBackHome={handleBackHome} />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-pulse-bg text-zinc-100">
      {/* Architectural Studio Ambient Light */}
      <div className="studio-grid-bg pointer-events-none fixed inset-0" />

      {/* Desktop Pro Left Sidebar (>= 1024px) */}
      <SidebarNav
        activeTab={activeTab}
        onChangeTab={setActiveTab}
        clipCount={clips.length}
        scheduledCount={scheduledCount}
        health={health}
        activeJob={activeJob}
        isGenerating={isGenerating}
      />

      {/* iPhone 18 Pro / Mobile Sticky Frosted Header (< 1024px) */}
      <header className="glass-panel sticky top-0 z-30 border-b border-white/[0.065] pt-safe lg:hidden">
        <div className="mx-auto flex max-w-2xl items-center justify-between px-4 pb-3 pt-1">
          <button
            type="button"
            onClick={() => setActiveTab("create")}
            className="flex items-center gap-2.5 text-left"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-b from-pulse-pink to-rose-600 shadow-neonPink ring-1 ring-white/25">
              <Sparkles className="h-4 w-4 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-1.5">
                <h1 className="text-[15px] font-extrabold tracking-tight text-white">
                  Clip<span className="text-pulse-pink">Pulse</span>
                </h1>
                <span className="rounded bg-white/[0.07] px-1 py-0.5 font-mono text-[8px] font-semibold uppercase text-zinc-400">
                  PRO
                </span>
              </div>
              <p className="text-[10px] font-medium text-zinc-500">
                Atelier TikTok • Reels • Shorts
              </p>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("settings")}
            className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition ${
              health.status === "ok"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-white/10 bg-white/[0.04] text-zinc-300"
            }`}
          >
            {health.status === "ok" ? (
              <>
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_6px_#34d399]" />
                Moteur Prêt
              </>
            ) : (
              <>
                <WifiOff className="h-3 w-3 text-amber-400" />
                Démo
              </>
            )}
          </button>
        </div>
      </header>

      {/* Adaptive Content Area: Centered mobile on iPhone 18 Pro, Full Pro Studio beside Sidebar on Desktop */}
      <div className="relative z-10 lg:pl-[252px]">
        <main className="mx-auto max-w-2xl px-4 pb-32 pt-4 sm:px-6 lg:max-w-[1360px] lg:px-8 lg:pb-14 lg:pt-7">
          <IphoneInstallBanner />

          <div key={activeTab} className="animate-fade-in">
            {activeTab === "create" && (
              <CreateView
                montageMode={montageMode}
                onChangeMontageMode={setMontageMode}
                config={config}
                onChangeConfig={setConfig}
                reportageConfig={reportageConfig}
                onChangeReportageConfig={setReportageConfig}
                sportHighlightsConfig={sportHighlightsConfig}
                onChangeSportHighlightsConfig={setSportHighlightsConfig}
                editCoreConfig={editCoreConfig}
                onChangeEditCoreConfig={setEditCoreConfig}
                satisfyingConfig={satisfyingConfig}
                onChangeSatisfyingConfig={setSatisfyingConfig}
                memeConfig={memeConfig}
                onChangeMemeConfig={setMemeConfig}
                storyConfig={storyConfig}
                onChangeStoryConfig={setStoryConfig}
                breakdownConfig={breakdownConfig}
                onChangeBreakdownConfig={setBreakdownConfig}
                moraleConfig={moraleConfig}
                onChangeMoraleConfig={setMoraleConfig}
                onGenerate={handleGenerate}
                onStartSeries={handleStartSeries}
                activeJob={activeJob}
                isGenerating={isGenerating}
                isBackendOnline={health.status === "ok"}
                onOpenTrends={() => setActiveTab("trends")}
                onClipsChanged={syncFromBackend}
                onOpenSettings={() => setActiveTab("settings")}
                onNotify={showToast}
              />
            )}

            {activeTab === "clips" && (
              <ClipsView
                clips={clips}
                onDeleteClip={handleDeleteClip}
                onEditClip={handleEditClip}
                onScheduleClip={handleScheduleClip}
                onGoCreate={() => setActiveTab("create")}
                onClipUpdated={(updated) =>
                  setClips((prev) =>
                    prev.map((c) => (c.id === updated.id ? updated : c))
                  )
                }
                onClipsChanged={syncFromBackend}
                onOpenSettings={() => setActiveTab("settings")}
                onNotify={showToast}
              />
            )}

            {activeTab === "schedule" && (
              <ScheduleView
                clips={clips}
                isBackendOnline={health.status === "ok"}
                onScheduleCountChange={setScheduledCount}
                onNotify={showToast}
              />
            )}

            {activeTab === "trends" && (
              <TrendsView onSelectVideo={handlePickTrendVideo} />
            )}

            {activeTab === "settings" && (
              <SettingsView
                health={health}
                onHealthUpdated={handleHealthUpdated}
                onClipsChanged={syncFromBackend}
              />
            )}
          </div>
        </main>
      </div>

      {/* Floating Toast Notification */}
      {toast && (
        <div
          role="status"
          className="animate-toast-in fixed left-1/2 top-20 z-50 flex w-[92%] max-w-sm -translate-x-1/2 items-center gap-2.5 rounded-2xl border border-white/15 bg-[#12151E]/95 px-4 py-3 text-xs font-semibold text-white shadow-[0_20px_50px_rgba(0,0,0,0.75)] backdrop-blur-2xl lg:left-auto lg:right-6 lg:top-6 lg:translate-x-0"
        >
          <span className="h-2 w-2 shrink-0 rounded-full bg-pulse-cyan shadow-[0_0_8px_#2CE5DC]" />
          <span className="flex-1 text-left leading-snug">{toast}</span>
          <button
            type="button"
            onClick={() => setToast(null)}
            aria-label="Fermer la notification"
            className="rounded-lg p-1 text-zinc-400 transition hover:bg-white/10 hover:text-white"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* iPhone 18 Pro Liquid-Glass Floating Dock (< 1024px) */}
      <BottomNav
        activeTab={activeTab}
        onChangeTab={setActiveTab}
        clipCount={clips.length}
        scheduledCount={scheduledCount}
        isBackendOnline={health.status === "ok"}
      />
    </div>
  );
}
