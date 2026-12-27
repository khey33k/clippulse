import { useEffect, useMemo, useState } from "react";
import {
  Bookmark,
  Disc3,
  Eye,
  Heart,
  MessageCircle,
  Music2,
  Share2,
  Volume2,
} from "lucide-react";
import { CAPTION_STYLES, extractYoutubeId, MUSIC_TRACKS } from "@/data/demoData";
import {
  BreakdownVisualTheme,
  CaptionStyle,
  ClipGenerationConfig,
  ClipVisualLook,
  CoreColorGrade,
  FramingMode,
  MemePovConfig,
  MontageMode,
  MoraleVisualStyle,
  ReportageVisualStyle,
  SatisfyingConfig,
  SportVisualStyle,
  StoryAnimationStyle,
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
  bestVisualLook?: ClipVisualLook;
  reportageVisualStyle?: ReportageVisualStyle;
  sportVisualStyle?: SportVisualStyle;
  editCoreColorGrade?: CoreColorGrade;
  storyAnimationStyle?: StoryAnimationStyle;
  moraleVisualStyle?: MoraleVisualStyle;
  breakdownVisualTheme?: BreakdownVisualTheme;
}

const DEMO_WORDS = ["CE", "MOMENT", "VA", "PERCER", "LES", "POUR TOI"];

