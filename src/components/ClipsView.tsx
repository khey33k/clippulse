import { useEffect, useRef, useState } from "react";
import {
  CalendarClock,
  Check,
  Clock,
  Copy,
  Download,
  Flame,
  Image as ImageIcon,
  Music2,
  Pause,
  Pencil,
  Play,
  QrCode,
  Share2,
  Smartphone,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { ClipEditorModal } from "@/components/ClipEditorModal";
import { MUSIC_TRACKS } from "@/data/demoData";
import { getClipCoverUrl, getClipDownloadUrl, getClipQrUrl } from "@/lib/api";
import { playMusicPreview, stopMusicPreview } from "@/lib/audioPreview";
import { ClipItem, EditClipPayload } from "@/types/clip";

interface ClipsViewProps {
  clips: ClipItem[];
  onDeleteClip: (id: string) => void;
  onEditClip: (id: string, payload: EditClipPayload) => Promise<void>;
  onScheduleClip: (clip: ClipItem) => void;
  onGoCreate: () => void;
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
}: ClipsViewProps) {
  const [selectedClip, setSelectedClip] = useState<ClipItem | null>(null);
  const [editingClip, setEditingClip] = useState<ClipItem | null>(null);
  const [qrClip, setQrClip] = useState<ClipItem | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<"score" | "recent">("recent");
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
  }, [selectedClip, qrClip, editingClip, clips]);

  const sortedClips = [...clips].sort((a, b) =>
    sortBy === "score"
      ? b.viralScore - a.viralScore
      : new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()
  );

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
          <h2 className="text-xl font-black tracking-tight text-white lg:text-2xl">
            Bibliothèque de Clips ({clips.length})
          </h2>
          <p className="text-xs text-zinc-400 lg:text-sm">
            Clique sur <strong>Éditer</strong> sur n&apos;importe quelle vidéo
            pour changer son titre, sa musique ou son découpage.
          </p>
        </div>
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

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {sortedClips.map((clip) => (
          <article
            key={clip.id}
            className="studio-card flex flex-col justify-between overflow-hidden rounded-3xl transition hover:border-white/20"
          >
            <div className="flex gap-3.5 p-4">
              <button
                type="button"
                onClick={() => setSelectedClip(clip)}
                className="group relative aspect-[9/16] w-28 shrink-0 overflow-hidden rounded-2xl bg-black ring-1 ring-white/10"
              >
                <img
                  src={clip.thumbnailUrl}
                  alt={clip.title}
                  className="h-full w-full object-cover opacity-85 transition duration-300 group-hover:scale-105"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/20 to-black/45" />

                {clip.hookText && clip.titleOverlayMode !== "none" && (
                  <div className="absolute left-1.5 right-1.5 top-2 rounded-md bg-pulse-pink/90 px-1.5 py-0.5 text-center text-[8px] font-black leading-tight text-white shadow">
                    {clip.hookText}
                  </div>
                )}

                <div className="absolute inset-0 flex items-center justify-center">
                  <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white/20 backdrop-blur-md transition group-hover:scale-110">
                    <Play className="ml-0.5 h-5 w-5 fill-white text-white" />
                  </div>
                </div>

                {clip.watermarkText && (
                  <div className="absolute inset-x-0 bottom-5 text-center text-[7px] font-bold text-white/80 drop-shadow">
                    {clip.watermarkText}
                  </div>
                )}

                <span className="absolute bottom-1.5 right-1.5 rounded-md bg-black/80 px-1.5 py-0.5 text-[10px] font-bold tabular-nums text-white">
                  {Math.round(clip.duration)}s
                </span>
              </button>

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
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        title="Programmer au prochain pic TikTok (1/jour)"
                        aria-label="Programmer ce clip"
                        onClick={() => onScheduleClip(clip)}
                        className="rounded-lg p-1.5 text-emerald-400 transition hover:bg-emerald-500/15"
                      >
                        <CalendarClock className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Éditer le clip"
                        onClick={() => setEditingClip(clip)}
                        className="rounded-lg p-1.5 text-pulse-cyan transition hover:bg-pulse-cyan/15"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Supprimer le clip"
                        onClick={() => onDeleteClip(clip.id)}
                        className="rounded-lg p-1.5 text-zinc-500 transition hover:bg-white/10 hover:text-red-400"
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
                <div className="mt-1.5 flex items-center justify-between gap-2 text-[10px]">
                  <a
                    href={getClipCoverUrl(clip.id)}
                    download={`cover-${clip.id}.jpg`}
                    className="inline-flex items-center gap-1 text-zinc-400 transition hover:text-amber-300"
                  >
                    <ImageIcon className="h-3 w-3" />
                    Télécharger Cover 9:16
                  </a>
                  <button
                    type="button"
                    onClick={() => handleShare(clip)}
                    className="inline-flex items-center gap-1 text-zinc-400 transition hover:text-white"
                  >
                    <Share2 className="h-3 w-3" />
                    Partager
                  </button>
                </div>
              )}
            </div>
          </article>
        ))}
      </div>

      {/* Pro Vertical 9:16 Player Modal */}
      {selectedClip && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4 backdrop-blur-xl"
          onClick={() => setSelectedClip(null)}
        >
          <div
            className="relative flex max-h-[92vh] w-full max-w-sm flex-col overflow-hidden rounded-[2.4rem] border border-white/15 bg-[#0F0F17] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              aria-label="Fermer"
              onClick={() => setSelectedClip(null)}
              className="absolute right-3.5 top-3.5 z-20 flex h-9 w-9 items-center justify-center rounded-full bg-black/65 text-white ring-1 ring-white/15 backdrop-blur"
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
