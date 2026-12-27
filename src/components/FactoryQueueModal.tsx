import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  CloudUpload,
  ExternalLink,
  Factory,
  HardDrive,
  Loader2,
  Pause,
  Play,
  Plus,
  Radar,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  X,
  Youtube,
} from "lucide-react";
import {
  addAutopilotChannel,
  checkAutopilotNow,
  clearFactoryQueue,
  enqueueFactoryBatch,
  fetchAutopilot,
  fetchFactoryQueue,
  removeAutopilotChannel,
  removeFactoryItem,
  retryFactoryItem,
  setFactoryPaused,
  triggerFactoryDiskGuard,
  updateAutopilotSettings,
} from "@/lib/api";
import {
  AutopilotChannel,
  AutopilotSnapshot,
  CoverStyle,
  FactoryEnqueueItem,
  FactoryMode,
  FactoryQueueSnapshot,
} from "@/types/clip";

interface FactoryQueueModalProps {
  onClose: () => void;
  onClipsChanged?: () => void;
  onOpenSettings?: () => void;
  onNotify?: (msg: string) => void;
}

const MODE_OPTIONS: { id: FactoryMode; label: string; desc: string }[] = [
  { id: "best_moments", label: "Meilleurs Moments", desc: "Clips viraux IA" },
  { id: "reportage_series", label: "Série Reportage", desc: "Partie 1 → 5" },
  { id: "edit_core", label: "Edit / Core", desc: "Velocity / Foot" },
  { id: "satisfying_ball", label: "Balle Néon", desc: "Style Jefe" },
];

const COVER_THEMES: { id: CoverStyle; label: string }[] = [
  { id: "cinema", label: "Cinéma" },
  { id: "mindset", label: "Mindset Luxe" },
  { id: "reportage", label: "Reportage Choc" },
  { id: "foot_neon", label: "Edit Foot" },
  { id: "balle_neon", label: "Balle Néon" },
  { id: "impact", label: "Impact Viral" },
  { id: "clean", label: "Épuré" },
];

const NICHE_PRESETS: Array<{
  id: string;
  label: string;
  mode: FactoryMode;
  clipCount: number;
  targetDuration: number;
  coverStyle: CoverStyle;
  progressBar: boolean;
  followCta: boolean;
  seamlessLoop: boolean;
}> = [
  {
    id: "mindset",
    label: "Mindset Interview",
    mode: "best_moments",
    clipCount: 3,
    targetDuration: 42,
    coverStyle: "mindset",
    progressBar: true,
    followCta: true,
    seamlessLoop: false,
  },
  {
    id: "reportage",
    label: "Reportage 1→5",
    mode: "reportage_series",
    clipCount: 5,
    targetDuration: 60,
    coverStyle: "reportage",
    progressBar: true,
    followCta: false,
    seamlessLoop: false,
  },
  {
    id: "foot",
    label: "Edit Foot",
    mode: "edit_core",
    clipCount: 1,
    targetDuration: 28,
    coverStyle: "foot_neon",
    progressBar: false,
    followCta: false,
    seamlessLoop: true,
  },
  {
    id: "balle",
    label: "Balle Jefe",
    mode: "satisfying_ball",
    clipCount: 1,
    targetDuration: 30,
    coverStyle: "balle_neon",
    progressBar: false,
    followCta: false,
    seamlessLoop: false,
  },
];

