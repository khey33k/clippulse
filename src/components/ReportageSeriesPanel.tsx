import {
  AtSign,
  CalendarClock,
  CheckCircle2,
  ClipboardPaste,
  Clock,
  Film,
  Layers,
  Music2,
  Search,
  Sparkles,
  Subtitles,
  Tv,
  Wand2,
  Youtube,
} from "lucide-react";
import { CAPTION_STYLES, extractYoutubeId } from "@/data/demoData";
import {
  FramingMode,
  MusicPreset,
  PacingSpeed,
  ReportageArcMode,
  ReportageSeriesConfig,
  ReportageVisualStyle,
  RetentionBgPreset,
  TitleOverlayMode,
} from "@/types/clip";

const REPORTAGE_STYLES: Array<{
  id: ReportageVisualStyle;
  label: string;
  desc: string;
  tag: string;
}> = [
  {
    id: "viral_white_card",
    label: "Carte Blanche TikTok",
    desc: "Carte blanche native + (Partie N) + gros karaoké or",
    tag: "Top Viral 🔥",
  },
  {
    id: "dark_matte_serie",
    label: "Série Matte Sombre",
    desc: "16:9 complet + « Partie 1 » & « Partie 2 déjà postée »",
    tag: "Profile Clicks",
  },
  {
    id: "docu_immersif",
    label: "Docu Immersif 9:16",
    desc: "Plein écran 9:16 + carte blanche 4s au début",
    tag: "Cinéma",
  },
];

interface ReportageSeriesPanelProps {
  config: ReportageSeriesConfig;
  onChange: (next: ReportageSeriesConfig) => void;
}

const PART_COUNTS = [3, 4, 5, 6, 8, 10];

const PART_DURATIONS = [
  { sec: 45, label: "45s", hint: "Rapide" },
  { sec: 60, label: "60s", hint: "Monétisation 🔥" },
  { sec: 75, label: "75s", hint: "Immersion" },
  { sec: 90, label: "90s", hint: "Long format" },
];

const ARC_MODES: Array<{
  id: ReportageArcMode;
  label: string;
  desc: string;
  icon: typeof Sparkles;
}> = [
  {
    id: "auto_ai",
    label: "Meilleure histoire IA",
    desc: "Scanne 100 % du reportage",
    icon: Sparkles,
  },
  {
    id: "topic_focus",
    label: "Sujet précis",
    desc: "Cible un passage clé",
    icon: Search,
  },
  {
    id: "manual_start",
    label: "Depuis un timecode",
    desc: "Ex : à partir de 14:30",
    icon: Clock,
  },
];

const FRAMING_OPTIONS: Array<{
  id: FramingMode;
  label: string;
  desc: string;
}> = [
  {
    id: "blur_cinema",
    label: "Flou Cinéma 16:9",
    desc: "Recommandé TV • image entière",
  },
  {
    id: "auto_9_16",
    label: "Plein écran 9:16",
    desc: "Zoom IA + suivi visage",
  },
  {
    id: "split_screen",
    label: "Split Screen",
    desc: "Double cadre interview",
  },
];

const PACING_OPTIONS: Array<{ value: PacingSpeed; label: string; tag: string }> = [
  { value: 1.0, label: "1.0x", tag: "Naturel TV" },
  { value: 1.05, label: "1.05x", tag: "Dynamique" },
  { value: 1.1, label: "1.10x", tag: "Ultra rythmé" },
];

const MUSIC_OPTIONS: Array<{ id: MusicPreset; label: string; desc: string }> = [
  { id: "none", label: "Son TV original", desc: "Idéal reportages (recommandé)" },
  { id: "suspense_story", label: "Tension Enquête", desc: "Nappe discrète sous la voix" },
  { id: "lofi_podcast", label: "Docu Chill", desc: "Fond subtil continu" },
];

const RETENTION_OPTIONS: Array<{ id: RetentionBgPreset; label: string }> = [
  { id: "none", label: "Désactivé" },
  { id: "gta_drive", label: "GTA Ramp" },
  { id: "minecraft_parkour", label: "Parkour" },
  { id: "drift_night", label: "Drift Nuit" },
  { id: "custom_url", label: "Lien YT" },
];

