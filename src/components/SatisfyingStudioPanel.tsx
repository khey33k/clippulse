import { useEffect, useRef, useState } from "react";
import {
  AtSign,
  CheckCircle2,
  ClipboardPaste,
  Clock,
  HelpCircle,
  Loader2,
  Music2,
  Palette,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
  Youtube,
  Zap,
} from "lucide-react";
import { extractYoutubeId } from "@/data/demoData";
import {
  deleteCoreAudioFile,
  fetchCoreAudioStatus,
  uploadCoreAudioFile,
} from "@/lib/api";
import {
  CoreAudioStatus,
  CoreMusicStyle,
  SatisfyingConfig,
  SatisfyingPalette,
  SatisfyingSpiralStyle,
} from "@/types/clip";

interface SatisfyingStudioPanelProps {
  config: SatisfyingConfig;
  onChange: (next: SatisfyingConfig) => void;
}

const SAT_TEMPLATES: Array<{
  id: string;
  label: string;
  badge: string;
  patch: Partial<SatisfyingConfig>;
}> = [
  {
    id: "stem_unlocker",
    label: "🎛️ 5 Anneaux Stem Unlocker",
    badge: "Voix→Mélodie→Basse→Drop (@takprofi)",
    patch: {
      ringCount: 500,
      targetDuration: 28,
      palette: "obsidian_violet",
      spiralStyle: "stem_unlocker",
      revealSymbol: "5/5",
      revealText: "SON COMPLET",
      hookText: "",
      musicStyle: "youtube_sound",
      bounceSfx: false,
    },
  },
  {
    id: "rainbow_evolve",
    label: "🌈 Balle Arc-en-Ciel Grossissante",
    badge: "Traînée néon 7 couleurs (@music.bouncing)",
    patch: {
      ringCount: 800,
      targetDuration: 25,
      palette: "rainbow_prism",
      spiralStyle: "rainbow_evolve",
      revealSymbol: "?",
      revealText: "Tu as reconnu le son ?",
      hookText: "À chaque rebond, la balle grossit !...",
      musicStyle: "youtube_sound",
      bounceSfx: false,
    },
  },
  {
    id: "devine_son",
    label: "🎵 Devine le Son (?)",
    badge: "Prisme + Streak + Equalizer (@m0tionmusic)",
    patch: {
      ringCount: 1500,
      targetDuration: 30,
      palette: "lecomparo",
      spiralStyle: "zigzag_vortex",
      revealSymbol: "?",
      revealText: "",
      hookText: "",
      musicStyle: "youtube_sound",
      bounceSfx: false,
    },
  },
  {
    id: "cyber_pnl",
    label: "🌀 Spirale Cyber / PNL",
    badge: "Cyan & Violet • 1200 anneaux",
    patch: {
      ringCount: 1200,
      targetDuration: 25,
      palette: "cyber_pnl",
      spiralStyle: "double_helix",
      revealSymbol: "?",
      revealText: "DEVINE LE SON ?",
      hookText: "",
      musicStyle: "slowed_reverb",
      bounceSfx: false,
    },
  },
  {
    id: "gold_countdown",
    label: "🔥 Compte à Rebours Choc",
    badge: "Or & Feu • 800 anneaux",
    patch: {
      ringCount: 800,
      targetDuration: 20,
      palette: "gold_ember",
      spiralStyle: "zigzag_vortex",
      revealSymbol: "0",
      revealText: "ATTENDS LA FIN",
      hookText: "RESTE JUSQU'AU 0",
      musicStyle: "phonk_drive",
      bounceSfx: false,
    },
  },
  {
    id: "twin_duel",
    label: "⚡ Duel 2 Balles (Or vs Cyan)",
    badge: "Course double balle • 1200 anneaux",
    patch: {
      ringCount: 1200,
      targetDuration: 25,
      palette: "ice_crimson",
      spiralStyle: "twin_balls",
      revealSymbol: "?",
      revealText: "TEAM OR OU CYAN ?",
      hookText: "LAQUELLE SORT EN 1ER ?",
      musicStyle: "youtube_sound",
      bounceSfx: false,
    },
  },
  {
    id: "neon_hex",
    label: "⬡ Hexagones Néon",
    badge: "Polygones rotatifs • 900 anneaux",
    patch: {
      ringCount: 900,
      targetDuration: 25,
      palette: "obsidian_violet",
      spiralStyle: "neon_hexagon",
      revealSymbol: "?",
      revealText: "DEVINE LE SON ?",
      hookText: "",
      musicStyle: "youtube_sound",
      bounceSfx: false,
    },
  },
  {
    id: "grow_escape",
    label: "🔮 Balle Grossissante",
    badge: "Grossit à chaque rebond • 800 anneaux",
    patch: {
      ringCount: 800,
      targetDuration: 25,
      palette: "gold_ember",
      spiralStyle: "gravity_grow",
      revealSymbol: "!",
      revealText: "ELLE VA EXPLOSER",
      hookText: "ELLE GROSSIT À CHAQUE REBOND",
      musicStyle: "phonk_drive",
      bounceSfx: false,
    },
  },
  {
    id: "asmr_zen",
    label: "✨ ASMR Zen & Clics",
    badge: "Émeraude • Notes cristallines",
    patch: {
      ringCount: 1000,
      targetDuration: 30,
      palette: "neon_emerald",
      spiralStyle: "pulse_rings",
      revealSymbol: "★",
      revealText: "SATISFAISANT 100%",
      hookText: "",
      musicStyle: "slowed_reverb",
      bounceSfx: true,
    },
  },
];

