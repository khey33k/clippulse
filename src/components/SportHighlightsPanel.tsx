import { useState } from "react";
import {
  AtSign,
  CalendarClock,
  CheckCircle2,
  ClipboardPaste,
  Clock,
  Film,
  Flame,
  Layers,
  Loader2,
  Music2,
  Radar,
  Search,
  Sparkles,
  Subtitles,
  Trophy,
  Wand2,
  Youtube,
  Zap,
} from "lucide-react";
import { CAPTION_STYLES, extractYoutubeId } from "@/data/demoData";
import { fetchYesterdayHighlights } from "@/lib/api";
import {
  FramingMode,
  HighlightSelectionMode,
  MusicPreset,
  PacingSpeed,
  RetentionBgPreset,
  SportCategory,
  SportHighlightsConfig,
  SportVisualStyle,
  TitleOverlayMode,
  YesterdayHighlightItem,
} from "@/types/clip";

interface SportHighlightsPanelProps {
  config: SportHighlightsConfig;
  onChange: (next: SportHighlightsConfig) => void;
  isBackendOnline: boolean;
  onNotify?: (msg: string) => void;
}

const SPORT_OPTIONS: Array<{
  id: SportCategory;
  label: string;
  emoji: string;
  badge: string;
}> = [
  { id: "boxing", label: "Boxe", emoji: "🥊", badge: "BOXE" },
  { id: "football", label: "Football", emoji: "⚽", badge: "FOOT" },
  { id: "mma", label: "UFC / MMA", emoji: "🥋", badge: "MMA" },
  { id: "basketball", label: "NBA / Basket", emoji: "🏀", badge: "NBA" },
  { id: "all", label: "Tous Sports", emoji: "🔥", badge: "SPORT" },
];

const PART_COUNTS = [3, 4, 5, 6, 8, 10];

const PART_DURATIONS = [
  { sec: 25, label: "25s", hint: "KO / But flash" },
  { sec: 35, label: "35s", hint: "Idéal Highlights 🔥" },
  { sec: 45, label: "45s", hint: "Action + ralenti" },
  { sec: 60, label: "60s", hint: "Monétisation" },
];

const SELECTION_MODES: Array<{
  id: HighlightSelectionMode;
  label: string;
  desc: string;
  icon: typeof Zap;
}> = [
  {
    id: "action_peaks",
    label: "Moments Forts IA",
    desc: "Buts, KO, pics stade & chapitres",
    icon: Zap,
  },
  {
    id: "continuous_sequence",
    label: "Série Continue 1→N",
    desc: "Ex: dernier round / tirs au but",
    icon: Layers,
  },
  {
    id: "moment_focus",
    label: "Action / Round précis",
    desc: "Ex: KO round 9, but Mbappé",
    icon: Search,
  },
  {
    id: "manual_start",
    label: "Depuis un timecode",
    desc: "Ex: à partir de 12:40",
    icon: Clock,
  },
];

