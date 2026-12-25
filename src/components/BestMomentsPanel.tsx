import { useEffect, useState } from "react";
import {
  AudioLines,
  AtSign,
  CheckCircle2,
  Clapperboard,
  ClipboardPaste,
  Clock,
  Eye,
  Film,
  Gauge,
  Music2,
  Pause,
  Play,
  Repeat,
  Scissors,
  Sliders,
  Smile,
  Sparkles,
  UserPlus,
  Users,
  Volume2,
  Wand2,
  Youtube,
  Zap,
} from "lucide-react";
import {
  CAPTION_STYLES,
  DURATION_PRESETS,
  MUSIC_TRACKS,
} from "@/data/demoData";
import { playMusicPreview, stopMusicPreview } from "@/lib/audioPreview";
import {
  ClipGenerationConfig,
  ClipVisualLook,
  FramingMode,
  MusicPreset,
  PacingSpeed,
  RetentionBgPreset,
  TargetPlatform,
} from "@/types/clip";

const VISUAL_LOOK_OPTIONS: Array<{
  id: ClipVisualLook;
  label: string;
  desc: string;
  swatch: string;
}> = [
  { id: "auto", label: "Auto IA ✨", desc: "Étalonnage adapté au clip", swatch: "from-zinc-900 via-amber-500 to-zinc-700" },
  { id: "dark_mindset", label: "Dark Mindset", desc: "Sombre contrasté • viral", swatch: "from-[#090D16] to-[#27344A]" },
  { id: "noir_bw", label: "Noir & Blanc", desc: "Luxe monochrome intense", swatch: "from-black to-zinc-400" },
  { id: "podcast_card", label: "Podcast Card", desc: "Couleur nette + carte blanche", swatch: "from-zinc-200 to-white" },
  { id: "natural", label: "Naturel HD", desc: "Sans filtre couleur", swatch: "from-sky-500/40 to-emerald-500/40" },
];

interface BestMomentsPanelProps {
  config: ClipGenerationConfig;
  onChange: (next: ClipGenerationConfig) => void;
  youtubeId: string | null;
  onOpenTrends: () => void;
}

const FRAMING_OPTIONS: Array<{
  id: FramingMode;
  label: string;
  desc: string;
}> = [
  { id: "auto_9_16", label: "Auto 9:16", desc: "Zoom vertical plein écran" },
  { id: "blur_cinema", label: "Flou Cinéma", desc: "16:9 entier + fond flouté" },
  { id: "split_screen", label: "Split Screen", desc: "Double cadre dynamique" },
];

const PACING_OPTIONS: Array<{ value: PacingSpeed; label: string; tag: string }> = [
  { value: 1.0, label: "1.0x", tag: "Naturel" },
  { value: 1.05, label: "1.05x", tag: "TikTok Pro" },
  { value: 1.1, label: "1.10x", tag: "Ultra rythmé" },
];

const PLATFORM_OPTIONS: Array<{ id: TargetPlatform; label: string }> = [
  { id: "tiktok", label: "TikTok FYP" },
  { id: "reels", label: "Instagram Reels" },
  { id: "shorts", label: "YouTube Shorts" },
];

const RETENTION_OPTIONS: Array<{ id: RetentionBgPreset; label: string }> = [
  { id: "none", label: "Désactivé" },
  { id: "gta_drive", label: "GTA Ramp" },
  { id: "minecraft_parkour", label: "Parkour" },
  { id: "drift_night", label: "Drift Nuit" },
  { id: "custom_file", label: "Mon MP4" },
  { id: "custom_url", label: "Lien YT" },
];