const PALETTES: Array<{
  id: SatisfyingPalette;
  label: string;
  swatches: string[];
}> = [
  {
    id: "lecomparo",
    label: "Or • Cyan • Rose (Original)",
    swatches: ["#ECA22E", "#2ECEE0", "#D64092", "#D2DAE4"],
  },
  {
    id: "cyber_pnl",
    label: "Cyber PNL",
    swatches: ["#25F4EE", "#A855F7", "#FE2C55", "#E0ECFF"],
  },
  {
    id: "obsidian_violet",
    label: "Obsidienne Violet",
    swatches: ["#C084FC", "#F472B6", "#38BDF8", "#F8FAFC"],
  },
  {
    id: "ice_crimson",
    label: "Glace & Crimson",
    swatches: ["#FE2C55", "#25F4EE", "#FFFFFF", "#FF8243"],
  },
  {
    id: "gold_ember",
    label: "Or & Feu",
    swatches: ["#FFC436", "#FF662A", "#EB2D4E", "#FFF2CD"],
  },
  {
    id: "neon_emerald",
    label: "Émeraude Néon",
    swatches: ["#24EB98", "#26D6F2", "#F6C438", "#D8FFEE"],
  },
  {
    id: "rainbow_prism",
    label: "Prisme Néon",
    swatches: ["#FF4876", "#FFA82A", "#4AEB86", "#2AD4F8"],
  },
];

const SPIRAL_STYLES: Array<{
  id: SatisfyingSpiralStyle;
  label: string;
  desc: string;
  badge?: string;
}> = [
  {
    id: "stem_unlocker",
    label: "5 Anneaux Stem",
    desc: "VOIX → MÉLODIE → BASSE → BATTERIE → DROP (@takprofi)",
    badge: "Viral 🔥",
  },
  {
    id: "rainbow_evolve",
    label: "Arc-en-Ciel Évolutif",
    desc: "Traînée arc-en-ciel permanente qui grossit à chaque rebond",
    badge: "Viral 🔥",
  },
  {
    id: "zigzag_vortex",
    label: "Anneaux Zigzag",
    desc: "Ondes néon + Prisme + Streak + Equalizer final",
    badge: "Original",
  },
  {
    id: "pulse_rings",
    label: "Arcs Néon Pro",
    desc: "Tubes néon 3 couches + embouts brillants",
    badge: "HD",
  },
  {
    id: "double_helix",
    label: "Double Hélice",
    desc: "Arcs en rotation alternée croisée",
  },
  {
    id: "neon_hexagon",
    label: "Hexagones Néon",
    desc: "Polygones 6 côtés rotatifs ultra-nets",
    badge: "Nouveau",
  },
  {
    id: "twin_balls",
    label: "Duel 2 Balles",
    desc: "2 comètes (Or vs Cyan) en course",
    badge: "Viral",
  },
  {
    id: "gravity_grow",
    label: "Balle Grossissante",
    desc: "La balle grandit à chaque rebond !",
    badge: "Nouveau",
  },
];