export function FactoryQueueModal({
  onClose,
  onClipsChanged,
  onOpenSettings,
  onNotify,
}: FactoryQueueModalProps) {
  const [activeSubTab, setActiveSubTab] = useState<"queue" | "autopilot">("queue");
  const [snapshot, setSnapshot] = useState<FactoryQueueSnapshot | null>(null);
  const [autopilot, setAutopilot] = useState<AutopilotSnapshot | null>(null);

  // Batch queue state
  const [urlsText, setUrlsText] = useState("");
  const [mode, setMode] = useState<FactoryMode>("best_moments");
  const [clipCount, setClipCount] = useState(3);
  const [targetDuration, setTargetDuration] = useState(40);
  const [coverStyle, setCoverStyle] = useState<CoverStyle>("cinema");
  const [watermarkText, setWatermarkText] = useState("@clip.rd54");
  const [subtitleEmojis, setSubtitleEmojis] = useState(true);
  const [activeSpeaker, setActiveSpeaker] = useState(true);
  const [autoBroll, setAutoBroll] = useState(false);
  const [seamlessLoop, setSeamlessLoop] = useState(false);
  const [progressBar, setProgressBar] = useState(true);
  const [followCta, setFollowCta] = useState(true);
  const [autoExportDrive, setAutoExportDrive] = useState(true);
  const [organizeByDay, setOrganizeByDay] = useState(true);
  const [autoSchedule, setAutoSchedule] = useState(false);
  const [autoCleanupGb, setAutoCleanupGb] = useState(1.5);

  const [submitting, setSubmitting] = useState(false);
  const [cleaning, setCleaning] = useState(false);
  const [togglingPause, setTogglingPause] = useState(false);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Autopilot state
  const [channelUrl, setChannelUrl] = useState("");
  const [channelName, setChannelName] = useState("");
  const [channelMode, setChannelMode] =
    useState<AutopilotChannel["mode"]>("best_moments");
  const [channelCover, setChannelCover] = useState<CoverStyle>("mindset");
  const [channelClips, setChannelClips] = useState(3);
  const [channelDuration, setChannelDuration] = useState(42);
  const [channelAutoDrive, setChannelAutoDrive] = useState(true);
  const [channelAutoSchedule, setChannelAutoSchedule] = useState(false);
  const [addingChannel, setAddingChannel] = useState(false);
  const [checkingAutopilot, setCheckingAutopilot] = useState(false);
  const [savingAutopilot, setSavingAutopilot] = useState(false);

  const refreshQueue = useCallback(async () => {
    const [q, ap] = await Promise.all([fetchFactoryQueue(), fetchAutopilot()]);
    if (q) {
      setSnapshot((prev) => {
        const prevDone =
          prev?.items.filter((i) => i.status === "completed").length ?? 0;
        const nextDone = q.items.filter((i) => i.status === "completed").length;
        if (nextDone > prevDone) {
          onClipsChanged?.();
        }
        return q;
      });
    }
    if (ap) {
      setAutopilot(ap);
    }
  }, [onClipsChanged]);

  useEffect(() => {
    refreshQueue();
    const timer = window.setInterval(refreshQueue, 3000);
    return () => window.clearInterval(timer);
  }, [refreshQueue]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const applyPreset = (p: (typeof NICHE_PRESETS)[number]) => {
    setMode(p.mode);
    setClipCount(p.clipCount);
    setTargetDuration(p.targetDuration);
    setCoverStyle(p.coverStyle);
    setProgressBar(p.progressBar);
    setFollowCta(p.followCta);
    setSeamlessLoop(p.seamlessLoop);
  };

  const handleEnqueue = async () => {
    setErrMsg(null);
    const lines = urlsText
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);

    if (mode !== "satisfying_ball" && lines.length === 0) {
      setErrMsg(
        "Colle au moins 1 lien YouTube (1 lien par ligne, jusqu'à 10 liens)."
      );
      return;
    }

    const targets = lines.length > 0 ? lines.slice(0, 10) : [""];
    const items: FactoryEnqueueItem[] = targets.map((url, idx) => ({
      mode,
      youtubeUrl: url,
      label: url ? "" : `Balle Satisfaisante #${idx + 1}`,
      clipCount,
      targetDuration,
      coverStyle,
      watermarkText: watermarkText.trim() || "@clip.rd54",
      captionStyle: "hormozi",
      subtitleEmojis,
      activeSpeaker,
      autoBroll,
      seamlessLoop,
      progressBar,
      followCta,
      autoExportDrive,
      organizeByDay,
      autoSchedule,
    }));

    setSubmitting(true);
    try {
      const next = await enqueueFactoryBatch(items, autoCleanupGb);
      setSnapshot(next);
      setUrlsText("");
      onNotify?.(
        `${items.length} tâche${items.length > 1 ? "s" : ""} ajoutée${items.length > 1 ? "s" : ""} à l'Usine Auto !`
      );
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Erreur lors de l'ajout.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleTogglePause = async () => {
    if (!snapshot) return;
    setTogglingPause(true);
    try {
      const next = await setFactoryPaused(!snapshot.paused);
      setSnapshot(next);
      onNotify?.(
        next.paused
          ? "Usine Auto mise en pause (la tâche en cours termine proprement)."
          : "Usine Auto relancée !"
      );
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Action impossible.");
    } finally {
      setTogglingPause(false);
    }
  };

  const handleRetryItem = async (id: string) => {
    setRetryingId(id);
    try {
      const next = await retryFactoryItem(id);
      setSnapshot(next);
      onNotify?.("Tâche remise en file d'attente !");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Relance impossible.");
    } finally {
      setRetryingId(null);
    }
  };

  const handleCleanDiskNow = async () => {
    setCleaning(true);
    try {
      const res = await triggerFactoryDiskGuard();
      setSnapshot(res.queue);
      onNotify?.(`Cache nettoyé (${res.freedMb.toFixed(0)} Mo libérés) !`);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Nettoyage échoué.");
    } finally {
      setCleaning(false);
    }
  };

  const handleToggleAutopilot = async () => {
    if (!autopilot) return;
    setSavingAutopilot(true);
    setErrMsg(null);
    try {
      const next = await updateAutopilotSettings({
        enabled: !autopilot.enabled,
      });
      setAutopilot(next);
      onNotify?.(
        next.enabled
          ? "Autopilot Chaînes activé ! Tes chaînes seront surveillées automatiquement."
          : "Autopilot Chaînes mis en veille."
      );
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Mise à jour impossible.");
    } finally {
      setSavingAutopilot(false);
    }
  };

  const handleUpdateAutopilotLimits = async (
    intervalHours: number,
    maxPerDay: number
  ) => {
    setSavingAutopilot(true);
    try {
      const next = await updateAutopilotSettings({
        intervalHours,
        maxPerDay,
      });
      setAutopilot(next);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Mise à jour impossible.");
    } finally {
      setSavingAutopilot(false);
    }
  };

  const handleAddChannel = async () => {
    setErrMsg(null);
    if (!channelUrl.trim()) {
      setErrMsg(
        "Colle l'URL d'une chaîne YouTube ou son @handle (ex: @LEGEND)."
      );
      return;
    }
    setAddingChannel(true);
    try {
      const next = await addAutopilotChannel({
        url: channelUrl.trim(),
        label: channelName.trim(),
        mode: channelMode,
        clipCount: channelClips,
        targetDuration: channelDuration,
        coverStyle: channelCover,
        autoExportDrive: channelAutoDrive,
        autoSchedule: channelAutoSchedule,
      });
      setAutopilot(next);
      setChannelUrl("");
      setChannelName("");
      onNotify?.("Chaîne ajoutée à l'Autopilot !");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Ajout impossible.");
    } finally {
      setAddingChannel(false);
    }
  };

  const handleCheckAutopilotNow = async () => {
    setCheckingAutopilot(true);
    setErrMsg(null);
    try {
      const prevCount = autopilot?.enqueuedLast24h ?? 0;
      const next = await checkAutopilotNow();
      setAutopilot(next);
      await refreshQueue();
      const added = Math.max(0, next.enqueuedLast24h - prevCount);
      onNotify?.(
        added > 0
          ? `${added} nouvelle${added > 1 ? "s" : ""} vidéo${added > 1 ? "s" : ""} envoyée${added > 1 ? "s" : ""} dans l'Usine Auto !`
          : "Vérification terminée : toutes les chaînes sont à jour."
      );
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Vérification échouée.");
    } finally {
      setCheckingAutopilot(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-3 backdrop-blur-xl sm:p-5"
      onClick={onClose}
    >
      <div
        className="animate-modal-in flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-3xl border border-white/[0.1] bg-[#0B0D13] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-tr from-pulse-pink via-pulse-violet to-emerald-400 text-white shadow">
              {activeSubTab === "queue" ? (
                <Factory className="h-5 w-5" />
              ) : (
                <Radar className="h-5 w-5" />
              )}
            </div>
            <div>
              <h2 className="text-base font-black text-white">
                Usine Auto &amp; Autopilot Chaînes
              </h2>
              <p className="text-xs text-zinc-400">
                Production en chaîne, surveillance YouTube, miniatures 9:16, SEO TikTok &amp; Drive.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="flex rounded-2xl border border-white/10 bg-black/45 p-1 text-xs">
              <button
                type="button"
                onClick={() => {
                  setActiveSubTab("queue");
                  setErrMsg(null);
                }}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-bold transition ${
                  activeSubTab === "queue"
                    ? "bg-pulse-pink text-white shadow"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Factory className="h-3.5 w-3.5" />
                File ({snapshot?.items.length ?? 0})
              </button>
              <button
                type="button"
                onClick={() => {
                  setActiveSubTab("autopilot");
                  setErrMsg(null);
                }}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-bold transition ${
                  activeSubTab === "autopilot"
                    ? "bg-pulse-cyan text-black shadow"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Radar className="h-3.5 w-3.5" />
                Autopilot
                {autopilot?.enabled && (
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_6px_#34d399]" />
                )}
              </button>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Fermer"
              className="flex h-9 w-9 items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {/* Status Strip: Disk Guard + Drive Readiness */}
          {snapshot && (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div className="flex items-center justify-between rounded-2xl border border-white/10 bg-black/40 px-3.5 py-2.5">
                <div className="flex items-center gap-2">
                  <HardDrive
                    className={`h-4 w-4 ${
                      snapshot.diskFreeGb < 8
                        ? "text-amber-400"
                        : "text-pulse-cyan"
                    }`}
                  />
                  <div>
                    <p className="text-xs font-bold text-white">
                      Mac libre : {snapshot.diskFreeGb} Go
                    </p>
                    <p className="text-[10px] text-zinc-400">
                      Cache : {snapshot.cacheMb} Mo • Purge auto &gt;{" "}
                      {snapshot.autoCleanupCacheGb} Go
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  disabled={cleaning}
                  onClick={handleCleanDiskNow}
                  className="rounded-xl border border-pulse-cyan/35 bg-pulse-cyan/10 px-2.5 py-1 text-[10px] font-bold text-pulse-cyan hover:bg-pulse-cyan/20 disabled:opacity-50"
                >
                  {cleaning ? "..." : "Purger"}
                </button>
              </div>

              <div className="flex items-center justify-between rounded-2xl border border-white/10 bg-black/40 px-3.5 py-2.5">
                <div className="flex items-center gap-2">
                  <CloudUpload
                    className={`h-4 w-4 ${
                      snapshot.driveReady
                        ? "text-emerald-400"
                        : "text-amber-400"
                    }`}
                  />
                  <div>
                    <p className="text-xs font-bold text-white">
                      {snapshot.driveReady
                        ? `Drive prêt → ${snapshot.driveFolderName}`
                        : "Google Drive non connecté"}
                    </p>
                    <p className="text-[10px] text-zinc-400">
                      {snapshot.driveReady
                        ? "Envoi auto vidéo + miniature + SEO TikTok"
                        : "Connecte en 1 clic dans Moteur & App"}
                    </p>
                  </div>
                </div>
                {!snapshot.driveReady && onOpenSettings && (
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onOpenSettings();
                    }}
                    className="rounded-xl bg-emerald-500 px-2.5 py-1 text-[10px] font-extrabold text-black hover:bg-emerald-400"
                  >
                    Connecter
                  </button>
                )}
              </div>
            </div>
          )}

          {activeSubTab === "queue" ? (
            <>
              {/* Batch Composer */}
              <div className="space-y-3 rounded-2xl border border-white/10 bg-black/35 p-4">
                {/* 1-Click Niche Presets */}
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                    Presets rapides :
                  </span>
                  {NICHE_PRESETS.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => applyPreset(p)}
                      className={`rounded-full border px-2.5 py-1 text-[10px] font-bold transition active:scale-95 ${
                        mode === p.mode && coverStyle === p.coverStyle
                          ? "border-pulse-cyan/60 bg-pulse-cyan/15 text-pulse-cyan"
                          : "border-white/10 bg-white/[0.04] text-zinc-300 hover:border-white/25 hover:text-white"
                      }`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>

                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {MODE_OPTIONS.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => {
                        setMode(m.id);
                        if (m.id === "reportage_series") {
                          setClipCount(5);
                          setTargetDuration(60);
                          setCoverStyle("reportage");
                        } else if (m.id === "edit_core") {
                          setClipCount(1);
                          setTargetDuration(28);
                          setCoverStyle("foot_neon");
                        } else if (m.id === "satisfying_ball") {
                          setClipCount(1);
                          setTargetDuration(30);
                          setCoverStyle("balle_neon");
                        } else {
                          setClipCount(3);
                          setTargetDuration(40);
                          setCoverStyle("mindset");
                        }
                      }}
                      className={`rounded-xl border p-2 text-left transition ${
                        mode === m.id
                          ? "border-pulse-cyan bg-pulse-cyan/15 text-white"
                          : "border-white/10 bg-black/40 text-zinc-400 hover:text-white"
                      }`}
                    >
                      <p className="text-xs font-extrabold">{m.label}</p>
                      <p className="text-[10px] opacity-80">{m.desc}</p>
                    </button>
                  ))}
                </div>

                <div>
                  <label className="mb-1 block text-xs font-bold text-zinc-200">
                    {mode === "satisfying_ball"
                      ? "Liens YouTube des musiques (1 par ligne, ex: Ninho, PNL, SDM — ou laisse vide pour beat intégré)"
                      : "Liens YouTube à traiter à la chaîne (1 lien par ligne — jusqu'à 10 vidéos)"}
                  </label>
                  <textarea
                    rows={3}
                    value={urlsText}
                    onChange={(e) => setUrlsText(e.target.value)}
                    placeholder={
                      "https://youtu.be/...\nhttps://www.youtube.com/watch?v=...\nhttps://youtu.be/..."
                    }
                    className="w-full rounded-xl border border-white/15 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  <div>
                    <label className="mb-1 block text-[10px] font-bold text-zinc-400">
                      {mode === "reportage_series" ? "Parties" : "Clips / lien"}
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={10}
                      value={clipCount}
                      onChange={(e) => setClipCount(Number(e.target.value) || 3)}
                      className="w-full rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[10px] font-bold text-zinc-400">
                      Durée cible (s)
                    </label>
                    <input
                      type="number"
                      min={15}
                      max={120}
                      value={targetDuration}
                      onChange={(e) =>
                        setTargetDuration(Number(e.target.value) || 40)
                      }
                      className="w-full rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[10px] font-bold text-zinc-400">
                      Thème Miniature
                    </label>
                    <select
                      value={coverStyle}
                      onChange={(e) =>
                        setCoverStyle(e.target.value as CoverStyle)
                      }
                      className="w-full rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                    >
                      {COVER_THEMES.map((t) => (
                        <option key={t.id} value={t.id} className="bg-[#0F0F18]">
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[10px] font-bold text-zinc-400">
                      Signature
                    </label>
                    <input
                      type="text"
                      value={watermarkText}
                      onChange={(e) => setWatermarkText(e.target.value)}
                      className="w-full rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                    />
                  </div>
                </div>

                {/* Watch-Time + Automation Toggles */}
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {[
                    {
                      label: "Émojis IA",
                      val: subtitleEmojis,
                      set: setSubtitleEmojis,
                    },
                    {
                      label: "Active Speaker",
                      val: activeSpeaker,
                      set: setActiveSpeaker,
                    },
                    {
                      label: "Barre Rétention",
                      val: progressBar,
                      set: setProgressBar,
                    },
                    {
                      label: "CTA Abonne-toi",
                      val: followCta,
                      set: setFollowCta,
                    },
                    {
                      label: "Auto B-Roll",
                      val: autoBroll,
                      set: setAutoBroll,
                    },
                    {
                      label: "Boucle Infinie",
                      val: seamlessLoop,
                      set: setSeamlessLoop,
                    },
                    {
                      label: "Auto-Export Drive",
                      val: autoExportDrive,
                      set: setAutoExportDrive,
                    },
                    {
                      label: "Tri par jour (Lun→Dim)",
                      val: organizeByDay,
                      set: setOrganizeByDay,
                    },
                    {
                      label: "Planifier 1/jour",
                      val: autoSchedule,
                      set: setAutoSchedule,
                    },
                  ].map((t) => (
                    <label
                      key={t.label}
                      className="flex cursor-pointer items-center justify-between rounded-xl border border-white/10 bg-black/40 px-2.5 py-2 text-[11px] font-bold text-zinc-200 transition hover:border-white/20"
                    >
                      <span>{t.label}</span>
                      <input
                        type="checkbox"
                        checked={t.val}
                        onChange={(e) => t.set(e.target.checked)}
                        className="h-3.5 w-3.5 accent-pulse-cyan"
                      />
                    </label>
                  ))}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <div className="flex items-center gap-2 text-[11px] text-zinc-400">
                    <span>Purge auto cache au-delà de</span>
                    <input
                      type="number"
                      step={0.5}
                      min={0.5}
                      max={10}
                      value={autoCleanupGb}
                      onChange={(e) =>
                        setAutoCleanupGb(Number(e.target.value) || 1.5)
                      }
                      className="w-14 rounded-lg border border-white/10 bg-black/50 px-2 py-1 text-center text-xs text-white"
                    />
                    <span>Go</span>
                  </div>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={handleEnqueue}
                    className="btn-tiktok inline-flex items-center gap-1.5 rounded-2xl px-5 py-2.5 text-xs font-extrabold text-white shadow-neonPink disabled:opacity-50"
                  >
                    {submitting ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Play className="h-3.5 w-3.5 fill-white" />
                    )}
                    Lancer dans l&apos;Usine Auto
                  </button>
                </div>

                {errMsg && (
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-red-400">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    {errMsg}
                  </p>
                )}
              </div>

              {/* Live Queue List */}
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="flex items-center gap-1.5 text-xs font-black uppercase tracking-wider text-zinc-300">
                    <Sparkles className="h-3.5 w-3.5 text-pulse-cyan" />
                    File d&apos;attente ({snapshot?.items.length ?? 0})
                    {snapshot?.paused && (
                      <span className="rounded-full bg-amber-400/20 px-2 py-0.5 text-[10px] font-bold text-amber-300">
                        En pause
                      </span>
                    )}
                  </h3>
                  <div className="flex items-center gap-2">
                    {snapshot && (
                      <button
                        type="button"
                        disabled={togglingPause}
                        onClick={handleTogglePause}
                        className={`inline-flex items-center gap-1 rounded-xl border px-2.5 py-1 text-[11px] font-bold transition ${
                          snapshot.paused
                            ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25"
                            : "border-amber-400/35 bg-amber-400/10 text-amber-200 hover:bg-amber-400/20"
                        }`}
                      >
                        {snapshot.paused ? (
                          <>
                            <Play className="h-3 w-3 fill-current" />
                            Reprendre
                          </>
                        ) : (
                          <>
                            <Pause className="h-3 w-3" />
                            Pause
                          </>
                        )}
                      </button>
                    )}
                    {snapshot &&
                      snapshot.items.some(
                        (i) => i.status === "completed" || i.status === "failed"
                      ) && (
                        <button
                          type="button"
                          onClick={async () => {
                            const next = await clearFactoryQueue();
                            setSnapshot(next);
                          }}
                          className="text-[11px] font-bold text-zinc-400 hover:text-white"
                        >
                          Effacer terminés
                        </button>
                      )}
                  </div>
                </div>

                {!snapshot || snapshot.items.length === 0 ? (
                  <p className="rounded-2xl border border-dashed border-white/10 py-6 text-center text-xs text-zinc-500">
                    Aucune tâche en file. Colle 2 ou 3 liens YouTube ci-dessus
                    pour produire automatiquement en arrière-plan.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {snapshot.items.map((item) => (
                      <div
                        key={item.id}
                        className="rounded-2xl border border-white/10 bg-black/45 p-3"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[10px] font-bold text-pulse-cyan">
                                {item.dayLabel}
                              </span>
                              {item.source === "autopilot" && (
                                <span className="rounded-md bg-pulse-violet/25 px-1.5 py-0.5 text-[10px] font-bold text-purple-200">
                                  Autopilot
                                </span>
                              )}
                              {(item.scheduledCount ?? 0) > 0 && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-300">
                                  <CalendarClock className="h-2.5 w-2.5" />
                                  {item.scheduledCount} planifié
                                  {(item.scheduledCount ?? 0) > 1 ? "s" : ""}
                                </span>
                              )}
                              <span className="truncate text-xs font-bold text-white">
                                {item.label}
                              </span>
                            </div>
                            <p className="mt-0.5 text-[11px] text-zinc-400">
                              {item.error ? (
                                <span className="text-red-400">
                                  {item.error}
                                </span>
                              ) : (
                                item.stepLabel
                              )}
                            </p>
                          </div>
                          <div className="flex shrink-0 items-center gap-1.5">
                            {item.status === "running" && (
                              <Loader2 className="h-4 w-4 animate-spin text-pulse-cyan" />
                            )}
                            {item.status === "completed" && (
                              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                            )}
                            {item.status === "failed" && (
                              <button
                                type="button"
                                disabled={retryingId === item.id}
                                onClick={() => handleRetryItem(item.id)}
                                className="inline-flex items-center gap-1 rounded-lg border border-amber-400/35 bg-amber-400/15 px-2 py-1 text-[10px] font-bold text-amber-200 hover:bg-amber-400/25 disabled:opacity-50"
                              >
                                <RotateCcw className="h-3 w-3" />
                                Relancer
                              </button>
                            )}
                            {item.driveFolderUrl && (
                              <a
                                href={item.driveFolderUrl}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 rounded-lg bg-emerald-500/20 px-2 py-1 text-[10px] font-bold text-emerald-300 hover:bg-emerald-500/30"
                              >
                                Drive
                                <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                            {item.status !== "running" && (
                              <button
                                type="button"
                                onClick={async () => {
                                  const next = await removeFactoryItem(item.id);
                                  setSnapshot(next);
                                }}
                                className="rounded-lg p-1 text-zinc-500 hover:bg-white/10 hover:text-red-400"
                                aria-label="Supprimer"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        </div>
                        {item.status === "running" && (
                          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                            <div
                              className="h-full rounded-full bg-gradient-to-r from-pulse-pink to-pulse-cyan transition-all duration-500"
                              style={{
                                width: `${Math.max(8, Math.min(100, item.progress))}%`,
                              }}
                            />
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          ) : (
            /* TAB 2: AUTOPILOT CHAÎNES YOUTUBE */
            <div className="space-y-4">
              {/* Master Autopilot Control Card */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-pulse-cyan/30 bg-gradient-to-r from-pulse-cyan/10 via-black/40 to-pulse-violet/10 p-4">
                <div>
                  <p className="text-sm font-black text-white">
                    Surveillance Auto des Chaînes YouTube
                  </p>
                  <p className="mt-0.5 text-xs text-zinc-400">
                    Dès qu&apos;une chaîne surveillée publie une nouvelle vidéo,
                    ClipPulse la découpe, crée sa miniature 9:16 + SEO et
                    l&apos;envoie dans Drive.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={checkingAutopilot || !autopilot?.channels.length}
                    onClick={handleCheckAutopilotNow}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.06] px-3 py-2 text-xs font-bold text-white hover:bg-white/15 disabled:opacity-40"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${
                        checkingAutopilot ? "animate-spin" : ""
                      }`}
                    />
                    Vérifier
                  </button>
                  <button
                    type="button"
                    disabled={savingAutopilot || !autopilot}
                    onClick={handleToggleAutopilot}
                    className={`rounded-xl px-4 py-2 text-xs font-black transition ${
                      autopilot?.enabled
                        ? "bg-emerald-500 text-black shadow hover:bg-emerald-400"
                        : "bg-white/15 text-white hover:bg-white/25"
                    }`}
                  >
                    {autopilot?.enabled ? "ACTIF ✓" : "Activer Autopilot"}
                  </button>
                </div>
              </div>

              {/* Interval & Daily Cap */}
              {autopilot && (
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                  <div className="rounded-2xl border border-white/10 bg-black/40 p-3">
                    <label className="mb-1 block text-[10px] font-bold text-zinc-400">
                      Fréquence de scan
                    </label>
                    <select
                      value={autopilot.intervalHours}
                      onChange={(e) =>
                        handleUpdateAutopilotLimits(
                          Number(e.target.value),
                          autopilot.maxPerDay
                        )
                      }
                      className="w-full rounded-xl border border-white/10 bg-black/60 px-2.5 py-1.5 text-xs font-bold text-white"
                    >
                      <option value={0.5} className="bg-[#0F0F18]">
                        Toutes les 30 min
                      </option>
                      <option value={1} className="bg-[#0F0F18]">
                        Toutes les heures
                      </option>
                      <option value={3} className="bg-[#0F0F18]">
                        Toutes les 3 heures
                      </option>
                      <option value={6} className="bg-[#0F0F18]">
                        Toutes les 6 heures
                      </option>
                    </select>
                  </div>
                  <div className="rounded-2xl border border-white/10 bg-black/40 p-3">
                    <label className="mb-1 block text-[10px] font-bold text-zinc-400">
                      Limite auto / jour
                    </label>
                    <select
                      value={autopilot.maxPerDay}
                      onChange={(e) =>
                        handleUpdateAutopilotLimits(
                          autopilot.intervalHours,
                          Number(e.target.value)
                        )
                      }
                      className="w-full rounded-xl border border-white/10 bg-black/60 px-2.5 py-1.5 text-xs font-bold text-white"
                    >
                      {[1, 2, 3, 5, 8, 10].map((n) => (
                        <option key={n} value={n} className="bg-[#0F0F18]">
                          Max {n} vidéo{n > 1 ? "s" : ""} / jour
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-col justify-center rounded-2xl border border-white/10 bg-black/40 p-3">
                    <p className="text-[10px] font-bold text-zinc-400">
                      Quota 24h
                    </p>
                    <p className="text-sm font-black text-pulse-cyan tabular-nums">
                      {autopilot.enqueuedLast24h} / {autopilot.maxPerDay} lancées
                    </p>
                  </div>
                </div>
              )}

              {/* Add Channel Form */}
              <div className="space-y-3 rounded-2xl border border-white/10 bg-black/35 p-4">
                <p className="flex items-center gap-1.5 text-xs font-extrabold text-white">
                  <Youtube className="h-4 w-4 text-red-500" />
                  Ajouter une chaîne YouTube à surveiller
                </p>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <input
                    type="text"
                    value={channelUrl}
                    onChange={(e) => setChannelUrl(e.target.value)}
                    placeholder="@LEGEND ou https://www.youtube.com/@..."
                    className="w-full rounded-xl border border-white/15 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
                  />
                  <input
                    type="text"
                    value={channelName}
                    onChange={(e) => setChannelName(e.target.value)}
                    placeholder="Nom court (optionnel, ex: LEGEND Interviews)"
                    className="w-full rounded-xl border border-white/15 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <select
                    value={channelMode}
                    onChange={(e) =>
                      setChannelMode(e.target.value as AutopilotChannel["mode"])
                    }
                    className="rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                  >
                    {MODE_OPTIONS.filter((m) => m.id !== "satisfying_ball").map(
                      (m) => (
                        <option key={m.id} value={m.id} className="bg-[#0F0F18]">
                          {m.label}
                        </option>
                      )
                    )}
                  </select>
                  <select
                    value={channelCover}
                    onChange={(e) =>
                      setChannelCover(e.target.value as CoverStyle)
                    }
                    className="rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                  >
                    {COVER_THEMES.map((t) => (
                      <option key={t.id} value={t.id} className="bg-[#0F0F18]">
                        {t.label}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min={1}
                    max={8}
                    value={channelClips}
                    onChange={(e) => setChannelClips(Number(e.target.value) || 3)}
                    title="Nombre de clips"
                    className="rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                  />
                  <input
                    type="number"
                    min={20}
                    max={90}
                    value={channelDuration}
                    onChange={(e) =>
                      setChannelDuration(Number(e.target.value) || 42)
                    }
                    title="Durée (s)"
                    className="rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                  />
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-3 text-[11px] font-bold text-zinc-300">
                    <label className="flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={channelAutoDrive}
                        onChange={(e) => setChannelAutoDrive(e.target.checked)}
                        className="h-3.5 w-3.5 accent-pulse-cyan"
                      />
                      Auto Drive
                    </label>
                    <label className="flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={channelAutoSchedule}
                        onChange={(e) =>
                          setChannelAutoSchedule(e.target.checked)
                        }
                        className="h-3.5 w-3.5 accent-pulse-pink"
                      />
                      Planifier 1/jour
                    </label>
                  </div>
                  <button
                    type="button"
                    disabled={addingChannel}
                    onClick={handleAddChannel}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-pulse-cyan px-4 py-2 text-xs font-black text-black shadow transition hover:brightness-110 disabled:opacity-50"
                  >
                    {addingChannel ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Plus className="h-3.5 w-3.5 stroke-[3]" />
                    )}
                    Ajouter la chaîne
                  </button>
                </div>
                {errMsg && (
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-red-400">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    {errMsg}
                  </p>
                )}
              </div>

              {/* Watched Channels List */}
              <div className="space-y-2">
                <h3 className="text-xs font-black uppercase tracking-wider text-zinc-300">
                  Chaînes surveillées ({autopilot?.channels.length ?? 0}/12)
                </h3>
                {!autopilot || autopilot.channels.length === 0 ? (
                  <p className="rounded-2xl border border-dashed border-white/10 py-6 text-center text-xs text-zinc-500">
                    Aucune chaîne surveillée. Ajoute par exemple{" "}
                    <span className="text-zinc-300">@LEGEND</span> ou une chaîne
                    d&apos;interviews mindset / reportages.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {autopilot.channels.map((ch) => (
                      <div
                        key={ch.id}
                        className="flex items-center justify-between gap-3 rounded-2xl border border-white/10 bg-black/45 p-3"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-xs font-extrabold text-white">
                              {ch.label}
                            </span>
                            <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[10px] font-bold text-pulse-cyan">
                              {ch.mode}
                            </span>
                            <span className="text-[10px] text-zinc-400">
                              {ch.clipCount} clips • {ch.targetDuration}s
                            </span>
                          </div>
                          <p className="mt-0.5 truncate text-[11px] text-zinc-400">
                            {ch.lastVideoTitle
                              ? `Dernière vidéo : ${ch.lastVideoTitle}`
                              : ch.channelUrl}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={async () => {
                            const next = await removeAutopilotChannel(ch.id);
                            setAutopilot(next);
                          }}
                          className="rounded-lg p-1.5 text-zinc-500 hover:bg-white/10 hover:text-red-400"
                          aria-label="Retirer la chaîne"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Recent Autopilot Logs */}
              {autopilot && autopilot.log.length > 0 && (
                <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
                  <p className="mb-1.5 text-[10px] font-black uppercase tracking-wider text-zinc-400">
                    Journal Autopilot
                  </p>
                  <div className="space-y-1">
                    {autopilot.log.slice(-5).reverse().map((entry, i) => (
                      <p
                        key={`${entry.ts}-${i}`}
                        className="text-[11px] text-zinc-400"
                      >
                        <span className="font-mono text-[10px] text-zinc-500">
                          {new Date(entry.ts).toLocaleTimeString("fr-FR", {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>{" "}
                        — {entry.text}
                      </p>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
