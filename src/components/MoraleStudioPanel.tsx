import { useEffect, useRef, useState } from "react";
import {
  AtSign,
  Brain,
  ClipboardPaste,
  Clock,
  Lightbulb,
  Loader2,
  Mic,
  Music2,
  RefreshCw,
  Sparkles,
  Youtube,
} from "lucide-react";
import { extractYoutubeId, MUSIC_TRACKS } from "@/data/demoData";
import { fetchMoraleIdeas } from "@/lib/api";
import {
  MoraleGenerationConfig,
  MoraleIdea,
  MoraleVisualStyle,
  VoiceKey,
} from "@/types/clip";

interface MoraleStudioPanelProps {
  config: MoraleGenerationConfig;
  onChange: (next: MoraleGenerationConfig) => void;
}

const CATEGORIES = [
  { id: "all", label: "Tout 🔥" },
  { id: "psycho", label: "Psychologie" },
  { id: "mindset", label: "Mindset" },
  { id: "relations", label: "Relations" },
  { id: "discipline", label: "Discipline" },
  { id: "philo", label: "Philosophie" },
];

const MORALE_VISUAL_STYLES: Array<{
  id: MoraleVisualStyle;
  name: string;
  tag: string;
  desc: string;
  swatch: string;
}> = [
  {
    id: "morale_cachee",
    name: "Morale Cachée Studio",
    tag: "Viral 🔥",
    desc: "Scène 2D tactile plein cadre + bandeau bas fumé blanc & rouge corail (@moralecachee)",
    swatch: "from-slate-800 via-amber-950 to-rose-600",
  },
  {
    id: "paper_mono",
    name: "Papier Mono Ink",
    tag: "Mindset ✍️",
    desc: "Papier crème texturé + dessin encre noire & 1 couleur d'accent (@moneyinmono)",
    swatch: "from-stone-100 via-amber-50 to-amber-500",
  },
  {
    id: "neon_grid",
    name: "Néons Cyber Grid",
    tag: "Choc ⚡",
    desc: "Grille 3D synthwave magenta + silhouettes néon + titres lumineux haut (@jay.story15)",
    swatch: "from-purple-950 via-fuchsia-700 to-pink-500",
  },
];

const VOICES: Array<{ id: VoiceKey; name: string; desc: string }> = [
  { id: "henri", name: "Henri (Grave)", desc: "Voix calme MoraleCachée" },
  { id: "remy", name: "Rémy (Moderne)", desc: "Narration fluide" },
  { id: "denise", name: "Denise (Douce)", desc: "Psychologie & bien-être" },
  { id: "vivienne", name: "Vivienne", desc: "Expressive & posée" },
];

