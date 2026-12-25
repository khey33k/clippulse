import { useEffect, useRef, useState } from "react";
import {
  AtSign,
  BookOpen,
  ClipboardPaste,
  Clock,
  Film,
  Lightbulb,
  Loader2,
  Mic,
  Music2,
  Pause,
  Play,
  RefreshCw,
  Sparkles,
  Youtube,
} from "lucide-react";
import { CAPTION_STYLES, extractYoutubeId, MUSIC_TRACKS } from "@/data/demoData";
import { fetchStoryIdeas } from "@/lib/api";
import { playMusicPreview, stopMusicPreview } from "@/lib/audioPreview";
import {
  MusicPreset,
  StoryAnimationStyle,
  StoryGenerationConfig,
  StoryIdea,
  VoiceKey,
} from "@/types/clip";

interface StoryStudioPanelProps {
  config: StoryGenerationConfig;
  onChange: (next: StoryGenerationConfig) => void;
}

const VOICES: Array<{ id: VoiceKey; name: string; desc: string }> = [
  { id: "henri", name: "Henri (Grave)", desc: "Mystères, PNL, cinéma" },
  { id: "remy", name: "Rémy (Dynamique)", desc: "TikTok punchy, business" },
  { id: "denise", name: "Denise (Claire)", desc: "Faits divers, psycho" },
  { id: "vivienne", name: "Vivienne (Expressive)", desc: "Anecdotes & twists" },
];

const ANIMATION_STYLES: Array<{
  id: StoryAnimationStyle;
  name: string;
  tag: string;
  desc: string;
}> = [
  {
    id: "cartoon_2d",
    name: "Cartoon 2D Histoire",
    tag: "Viral 🔥",
    desc: "Personnage 2D récurrent contour noir (@curioclips / @1jour1histoire)",
  },
  {
    id: "pixel_retro",
    name: "Histoire Vraie Pixel",
    tag: "N°01 🔴",
    desc: "Pixel Art tramé rouge/noir + chrono & dossier (@pixels.stories.fr)",
  },
  {
    id: "thriller_pov",
    name: "Thriller POV Sombre",
    tag: "Suspense",
    desc: "Ambiance nuit + flash écran noir choc (@sixieme.sens / @dabydetsvet)",
  },
  {
    id: "ai_cinematic",
    name: "Cinéma IA & Plans HD",
    tag: "35mm",
    desc: "Scènes réalistes FLUX.1 + plans cinéma documentaires",
  },
  {
    id: "animated_character",
    name: "3D Arcane / Spider-Verse",
    tag: "3D",
    desc: "Personnages 3D stylisés uniques scène par scène",
  },
  {
    id: "comic_dark",
    name: "BD / Manga Noir IA",
    tag: "BD",
    desc: "Illustrations graphic novel contrastées",
  },
  {
    id: "youtube_broll",
    name: "Plans Vidéo Source",
    tag: "YouTube",
    desc: "Découpe la vidéo YouTube collée",
  },
];

const CATEGORIES = [
  { id: "all", label: "Tout 🔥" },
  { id: "mystere", label: "Mystères" },
  { id: "rap", label: "Rap & Culture" },
  { id: "histoire", label: "Histoire" },
  { id: "business", label: "Business" },
  { id: "psycho", label: "Psycho" },
  { id: "sport", label: "Sport" },
];

