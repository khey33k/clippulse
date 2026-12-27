import { useEffect, useRef, useState } from "react";
import {
  AtSign,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Copy,
  Film,
  Flame,
  Loader2,
  Music2,
  Sparkles,
  Subtitles,
  Type,
  Wand2,
  X,
} from "lucide-react";
import { CAPTION_STYLES, MUSIC_TRACKS } from "@/data/demoData";
import { fetchClipSubtitles, generateClipAbHooks } from "@/lib/api";
import {
  AbHookOption,
  CaptionStyle,
  ClipItem,
  EditClipPayload,
  FramingMode,
  MusicPreset,
  PacingSpeed,
  SubtitleLine,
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
  const isSpecialMontage =
    Boolean(clip.montageMode) &&
    clip.montageMode !== "best_moments" &&
    clip.montageMode !== "reportage_series" &&
    clip.montageMode !== "sport_highlights";
  const canRerenderVideo = !clip.isDemo;
  const [musicVolume] = useState(0.22);
  const [musicAutoDuck] = useState(true);
  const [pacingSpeed] = useState<PacingSpeed>(isSpecialMontage ? 1.0 : 1.05);
  const [startTimeRaw, setStartTimeRaw] = useState(String(clip.startTime));
  const [endTimeRaw, setEndTimeRaw] = useState(String(clip.endTime));
  const [captionText, setCaptionText] = useState(clip.captionText);
  const [hashtagsRaw, setHashtagsRaw] = useState(clip.hashtags.join(" "));
  const [savingMode, setSavingMode] = useState<"none" | "meta" | "render">("none");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // V3.0: AI 3 Hooks A/B Tester + Inline Subtitle Corrector
  const [abHooks, setAbHooks] = useState<AbHookOption[]>([]);
  const [firstComment, setFirstComment] = useState<string>("");
  const [loadingHooks, setLoadingHooks] = useState(false);
  const [copiedComment, setCopiedComment] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  const [subtitles, setSubtitles] = useState<SubtitleLine[]>([]);
  const [subsDirty, setSubsDirty] = useState(false);
  const [showSubsEditor, setShowSubsEditor] = useState(false);

  const parsedStart = Number(startTimeRaw);
  const parsedEnd = Number(endTimeRaw);
  const estimatedDur =
    Number.isFinite(parsedStart) &&
    Number.isFinite(parsedEnd) &&
    parsedEnd > parsedStart
      ? Math.max(1, Math.round((parsedEnd - parsedStart) / pacingSpeed))
      : Math.max(1, Math.round(clip.duration));

  useEffect(() => {
    let cancelled = false;
    if (!clip.isDemo) {
      fetchClipSubtitles(clip.id).then((list) => {
        if (!cancelled) setSubtitles(list);
      });
    }
    return () => {
      cancelled = true;
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, [clip.id, clip.isDemo]);

  const handleGenerateHooks = async () => {
    setLoadingHooks(true);
    try {
      const res = await generateClipAbHooks(clip.id);
      setAbHooks(res.hooks);
      setFirstComment(res.firstComment);
    } catch {
      setErrorMsg("Impossible de générer les 3 hooks A/B pour ce clip.");
    } finally {
      setLoadingHooks(false);
    }
  };

  const handleSubmit = async (rerenderVideo: boolean) => {
    setErrorMsg(null);
    const finalStart = canRerenderVideo ? parsedStart : clip.startTime;
    const finalEnd = canRerenderVideo ? parsedEnd : clip.endTime;

    if (
      canRerenderVideo &&
      (!Number.isFinite(finalStart) ||
        !Number.isFinite(finalEnd) ||
        finalStart < 0 ||
        finalEnd <= finalStart + 3)
    ) {
      setErrorMsg(
        "Le début doit être >= 0 et la fin doit être au moins 3 secondes après le début."
      );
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
        hookText:
          titleOverlayMode === "none"
            ? hookText.trim()
            : hookText.trim() || title.trim(),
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
        startTime: finalStart,
        endTime: finalEnd,
        rerenderVideo: rerenderVideo && canRerenderVideo,
        customSubtitles: subsDirty ? subtitles : undefined,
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
        className="animate-modal-in flex max-h-[94vh] w-full max-w-4xl flex-col overflow-hidden rounded-t-[2rem] border border-white/[0.1] bg-[#0B0D13] shadow-2xl sm:rounded-[2rem]"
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
              <strong className="text-white">{estimatedDur}s</strong>
            </p>
          </div>

          {/* Right: Editing Form */}
          <div className="space-y-4 lg:col-span-7">
            {/* Title on Video */}
            <div className="space-y-2 rounded-2xl border border-white/10 bg-black/35 p-3.5">
              <div className="flex items-center justify-between gap-2">
                <label className="flex items-center gap-1.5 text-xs font-bold text-white">
                  <Type className="h-3.5 w-3.5 text-pulse-pink" />
                  Titre affiché sur la vidéo (Hook 3s)
                </label>
                {!clip.isDemo && (
                  <button
                    type="button"
                    disabled={loadingHooks}
                    onClick={handleGenerateHooks}
                    className="flex items-center gap-1 rounded-xl border border-amber-400/35 bg-amber-400/10 px-2.5 py-1 text-[10px] font-bold text-amber-300 transition hover:bg-amber-400/20 disabled:opacity-50"
                  >
                    {loadingHooks ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Flame className="h-3 w-3" />
                    )}
                    3 Hooks A/B IA
                  </button>
                )}
              </div>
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

              {abHooks.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  {abHooks.map((hk, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => {
                        setHookText(hk.hookText);
                        setTitle(hk.hookText);
                      }}
                      className="flex w-full items-start justify-between gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2 text-left transition hover:border-pulse-cyan/50 hover:bg-pulse-cyan/10"
                    >
                      <div className="min-w-0">
                        <span className="text-[9px] font-black uppercase tracking-wider text-pulse-cyan">
                          {hk.angle}
                        </span>
                        <p className="text-xs font-bold text-white">{hk.hookText}</p>
                        <p className="text-[10px] text-zinc-400">{hk.why}</p>
                      </div>
                      <span className="shrink-0 rounded-full bg-emerald-400/20 px-2 py-0.5 text-[10px] font-black text-emerald-300">
                        {hk.score}/100
                      </span>
                    </button>
                  ))}
                  {firstComment && (
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-pulse-pink/25 bg-pulse-pink/10 px-3 py-1.5 text-[11px] text-zinc-200">
                      <span className="truncate">
                        <strong className="text-pulse-pink">1er com :</strong> {firstComment}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(firstComment).catch(() => {});
                          setCopiedComment(true);
                          if (copyTimerRef.current !== null) {
                            window.clearTimeout(copyTimerRef.current);
                          }
                          copyTimerRef.current = window.setTimeout(() => {
                            setCopiedComment(false);
                            copyTimerRef.current = null;
                          }, 1800);
                        }}
                        className="flex shrink-0 items-center gap-1 rounded-lg bg-black/50 px-2 py-1 text-[10px] font-bold text-white"
                      >
                        {copiedComment ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                        {copiedComment ? "Copié" : "Copier"}
                      </button>
                    </div>
                  )}
                </div>
              )}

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
                      disabled={!canRerenderVideo}
                      value={startTimeRaw}
                      onChange={(e) => setStartTimeRaw(e.target.value)}
                      className="mt-0.5 w-full rounded-lg border border-white/15 bg-black/60 px-2.5 py-1.5 text-xs font-bold tabular-nums text-white focus:border-pulse-cyan focus:outline-none disabled:opacity-45"
                    />
                  </div>
                  <div>
                    <span className="text-[10px] text-zinc-400">Fin</span>
                    <input
                      type="number"
                      step={0.5}
                      min={1}
                      disabled={!canRerenderVideo}
                      value={endTimeRaw}
                      onChange={(e) => setEndTimeRaw(e.target.value)}
                      className="mt-0.5 w-full rounded-lg border border-white/15 bg-black/60 px-2.5 py-1.5 text-xs font-bold tabular-nums text-white focus:border-pulse-cyan focus:outline-none disabled:opacity-45"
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
                      {isSpecialMontage && m.id === (clip.musicPreset || "auto_ai")
                        ? "Garder le son actuel"
                        : m.name}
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

            {/* V3.0: Inline Subtitle Corrector */}
            {subtitles.length > 0 && (
              <div className="rounded-2xl border border-white/10 bg-black/35 p-3.5">
                <button
                  type="button"
                  onClick={() => setShowSubsEditor((v) => !v)}
                  className="flex w-full items-center justify-between text-xs font-bold text-white"
                >
                  <span className="flex items-center gap-1.5">
                    <Subtitles className="h-3.5 w-3.5 text-pulse-cyan" />
                    Corriger les sous-titres ({subtitles.length} phrases)
                    {subsDirty && (
                      <span className="rounded-full bg-amber-400/20 px-2 py-0.5 text-[9px] text-amber-300">
                        Modifié
                      </span>
                    )}
                  </span>
                  {showSubsEditor ? (
                    <ChevronUp className="h-4 w-4 text-zinc-400" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-zinc-400" />
                  )}
                </button>
                {showSubsEditor && (
                  <div className="mt-2.5 max-h-44 space-y-1.5 overflow-y-auto pr-1">
                    {subtitles.map((line, i) => (
                      <div key={i} className="flex items-center gap-2">
                        <span className="w-11 shrink-0 text-right text-[10px] font-bold tabular-nums text-zinc-500">
                          {line.start.toFixed(1)}s
                        </span>
                        <input
                          type="text"
                          value={line.text}
                          onChange={(e) => {
                            const next = [...subtitles];
                            next[i] = { ...next[i], text: e.target.value };
                            setSubtitles(next);
                            setSubsDirty(true);
                          }}
                          className="w-full rounded-lg border border-white/10 bg-black/60 px-2.5 py-1 text-xs text-white focus:border-pulse-cyan focus:outline-none"
                        />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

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

          {canRerenderVideo ? (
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
          ) : (
            <p className="text-[11px] text-zinc-400">
              Montage spécial protégé — utilise « Sauvegarder texte seul » pour mettre à jour titre, cover, description &amp; hashtags.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