export function BestMomentsPanel({
  config,
  onChange,
  youtubeId,
  onOpenTrends,
}: BestMomentsPanelProps) {
  const [playingTrack, setPlayingTrack] = useState<MusicPreset | null>(null);

  useEffect(() => {
    return () => stopMusicPreview();
  }, []);

  const handleTogglePreviewTrack = (preset: MusicPreset) => {
    if (preset === "none") {
      stopMusicPreview();
      setPlayingTrack(null);
      return;
    }
    if (playingTrack === preset) {
      stopMusicPreview();
      setPlayingTrack(null);
      return;
    }
    setPlayingTrack(preset);
    playMusicPreview(preset, config.musicVolume, () => {
      setPlayingTrack(null);
    });
  };

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        onChange({ ...config, youtubeUrl: text.trim() });
      }
    } catch {
      // Clipboard API requires HTTPS / permission
    }
  };

  const handleSelectDurationPreset = (
    presetId: ClipGenerationConfig["durationPreset"]
  ) => {
    const found = DURATION_PRESETS.find((p) => p.id === presetId);
    if (!found) return;
    onChange({
      ...config,
      durationPreset: presetId,
      minDuration: found.min,
      maxDuration: found.max,
    });
  };

  return (
    <>
      {/* 1. YouTube Source Card */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-red-500/15 text-red-400 ring-1 ring-red-500/20">
              <Youtube className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                1. Lien vidéo YouTube
              </h3>
              <p className="text-[11px] text-zinc-400">
                Podcast, interview, storytelling, vlog ou gaming
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onOpenTrends}
            className="rounded-full border border-pulse-cyan/30 bg-pulse-cyan/10 px-3 py-1 text-[11px] font-semibold text-pulse-cyan transition hover:bg-pulse-cyan/20"
          >
            Idées virales →
          </button>
        </div>

        <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/45 p-1.5 transition focus-within:border-pulse-cyan/70 focus-within:ring-2 focus-within:ring-pulse-cyan/20">
          <input
            type="url"
            inputMode="url"
            value={config.youtubeUrl}
            onChange={(e) => onChange({ ...config, youtubeUrl: e.target.value })}
            placeholder="https://youtube.com/watch?v=..."
            className="w-full bg-transparent px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={handlePaste}
            className="flex shrink-0 items-center gap-1.5 rounded-xl bg-white/10 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-white/15 active:scale-95"
          >
            <ClipboardPaste className="h-3.5 w-3.5 text-pulse-cyan" />
            Coller
          </button>
        </div>

        {youtubeId && (
          <div className="mt-3 flex items-center gap-3 rounded-2xl border border-emerald-500/25 bg-emerald-500/[0.06] p-2.5">
            <img
              src={`https://img.youtube.com/vi/${youtubeId}/hqdefault.jpg`}
              alt="Aperçu YouTube"
              className="h-14 w-24 rounded-xl object-cover ring-1 ring-white/10"
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5 text-xs font-bold text-emerald-400">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Vidéo prête pour l&apos;analyse IA
              </div>
              <p className="mt-0.5 truncate text-xs text-zinc-300">
                YouTube ID : <code className="text-white">{youtubeId}</code>
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-400">
                {config.clipCount} clip{config.clipCount > 1 ? "s" : ""} ciblés (
                {config.minDuration}s – {config.maxDuration}s)
              </p>
            </div>
          </div>
        )}
      </section>

      {/* 2. Duration & Target Platform */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-pulse-pink" />
            <h3 className="text-sm font-bold text-white">
              2. Durée des clips &amp; format
            </h3>
          </div>
          <span className="rounded-full bg-pulse-pink/15 px-2.5 py-0.5 text-xs font-bold tabular-nums text-pulse-pink">
            {config.minDuration}s – {config.maxDuration}s
          </span>
        </div>

        <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
          {DURATION_PRESETS.map((preset) => {
            const active = config.durationPreset === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => handleSelectDurationPreset(preset.id)}
                className={`flex flex-col items-start rounded-2xl border p-2.5 text-left transition active:scale-95 ${
                  active
                    ? "border-pulse-pink bg-pulse-pink/15 shadow-neonPink"
                    : "border-white/[0.08] bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <span className="text-sm font-black tabular-nums text-white">
                  {preset.label}
                </span>
                <span
                  className={`mt-0.5 line-clamp-1 text-[10px] font-semibold ${
                    active ? "text-pulse-cyan" : "text-zinc-400"
                  }`}
                >
                  {preset.tag}
                </span>
              </button>
            );
          })}
        </div>

        {config.durationPreset === "custom" && (
          <div className="mt-4 grid grid-cols-1 gap-3 rounded-2xl border border-white/10 bg-black/40 p-3.5 sm:grid-cols-2">
            <div>
              <div className="mb-1 flex justify-between text-xs">
                <span className="text-zinc-400">Durée min</span>
                <span className="font-bold tabular-nums text-white">
                  {config.minDuration}s
                </span>
              </div>
              <input
                type="range"
                min={10}
                max={120}
                step={5}
                value={config.minDuration}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  onChange({
                    ...config,
                    minDuration: val,
                    maxDuration: Math.max(val + 5, config.maxDuration),
                  });
                }}
                className="w-full"
              />
            </div>
            <div>
              <div className="mb-1 flex justify-between text-xs">
                <span className="text-zinc-400">Durée max</span>
                <span className="font-bold tabular-nums text-white">
                  {config.maxDuration}s
                </span>
              </div>
              <input
                type="range"
                min={15}
                max={180}
                step={5}
                value={config.maxDuration}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  onChange({
                    ...config,
                    maxDuration: val,
                    minDuration: Math.min(config.minDuration, val - 5),
                  });
                }}
                className="w-full"
              />
            </div>
          </div>
        )}

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="text-zinc-400">Nombre de clips générés</span>
              <span className="font-bold tabular-nums text-pulse-cyan">
                {config.clipCount} clips
              </span>
            </div>
            <input
              type="range"
              min={1}
              max={6}
              step={1}
              value={config.clipCount}
              onChange={(e) =>
                onChange({ ...config, clipCount: Number(e.target.value) })
              }
              className="w-full"
            />
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
            <span className="mb-2 block text-xs text-zinc-400">
              Algorithme cible
            </span>
            <div className="grid grid-cols-3 gap-1.5">
              {PLATFORM_OPTIONS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onChange({ ...config, targetPlatform: p.id })}
                  className={`rounded-xl px-2 py-1.5 text-[11px] font-bold transition ${
                    config.targetPlatform === p.id
                      ? "bg-white text-black shadow"
                      : "bg-white/[0.06] text-zinc-400 hover:text-white"
                  }`}
                >
                  {p.label.split(" ")[0]}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* 3. Attention-Grabbing Background Music & Sound Design */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-pulse-violet/20 text-pulse-cyan">
              <Music2 className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                3. Musique de fond &amp; Sound Design
              </h3>
              <p className="text-[11px] text-zinc-400">
                Ambiance qui capte l&apos;attention dès la 1ère seconde (libre de
                droits)
              </p>
            </div>
          </div>
          {config.musicPreset !== "none" && (
            <span className="hidden rounded-full bg-pulse-cyan/15 px-2.5 py-0.5 text-[10px] font-bold text-pulse-cyan sm:inline-flex">
              Auto-Ducking prêt
            </span>
          )}
        </div>

        {/* Music Track Grid / Horizontal Rail on Mobile */}
        <div className="no-scrollbar flex snap-x snap-mandatory gap-2.5 overflow-x-auto pb-1 sm:grid sm:grid-cols-2 sm:overflow-visible xl:grid-cols-3">
          {MUSIC_TRACKS.map((track) => {
            const active = config.musicPreset === track.id;
            const isPlaying = playingTrack === track.id;
            return (
              <div
                key={track.id}
                role="button"
                tabIndex={0}
                onClick={() => onChange({ ...config, musicPreset: track.id })}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onChange({ ...config, musicPreset: track.id });
                  }
                }}
                className={`group flex w-48 shrink-0 snap-start cursor-pointer flex-col justify-between rounded-2xl border bg-gradient-to-br p-3 transition sm:w-auto ${
                  track.accent
                } ${
                  active
                    ? "ring-2 ring-pulse-cyan/80 shadow-neonCyan"
                    : "opacity-80 hover:opacity-100"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <span className="inline-block rounded-md bg-black/40 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-zinc-200">
                      {track.bestFor}
                    </span>
                    <p className="mt-1.5 truncate text-xs font-extrabold text-white">
                      {track.name}
                    </p>
                  </div>

                  {track.id !== "none" && (
                    <button
                      type="button"
                      aria-label={isPlaying ? "Arrêter" : "Écouter l'extrait"}
                      onClick={(e) => {
                        e.stopPropagation();
                        onChange({ ...config, musicPreset: track.id });
                        handleTogglePreviewTrack(track.id);
                      }}
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full transition active:scale-90 ${
                        isPlaying
                          ? "bg-pulse-cyan text-black shadow"
                          : "bg-black/55 text-white hover:bg-black/80"
                      }`}
                    >
                      {isPlaying ? (
                        <Pause className="h-3.5 w-3.5 fill-current" />
                      ) : (
                        <Play className="ml-0.5 h-3.5 w-3.5 fill-current" />
                      )}
                    </button>
                  )}
                </div>

                <div className="mt-2.5 flex items-center justify-between gap-2 text-[10px] text-zinc-300">
                  <span className="line-clamp-1">{track.vibe}</span>
                  <span className="shrink-0 font-bold tabular-nums text-white/80">
                    {track.bpm}
                  </span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Volume + Auto-Ducking + Hook SFX */}
        {config.musicPreset !== "none" && (
          <div className="mt-4 space-y-2.5 rounded-2xl border border-white/[0.08] bg-black/35 p-3.5">
            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-zinc-300">
                  <AudioLines className="h-3.5 w-3.5 text-pulse-cyan" />
                  Volume de la musique de fond
                </span>
                <span className="font-bold tabular-nums text-white">
                  {Math.round(config.musicVolume * 100)}%
                </span>
              </div>
              <input
                type="range"
                min={0.08}
                max={0.5}
                step={0.02}
                value={config.musicVolume}
                onChange={(e) =>
                  onChange({
                    ...config,
                    musicVolume: Number(e.target.value),
                  })
                }
                className="w-full"
              />
            </div>

            <div className="grid grid-cols-1 gap-2 pt-1 sm:grid-cols-2">
              <button
                type="button"
                onClick={() =>
                  onChange({
                    ...config,
                    musicAutoDuck: !config.musicAutoDuck,
                  })
                }
                className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-left"
              >
                <div className="pr-2">
                  <p className="text-xs font-bold text-white">Auto-Ducking IA</p>
                  <p className="text-[10px] text-zinc-400">
                    Baisse la musique pendant la voix
                  </p>
                </div>
                <div
                  className={`flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition ${
                    config.musicAutoDuck
                      ? "justify-end bg-pulse-cyan"
                      : "justify-start bg-zinc-700"
                  }`}
                >
                  <div className="h-4 w-4 rounded-full bg-white shadow" />
                </div>
              </button>

              <button
                type="button"
                onClick={() =>
                  onChange({
                    ...config,
                    addSfxHook: !config.addSfxHook,
                  })
                }
                className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-left"
              >
                <div className="pr-2">
                  <p className="text-xs font-bold text-white">Sound FX Hook</p>
                  <p className="text-[10px] text-zinc-400">
                    Impact / Whoosh d&apos;accroche à 0:00
                  </p>
                </div>
                <div
                  className={`flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition ${
                    config.addSfxHook
                      ? "justify-end bg-pulse-pink"
                      : "justify-start bg-zinc-700"
                  }`}
                >
                  <div className="h-4 w-4 rounded-full bg-white shadow" />
                </div>
              </button>
            </div>
          </div>
        )}
      </section>

      {/* 4. Montage Génération TikTok */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center gap-2">
          <Wand2 className="h-4 w-4 text-pulse-cyan" />
          <h3 className="text-sm font-bold text-white">
            4. Montage Génération TikTok
          </h3>
        </div>

        {/* Viral Cinema Visual Look */}
        <div className="mb-4">
          <p className="mb-2 text-xs font-medium text-zinc-400">
            Étalonnage Cinéma &amp; Look Viral (Mindset / Interview)
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {VISUAL_LOOK_OPTIONS.map((lk) => {
              const active = (config.visualLook || "auto") === lk.id;
              return (
                <button
                  key={lk.id}
                  type="button"
                  onClick={() => onChange({ ...config, visualLook: lk.id })}
                  className={`flex items-center gap-2 rounded-2xl border p-2 text-left transition active:scale-95 ${
                    active
                      ? "border-amber-400 bg-amber-400/15"
                      : "border-white/10 bg-black/35 hover:border-white/25"
                  }`}
                >
                  <span
                    className={`h-6 w-6 shrink-0 rounded-lg bg-gradient-to-br ${lk.swatch} ring-1 ring-white/20`}
                  />
                  <div className="min-w-0">
                    <p className="truncate text-[11px] font-extrabold text-white">
                      {lk.label}
                    </p>
                    <p className="truncate text-[9px] text-zinc-400">{lk.desc}</p>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Caption Styles */}
        <div className="mb-4">
          <p className="mb-2 text-xs font-medium text-zinc-400">
            Sous-titres karaoké mot-à-mot
          </p>
          <div className="no-scrollbar flex snap-x snap-mandatory gap-2.5 overflow-x-auto pb-1 sm:grid sm:grid-cols-3 sm:overflow-visible xl:grid-cols-6">
            {CAPTION_STYLES.map((style) => {
              const active = config.captionStyle === style.id;
              return (
                <button
                  key={style.id}
                  type="button"
                  onClick={() => onChange({ ...config, captionStyle: style.id })}
                  className={`flex w-32 shrink-0 snap-start flex-col justify-between rounded-2xl border bg-gradient-to-br p-2.5 text-left transition active:scale-95 sm:w-auto ${
                    style.bg
                  } ${
                    active
                      ? "border-pulse-cyan shadow-neonCyan"
                      : "border-white/10 hover:border-white/25"
                  }`}
                >
                  <div className="flex h-12 flex-wrap items-center justify-center gap-1 rounded-xl bg-black/55 px-1.5 text-[10px]">
                    {style.previewWords.map((w, idx) => (
                      <span
                        key={w}
                        className={`${style.wordClass} ${
                          idx === style.highlightIndex ? style.highlightClass : ""
                        }`}
                      >
                        {w}
                      </span>
                    ))}
                  </div>
                  <span className="mt-2 text-center text-[11px] font-bold text-white">
                    {style.name}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Framing & Pacing side by side on desktop */}
        <div className="mb-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
          <div>
            <p className="mb-2 flex items-center gap-1.5 text-xs font-medium text-zinc-400">
              <Film className="h-3.5 w-3.5" /> Recadrage vertical 9:16
            </p>
            <div className="grid grid-cols-3 gap-2">
              {FRAMING_OPTIONS.map((f) => {
                const active = config.framingMode === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => onChange({ ...config, framingMode: f.id })}
                    className={`rounded-2xl border p-2.5 text-left transition ${
                      active
                        ? "border-pulse-cyan bg-pulse-cyan/10"
                        : "border-white/[0.08] bg-white/[0.03] hover:border-white/20"
                    }`}
                  >
                    <div className="text-xs font-bold text-white">{f.label}</div>
                    <div className="mt-0.5 text-[10px] leading-tight text-zinc-400">
                      {f.desc}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <p className="mb-2 flex items-center gap-1.5 text-xs font-medium text-zinc-400">
              <Sliders className="h-3.5 w-3.5" /> Rythme &amp; vitesse
            </p>
            <div className="grid grid-cols-3 gap-2">
              {PACING_OPTIONS.map((opt) => {
                const active = config.pacingSpeed === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() =>
                      onChange({ ...config, pacingSpeed: opt.value })
                    }
                    className={`rounded-2xl border p-2.5 text-center transition ${
                      active
                        ? "border-pulse-violet bg-pulse-violet/20 text-white"
                        : "border-white/[0.08] bg-white/[0.03] text-zinc-400"
                    }`}
                  >
                    <div className="text-xs font-extrabold tabular-nums">
                      {opt.label}
                    </div>
                    <div className="mt-0.5 text-[10px] opacity-80">{opt.tag}</div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Signature / Watermark (@clip.rd) + Title Overlay Mode */}
        <div className="mb-4 grid grid-cols-1 gap-3 rounded-2xl border border-white/[0.08] bg-black/35 p-3.5 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-white">
              <AtSign className="h-3.5 w-3.5 text-pulse-cyan" />
              Watermark en bas au milieu
            </label>
            <input
              type="text"
              value={config.watermarkText}
              onChange={(e) =>
                onChange({ ...config, watermarkText: e.target.value })
              }
              placeholder="@clip.rd"
              className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs font-semibold text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
          </div>

          <div>
            <span className="mb-1.5 block text-xs font-bold text-white">
              Affichage du titre en haut
            </span>
            <div className="grid grid-cols-3 gap-1.5">
              {[
                { id: "hook_3s" as const, label: "Hook 3,5s" },
                { id: "full_video" as const, label: "Permanent" },
                { id: "none" as const, label: "Aucun" },
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() =>
                    onChange({
                      ...config,
                      titleOverlayMode: m.id,
                      addHookBanner: m.id !== "none",
                    })
                  }
                  className={`rounded-xl py-2 text-[11px] font-bold transition ${
                    config.titleOverlayMode === m.id
                      ? "bg-pulse-pink text-white shadow"
                      : "bg-white/[0.06] text-zinc-400 hover:text-white"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Pro Toggles (Face Tracking + Jump-Cuts + Local Whisper) */}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {[
            {
              key: "faceTracking" as const,
              icon: Eye,
              title: "Suivi Visage IA",
              desc: "Centre visage / Split 2 pers.",
            },
            {
              key: "removeSilences" as const,
              icon: Scissors,
              title: "Jump-Cuts Silences",
              desc: "Coupe blancs + punch-ins",
            },
            {
              key: "useWhisper" as const,
              icon: AudioLines,
              title: "Whisper Local 0 €",
              desc: "Synchro mots ultra-précise",
            },
            {
              key: "addHookBanner" as const,
              icon: Zap,
              title: "Bannière Hook 3s",
              desc: "Titre choc en haut",
            },
            {
              key: "autoZoom" as const,
              icon: Sparkles,
              title: "Zoom dynamique",
              desc: "Mouvement anti-ennui",
            },
            {
              key: "enhanceAudio" as const,
              icon: Volume2,
              title: "Mastering voix",
              desc: "Son clair iPhone",
            },
            {
              key: "activeSpeaker" as const,
              icon: Users,
              title: "Active Speaker",
              desc: "Cadre celui qui parle",
            },
            {
              key: "subtitleEmojis" as const,
              icon: Smile,
              title: "Émojis IA Karaoké",
              desc: "Émojis dynamiques mots",
            },
            {
              key: "autoBroll" as const,
              icon: Clapperboard,
              title: "Auto B-Roll IA",
              desc: "Plans d'illustration 2s",
            },
            {
              key: "seamlessLoop" as const,
              icon: Repeat,
              title: "Boucle Infinie",
              desc: "Replay sans coupure",
            },
            {
              key: "progressBar" as const,
              icon: Gauge,
              title: "Barre Rétention",
              desc: "Progression TikTok en bas",
            },
            {
              key: "followCta" as const,
              icon: UserPlus,
              title: "CTA Abonne-toi",
              desc: "Badge fin @clip.rd54 ›",
            },
          ].map((toggle) => {
            const Icon = toggle.icon;
            const enabled = config[toggle.key];
            return (
              <button
                key={toggle.key}
                type="button"
                onClick={() => {
                  const nextVal = !enabled;
                  if (toggle.key === "addHookBanner") {
                    onChange({
                      ...config,
                      addHookBanner: nextVal,
                      titleOverlayMode: nextVal
                        ? config.titleOverlayMode === "none"
                          ? "hook_3s"
                          : config.titleOverlayMode
                        : "none",
                    });
                  } else {
                    onChange({ ...config, [toggle.key]: nextVal });
                  }
                }}
                className={`flex items-center justify-between rounded-2xl border px-3 py-2.5 text-left transition ${
                  enabled
                    ? "border-pulse-pink/35 bg-pulse-pink/[0.07]"
                    : "border-white/[0.08] bg-black/35"
                }`}
              >
                <div className="flex items-center gap-2 pr-2">
                  <Icon className="h-4 w-4 shrink-0 text-pulse-cyan" />
                  <div>
                    <p className="text-xs font-bold text-white">{toggle.title}</p>
                    <p className="text-[10px] text-zinc-400">{toggle.desc}</p>
                  </div>
                </div>
                <div
                  className={`flex h-5 w-9 shrink-0 items-center rounded-full p-0.5 transition ${
                    enabled
                      ? "justify-end bg-pulse-pink"
                      : "justify-start bg-zinc-700"
                  }`}
                >
                  <div className="h-4 w-4 rounded-full bg-white shadow" />
                </div>
              </button>
            );
          })}
        </div>

        {/* Split-Screen Retention Background (Satisfying Gameplay / Drift bottom half) */}
        <div className="mt-4 rounded-2xl border border-white/[0.08] bg-black/35 p-3.5">
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-xs font-bold text-white">
              <Film className="h-3.5 w-3.5 text-pulse-pink" />
              Split-Screen Rétention (vidéo satisfaisante en bas)
            </span>
            <span className="rounded-full bg-pulse-pink/15 px-2 py-0.5 text-[9px] font-bold text-pulse-pink">
              Boost Watch-Time
            </span>
          </div>
          <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-6">
            {RETENTION_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => onChange({ ...config, retentionBg: opt.id })}
                className={`rounded-xl py-2 text-[11px] font-bold transition ${
                  config.retentionBg === opt.id
                    ? "bg-pulse-cyan text-black shadow"
                    : "bg-white/[0.06] text-zinc-400 hover:text-white"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          {config.retentionBg === "custom_url" && (
            <input
              type="url"
              value={config.retentionBgUrl}
              onChange={(e) =>
                onChange({ ...config, retentionBgUrl: e.target.value })
              }
              placeholder="Colle un lien YouTube de gameplay (GTA, Subway, Drift...)"
              className="mt-2.5 w-full rounded-xl border border-white/15 bg-black/60 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
          )}
          {config.retentionBg === "custom_file" && (
            <p className="mt-2 text-[10px] text-zinc-400">
              Importe ton MP4 gameplay une seule fois dans{" "}
              <strong className="text-white">
                Moteur &amp; App → Vidéo Gameplay Perso
              </strong>
              .
            </p>
          )}
        </div>
      </section>
    </>
  );
}