const TITLE_MODES: Array<{ id: TitleOverlayMode; label: string }> = [
  { id: "full_video", label: "Toute la vidéo" },
  { id: "hook_3s", label: "Hook 3,5s" },
  { id: "none", label: "Aucun" },
];

function formatTotalArc(partCount: number, partDuration: number): string {
  const totalSec = partCount * partDuration;
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return s === 0 ? `${m} min` : `${m} min ${s.toString().padStart(2, "0")}s`;
}

export function ReportageSeriesPanel({
  config,
  onChange,
}: ReportageSeriesPanelProps) {
  const youtubeId = extractYoutubeId(config.youtubeUrl);

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        onChange({ ...config, youtubeUrl: text.trim() });
      }
    } catch {
      // Clipboard permission unavailable
    }
  };

  return (
    <>
      {/* 1. YouTube Documentary Source */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-rose-500/15 text-rose-400 ring-1 ring-rose-500/25">
              <Tv className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                1. Lien YouTube du reportage / documentaire
              </h3>
              <p className="text-[11px] text-zinc-400">
                Enquête Exclusive, Zone Interdite, Arte, Envoyé Spécial, crime doc (15 min à 2h)
              </p>
            </div>
          </div>
          <span className="hidden rounded-full border border-pulse-pink/30 bg-pulse-pink/10 px-2.5 py-1 text-[10px] font-bold text-pulse-pink sm:inline-block">
            Série 1 → {config.partCount}
          </span>
        </div>

        <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/45 p-1.5 transition focus-within:border-pulse-cyan/70 focus-within:ring-2 focus-within:ring-pulse-cyan/20">
          <Youtube className="ml-2 h-4 w-4 shrink-0 text-red-400" />
          <input
            type="url"
            inputMode="url"
            value={config.youtubeUrl}
            onChange={(e) =>
              onChange({ ...config, youtubeUrl: e.target.value })
            }
            placeholder="https://youtube.com/watch?v=... (reportage complet)"
            className="w-full bg-transparent px-1.5 py-2 text-sm text-white placeholder:text-zinc-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={handlePaste}
            className="flex shrink-0 items-center gap-1.5 rounded-xl bg-white/[0.08] px-3 py-2 text-xs font-semibold text-zinc-200 transition hover:bg-white/[0.14] active:scale-95"
          >
            <ClipboardPaste className="h-3.5 w-3.5" />
            Coller
          </button>
        </div>

        {youtubeId && (
          <div className="mt-3 flex items-center gap-3 rounded-2xl border border-emerald-400/25 bg-emerald-500/[0.07] p-2.5">
            <img
              src={`https://img.youtube.com/vi/${youtubeId}/mqdefault.jpg`}
              alt="Aperçu reportage"
              className="h-12 w-20 shrink-0 rounded-xl object-cover ring-1 ring-white/10"
            />
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-1.5 text-xs font-bold text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                Reportage détecté — découpe chirurgicale rapide prête
              </p>
              <p className="truncate text-[11px] text-zinc-400">
                Seule la séquence choisie est extraite (gain d&apos;espace disque + rapide même sur 1h30)
              </p>
            </div>
          </div>
        )}
      </section>

      {/* 2. Series Structure: Part Count + Duration + Arc Selection */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-pink/15 text-pulse-pink ring-1 ring-pulse-pink/25">
              <Layers className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                2. Découpage en Série (Partie 1 → {config.partCount})
              </h3>
              <p className="text-[11px] text-zinc-400">
                Épisodes chronologiques qui se suivent sans couper une seule phrase, avec cliffhangers
              </p>
            </div>
          </div>
          <span className="shrink-0 rounded-full bg-white/[0.07] px-2.5 py-1 text-[11px] font-bold text-pulse-cyan">
            ~{formatTotalArc(config.partCount, config.partDuration)} continu
          </span>
        </div>

        {/* Number of parts */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Nombre de parties
          </label>
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
            {PART_COUNTS.map((n) => {
              const active = config.partCount === n;
              return (
                <button
                  key={n}
                  type="button"
                  onClick={() => onChange({ ...config, partCount: n })}
                  className={`rounded-2xl border py-2.5 text-center text-xs font-black transition active:scale-95 ${
                    active
                      ? "border-pulse-pink/70 bg-gradient-to-br from-pulse-pink/25 to-rose-500/15 text-white shadow-neonPink"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20 hover:text-white"
                  }`}
                >
                  {n} parties
                </button>
              );
            })}
          </div>
        </div>

        {/* Duration per part */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Durée visée par partie
          </label>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {PART_DURATIONS.map((d) => {
              const active = config.partDuration === d.sec;
              return (
                <button
                  key={d.sec}
                  type="button"
                  onClick={() => onChange({ ...config, partDuration: d.sec })}
                  className={`rounded-2xl border px-3 py-2.5 text-left transition active:scale-95 ${
                    active
                      ? "border-pulse-cyan/70 bg-pulse-cyan/15 text-white shadow-neonCyan"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20 hover:text-white"
                  }`}
                >
                  <p className="text-sm font-black">{d.label}</p>
                  <p className="text-[10px] text-zinc-400">{d.hint}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Visual chronological chain preview */}
        <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {Array.from({ length: config.partCount }).map((_, idx) => (
              <div key={idx} className="flex items-center gap-1.5">
                <span className="rounded-lg border border-pulse-pink/40 bg-pulse-pink/15 px-2 py-1 text-[10px] font-black text-white">
                  P{idx + 1}/{config.partCount}
                </span>
                {idx < config.partCount - 1 && (
                  <span className="text-[10px] font-bold text-pulse-cyan">→</span>
                )}
              </div>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-zinc-400">
            Coupures calées sur les fins de phrases en suspense : la Partie 2 reprend exactement au mot suivant la Partie 1.
          </p>
        </div>

        {/* Arc Selection Mode */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Passage du reportage à transformer en série
          </label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {ARC_MODES.map((m) => {
              const Icon = m.icon;
              const active = config.arcMode === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => onChange({ ...config, arcMode: m.id })}
                  className={`flex items-start gap-2.5 rounded-2xl border p-3 text-left transition ${
                    active
                      ? "border-pulse-cyan/70 bg-pulse-cyan/10 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  <Icon
                    className={`mt-0.5 h-4 w-4 shrink-0 ${
                      active ? "text-pulse-cyan" : "text-zinc-500"
                    }`}
                  />
                  <div>
                    <p className="text-xs font-bold text-white">{m.label}</p>
                    <p className="text-[10px] text-zinc-400">{m.desc}</p>
                  </div>
                </button>
              );
            })}
          </div>

          {config.arcMode === "topic_focus" && (
            <input
              type="text"
              value={config.focusTopic}
              onChange={(e) =>
                onChange({ ...config, focusTopic: e.target.value })
              }
              placeholder="Ex : la perquisition, l'interview en caméra cachée, l'évasion..."
              className="mt-2.5 w-full rounded-2xl border border-pulse-cyan/40 bg-black/55 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
          )}

          {config.arcMode === "manual_start" && (
            <div className="mt-2.5 flex items-center gap-2.5 rounded-2xl border border-pulse-cyan/40 bg-black/55 px-3.5 py-2">
              <Clock className="h-4 w-4 shrink-0 text-pulse-cyan" />
              <input
                type="text"
                value={config.startTimeInput}
                onChange={(e) =>
                  onChange({ ...config, startTimeInput: e.target.value })
                }
                placeholder="14:30 (MM:SS ou HH:MM:SS)"
                className="w-full bg-transparent text-sm font-semibold text-white placeholder:text-zinc-500 focus:outline-none"
              />
            </div>
          )}
        </div>
      </section>

      {/* 3. Series Branding, Framing, Subtitles & Scheduling */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-cyan/15 text-pulse-cyan ring-1 ring-pulse-cyan/25">
            <Wand2 className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-white">
              3. Habillage Série, Sous-titres &amp; Diffusion
            </h3>
            <p className="text-[11px] text-zinc-400">
              Badge « PARTIE 1/{config.partCount} », appel à la Partie suivante, recadrage TV &amp; planning
            </p>
          </div>
        </div>

        {/* Viral Reportage Visual Layout */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Format Visuel Viral Reportage
          </label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {REPORTAGE_STYLES.map((st) => {
              const active = (config.visualStyle || "viral_white_card") === st.id;
              return (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => onChange({ ...config, visualStyle: st.id })}
                  className={`rounded-2xl border p-3 text-left transition active:scale-95 ${
                    active
                      ? "border-amber-400 bg-amber-400/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <p className="text-xs font-extrabold text-white">{st.label}</p>
                    <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">
                      {st.tag}
                    </span>
                  </div>
                  <p className="mt-1 text-[10px] leading-snug text-zinc-400">
                    {st.desc}
                  </p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Custom Series Title + Watermark */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-[11px] font-bold text-zinc-300">
              Titre de la série (optionnel, auto IA si vide)
            </label>
            <input
              type="text"
              value={config.seriesTitle}
              onChange={(e) =>
                onChange({ ...config, seriesTitle: e.target.value })
              }
              placeholder="Ex : INFILTRATION DANS UN CARTEL"
              className="w-full rounded-2xl border border-white/10 bg-black/45 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:border-pulse-cyan/70 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1.5 flex items-center gap-1 text-[11px] font-bold text-zinc-300">
              <AtSign className="h-3.5 w-3.5 text-pulse-cyan" />
              Watermark bas-milieu
            </label>
            <input
              type="text"
              value={config.watermarkText}
              onChange={(e) =>
                onChange({ ...config, watermarkText: e.target.value })
              }
              placeholder="@clip.rd"
              className="w-full rounded-2xl border border-white/10 bg-black/45 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:border-pulse-cyan/70 focus:outline-none"
            />
          </div>
        </div>

        {/* Key Series Toggles */}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">
                Badge « PARTIE 1 / {config.partCount} »
              </p>
              <p className="text-[10px] text-zinc-400">
                Visible tout au long de chaque épisode
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.showPartBadge}
              onChange={(e) =>
                onChange({ ...config, showPartBadge: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-pink"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">
                CTA fin « SUITE EN PARTIE 2 › »
              </p>
              <p className="text-[10px] text-zinc-400">
                Apparaît sur les 3 dernières secondes
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.showNextPartCta}
              onChange={(e) =>
                onChange({ ...config, showNextPartCta: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-cyan"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Whisper Local 0 €</p>
              <p className="text-[10px] text-zinc-400">
                Sous-titres mot-à-mot ultra précis
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.useWhisper}
              onChange={(e) =>
                onChange({ ...config, useWhisper: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-cyan"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Émojis IA + Active Speaker</p>
              <p className="text-[10px] text-zinc-400">
                Émojis karaoké &amp; suivi de l&apos;orateur
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.subtitleEmojis && config.activeSpeaker}
              onChange={(e) =>
                onChange({
                  ...config,
                  subtitleEmojis: e.target.checked,
                  activeSpeaker: e.target.checked,
                })
              }
              className="h-4 w-4 accent-pulse-cyan"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Auto B-Roll IA (anti-ennui)</p>
              <p className="text-[10px] text-zinc-400">
                Plans d&apos;illustration 2s sur les longs récits
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.autoBroll}
              onChange={(e) =>
                onChange({ ...config, autoBroll: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-pink"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Boucle Infinie (Loop)</p>
              <p className="text-[10px] text-zinc-400">
                Coupe fin propre pour booster les relectures
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.seamlessLoop}
              onChange={(e) =>
                onChange({ ...config, seamlessLoop: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-cyan"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Barre Rétention TikTok</p>
              <p className="text-[10px] text-zinc-400">
                Barre de progression animée en bas
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.progressBar}
              onChange={(e) =>
                onChange({ ...config, progressBar: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-pink"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">CTA « Abonne-toi » fin</p>
              <p className="text-[10px] text-zinc-400">
                Pastille animée les 3 dernières secondes
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.followCta}
              onChange={(e) =>
                onChange({ ...config, followCta: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-cyan"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-pulse-violet/35 bg-pulse-violet/10 px-3.5 py-2.5">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-4 w-4 shrink-0 text-pulse-cyan" />
              <div>
                <p className="text-xs font-bold text-white">
                  Planifier auto (1 partie / jour)
                </p>
                <p className="text-[10px] text-zinc-400">
                  Ajoute Partie 1 → {config.partCount} aux pics TikTok FR
                </p>
              </div>
            </div>
            <input
              type="checkbox"
              checked={config.autoSchedule}
              onChange={(e) =>
                onChange({ ...config, autoSchedule: e.target.checked })
              }
              className="h-4 w-4 accent-pulse-cyan"
            />
          </label>
        </div>

        {/* Framing Mode */}
        <div>
          <label className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            <Film className="h-3.5 w-3.5 text-pulse-cyan" />
            Recadrage 9:16
          </label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {FRAMING_OPTIONS.map((f) => {
              const active = config.framingMode === f.id;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => onChange({ ...config, framingMode: f.id })}
                  className={`rounded-2xl border p-3 text-left transition ${
                    active
                      ? "border-pulse-cyan/70 bg-pulse-cyan/10 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  <p className="text-xs font-bold text-white">{f.label}</p>
                  <p className="text-[10px] text-zinc-400">{f.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Subtitle Style */}
        <div>
          <label className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            <Subtitles className="h-3.5 w-3.5 text-pulse-cyan" />
            Sous-titres karaoké
          </label>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {CAPTION_STYLES.map((style) => {
              const active = config.captionStyle === style.id;
              return (
                <button
                  key={style.id}
                  type="button"
                  onClick={() =>
                    onChange({ ...config, captionStyle: style.id })
                  }
                  className={`rounded-2xl border px-2.5 py-2 text-center text-xs font-bold transition ${
                    active
                      ? "border-pulse-cyan/70 bg-pulse-cyan/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  {style.name}
                </button>
              );
            })}
          </div>
        </div>

        {/* Speed + Title display + Music */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-[11px] font-bold text-zinc-400">
              Affichage du titre en haut
            </label>
            <div className="grid grid-cols-3 gap-1.5">
              {TITLE_MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() =>
                    onChange({ ...config, titleOverlayMode: m.id })
                  }
                  className={`rounded-xl border py-2 text-[11px] font-bold transition ${
                    config.titleOverlayMode === m.id
                      ? "border-pulse-pink/70 bg-pulse-pink/20 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-[11px] font-bold text-zinc-400">
              Vitesse / Rythme
            </label>
            <div className="grid grid-cols-3 gap-1.5">
              {PACING_OPTIONS.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => onChange({ ...config, pacingSpeed: p.value })}
                  className={`rounded-xl border py-1.5 text-center transition ${
                    config.pacingSpeed === p.value
                      ? "border-pulse-violet/70 bg-pulse-violet/25 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400"
                  }`}
                >
                  <p className="text-xs font-black">{p.label}</p>
                  <p className="text-[9px] text-zinc-400">{p.tag}</p>
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Background Music (default: Original TV audio) */}
        <div>
          <label className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            <Music2 className="h-3.5 w-3.5 text-pulse-cyan" />
            Audio / Ambiance de fond
          </label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {MUSIC_OPTIONS.map((m) => {
              const active = config.musicPreset === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => onChange({ ...config, musicPreset: m.id })}
                  className={`rounded-2xl border p-2.5 text-left transition ${
                    active
                      ? "border-pulse-cyan/70 bg-pulse-cyan/10 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  <p className="text-xs font-bold text-white">{m.label}</p>
                  <p className="text-[10px] text-zinc-400">{m.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Optional Split-Screen Retention */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Split-Screen Rétention (optionnel en bas)
          </label>
          <div className="flex flex-wrap gap-1.5">
            {RETENTION_OPTIONS.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => onChange({ ...config, retentionBg: r.id })}
                className={`rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                  config.retentionBg === r.id
                    ? "border-pulse-cyan/70 bg-pulse-cyan/20 text-white"
                    : "border-white/10 bg-black/35 text-zinc-400 hover:text-white"
                }`}
              >
                {r.label}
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
              placeholder="Lien YouTube de la vidéo satisfaisante du bas..."
              className="mt-2 w-full rounded-2xl border border-white/10 bg-black/45 px-3.5 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan/70 focus:outline-none"
            />
          )}
        </div>
      </section>
    </>
  );
}