export function MoraleStudioPanel({ config, onChange }: MoraleStudioPanelProps) {
  const [category, setCategory] = useState("all");
  const [ideas, setIdeas] = useState<MoraleIdea[]>([]);
  const [loadingIdeas, setLoadingIdeas] = useState(false);
  const reqSeqRef = useRef(0);

  const ytId = extractYoutubeId(config.youtubeUrl);

  const snapMoraleDuration = (sec?: number): number => {
    const choices = [35, 50, 65, 80];
    const target = sec || 50;
    return choices.reduce((best, cur) =>
      Math.abs(cur - target) < Math.abs(best - target) ? cur : best
    );
  };

  const loadIdeas = async (cat: string) => {
    const seq = ++reqSeqRef.current;
    setLoadingIdeas(true);
    const list = await fetchMoraleIdeas(cat);
    if (seq !== reqSeqRef.current) return;
    setIdeas(list);
    setLoadingIdeas(false);
  };

  useEffect(() => {
    loadIdeas(category);
    return () => {
      reqSeqRef.current += 1;
    };
  }, [category]);

  return (
    <div className="space-y-5">
      {/* 1. Source de la Parabole / Morale */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-amber-400/15 text-amber-300 ring-1 ring-amber-400/30">
              <Brain className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                1. Parabole / Leçon style « Morale Cachée »
              </h3>
              <p className="text-[11px] text-zinc-400">
                Animation 2D 30fps + illustrations vectorielles IA sur mesure synchronisées à chaque phrase
              </p>
            </div>
          </div>
          <span className="hidden rounded-full bg-amber-400/15 px-2.5 py-0.5 text-[10px] font-bold text-amber-300 sm:inline-flex">
            2D Vector 30fps
          </span>
        </div>

        {/* 3 Source Mode Tabs */}
        <div className="mb-4 grid grid-cols-3 gap-1.5 rounded-2xl border border-white/10 bg-black/45 p-1">
          {[
            { id: "suggested" as const, label: "Idées Morale IA", icon: Lightbulb },
            { id: "custom" as const, label: "Mon sujet", icon: Sparkles },
            { id: "url" as const, label: "Lien YouTube", icon: Youtube },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = config.sourceMode === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onChange({ ...config, sourceMode: tab.id })}
                className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-bold transition ${
                  active
                    ? "bg-amber-400 text-black shadow"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {tab.label}
              </button>
            );
          })}
        </div>

        {config.sourceMode === "suggested" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {CATEGORIES.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setCategory(c.id)}
                    className={`rounded-full border px-3 py-1 text-[11px] font-semibold transition ${
                      category === c.id
                        ? "border-amber-400 bg-amber-400/15 text-amber-200 shadow-[0_0_12px_rgba(251,191,36,0.2)]"
                        : "border-white/10 bg-white/[0.03] text-zinc-400 hover:border-white/25 hover:text-zinc-200"
                    }`}
                  >
                    {c.label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => loadIdeas(category)}
                className="flex shrink-0 items-center gap-1 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-1.5 text-[11px] font-bold text-amber-300 transition hover:bg-amber-400/20"
              >
                <RefreshCw className={`h-3 w-3 ${loadingIdeas ? "animate-spin" : ""}`} />
                Nouvelles idées IA
              </button>
            </div>

            {loadingIdeas ? (
              <div className="flex items-center justify-center py-8 text-xs text-zinc-400">
                <Loader2 className="mr-2 h-4 w-4 animate-spin text-amber-300" />
                Recherche de paraboles virales...
              </div>
            ) : ideas.length === 0 ? (
              <div className="rounded-2xl border border-white/10 bg-black/40 p-4 text-center text-xs text-zinc-400">
                Aucune parabole chargée (serveur hors ligne ou indisponible). Écris directement ton thème dans{" "}
                <strong className="text-white">Mon sujet</strong> ou colle un{" "}
                <strong className="text-white">Lien YouTube</strong>.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {ideas.map((idea) => {
                  const selected = config.topic === idea.title;
                  return (
                    <button
                      key={idea.id}
                      type="button"
                      onClick={() =>
                        onChange({
                          ...config,
                          topic: idea.title,
                          targetDuration: snapMoraleDuration(idea.durationRec),
                        })
                      }
                      className={`flex flex-col justify-between rounded-2xl border p-3 text-left transition ${
                        selected
                          ? "border-amber-400 bg-amber-400/10 shadow-[0_0_20px_-6px_rgba(250,204,21,0.4)]"
                          : "border-white/10 bg-black/40 hover:border-white/25"
                      }`}
                    >
                      <div>
                        <div className="flex items-center justify-between gap-1.5">
                          <span className="inline-block rounded-md bg-amber-400/20 px-1.5 py-0.5 text-[9px] font-black text-amber-300">
                            {idea.hook}
                          </span>
                          <span className="shrink-0 rounded-full bg-white/[0.07] px-2 py-0.5 text-[9px] font-bold tabular-nums text-zinc-300">
                            ~{idea.durationRec || 50}s
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs font-bold leading-snug text-white">
                          {idea.title}
                        </p>
                      </div>
                      <p className="mt-2 line-clamp-2 text-[10px] text-zinc-400">
                        {idea.why}
                      </p>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {config.sourceMode === "custom" && (
          <textarea
            rows={3}
            value={config.topic}
            onChange={(e) => onChange({ ...config, topic: e.target.value })}
            placeholder="Ex : Pourquoi la grenouille ne saute pas hors de l'eau chaude, ou L'histoire du bambou chinois qui met 5 ans à pousser..."
            className="w-full rounded-2xl border border-white/10 bg-black/50 p-3.5 text-sm text-white placeholder:text-zinc-500 focus:border-amber-400 focus:outline-none"
          />
        )}

        {config.sourceMode === "url" && (
          <div className="space-y-2">
            <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/45 p-1.5">
              <input
                type="url"
                value={config.youtubeUrl}
                onChange={(e) => onChange({ ...config, youtubeUrl: e.target.value })}
                placeholder="Colle un lien YouTube à transformer en animation 2D Morale..."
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
                className="flex shrink-0 items-center gap-1 rounded-xl bg-white/10 px-3 py-2 text-xs font-bold text-white"
              >
                <ClipboardPaste className="h-3.5 w-3.5 text-amber-300" />
                Coller
              </button>
            </div>
            {ytId && (
              <p className="text-xs text-emerald-400">
                ✓ Vidéo détectée ({ytId}) — l&apos;IA va en extraire la morale en
                animation 2D !
              </p>
            )}
          </div>
        )}
      </section>

      {/* 2. Univers Visuel 2D + Voix Off + Durée + Fond sonore + @clip.rd54 */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-white">
            <Mic className="h-4 w-4 text-amber-300" />
            2. Univers Visuel 2D, Voix Off &amp; Ambiance
          </h3>
          <span className="rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-bold text-emerald-300">
            DNA Pack 06 ✓
          </span>
        </div>

        {/* 3 Viral Pack-06 Morale Visual Universes */}
        <div>
          <p className="mb-2 text-[11px] font-bold uppercase tracking-wider text-zinc-400">
            Direction Artistique 2D (entraînée sur 7 comptes viraux)
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {MORALE_VISUAL_STYLES.map((vs) => {
              const active = (config.visualStyle || "morale_cachee") === vs.id;
              return (
                <button
                  key={vs.id}
                  type="button"
                  onClick={() => onChange({ ...config, visualStyle: vs.id })}
                  className={`rounded-2xl border p-3 text-left transition active:scale-[0.99] ${
                    active
                      ? "border-amber-400 bg-amber-400/15 shadow-[0_0_20px_-6px_rgba(250,204,21,0.4)]"
                      : "border-white/10 bg-black/35 hover:border-white/25"
                  }`}
                >
                  <div className="mb-2 flex items-center justify-between gap-1.5">
                    <span className={`h-3 w-10 rounded-full bg-gradient-to-r ${vs.swatch} ring-1 ring-white/20`} />
                    <span
                      className={`rounded-full px-2 py-0.5 text-[9px] font-black ${
                        active ? "bg-amber-400 text-black" : "bg-white/10 text-zinc-300"
                      }`}
                    >
                      {vs.tag}
                    </span>
                  </div>
                  <p className="text-xs font-black text-white">{vs.name}</p>
                  <p className="mt-1 text-[10px] leading-snug text-zinc-400">{vs.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {VOICES.map((v) => (
            <button
              key={v.id}
              type="button"
              onClick={() => onChange({ ...config, voiceKey: v.id })}
              className={`rounded-2xl border p-2.5 text-left transition ${
                config.voiceKey === v.id
                  ? "border-amber-400 bg-amber-400/15"
                  : "border-white/10 bg-black/35"
              }`}
            >
              <p className="text-xs font-bold text-white">{v.name}</p>
              <p className="mt-0.5 text-[10px] text-zinc-400">{v.desc}</p>
            </button>
          ))}
        </div>

        <div>
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-400">
            <Clock className="h-3.5 w-3.5 text-amber-300" /> Durée cible
          </p>
          <div className="grid grid-cols-4 gap-2">
            {[
              { sec: 35, tag: "Court" },
              { sec: 50, tag: "Idéal Reels" },
              { sec: 65, tag: "Monétisable" },
              { sec: 80, tag: "Format 75s" },
            ].map((d) => (
              <button
                key={d.sec}
                type="button"
                onClick={() => onChange({ ...config, targetDuration: d.sec })}
                className={`rounded-2xl border p-2 text-center transition ${
                  config.targetDuration === d.sec
                    ? "border-amber-400 bg-amber-400/15 text-white"
                    : "border-white/10 bg-black/35 text-zinc-400"
                }`}
              >
                <div className="text-sm font-black">{d.sec}s</div>
                <div className="text-[10px] opacity-80">{d.tag}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 flex items-center gap-1 text-xs font-bold text-zinc-300">
              <Music2 className="h-3.5 w-3.5 text-amber-300" /> Musique douce en
              fond
            </label>
            <select
              value={config.musicPreset}
              onChange={(e) =>
                onChange({
                  ...config,
                  musicPreset: e.target.value as MoraleGenerationConfig["musicPreset"],
                })
              }
              className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs text-white"
            >
              {MUSIC_TRACKS.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} — {m.vibe}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 flex items-center gap-1 text-xs font-bold text-zinc-300">
              <AtSign className="h-3.5 w-3.5 text-pulse-cyan" /> Watermark
              bas-milieu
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