export function StoryStudioPanel({ config, onChange }: StoryStudioPanelProps) {
  const [category, setCategory] = useState("all");
  const [ideas, setIdeas] = useState<StoryIdea[]>([]);
  const [loadingIdeas, setLoadingIdeas] = useState(false);
  const [playingTrack, setPlayingTrack] = useState<MusicPreset | null>(null);
  const reqSeqRef = useRef(0);

  const ytId = extractYoutubeId(config.youtubeUrl);

  const snapStoryDuration = (sec?: number): number => {
    const choices = [30, 45, 65, 90];
    const target = sec || 45;
    return choices.reduce((best, cur) =>
      Math.abs(cur - target) < Math.abs(best - target) ? cur : best
    );
  };

  const loadIdeas = async (cat: string) => {
    const seq = ++reqSeqRef.current;
    setLoadingIdeas(true);
    const list = await fetchStoryIdeas(cat);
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

  useEffect(() => () => stopMusicPreview(), []);

  const handleToggleTrack = (preset: MusicPreset) => {
    if (preset === "none" || playingTrack === preset) {
      stopMusicPreview();
      setPlayingTrack(null);
      return;
    }
    setPlayingTrack(preset);
    playMusicPreview(preset, config.musicVolume, () => setPlayingTrack(null));
  };

  return (
    <div className="space-y-5">
      {/* 1. Source de l'histoire (Idée suggérée / Mon idée / Lien YouTube) */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3.5 flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-violet/20 text-pulse-cyan ring-1 ring-pulse-violet/30">
            <BookOpen className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-white">
              1. Source de l&apos;histoire à raconter
            </h3>
            <p className="text-[11px] text-zinc-400">
              Choisis une idée virale IA, écris ton sujet ou colle un lien YouTube
            </p>
          </div>
        </div>

        {/* 3 Source Mode Tabs */}
        <div className="mb-4 grid grid-cols-3 gap-1.5 rounded-2xl border border-white/10 bg-black/45 p-1">
          {[
            { id: "suggested" as const, label: "Idées IA", icon: Lightbulb },
            { id: "custom" as const, label: "Mon idée", icon: Sparkles },
            { id: "url" as const, label: "Lien YouTube", icon: Youtube },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = config.sourceMode === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() =>
                  onChange({
                    ...config,
                    sourceMode: tab.id,
                    animationStyle:
                      tab.id !== "url" && config.animationStyle === "youtube_broll"
                        ? "ai_cinematic"
                        : config.animationStyle,
                  })
                }
                className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-bold transition ${
                  active
                    ? "bg-pulse-pink text-white shadow"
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
                        ? "border-pulse-cyan bg-pulse-cyan/15 text-white shadow-[0_0_12px_rgba(37,244,238,0.2)]"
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
                className="flex shrink-0 items-center gap-1 rounded-xl border border-pulse-cyan/30 bg-pulse-cyan/10 px-3 py-1.5 text-[11px] font-bold text-pulse-cyan transition hover:bg-pulse-cyan/20"
              >
                <RefreshCw className={`h-3 w-3 ${loadingIdeas ? "animate-spin" : ""}`} />
                Nouvelles idées IA
              </button>
            </div>

            {loadingIdeas ? (
              <div className="flex items-center justify-center py-8 text-xs text-zinc-400">
                <Loader2 className="mr-2 h-4 w-4 animate-spin text-pulse-cyan" />
                Génération d&apos;idées virales...
              </div>
            ) : ideas.length === 0 ? (
              <div className="rounded-2xl border border-white/10 bg-black/40 p-4 text-center text-xs text-zinc-400">
                Aucune idée chargée (serveur hors ligne ou indisponible). Utilise{" "}
                <strong className="text-white">Mon idée</strong> ou{" "}
                <strong className="text-white">Lien YouTube</strong> ci-dessus.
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
                          targetDuration: snapStoryDuration(idea.durationRec),
                          musicPreset: idea.musicRec || "suspense_story",
                        })
                      }
                      className={`flex flex-col justify-between rounded-2xl border p-3 text-left transition active:scale-[0.99] ${
                        selected
                          ? "border-pulse-cyan bg-pulse-cyan/10 shadow-neonCyan"
                          : "border-white/10 bg-black/40 hover:border-white/25"
                      }`}
                    >
                      <div>
                        <div className="flex items-center justify-between gap-1.5">
                          <span className="inline-block rounded-md bg-pulse-pink/20 px-1.5 py-0.5 text-[9px] font-black uppercase text-pulse-pink">
                            {idea.hook}
                          </span>
                          <span className="shrink-0 rounded-full bg-white/[0.07] px-2 py-0.5 text-[9px] font-bold tabular-nums text-zinc-300">
                            ~{idea.durationRec || 45}s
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
          <div className="space-y-2">
            <label className="text-xs font-semibold text-zinc-300">
              Écris ton idée ou ton histoire (l&apos;IA rédige le script + voix +
              animations)
            </label>
            <textarea
              rows={3}
              value={config.topic}
              onChange={(e) => onChange({ ...config, topic: e.target.value })}
              placeholder="Ex : L'histoire vraie du braquage des diamants d'Anvers, ou Comment PNL a battu tous les records sans interview..."
              className="w-full rounded-2xl border border-white/10 bg-black/50 p-3.5 text-sm text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
          </div>
        )}

        {config.sourceMode === "url" && (
          <div className="space-y-2.5">
            <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/45 p-1.5">
              <input
                type="url"
                value={config.youtubeUrl}
                onChange={(e) => onChange({ ...config, youtubeUrl: e.target.value })}
                placeholder="https://youtube.com/watch?v=..."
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
                <ClipboardPaste className="h-3.5 w-3.5 text-pulse-cyan" />
                Coller
              </button>
            </div>
            {ytId && (
              <p className="text-xs text-emerald-400">
                ✓ Vidéo YouTube détectée ({ytId}) — l&apos;IA la transforme en histoire
                racontée !
              </p>
            )}
            <input
              type="text"
              value={config.urlAngle || ""}
              onChange={(e) => onChange({ ...config, urlAngle: e.target.value })}
              placeholder="Angle optionnel (ex : Raconte le moment le plus fou de cette vidéo)"
              className="w-full rounded-xl border border-white/10 bg-black/45 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
          </div>
        )}
      </section>

      {/* 2. Voix Off Neurale FR + Animation + Durée */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center justify-between">
          <h3 className="flex items-center gap-2 text-sm font-bold text-white">
            <Mic className="h-4 w-4 text-pulse-cyan" />
            2. Voix Off IA &amp; Style d&apos;animation
          </h3>
          <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-bold text-emerald-300">
            Voix Neurale 0 €
          </span>
        </div>

        {/* Voice Selector */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {VOICES.map((v) => (
            <button
              key={v.id}
              type="button"
              onClick={() => onChange({ ...config, voiceKey: v.id })}
              className={`rounded-2xl border p-2.5 text-left transition ${
                config.voiceKey === v.id
                  ? "border-pulse-cyan bg-pulse-cyan/15 shadow-neonCyan"
                  : "border-white/10 bg-black/35 hover:border-white/20"
              }`}
            >
              <p className="text-xs font-extrabold text-white">{v.name}</p>
              <p className="mt-0.5 text-[10px] text-zinc-400">{v.desc}</p>
            </button>
          ))}
        </div>

        {/* Animation Style */}
        <div>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-1">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-zinc-300">
              <Film className="h-3.5 w-3.5 text-pulse-cyan" /> Visuels &amp; Animation 9:16
            </p>
            <span className="text-[10px] font-semibold text-emerald-300">
              ✓ 1 illustration IA dédiée toutes les ~5s collée à chaque phrase
            </span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {ANIMATION_STYLES.map((st) => {
              const disabledBroll =
                st.id === "youtube_broll" && config.sourceMode !== "url";
              const active = config.animationStyle === st.id;
              return (
                <button
                  key={st.id}
                  type="button"
                  disabled={disabledBroll}
                  title={
                    disabledBroll
                      ? "Disponible uniquement avec l'onglet Lien YouTube"
                      : undefined
                  }
                  onClick={() => onChange({ ...config, animationStyle: st.id })}
                  className={`rounded-2xl border p-3 text-left transition disabled:cursor-not-allowed disabled:opacity-45 ${
                    active
                      ? "border-pulse-pink bg-pulse-pink/15 shadow-neonPink"
                      : "border-white/10 bg-black/35 hover:border-white/20"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1.5">
                    <p className="text-xs font-bold text-white">{st.name}</p>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[9px] font-black ${
                        active
                          ? "bg-pulse-pink text-white"
                          : "bg-white/10 text-zinc-300"
                      }`}
                    >
                      {st.tag}
                    </span>
                  </div>
                  <p className="mt-1 text-[10px] leading-snug text-zinc-400">{st.desc}</p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Duration Pills */}
        <div>
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-400">
            <Clock className="h-3.5 w-3.5 text-pulse-pink" /> Durée cible de
            l&apos;histoire
          </p>
          <div className="grid grid-cols-4 gap-2">
            {[
              { sec: 30, tag: "Punchy" },
              { sec: 45, tag: "Sweet spot" },
              { sec: 65, tag: "Monétisable" },
              { sec: 90, tag: "Story longue" },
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

      {/* 3. Musique + Sous-titres + @clip.rd */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <h3 className="flex items-center gap-2 text-sm font-bold text-white">
          <Music2 className="h-4 w-4 text-pulse-cyan" />
          3. Ambiance musicale, Sous-titres &amp; Signature
        </h3>

        <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1 sm:grid sm:grid-cols-3">
          {MUSIC_TRACKS.slice(0, 6).map((t) => {
            const active = config.musicPreset === t.id;
            const isPlaying = playingTrack === t.id;
            return (
              <div
                key={t.id}
                role="button"
                tabIndex={0}
                onClick={() => onChange({ ...config, musicPreset: t.id })}
                onKeyDown={(e) =>
                  e.key === "Enter" && onChange({ ...config, musicPreset: t.id })
                }
                className={`flex w-44 shrink-0 cursor-pointer items-center justify-between rounded-2xl border bg-gradient-to-br p-2.5 sm:w-auto ${
                  t.accent
                } ${active ? "ring-2 ring-pulse-cyan" : "opacity-80"}`}
              >
                <div className="min-w-0 pr-2">
                  <p className="truncate text-xs font-bold text-white">{t.name}</p>
                  <p className="truncate text-[10px] text-zinc-300">{t.bestFor}</p>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onChange({ ...config, musicPreset: t.id });
                    handleToggleTrack(t.id);
                  }}
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-black/60 text-white"
                >
                  {isPlaying ? (
                    <Pause className="h-3 w-3 fill-current" />
                  ) : (
                    <Play className="ml-0.5 h-3 w-3 fill-current" />
                  )}
                </button>
              </div>
            );
          })}
        </div>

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
                  captionStyle: e.target.value as StoryGenerationConfig["captionStyle"],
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
