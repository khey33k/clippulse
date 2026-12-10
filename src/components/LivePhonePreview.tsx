import { useEffect, useMemo, useState } from "react";
import {
  Bookmark,
  Eye,
  Heart,
  MessageCircle,
  Music2,
  Share2,
  Volume2,
} from "lucide-react";
import { CAPTION_STYLES, extractYoutubeId, MUSIC_TRACKS } from "@/data/demoData";
import { ClipGenerationConfig } from "@/types/clip";

interface LivePhonePreviewProps {
  config: ClipGenerationConfig;
  compact?: boolean;
}

const DEMO_WORDS = ["CE", "MOMENT", "VA", "PERCER", "LES", "POUR TOI"];

export function LivePhonePreview({
  config,
  compact = false,
}: LivePhonePreviewProps) {
  const [activeWordIdx, setActiveWordIdx] = useState(0);
  const [showSafeZone, setShowSafeZone] = useState(true);

  useEffect(() => {
    const id = window.setInterval(() => {
      setActiveWordIdx((i) => (i + 1) % 3);
    }, Math.round(620 / config.pacingSpeed));
    return () => window.clearInterval(id);
  }, [config.pacingSpeed]);

  const youtubeId = useMemo(
    () => extractYoutubeId(config.youtubeUrl),
    [config.youtubeUrl]
  );

  const previewImage = youtubeId
    ? `https://img.youtube.com/vi/${youtubeId}/hqdefault.jpg`
    : "https://images.unsplash.com/photo-1590602847861-f357a9332bbc?w=720&auto=format&fit=crop&q=80";

  const captionStyleMeta =
    CAPTION_STYLES.find((c) => c.id === config.captionStyle) || CAPTION_STYLES[0];
  const musicMeta =
    MUSIC_TRACKS.find((m) => m.id === config.musicPreset) || MUSIC_TRACKS[0];

  const visibleTriplet = DEMO_WORDS.slice(0, 3);

  return (
    <div className="flex flex-col items-center">
      {/* Studio Preview Header */}
      <div className="mb-3 flex w-full items-center justify-between">
        <div>
          <p className="text-xs font-bold tracking-tight text-white">
            Aperçu Live 9:16
          </p>
          <p className="text-[11px] text-zinc-400">
            Format iPhone 18 Pro • {config.minDuration}s–{config.maxDuration}s •{" "}
            {config.pacingSpeed}x
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowSafeZone((s) => !s)}
          className={`flex items-center gap-1 rounded-full border px-2.5 py-1 text-[10px] font-semibold transition ${
            showSafeZone
              ? "border-pulse-cyan/40 bg-pulse-cyan/10 text-pulse-cyan"
              : "border-white/10 bg-white/5 text-zinc-400"
          }`}
        >
          <Eye className="h-3 w-3" />
          Zone TikTok
        </button>
      </div>

      {/* Realistic iPhone 18 Pro Titanium Bezel */}
      <div
        className={`relative w-full ${
          compact ? "max-w-[238px]" : "max-w-[292px]"
        } rounded-[2.9rem] border-[4px] border-zinc-700/80 bg-[#050508] p-2 shadow-[0_28px_70px_-18px_rgba(0,0,0,0.9),0_0_0_1px_rgba(255,255,255,0.08)]`}
      >
        {/* Dynamic Island */}
        <div className="pointer-events-none absolute left-1/2 top-4 z-30 flex h-5 w-20 -translate-x-1/2 items-center justify-end rounded-full bg-black px-2 shadow-inner">
          <span className="h-2 w-2 rounded-full bg-zinc-800 ring-1 ring-zinc-700" />
        </div>

        {/* 9:16 Viewport Screen */}
        <div className="relative aspect-[9/19.5] w-full overflow-hidden rounded-[2.35rem] bg-black">
          {/* Framing Mode Rendering */}
          {config.framingMode === "blur_cinema" ? (
            <>
              <img
                src={previewImage}
                alt="Fond flouté"
                className="absolute inset-0 h-full w-full scale-125 object-cover blur-xl brightness-50"
              />
              <div className="absolute inset-0 flex items-center justify-center px-2">
                <img
                  src={previewImage}
                  alt="Cadre 16:9"
                  className="aspect-video w-full rounded-xl object-cover shadow-2xl ring-1 ring-white/15"
                />
              </div>
            </>
          ) : config.framingMode === "split_screen" ? (
            <div className="flex h-full w-full flex-col">
              <div className="h-1/2 w-full overflow-hidden border-b border-white/15">
                <img
                  src={previewImage}
                  alt="Cadre haut"
                  className="h-full w-full object-cover"
                />
              </div>
              <div className="h-1/2 w-full overflow-hidden">
                <img
                  src={previewImage}
                  alt="Cadre bas zoomé"
                  className="h-full w-full scale-125 object-cover object-center brightness-95"
                />
              </div>
            </div>
          ) : (
            <img
              src={previewImage}
              alt="Aperçu 9:16"
              className={`h-full w-full object-cover transition-transform duration-1000 ${
                config.autoZoom ? "scale-105" : "scale-100"
              }`}
            />
          )}

          {/* Cinematic Vignette */}
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/55 via-transparent to-black/85" />

          {/* Status Bar */}
          <div className="absolute inset-x-5 top-2.5 z-20 flex items-center justify-between text-[9px] font-semibold text-white/90">
            <span>9:41</span>
            <span className="text-[8px] uppercase tracking-wider text-pulse-cyan">
              {config.targetPlatform}
            </span>
          </div>

          {/* Hook 3s Top Banner */}
          {config.addHookBanner && (
            <div className="absolute inset-x-4 top-12 z-20 flex justify-center">
              <div className="rounded-xl bg-gradient-to-r from-pulse-pink to-rose-500 px-3 py-1.5 text-center text-[10px] font-black uppercase tracking-wide text-white shadow-neonPink">
                ATTENDS LA FIN 🔥
              </div>
            </div>
          )}

          {/* Animated Karaoke Captions in TikTok Safe Zone */}
          {config.captionStyle !== "none" && (
            <div className="absolute inset-x-4 bottom-24 z-20 flex flex-wrap items-center justify-center gap-1.5 px-2 text-center">
              {visibleTriplet.map((word, idx) => {
                const isActive = idx === activeWordIdx;
                return (
                  <span
                    key={word}
                    className={`inline-block text-sm transition-all duration-150 ${
                      captionStyleMeta.wordClass
                    } ${isActive ? captionStyleMeta.highlightClass : ""}`}
                  >
                    {word}
                  </span>
                );
              })}
            </div>
          )}

          {/* Optional TikTok UI Safe-Zone Overlay */}
          {showSafeZone && (
            <>
              <div className="absolute bottom-20 right-2.5 z-20 flex flex-col items-center gap-3 text-white/90">
                <div className="flex flex-col items-center">
                  <Heart className="h-5 w-5 fill-pulse-pink text-pulse-pink drop-shadow" />
                  <span className="mt-0.5 text-[8px] font-bold">48.2K</span>
                </div>
                <div className="flex flex-col items-center">
                  <MessageCircle className="h-5 w-5 drop-shadow" />
                  <span className="mt-0.5 text-[8px] font-bold">1.2K</span>
                </div>
                <div className="flex flex-col items-center">
                  <Bookmark className="h-5 w-5 fill-amber-300 text-amber-300 drop-shadow" />
                  <span className="mt-0.5 text-[8px] font-bold">9.4K</span>
                </div>
                <div className="flex flex-col items-center">
                  <Share2 className="h-5 w-5 drop-shadow" />
                  <span className="mt-0.5 text-[8px] font-bold">3.1K</span>
                </div>
                {config.musicPreset !== "none" && (
                  <div className="animate-spin-slow mt-1 flex h-7 w-7 items-center justify-center rounded-full border-2 border-zinc-700 bg-gradient-to-tr from-pulse-pink to-pulse-cyan">
                    <Music2 className="h-3 w-3 text-white" />
                  </div>
                )}
              </div>

              {/* Bottom Creator Metadata + Music Ticker */}
              <div className="absolute bottom-5 left-3 right-12 z-20 space-y-1 text-left">
                <p className="text-[10px] font-bold text-white">@toncompte.clips</p>
                <p className="line-clamp-1 text-[9px] text-white/80">
                  Le moment qui change tout 🔥 #pourtoi #fyp
                </p>
                <div className="flex items-center gap-1.5 pt-0.5">
                  {config.musicPreset !== "none" ? (
                    <>
                      <div className="flex h-3 items-end gap-[2px]">
                        <span className="eq-bar-1 h-full w-[2px] origin-bottom rounded-full bg-pulse-cyan" />
                        <span className="eq-bar-2 h-full w-[2px] origin-bottom rounded-full bg-pulse-pink" />
                        <span className="eq-bar-3 h-full w-[2px] origin-bottom rounded-full bg-white" />
                      </div>
                      <span className="truncate text-[9px] font-semibold text-pulse-cyan">
                        {musicMeta.name} ({Math.round(config.musicVolume * 100)}%)
                        {config.musicAutoDuck ? " • Duck IA" : ""}
                      </span>
                    </>
                  ) : (
                    <span className="flex items-center gap-1 text-[9px] text-zinc-400">
                      <Volume2 className="h-2.5 w-2.5" /> Son original voix pure
                    </span>
                  )}
                </div>
              </div>
            </>
          )}

          {/* Home Indicator */}
          <div className="pointer-events-none absolute bottom-1.5 left-1/2 h-1 w-24 -translate-x-1/2 rounded-full bg-white/55" />
        </div>
      </div>
    </div>
  );
}