const BREAKDOWN_BG: Record<BreakdownVisualTheme, string> = {
  auto: "radial-gradient(circle at 50% 28%, #1d3566 0%, #070a14 70%)",
  midnight_navy: "radial-gradient(circle at 50% 25%, #1d3b78 0%, #060b18 72%)",
  luxury_espresso: "radial-gradient(circle at 50% 28%, #6b441c 0%, #120b05 72%)",
  crimson_noir: "radial-gradient(circle at 50% 28%, #7f1d1d 0%, #140507 72%)",
  sunburst_gold: "radial-gradient(circle at 50% 28%, #9b6b19 0%, #141008 72%)",
  cosmic_cyan: "radial-gradient(circle at 50% 28%, #0369a1 0%, #040914 72%)",
  emerald_noir: "radial-gradient(circle at 50% 28%, #047857 0%, #04100d 72%)",
};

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
  bestVisualLook = "auto",
  reportageVisualStyle = "viral_white_card",
  sportVisualStyle = "square_cinema",
  editCoreColorGrade = "bw_impact",
  storyAnimationStyle = "cartoon_2d",
  moraleVisualStyle = "morale_cachee",
  breakdownVisualTheme = "auto",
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
    if (
      montageMode !== "meme_pov" ||
      memeConfig?.effectStyle === "classic" ||
      memeConfig?.effectStyle === "greenscreen_pov" ||
      memeConfig?.effectStyle === "letterbox_pov"
    ) {
      setMemeDropped(false);
      return;
    }
    const id = window.setInterval(() => {
      setMemeDropped((d) => !d);
    }, 2200);
    return () => window.clearInterval(id);
  }, [montageMode, memeConfig?.effectStyle]);

  const effectiveUrl = overrideYoutubeUrl ?? config.youtubeUrl;
  const youtubeId = useMemo(
    () => extractYoutubeId(effectiveUrl),
    [effectiveUrl]
  );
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
      ? "Infiltration dans un réseau secret"
      : montageMode === "sport_highlights"
      ? "COMBAT DE LA VEILLE • LE KO CHOC"
      : montageMode === "edit_core"
      ? "OMERTA"
      : montageMode === "music_breakdown"
      ? "LES SECRETS CACHÉS DE CE CLIP"
      : montageMode === "story_voiceover"
      ? "L'HISTOIRE VRAIE QUE PERSONNE CONNAÎT"
      : "ATTENDS LA FIN 🔥");

  const captionStyleMeta =
    CAPTION_STYLES.find((c) => c.id === effectiveCaptionStyle) ||
    CAPTION_STYLES[0];
  const musicMeta =
    MUSIC_TRACKS.find((m) => m.id === config.musicPreset) || MUSIC_TRACKS[0];

  const visibleTriplet = DEMO_WORDS.slice(0, 3);
  const isLightPaper =
    montageMode === "motion_2d" && moraleVisualStyle === "paper_mono";

  const imageFilterClass = useMemo(() => {
    if (montageMode === "best_moments") {
      if (bestVisualLook === "noir_bw") return "grayscale contrast-125 brightness-95";
      if (bestVisualLook === "dark_mindset") return "contrast-115 saturate-[0.82] brightness-90";
      return "";
    }
    if (montageMode === "edit_core") {
      if (editCoreColorGrade === "bw_impact") return "grayscale contrast-125 brightness-90";
      if (editCoreColorGrade === "hdr_gloss") return "contrast-125 saturate-125 brightness-105";
      if (editCoreColorGrade === "nostalgie_35mm") return "contrast-110 saturate-[0.88] sepia-[.18]";
      return "contrast-115 brightness-90";
    }
    if (montageMode === "sport_highlights") {
      if (sportVisualStyle === "vintage_film") return "sepia-[.28] contrast-115 saturate-90";
      if (sportVisualStyle === "dark_arena") return "contrast-115 brightness-95";
      return "";
    }
    if (montageMode === "story_voiceover") {
      if (storyAnimationStyle === "pixel_retro") return "contrast-150 saturate-150 hue-rotate-[-25deg] brightness-75";
      if (storyAnimationStyle === "thriller_pov") return "contrast-125 saturate-50 brightness-75";
      return "";
    }
    return "";
  }, [
    montageMode,
    bestVisualLook,
    editCoreColorGrade,
    sportVisualStyle,
    storyAnimationStyle,
  ]);

  const activeStyleTag = useMemo(() => {
    if (montageMode === "best_moments") return bestVisualLook.replace("_", " ");
    if (montageMode === "reportage_series") return reportageVisualStyle.replace(/_/g, " ");
    if (montageMode === "sport_highlights") return sportVisualStyle.replace(/_/g, " ");
    if (montageMode === "edit_core") return editCoreColorGrade.replace(/_/g, " ");
    if (montageMode === "satisfying_ball")
      return (satisfyingConfig?.spiralStyle || "stem_unlocker").replace(/_/g, " ");
    if (montageMode === "meme_pov")
      return (memeConfig?.effectStyle || "greenscreen_pov").replace(/_/g, " ");
    if (montageMode === "story_voiceover") return storyAnimationStyle.replace(/_/g, " ");
    if (montageMode === "motion_2d") return moraleVisualStyle.replace(/_/g, " ");
    return breakdownVisualTheme.replace(/_/g, " ");
  }, [
    montageMode,
    bestVisualLook,
    reportageVisualStyle,
    sportVisualStyle,
    editCoreColorGrade,
    satisfyingConfig?.spiralStyle,
    memeConfig?.effectStyle,
    storyAnimationStyle,
    moraleVisualStyle,
    breakdownVisualTheme,
  ]);

  return (
    <div className="flex flex-col items-center">
      {/* Monitor Header */}
      <div className="mb-3.5 flex w-full items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-pulse-pink" />
            <p className="text-xs font-bold tracking-tight text-white">
              Moniteur 9:16
            </p>
          </div>
          <p className="mt-0.5 truncate font-mono text-[10px] uppercase tracking-wider text-zinc-500">
            {overrideDuration
              ? `${overrideDuration}s`
              : `${config.minDuration}–${config.maxDuration}s`}{" "}
            • {activeStyleTag}
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowSafeZone((s) => !s)}
          className={`flex shrink-0 items-center gap-1 rounded-lg border px-2.5 py-1 text-[10px] font-semibold transition ${
            showSafeZone
              ? "border-white/15 bg-white/[0.08] text-white"
              : "border-white/[0.07] bg-white/[0.02] text-zinc-500 hover:text-zinc-300"
          }`}
        >
          <Eye className="h-3 w-3 text-pulse-cyan" />
          Safe Zone
        </button>
      </div>

      {/* Hardware-Refined iPhone 18 Pro Titanium Bezel */}
      <div
        className={`relative w-full ${
          compact ? "max-w-[236px]" : "max-w-[284px]"
        } rounded-[2.85rem] border-[3.5px] border-zinc-700/75 bg-[#040507] p-[7px] shadow-[0_32px_70px_-20px_rgba(0,0,0,0.95),0_0_0_1px_rgba(255,255,255,0.09),inset_0_1px_1px_rgba(255,255,255,0.18)]`}
      >
        {/* Dynamic Island */}
        <div className="pointer-events-none absolute left-1/2 top-3.5 z-30 flex h-[18px] w-[74px] -translate-x-1/2 items-center justify-end rounded-full bg-black px-2 ring-1 ring-white/[0.06]">
          <span className="h-2 w-2 rounded-full bg-[#111522] ring-1 ring-zinc-700/80" />
        </div>

        <div className="relative aspect-[9/19.5] w-full overflow-hidden rounded-[2.3rem] bg-black">
          {/* ================ MODE 1: MEME POV ================ */}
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
              memeConfig.effectStyle === "letterbox_pov"
                ? "top-14"
                : memeConfig.textPosition === "top"
                ? "top-14"
                : memeConfig.textPosition === "bottom"
                ? "bottom-28"
                : "top-1/2 -translate-y-1/2";
            const captionDisplay =
              memeConfig.captionText.trim() ||
              "ta eu le malheur de reveiller ta mere en plein milieu de la nuit";

            return (
              <div className="relative h-full w-full overflow-hidden bg-black">
                {memeConfig.effectStyle === "letterbox_pov" ? (
                  <div className="flex h-full w-full items-center justify-center bg-black px-2">
                    <div className="aspect-[4/3] w-full overflow-hidden rounded-xl ring-1 ring-white/10">
                      <img src={src1} alt="Letterbox POV" className="h-full w-full object-cover" />
                    </div>
                  </div>
                ) : memeConfig.effectStyle === "greenscreen_pov" ? (
                  <div className="relative h-full w-full">
                    <img
                      src={src1}
                      alt="Décor POV"
                      className="h-full w-full object-cover brightness-90"
                    />
                    {/* Cutout reaction silhouette preview */}
                    <div className="absolute bottom-14 left-1/2 z-10 h-36 w-28 -translate-x-1/2 overflow-hidden rounded-t-full border-2 border-white/25 bg-black/40 shadow-2xl">
                      <img
                        src={src2}
                        alt="Réaction détourée"
                        className="h-full w-full object-cover"
                      />
                    </div>
                  </div>
                ) : isDrop && memeConfig.effectStyle === "split_reaction" ? (
                  <div className="flex h-full w-full flex-col" style={rageStyle}>
                    <div className="h-1/2 w-full overflow-hidden border-b border-white/25">
                      {isVideo1 ? (
                        <video src={src1} muted loop autoPlay playsInline className="h-full w-full scale-110 object-cover" />
                      ) : (
                        <img src={src1} alt="Réaction haut" className="h-full w-full scale-110 object-cover" />
                      )}
                    </div>
                    <div className="h-1/2 w-full overflow-hidden">
                      {isVideo2 ? (
                        <video src={src2} muted loop autoPlay playsInline className="h-full w-full scale-110 object-cover" />
                      ) : (
                        <img src={src2} alt="Réaction bas" className="h-full w-full scale-110 object-cover" />
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="h-full w-full" style={rageStyle}>
                    {isDrop ? (
                      isVideo2 ? (
                        <video src={src2} muted loop autoPlay playsInline className="h-full w-full scale-110 object-cover" />
                      ) : (
                        <img src={src2} alt="Drop" className="h-full w-full scale-110 object-cover" />
                      )
                    ) : isVideo1 ? (
                      <video src={src1} muted loop autoPlay playsInline className="h-full w-full object-cover" />
                    ) : (
                      <img src={src1} alt="Setup" className="h-full w-full object-cover" />
                    )}
                  </div>
                )}

                <div
                  className={`pointer-events-none absolute inset-x-3 z-20 flex justify-center text-center ${
                    showSafeZone ? "pr-8" : ""
                  } ${posClass}`}
                >
                  {memeConfig.textStyle === "white_box" ||
                  memeConfig.effectStyle === "letterbox_pov" ? (
                    <span className="inline-block rounded-lg bg-white px-2.5 py-1.5 text-[11px] font-extrabold leading-snug text-zinc-950 shadow-lg">
                      {captionDisplay}
                    </span>
                  ) : memeConfig.textStyle === "red_pill" ? (
                    <span className="inline-block rounded-lg bg-red-600 px-2.5 py-1.5 text-[11px] font-black leading-snug text-white shadow-lg">
                      {captionDisplay}
                    </span>
                  ) : (
                    <p
                      className={`text-[12px] font-black leading-snug text-white ${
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
          })() : /* ================ MODE 2: MORALE 2D ================ */
          montageMode === "motion_2d" ? (
            moraleVisualStyle === "paper_mono" ? (
              <div className="relative h-full w-full bg-[#F4EFE6] text-zinc-900">
                <div className="absolute inset-x-4 top-12 z-20 text-center">
                  <span className="rounded-full border border-zinc-900/20 bg-zinc-900/5 px-2 py-0.5 font-mono text-[8px] font-bold uppercase tracking-widest text-zinc-600">
                    PAPER MONO INK
                  </span>
                  <p className="mt-2 text-[12px] font-extrabold leading-snug text-zinc-950">
                    L&apos;argent suit la <span className="text-rose-600 underline">discipline</span>, jamais l&apos;excuse.
                  </p>
                </div>
                <div className="absolute inset-x-0 bottom-20 top-32 flex items-center justify-center">
                  <div className="flex flex-col items-center gap-2">
                    <div className="h-9 w-9 rounded-full border-[2.5px] border-zinc-900 bg-transparent" />
                    <div className="h-14 w-12 rounded-2xl border-[2.5px] border-zinc-900 bg-rose-500/15" />
                    <div className="h-0.5 w-28 bg-zinc-900/70" />
                  </div>
                </div>
              </div>
            ) : moraleVisualStyle === "neon_grid" ? (
              <div
                className="relative h-full w-full overflow-hidden bg-[#0B0418]"
                style={{
                  backgroundImage:
                    "linear-gradient(rgba(232,121,249,0.22) 1px, transparent 1px), linear-gradient(90deg, rgba(232,121,249,0.22) 1px, transparent 1px)",
                  backgroundSize: "22px 22px",
                }}
              >
                <div className="absolute inset-x-4 top-12 z-20 text-center">
                  <p
                    className="text-[12px] font-black uppercase leading-snug text-fuchsia-200"
                    style={{ textShadow: "0 0 12px #e879f9" }}
                  >
                    NE RESTE JAMAIS DANS LE FAUX CONFORT
                  </p>
                </div>
                <div className="absolute inset-0 flex items-center justify-center">
                  <div className="h-24 w-24 rounded-full border-2 border-fuchsia-400/80 bg-fuchsia-500/10 shadow-[0_0_32px_rgba(232,121,249,0.5)]" />
                </div>
                <div className="absolute inset-x-0 bottom-0 h-28 bg-gradient-to-t from-fuchsia-950/90 to-transparent" />
              </div>
            ) : (
              <div
                className="relative h-full w-full"
                style={{
                  backgroundColor: "#261b1a",
                  backgroundImage:
                    "linear-gradient(rgba(255,255,255,0.04) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px)",
                  backgroundSize: "24px 24px",
                }}
              >
                <div className="absolute inset-x-0 bottom-24 top-16 flex items-end justify-center gap-3 px-4 pb-6">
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
                  <div className="mb-8 flex flex-col gap-1.5">
                    <span className="rounded-md bg-rose-600 px-2 py-0.5 text-center text-[7px] font-black text-white shadow">
                      CE N&apos;EST PAS GRAVE
                    </span>
                    <span className="rounded-md bg-rose-600/85 px-2 py-0.5 text-center text-[7px] font-black text-white shadow">
                      JUSTE CETTE FOIS
                    </span>
                  </div>
                </div>
                {/* Smoked Bottom Band (@moralecachee DNA) */}
                <div className="absolute inset-x-3 bottom-16 z-20 rounded-xl bg-black/75 px-3 py-2 text-center backdrop-blur-md">
                  <p className="text-[11px] font-extrabold leading-snug text-white">
                    Tu perds ta liberté quand tu dis{" "}
                    <span className="text-rose-400">« c&apos;est rien »</span>.
                  </p>
                </div>
                <div className="absolute inset-x-0 bottom-0 h-16 bg-[#3d251b]" />
              </div>
            )
          ) : /* ================ MODE 3: SATISFYING BALL ================ */
          montageMode === "satisfying_ball" ? (() => {
            const satPalMap: Record<string, [string, string, string]> = {
              lecomparo: ["#ECA22E", "#2ECEE0", "#D64092"],
              cyber_pnl: ["#2CE5DC", "#A855F7", "#FF2E5B"],
              obsidian_violet: ["#C084FC", "#F472B6", "#38BDF8"],
              ice_crimson: ["#FF2E5B", "#2CE5DC", "#FFFFFF"],
              gold_ember: ["#FFC436", "#FF662A", "#EB2D4E"],
              neon_emerald: ["#24EB98", "#26D6F2", "#F6C438"],
              rainbow_prism: ["#FF4876", "#4AEB86", "#2AD4F8"],
            };
            const [c1, c2, c3] =
              satPalMap[satisfyingConfig?.palette || "obsidian_violet"] ||
              satPalMap.obsidian_violet;
            const styleId = satisfyingConfig?.spiralStyle || "stem_unlocker";
            const isStem = styleId === "stem_unlocker";
            const isRainbow = styleId === "rainbow_evolve";
            const isHex = styleId === "neon_hexagon";
            const isTwin = styleId === "twin_balls";
            const ballSize = isRainbow || styleId === "gravity_grow" ? 13 + activeWordIdx * 3 : 10;

            return (
              <div
                className="relative flex h-full w-full items-center justify-center overflow-hidden bg-black"
                style={{
                  backgroundImage: `radial-gradient(circle at center, ${c1}24 0%, #030407 62%)`,
                }}
              >
                {isStem && (
                  <div className="absolute inset-x-3 top-11 z-20 flex justify-center gap-1">
                    {["VOIX", "MÉLODIE", "BASSE", "DROP"].map((st, idx) => (
                      <span
                        key={st}
                        className={`rounded-full px-1.5 py-0.5 font-mono text-[7px] font-bold ${
                          idx <= activeWordIdx
                            ? "bg-white text-black"
                            : "bg-white/10 text-zinc-500"
                        }`}
                      >
                        {st}
                      </span>
                    ))}
                  </div>
                )}

                <svg
                  viewBox="0 0 260 260"
                  className="absolute h-68 w-68 animate-[spin_10s_linear_infinite]"
                >
                  {[116, 98, 80, 64, 50].map((r, idx) => {
                    const rainbowCols = ["#ff3b6b", "#fbbf24", "#34d399", "#38bdf8", "#c084fc"];
                    const col = isRainbow
                      ? rainbowCols[idx]
                      : idx % 3 === 0
                      ? c1
                      : idx % 3 === 1
                      ? c2
                      : c3;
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
                          opacity={0.6 + idx * 0.1}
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
                        strokeWidth={isStem ? 4.5 : idx === 4 ? 3.4 : 2.2}
                        strokeDasharray={
                          styleId === "double_helix"
                            ? `${r * 2.1} ${r * 0.9}`
                            : `${r * 4.6} ${r * 1.6}`
                        }
                        strokeDashoffset={idx * 22}
                        strokeLinecap="round"
                        opacity={0.6 + idx * 0.09}
                      />
                    );
                  })}
                </svg>

                <div
                  className="relative z-10 flex h-24 w-24 items-center justify-center rounded-full bg-black/90"
                  style={{ boxShadow: `0 0 26px ${c1}44` }}
                >
                  <span
                    className="font-mono text-xl font-black tabular-nums tracking-tight text-white"
                    style={{ textShadow: `0 0 12px ${c2}` }}
                  >
                    {isStem
                      ? `${Math.min(5, activeWordIdx + 2)}/5`
                      : Math.max(1, satisfyingCount - activeWordIdx * 17)}
                  </span>
                  <span
                    className="absolute right-2.5 top-5 rounded-full bg-white transition-all duration-300"
                    style={{
                      width: `${ballSize}px`,
                      height: `${ballSize}px`,
                      boxShadow: `0 0 14px 4px ${isRainbow ? "#38bdf8" : c1}`,
                    }}
                  />
                  {isTwin && (
                    <span
                      className="absolute bottom-5 left-2.5 h-2.5 w-2.5 rounded-full bg-white"
                      style={{ boxShadow: `0 0 14px 4px ${c2}` }}
                    />
                  )}
                </div>

                {satisfyingReveal && (
                  <div className="absolute bottom-24 z-10 font-mono text-[9px] font-bold uppercase tracking-[0.2em] text-zinc-200/85">
                    {satisfyingReveal}
                  </div>
                )}
              </div>
            );
          })() : /* ================ MODE 4: MUSIC BREAKDOWN ================ */
          montageMode === "music_breakdown" ? (
            <div
              className="relative flex h-full w-full flex-col items-center justify-center px-4"
              style={{
                background:
                  BREAKDOWN_BG[breakdownVisualTheme] || BREAKDOWN_BG.auto,
              }}
            >
              <div className="mb-3 flex h-24 w-24 items-center justify-center rounded-full border-2 border-white/20 bg-black/70 shadow-2xl">
                <Disc3 className="h-14 w-14 animate-spin-slow text-amber-300/90" />
              </div>
              <div className="rounded-xl border border-white/20 bg-black/55 px-3 py-2 text-center backdrop-blur-md">
                <p className="font-mono text-[8px] uppercase tracking-[0.2em] text-amber-300">
                  @DECODE.RAP • SECRETS
                </p>
                <p className="mt-1 text-[11px] font-bold leading-snug text-white">
                  « La phrase cachée que 99 % des gens ont ratée »
                </p>
              </div>
            </div>
          ) : /* ================ MODE 5: SPORT SQUARE CINEMA / DARK ARENA ================ */
          montageMode === "sport_highlights" &&
            (sportVisualStyle === "square_cinema" ||
              sportVisualStyle === "dark_arena") ? (
            <div className="flex h-full w-full flex-col items-center justify-center bg-black px-2">
              <div
                className={`w-full overflow-hidden rounded-xl ring-1 ring-white/10 ${
                  sportVisualStyle === "square_cinema"
                    ? "aspect-square"
                    : "aspect-[4/5]"
                }`}
              >
                <img
                  src={previewImage}
                  alt="Sport Highlight"
                  className={`h-full w-full object-cover ${imageFilterClass}`}
                />
              </div>
            </div>
          ) : /* ================ MODE 6: REPORTAGE DARK MATTE ================ */
          montageMode === "reportage_series" &&
            reportageVisualStyle === "dark_matte_serie" ? (
            <div className="flex h-full w-full flex-col items-center justify-center bg-[#090A0D] px-2">
              <p className="mb-2 text-[11px] font-extrabold text-white">
                Partie 1 / {reportagePartCount}
              </p>
              <div className="aspect-video w-full overflow-hidden rounded-lg ring-1 ring-white/15">
                <img
                  src={previewImage}
                  alt="Reportage 16:9"
                  className="h-full w-full object-cover"
                />
              </div>
              <p className="mt-2 text-[9px] font-semibold text-zinc-400">
                Partie 2 déjà postée sur le profil ›
              </p>
            </div>
          ) : /* ================ STANDARD / BLUR / SPLIT / FULL 9:16 ================ */
          (montageMode === "best_moments" || montageMode === "reportage_series") &&
            effectiveFraming === "blur_cinema" ? (
            <>
              <img
                src={previewImage}
                alt="Fond flouté"
                className={`absolute inset-0 h-full w-full scale-125 object-cover blur-xl brightness-50 ${imageFilterClass}`}
              />
              <div className="absolute inset-0 flex items-center justify-center px-2">
                <img
                  src={previewImage}
                  alt="Cadre 16:9"
                  className={`aspect-video w-full rounded-xl object-cover shadow-2xl ring-1 ring-white/15 ${imageFilterClass}`}
                />
              </div>
            </>
          ) : (montageMode === "best_moments" || montageMode === "reportage_series") &&
            effectiveFraming === "split_screen" ? (
            <div className="flex h-full w-full flex-col">
              <div className="h-1/2 w-full overflow-hidden border-b border-white/15">
                <img src={previewImage} alt="Cadre haut" className={`h-full w-full object-cover ${imageFilterClass}`} />
              </div>
              <div className="h-1/2 w-full overflow-hidden">
                <img src={previewImage} alt="Cadre bas" className={`h-full w-full scale-125 object-cover brightness-95 ${imageFilterClass}`} />
              </div>
            </div>
          ) : (
            <img
              src={previewImage}
              alt="Aperçu 9:16"
              className={`h-full w-full object-cover transition-transform duration-1000 ${imageFilterClass} ${
                montageMode === "edit_core" || config.autoZoom
                  ? "scale-105"
                  : "scale-100"
              }`}
            />
          )}

          {/* Subtle legibility gradient */}
          {montageMode !== "motion_2d" && montageMode !== "satisfying_ball" && (
            <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/50 via-transparent to-black/80" />
          )}

          {/* iPhone Status Bar */}
          <div
            className={`absolute inset-x-4 top-2.5 z-20 flex items-center justify-between text-[9px] font-semibold ${
              isLightPaper ? "text-zinc-900/90" : "text-white/90"
            }`}
          >
            <span>9:41</span>
            <span
              className={`font-mono text-[8px] uppercase tracking-wider ${
                isLightPaper ? "text-zinc-700" : "text-white/75"
              }`}
            >
              {config.targetPlatform}
            </span>
          </div>

          {showCinemaBars && (
            <>
              <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-[8.5%] bg-black" />
              <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 h-[8.5%] bg-black" />
            </>
          )}

          {/* Story Pixel Retro HUD */}
          {montageMode === "story_voiceover" && storyAnimationStyle === "pixel_retro" && (
            <div className="absolute inset-x-3 top-10 z-20 flex items-center justify-between rounded-md border border-red-500/60 bg-black/85 px-2 py-1 font-mono text-[8px] font-bold text-red-400">
              <span>HISTOIRE VRAIE N°01</span>
              <span>● REC</span>
            </div>
          )}

          {/* Top Hook / Card Overlays */}
          {montageMode === "satisfying_ball" ||
          montageMode === "meme_pov" ||
          montageMode === "music_breakdown" ||
          montageMode === "motion_2d" ? null : montageMode === "reportage_series" ? (
            reportageVisualStyle !== "dark_matte_serie" && (
              <div className="absolute inset-x-4 top-10 z-20 flex flex-col items-center gap-1.5">
                {reportageVisualStyle === "viral_white_card" ? (
                  !hideTitle && (
                    <div className="rounded-xl bg-white px-3 py-1.5 text-center text-[10px] font-extrabold leading-tight text-zinc-950 shadow-xl">
                      {hookBannerLabel}{" "}
                      {reportageShowPartBadge && (
                        <span className="text-rose-600">(Partie 1)</span>
                      )}
                    </div>
                  )
                ) : (
                  <>
                    {reportageShowPartBadge && (
                      <div className="rounded-full border border-white/20 bg-black/80 px-2.5 py-0.5 font-mono text-[8px] font-bold uppercase tracking-wider text-white">
                        PARTIE 1 / {reportagePartCount}
                      </div>
                    )}
                    {!hideTitle && (
                      <div className="line-clamp-2 rounded-xl bg-white/95 px-3 py-1.5 text-center text-[10px] font-extrabold text-zinc-950 shadow-lg">
                        {hookBannerLabel}
                      </div>
                    )}
                  </>
                )}
              </div>
            )
          ) : montageMode === "sport_highlights" ? (
            <div className="absolute inset-x-4 top-10 z-20 flex flex-col items-center gap-1.5">
              {reportageShowPartBadge && (
                <div className="rounded-full border border-amber-400/70 bg-black/85 px-2.5 py-0.5 font-mono text-[8px] font-bold uppercase tracking-wider text-amber-300">
                  {sportBadgePrefix} • 1/{reportagePartCount}
                </div>
              )}
              {!hideTitle && (
                <div className="line-clamp-2 rounded-xl bg-black/75 px-3 py-1 text-center text-[10px] font-black uppercase tracking-wide text-white ring-1 ring-white/20 backdrop-blur">
                  {hookBannerLabel}
                </div>
              )}
            </div>
          ) : montageMode === "edit_core" ? (
            !hideTitle ? (
              <div className="absolute inset-x-3 top-1/2 z-20 -translate-y-1/2 text-center">
                <p
                  className={`line-clamp-2 text-[20px] font-black uppercase tracking-tight ${
                    editCoreColorGrade === "bw_impact"
                      ? "text-[#FF3B5C]"
                      : "text-amber-50"
                  }`}
                  style={{ textShadow: "0 4px 16px rgba(0,0,0,0.9)" }}
                >
                  {hookBannerLabel}
                </p>
              </div>
            ) : null
          ) : (
            config.addHookBanner &&
            config.titleOverlayMode !== "none" && (
              <div className="absolute inset-x-4 top-11 z-20 flex justify-center">
                {bestVisualLook === "podcast_card" ? (
                  <div className="line-clamp-2 rounded-xl bg-white px-3 py-1.5 text-center text-[10px] font-extrabold text-zinc-950 shadow-xl">
                    {hookBannerLabel}
                  </div>
                ) : (
                  <div className="line-clamp-2 rounded-xl bg-pulse-pink px-3 py-1.5 text-center text-[10px] font-extrabold uppercase tracking-wide text-white shadow-neonPink">
                    {hookBannerLabel}
                  </div>
                )}
              </div>
            )
          )}

          {/* Animated Word-by-Word Captions */}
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

          {/* Next Part / Follow CTA */}
          {(montageMode === "reportage_series" ||
            montageMode === "sport_highlights") &&
            reportageShowNextCta && (
              <div className="pointer-events-none absolute inset-x-0 bottom-[4.35rem] z-20 flex justify-center">
                <span className="rounded-full border border-white/25 bg-black/85 px-2.5 py-0.5 text-[8px] font-bold uppercase tracking-wider text-white">
                  {montageMode === "sport_highlights"
                    ? `ACTION 2 / ${reportagePartCount} SUR LE PROFIL ›`
                    : "SUITE EN PARTIE 2 ›"}
                </span>
              </div>
            )}

          {showFollowCta &&
            !(
              (montageMode === "reportage_series" ||
                montageMode === "sport_highlights") &&
              reportageShowNextCta
            ) && (
              <div className="pointer-events-none absolute inset-x-0 bottom-[4.35rem] z-20 flex justify-center">
                <span className="rounded-full border border-pulse-pink/70 bg-black/85 px-2.5 py-0.5 text-[8px] font-bold uppercase tracking-wider text-white">
                  ABONNE-TOI {(effectiveWatermark || "@clip.rd54").trim()} ›
                </span>
              </div>
            )}

          {/* Bottom-Center Watermark */}
          {effectiveWatermark.trim() && (
            <div
              className={`pointer-events-none absolute inset-x-0 z-20 flex justify-center ${
                showSafeZone ? "bottom-[4.85rem]" : "bottom-12"
              }`}
            >
              <span
                className={`text-[9px] font-bold tracking-wide ${
                  isLightPaper
                    ? "text-zinc-900/75"
                    : "text-white/80 drop-shadow-[0_1px_3px_rgba(0,0,0,0.95)]"
                }`}
              >
                {effectiveWatermark}
              </span>
            </div>
          )}

          {showProgressBar && (
            <div className="pointer-events-none absolute inset-x-2 bottom-2.5 z-30 h-1 overflow-hidden rounded-full bg-white/20">
              <div
                className="h-full rounded-full bg-pulse-pink transition-all duration-500"
                style={{ width: `${35 + activeWordIdx * 24}%` }}
              />
            </div>
          )}

          {/* TikTok Safe Zone Overlay */}
          {showSafeZone && (
            <>
              <div
                className={`absolute bottom-20 right-2.5 z-20 flex flex-col items-center gap-3 ${
                  isLightPaper ? "text-zinc-800" : "text-white/90"
                }`}
              >
                <div className="flex flex-col items-center">
                  <Heart className="h-[18px] w-[18px] fill-pulse-pink text-pulse-pink drop-shadow-sm" />
                  <span className="mt-0.5 text-[8px] font-bold">48.2K</span>
                </div>
                <div className="flex flex-col items-center">
                  <MessageCircle className="h-[18px] w-[18px]" />
                  <span className="mt-0.5 text-[8px] font-bold">1.2K</span>
                </div>
                <div className="flex flex-col items-center">
                  <Bookmark className="h-[18px] w-[18px] fill-amber-400 text-amber-400 drop-shadow-sm" />
                  <span className="mt-0.5 text-[8px] font-bold">9.4K</span>
                </div>
                <div className="flex flex-col items-center">
                  <Share2 className="h-[18px] w-[18px]" />
                  <span className="mt-0.5 text-[8px] font-bold">3.1K</span>
                </div>
                {config.musicPreset !== "none" && (
                  <div className="animate-spin-slow mt-1 flex h-6 w-6 items-center justify-center rounded-full border-2 border-zinc-700 bg-zinc-900">
                    <Music2 className="h-2.5 w-2.5 text-white" />
                  </div>
                )}
              </div>

              <div className="absolute bottom-4 left-3 right-12 z-20 space-y-1 text-left">
                <p
                  className={`text-[10px] font-bold ${
                    isLightPaper ? "text-zinc-900" : "text-white"
                  }`}
                >
                  {effectiveWatermark || "@clip.rd"}
                </p>
                <p
                  className={`line-clamp-1 text-[9px] ${
                    isLightPaper ? "text-zinc-700" : "text-white/80"
                  }`}
                >
                  Le moment qui change tout 🔥 #pourtoi #fyp
                </p>
                <div className="flex items-center gap-1.5 pt-0.5">
                  {config.musicPreset !== "none" ? (
                    <>
                      <div className="flex h-3 items-end gap-[2px]">
                        <span className="eq-bar-1 h-full w-[2px] origin-bottom rounded-full bg-pulse-cyan" />
                        <span className="eq-bar-2 h-full w-[2px] origin-bottom rounded-full bg-pulse-pink" />
                        <span
                          className={`eq-bar-3 h-full w-[2px] origin-bottom rounded-full ${
                            isLightPaper ? "bg-zinc-900" : "bg-white"
                          }`}
                        />
                      </div>
                      <span
                        className={`truncate text-[9px] font-semibold ${
                          isLightPaper ? "text-zinc-800" : "text-zinc-200"
                        }`}
                      >
                        {musicMeta.name} ({Math.round(config.musicVolume * 100)}%)
                      </span>
                    </>
                  ) : (
                    <span
                      className={`flex items-center gap-1 text-[9px] ${
                        isLightPaper ? "text-zinc-600" : "text-zinc-400"
                      }`}
                    >
                      <Volume2 className="h-2.5 w-2.5" /> Son original voix pure
                    </span>
                  )}
                </div>
              </div>
            </>
          )}

          {/* Home indicator */}
          <div
            className={`pointer-events-none absolute bottom-1.5 left-1/2 h-1 w-24 -translate-x-1/2 rounded-full ${
              isLightPaper ? "bg-zinc-900/35" : "bg-white/50"
            }`}
          />
        </div>
      </div>
    </div>
  );
}
