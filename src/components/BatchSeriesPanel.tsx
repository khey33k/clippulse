import { useState } from "react";
import { Sparkles } from "lucide-react";
import {
  MoraleGenerationConfig,
  SeriesJobConfig,
  StoryGenerationConfig,
} from "@/types/clip";

interface BatchSeriesPanelProps {
  mode: "story_voiceover" | "motion_2d";
  storyConfig: StoryGenerationConfig;
  moraleConfig: MoraleGenerationConfig;
  isGenerating: boolean;
  isBackendOnline: boolean;
  onStartSeries: (cfg: SeriesJobConfig) => void;
}

export function BatchSeriesPanel({
  mode,
  storyConfig,
  moraleConfig,
  isGenerating,
  isBackendOnline,
  onStartSeries,
}: BatchSeriesPanelProps) {
  const [seriesOpen, setSeriesOpen] = useState(false);
  const [seriesTheme, setSeriesTheme] = useState("");
  const [seriesCount, setSeriesCount] = useState(3);
  const [seriesAutoSchedule, setSeriesAutoSchedule] = useState(true);

  const isMorale = mode === "motion_2d";

  return (
    <section className="studio-card rounded-3xl border border-pulse-violet/30 bg-gradient-to-br from-pulse-violet/10 via-black/40 to-pulse-cyan/10 p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-violet/25 text-pulse-cyan">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-black text-white">
              Mode Série Auto (Batch 3–7 Jours)
            </h3>
            <p className="text-[11px] text-zinc-400">
              Crée toute une semaine d&apos;épisodes numérotés &amp; planifie-les
              1/jour aux heures de pic
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setSeriesOpen((v) => !v)}
          className="shrink-0 rounded-xl border border-pulse-cyan/40 bg-pulse-cyan/15 px-3 py-1.5 text-xs font-bold text-pulse-cyan hover:bg-pulse-cyan/25"
        >
          {seriesOpen ? "Fermer" : "Créer une série"}
        </button>
      </div>

      {seriesOpen && (
        <div className="mt-4 space-y-3 border-t border-white/10 pt-4">
          <input
            type="text"
            value={seriesTheme}
            onChange={(e) => setSeriesTheme(e.target.value)}
            placeholder={
              isMorale
                ? "Ex : 5 lois psychologiques cachées qui contrôlent tes choix"
                : "Ex : Les 5 braquages les plus impossibles de l'histoire"
            }
            className="w-full rounded-2xl border border-white/15 bg-black/55 px-3.5 py-2.5 text-sm text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
          />

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-1.5">
              {[3, 5, 7].map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setSeriesCount(n)}
                  className={`rounded-xl px-3 py-1.5 text-xs font-bold transition ${
                    seriesCount === n
                      ? "bg-pulse-pink text-white shadow"
                      : "border border-white/10 bg-black/40 text-zinc-400 hover:text-white"
                  }`}
                >
                  {n} épisodes
                </button>
              ))}
            </div>

            <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-zinc-200">
              <input
                type="checkbox"
                checked={seriesAutoSchedule}
                onChange={(e) => setSeriesAutoSchedule(e.target.checked)}
                className="h-4 w-4 accent-pulse-cyan"
              />
              Planifier auto 1/jour (Pics TikTok FR)
            </label>
          </div>

          <button
            type="button"
            disabled={isGenerating || !seriesTheme.trim() || !isBackendOnline}
            onClick={() =>
              onStartSeries({
                mode,
                theme: seriesTheme.trim(),
                episodeCount: seriesCount,
                targetDuration: isMorale
                  ? moraleConfig.targetDuration
                  : storyConfig.targetDuration,
                voiceKey: isMorale
                  ? moraleConfig.voiceKey
                  : storyConfig.voiceKey,
                animationStyle:
                  storyConfig.animationStyle === "youtube_broll"
                    ? "ai_cinematic"
                    : storyConfig.animationStyle,
                musicPreset: isMorale
                  ? moraleConfig.musicPreset
                  : storyConfig.musicPreset,
                musicVolume: 0.2,
                watermarkText: isMorale
                  ? moraleConfig.watermarkText
                  : storyConfig.watermarkText,
                autoSchedule: seriesAutoSchedule,
              })
            }
            className="btn-tiktok flex w-full items-center justify-center gap-2 rounded-2xl py-3 text-xs font-black text-white shadow-neonPink disabled:opacity-40"
          >
            <Sparkles className="h-4 w-4" />
            Lancer la série ({seriesCount} vidéos d&apos;un coup)
          </button>
        </div>
      )}
    </section>
  );
}