function VariantGlyph({ id, active }: { id: SatisfyingSpiralStyle; active: boolean }) {
  const stroke1 = active ? "#25F4EE" : "#9CA3AF";
  const stroke2 = active ? "#FE2C55" : "#6B7280";
  const gold = active ? "#FBBF24" : "#D1D5DB";

  if (id === "stem_unlocker") {
    return (
      <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
        <circle cx="20" cy="20" r="16" fill="none" stroke="#9CA3AF" strokeWidth="1.2" strokeDasharray="82 18" />
        <circle cx="20" cy="20" r="11.5" fill="none" stroke="#D1D5DB" strokeWidth="1.5" strokeDasharray="58 14" />
        <circle cx="20" cy="20" r="7" fill="none" stroke="#FFFFFF" strokeWidth="2.2" strokeDasharray="34 10" />
        <circle cx="21" cy="18" r="2.2" fill="#FFFFFF" />
      </svg>
    );
  }
  if (id === "rainbow_evolve") {
    return (
      <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
        <circle cx="20" cy="20" r="16" fill="none" stroke="#EF4444" strokeWidth="2" />
        <path d="M12,24 Q20,10 28,22" fill="none" stroke="#22C55E" strokeWidth="4.5" strokeLinecap="round" />
        <path d="M16,26 Q22,16 27,24" fill="none" stroke="#38BDF8" strokeWidth="3.5" strokeLinecap="round" />
        <circle cx="26" cy="22" r="4.2" fill="#EF4444" stroke="#FFFFFF" strokeWidth="1.2" />
      </svg>
    );
  }
  if (id === "neon_hexagon") {
    return (
      <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
        <polygon points="20,4 34,12 34,28 20,36 6,28 6,12" fill="none" stroke={stroke1} strokeWidth="2" strokeDasharray="72 16" strokeLinecap="round" />
        <polygon points="20,10 29,15 29,25 20,30 11,25 11,15" fill="none" stroke={stroke2} strokeWidth="2" strokeDasharray="46 12" strokeLinecap="round" />
        <circle cx="22" cy="18" r="2.8" fill={gold} />
      </svg>
    );
  }
  if (id === "twin_balls") {
    return (
      <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
        <circle cx="20" cy="20" r="15" fill="none" stroke={stroke1} strokeWidth="2" strokeDasharray="68 26" strokeLinecap="round" />
        <circle cx="20" cy="20" r="10" fill="none" stroke={stroke2} strokeWidth="2" strokeDasharray="46 18" strokeLinecap="round" />
        <circle cx="15" cy="17" r="2.8" fill={gold} />
        <circle cx="25" cy="23" r="2.8" fill="#25F4EE" />
      </svg>
    );
  }
  if (id === "gravity_grow") {
    return (
      <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
        <circle cx="20" cy="20" r="15" fill="none" stroke={stroke2} strokeWidth="2.2" strokeDasharray="70 24" strokeLinecap="round" />
        <circle cx="20" cy="20" r="10" fill="none" stroke={stroke1} strokeWidth="2" strokeDasharray="44 18" strokeLinecap="round" />
        <circle cx="20" cy="20" r="5.2" fill={gold} opacity="0.9" />
      </svg>
    );
  }
  if (id === "double_helix") {
    return (
      <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
        <circle cx="20" cy="20" r="15" fill="none" stroke={stroke1} strokeWidth="2" strokeDasharray="34 13" strokeLinecap="round" />
        <circle cx="20" cy="20" r="10.5" fill="none" stroke={stroke2} strokeWidth="2" strokeDasharray="24 10" strokeDashoffset="8" strokeLinecap="round" />
        <circle cx="24" cy="17" r="2.5" fill={gold} />
      </svg>
    );
  }
  if (id === "pulse_rings") {
    return (
      <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
        <circle cx="20" cy="20" r="15" fill="none" stroke={stroke1} strokeWidth="2.6" strokeDasharray="72 22" strokeLinecap="round" />
        <circle cx="20" cy="20" r="9.5" fill="none" stroke={stroke2} strokeWidth="2.4" strokeDasharray="44 16" strokeLinecap="round" />
        <circle cx="22" cy="22" r="2.6" fill={gold} />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 40 40" className="h-9 w-9 shrink-0">
      <circle cx="20" cy="20" r="15" fill="none" stroke={stroke1} strokeWidth="1.8" strokeDasharray="4 2" />
      <circle cx="20" cy="20" r="11" fill="none" stroke={stroke2} strokeWidth="1.8" strokeDasharray="4 2" />
      <circle cx="20" cy="20" r="7" fill="none" stroke={gold} strokeWidth="1.6" strokeDasharray="18 8" />
      <circle cx="21" cy="18" r="2.3" fill="#FFFFFF" />
    </svg>
  );
}

const MUSIC_CHOICES: Array<{
  id: CoreMusicStyle;
  label: string;
  sub: string;
}> = [
  { id: "youtube_sound", label: "Lien YouTube (Son)", sub: "PNL, Maes, Ninho, Phonk..." },
  { id: "slowed_reverb", label: "Slowed + Reverb", sub: "78 BPM • Hypnotique" },
  { id: "phonk_drive", label: "Phonk Beat-Drop", sub: "132 BPM • Énergie" },
  { id: "luxury_trap", label: "Cloud Trap / PNL", sub: "122 BPM • Rap Planant" },
  { id: "custom_core", label: "Mon Fichier MP3", sub: "Audio importé" },
  { id: "none", label: "ASMR Pur (Sans musique)", sub: "Uniquement rebonds" },
];

export function SatisfyingStudioPanel({
  config,
  onChange,
}: SatisfyingStudioPanelProps) {
  const [coreAudio, setCoreAudio] = useState<CoreAudioStatus | null>(null);
  const [uploadingAudio, setUploadingAudio] = useState(false);
  const [audioMsg, setAudioMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    fetchCoreAudioStatus().then((st) => {
      if (st) setCoreAudio(st);
    });
  }, []);

  const handleUploadAudio = async (file: File | undefined) => {
    if (!file) return;
    setUploadingAudio(true);
    setAudioMsg(null);
    try {
      const st = await uploadCoreAudioFile(file);
      setCoreAudio(st);
      onChange({ ...config, musicStyle: "custom_core" });
      setAudioMsg(`✓ Son importé (${st.sizeMb} Mo) — prêt pour la spirale !`);
    } catch (err) {
      setAudioMsg(
        `Erreur : ${err instanceof Error ? err.message : "Échec de l'import"}`
      );
    } finally {
      setUploadingAudio(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleDeleteAudio = async () => {
    setAudioMsg(null);
    try {
      const st = await deleteCoreAudioFile();
      setCoreAudio(st);
      if (config.musicStyle === "custom_core") {
        onChange({ ...config, musicStyle: "slowed_reverb" });
      }
      setAudioMsg("Son perso supprimé.");
    } catch (err) {
      setAudioMsg(
        `Erreur : ${err instanceof Error ? err.message : "Échec suppression"}`
      );
    }
  };

  const ytId = extractYoutubeId(config.musicYoutubeUrl);

  return (
    <div className="space-y-5">
      {/* 1-Click Viral Templates (clean responsive grid, zero clipping) */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {SAT_TEMPLATES.map((tpl) => (
          <button
            key={tpl.id}
            type="button"
            onClick={() => onChange({ ...config, ...tpl.patch })}
            className="flex items-start gap-2 rounded-2xl border border-white/10 bg-white/[0.04] px-3 py-2.5 text-left transition hover:border-pulse-cyan/40 hover:bg-white/[0.08] active:scale-[0.98]"
          >
            <Zap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
            <div className="min-w-0">
              <p className="text-xs font-bold leading-snug text-white">
                {tpl.label}
              </p>
              <p className="mt-0.5 text-[10px] leading-tight text-zinc-400">
                {tpl.badge}
              </p>
            </div>
          </button>
        ))}
      </div>

      {/* 1. Musique & Son (Devine le son / YouTube / MP3) */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3 flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-pulse-pink/20 text-xs font-black text-pulse-pink">
            1
          </span>
          <div>
            <h3 className="text-sm font-bold text-white">
              Son / Musique (Saturée sur les anneaux → Nette dans les trous !)
            </h3>
            <p className="text-[11px] text-zinc-400">
              Quand la balle rebondit sur un anneau la musique est étouffée/saturée ; dès qu&apos;elle passe dans un trou (et à 0), le son devient 100 % net !
            </p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {MUSIC_CHOICES.map((m) => {
            const active = config.musicStyle === m.id;
            const disabledCustom =
              m.id === "custom_core" && !coreAudio?.hasCustomAudio;
            return (
              <button
                key={m.id}
                type="button"
                disabled={disabledCustom}
                onClick={() =>
                  onChange({
                    ...config,
                    musicStyle: m.id,
                    bounceSfx: m.id === "none" ? true : config.bounceSfx,
                  })
                }
                className={`rounded-2xl border p-3 text-left transition disabled:cursor-not-allowed disabled:opacity-45 ${
                  active
                    ? "border-pulse-pink/70 bg-pulse-pink/10 shadow"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <div className="flex items-center gap-1.5">
                  <Music2
                    className={`h-3.5 w-3.5 ${
                      active ? "text-pulse-pink" : "text-zinc-400"
                    }`}
                  />
                  <span className="truncate text-xs font-bold text-white">
                    {m.label}
                  </span>
                </div>
                <p className="mt-0.5 text-[10px] text-zinc-400">{m.sub}</p>
              </button>
            );
          })}
        </div>

        {/* YouTube Song Input */}
        {config.musicStyle === "youtube_sound" && (
          <div className="mt-3 space-y-2.5 rounded-2xl border border-pulse-pink/35 bg-pulse-pink/[0.05] p-3">
            <label className="flex items-center gap-1.5 text-xs font-bold text-white">
              <Youtube className="h-4 w-4 text-red-500" />
              Lien YouTube du morceau (ex : PNL - J&apos;comprends pas)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="url"
                value={config.musicYoutubeUrl}
                onChange={(e) =>
                  onChange({ ...config, musicYoutubeUrl: e.target.value })
                }
                placeholder="https://youtube.com/watch?v=..."
                className="w-full rounded-xl border border-white/15 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-pink focus:outline-none"
              />
              <button
                type="button"
                onClick={async () => {
                  try {
                    const txt = await navigator.clipboard.readText();
                    if (txt) onChange({ ...config, musicYoutubeUrl: txt.trim() });
                  } catch {
                    // ignore clipboard permission
                  }
                }}
                className="flex shrink-0 items-center gap-1 rounded-xl bg-white/10 px-3 py-2 text-[11px] font-bold text-white hover:bg-white/15"
              >
                <ClipboardPaste className="h-3 w-3" />
                Coller
              </button>
            </div>

            {ytId ? (
              <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                <span className="flex items-center gap-1 text-[11px] font-semibold text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Son prêt ({ytId}) — titre détecté automatiquement pour la révélation finale !
                </span>
                <div className="flex items-center gap-1.5 text-[11px]">
                  <span className="text-zinc-400">Départ audio :</span>
                  <button
                    type="button"
                    onClick={() => onChange({ ...config, audioStartSec: -1 })}
                    className={`rounded-lg px-2 py-0.5 font-bold ${
                      config.audioStartSec < 0
                        ? "bg-pulse-cyan text-black"
                        : "bg-white/10 text-zinc-300"
                    }`}
                  >
                    Auto Refrain
                  </button>
                  <input
                    type="number"
                    min={0}
                    max={240}
                    step={5}
                    placeholder="0s"
                    value={config.audioStartSec < 0 ? "" : config.audioStartSec}
                    onChange={(e) => {
                      const val = e.target.value === "" ? -1 : Math.max(0, Number(e.target.value));
                      onChange({ ...config, audioStartSec: val });
                    }}
                    className="w-16 rounded-lg border border-white/15 bg-black/60 px-2 py-0.5 text-center font-bold text-white focus:border-pulse-cyan focus:outline-none"
                  />
                  <span className="text-zinc-400">sec</span>
                </div>
              </div>
            ) : config.musicYoutubeUrl.trim() ? (
              <p className="text-[11px] font-semibold text-red-400">
                Colle un lien YouTube valide pour le son.
              </p>
            ) : null}
          </div>
        )}

        {/* Audio Gate Effect (Saturated on rings -> Crystal Clear in holes!) + Bounce SFX + MP3 Uploader */}
        <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          <button
            type="button"
            onClick={() =>
              onChange({ ...config, audioGateEffect: !config.audioGateEffect })
            }
            className={`flex items-center justify-between rounded-2xl border p-3 text-left transition ${
              config.audioGateEffect
                ? "border-pulse-pink/55 bg-pulse-pink/10"
                : "border-white/10 bg-white/[0.03]"
            }`}
          >
            <div>
              <p className="flex items-center gap-1 text-xs font-bold text-white">
                <Sparkles className="h-3.5 w-3.5 text-pulse-pink" />
                Trou = Son Net
              </p>
              <p className="text-[10px] text-zinc-400">
                Saturé sur mur → net au trou
              </p>
            </div>
            <span
              className={`h-5 w-9 shrink-0 rounded-full p-0.5 transition ${
                config.audioGateEffect ? "bg-pulse-pink" : "bg-zinc-700"
              }`}
            >
              <span
                className={`block h-4 w-4 rounded-full bg-white transition ${
                  config.audioGateEffect ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </span>
          </button>

          <button
            type="button"
            onClick={() => onChange({ ...config, bounceSfx: !config.bounceSfx })}
            className={`flex items-center justify-between rounded-2xl border p-3 text-left transition ${
              config.bounceSfx
                ? "border-pulse-cyan/50 bg-pulse-cyan/10"
                : "border-white/10 bg-white/[0.03]"
            }`}
          >
            <div>
              <p className="flex items-center gap-1 text-xs font-bold text-white">
                <Volume2 className="h-3.5 w-3.5 text-pulse-cyan" />
                Clics ASMR
              </p>
              <p className="text-[10px] text-zinc-400">
                Notes douces aux rebonds
              </p>
            </div>
            <span
              className={`h-5 w-9 shrink-0 rounded-full p-0.5 transition ${
                config.bounceSfx ? "bg-pulse-cyan" : "bg-zinc-700"
              }`}
            >
              <span
                className={`block h-4 w-4 rounded-full bg-white transition ${
                  config.bounceSfx ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </span>
          </button>

          <div className="flex items-center justify-between gap-2 rounded-2xl border border-pulse-cyan/25 bg-pulse-cyan/[0.04] p-3">
            <div className="min-w-0">
              <p className="truncate text-xs font-bold text-white">
                Importer un MP3
              </p>
              <p className="truncate text-[10px] text-zinc-400">
                {coreAudio?.hasCustomAudio
                  ? `${coreAudio.filename} (${coreAudio.sizeMb} Mo)`
                  : "MP3 / WAV / M4A"}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <input
                ref={fileRef}
                type="file"
                accept=".mp3,.wav,.m4a,audio/*"
                className="hidden"
                onChange={(e) => handleUploadAudio(e.target.files?.[0])}
              />
              <button
                type="button"
                disabled={uploadingAudio}
                onClick={() => fileRef.current?.click()}
                className="flex items-center gap-1 rounded-xl bg-pulse-cyan px-2.5 py-1.5 text-[11px] font-black text-black"
              >
                {uploadingAudio ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Upload className="h-3.5 w-3.5" />
                )}
                MP3
              </button>
              {coreAudio?.hasCustomAudio && (
                <button
                  type="button"
                  onClick={handleDeleteAudio}
                  className="rounded-xl border border-white/10 bg-white/5 p-1.5 text-zinc-400 hover:text-red-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
        </div>
        {audioMsg && (
          <p
            className={`mt-1.5 text-[11px] font-semibold ${
              audioMsg.startsWith("Erreur") ? "text-red-400" : "text-pulse-cyan"
            }`}
          >
            {audioMsg}
          </p>
        )}
      </section>

      {/* 2. Spirale Néon, Nombre d'anneaux, Durée & Palette */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3 flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-pulse-cyan/20 text-xs font-black text-pulse-cyan">
            2
          </span>
          <h3 className="text-sm font-bold text-white">
            Spirale Néon, Anneaux &amp; Durée
          </h3>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="font-bold text-zinc-300">Compteur de départ</span>
              <span className="font-black tabular-nums text-amber-400">
                {config.ringCount} anneaux
              </span>
            </div>
            <div className="grid grid-cols-4 gap-1.5">
              {[300, 800, 1000, 1500].map((cnt) => (
                <button
                  key={cnt}
                  type="button"
                  onClick={() => onChange({ ...config, ringCount: cnt })}
                  className={`rounded-xl py-1.5 text-xs font-extrabold transition ${
                    config.ringCount === cnt
                      ? "bg-amber-400 text-black shadow"
                      : "bg-white/[0.06] text-zinc-400 hover:text-white"
                  }`}
                >
                  {cnt}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="flex items-center gap-1 font-bold text-zinc-300">
                <Clock className="h-3.5 w-3.5 text-pulse-pink" />
                Durée totale
              </span>
              <span className="font-black tabular-nums text-pulse-cyan">
                {config.targetDuration}s
              </span>
            </div>
            <div className="grid grid-cols-4 gap-1.5">
              {[15, 22, 30, 45].map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => onChange({ ...config, targetDuration: d })}
                  className={`rounded-xl py-1.5 text-xs font-extrabold transition ${
                    config.targetDuration === d
                      ? "bg-pulse-pink text-white shadow"
                      : "bg-white/[0.06] text-zinc-400 hover:text-white"
                  }`}
                >
                  {d}s
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Palette Néon */}
        <div className="mt-4">
          <p className="mb-2 flex items-center gap-1.5 text-xs font-bold text-zinc-300">
            <Palette className="h-3.5 w-3.5 text-pulse-cyan" />
            Palette de couleurs Néon
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {PALETTES.map((p) => {
              const active = config.palette === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onChange({ ...config, palette: p.id })}
                  className={`flex items-center justify-between gap-2 rounded-2xl border px-3 py-2.5 text-left transition ${
                    active
                      ? "border-pulse-cyan bg-pulse-cyan/10"
                      : "border-white/10 bg-white/[0.03] hover:border-white/20"
                  }`}
                >
                  <span className="truncate text-[11px] font-bold text-white">
                    {p.label}
                  </span>
                  <div className="flex shrink-0 items-center gap-1">
                    {p.swatches.map((hex) => (
                      <span
                        key={hex}
                        className="h-3 w-3 rounded-full ring-1 ring-white/20"
                        style={{ backgroundColor: hex }}
                      />
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Spiral & Variant Geometry (6 Pro Variants with Visual Glyphs) */}
        <div className="mt-4">
          <p className="mb-2 flex items-center gap-1.5 text-xs font-bold text-zinc-300">
            <Sparkles className="h-3.5 w-3.5 text-pulse-pink" />
            Variante &amp; Géométrie des Arcs (6 styles viraux)
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {SPIRAL_STYLES.map((st) => {
              const active = config.spiralStyle === st.id;
              return (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => onChange({ ...config, spiralStyle: st.id })}
                  className={`group relative flex items-center gap-3 rounded-2xl border p-3 text-left transition active:scale-[0.98] ${
                    active
                      ? "border-pulse-pink/80 bg-gradient-to-br from-pulse-pink/15 via-pulse-violet/10 to-pulse-cyan/10 shadow-[0_0_20px_rgba(254,44,85,0.16)]"
                      : "border-white/10 bg-white/[0.03] hover:border-white/25 hover:bg-white/[0.06]"
                  }`}
                >
                  <VariantGlyph id={st.id} active={active} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <p className="text-xs font-extrabold text-white">
                        {st.label}
                      </p>
                      {st.badge && (
                        <span
                          className={`shrink-0 rounded-full px-1.5 py-0.5 text-[8px] font-black uppercase ${
                            active
                              ? "bg-pulse-cyan text-black"
                              : "bg-white/10 text-zinc-300"
                          }`}
                        >
                          {st.badge}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-[10px] leading-snug text-zinc-400">
                      {st.desc}
                    </p>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* 3. Révélation Finale à 0 + Signature @clip.rd */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3 flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-amber-500/20 text-xs font-black text-amber-300">
            3
          </span>
          <h3 className="text-sm font-bold text-white">
            Révélation Finale à 0 &amp; Signature @clip.rd
          </h3>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold text-zinc-300">
              <HelpCircle className="h-3.5 w-3.5 text-amber-400" />
              Symbole central à 0 (néon)
            </label>
            <div className="flex items-center gap-1.5">
              {["?", "♪", "★", "0"].map((sym) => (
                <button
                  key={sym}
                  type="button"
                  onClick={() => onChange({ ...config, revealSymbol: sym })}
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border text-sm font-black transition ${
                    config.revealSymbol === sym
                      ? "border-amber-400 bg-amber-400/20 text-amber-300"
                      : "border-white/10 bg-white/[0.04] text-zinc-300 hover:text-white"
                  }`}
                >
                  {sym}
                </button>
              ))}
              <input
                type="text"
                maxLength={10}
                value={config.revealSymbol}
                onChange={(e) =>
                  onChange({ ...config, revealSymbol: e.target.value })
                }
                placeholder="?"
                className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs font-bold text-white focus:border-amber-400 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold text-zinc-300">
              <Sparkles className="h-3.5 w-3.5 text-pulse-cyan" />
              Texte affiché sous le symbole (vide = titre du son)
            </label>
            <input
              type="text"
              value={config.revealText}
              onChange={(e) =>
                onChange({ ...config, revealText: e.target.value })
              }
              placeholder="ex : J'COMPRENDS PAS (vide = auto YouTube)"
              className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-[10px] font-bold text-zinc-400">
              Texte discret en haut (optionnel — vide = 100 % plein écran)
            </label>
            <input
              type="text"
              value={config.hookText}
              onChange={(e) =>
                onChange({ ...config, hookText: e.target.value })
              }
              placeholder="ex : DEVINE LE SON AVANT LE 0"
              className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 flex items-center gap-1 text-[10px] font-bold text-zinc-400">
              <AtSign className="h-3 w-3 text-pulse-cyan" />
              Watermark bas milieu
            </label>
            <input
              type="text"
              value={config.watermarkText}
              onChange={(e) =>
                onChange({ ...config, watermarkText: e.target.value })
              }
              placeholder="@clip.rd"
              className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs font-bold text-white focus:border-pulse-cyan focus:outline-none"
            />
          </div>
        </div>
      </section>
    </div>
  );
}