const SPORT_VISUAL_STYLES: Array<{
  id: SportVisualStyle;
  label: string;
  tag: string;
  desc: string;
  patch: Partial<SportHighlightsConfig>;
}> = [
  {
    id: "square_cinema",
    label: "Carré Cinéma 1:1",
    tag: "Viral 🔥",
    desc: "1:1 net sur fond noir pur + outro signature (@avr / @cernboxing)",
    patch: {
      visualStyle: "square_cinema",
      captionStyle: "none",
      showPartBadge: false,
      showNextPartCta: false,
      progressBar: false,
      titleOverlayMode: "hook_3s",
    },
  },
  {
    id: "dark_arena",
    label: "Dark Arena 4:5",
    tag: "Boxe / UFC",
    desc: "Cadre 4:5 sur noir profond + contraste sombre ring (@thejab)",
    patch: {
      visualStyle: "dark_arena",
      captionStyle: "none",
      showPartBadge: false,
      showNextPartCta: false,
      progressBar: false,
      titleOverlayMode: "hook_3s",
    },
  },
  {
    id: "vintage_film",
    label: "Film Vintage 1:1",
    tag: "Légende Foot",
    desc: "1:1 grain cinéma chaud + signature dorée & outro (@visiioner)",
    patch: {
      visualStyle: "vintage_film",
      captionStyle: "none",
      showPartBadge: false,
      showNextPartCta: false,
      progressBar: false,
      titleOverlayMode: "none",
    },
  },
  {
    id: "clean_9_16",
    label: "Clean 9:16 Pur",
    tag: "Plein écran",
    desc: "9:16 plein écran net + titre blanc minimal sans encadré (@ab.ftbl)",
    patch: {
      visualStyle: "clean_9_16",
      framingMode: "auto_9_16",
      captionStyle: "none",
      showPartBadge: false,
      showNextPartCta: false,
      progressBar: false,
      titleOverlayMode: "hook_3s",
    },
  },
  {
    id: "broadcast_live",
    label: "Broadcast TV",
    tag: "Série 1/N",
    desc: "Pastille BOXE/FOOT 1/N + sous-titres commentateurs + CTA",
    patch: {
      visualStyle: "broadcast_live",
      framingMode: "blur_cinema",
      captionStyle: "hormozi",
      showPartBadge: true,
      showNextPartCta: true,
      progressBar: true,
      titleOverlayMode: "full_video",
    },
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
    desc: "Recommandé Sport • terrain & ring entiers",
  },
  {
    id: "auto_9_16",
    label: "Plein écran 9:16",
    desc: "Zoom dynamique centré sur l'action",
  },
  {
    id: "split_screen",
    label: "Split Screen",
    desc: "Double cadre plan large + zoom",
  },
];

const PACING_OPTIONS: Array<{ value: PacingSpeed; label: string; tag: string }> = [
  { value: 1.0, label: "1.0x", tag: "Vitesse réelle" },
  { value: 1.05, label: "1.05x", tag: "Rythme TikTok" },
  { value: 1.1, label: "1.10x", tag: "Ultra nerveux" },
];

