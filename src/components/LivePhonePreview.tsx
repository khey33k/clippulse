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
import {
  CaptionStyle,
  ClipGenerationConfig,
  FramingMode,
  MemePovConfig,
  MontageMode,
  SatisfyingConfig,
} from "@/types/clip";

interface LivePhonePreviewProps {
  config: ClipGenerationConfig;
  compact?: boolean;
  montageMode?: MontageMode;
  overrideYoutubeUrl?: string;
  overrideTitle?: string;
  overrideWatermark?: string;
  overrideDuration?: number;
  overrideFramingMode?: FramingMode;
  overrideCaptionStyle?: CaptionStyle;
  hideTitle?: boolean;
  showCinemaBars?: boolean;
  satisfyingCount?: number;
  satisfyingReveal?: string;
  reportagePartCount?: number;
  reportageShowPartBadge?: boolean;
  reportageShowNextCta?: boolean;
  sportBadgePrefix?: string;
  showProgressBar?: boolean;
  showFollowCta?: boolean;
  memeConfig?: MemePovConfig;
  satisfyingConfig?: SatisfyingConfig;
}

const DEMO_WORDS = ["CE", "MOMENT", "VA", "PERCER", "LES", "POUR TOI"];

export function LivePhonePreview({
  config,
  compact = false,
  montageMode = "best_moments",
  overrideYoutubeUrl,
  overrideTitle,
  overrideWatermark,
  overrideDuration,
  overrideFramingMode,
  overrideCaptionStyle,
  hideTitle = false,
  showCinemaBars = false,
  satisfyingCount = 1500,
  satisfyingReveal = "J'COMPRENDS PAS",
  reportagePartCount = 5,
  reportageShowPartBadge = true,
  reportageShowNextCta = true,
  sportBadgePrefix = "BOXE",
  showProgressBar = false,
  showFollowCta = false,
  memeConfig,
  satisfyingConfig,
}: LivePhonePreviewProps) {
  const [activeWordIdx, setActiveWordIdx] = useState(0);
  const [memeDropped, setMemeDropped] = useState(false);
  const [showSafeZone, setShowSafeZone] = useState(true);

  useEffect(() => {
    const id = window.setInterval(() => {
      setActiveWordIdx((i) => (i + 1) % 3);
    }, Math.round(620 / config.pacingSpeed));
    return () => window.clearInterval(id);
  }, [config.pacingSpeed]);

  useEffect(() => {
    if (montageMode !== "meme_pov" || memeConfig?.effectStyle === "classic") {
      setMemeDropped(false);
      return;
    }
    const id = window.setInterval(() => {
      setMemeDropped((d) => !d);
    }, 2200);
    return () => window.clearInterval(id);
  }, [montageMode, memeConfig?.effectStyle]);

  const effectiveUrl = overrideYoutubeUrl ?? config.youtubeUrl;
  const youtubeId = useMemo(() => extractYoutubeId(effectiveUrl), [effectiveUrl]);
  const effectiveWatermark = overrideWatermark ?? config.watermarkText;
  const effectiveFraming = overrideFramingMode ?? config.framingMode;
  const effectiveCaptionStyle = overrideCaptionStyle ?? config.captionStyle;

  const previewImage = youtubeId
    ? `https://img.youtube.com/vi/${youtubeId}/hqdefault.jpg`
    : montageMode === "reportage_series"
    ? "https://images.unsplash.com/photo-1589829545856-d10d557cf95f?w=720&auto=format&fit=crop&q=80"
    : montageMode === "sport_highlights"
    ? "https://images.unsplash.com/photo-1549719386-74dfcbf7dbed?w=720&auto=format&fit=crop&q=80"
    : montageMode === "story_voiceover"
    ? "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=720&auto=format&fit=crop&q=80"
    : montageMode === "music_breakdown"
    ? "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=720&auto=format&fit=crop&q=80"
    : "https://images.unsplash.com/photo-1590602847861-f357a9332bbc?w=720&auto=format&fit=crop&q=80";

  const hookBannerLabel =
    overrideTitle?.trim() ||
    (montageMode === "reportage_series"
      ? "INFILTRATION DANS UN RÉSEAU SECRET"
      : montageMode === "sport_highlights"
      ? "COMBAT DE LA VEILLE • LE KO CHOC"
      : montageMode === "edit_core"
      ? "la réelle vie de maes 🥀"
      : montageMode === "music_breakdown"
      ? "LES SECRETS CACHÉS DE CE CLIP 🔥"
      : montageMode === "story_voiceover"
      ? "L'HISTOIRE VRAIE QUE PERSONNE CONNAÎT"
      : "ATTENDS LA FIN 🔥");

  const chapterBadge =
    montageMode === "edit_core"
      ? "EDIT / CORE • BEAT-SYNC"
      : montageMode === "music_breakdown"
      ? "SYMBOLE CACHÉ #1"
      : montageMode === "story_voiceover"
      ? "ACTE 1 • LE SECRET"
      : null;

  const captionStyleMeta =
    CAPTION_STYLES.find((c) => c.id === effectiveCaptionStyle) || CAPTION_STYLES[0];
  const musicMeta =
    MUSIC_TRACKS.find((m) => m.id === config.musicPreset) || MUSIC_TRACKS[0];

  const visibleTriplet = DEMO_WORDS.slice(0, 3);

  return (
    <div className="flex flex-col items-center">
      <div className="mb-3 flex w-full items-center justify-between">
        <div>
          <p className="text-xs font-bold tracking-tight text-white">
            Aperçu Live 9:16
          </p>
          <p className="text-[11px] text-zinc-400">
            iPhone 18 Pro •{" "}
            {overrideDuration
              ? `~${overrideDuration}s`
              : `${config.minDuration}s–${config.maxDuration}s`}
            {montageMode === "best_moments" || montageMode === "reportage_series"
              ? ` • ${config.pacingSpeed}x`
              : ""}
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
        <div className="pointer-events-none absolute left-1/2 top-4 z-30 flex h-5 w-20 -translate-x-1/2 items-center justify-end rounded-full bg-black px-2 shadow-inner">
          <span className="h-2 w-2 rounded-full bg-zinc-800 ring-1 ring-zinc-700" />
        </div>

        <div className="relative aspect-[9/19.5] w-full overflow-hidden rounded-[2.35rem] bg-black">
          {montageMode === "meme_pov" && memeConfig ? (() => {
            const yt1 = extractYoutubeId(memeConfig.youtubeUrl1);
            const yt2 = extractYoutubeId(memeConfig.youtubeUrl2);
            const fallbackImg1 =
              "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=720&auto=format&fit=crop&q=80";
            const fallbackImg2 =
              "https://images.unsplash.com/photo-1531384441138-2736e62e0919?w=720&auto=format&fit=crop&q=80";
            const src1 =
              memeConfig.media1PreviewUrl ||
              (yt1 ? `https://img.youtube.com/vi/${yt1}/hqdefault.jpg` : fallbackImg1);
            const src2 =
              memeConfig.media2PreviewUrl ||
              (yt2 ? `https://img.youtube.com/vi/${yt2}/hqdefault.jpg` : src1 || fallbackImg2);
            const isVideo1 =
              Boolean(memeConfig.media1PreviewUrl) && memeConfig.media1Kind === "video";
            const isVideo2 =
              Boolean(memeConfig.media2PreviewUrl) && memeConfig.media2Kind === "video";
            const isDrop = memeDropped && memeConfig.effectStyle !== "classic";
            const applyRed =
              isDrop &&
              memeConfig.redRageFilter &&
              (memeConfig.effectStyle === "drop_rage" ||
                memeConfig.effectStyle === "split_reaction");
            const rageStyle = applyRed
              ? {
                  filter:
                    "contrast(2.1) saturate(3.2) sepia(0.85) hue-rotate(-52deg) brightness(1.05)",
                }
              : undefined;
            const posClass =
              memeConfig.textPosition === "top"
                ? "top-16"
                : memeConfig.textPosition === "bottom"
                ? "bottom-28"
                : "top-1/2 -translate-y-1/2";
            const captionDisplay =
              memeConfig.captionText.trim() ||
              "ta eu le malheur de reveiller ta mere en plein milieu de la nuit";

            return (
              <div className="relative h-full w-full overflow-hidden bg-black">
                {isDrop && memeConfig.effectStyle === "split_reaction" ? (
                  <div className="flex h-full w-full flex-col" style={rageStyle}>
                    <div className="h-1/2 w-full overflow-hidden border-b border-white/25">
                      {isVideo1 ? (
                        <video
                          src={src1}
                          muted
                          loop
                          autoPlay
                          playsInline
                          className="h-full w-full scale-110 object-cover"
                        />
                      ) : (
                        <img
                          src={src1}
                          alt="Réaction haut"
                          className="h-full w-full scale-110 object-cover"
                        />
                      )}
                    </div>
                    <div className="h-1/2 w-full overflow-hidden">
                      {isVideo2 ? (
                        <video
                          src={src2}
                          muted
                          loop
                          autoPlay
                          playsInline
                          className="h-full w-full scale-110 object-cover"
                        />
                      ) : (
                        <img
                          src={src2}
                          alt="Réaction bas"
                          className="h-full w-full scale-110 object-cover"
                        />
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="h-full w-full" style={rageStyle}>
                    {isDrop ? (
                      isVideo2 ? (
                        <video
                          src={src2}
                          muted
                          loop
                          autoPlay
                          playsInline
                          className="h-full w-full scale-110 object-cover transition-transform duration-300"
                        />
                      ) : (
                        <img
                          src={src2}
                          alt="Drop"
                          className="h-full w-full scale-110 object-cover transition-transform duration-300"
                        />
                      )
                    ) : isVideo1 ? (
                      <video
                        src={src1}
                        muted
                        loop
                        autoPlay
                        playsInline
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <img
                        src={src1}
                        alt="Setup"
                        className="h-full w-full object-cover"
                      />
                    )}
                  </div>
                )}

                {/* Phase indicator badge */}
                {memeConfig.effectStyle !== "classic" && (
                  <div className="absolute left-3 top-9 z-20 rounded-full border border-white/20 bg-black/70 px-2 py-0.5 text-[8px] font-black uppercase tracking-wider text-white backdrop-blur">
                    {isDrop ? "🔥 AU DROP" : "AVANT"}
                  </div>
                )}

                {/* Meme Caption Overlay (safe right margin so it never overlaps TikTok icons) */}
                <div
                  className={`pointer-events-none absolute inset-x-3 z-20 flex justify-center text-center ${
                    showSafeZone ? "pr-9" : ""
                  } ${posClass}`}
                >
                  {memeConfig.textStyle === "white_box" ? (
                    <span className="inline-block rounded-lg bg-white/95 px-2.5 py-1 text-[12px] font-extrabold leading-snug text-zinc-950 shadow-lg">
                      {captionDisplay}
                    </span>
                  ) : (
                    <p
                      className={`text-[13px] font-black leading-snug text-white ${
                        memeConfig.textStyle === "impact" ? "uppercase" : ""
                      }`}
                      style={{
                        textShadow:
                          "-1.5px -1.5px 0 #000, 1.5px -1.5px 0 #000, -1.5px 1.5px 0 #000, 1.5px 1.5px 0 #000, 0 2px 4px rgba(0,0,0,0.95)",
                      }}
                    >
                      {captionDisplay}
                    </p>
                  )}
                </div>
              </div>
            );
          })() : montageMode === "motion_2d" ? (
            <div
              className="relative h-full w-full"
              style={{
                backgroundColor: "#2d1d1b",
                backgroundImage:
                  "linear-gradient(rgba(255,255,255,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.05) 1px, transparent 1px)",
                backgroundSize: "24px 24px",
              }}
            >
              {/* Top MoraleCachée bold white/yellow narrative caption */}
              <div className="absolute inset-x-4 top-12 z-20 text-center">
                <p className="text-[12px] font-black leading-snug text-white drop-shadow-[0_2px_2px_rgba(0,0,0,0.95)]">
                  Une liberté qu&apos;on te retire commence toujours par{" "}
                  <span className="text-amber-300">« ce n&apos;est pas grave »</span>.
                </p>
              </div>

              {/* Mini stacked warning pills + minimalist character + thermometer */}
              <div className="absolute inset-x-0 bottom-16 top-28 flex items-end justify-center gap-3 px-4 pb-6">
                {/* Minimalist character */}
                <div className="flex flex-col items-center">
                  <div className="relative h-6 w-6 rounded-full bg-zinc-950">
                    <span className="absolute right-1 top-2 h-1 w-1 rounded-full bg-white" />
                  </div>
                  <div className="mt-0.5 h-10 w-6 rounded-xl bg-zinc-100" />
                  <div className="flex gap-0.5">
                    <div className="h-6 w-2 bg-zinc-900" />
                    <div className="h-6 w-2 bg-zinc-800" />
                  </div>
                </div>

                {/* Stacked pills */}
                <div className="mb-8 flex flex-col gap-1.5">
                  <span className="rounded-md bg-red-600 px-2 py-0.5 text-center text-[7px] font-black text-white shadow">
                    CE N&apos;EST PAS GRAVE
                  </span>
                  <span className="rounded-md bg-red-600/90 px-2 py-0.5 text-center text-[7px] font-black text-white shadow">
                    JUSTE CETTE FOIS
                  </span>
                  <span className="rounded-md bg-red-600/80 px-2 py-0.5 text-center text-[7px] font-black text-white shadow">
                    PETITES CHOSES
                  </span>
                </div>

                {/* Thermometer */}
                <div className="flex flex-col items-center">
                  <span className="mb-1 text-[8px] font-black text-white">72°</span>
                  <div className="flex h-24 w-3 flex-col justify-end overflow-hidden rounded-full border border-zinc-400 bg-zinc-200 p-0.5">
                    <div className="h-3/4 w-full rounded-full bg-gradient-to-t from-red-600 to-rose-400" />
                  </div>
                  <div className="-mt-1 h-4 w-4 rounded-full border border-zinc-400 bg-red-600" />
                </div>
              </div>

              {/* Floor strip */}
              <div className="absolute inset-x-0 bottom-0 h-20 bg-[#46291e]" />
            </div>
          ) : montageMode === "satisfying_ball" ? (() => {
            const satPalMap: Record<string, [string, string, string]> = {
              lecomparo: ["#ECA22E", "#2ECEE0", "#D64092"],
              cyber_pnl: ["#25F4EE", "#A855F7", "#FE2C55"],
              obsidian_violet: ["#C084FC", "#F472B6", "#38BDF8"],
              ice_crimson: ["#FE2C55", "#25F4EE", "#FFFFFF"],
              gold_ember: ["#FFC436", "#FF662A", "#EB2D4E"],
              neon_emerald: ["#24EB98", "#26D6F2", "#F6C438"],
              rainbow_prism: ["#FF4876", "#4AEB86", "#2AD4F8"],
            };
            const [c1, c2, c3] =
              satPalMap[satisfyingConfig?.palette || "lecomparo"] ||
              satPalMap.lecomparo;
            const styleId = satisfyingConfig?.spiralStyle || "zigzag_vortex";
            const isHex = styleId === "neon_hexagon";
            const isTwin = styleId === "twin_balls";
            const isGrow = styleId === "gravity_grow";
            const ballSize = isGrow ? 12 + activeWordIdx * 3 : 10;

            return (
              <div
                className="relative flex h-full w-full items-center justify-center overflow-hidden bg-black"
                style={{
                  backgroundImage: `radial-gradient(circle at center, ${c1}22 0%, #040407 62%)`,
                }}
              >
                {/* Crisp Rotating Neon Arcs / Hexagons Preview */}
                <svg
                  viewBox="0 0 260 260"
                  className="absolute h-72 w-72 animate-[spin_9s_linear_infinite]"
                >
                  {[118, 102, 86, 70, 56].map((r, idx) => {
                    const col = idx % 3 === 0 ? c1 : idx % 3 === 1 ? c2 : c3;
                    if (isHex) {
                      const pts = Array.from({ length: 6 })
                        .map((_, k) => {
                          const a = (k * Math.PI) / 3 + idx * 0.14;
                          return `${130 + r * Math.cos(a)},${130 + r * Math.sin(a)}`;
                        })
                        .join(" ");
                      return (
                        <polygon
                          key={r}
                          points={pts}
                          fill="none"
                          stroke={col}
                          strokeWidth={idx === 4 ? 3.5 : 2.2}
                          strokeDasharray={`${r * 4.5} ${r * 1.4}`}
                          strokeLinecap="round"
                          opacity={0.55 + idx * 0.11}
                        />
                      );
                    }
                    return (
                      <circle
                        key={r}
                        cx="130"
                        cy="130"
                        r={r}
                        fill="none"
                        stroke={col}
                        strokeWidth={idx === 4 ? 3.6 : 2.2}
                        strokeDasharray={
                          styleId === "double_helix"
                            ? `${r * 2.1} ${r * 0.9}`
                            : `${r * 4.7} ${r * 1.5}`
                        }
                        strokeDashoffset={idx * 18}
                        strokeLinecap="round"
                        opacity={0.55 + idx * 0.11}
                      />
                    );
                  })}
                </svg>

                {/* Dark Inner Arena + Glowing Counter + Comet Ball(s) */}
                <div
                  className="relative z-10 flex h-28 w-28 items-center justify-center rounded-full bg-black/90"
                  style={{ boxShadow: `0 0 28px ${c1}44` }}
                >
                  <span
                    className="text-2xl font-black tabular-nums tracking-tight text-white"
                    style={{ textShadow: `0 0 14px ${c2}` }}
                  >
                    {Math.max(1, satisfyingCount - activeWordIdx * 17)}
                  </span>
                  <span
                    className="absolute right-3 top-6 rounded-full bg-white transition-all duration-300"
                    style={{
                      width: `${ballSize}px`,
                      height: `${ballSize}px`,
                      boxShadow: `0 0 14px 4px ${c1}`,
                    }}
                  />
                  {isTwin && (
                    <span
                      className="absolute bottom-6 left-3 h-2.5 w-2.5 rounded-full bg-white"
                      style={{ boxShadow: `0 0 14px 4px ${c2}` }}
                    />
                  )}
                </div>
                {satisfyingReveal && (
                  <div className="absolute bottom-24 z-10 text-[9px] font-bold uppercase tracking-[0.25em] text-amber-200/85">
                    → {satisfyingReveal}
                  </div>
                )}
              </div>
            );
          })() : (montageMode === "best_moments" || montageMode === "reportage_series") &&
            effectiveFraming === "blur_cinema" ? (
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
          ) : (montageMode === "best_moments" || montageMode === "reportage_series") &&
            effectiveFraming === "split_screen" ? (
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
                montageMode === "edit_core"
                  ? "scale-105 contrast-110 saturate-[0.9] sepia-[.15]"
                  : config.autoZoom
                  ? "scale-105"
                  : "scale-100"
              }`}
            />
          )}

          <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/55 via-transparent to-black/85" />

          <div className="absolute inset-x-5 top-2.5 z-20 flex items-center justify-between text-[9px] font-semibold text-white/90">
            <span>9:41</span>
            <span className="text-[8px] uppercase tracking-wider text-pulse-cyan">
              {config.targetPlatform}
            </span>
          </div>

          {showCinemaBars && (
            <>
              <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-[8.5%] bg-black" />
              <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 h-[8.5%] bg-black" />
            </>
          )}

          {montageMode === "satisfying_ball" || montageMode === "meme_pov" ? null : montageMode === "reportage_series" || montageMode === "sport_highlights" ? (
            <div className="absolute inset-x-4 top-10 z-20 flex flex-col items-center gap-1.5">
              {reportageShowPartBadge && (
                <div
                  className={`flex items-center gap-1.5 rounded-full border bg-zinc-950/90 px-3 py-0.5 text-[9px] font-black uppercase tracking-wider text-white shadow ${
                    montageMode === "sport_highlights"
                      ? sportBadgePrefix === "FOOT"
                        ? "border-emerald-400"
                        : "border-amber-400"
                      : "border-pulse-pink shadow-neonPink"
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      montageMode === "sport_highlights"
                        ? sportBadgePrefix === "FOOT"
                          ? "bg-emerald-400"
                          : "bg-amber-400"
                        : "bg-pulse-pink"
                    }`}
                  />
                  {montageMode === "sport_highlights"
                    ? `${sportBadgePrefix} • 1 / ${reportagePartCount}`
                    : `PARTIE 1 / ${reportagePartCount}`}
                </div>
              )}
              {!hideTitle && (
                <div className="line-clamp-2 rounded-xl bg-gradient-to-r from-pulse-pink to-rose-500 px-3 py-1.5 text-center text-[10px] font-black uppercase tracking-wide text-white shadow-neonPink">
                  {hookBannerLabel}
                </div>
              )}
            </div>
          ) : montageMode === "edit_core" ? (
            !hideTitle ? (
              <div className="absolute inset-x-4 top-16 z-20 flex flex-col items-center gap-1.5 text-center">
                <p className="line-clamp-2 text-[14px] font-black tracking-tight text-amber-50 drop-shadow-[0_2px_8px_rgba(0,0,0,0.95)]">
                  {hookBannerLabel}
                </p>
                <span className="text-[8px] font-semibold tracking-[0.22em] text-white/75 drop-shadow">
                  • MOMENTS VRAIS •
                </span>
                {chapterBadge && (
                  <div className="mt-1 rounded-full border border-pulse-pink/50 bg-black/65 px-2.5 py-0.5 text-[8px] font-black tracking-wider text-pulse-cyan backdrop-blur">
                    {chapterBadge}
                  </div>
                )}
              </div>
            ) : null
          ) : montageMode === "music_breakdown" ? (
            <div className="absolute inset-x-4 top-11 z-20 flex flex-col items-center gap-2 text-center">
              <div className="flex items-center gap-2">
                <span className="h-px w-5 bg-white/40" />
                <div className="rounded-full border border-white/45 bg-[#0A1328]/85 px-3 py-1 text-[9px] font-bold uppercase tracking-wider text-white backdrop-blur">
                  ♪ ARTISTE • DÉCRYPTAGE
                </div>
                <span className="h-px w-5 bg-white/40" />
              </div>
              <div className="mt-1 rounded-2xl border border-white/20 bg-black/65 px-3 py-2 text-[10px] italic text-amber-200 backdrop-blur">
                « Le sens caché derrière chaque phase »
              </div>
            </div>
          ) : (
            montageMode !== "motion_2d" && config.addHookBanner && config.titleOverlayMode !== "none" && (
              <div className="absolute inset-x-4 top-12 z-20 flex flex-col items-center gap-1.5">
                <div className="line-clamp-2 rounded-xl bg-gradient-to-r from-pulse-pink to-rose-500 px-3 py-1.5 text-center text-[10px] font-black uppercase tracking-wide text-white shadow-neonPink">
                  {hookBannerLabel}
                </div>
                {chapterBadge && (
                  <div className="rounded-full border border-pulse-cyan/60 bg-black/75 px-2.5 py-0.5 text-[8px] font-black tracking-wider text-pulse-cyan backdrop-blur">
                    {chapterBadge}
                  </div>
                )}
              </div>
            )
          )}

          {montageMode !== "motion_2d" &&
            montageMode !== "satisfying_ball" &&
            montageMode !== "meme_pov" &&
            effectiveCaptionStyle !== "none" && (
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

          {(montageMode === "reportage_series" || montageMode === "sport_highlights") && reportageShowNextCta && (
            <div className="pointer-events-none absolute inset-x-0 bottom-[4.35rem] z-20 flex justify-center">
              <span className="rounded-full border border-pulse-cyan/80 bg-zinc-950/90 px-2.5 py-0.5 text-[8px] font-black uppercase tracking-wider text-white shadow">
                {montageMode === "sport_highlights"
                  ? `ACTION 2 / ${reportagePartCount} SUR LE PROFIL ›`
                  : "SUITE EN PARTIE 2 ›"}
              </span>
            </div>
          )}

          {showFollowCta && !((montageMode === "reportage_series" || montageMode === "sport_highlights") && reportageShowNextCta) && (
            <div className="pointer-events-none absolute inset-x-0 bottom-[4.35rem] z-20 flex justify-center">
              <span className="rounded-full border border-pulse-pink/80 bg-zinc-950/90 px-2.5 py-0.5 text-[8px] font-black uppercase tracking-wider text-white shadow-neonPink">
                ABONNE-TOI {(effectiveWatermark || "@clip.rd54").trim()} ›
              </span>
            </div>
          )}

          {/* Small Bottom-Center Watermark (@clip.rd) */}
          {effectiveWatermark.trim() && (
            <div className="pointer-events-none absolute inset-x-0 bottom-14 z-20 flex justify-center">
              <span className="text-[9px] font-bold tracking-wide text-white/80 drop-shadow-[0_1px_3px_rgba(0,0,0,0.95)]">
                {effectiveWatermark}
              </span>
            </div>
          )}

          {showProgressBar && (
            <div className="pointer-events-none absolute inset-x-2 bottom-2.5 z-30 h-1 overflow-hidden rounded-full bg-white/20">
              <div
                className="h-full rounded-full bg-gradient-to-r from-pulse-pink to-rose-400 transition-all duration-500"
                style={{ width: `${35 + activeWordIdx * 24}%` }}
              />
            </div>
          )}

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

              <div className="absolute bottom-4 left-3 right-12 z-20 space-y-1 text-left">
                <p className="text-[10px] font-bold text-white">
                  {effectiveWatermark || "@clip.rd"}
                </p>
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

          <div className="pointer-events-none absolute bottom-1.5 left-1/2 h-1 w-24 -translate-x-1/2 rounded-full bg-white/55" />
        </div>
      </div>
    </div>
  );
}
