import { useState } from "react";
import {
  AtSign,
  Check,
  Clock,
  Film,
  Loader2,
  Music2,
  Sparkles,
  Type,
  Wand2,
  X,
} from "lucide-react";
import { CAPTION_STYLES, MUSIC_TRACKS } from "@/data/demoData";
import {
  CaptionStyle,
  ClipItem,
  EditClipPayload,
  FramingMode,
  MusicPreset,
  PacingSpeed,
  TitleOverlayMode,
} from "@/types/clip";

interface ClipEditorModalProps {
  clip: ClipItem;
  onClose: () => void;
  onSave: (clipId: string, payload: EditClipPayload) => Promise<void>;
}

export function ClipEditorModal({ clip, onClose, onSave }: ClipEditorModalProps) {
  const [title, setTitle] = useState(clip.title);
  const [hookText, setHookText] = useState(clip.hookText || clip.title);
  const [titleOverlayMode, setTitleOverlayMode] = useState<TitleOverlayMode>(
    clip.titleOverlayMode || "full_video"
  );
  const [watermarkText, setWatermarkText] = useState(
    clip.watermarkText ?? "@clip.rd"
  );
  const [captionStyle, setCaptionStyle] = useState<CaptionStyle>(
    clip.captionStyle
  );
  const [framingMode, setFramingMode] = useState<FramingMode>(clip.framingMode);
  const [musicPreset, setMusicPreset] = useState<MusicPreset>(
    clip.musicPreset || "auto_ai"
  );
  const [musicVolume, setMusicVolume] = useState(0.22);
  const [musicAutoDuck, setMusicAutoDuck] = useState(true);
  const [pacingSpeed, setPacingSpeed] = useState<PacingSpeed>(1.05);
  const [startTime, setStartTime] = useState(clip.startTime);
  const [endTime, setEndTime] = useState(clip.endTime);
  const [captionText, setCaptionText] = useState(clip.captionText);
  const [hashtagsRaw, setHashtagsRaw] = useState(clip.hashtags.join(" "));
  const [savingMode, setSavingMode] = useState<"none" | "meta" | "render">("none");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleTitleChange = (val: string) => {
    // Keep title & on-video banner title synchronized while user types if they matched
    if (hookText === title || !hookText.trim()) {
      setHookText(val);
    }
    setTitle(val);
  };

  const handleSubmit = async (rerenderVideo: boolean) => {
    setErrorMsg(null);
    if (endTime <= startTime + 3) {
      setErrorMsg("La fin du clip doit être au moins 3 secondes après le début.");
      return;
    }

    const hashtags = hashtagsRaw
      .split(/\s+/)
      .map((t) => t.trim())
      .filter(Boolean)
      .map((t) => (t.startsWith("#") ? t : `#${t}`));

    setSavingMode(rerenderVideo ? "render" : "meta");
    try {
      await onSave(clip.id, {
        title: title.trim() || clip.title,
        hookText: hookText.trim() || title.trim(),
        titleOverlayMode,
        watermarkText: watermarkText.trim(),
        captionText,
        hashtags,
        captionStyle,
        framingMode,
        musicPreset,
        musicVolume,
        musicAutoDuck,
        pacingSpeed,
        startTime,
        endTime,
        rerenderVideo,
      });
      onClose();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Erreur lors de l'enregistrement."
      );
    } finally {
      setSavingMode("none");
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/85 p-0 backdrop-blur-xl sm:items-center sm:p-4"
      onClick={() => savingMode === "none" && onClose()}
    >
      <div
        className="flex max-h-[94vh] w-full max-w-4xl flex-col overflow-hidden rounded-t-[2rem] border border-white/15 bg-[#0E0E17] shadow-2xl sm:rounded-[2rem]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-white/[0.08] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-pulse-pink/20 text-pulse-pink">
              <Wand2 className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-black text-white sm:text-base">
                Éditeur Pro du Clip
              </h3>
              <p className="text-[11px] text-zinc-400">
                Change le titre sur la vidéo, la signature @clip.rd, le style ou le découpage
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={savingMode !== "none"}
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20 disabled:opacity-40"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body: Live 9:16 Preview + Edit Controls */}
        <div className="grid flex-1 grid-cols-1 gap-6 overflow-y-auto p-5 lg:grid-cols-12">
          {/* Live 9:16 Visual Preview */}
          <div className="flex flex-col items-center lg:col-span-5">
            <div className="relative aspect-[9/16] w-52 overflow-hidden rounded-[2rem] border-[3px] border-zinc-700 bg-black shadow-2xl sm:w-60">
              <img
                src={clip.thumbnailUrl}
                alt={title}
                className="h-full w-full object-cover opacity-85"
              />
              <div className="absolute inset-0 bg-gradient-to-b from-black/50 via-transparent to-black/85" />

              {/* Live Editable Title Banner */}
              {titleOverlayMode !== "none" && hookText.trim() && (
                <div className="absolute inset-x-3.5 top-8 flex justify-center">
                  <div className="rounded-xl bg-pulse-pink px-3 py-1.5 text-center text-[11px] font-black leading-snug text-white shadow-neonPink">
                    {hookText}
                  </div>
                </div>
              )}

              {/* Live Subtitle Indicator */}
              {captionStyle !== "none" && (
                <div className="absolute inset-x-3 bottom-16 text-center">
                  <span className="inline-block rounded bg-black/60 px-2 py-0.5 text-[11px] font-black uppercase text-yellow-300">
                    SOUS-TITRES {captionStyle.toUpperCase()}
                  </span>
                </div>
              )}

              {/* Live Small Bottom-Center Watermark (@clip.rd) */}
              {watermarkText.trim() && (
                <div className="absolute inset-x-0 bottom-5 flex justify-center">
                  <span className="text-[10px] font-bold tracking-wide text-white/85 drop-shadow-[0_1px_3px_rgba(0,0,0,0.95)]">
                    {watermarkText}
                  </span>
                </div>
              )}
            </div>
            <p className="mt-2.5 text-center text-[11px] text-zinc-400">
              Aperçu en direct • Durée estimée :{" "}
              <strong className="text-white">
                {Math.max(1, Math.round((endTime - startTime) / pacingSpeed))}s
              </strong>
            </p>
          </div>

          {/* Right: Editing Form */}
          <div className="space-y-4 lg:col-span-7">
            {/* Title on Video */}
            <div className="space-y-2 rounded-2xl border border-white/10 bg-black/35 p-3.5">
              <label className="flex items-center gap-1.5 text-xs font-bold text-white">
                <Type className="h-3.5 w-3.5 text-pulse-pink" />
                Titre affiché sur la vidéo
              </label>
              <input
                type="text"
                value={hookText}
                onChange={(e) => {
                  setHookText(e.target.value);
                  setTitle(e.target.value);
                }}
                placeholder="Ex : Lasalle vole un avion sur GTA VI"
                className="w-full rounded-xl border border-white/15 bg-black/60 px-3.5 py-2.5 text-sm font-semibold text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
              />

              <div className="grid grid-cols-3 gap-1.5 pt-1">
                {[
                  { id: "full_video" as const, label: "Toute la vidéo" },
                  { id: "hook_3s" as const, label: "Hook 3,5s" },
                  { id: "none" as const, label: "Masquer" },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setTitleOverlayMode(opt.id)}
                    className={`rounded-xl py-1.5 text-[11px] font-bold transition ${
                      titleOverlayMode === opt.id
                        ? "bg-pulse-pink text-white shadow"
                        : "bg-white/[0.06] text-zinc-400 hover:text-white"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Watermark (@clip.rd) + Trim */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-2xl border border-white/10 bg-black/35 p-3.5">
                <label className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-white">
                  <AtSign className="h-3.5 w-3.5 text-pulse-cyan" />
                  Watermark bas-milieu
                </label>
                <input
                  type="text"
                  value={watermarkText}
                  onChange={(e) => setWatermarkText(e.target.value)}
                  placeholder="@clip.rd"
                  className="w-full rounded-xl border border-white/15 bg-black/60 px-3 py-2 text-xs font-semibold text-white focus:border-pulse-cyan focus:outline-none"
                />
              </div>

              <div className="rounded-2xl border border-white/10 bg-black/35 p-3.5">
                <label className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-white">
                  <Clock className="h-3.5 w-3.5 text-pulse-pink" />
                  Découpage (secondes)
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <span className="text-[10px] text-zinc-400">Début</span>
                    <input
                      type="number"
                      step={0.5}
                      min={0}
                      value={startTime}
                      onChange={(e) => setStartTime(Math.max(0, Number(e.target.value)))}
                      className="mt-0.5 w-full rounded-lg border border-white/15 bg-black/60 px-2.5 py-1.5 text-xs font-bold tabular-nums text-white focus:border-pulse-cyan focus:outline-none"
                    />
                  </div>
                  <div>
                    <span className="text-[10px] text-zinc-400">Fin</span>
                    <input
                      type="number"
                      step={0.5}
                      min={1}
                      value={endTime}
                      onChange={(e) => setEndTime(Math.max(1, Number(e.target.value)))}
                      className="mt-0.5 w-full rounded-lg border border-white/15 bg-black/60 px-2.5 py-1.5 text-xs font-bold tabular-nums text-white focus:border-pulse-cyan focus:outline-none"
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* Style Controls: Captions, Framing, Music */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-2xl border border-white/10 bg-black/35 p-3">
                <label className="mb-1.5 block text-[11px] font-bold text-zinc-300">
                  Sous-titres
                </label>
                <select
                  value={captionStyle}
                  onChange={(e) => setCaptionStyle(e.target.value as CaptionStyle)}
                  className="w-full rounded-xl border border-white/15 bg-[#12121D] px-2.5 py-2 text-xs text-white focus:border-pulse-cyan focus:outline-none"
                >
                  {CAPTION_STYLES.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="rounded-2xl border border-white/10 bg-black/35 p-3">
                <label className="mb-1.5 flex items-center gap-1 text-[11px] font-bold text-zinc-300">
                  <Film className="h-3 w-3 text-pulse-cyan" /> Recadrage
                </label>
                <select
                  value={framingMode}
                  onChange={(e) => setFramingMode(e.target.value as FramingMode)}
                  className="w-full rounded-xl border border-white/15 bg-[#12121D] px-2.5 py-2 text-xs text-white focus:border-pulse-cyan focus:outline-none"
                >
                  <option value="auto_9_16">Auto 9:16</option>
                  <option value="blur_cinema">Flou Cinéma</option>
                  <option value="split_screen">Split Screen</option>
                </select>
              </div>

              <div className="rounded-2xl border border-white/10 bg-black/35 p-3">
                <label className="mb-1.5 flex items-center gap-1 text-[11px] font-bold text-zinc-300">
                  <Music2 className="h-3 w-3 text-pulse-pink" /> Musique
                </label>
                <select
                  value={musicPreset}
                  onChange={(e) => setMusicPreset(e.target.value as MusicPreset)}
                  className="w-full rounded-xl border border-white/15 bg-[#12121D] px-2.5 py-2 text-xs text-white focus:border-pulse-cyan focus:outline-none"
                >
                  {MUSIC_TRACKS.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Caption & Hashtags */}
            <div className="space-y-2 rounded-2xl border border-white/10 bg-black/35 p-3.5">
              <label className="block text-xs font-bold text-white">
                Description TikTok / Reels &amp; Hashtags
              </label>
              <textarea
                rows={2}
                value={captionText}
                onChange={(e) => setCaptionText(e.target.value)}
                className="w-full rounded-xl border border-white/15 bg-black/60 px-3 py-2 text-xs text-white focus:border-pulse-cyan focus:outline-none"
              />
              <input
                type="text"
                value={hashtagsRaw}
                onChange={(e) => setHashtagsRaw(e.target.value)}
                placeholder="#pourtoi #fyp #gtavi #clip"
                className="w-full rounded-xl border border-white/15 bg-black/60 px-3 py-2 text-xs text-pulse-cyan focus:border-pulse-cyan focus:outline-none"
              />
            </div>

            {errorMsg && (
              <p className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {errorMsg}
              </p>
            )}
          </div>
        </div>

        {/* Footer Actions */}
        <div className="flex flex-col gap-2 border-t border-white/[0.08] bg-black/40 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <button
            type="button"
            disabled={savingMode !== "none"}
            onClick={() => handleSubmit(false)}
            className="flex items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/[0.06] px-4 py-2.5 text-xs font-bold text-white transition hover:bg-white/15 disabled:opacity-50"
          >
            {savingMode === "meta" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Check className="h-3.5 w-3.5 text-emerald-400" />
            )}
            Sauvegarder texte seul
          </button>

          <button
            type="button"
            disabled={savingMode !== "none"}
            onClick={() => handleSubmit(true)}
            className="btn-tiktok flex items-center justify-center gap-2 rounded-xl px-5 py-3 text-xs font-extrabold text-white shadow-neonPink disabled:opacity-50"
          >
            {savingMode === "render" ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Re-montage MP4 en cours...
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Appliquer &amp; Re-rendre le MP4
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
