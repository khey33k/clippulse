import { useEffect, useRef, useState } from "react";
import {
  CalendarClock,
  Check,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Clock,
  CloudUpload,
  Copy,
  Download,
  ExternalLink,
  Factory,
  Flame,
  FolderArchive,
  Grid3X3,
  Image as ImageIcon,
  Loader2,
  Music2,
  Pause,
  Pencil,
  Play,
  QrCode,
  RefreshCw,
  Search,
  Share2,
  Smartphone,
  Sparkles,
  Square,
  Star,
  Trash2,
  X,
} from "lucide-react";
import { ClipEditorModal } from "@/components/ClipEditorModal";
import { FactoryQueueModal } from "@/components/FactoryQueueModal";
import { MUSIC_TRACKS } from "@/data/demoData";
import {
  downloadBatchPackZip,
  exportClipsToDrive,
  fetchClipCoverFrames,
  getClipCoverUrl,
  getClipDownloadUrl,
  getClipPackUrl,
  getClipQrUrl,
  regenerateClipCover,
} from "@/lib/api";
import { playMusicPreview, stopMusicPreview } from "@/lib/audioPreview";
import {
  ClipItem,
  CoverFrameCandidate,
  CoverStyle,
  DriveExportResult,
  EditClipPayload,
  MontageMode,
} from "@/types/clip";

const MODE_FILTER_PILLS: Array<{ id: "all" | MontageMode; label: string }> = [
  { id: "all", label: "Tous" },
  { id: "best_moments", label: "Meilleurs Moments" },
  { id: "reportage_series", label: "Série Reportage" },
  { id: "sport_highlights", label: "Highlights Sport" },
  { id: "edit_core", label: "Edit / Core" },
  { id: "satisfying_ball", label: "Balle" },
  { id: "meme_pov", label: "Mème POV" },
  { id: "story_voiceover", label: "Histoire" },
  { id: "motion_2d", label: "Morale 2D" },
  { id: "music_breakdown", label: "Décryptage" },
];

const COVER_THEME_LIST: { id: CoverStyle; label: string; dot: string }[] = [
  { id: "cinema", label: "Cinéma", dot: "bg-rose-500" },
  { id: "reportage", label: "Reportage", dot: "bg-red-600" },
  { id: "mindset", label: "Mindset Luxe", dot: "bg-amber-400" },
  { id: "foot_neon", label: "Edit Foot", dot: "bg-emerald-400" },
  { id: "balle_neon", label: "Balle Néon", dot: "bg-purple-500" },
  { id: "impact", label: "Impact Viral", dot: "bg-yellow-400" },
  { id: "clean", label: "Épuré", dot: "bg-zinc-200" },
];

interface ClipsViewProps {
  clips: ClipItem[];
  onDeleteClip: (id: string) => void;
  onEditClip: (id: string, payload: EditClipPayload) => Promise<void>;
  onScheduleClip: (clip: ClipItem) => void;
  onGoCreate: () => void;
  onClipUpdated?: (clip: ClipItem) => void;
  onClipsChanged?: () => void;
  onOpenSettings?: () => void;
  onNotify?: (msg: string) => void;
}

