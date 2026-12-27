import { useEffect, useRef, useState } from "react";
import {
  Clock,
  Flame,
  Loader2,
  RefreshCw,
  Scissors,
  Search,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { NICHE_LIST } from "@/data/demoData";
import { fetchViralSuggestions } from "@/lib/api";
import { DurationPreset, ViralSuggestion } from "@/types/clip";

interface TrendsViewProps {
  onSelectVideo: (youtubeUrl: string, recommendedDuration: DurationPreset) => void;
}

export function TrendsView({ onSelectVideo }: TrendsViewProps) {
  const [niche, setNiche] = useState("all");
  const [query, setQuery] = useState("");
  const [suggestions, setSuggestions] = useState<ViralSuggestion[]>([]);
  const [isLive, setIsLive] = useState(false);
  const [loading, setLoading] = useState(true);
  const reqSeqRef = useRef(0);

  const loadTrends = async (targetNiche: string, targetQuery: string) => {
    const seq = ++reqSeqRef.current;
    setLoading(true);
    const res = await fetchViralSuggestions(targetNiche, targetQuery);
    if (seq !== reqSeqRef.current) return;
    setSuggestions(res.suggestions);
    setIsLive(res.isLive);
    setLoading(false);
  };

  useEffect(() => {
    loadTrends(niche, "");
    return () => {
      reqSeqRef.current += 1;
    };
  }, [niche]);

  return (
    <div className="space-y-5">
      {/* Editorial Header + Search */}
      <div className="studio-card rounded-3xl p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.05] px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-pulse-pink">
              <TrendingUp className="h-3 w-3" />
              Radar Pour Toi
            </div>
            <h2 className="mt-2.5 text-2xl font-extrabold tracking-tight text-white lg:text-[26px]">
              Vidéos qui peuvent exploser
            </h2>
            <p className="mt-1 text-xs text-zinc-400 lg:text-[13px]">
              Sélection de formats longs riches en hooks : clique pour envoyer
              directement dans le Studio avec la durée idéale.
            </p>
          </div>
          <span
            className={`shrink-0 rounded-full px-3 py-1 font-mono text-[10px] font-semibold ${
              isLive
                ? "border border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border border-white/10 bg-white/[0.05] text-zinc-300"
            }`}
          >
            {isLive ? "● YouTube Live" : "Sélection Pro"}
          </span>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadTrends(niche, query);
          }}
          className="mt-4 flex items-center gap-2 rounded-2xl border border-white/10 bg-black/50 p-1.5 transition focus-within:border-pulse-cyan/70"
        >
          <Search className="ml-2.5 h-4 w-4 shrink-0 text-zinc-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Rechercher un sujet : interview entrepreneur, sport, IA, histoire vraie..."
            className="w-full bg-transparent py-2 text-xs text-white placeholder:text-zinc-500 focus:outline-none sm:text-sm"
          />
          <button
            type="submit"
            className="flex shrink-0 items-center gap-1.5 rounded-xl bg-white/10 px-4 py-2 text-xs font-bold text-pulse-cyan transition hover:bg-white/15 active:scale-95"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Chercher
          </button>
        </form>
      </div>

      {/* Niche Filter Pills */}
      <div className="no-scrollbar flex snap-x gap-2 overflow-x-auto pb-1">
        {NICHE_LIST.map((item) => {
          const active = niche === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setQuery("");
                if (niche === item.id) {
                  loadTrends(item.id, "");
                } else {
                  setNiche(item.id);
                }
              }}
              className={`flex shrink-0 snap-start items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition active:scale-95 ${
                active
                  ? "border-white/25 bg-white text-black shadow-sm"
                  : "border-white/[0.08] bg-white/[0.03] text-zinc-400 hover:border-white/20 hover:text-white"
              }`}
            >
              <span>{item.emoji}</span>
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>

      {/* Responsive Desktop 2–3 Column Grid / iPhone Single Column */}
      {loading ? (
        <div className="flex flex-col items-center justify-center py-20 text-zinc-400">
          <Loader2 className="h-7 w-7 animate-spin text-pulse-cyan" />
          <p className="mt-3 text-xs">Analyse des tendances YouTube...</p>
        </div>
      ) : suggestions.length === 0 ? (
        <div className="studio-card rounded-3xl p-10 text-center text-xs text-zinc-400">
          Aucune suggestion trouvée pour cette recherche. Essaie un autre mot-clé
          ou une autre niche.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {suggestions.map((item) => (
            <article
              key={item.id}
              className="studio-card flex flex-col justify-between overflow-hidden rounded-3xl transition hover:border-white/20"
            >
              <div>
                <div className="relative aspect-video w-full overflow-hidden bg-black">
                  <img
                    src={item.thumbnail}
                    alt={item.title}
                    className="h-full w-full object-cover transition duration-500 hover:scale-105"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-[#101018] via-transparent to-black/35" />

                  <div className="absolute left-3 top-3">
                    <span className="inline-flex items-center gap-1 rounded-full bg-gradient-to-r from-pulse-pink to-orange-500 px-2.5 py-1 text-[11px] font-black text-white shadow">
                      <Flame className="h-3 w-3" />
                      Potentiel {item.viralPotential}%
                    </span>
                  </div>

                  <span className="absolute bottom-3 right-3 rounded-lg bg-black/80 px-2 py-0.5 text-[11px] font-bold tabular-nums text-white">
                    {item.durationLabel}
                  </span>
                  <span className="absolute bottom-3 left-3 rounded-lg bg-black/75 px-2 py-0.5 text-[11px] font-medium text-zinc-200 backdrop-blur">
                    {item.channel} • {item.viewsLabel}
                  </span>
                </div>

                <div className="p-4">
                  <h3 className="line-clamp-2 text-sm font-bold leading-snug text-white">
                    {item.title}
                  </h3>

                  <div className="mt-3 rounded-2xl border border-white/[0.08] bg-black/40 p-3">
                    <p className="flex items-center gap-1.5 text-[11px] font-bold text-pulse-cyan">
                      <Sparkles className="h-3.5 w-3.5" />
                      Pourquoi ça perce sur les Pour Toi
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-zinc-300">
                      {item.whyItWorks}
                    </p>

                    {item.suggestedHooks.length > 0 && (
                      <div className="mt-2.5 space-y-1 border-t border-white/[0.07] pt-2">
                        <p className="text-[10px] font-bold uppercase tracking-wider text-zinc-500">
                          Hooks recommandés :
                        </p>
                        {item.suggestedHooks.map((hook) => (
                          <p
                            key={hook}
                            className="text-[11px] font-medium text-zinc-200"
                          >
                            • {hook}
                          </p>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between gap-3 border-t border-white/[0.06] bg-black/25 px-4 py-3">
                <div className="flex items-center gap-1.5 text-xs text-zinc-400">
                  <Clock className="h-3.5 w-3.5 text-pulse-pink" />
                  Idéal :{" "}
                  <span className="font-extrabold text-white">
                    {item.recommendedDuration}s
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    onSelectVideo(item.youtubeUrl, item.recommendedDuration)
                  }
                  className="btn-tiktok flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-extrabold text-white shadow-neonPink"
                >
                  <Scissors className="h-3.5 w-3.5" />
                  Clipper
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
