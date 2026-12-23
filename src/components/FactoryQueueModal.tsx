import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  CloudUpload,
  ExternalLink,
  Factory,
  HardDrive,
  Loader2,
  Play,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  clearFactoryQueue,
  enqueueFactoryBatch,
  fetchFactoryQueue,
  removeFactoryItem,
  triggerFactoryDiskGuard,
} from "@/lib/api";
import {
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

export function FactoryQueueModal({
  onClose,
  onClipsChanged,
  onOpenSettings,
  onNotify,
}: FactoryQueueModalProps) {
  const [snapshot, setSnapshot] = useState<FactoryQueueSnapshot | null>(null);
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
  const [autoExportDrive, setAutoExportDrive] = useState(true);
  const [organizeByDay, setOrganizeByDay] = useState(true);
  const [autoCleanupGb, setAutoCleanupGb] = useState(1.5);

  const [submitting, setSubmitting] = useState(false);
  const [cleaning, setCleaning] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const refreshQueue = useCallback(async () => {
    const q = await fetchFactoryQueue();
    if (q) {
      setSnapshot((prev) => {
        const prevDone = prev?.items.filter((i) => i.status === "completed").length ?? 0;
        const nextDone = q.items.filter((i) => i.status === "completed").length;
        if (nextDone > prevDone) {
          onClipsChanged?.();
        }
        return q;
      });
    }
  }, [onClipsChanged]);

  useEffect(() => {
    refreshQueue();
    const timer = window.setInterval(refreshQueue, 3000);
    return () => window.clearInterval(timer);
  }, [refreshQueue]);

  const handleEnqueue = async () => {
    setErrMsg(null);
    const lines = urlsText
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);

    if (mode !== "satisfying_ball" && lines.length === 0) {
      setErrMsg("Colle au moins 1 lien YouTube (1 lien par ligne, jusqu'à 5 liens).");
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
      autoExportDrive,
      organizeByDay,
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

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-3 backdrop-blur-xl sm:p-5"
      onClick={onClose}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-3xl border border-white/15 bg-[#0F0F18] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-tr from-pulse-pink to-emerald-400 text-black shadow">
              <Factory className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-black text-white">
                Usine Auto → Google Drive
              </h2>
              <p className="text-xs text-zinc-400">
                Empile plusieurs liens YouTube : génération séquentielle, miniatures 9:16, nettoyage disque Mac &amp; envoi auto Drive.
              </p>
            </div>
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

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {/* Status Strip: Disk Guard + Drive Readiness */}
          {snapshot && (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div className="flex items-center justify-between rounded-2xl border border-white/10 bg-black/40 px-3.5 py-2.5">
                <div className="flex items-center gap-2">
                  <HardDrive
                    className={`h-4 w-4 ${
                      snapshot.diskFreeGb < 8 ? "text-amber-400" : "text-pulse-cyan"
                    }`}
                  />
                  <div>
                    <p className="text-xs font-bold text-white">
                      Mac libre : {snapshot.diskFreeGb} Go
                    </p>
                    <p className="text-[10px] text-zinc-400">
                      Cache : {snapshot.cacheMb} Mo • Purge auto &gt; {snapshot.autoCleanupCacheGb} Go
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
                      snapshot.driveReady ? "text-emerald-400" : "text-amber-400"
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
                        ? "Envoi auto vidéo + miniature + description"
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

          {/* Batch Composer */}
          <div className="space-y-3 rounded-2xl border border-white/10 bg-black/35 p-4">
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
                  onChange={(e) => setTargetDuration(Number(e.target.value) || 40)}
                  className="w-full rounded-xl border border-white/10 bg-black/50 px-2.5 py-2 text-xs text-white"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] font-bold text-zinc-400">
                  Thème Miniature
                </label>
                <select
                  value={coverStyle}
                  onChange={(e) => setCoverStyle(e.target.value as CoverStyle)}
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
                { label: "Émojis IA", val: subtitleEmojis, set: setSubtitleEmojis },
                { label: "Active Speaker", val: activeSpeaker, set: setActiveSpeaker },
                { label: "Auto B-Roll", val: autoBroll, set: setAutoBroll },
                { label: "Boucle Infinie", val: seamlessLoop, set: setSeamlessLoop },
                { label: "Auto-Export Drive", val: autoExportDrive, set: setAutoExportDrive },
                { label: "Tri par jour (Lun→Dim)", val: organizeByDay, set: setOrganizeByDay },
              ].map((t) => (
                <label
                  key={t.label}
                  className="flex cursor-pointer items-center justify-between rounded-xl border border-white/10 bg-black/40 px-2.5 py-2 text-[11px] font-bold text-zinc-200"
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
                  onChange={(e) => setAutoCleanupGb(Number(e.target.value) || 1.5)}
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
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-1.5 text-xs font-black uppercase tracking-wider text-zinc-300">
                <Sparkles className="h-3.5 w-3.5 text-pulse-cyan" />
                File d&apos;attente ({snapshot?.items.length ?? 0})
              </h3>
              {snapshot &&
                snapshot.items.some((i) => i.status === "completed" || i.status === "failed") && (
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

            {!snapshot || snapshot.items.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-white/10 py-6 text-center text-xs text-zinc-500">
                Aucune tâche en file. Colle 2 ou 3 liens YouTube ci-dessus pour produire automatiquement en arrière-plan.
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
                          <span className="truncate text-xs font-bold text-white">
                            {item.label}
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-zinc-400">
                          {item.error ? (
                            <span className="text-red-400">{item.error}</span>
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
                          style={{ width: `${Math.max(8, Math.min(100, item.progress))}%` }}
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