function formatSec(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function scoreColor(score: number): string {
  if (score >= 92) return "from-emerald-400 to-pulse-cyan text-black";
  if (score >= 82) return "from-amber-400 to-orange-500 text-black";
  return "from-zinc-400 to-zinc-500 text-black";
}

export function ClipsView({
  clips,
  onDeleteClip,
  onEditClip,
  onScheduleClip,
  onGoCreate,
  onClipUpdated,
  onClipsChanged,
  onOpenSettings,
  onNotify,
}: ClipsViewProps) {
  const [selectedClip, setSelectedClip] = useState<ClipItem | null>(null);
  const [editingClip, setEditingClip] = useState<ClipItem | null>(null);
  const [qrClip, setQrClip] = useState<ClipItem | null>(null);
  const [coverModalClip, setCoverModalClip] = useState<ClipItem | null>(null);
  const [coverHeadline, setCoverHeadline] = useState("");
  const [coverStyle, setCoverStyle] = useState<CoverStyle>("cinema");
  const [coverFrames, setCoverFrames] = useState<CoverFrameCandidate[]>([]);
  const [loadingFrames, setLoadingFrames] = useState(false);
  const [selectedFramePct, setSelectedFramePct] = useState<number | null>(null);
  const [regeneratingCover, setRegeneratingCover] = useState(false);
  const [coverPreviewUrl, setCoverPreviewUrl] = useState<string>("");
  const [showProfileGrid, setShowProfileGrid] = useState(false);
  const [showFactoryModal, setShowFactoryModal] = useState(false);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [exportingZip, setExportingZip] = useState(false);
  const [exportingDriveId, setExportingDriveId] = useState<string | null>(null);
  const [driveBanner, setDriveBanner] = useState<{
    type: "success" | "error";
    text: string;
    result?: DriveExportResult;
    needsSetup?: boolean;
  } | null>(null);

  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<"score" | "recent">("recent");
  const [searchQuery, setSearchQuery] = useState("");
  const [modeFilter, setModeFilter] = useState<"all" | MontageMode>("all");
  const [demoPlayingMusic, setDemoPlayingMusic] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      stopMusicPreview();
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!selectedClip) {
      stopMusicPreview();
      setDemoPlayingMusic(false);
    } else {
      // Keep open modal synced if the clip was edited or deleted
      const latest = clips.find((c) => c.id === selectedClip.id);
      if (!latest) {
        setSelectedClip(null);
      } else if (latest !== selectedClip) {
        setSelectedClip(latest);
      }
    }
    if (qrClip && !clips.some((c) => c.id === qrClip.id)) {
      setQrClip(null);
    }
    if (editingClip && !clips.some((c) => c.id === editingClip.id)) {
      setEditingClip(null);
    }
    if (coverModalClip) {
      const latest = clips.find((c) => c.id === coverModalClip.id);
      if (!latest) setCoverModalClip(null);
      else if (latest !== coverModalClip) setCoverModalClip(latest);
    }
    setSelectedIds((prev) => prev.filter((id) => clips.some((c) => c.id === id)));
  }, [selectedClip, qrClip, editingClip, coverModalClip, clips]);

  const realClips = clips.filter((c) => !c.isDemo);

  const openCoverModal = (clip: ClipItem) => {
    setCoverModalClip(clip);
    setCoverHeadline(clip.hookText || clip.title);
    const defaultStyle: CoverStyle =
      clip.montageMode === "reportage_series"
        ? "reportage"
        : clip.montageMode === "sport_highlights"
        ? "impact"
        : clip.montageMode === "edit_core"
        ? "foot_neon"
        : clip.montageMode === "satisfying_ball"
        ? "balle_neon"
        : "cinema";
    setCoverStyle(defaultStyle);
    setSelectedFramePct(null);
    setCoverFrames([]);
    setCoverPreviewUrl(clip.coverUrl || getClipCoverUrl(clip.id));
    setLoadingFrames(true);
    fetchClipCoverFrames(clip.id)
      .then((frames) => {
        setCoverFrames(frames);
      })
      .finally(() => setLoadingFrames(false));
  };

  const handleRegenerateCover = async (
    overrideStyle?: CoverStyle,
    overridePct?: number | null
  ) => {
    if (!coverModalClip) return;
    const targetStyle = overrideStyle ?? coverStyle;
    const targetPct = overridePct !== undefined ? overridePct : selectedFramePct;
    setRegeneratingCover(true);
    try {
      const res = await regenerateClipCover(
        coverModalClip.id,
        coverHeadline,
        targetStyle,
        targetPct
      );
      setCoverPreviewUrl(res.coverUrl);
      onClipUpdated?.(res.clip);
      onNotify?.("Miniature 9:16 régénérée !");
    } catch (err) {
      onNotify?.(
        err instanceof Error ? err.message : "Erreur lors de la régénération"
      );
    } finally {
      setRegeneratingCover(false);
    }
  };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleToggleSelectAll = () => {
    if (selectedIds.length === realClips.length && realClips.length > 0) {
      setSelectedIds([]);
    } else {
      setSelectedIds(realClips.map((c) => c.id));
    }
  };

  const handleDownloadBatchZip = async (ids: string[], packName?: string) => {
    if (ids.length === 0) return;
    setExportingZip(true);
    try {
      await downloadBatchPackZip(ids, packName || "");
      onNotify?.(
        `Dossier prêt (${ids.length} vidéo${ids.length > 1 ? "s" : ""} + miniatures + descriptions) !`
      );
    } catch (err) {
      setDriveBanner({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Impossible de télécharger le dossier ZIP.",
      });
    } finally {
      setExportingZip(false);
    }
  };

  const handleExportDrive = async (ids: string[], label = "", key = "batch") => {
    if (ids.length === 0) return;
    setExportingDriveId(key);
    setDriveBanner(null);
    try {
      const res = await exportClipsToDrive(ids, label);
      setDriveBanner({
        type: "success",
        text: `✓ Dossier envoyé dans Drive (${res.folderName}) : ${res.uploadedClips} vidéo${res.uploadedClips > 1 ? "s" : ""}, miniatures & descriptions (${res.filesCount} fichiers).`,
        result: res,
      });
      onNotify?.("Dossier envoyé dans Google Drive !");
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Export Google Drive impossible.";
      setDriveBanner({
        type: "error",
        text: msg,
        needsSetup:
          msg.toLowerCase().includes("moteur & app") ||
          msg.toLowerCase().includes("non connecté") ||
          msg.toLowerCase().includes("pas encore relié"),
      });
    } finally {
      setExportingDriveId(null);
    }
  };

  const sortedClips = [...clips].sort((a, b) =>
    sortBy === "score"
      ? b.viralScore - a.viralScore
      : new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()
  );

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const filteredClips = sortedClips.filter((clip) => {
    const clipMode: MontageMode = clip.montageMode || "best_moments";
    if (modeFilter !== "all" && clipMode !== modeFilter) return false;
    if (!normalizedQuery) return true;
    const haystack = [
      clip.title,
      clip.hookText,
      clip.captionText,
      clip.sourceTitle,
      ...clip.hashtags,
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(normalizedQuery);
  });

  const modeCounts = clips.reduce<Record<string, number>>((acc, c) => {
    const m = c.montageMode || "best_moments";
    acc[m] = (acc[m] || 0) + 1;
    return acc;
  }, {});

  const avgViralScore = clips.length
    ? Math.round(clips.reduce((s, c) => s + c.viralScore, 0) / clips.length)
    : 0;
  const totalDurationSec = clips.reduce((s, c) => s + (c.duration || 0), 0);

  const selectedPlayerIndex = selectedClip
    ? filteredClips.findIndex((c) => c.id === selectedClip.id)
    : -1;

  useEffect(() => {
    if (!selectedClip) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSelectedClip(null);
      } else if (e.key === "ArrowLeft" && selectedPlayerIndex > 0) {
        setSelectedClip(filteredClips[selectedPlayerIndex - 1]);
      } else if (
        e.key === "ArrowRight" &&
        selectedPlayerIndex >= 0 &&
        selectedPlayerIndex < filteredClips.length - 1
      ) {
        setSelectedClip(filteredClips[selectedPlayerIndex + 1]);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedClip, selectedPlayerIndex, filteredClips]);

  const handleCopyCaption = async (clip: ClipItem) => {
    const firstComment = `Et toi honnêtement, tu aurais réagi comment ? Dis-le en commentaire 👇`;
    const fullText = `${clip.captionText}\n\n${clip.hashtags.join(" ")}\n\n--- 1er commentaire à épingler ---\n${firstComment}`;
    try {
      await navigator.clipboard?.writeText(fullText);
      setCopiedId(clip.id);
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = window.setTimeout(() => {
        setCopiedId(null);
        copyTimerRef.current = null;
      }, 2200);
    } catch {
      // Fallback ignored
    }
  };

  const handleShare = async (clip: ClipItem) => {
    const shareText = `${clip.title}\n\n${clip.captionText}\n${clip.hashtags.join(" ")}`;
    const rawUrl = clip.videoUrl || clip.sourceUrl;
    let resolvedUrl = rawUrl;
    if (rawUrl && rawUrl.startsWith("/")) {
      try {
        resolvedUrl = new URL(rawUrl, window.location.origin).toString();
      } catch {
        resolvedUrl = clip.sourceUrl || rawUrl;
      }
    }
    if (navigator.share) {
      try {
        await navigator.share({
          title: clip.title,
          text: shareText,
          url: resolvedUrl,
        });
        return;
      } catch (err) {
        if ((err as { name?: string })?.name === "AbortError") {
          return;
        }
      }
    }
    handleCopyCaption(clip);
  };

  const getMusicName = (clip: ClipItem) => {
    const found = MUSIC_TRACKS.find(
      (m) => m.id === (clip.musicPreset || "auto_ai")
    );
    return found ? found.name : "IA Auto-Match";
  };

  if (clips.length === 0) {
    return (
      <div className="studio-card flex flex-col items-center justify-center rounded-3xl border-dashed px-6 py-20 text-center">
        <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-3xl bg-gradient-to-tr from-pulse-pink/20 to-pulse-cyan/20 text-pulse-cyan ring-1 ring-white/10">
          <Sparkles className="h-8 w-8" />
        </div>
        <h2 className="text-lg font-extrabold text-white">
          Aucun clip généré pour l&apos;instant
        </h2>
        <p className="mt-2 max-w-sm text-xs leading-relaxed text-zinc-400">
          Colle un lien YouTube dans le Studio, choisis ta durée et ta musique de
          fond pour générer tes premiers clips 9:16 signés{" "}
          <strong className="text-white">@clip.rd</strong>.
        </p>
        <button
          type="button"
          onClick={onGoCreate}
          className="btn-tiktok mt-6 rounded-2xl px-6 py-3.5 text-sm font-extrabold text-white shadow-neonPink"
        >
          Créer mon premier clip
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-xl font-black tracking-tight text-white lg:text-2xl">
              Bibliothèque de Clips ({clips.length})
            </h2>
            <span className="pill-glass inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold text-emerald-300">
              <Flame className="h-3 w-3" />
              Moy. {avgViralScore}/100
            </span>
            <span className="pill-glass inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold text-zinc-300 tabular-nums">
              <Clock className="h-3 w-3 text-pulse-cyan" />
              {Math.max(1, Math.round(totalDurationSec / 60))} min prêtes
            </span>
          </div>
          <p className="mt-1 text-xs text-zinc-400 lg:text-sm">
            Chaque clip génère sa <strong>miniature 9:16</strong>, son{" "}
            <strong>pack SEO TikTok</strong> et son dossier prêt pour Google Drive.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {realClips.length > 0 && (
            <>
              <button
                type="button"
                onClick={() => setShowProfileGrid(true)}
                className="inline-flex items-center gap-1.5 rounded-2xl border border-amber-400/35 bg-amber-400/10 px-3 py-2 text-xs font-bold text-amber-200 transition hover:bg-amber-400/20"
              >
                <Grid3X3 className="h-3.5 w-3.5" />
                Grille Profil
              </button>
              <button
                type="button"
                onClick={() => setShowFactoryModal(true)}
                className="inline-flex items-center gap-1.5 rounded-2xl border border-emerald-500/35 bg-emerald-500/10 px-3 py-2 text-xs font-bold text-emerald-300 transition hover:bg-emerald-500/20"
              >
                <Factory className="h-3.5 w-3.5" />
                Usine Auto
              </button>
              <button
                type="button"
                onClick={handleToggleSelectAll}
                className="inline-flex items-center gap-1.5 rounded-2xl border border-white/10 bg-white/[0.04] px-3 py-2 text-xs font-bold text-zinc-200 transition hover:bg-white/10"
              >
                {selectedIds.length === realClips.length ? (
                  <CheckSquare className="h-3.5 w-3.5 text-pulse-cyan" />
                ) : (
                  <Square className="h-3.5 w-3.5 text-zinc-400" />
                )}
                {selectedIds.length > 0
                  ? `${selectedIds.length} sélectionné${selectedIds.length > 1 ? "s" : ""}`
                  : "Sélectionner"}
              </button>
            </>
          )}
          <div className="flex rounded-2xl border border-white/10 bg-white/[0.04] p-1 text-xs">
            <button
              type="button"
              onClick={() => setSortBy("score")}
              className={`rounded-xl px-3 py-1.5 font-bold transition ${
                sortBy === "score"
                  ? "bg-pulse-pink text-white shadow"
                  : "text-zinc-400"
              }`}
            >
              Score FYP
            </button>
            <button
              type="button"
              onClick={() => setSortBy("recent")}
              className={`rounded-xl px-3 py-1.5 font-bold transition ${
                sortBy === "recent"
                  ? "bg-pulse-pink text-white shadow"
                  : "text-zinc-400"
              }`}
            >
              Récents
            </button>
          </div>
        </div>
      </div>

      {/* Instant Search + Mode Filter Pills */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Rechercher un titre, #hashtag, sujet..."
            className="w-full rounded-2xl border border-white/10 bg-white/[0.04] py-2 pl-9 pr-8 text-xs text-white placeholder:text-zinc-500 outline-none transition focus:border-pulse-cyan/50 focus:bg-white/[0.06]"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              aria-label="Effacer la recherche"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-full p-0.5 text-zinc-400 hover:bg-white/10 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto pb-0.5">
          {MODE_FILTER_PILLS.map((pill) => {
            const count =
              pill.id === "all" ? clips.length : modeCounts[pill.id] || 0;
            if (pill.id !== "all" && count === 0) return null;
            const active = modeFilter === pill.id;
            return (
              <button
                key={pill.id}
                type="button"
                onClick={() => setModeFilter(pill.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-[11px] font-bold transition active:scale-95 ${
                  active
                    ? "border-pulse-cyan/50 bg-pulse-cyan/15 text-white shadow-[0_0_14px_rgba(37,244,238,0.18)]"
                    : "border-white/10 bg-white/[0.03] text-zinc-400 hover:border-white/20 hover:text-zinc-200"
                }`}
              >
                <span>{pill.label}</span>
                <span
                  className={`rounded-full px-1.5 py-0.2 text-[9px] tabular-nums ${
                    active ? "bg-pulse-cyan/25 text-pulse-cyan" : "bg-white/[0.06] text-zinc-500"
                  }`}
                >
                  {count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Batch Folder / Google Drive Export Bar */}
      {realClips.length > 0 && (
        <div className="studio-card flex flex-wrap items-center justify-between gap-3 rounded-2xl border-pulse-cyan/25 bg-gradient-to-r from-pulse-cyan/[0.07] via-[#11111B] to-emerald-500/[0.07] px-4 py-3">
          <div className="min-w-0">
            <p className="text-xs font-extrabold text-white">
              {selectedIds.length > 0
                ? `Pack de ${selectedIds.length} clip${selectedIds.length > 1 ? "s" : ""} sélectionné${selectedIds.length > 1 ? "s" : ""}`
                : `Exporter un dossier complet (Vidéo + Miniature 9:16 + Description)`}
            </p>
            <p className="text-[11px] text-zinc-400">
              {selectedIds.length > 0
                ? "Crée un dossier organisé avec chaque MP4, sa miniature JPG et sa description TikTok."
                : "Coche plusieurs clips (ex. ta série Partie 1→5) ou exporte les 5 derniers en 1 clic."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={exportingZip}
              onClick={() => {
                const ids =
                  selectedIds.length > 0
                    ? selectedIds
                    : sortedClips
                        .filter((c) => !c.isDemo)
                        .slice(0, 5)
                        .map((c) => c.id);
                handleDownloadBatchZip(ids);
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-amber-400/35 bg-amber-400/15 px-3.5 py-2 text-xs font-extrabold text-amber-200 transition hover:bg-amber-400/25 disabled:opacity-50"
            >
              {exportingZip ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <FolderArchive className="h-3.5 w-3.5" />
              )}
              {selectedIds.length > 0
                ? `Télécharger Dossier (${selectedIds.length})`
                : "Dossier Top 5 (.zip)"}
            </button>
            <button
              type="button"
              disabled={exportingDriveId !== null}
              onClick={() => {
                const ids =
                  selectedIds.length > 0
                    ? selectedIds
                    : sortedClips
                        .filter((c) => !c.isDemo)
                        .slice(0, 5)
                        .map((c) => c.id);
                handleExportDrive(ids, "", "batch");
              }}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-extrabold text-black shadow transition hover:bg-emerald-400 disabled:opacity-50"
            >
              {exportingDriveId === "batch" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CloudUpload className="h-3.5 w-3.5" />
              )}
              {selectedIds.length > 0
                ? `Envoyer dans Drive (${selectedIds.length})`
                : "Envoyer Top 5 dans Drive"}
            </button>
          </div>
        </div>
      )}

      {driveBanner && (
        <div
          className={`flex flex-wrap items-center justify-between gap-2 rounded-2xl border px-4 py-3 text-xs ${
            driveBanner.type === "error"
              ? "border-red-500/35 bg-red-500/10 text-red-200"
              : "border-emerald-500/35 bg-emerald-500/10 text-emerald-200"
          }`}
        >
          <span className="font-semibold">{driveBanner.text}</span>
          <div className="flex items-center gap-2">
            {driveBanner.result?.folderUrl && (
              <a
                href={driveBanner.result.folderUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-xl bg-emerald-500 px-3 py-1.5 text-[11px] font-extrabold text-black hover:bg-emerald-400"
              >
                Ouvrir Google Drive
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
            {driveBanner.needsSetup && onOpenSettings && (
              <button
                type="button"
                onClick={onOpenSettings}
                className="rounded-xl bg-white/15 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-white/25"
              >
                Configurer Google Drive
              </button>
            )}
            <button
              type="button"
              onClick={() => setDriveBanner(null)}
              className="rounded-lg p-1 text-white/60 hover:text-white"
              aria-label="Fermer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {filteredClips.length === 0 ? (
        <div className="studio-card flex flex-col items-center justify-center rounded-3xl border-dashed px-6 py-14 text-center">
          <Search className="mb-3 h-7 w-7 text-zinc-500" />
          <p className="text-sm font-bold text-white">
            Aucun clip ne correspond à ce filtre
          </p>
          <p className="mt-1 text-xs text-zinc-400">
            Essaie un autre mot-clé ou réinitialise la catégorie sélectionnée.
          </p>
          <button
            type="button"
            onClick={() => {
              setSearchQuery("");
              setModeFilter("all");
            }}
            className="mt-4 rounded-xl border border-pulse-cyan/40 bg-pulse-cyan/15 px-4 py-2 text-xs font-bold text-pulse-cyan hover:bg-pulse-cyan/25"
          >
            Afficher les {clips.length} clips
          </button>
        </div>
      ) : (
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {filteredClips.map((clip) => {
          const isChecked = selectedIds.includes(clip.id);
          return (
          <article
            key={clip.id}
            className={`studio-card studio-card-hover flex flex-col justify-between overflow-hidden rounded-3xl transition ${
              isChecked
                ? "border-pulse-cyan/60 ring-1 ring-pulse-cyan/40"
                : "hover:border-white/20"
            }`}
          >
            <div className="flex items-start gap-3 p-3.5">
              <div className="relative aspect-[9/16] w-24 shrink-0 self-start overflow-hidden rounded-2xl bg-black ring-1 ring-white/10 sm:w-28">
                <button
                  type="button"
                  onClick={() => setSelectedClip(clip)}
                  className="group relative h-full w-full"
                >
                  <img
                    src={clip.coverUrl || clip.thumbnailUrl}
                    alt={clip.title}
                    className="h-full w-full object-cover opacity-90 transition duration-300 group-hover:scale-105"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-transparent to-black/30" />

                  <div className="absolute inset-0 flex items-center justify-center">
                    <div className="flex h-10 w-10 items-center justify-center rounded-full bg-black/45 backdrop-blur-md ring-1 ring-white/25 transition group-hover:scale-110">
                      <Play className="ml-0.5 h-5 w-5 fill-white text-white" />
                    </div>
                  </div>

                  <span className="absolute bottom-1.5 right-1.5 rounded-md bg-black/80 px-1.5 py-0.5 text-[10px] font-bold tabular-nums text-white">
                    {Math.round(clip.duration)}s
                  </span>
                </button>
                {!clip.isDemo && (
                  <button
                    type="button"
                    aria-label="Sélectionner ce clip"
                    onClick={() => toggleSelect(clip.id)}
                    className={`absolute left-1.5 top-1.5 z-10 flex h-6 w-6 items-center justify-center rounded-lg backdrop-blur-md transition ${
                      isChecked
                        ? "bg-pulse-cyan text-black shadow"
                        : "bg-black/60 text-white/80 hover:bg-black/85"
                    }`}
                  >
                    {isChecked ? (
                      <Check className="h-3.5 w-3.5 stroke-[3]" />
                    ) : (
                      <Square className="h-3.5 w-3.5" />
                    )}
                  </button>
                )}
              </div>

              <div className="flex min-w-0 flex-1 flex-col justify-between">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full bg-gradient-to-r px-2.5 py-0.5 text-[11px] font-black ${scoreColor(
                          clip.viralScore
                        )}`}
                      >
                        <Flame className="h-3 w-3" />
                        {clip.viralScore}/100
                      </span>
                      {clip.montageMode === "story_voiceover" && (
                        <span className="rounded-full bg-pulse-violet/25 px-2 py-0.5 text-[9px] font-bold text-pulse-cyan">
                          Histoire Voix-Off
                        </span>
                      )}
                      {clip.montageMode === "music_breakdown" && (
                        <span className="rounded-full bg-pulse-pink/25 px-2 py-0.5 text-[9px] font-bold text-pulse-pink">
                          Décryptage Clip
                        </span>
                      )}
                      {clip.montageMode === "motion_2d" && (
                        <span className="rounded-full bg-amber-400/20 px-2 py-0.5 text-[9px] font-bold text-amber-300">
                          Morale 2D
                        </span>
                      )}
                      {clip.montageMode === "edit_core" && (
                        <span className="rounded-full bg-gradient-to-r from-pulse-pink/30 to-pulse-cyan/30 px-2 py-0.5 text-[9px] font-bold text-white">
                          Edit / Core
                        </span>
                      )}
                      {clip.montageMode === "reportage_series" && (
                        <span className="rounded-full bg-rose-500/25 px-2 py-0.5 text-[9px] font-bold text-rose-200">
                          Série Reportage
                        </span>
                      )}
                      {clip.montageMode === "sport_highlights" && (
                        <span className="whitespace-nowrap rounded-full bg-amber-500/25 px-2 py-0.5 text-[9px] font-bold text-amber-200">
                          Highlights Sport 🥊
                        </span>
                      )}
                      {clip.montageMode === "satisfying_ball" && (
                        <span className="whitespace-nowrap rounded-full bg-cyan-500/25 px-2 py-0.5 text-[9px] font-bold text-cyan-200">
                          Balle Néon
                        </span>
                      )}
                      {clip.montageMode === "meme_pov" && (
                        <span className="whitespace-nowrap rounded-full bg-amber-400/25 px-2 py-0.5 text-[9px] font-bold text-amber-200">
                          Mème POV 💀
                        </span>
                      )}
                    </div>
                    <div className="flex shrink-0 items-center gap-0.5">
                      <button
                        type="button"
                        title="Programmer au prochain pic TikTok (1/jour)"
                        aria-label="Programmer ce clip"
                        onClick={() => onScheduleClip(clip)}
                        className="rounded-lg p-1 text-emerald-400 transition hover:bg-emerald-500/15"
                      >
                        <CalendarClock className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Éditer le clip"
                        onClick={() => setEditingClip(clip)}
                        className="rounded-lg p-1 text-pulse-cyan transition hover:bg-pulse-cyan/15"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Supprimer le clip"
                        onClick={() => onDeleteClip(clip.id)}
                        className="rounded-lg p-1 text-zinc-500 transition hover:bg-white/10 hover:text-red-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  <h3 className="mt-2 line-clamp-2 text-sm font-bold leading-snug text-white">
                    {clip.title}
                  </h3>

                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-zinc-400">
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <Clock className="h-3 w-3 text-pulse-cyan" />
                      {formatSec(clip.startTime)} → {formatSec(clip.endTime)}
                    </span>
                    {clip.musicPreset && clip.musicPreset !== "none" && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-pulse-violet/15 px-1.5 py-0.5 text-[10px] font-semibold text-pulse-cyan">
                        <Music2 className="h-2.5 w-2.5" />
                        {getMusicName(clip)}
                      </span>
                    )}
                  </div>

                  <p className="mt-2 line-clamp-2 text-[11px] leading-relaxed text-zinc-400">
                    {clip.reason}
                  </p>
                </div>

                <div className="mt-3 grid grid-cols-4 gap-1">
                  {[
                    { label: "Hook", val: clip.scoreBreakdown.hook },
                    { label: "Rétent.", val: clip.scoreBreakdown.retention },
                    { label: "Émot.", val: clip.scoreBreakdown.emotion },
                    { label: "Rythme", val: clip.scoreBreakdown.pacing },
                  ].map((m) => (
                    <div
                      key={m.label}
                      className="rounded-lg bg-black/45 px-1 py-1 text-center"
                    >
                      <div className="text-[10px] font-black tabular-nums text-white">
                        {m.val}
                      </div>
                      <div className="text-[9px] text-zinc-500">{m.label}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="border-t border-white/[0.07] bg-black/35 px-4 py-3">
              <p className="line-clamp-2 text-xs text-zinc-300">
                {clip.captionText}
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {clip.hashtags.map((tag, idx) => (
                  <span
                    key={`${tag}-${idx}`}
                    className="text-[11px] font-semibold text-pulse-cyan/90"
                  >
                    {tag}
                  </span>
                ))}
              </div>

              <div className="mt-3 grid grid-cols-4 gap-1.5">
                <button
                  type="button"
                  onClick={() => setEditingClip(clip)}
                  className="flex items-center justify-center gap-1 rounded-xl border border-pulse-cyan/35 bg-pulse-cyan/10 py-2 text-[11px] font-bold text-pulse-cyan transition hover:bg-pulse-cyan/20 active:scale-95"
                >
                  <Pencil className="h-3 w-3" />
                  Éditer
                </button>

                <button
                  type="button"
                  title="Copier légende + hashtags + 1er commentaire viral"
                  onClick={() => handleCopyCaption(clip)}
                  className="flex items-center justify-center gap-1 rounded-xl border border-white/10 bg-white/[0.05] py-2 text-[11px] font-semibold text-white transition hover:bg-white/10 active:scale-95"
                >
                  {copiedId === clip.id ? (
                    <>
                      <Check className="h-3 w-3 text-emerald-400" />
                      Pack OK
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3 text-zinc-300" />
                      Pack
                    </>
                  )}
                </button>

                {!clip.isDemo ? (
                  <button
                    type="button"
                    title="Transfert Express iPhone 18 Pro par QR Code"
                    onClick={() => setQrClip(clip)}
                    className="flex items-center justify-center gap-1 rounded-xl border border-white/10 bg-white/[0.05] py-2 text-[11px] font-semibold text-white transition hover:bg-white/10 active:scale-95"
                  >
                    <QrCode className="h-3 w-3 text-pulse-cyan" />
                    iPhone
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleShare(clip)}
                    className="flex items-center justify-center gap-1 rounded-xl border border-white/10 bg-white/[0.05] py-2 text-[11px] font-semibold text-white transition hover:bg-white/10 active:scale-95"
                  >
                    <Share2 className="h-3 w-3 text-pulse-cyan" />
                    Partager
                  </button>
                )}

                {clip.videoUrl ? (
                  <a
                    href={getClipDownloadUrl(clip.id)}
                    download={`${clip.id}.mp4`}
                    className="flex items-center justify-center gap-1 rounded-xl bg-pulse-pink py-2 text-[11px] font-bold text-white shadow transition hover:bg-rose-500 active:scale-95"
                  >
                    <Download className="h-3 w-3" />
                    MP4
                  </a>
                ) : (
                  <button
                    type="button"
                    onClick={() => setSelectedClip(clip)}
                    className="flex items-center justify-center gap-1 rounded-xl bg-pulse-pink py-2 text-[11px] font-bold text-white shadow transition hover:bg-rose-500 active:scale-95"
                  >
                    <Play className="h-3 w-3 fill-white" />
                    Voir
                  </button>
                )}
              </div>

              {!clip.isDemo && (
                <div className="mt-2 grid grid-cols-3 gap-1.5">
                  <button
                    type="button"
                    onClick={() => openCoverModal(clip)}
                    className="flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-amber-400/30 bg-amber-400/10 py-1.5 text-[10px] font-bold text-amber-200 transition hover:bg-amber-400/20"
                  >
                    <ImageIcon className="h-3 w-3 shrink-0" />
                    Cover
                  </button>
                  <a
                    href={getClipPackUrl(clip.id)}
                    download={`${clip.id}-dossier.zip`}
                    title="Télécharger le dossier complet (.zip) : vidéo + miniature 9:16 + description.txt"
                    className="flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-white/15 bg-white/[0.06] py-1.5 text-[10px] font-bold text-white transition hover:bg-white/15"
                  >
                    <FolderArchive className="h-3 w-3 shrink-0 text-pulse-cyan" />
                    Dossier
                  </a>
                  <button
                    type="button"
                    disabled={exportingDriveId !== null}
                    onClick={() =>
                      handleExportDrive([clip.id], clip.title, clip.id)
                    }
                    title="Envoyer le dossier (vidéo + miniature + description) dans Google Drive"
                    className="flex items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-emerald-500/35 bg-emerald-500/15 py-1.5 text-[10px] font-bold text-emerald-300 transition hover:bg-emerald-500/25 disabled:opacity-50"
                  >
                    {exportingDriveId === clip.id ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <CloudUpload className="h-3 w-3 shrink-0" />
                    )}
                    Drive
                  </button>
                </div>
              )}
            </div>
          </article>
          );
        })}
      </div>
      )}

      {/* Pro Vertical 9:16 Player Modal */}
      {selectedClip && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4 backdrop-blur-xl"
          onClick={() => setSelectedClip(null)}
        >
          {selectedPlayerIndex > 0 && (
            <button
              type="button"
              aria-label="Clip précédent"
              onClick={(e) => {
                e.stopPropagation();
                setSelectedClip(filteredClips[selectedPlayerIndex - 1]);
              }}
              className="mr-3 hidden h-11 w-11 items-center justify-center rounded-full border border-white/15 bg-white/10 text-white backdrop-blur-md transition hover:scale-105 hover:bg-white/20 sm:flex"
            >
              <ChevronLeft className="h-5 w-5" />
            </button>
          )}

          <div
            className="animate-modal-in relative flex max-h-[92vh] w-full max-w-sm flex-col overflow-hidden rounded-[2.4rem] border border-white/15 bg-[#0F0F17] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            {selectedPlayerIndex >= 0 && filteredClips.length > 1 && (
              <div className="absolute left-3.5 top-3.5 z-20 rounded-full border border-white/15 bg-black/65 px-2.5 py-1 text-[10px] font-bold tabular-nums text-white backdrop-blur">
                {selectedPlayerIndex + 1} / {filteredClips.length}
              </div>
            )}
            <button
              type="button"
              aria-label="Fermer"
              onClick={() => setSelectedClip(null)}
              className="absolute right-3.5 top-3.5 z-20 flex h-9 w-9 items-center justify-center rounded-full bg-black/65 text-white ring-1 ring-white/15 backdrop-blur transition hover:bg-black/85"
            >
              <X className="h-5 w-5" />
            </button>

            <div className="relative aspect-[9/16] w-full bg-black">
              {selectedClip.videoUrl ? (
                <video
                  key={selectedClip.videoUrl}
                  src={selectedClip.videoUrl}
                  poster={selectedClip.thumbnailUrl}
                  controls
                  autoPlay
                  playsInline
                  className="h-full w-full object-cover"
                />
              ) : (
                <>
                  <img
                    src={selectedClip.thumbnailUrl}
                    alt={selectedClip.title}
                    className="h-full w-full object-cover opacity-75"
                  />
                  <div className="absolute inset-0 bg-gradient-to-b from-black/55 via-transparent to-black/90" />

                  {selectedClip.titleOverlayMode !== "none" && (
                    <div className="absolute left-5 right-14 top-12 rounded-2xl bg-pulse-pink px-3.5 py-2 text-center text-sm font-black tracking-wide text-white shadow-neonPink">
                      {selectedClip.hookText || selectedClip.title}
                    </div>
                  )}

                  <div className="absolute inset-x-6 bottom-32 text-center">
                    <p className="animate-caption-pop text-lg font-black uppercase leading-snug text-yellow-300 drop-shadow-[0_3px_4px_rgba(0,0,0,0.95)]">
                      « {selectedClip.transcriptExcerpt} »
                    </p>
                  </div>

                  {selectedClip.watermarkText && (
                    <div className="absolute inset-x-0 bottom-14 text-center text-xs font-bold text-white/80 drop-shadow">
                      {selectedClip.watermarkText}
                    </div>
                  )}

                  {selectedClip.musicPreset &&
                    selectedClip.musicPreset !== "none" && (
                      <button
                        type="button"
                        onClick={() => {
                          if (demoPlayingMusic) {
                            stopMusicPreview();
                            setDemoPlayingMusic(false);
                          } else {
                            setDemoPlayingMusic(true);
                            playMusicPreview(
                              selectedClip.musicPreset || "auto_ai",
                              0.28,
                              () => setDemoPlayingMusic(false)
                            );
                          }
                        }}
                        className="absolute bottom-[5.5rem] left-1/2 flex -translate-x-1/2 items-center gap-2 rounded-full border border-pulse-cyan/40 bg-black/75 px-4 py-2 text-xs font-bold text-pulse-cyan backdrop-blur"
                      >
                        {demoPlayingMusic ? (
                          <Pause className="h-3.5 w-3.5 fill-current" />
                        ) : (
                          <Play className="h-3.5 w-3.5 fill-current" />
                        )}
                        {demoPlayingMusic
                          ? "Stop musique"
                          : `Écouter : ${getMusicName(selectedClip)}`}
                      </button>
                    )}
                </>
              )}
            </div>

            <div className="flex items-center justify-between gap-2 bg-[#0F0F17] p-4">
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-bold text-white">
                  {selectedClip.title}
                </p>
                <p className="text-[11px] text-zinc-400">
                  Score : {selectedClip.viralScore}/100 •{" "}
                  {Math.round(selectedClip.duration)}s
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  onClick={() => setEditingClip(selectedClip)}
                  className="flex items-center gap-1 rounded-xl border border-pulse-cyan/40 bg-pulse-cyan/15 px-3 py-2 text-xs font-bold text-pulse-cyan"
                >
                  <Pencil className="h-3.5 w-3.5" />
                  Éditer
                </button>
                {selectedClip.videoUrl && (
                  <a
                    href={getClipDownloadUrl(selectedClip.id)}
                    download={`${selectedClip.id}.mp4`}
                    className="rounded-xl bg-pulse-pink px-3.5 py-2 text-xs font-bold text-white"
                  >
                    MP4
                  </a>
                )}
              </div>
            </div>
          </div>

          {selectedPlayerIndex >= 0 &&
            selectedPlayerIndex < filteredClips.length - 1 && (
              <button
                type="button"
                aria-label="Clip suivant"
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedClip(filteredClips[selectedPlayerIndex + 1]);
                }}
                className="ml-3 hidden h-11 w-11 items-center justify-center rounded-full border border-white/15 bg-white/10 text-white backdrop-blur-md transition hover:scale-105 hover:bg-white/20 sm:flex"
              >
                <ChevronRight className="h-5 w-5" />
              </button>
            )}
        </div>
      )}

      {/* Instant iPhone 18 Pro QR Code Transfer Modal */}
      {qrClip && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4 backdrop-blur-xl"
          onClick={() => setQrClip(null)}
        >
          <div
            className="w-full max-w-sm rounded-3xl border border-white/15 bg-[#10101A] p-5 text-center shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2 text-left">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-pulse-cyan/15 text-pulse-cyan">
                  <Smartphone className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-black text-white">
                    Transfert Express iPhone
                  </h3>
                  <p className="text-[11px] text-zinc-400">
                    Scanne avec l&apos;appareil photo (même Wi-Fi)
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setQrClip(null)}
                className="flex h-8 w-8 items-center justify-center rounded-full bg-white/10 text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mx-auto my-4 inline-block rounded-2xl bg-white p-3 shadow-neonCyan">
              <img
                src={getClipQrUrl(qrClip.id)}
                alt="QR Code téléchargement iPhone"
                className="h-52 w-52 object-contain"
              />
            </div>

            <p className="line-clamp-1 text-xs font-bold text-white">
              {qrClip.title}
            </p>
            <p className="mt-1 text-[11px] text-zinc-400">
              Ouvre le lien dans Safari → touche <strong>Télécharger</strong> →
              Enregistrer la vidéo dans Photos.
            </p>

            <div className="mt-4 grid grid-cols-2 gap-2">
              <a
                href={getClipCoverUrl(qrClip.id)}
                download={`cover-${qrClip.id}.jpg`}
                className="flex items-center justify-center gap-1.5 rounded-xl border border-amber-400/35 bg-amber-400/10 py-2.5 text-xs font-bold text-amber-300"
              >
                <ImageIcon className="h-3.5 w-3.5" />
                Cover 9:16
              </a>
              <a
                href={getClipDownloadUrl(qrClip.id)}
                download={`${qrClip.id}.mp4`}
                className="flex items-center justify-center gap-1.5 rounded-xl bg-pulse-pink py-2.5 text-xs font-bold text-white"
              >
                <Download className="h-3.5 w-3.5" />
                Télécharger MP4
              </a>
            </div>
          </div>
        </div>
      )}

      {/* Miniature 9:16 Studio Preview & Customizer Modal */}
      {coverModalClip && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4 backdrop-blur-xl"
          onClick={() => setCoverModalClip(null)}
        >
          <div
            className="grid max-h-[92vh] w-full max-w-2xl grid-cols-1 gap-5 overflow-y-auto rounded-3xl border border-white/15 bg-[#10101A] p-5 shadow-2xl md:grid-cols-12"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex flex-col items-center justify-center md:col-span-5">
              <div className="relative aspect-[9/16] w-full max-w-[240px] overflow-hidden rounded-2xl bg-black ring-1 ring-white/15 shadow-2xl">
                <img
                  key={coverPreviewUrl}
                  src={coverPreviewUrl}
                  alt={`Miniature ${coverModalClip.title}`}
                  className="h-full w-full object-cover"
                />
                {regeneratingCover && (
                  <div className="absolute inset-0 flex items-center justify-center bg-black/65 backdrop-blur-sm">
                    <Loader2 className="h-8 w-8 animate-spin text-pulse-cyan" />
                  </div>
                )}
              </div>
              <p className="mt-2 text-[10px] text-zinc-400">
                1080×1920 • Zone sûre grille profil TikTok 3:4
              </p>
            </div>

            <div className="flex flex-col justify-between space-y-4 md:col-span-7">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-black text-white">
                      Miniature 9:16 &amp; Pack Drive
                    </h3>
                    <p className="text-xs text-zinc-400">
                      Personnalise le style ou le texte de ta miniature, puis télécharge le dossier complet.
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label="Fermer"
                    onClick={() => setCoverModalClip(null)}
                    className="flex h-8 w-8 items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="mt-4 space-y-3">
                  <div>
                    <label className="mb-1.5 block text-[11px] font-bold text-zinc-300">
                      Texte affiché sur la miniature
                    </label>
                    <input
                      type="text"
                      value={coverHeadline}
                      onChange={(e) => setCoverHeadline(e.target.value)}
                      placeholder="Ex: 70° DE PENTE : LA MORT EN FACE"
                      className="w-full rounded-xl border border-white/15 bg-black/50 px-3 py-2.5 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
                    />
                  </div>

                  <div>
                    <div className="mb-1.5 flex items-center justify-between">
                      <label className="text-[11px] font-bold text-zinc-300">
                        Choisir le plan exact (6 frames de ta vidéo)
                      </label>
                      {loadingFrames && (
                        <span className="text-[10px] text-pulse-cyan">
                          Extraction...
                        </span>
                      )}
                    </div>
                    {coverFrames.length > 0 && (
                      <div className="grid grid-cols-6 gap-1.5">
                        {coverFrames.map((fr) => {
                          const isChosen =
                            selectedFramePct !== null
                              ? Math.abs(selectedFramePct - fr.pct) < 0.01
                              : fr.isBest;
                          return (
                            <button
                              key={fr.index}
                              type="button"
                              onClick={() => {
                                setSelectedFramePct(fr.pct);
                                handleRegenerateCover(coverStyle, fr.pct);
                              }}
                              className={`group relative aspect-[9/16] overflow-hidden rounded-lg bg-black ring-2 transition ${
                                isChosen
                                  ? "ring-pulse-cyan shadow-neonCyan"
                                  : "ring-white/10 hover:ring-white/40"
                              }`}
                            >
                              <img
                                src={fr.url}
                                alt={`Frame ${fr.index + 1}`}
                                className="h-full w-full object-cover"
                              />
                              {fr.isBest && (
                                <span className="absolute left-0.5 top-0.5 flex items-center gap-0.5 rounded bg-amber-400 px-1 py-0.5 text-[8px] font-black text-black">
                                  <Star className="h-2 w-2 fill-black" />
                                  IA
                                </span>
                              )}
                              <span className="absolute bottom-0.5 right-0.5 rounded bg-black/75 px-1 text-[8px] font-bold tabular-nums text-white">
                                {formatSec(fr.timeSec)}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <div>
                    <label className="mb-1.5 block text-[11px] font-bold text-zinc-300">
                      Thème de miniature par niche
                    </label>
                    <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
                      {COVER_THEME_LIST.map((st) => (
                        <button
                          key={st.id}
                          type="button"
                          onClick={() => {
                            setCoverStyle(st.id);
                            handleRegenerateCover(st.id, selectedFramePct);
                          }}
                          className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-[11px] font-bold transition ${
                            coverStyle === st.id
                              ? "bg-pulse-cyan text-black shadow"
                              : "border border-white/10 bg-black/40 text-zinc-300 hover:text-white"
                          }`}
                        >
                          <span className={`h-2 w-2 rounded-full ${st.dot}`} />
                          {st.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <button
                    type="button"
                    disabled={regeneratingCover}
                    onClick={() => handleRegenerateCover()}
                    className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-pulse-cyan/40 bg-pulse-cyan/15 py-2.5 text-xs font-extrabold text-pulse-cyan transition hover:bg-pulse-cyan/25 disabled:opacity-50"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${regeneratingCover ? "animate-spin" : ""}`}
                    />
                    {regeneratingCover
                      ? "Génération de la miniature..."
                      : "Appliquer le texte & régénérer"}
                  </button>
                </div>

                <div className="mt-4 rounded-2xl border border-white/10 bg-black/40 p-3">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-zinc-400">
                    Description incluse dans description.txt
                  </p>
                  <p className="mt-1 line-clamp-3 text-xs text-zinc-200">
                    {coverModalClip.captionText}
                  </p>
                  <p className="mt-1 truncate text-[11px] font-semibold text-pulse-cyan">
                    {coverModalClip.hashtags.join(" ")}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <a
                  href={getClipCoverUrl(coverModalClip.id)}
                  download={`miniature-${coverModalClip.id}.jpg`}
                  className="flex items-center justify-center gap-1.5 rounded-xl border border-amber-400/35 bg-amber-400/15 py-2.5 text-xs font-extrabold text-amber-200 hover:bg-amber-400/25"
                >
                  <ImageIcon className="h-3.5 w-3.5" />
                  Miniature JPG
                </a>
                <a
                  href={getClipPackUrl(coverModalClip.id)}
                  download={`${coverModalClip.id}-dossier.zip`}
                  className="flex items-center justify-center gap-1.5 rounded-xl bg-pulse-pink py-2.5 text-xs font-extrabold text-white shadow hover:bg-rose-500"
                >
                  <FolderArchive className="h-3.5 w-3.5" />
                  Dossier (.zip)
                </a>
                <button
                  type="button"
                  disabled={exportingDriveId !== null}
                  onClick={() =>
                    handleExportDrive(
                      [coverModalClip.id],
                      coverModalClip.title,
                      `modal-${coverModalClip.id}`
                    )
                  }
                  className="flex items-center justify-center gap-1.5 rounded-xl bg-emerald-500 py-2.5 text-xs font-extrabold text-black hover:bg-emerald-400 disabled:opacity-50"
                >
                  {exportingDriveId === `modal-${coverModalClip.id}` ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <CloudUpload className="h-3.5 w-3.5" />
                  )}
                  Envoyer Drive
                </button>
              </div>
            </div>
          </div>

          {selectedPlayerIndex >= 0 &&
            selectedPlayerIndex < filteredClips.length - 1 && (
              <button
                type="button"
                aria-label="Clip suivant"
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedClip(filteredClips[selectedPlayerIndex + 1]);
                }}
                className="ml-3 hidden h-11 w-11 items-center justify-center rounded-full border border-white/15 bg-white/10 text-white backdrop-blur-md transition hover:scale-105 hover:bg-white/20 sm:flex"
              >
                <ChevronRight className="h-5 w-5" />
              </button>
            )}
        </div>
      )}

      {/* TikTok 3-Column Profile Grid Preview Modal (@clip.rd54) */}
      {showProfileGrid && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4 backdrop-blur-xl"
          onClick={() => setShowProfileGrid(false)}
        >
          <div
            className="flex max-h-[92vh] w-full max-w-md flex-col overflow-hidden rounded-[2.4rem] border border-white/15 bg-[#09090F] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-white/10 px-5 py-3.5">
              <div>
                <p className="text-sm font-black text-white">
                  Aperçu Profil TikTok
                </p>
                <p className="text-[10px] text-zinc-400">
                  Clique sur n&apos;importe quelle miniature pour changer son cadre ou thème
                </p>
              </div>
              <button
                type="button"
                aria-label="Fermer"
                onClick={() => setShowProfileGrid(false)}
                className="flex h-8 w-8 items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto">
              {/* Mock TikTok Profile Header */}
              <div className="flex flex-col items-center px-5 py-4 text-center">
                <div className="flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-tr from-pulse-pink via-pulse-violet to-pulse-cyan text-lg font-black text-white ring-2 ring-white/20">
                  RD
                </div>
                <p className="mt-2 text-sm font-black text-white">
                  {sortedClips[0]?.watermarkText || "@clip.rd54"}
                </p>
                <p className="text-[11px] text-zinc-400">
                  Reportages • Mindset • Edits • Clips Viraux 🔥
                </p>
                <div className="mt-3 flex items-center gap-6 text-center">
                  <div>
                    <p className="text-xs font-black text-white">
                      {sortedClips.length}
                    </p>
                    <p className="text-[10px] text-zinc-500">Vidéos prêtes</p>
                  </div>
                  <div>
                    <p className="text-xs font-black text-pulse-cyan">
                      {Math.round(
                        sortedClips.reduce((acc, c) => acc + c.viralScore, 0) /
                          Math.max(1, sortedClips.length)
                      )}
                      /100
                    </p>
                    <p className="text-[10px] text-zinc-500">Score FYP moy.</p>
                  </div>
                  <div>
                    <p className="text-xs font-black text-white">3:4</p>
                    <p className="text-[10px] text-zinc-500">Grille TikTok</p>
                  </div>
                </div>
              </div>

              {/* 3-column exact TikTok 3:4 tile grid */}
              <div className="grid grid-cols-3 gap-0.5 bg-black pb-6">
                {sortedClips.slice(0, 18).map((clip) => (
                  <button
                    key={clip.id}
                    type="button"
                    onClick={() => {
                      setShowProfileGrid(false);
                      openCoverModal(clip);
                    }}
                    className="group relative aspect-[3/4] overflow-hidden bg-zinc-900"
                  >
                    <img
                      src={clip.coverUrl || clip.thumbnailUrl}
                      alt={clip.title}
                      className="h-full w-full object-cover transition duration-200 group-hover:scale-105"
                    />
                    <div className="absolute inset-0 bg-black/0 transition group-hover:bg-black/25" />
                    <span className="absolute bottom-1 left-1.5 flex items-center gap-0.5 text-[10px] font-extrabold text-white drop-shadow-[0_1px_3px_rgba(0,0,0,0.95)]">
                      <Play className="h-2.5 w-2.5 fill-white" />
                      {(clip.viralScore * 1.4).toFixed(1)}K
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {selectedPlayerIndex >= 0 &&
            selectedPlayerIndex < filteredClips.length - 1 && (
              <button
                type="button"
                aria-label="Clip suivant"
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedClip(filteredClips[selectedPlayerIndex + 1]);
                }}
                className="ml-3 hidden h-11 w-11 items-center justify-center rounded-full border border-white/15 bg-white/10 text-white backdrop-blur-md transition hover:scale-105 hover:bg-white/20 sm:flex"
              >
                <ChevronRight className="h-5 w-5" />
              </button>
            )}
        </div>
      )}

      {/* Usine Auto -> Drive Modal */}
      {showFactoryModal && (
        <FactoryQueueModal
          onClose={() => setShowFactoryModal(false)}
          onClipsChanged={onClipsChanged}
          onOpenSettings={onOpenSettings}
          onNotify={onNotify}
        />
      )}

      {/* Pro Clip Editor Modal */}
      {editingClip && (
        <ClipEditorModal
          clip={editingClip}
          onClose={() => setEditingClip(null)}
          onSave={onEditClip}
        />
      )}
    </div>
  );
}
