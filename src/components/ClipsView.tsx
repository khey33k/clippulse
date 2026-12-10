import { useEffect, useState } from "react";
import {
  Check,
  Clock,
  Copy,
  Download,
  Flame,
  Music2,
  Pause,
  Play,
  Share2,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { MUSIC_TRACKS } from "@/data/demoData";
import { playMusicPreview, stopMusicPreview } from "@/lib/audioPreview";
import { ClipItem } from "@/types/clip";

interface ClipsViewProps {
  clips: ClipItem[];
  onDeleteClip: (id: string) => void;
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

export function ClipsView({ clips, onDeleteClip, onGoCreate }: ClipsViewProps) {
  const [selectedClip, setSelectedClip] = useState<ClipItem | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<"score" | "recent">("score");
  const [demoPlayingMusic, setDemoPlayingMusic] = useState(false);

  useEffect(() => {
    if (!selectedClip) {
      stopMusicPreview();
      setDemoPlayingMusic(false);
    }
  }, [selectedClip]);

  const sortedClips = [...clips].sort((a, b) =>
    sortBy === "score"
      ? b.viralScore - a.viralScore
      : new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()
  );

  const handleCopyCaption = async (clip: ClipItem) => {
    const fullText = `${clip.captionText}\n\n${clip.hashtags.join(" ")}`;
    try {
      await navigator.clipboard.writeText(fullText);
      setCopiedId(clip.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // Fallback ignored
    }
  };

  const handleShare = async (clip: ClipItem) => {
    const shareText = `${clip.title}\n\n${clip.captionText}\n${clip.hashtags.join(" ")}`;
    if (navigator.share) {
      try {
        await navigator.share({
          title: clip.title,
          text: shareText,
          url: clip.videoUrl || clip.sourceUrl,
        });
        return;
      } catch {
        // User cancelled
      }
    }
    handleCopyCaption(clip);
  };

  const getMusicName = (clip: ClipItem) => {
    const found = MUSIC_TRACKS.find((m) => m.id === (clip.musicPreset || "auto_ai"));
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
          fond pour générer tes premiers clips 9:16 prêts pour les Pour Toi.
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
      {/* Header & Sort */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-black tracking-tight text-white lg:text-2xl">
            Bibliothèque de Clips ({clips.length})
          </h2>
          <p className="text-xs text-zinc-400 lg:text-sm">
            Format 1080×1920 calibré TikTok, Instagram Reels &amp; YouTube Shorts
          </p>
        </div>
        <div className="flex rounded-2xl border border-white/10 bg-white/[0.04] p-1 text-xs">
          <button
            type="button"
            onClick={() => setSortBy("score")}
            className={`rounded-xl px-3 py-1.5 font-bold transition ${
              sortBy === "score" ? "bg-pulse-pink text-white shadow" : "text-zinc-400"
            }`}
          >
            Score FYP
          </button>
          <button
            type="button"
            onClick={() => setSortBy("recent")}
            className={`rounded-xl px-3 py-1.5 font-bold transition ${
              sortBy === "recent" ? "bg-pulse-pink text-white shadow" : "text-zinc-400"
            }`}
          >
            Récents
          </button>
        </div>
      </div>

      {/* Responsive Desktop Grid (2 cols md, 3 cols xl) / Clean Cards on iPhone 18 Pro */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {sortedClips.map((clip) => (
          <article
            key={clip.id}
            className="studio-card flex flex-col justify-between overflow-hidden rounded-3xl transition hover:border-white/20"
          >
            <div className="flex gap-3.5 p-4">
              {/* Vertical 9:16 Preview */}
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

                {clip.hookText && (
                  <div className="absolute left-1.5 right-1.5 top-2 rounded-md bg-pulse-pink/90 px-1.5 py-0.5 text-center text-[8px] font-black uppercase leading-tight text-white shadow">
                    {clip.hookText}
                  </div>
                )}

                <div className="absolute inset-0 flex items-center justify-center">
                  <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white/20 backdrop-blur-md transition group-hover:scale-110">
                    <Play className="ml-0.5 h-5 w-5 fill-white text-white" />
                  </div>
                </div>

                {clip.captionStyle !== "none" && (
                  <div className="absolute bottom-6 left-1 right-1 text-center">
                    <span className="animate-caption-pop inline-block rounded bg-black/65 px-1.5 py-0.5 text-[8px] font-black uppercase text-yellow-300">
                      KARAOKÉ IA
                    </span>
                  </div>
                )}

                <span className="absolute bottom-1.5 right-1.5 rounded-md bg-black/80 px-1.5 py-0.5 text-[10px] font-bold tabular-nums text-white">
                  {Math.round(clip.duration)}s
                </span>
              </button>

              {/* Clip Metadata */}
              <div className="flex min-w-0 flex-1 flex-col justify-between">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full bg-gradient-to-r px-2.5 py-0.5 text-[11px] font-black ${scoreColor(
                        clip.viralScore
                      )}`}
                    >
                      <Flame className="h-3 w-3" />
                      {clip.viralScore}/100
                    </span>
                    <button
                      type="button"
                      aria-label="Supprimer le clip"
                      onClick={() => onDeleteClip(clip.id)}
                      className="rounded-lg p-1 text-zinc-500 transition hover:bg-white/10 hover:text-red-400"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>

                  <h3 className="mt-2 line-clamp-2 text-sm font-bold leading-snug text-white">
                    {clip.title}
                  </h3>

                  <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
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

                {/* 4-Metric Viral Breakdown */}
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

            {/* Caption & Actions */}
            <div className="border-t border-white/[0.07] bg-black/35 px-4 py-3">
              <p className="line-clamp-2 text-xs text-zinc-300">
                {clip.captionText}
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {clip.hashtags.map((tag) => (
                  <span
                    key={tag}
                    className="text-[11px] font-semibold text-pulse-cyan/90"
                  >
                    {tag}
                  </span>
                ))}
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2">
                <button
                  type="button"
                  onClick={() => handleCopyCaption(clip)}
                  className="flex items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.05] py-2 text-xs font-semibold text-white transition hover:bg-white/10 active:scale-95"
                >
                  {copiedId === clip.id ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400" />
                      Copié
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5 text-zinc-300" />
                      Légende
                    </>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => handleShare(clip)}
                  className="flex items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.05] py-2 text-xs font-semibold text-white transition hover:bg-white/10 active:scale-95"
                >
                  <Share2 className="h-3.5 w-3.5 text-pulse-cyan" />
                  Partager
                </button>

                {clip.videoUrl ? (
                  <a
                    href={clip.videoUrl}
                    download={`${clip.id}.mp4`}
                    className="flex items-center justify-center gap-1.5 rounded-xl bg-pulse-pink py-2 text-xs font-bold text-white shadow transition hover:bg-rose-500 active:scale-95"
                  >
                    <Download className="h-3.5 w-3.5" />
                    MP4
                  </a>
                ) : (
                  <button
                    type="button"
                    onClick={() => setSelectedClip(clip)}
                    className="flex items-center justify-center gap-1.5 rounded-xl bg-pulse-pink py-2 text-xs font-bold text-white shadow transition hover:bg-rose-500 active:scale-95"
                  >
                    <Play className="h-3.5 w-3.5 fill-white" />
                    Voir 9:16
                  </button>
                )}
              </div>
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

                  <div className="absolute left-5 right-14 top-12 rounded-2xl bg-pulse-pink px-3.5 py-2 text-center text-sm font-black uppercase tracking-wide text-white shadow-neonPink">
                    {selectedClip.hookText}
                  </div>

                  <div className="absolute inset-x-6 bottom-32 text-center">
                    <p className="animate-caption-pop text-lg font-black uppercase leading-snug text-yellow-300 drop-shadow-[0_3px_4px_rgba(0,0,0,0.95)]">
                      « {selectedClip.transcriptExcerpt} »
                    </p>
                  </div>

                  {/* Interactive Audio Bed Preview Button in Demo Modal */}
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
                        className="absolute bottom-20 left-1/2 flex -translate-x-1/2 items-center gap-2 rounded-full border border-pulse-cyan/40 bg-black/75 px-4 py-2 text-xs font-bold text-pulse-cyan backdrop-blur"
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

                  <div className="absolute inset-x-4 bottom-4 rounded-2xl border border-amber-400/25 bg-black/75 p-2.5 text-center text-[11px] text-amber-200 backdrop-blur">
                    Mode Démo 9:16. Connecte ton serveur FFmpeg dans{" "}
                    <strong>Studio</strong> pour exporter le vrai MP4 mixé.
                  </div>
                </>
              )}
            </div>

            <div className="flex items-center justify-between gap-2 bg-[#0F0F17] p-4">
              <div className="min-w-0">
                <p className="truncate text-xs font-bold text-white">
                  {selectedClip.title}
                </p>
                <p className="text-[11px] text-zinc-400">
                  Score Viral : {selectedClip.viralScore}/100 •{" "}
                  {Math.round(selectedClip.duration)}s
                </p>
              </div>
              {selectedClip.videoUrl && (
                <a
                  href={selectedClip.videoUrl}
                  download={`${selectedClip.id}.mp4`}
                  className="shrink-0 rounded-xl bg-pulse-pink px-3.5 py-2 text-xs font-bold text-white"
                >
                  Télécharger
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
