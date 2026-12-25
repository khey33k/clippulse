import {
  AtSign,
  ClipboardPaste,
  Clock,
  Disc3,
  Eye,
  Mic,
  Music2,
  Sparkles,
  Volume2,
} from "lucide-react";
import { CAPTION_STYLES, extractYoutubeId, MUSIC_TRACKS } from "@/data/demoData";
import {
  BreakdownAngle,
  MusicBreakdownConfig,
  VoiceKey,
} from "@/types/clip";

interface MusicBreakdownPanelProps {
  config: MusicBreakdownConfig;
  onChange: (next: MusicBreakdownConfig) => void;
}

const ANGLES: Array<{ id: BreakdownAngle; label: string; desc: string }> = [
  {
    id: "all_secrets",
    label: "Tous les secrets",
    desc: "Symboles, détails cachés & théories",
  },
  {
    id: "hidden_symbols",
    label: "Symboles cachés",
    desc: "Couleurs, objets & messages cachés",
  },
  {
    id: "cinema_refs",
    label: "Références Cinéma",
    desc: "Plans cultes, manga & réalisation",
  },
  {
    id: "story_theory",
    label: "Histoire & Lore",
    desc: "Théories de fans & fil rouge artiste",
  },
];

const VOICES: Array<{ id: VoiceKey; name: string; desc: string }> = [
  { id: "henri", name: "Henri (Grave)", desc: "Parfait pour PNL & rap" },
  { id: "remy", name: "Rémy (Dynamique)", desc: "Analyse nerveuse TikTok" },
  { id: "denise", name: "Denise (Claire)", desc: "Culture & pop" },
  { id: "vivienne", name: "Vivienne (Expressive)", desc: "Storytelling clip" },
];