const MUSIC_OPTIONS: Array<{ id: MusicPreset; label: string; desc: string }> = [
  { id: "none", label: "Son Stade / TV", desc: "Public & commentateurs (recommandé)" },
  { id: "phonk_drive", label: "Phonk Impact", desc: "Sous-mix agressif KO & buts" },
  { id: "hype_electro", label: "Electro Hype", desc: "Énergie highlights rapide" },
  { id: "suspense_story", label: "Tension Finale", desc: "Montée dramatique fin de combat" },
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

function formatViews(v: number): string {
  if (!v || v <= 0) return "";
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(1)}M vues`;
  if (v >= 1_000) return `${Math.round(v / 1_000)}k vues`;
  return `${v} vues`;
}

function badgePrefixForSport(sport: SportCategory): string {
  return SPORT_OPTIONS.find((s) => s.id === sport)?.badge || "SPORT";
}

export function SportHighlightsPanel({
  config,
  onChange,
  isBackendOnline,
  onNotify,
}: SportHighlightsPanelProps) {
  const youtubeId = extractYoutubeId(config.youtubeUrl);
  const [radarQuery, setRadarQuery] = useState("");
  const [radarLoading, setRadarLoading] = useState(false);
  const [radarItems, setRadarItems] = useState<YesterdayHighlightItem[]>([]);
  const [radarDate, setRadarDate] = useState("");
  const [radarSearched, setRadarSearched] = useState(false);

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

  const handleSearchYesterday = async (sportOverride?: SportCategory) => {
    if (!isBackendOnline) {
      onNotify?.("Active le moteur local pour scanner YouTube en direct.");
      return;
    }
    const targetSport = sportOverride ?? config.sport;
    setRadarLoading(true);
    setRadarSearched(true);
    try {
      const res = await fetchYesterdayHighlights(targetSport, radarQuery);
      setRadarItems(res.items);
      setRadarDate(res.referenceDate);
      if (res.items.length === 0) {
        onNotify?.("Aucun résumé trouvé pour cette recherche — essaie un nom d'équipe ou de boxeur.");
      }
    } catch (err) {
      onNotify?.(
        err instanceof Error ? err.message : "Erreur lors de la recherche sport."
      );
    } finally {
      setRadarLoading(false);
    }
  };

  const handlePickRadarItem = (item: YesterdayHighlightItem) => {
    onChange({
      ...config,
      youtubeUrl: item.url,
      sport: item.sport !== "all" ? item.sport : config.sport,
      matchTitle: item.suggestedMatchTitle || config.matchTitle,
    });
    onNotify?.(`Match / combat chargé : ${item.suggestedMatchTitle || item.title}`);
  };

  const badgePrefix = badgePrefixForSport(config.sport);

  return (
    <>
      {/* 1. Sport Category + Yesterday Radar + YouTube URL */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-amber-500/15 text-amber-400 ring-1 ring-amber-400/30">
              <Trophy className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                1. Combat ou match de la veille (Boxe, Foot, MMA, NBA)
              </h3>
              <p className="text-[11px] text-zinc-400">
                Colle un lien YouTube (résumé ou combat complet) ou trouve ceux de la veille en 1 clic
              </p>
            </div>
          </div>
          <span className="hidden rounded-full border border-amber-400/35 bg-amber-500/15 px-2.5 py-1 text-[10px] font-black text-amber-300 sm:inline-block">
            {badgePrefix} • 1 → {config.partCount}
          </span>
        </div>

        {/* Sport selector pills */}
        <div className="flex flex-wrap gap-2">
          {SPORT_OPTIONS.map((sp) => {
            const active = config.sport === sp.id;
            return (
              <button
                key={sp.id}
                type="button"
                onClick={() => onChange({ ...config, sport: sp.id })}
                className={`flex items-center gap-1.5 rounded-2xl border px-3 py-2 text-xs font-extrabold transition active:scale-95 ${
                  active
                    ? "border-amber-400/75 bg-gradient-to-r from-amber-500/20 to-pulse-pink/20 text-white shadow"
                    : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20 hover:text-white"
                }`}
              >
                <span>{sp.emoji}</span>
                <span>{sp.label}</span>
              </button>
            );
          })}
        </div>

        {/* Radar Matchs & Combats de la veille */}
        <div className="rounded-2xl border border-pulse-cyan/25 bg-gradient-to-br from-pulse-cyan/[0.06] via-black/40 to-amber-500/[0.05] p-3">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-extrabold text-pulse-cyan">
              <Radar className="h-3.5 w-3.5" />
              Radar Matchs &amp; Combats de la veille
              {radarDate && (
                <span className="rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-semibold text-zinc-300">
                  {radarDate}
                </span>
              )}
            </div>
            <span className="text-[10px] text-zinc-400">
              Recherche YouTube 0 € • résumés &amp; combats complets
            </span>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="flex flex-1 items-center gap-2 rounded-xl border border-white/10 bg-black/50 px-3 py-1.5">
              <Search className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
              <input
                type="text"
                value={radarQuery}
                onChange={(e) => setRadarQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void handleSearchYesterday();
                  }
                }}
                placeholder="Ex : PSG, Real Madrid, Usyk, Fury, UFC, Lakers (ou laisse vide)..."
                className="w-full bg-transparent text-xs text-white placeholder:text-zinc-500 focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={() => void handleSearchYesterday()}
              disabled={radarLoading}
              className="flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-amber-500 to-pulse-pink px-3.5 py-2 text-xs font-black text-white shadow transition hover:brightness-110 active:scale-95 disabled:opacity-60"
            >
              {radarLoading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Flame className="h-3.5 w-3.5" />
              )}
              {radarLoading ? "Scan YouTube..." : "Trouver la veille"}
            </button>
          </div>

          {radarItems.length > 0 && (
            <div className="mt-3 grid max-h-64 grid-cols-1 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
              {radarItems.map((item) => {
                const isSelected = config.youtubeUrl.includes(item.id);
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handlePickRadarItem(item)}
                    className={`group flex items-center gap-2.5 rounded-xl border p-2 text-left transition ${
                      isSelected
                        ? "border-emerald-400/70 bg-emerald-500/15"
                        : "border-white/10 bg-black/45 hover:border-pulse-cyan/50 hover:bg-white/[0.06]"
                    }`}
                  >
                    <div className="relative h-12 w-20 shrink-0 overflow-hidden rounded-lg bg-zinc-900">
                      <img
                        src={item.thumbnail}
                        alt={item.title}
                        className="h-full w-full object-cover transition group-hover:scale-105"
                      />
                      <span className="absolute bottom-0.5 right-0.5 rounded bg-black/85 px-1 py-0.5 text-[9px] font-bold text-white">
                        {item.durationLabel}
                      </span>
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-amber-400/20 px-1.5 py-0.5 text-[8px] font-black text-amber-300">
                          {item.badge}
                        </span>
                        {item.views > 0 && (
                          <span className="truncate text-[9px] text-zinc-400">
                            {formatViews(item.views)}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 line-clamp-2 text-[11px] font-bold leading-tight text-white">
                        {item.title}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {radarSearched && !radarLoading && radarItems.length === 0 && (
            <p className="mt-2.5 text-[11px] text-zinc-400">
              Aucun résultat trouvé. Essaie un mot-clé précis (nom de l&apos;équipe ou du combattant) ou colle directement ton lien YouTube ci-dessous.
            </p>
          )}
        </div>

        {/* Direct YouTube URL Input */}
        <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/45 p-1.5 transition focus-within:border-pulse-cyan/70 focus-within:ring-2 focus-within:ring-pulse-cyan/20">
          <Youtube className="ml-2 h-4 w-4 shrink-0 text-red-400" />
          <input
            type="url"
            inputMode="url"
            value={config.youtubeUrl}
            onChange={(e) =>
              onChange({ ...config, youtubeUrl: e.target.value })
            }
            placeholder="https://youtube.com/watch?v=... (résumé match ou combat complet)"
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
          <div className="flex items-center gap-3 rounded-2xl border border-emerald-400/25 bg-emerald-500/[0.07] p-2.5">
            <img
              src={`https://img.youtube.com/vi/${youtubeId}/mqdefault.jpg`}
              alt="Aperçu match ou combat"
              className="h-12 w-20 shrink-0 rounded-xl object-cover ring-1 ring-white/10"
            />
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-1.5 text-xs font-bold text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                Match / Combat détecté — chapitres + pics d&apos;ambiance stade prêts
              </p>
              <p className="truncate text-[11px] text-zinc-400">
                Fonctionne même sans sous-titres grâce au scan des explosions du public et commentateurs
              </p>
            </div>
          </div>
        )}
      </section>

      {/* 2. Highlights Structure: Count + Duration + Selection Mode */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-pink/15 text-pulse-pink ring-1 ring-pulse-pink/25">
              <Layers className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                2. Découpage Highlights ({badgePrefix} 1 → {config.partCount})
              </h3>
              <p className="text-[11px] text-zinc-400">
                Enchaînement chronologique des actions clés — le viewer regarde tout le combat/match sur ton profil
              </p>
            </div>
          </div>
          <span className="shrink-0 rounded-full bg-white/[0.07] px-2.5 py-1 text-[11px] font-bold text-amber-300">
            {config.partCount} × ~{config.partDuration}s
          </span>
        </div>

        {/* Number of highlights */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Nombre de highlights / parties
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
                      ? "border-amber-400/75 bg-gradient-to-br from-amber-500/25 to-pulse-pink/20 text-white shadow"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20 hover:text-white"
                  }`}
                >
                  {n} clips
                </button>
              );
            })}
          </div>
        </div>

        {/* Duration per highlight */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Durée visée par clip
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

        {/* Visual chronological chain */}
        <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {Array.from({ length: config.partCount }).map((_, idx) => (
              <div key={idx} className="flex items-center gap-1.5">
                <span className="rounded-lg border border-amber-400/40 bg-amber-500/15 px-2 py-1 text-[10px] font-black text-white">
                  {badgePrefix} {idx + 1}/{config.partCount}
                </span>
                {idx < config.partCount - 1 && (
                  <span className="text-[10px] font-bold text-pulse-cyan">→</span>
                )}
              </div>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-zinc-400">
            {config.selectionMode === "continuous_sequence"
              ? "Mode Série Continue : découpe un passage intense d'un bloc sans aucune coupure (idéal dernier round ou tirs au but)."
              : "Mode Moments Forts IA : cible automatiquement chaque but, KO, knockdown ou arrêt décisif avec 3 à 5s de montée en tension avant l'impact."}
          </p>
        </div>

        {/* Selection Mode */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Méthode de sélection dans le match / combat
          </label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {SELECTION_MODES.map((m) => {
              const Icon = m.icon;
              const active = config.selectionMode === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => onChange({ ...config, selectionMode: m.id })}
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
                  <div className="min-w-0">
                    <p className="text-xs font-extrabold">{m.label}</p>
                    <p className="mt-0.5 text-[10px] text-zinc-400">{m.desc}</p>
                  </div>
                </button>
              );
            })}
          </div>

          {config.selectionMode === "moment_focus" && (
            <div className="mt-2.5 rounded-2xl border border-pulse-cyan/30 bg-pulse-cyan/[0.06] p-3">
              <label className="mb-1.5 block text-[11px] font-bold text-pulse-cyan">
                Quelle action, quel joueur ou quel round cibler ?
              </label>
              <input
                type="text"
                value={config.focusMoment}
                onChange={(e) =>
                  onChange({ ...config, focusMoment: e.target.value })
                }
                placeholder="Ex : Round 9 KO, tous les buts de Mbappé, tirs au but, derniers échanges..."
                className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan/60 focus:outline-none"
              />
            </div>
          )}

          {config.selectionMode === "manual_start" && (
            <div className="mt-2.5 rounded-2xl border border-pulse-cyan/30 bg-pulse-cyan/[0.06] p-3">
              <label className="mb-1.5 block text-[11px] font-bold text-pulse-cyan">
                Timecode de départ (MM:SS ou HH:MM:SS)
              </label>
              <input
                type="text"
                value={config.startTimeInput}
                onChange={(e) =>
                  onChange({ ...config, startTimeInput: e.target.value })
                }
                placeholder="Ex : 12:40 ou 1:05:20"
                className="w-40 rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs font-mono font-bold text-white placeholder:text-zinc-500 focus:border-pulse-cyan/60 focus:outline-none"
              />
            </div>
          )}
        </div>
      </section>

      {/* 3. Format Visuel Viral Sport & Habillage */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-cyan/15 text-pulse-cyan ring-1 ring-pulse-cyan/25">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                3. Format Visuel Viral Sport &amp; Signature
              </h3>
              <p className="text-[11px] text-zinc-400">
                Entraîné sur 6 comptes viraux sport : 1:1 / 4:5 sur fond noir OLED sans bannière qui cache l&apos;action
              </p>
            </div>
          </div>
          <span className="hidden rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-bold text-emerald-300 sm:inline-block">
            DNA Viral ✓
          </span>
        </div>

        {/* 5 Viral Sport Visual Style Cards */}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {SPORT_VISUAL_STYLES.map((vs) => {
            const active = (config.visualStyle || "square_cinema") === vs.id;
            return (
              <button
                key={vs.id}
                type="button"
                onClick={() => onChange({ ...config, ...vs.patch })}
                className={`rounded-2xl border p-3 text-left transition active:scale-[0.99] ${
                  active
                    ? "border-amber-400/80 bg-gradient-to-br from-amber-500/20 via-black/45 to-pulse-pink/15 text-white shadow"
                    : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/25 hover:text-white"
                }`}
              >
                <div className="flex items-center justify-between gap-1.5">
                  <p className="text-xs font-black text-white">{vs.label}</p>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[9px] font-black ${
                      active
                        ? "bg-amber-400 text-black"
                        : "bg-white/10 text-zinc-300"
                    }`}
                  >
                    {vs.tag}
                  </span>
                </div>
                <p className="mt-1 text-[10px] leading-snug text-zinc-400">
                  {vs.desc}
                </p>
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
              Affiche du combat / match (optionnel)
            </label>
            <input
              type="text"
              value={config.matchTitle}
              onChange={(e) =>
                onChange({ ...config, matchTitle: e.target.value })
              }
              placeholder="Auto IA (ex: USYK VS FURY • KO)"
              className="w-full rounded-2xl border border-white/10 bg-black/45 px-3.5 py-2.5 text-xs font-semibold text-white placeholder:text-zinc-500 focus:border-pulse-cyan/60 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
              <AtSign className="h-3 w-3 text-pulse-cyan" />
              Watermark bas-milieu
            </label>
            <input
              type="text"
              value={config.watermarkText}
              onChange={(e) =>
                onChange({ ...config, watermarkText: e.target.value })
              }
              placeholder="@clip.rd54"
              className="w-full rounded-2xl border border-white/10 bg-black/45 px-3.5 py-2.5 text-xs font-semibold text-white placeholder:text-zinc-500 focus:border-pulse-cyan/60 focus:outline-none"
            />
          </div>
        </div>

        {/* Title overlay display mode */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Affichage de la bannière affiche en haut
          </label>
          <div className="grid grid-cols-3 gap-2">
            {TITLE_MODES.map((tm) => {
              const active = config.titleOverlayMode === tm.id;
              return (
                <button
                  key={tm.id}
                  type="button"
                  onClick={() =>
                    onChange({ ...config, titleOverlayMode: tm.id })
                  }
                  className={`rounded-2xl border py-2 text-xs font-bold transition ${
                    active
                      ? "border-pulse-pink/70 bg-pulse-pink/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  {tm.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Sport Overlay Toggles */}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">
                Badge « {badgePrefix} • 1/{config.partCount} »
              </p>
              <p className="text-[10px] text-zinc-400">
                Pastille broadcast permanente en haut
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.showPartBadge}
              onChange={(e) =>
                onChange({ ...config, showPartBadge: e.target.checked })
              }
              className="h-4 w-4 accent-amber-400"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">
                CTA « Action suivante › »
              </p>
              <p className="text-[10px] text-zinc-400">
                Apparaît les 4 dernières secondes
              </p>
            </div>
            <input
              type="checkbox"
              checked={config.showNextPartCta}
              onChange={(e) =>
                onChange({ ...config, showNextPartCta: e.target.checked })
              }
              className="h-4 w-4 accent-cyan-400"
            />
          </label>
        </div>
      </section>

      {/* 4. Framing, Subtitles, Audio & Auto-Schedule */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-violet-500/15 text-violet-300 ring-1 ring-violet-400/25">
            <Wand2 className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-white">
              4. Format 9:16, Sous-titres &amp; Son Stade
            </h3>
            <p className="text-[11px] text-zinc-400">
              Flou Cinéma 16:9 garde tout le terrain / les 2 boxeurs visibles sans rien couper
            </p>
          </div>
        </div>

        {/* Framing */}
        <div>
          <label className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            <Film className="h-3.5 w-3.5 text-pulse-cyan" />
            Cadrage 9:16
          </label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {FRAMING_OPTIONS.map((fr) => {
              const active = config.framingMode === fr.id;
              return (
                <button
                  key={fr.id}
                  type="button"
                  onClick={() => onChange({ ...config, framingMode: fr.id })}
                  className={`rounded-2xl border p-3 text-left transition ${
                    active
                      ? "border-pulse-cyan/70 bg-pulse-cyan/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  <p className="text-xs font-extrabold">{fr.label}</p>
                  <p className="mt-0.5 text-[10px] text-zinc-400">{fr.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Captions */}
        <div>
          <label className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            <Subtitles className="h-3.5 w-3.5 text-pulse-pink" />
            Sous-titres commentateurs
          </label>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {CAPTION_STYLES.map((st) => {
              const active = config.captionStyle === st.id;
              return (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => onChange({ ...config, captionStyle: st.id })}
                  className={`rounded-2xl border px-2.5 py-2 text-center text-xs font-bold transition ${
                    active
                      ? "border-pulse-pink/70 bg-pulse-pink/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  {st.name}
                </button>
              );
            })}
          </div>
        </div>

        {/* Speed + Music */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
              Rythme &amp; vitesse
            </label>
            <div className="grid grid-cols-3 gap-2">
              {PACING_OPTIONS.map((sp) => {
                const active = config.pacingSpeed === sp.value;
                return (
                  <button
                    key={sp.value}
                    type="button"
                    onClick={() => onChange({ ...config, pacingSpeed: sp.value })}
                    className={`rounded-2xl border py-2 text-center transition ${
                      active
                        ? "border-pulse-cyan/70 bg-pulse-cyan/15 text-white"
                        : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                    }`}
                  >
                    <p className="text-xs font-black">{sp.label}</p>
                    <p className="text-[9px] text-zinc-400">{sp.tag}</p>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
              <Music2 className="h-3.5 w-3.5 text-pulse-cyan" />
              Ambiance audio
            </label>
            <div className="grid grid-cols-2 gap-1.5">
              {MUSIC_OPTIONS.map((m) => {
                const active = config.musicPreset === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => onChange({ ...config, musicPreset: m.id })}
                    className={`rounded-xl border px-2.5 py-2 text-left transition ${
                      active
                        ? "border-pulse-pink/70 bg-pulse-pink/15 text-white"
                        : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                    }`}
                  >
                    <p className="text-[11px] font-extrabold">{m.label}</p>
                    <p className="truncate text-[9px] text-zinc-400">{m.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Retention Split-Screen (optional) */}
        <div>
          <label className="mb-2 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Split-Screen Rétention (optionnel)
          </label>
          <div className="flex flex-wrap gap-1.5">
            {RETENTION_OPTIONS.map((r) => {
              const active = config.retentionBg === r.id;
              return (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => onChange({ ...config, retentionBg: r.id })}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                    active
                      ? "border-pulse-cyan/70 bg-pulse-cyan/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20"
                  }`}
                >
                  {r.label}
                </button>
              );
            })}
          </div>
          {config.retentionBg === "custom_url" && (
            <input
              type="url"
              value={config.retentionBgUrl}
              onChange={(e) =>
                onChange({ ...config, retentionBgUrl: e.target.value })
              }
              placeholder="https://youtube.com/watch?v=... (vidéo de fond bas)"
              className="mt-2 w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan/60 focus:outline-none"
            />
          )}
        </div>

        {/* Pro toggles + Auto-schedule */}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Barre de progression</p>
              <p className="text-[10px] text-zinc-400">Booste la rétention jusqu&apos;à l&apos;action finale</p>
            </div>
            <input
              type="checkbox"
              checked={config.progressBar}
              onChange={(e) =>
                onChange({ ...config, progressBar: e.target.checked })
              }
              className="h-4 w-4 accent-cyan-400"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Mastering Son Stade</p>
              <p className="text-[10px] text-zinc-400">Clarté commentateurs + impact public</p>
            </div>
            <input
              type="checkbox"
              checked={config.enhanceAudio}
              onChange={(e) =>
                onChange({ ...config, enhanceAudio: e.target.checked })
              }
              className="h-4 w-4 accent-amber-400"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div>
              <p className="text-xs font-bold text-white">Whisper Local 0 €</p>
              <p className="text-[10px] text-zinc-400">Transcrit même si YouTube n&apos;a pas de ST</p>
            </div>
            <input
              type="checkbox"
              checked={config.useWhisper}
              onChange={(e) =>
                onChange({ ...config, useWhisper: e.target.checked })
              }
              className="h-4 w-4 accent-cyan-400"
            />
          </label>

          <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-emerald-400/25 bg-emerald-500/[0.06] px-3.5 py-2.5">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-4 w-4 shrink-0 text-emerald-400" />
              <div>
                <p className="text-xs font-bold text-emerald-200">
                  Auto-Planning (1/jour)
                </p>
                <p className="text-[10px] text-zinc-400">
                  File d&apos;attente auto {badgePrefix} 1 → {config.partCount}
                </p>
              </div>
            </div>
            <input
              type="checkbox"
              checked={config.autoSchedule}
              onChange={(e) =>
                onChange({ ...config, autoSchedule: e.target.checked })
              }
              className="h-4 w-4 accent-emerald-400"
            />
          </label>
        </div>
      </section>
    </>
  );
}