export function MusicBreakdownPanel({
  config,
  onChange,
}: MusicBreakdownPanelProps) {
  const ytId = extractYoutubeId(config.youtubeUrl);

  return (
    <div className="space-y-5">
      {/* 1. Music Video YouTube Link */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-pink/20 text-pulse-pink ring-1 ring-pulse-pink/30">
              <Disc3 className="h-4 w-4 animate-spin-slow" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                1. Lien YouTube du clip musical à décrypter
              </h3>
              <p className="text-[11px] text-zinc-400">
                Ex : PNL (Au DD, Onizuka, Naha), Damso, Orelsan, Travis Scott...
              </p>
            </div>
          </div>
          <span className="hidden items-center gap-1 rounded-full bg-amber-400/15 px-2.5 py-1 text-[10px] font-bold text-amber-300 sm:inline-flex">
            <Eye className="h-3 w-3" /> Style @decode.rap ✨
          </span>
        </div>

        <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/45 p-1.5 focus-within:border-pulse-pink">
          <input
            type="url"
            inputMode="url"
            value={config.youtubeUrl}
            onChange={(e) => onChange({ ...config, youtubeUrl: e.target.value })}
            placeholder="Colle le lien YouTube du clip (ex: PNL - Au DD)..."
            className="w-full bg-transparent px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={async () => {
              try {
                const txt = await navigator.clipboard.readText();
                if (txt) onChange({ ...config, youtubeUrl: txt.trim() });
              } catch {}
            }}
            className="flex shrink-0 items-center gap-1.5 rounded-xl bg-white/10 px-3.5 py-2 text-xs font-bold text-white"
          >
            <ClipboardPaste className="h-3.5 w-3.5 text-pulse-cyan" />
            Coller
          </button>
        </div>

        {ytId && (
          <div className="mt-3 flex items-center gap-3 rounded-2xl border border-pulse-cyan/25 bg-pulse-cyan/[0.06] p-2.5">
            <img
              src={`https://img.youtube.com/vi/${ytId}/hqdefault.jpg`}
              alt="Aperçu clip"
              className="h-14 w-24 rounded-xl object-cover ring-1 ring-white/15"
            />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-bold text-amber-300">
                Clip détecté • Mode Décryptage Documentaire Pro prêt
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-300">
                Alterne vrais plans du clip, <strong>extraits paroles à 100 %</strong>,
                Polaroïds d&apos;archives, portraits N&amp;B chiffrés, typographie cinétique
                et animations 2D sur fond bleu nuit étoilé.
              </p>
            </div>
          </div>
        )}

        <div className="mt-3">
          <input
            type="text"
            value={config.customFocus}
            onChange={(e) => onChange({ ...config, customFocus: e.target.value })}
            placeholder="Précision optionnelle (ex : Explique les références à Scarface et la Tour Eiffel)"
            className="w-full rounded-xl border border-white/10 bg-black/45 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
          />
        </div>
      </section>

      {/* 2. Angle du décryptage + Durée + Voix */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <h3 className="flex items-center gap-2 text-sm font-bold text-white">
          <Sparkles className="h-4 w-4 text-pulse-pink" />
          2. Angle d&apos;explication &amp; Voix Off
        </h3>

        <div className="grid grid-cols-2 gap-2">
          {ANGLES.map((a) => (
            <button
              key={a.id}
              type="button"
              onClick={() => onChange({ ...config, angle: a.id })}
              className={`rounded-2xl border p-3 text-left transition ${
                config.angle === a.id
                  ? "border-pulse-pink bg-pulse-pink/15 shadow-neonPink"
                  : "border-white/10 bg-black/35 hover:border-white/20"
              }`}
            >
              <p className="text-xs font-extrabold text-white">{a.label}</p>
              <p className="mt-0.5 text-[10px] text-zinc-400">{a.desc}</p>
            </button>
          ))}
        </div>

        {/* Voice Selection */}
        <div>
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-400">
            <Mic className="h-3.5 w-3.5 text-pulse-cyan" /> Voix Off Neurale FR
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {VOICES.map((v) => (
              <button
                key={v.id}
                type="button"
                onClick={() => onChange({ ...config, voiceKey: v.id })}
                className={`rounded-2xl border p-2.5 text-left transition ${
                  config.voiceKey === v.id
                    ? "border-pulse-cyan bg-pulse-cyan/15"
                    : "border-white/10 bg-black/35"
                }`}
              >
                <p className="text-xs font-bold text-white">{v.name}</p>
                <p className="mt-0.5 text-[10px] text-zinc-400">{v.desc}</p>
              </button>
            ))}
          </div>
        </div>

        {/* Target Duration */}
        <div>
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-400">
            <Clock className="h-3.5 w-3.5 text-pulse-pink" /> Durée du décryptage
          </p>
          <div className="grid grid-cols-4 gap-2">
            {[
              { sec: 30, tag: "Rapide" },
              { sec: 45, tag: "Idéal FYP" },
              { sec: 65, tag: "Monétisable" },
              { sec: 90, tag: "Analyse complète" },
            ].map((d) => (
              <button
                key={d.sec}
                type="button"
                onClick={() => onChange({ ...config, targetDuration: d.sec })}
                className={`rounded-2xl border p-2 text-center transition ${
                  config.targetDuration === d.sec
                    ? "border-pulse-pink bg-pulse-pink/15 text-white"
                    : "border-white/10 bg-black/35 text-zinc-400"
                }`}
              >
                <div className="text-sm font-black">{d.sec}s</div>
                <div className="text-[10px] opacity-80">{d.tag}</div>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* 3. Mixage Son du Clip + Sous-titres + @clip.rd */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <h3 className="flex items-center gap-2 text-sm font-bold text-white">
          <Volume2 className="h-4 w-4 text-pulse-cyan" />
          3. Fond sonore, Sous-titres &amp; Signature
        </h3>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <button
            type="button"
            onClick={() =>
              onChange({ ...config, audioMode: "original_clip_audio" })
            }
            className={`rounded-2xl border p-3 text-left transition ${
              config.audioMode === "original_clip_audio"
                ? "border-pulse-cyan bg-pulse-cyan/15"
                : "border-white/10 bg-black/35"
            }`}
          >
            <p className="text-xs font-extrabold text-white">
              Son original + Vrais Lyric Breaks 🔥
            </p>
            <p className="mt-0.5 text-[10px] text-zinc-400">
              L&apos;instru en fond doux + vrais passages chantés à 100 % avec paroles dorées
            </p>
          </button>

          <button
            type="button"
            onClick={() => onChange({ ...config, audioMode: "royalty_free_bed" })}
            className={`rounded-2xl border p-3 text-left transition ${
              config.audioMode === "royalty_free_bed"
                ? "border-pulse-pink bg-pulse-pink/15"
                : "border-white/10 bg-black/35"
            }`}
          >
            <p className="text-xs font-extrabold text-white">
              Beat libre de droits (Anti-Copyright)
            </p>
            <p className="mt-0.5 text-[10px] text-zinc-400">
              100% monétisable sans blocage droit d&apos;auteur
            </p>
          </button>
        </div>

        {config.audioMode === "royalty_free_bed" && (
          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-zinc-300">
              <Music2 className="h-3.5 w-3.5 text-pulse-cyan" /> Ambiance musicale
            </label>
            <select
              value={config.musicPreset}
              onChange={(e) =>
                onChange({
                  ...config,
                  musicPreset: e.target.value as MusicBreakdownConfig["musicPreset"],
                })
              }
              className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs text-white"
            >
              {MUSIC_TRACKS.filter((t) => t.id !== "none").map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} — {t.vibe}
                </option>
              ))}
            </select>
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-bold text-zinc-300">
              Style de sous-titres karaoké
            </label>
            <select
              value={config.captionStyle}
              onChange={(e) =>
                onChange({
                  ...config,
                  captionStyle: e.target.value as MusicBreakdownConfig["captionStyle"],
                })
              }
              className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs text-white"
            >
              {CAPTION_STYLES.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 flex items-center gap-1 text-xs font-bold text-zinc-300">
              <AtSign className="h-3.5 w-3.5 text-pulse-cyan" /> Watermark bas-milieu
            </label>
            <input
              type="text"
              value={config.watermarkText}
              onChange={(e) =>
                onChange({ ...config, watermarkText: e.target.value })
              }
              className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs font-semibold text-white"
            />
          </div>
        </div>
      </section>
    </div>
  );
}
