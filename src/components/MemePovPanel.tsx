import { useRef, useState } from "react";
import {
  AtSign,
  Flame,
  ImagePlus,
  Laugh,
  Loader2,
  Music2,
  Sparkles,
  Trash2,
  Upload,
  Video,
  Volume2,
  Wand2,
  Youtube,
  Zap,
} from "lucide-react";
import { autoFindMemeMedia, fetchMemeIdeas, uploadMemeMedia } from "@/lib/api";
import {
  MemeEffectStyle,
  MemeIdea,
  MemePovConfig,
  MemeTextPosition,
  MemeTextStyle,
  MusicPreset,
} from "@/types/clip";

interface MemePovPanelProps {
  config: MemePovConfig;
  onChange: (next: MemePovConfig) => void;
  isBackendOnline: boolean;
  onNotify?: (msg: string) => void;
}

const EFFECT_STYLES: Array<{
  id: MemeEffectStyle;
  label: string;
  desc: string;
  badge?: string;
}> = [
  {
    id: "greenscreen_pov",
    label: "Décor + Réaction Détourée",
    desc: "Décor plein écran + perso réaction détouré en bas (@_le.fab_)",
    badge: "Viral 🔥",
  },
  {
    id: "letterbox_pov",
    label: "Cadre Noir + Boîte Blanche",
    desc: "Clip centré sur noir pur + carte blanche haut (@chictik58)",
    badge: "Classique",
  },
  {
    id: "drop_rage",
    label: "Drop Rage Rouge",
    desc: "Calme → Flash + Shake + Filtre Rouge",
    badge: "Rage",
  },
  {
    id: "split_reaction",
    label: "Split 2 Réactions",
    desc: "Plein écran → Haut + Bas au Drop",
    badge: "Top",
  },
  {
    id: "flash_shake",
    label: "Flash + Shake",
    desc: "Transition choc propre (sans rouge)",
  },
  {
    id: "classic",
    label: "Classique 1 Plan",
    desc: "Zoom fluide sur photo ou vidéo",
  },
];

const TEXT_STYLES: Array<{ id: MemeTextStyle; label: string; desc: string }> = [
  { id: "tiktok_classic", label: "TikTok Classic", desc: "Blanc + contour noir" },
  { id: "white_box", label: "Boîte Blanche", desc: "Carte TikTok blanche" },
  { id: "red_pill", label: "Badge Rouge POV", desc: "Cartouche rouge choc" },
  { id: "impact", label: "Impact Mème", desc: "MAJUSCULES CHOC" },
];

const TEXT_POSITIONS: Array<{ id: MemeTextPosition; label: string }> = [
  { id: "center", label: "Milieu (Recommandé)" },
  { id: "top", label: "Haut" },
  { id: "bottom", label: "Bas" },
];

const IDEA_CATEGORIES = [
  { id: "all", label: "Aléatoire" },
  { id: "travail", label: "Travail / Bureau" },
  { id: "parents", label: "Parents" },
  { id: "ecole", label: "École" },
  { id: "potes", label: "Potes" },
  { id: "foot", label: "Foot" },
  { id: "nuit", label: "3h du mat" },
];

const MUSIC_OPTIONS: Array<{ id: MusicPreset; label: string }> = [
  { id: "none", label: "Son Original Clip 🔥" },
  { id: "phonk_drive", label: "Phonk Drop" },
  { id: "suspense_story", label: "Suspense" },
  { id: "luxury_trap", label: "Trap / Drill" },
  { id: "hype_electro", label: "Électro Choc" },
  { id: "lofi_podcast", label: "Lofi Chill" },
];

export function MemePovPanel({
  config,
  onChange,
  isBackendOnline,
  onNotify,
}: MemePovPanelProps) {
  const [ideas, setIdeas] = useState<MemeIdea[]>([
    {
      category: "parents",
      caption:
        "ta eu le malheur de reveiller ta mere en plein milieu de la nuit",
      hook: "POV : TU RÉVEILLES TA MÈRE",
      style: "split_reaction",
    },
    {
      category: "parents",
      caption:
        "quand ta mere rentre et que tas oublie de sortir le poulet du congelateur",
      hook: "LE POULET DU CONGÉLATEUR 💀",
      style: "drop_rage",
    },
    {
      category: "ecole",
      caption:
        "quand le prof dit rangez vos affaires on fait un petit controle surprise",
      hook: "CONTRÔLE SURPRISE 💀",
      style: "drop_rage",
    },
    {
      category: "foot",
      caption:
        "quand ton equipe prend un but a la 94e minute sur un contre",
      hook: "BUT À LA 94E MINUTE 💀",
      style: "drop_rage",
    },
  ]);
  const [loadingIdeas, setLoadingIdeas] = useState(false);
  const [findingAutoMedia, setFindingAutoMedia] = useState(false);
  const [ideaCat, setIdeaCat] = useState("all");
  const [uploadingSlot, setUploadingSlot] = useState<1 | 2 | null>(null);
  const [slot1Mode, setSlot1Mode] = useState<"upload" | "youtube">("upload");
  const [slot2Mode, setSlot2Mode] = useState<"upload" | "youtube">("upload");

  const fileInput1Ref = useRef<HTMLInputElement | null>(null);
  const fileInput2Ref = useRef<HTMLInputElement | null>(null);

  const handleLoadIdeas = async (cat: string) => {
    setIdeaCat(cat);
    setLoadingIdeas(true);
    try {
      const res = await fetchMemeIdeas(cat);
      if (res.length > 0) setIdeas(res);
    } finally {
      setLoadingIdeas(false);
    }
  };

  const handleAutoFindMedia = async (
    overrideCaption?: string,
    overrideKind?: "image" | "video",
    overrideStyle?: MemeEffectStyle
  ) => {
    const caption = (overrideCaption ?? config.captionText).trim();
    if (!caption) {
      onNotify?.("Écris d'abord ta phrase drôle !");
      return;
    }
    if (!isBackendOnline) {
      onNotify?.("Connecte le moteur backend local pour la recherche auto IA.");
      return;
    }
    const kind = overrideKind ?? config.autoMediaKind;
    const style = overrideStyle ?? config.effectStyle;
    setFindingAutoMedia(true);
    try {
      const found = await autoFindMemeMedia({
        captionText: caption,
        preferKind: kind,
        effectStyle: style,
      });
      onChange({
        ...config,
        captionText: caption,
        autoFindMedia: true,
        autoMediaKind: kind,
        effectStyle: style,
        media1Id: found.media1?.id ?? config.media1Id,
        media1Name: found.media1
          ? `IA Auto (${found.media1.query})`
          : config.media1Name,
        media1Kind: found.media1?.kind ?? config.media1Kind,
        media1PreviewUrl: found.media1?.previewUrl ?? config.media1PreviewUrl,
        media2Id: found.media2?.id ?? "",
        media2Name: found.media2 ? `IA Auto (${found.media2.query})` : "",
        media2Kind: found.media2?.kind ?? "",
        media2PreviewUrl: found.media2?.previewUrl ?? "",
      });
      onNotify?.(
        found.media2
          ? `2 ${kind === "video" ? "vidéos" : "photos"} de réaction trouvées par l'IA !`
          : `Visuel de réaction trouvé par l'IA !`
      );
    } catch (err) {
      onNotify?.(
        err instanceof Error
          ? err.message
          : "Impossible de trouver un média automatiquement."
      );
    } finally {
      setFindingAutoMedia(false);
    }
  };

  const handleUploadSlot = async (slot: 1 | 2, file: File) => {
    const localUrl = URL.createObjectURL(file);
    const localKind: "image" | "video" = file.type.startsWith("video/")
      ? "video"
      : "image";

    if (!isBackendOnline) {
      if (slot === 1) {
        onChange({
          ...config,
          media1Id: "demo-local-1",
          media1Name: file.name,
          media1Kind: localKind,
          media1PreviewUrl: localUrl,
        });
      } else {
        onChange({
          ...config,
          media2Id: "demo-local-2",
          media2Name: file.name,
          media2Kind: localKind,
          media2PreviewUrl: localUrl,
        });
      }
      onNotify?.(`Média ${slot} chargé dans l'aperçu !`);
      return;
    }

    setUploadingSlot(slot);
    try {
      const uploaded = await uploadMemeMedia(file);
      if (slot === 1) {
        onChange({
          ...config,
          media1Id: uploaded.id,
          media1Name: uploaded.filename,
          media1Kind: uploaded.kind,
          media1PreviewUrl: localUrl,
        });
      } else {
        onChange({
          ...config,
          media2Id: uploaded.id,
          media2Name: uploaded.filename,
          media2Kind: uploaded.kind,
          media2PreviewUrl: localUrl,
        });
      }
      onNotify?.(
        `Média ${slot} prêt (${uploaded.kind === "video" ? "Vidéo" : "Photo"} • ${uploaded.sizeMb} Mo)`
      );
    } catch (err) {
      onNotify?.(
        err instanceof Error ? err.message : "Impossible d'envoyer le média."
      );
    } finally {
      setUploadingSlot(null);
    }
  };

  const clearSlot = (slot: 1 | 2) => {
    if (slot === 1) {
      onChange({
        ...config,
        media1Id: "",
        media1Name: "",
        media1Kind: "",
        media1PreviewUrl: "",
        youtubeUrl1: "",
      });
    } else {
      onChange({
        ...config,
        media2Id: "",
        media2Name: "",
        media2Kind: "",
        media2PreviewUrl: "",
        youtubeUrl2: "",
      });
    }
  };

  return (
    <div className="space-y-4">
      {/* 1. Phrase Drôle / Situation POV */}
      <section className="studio-card space-y-3.5 rounded-3xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-gradient-to-tr from-amber-400/25 to-pulse-pink/25 text-amber-300 ring-1 ring-amber-400/30">
              <Laugh className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-black text-white">
                1. Ta phrase drôle / Situation POV
              </h3>
              <p className="text-[11px] text-zinc-400">
                Texte blanc contour noir façon TikTok — écris ta vanne ou clique une idée IA
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={loadingIdeas}
            onClick={() => handleLoadIdeas(ideaCat)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-amber-400/35 bg-amber-400/10 px-3 py-1.5 text-[11px] font-bold text-amber-200 transition hover:bg-amber-400/20 disabled:opacity-50"
          >
            {loadingIdeas ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Sparkles className="h-3.5 w-3.5" />
            )}
            Idées drôles IA
          </button>
        </div>

        <textarea
          rows={2}
          value={config.captionText}
          onChange={(e) =>
            onChange({ ...config, captionText: e.target.value })
          }
          placeholder="Ex : ta eu le malheur de reveiller ta mere en plein milieu de la nuit"
          className="w-full rounded-2xl border border-white/15 bg-black/50 px-3.5 py-2.5 text-sm font-semibold text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
        />

        {/* Category Pills + Quick Ideas */}
        <div className="space-y-2">
          <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto">
            {IDEA_CATEGORIES.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => handleLoadIdeas(c.id)}
                className={`shrink-0 rounded-full border px-2.5 py-1 text-[10px] font-bold transition ${
                  ideaCat === c.id
                    ? "border-pulse-cyan/60 bg-pulse-cyan/15 text-pulse-cyan"
                    : "border-white/10 bg-white/[0.03] text-zinc-400 hover:text-white"
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {ideas.slice(0, 4).map((idea, idx) => (
              <button
                key={`${idea.caption}-${idx}`}
                type="button"
                onClick={() =>
                  onChange({
                    ...config,
                    captionText: idea.caption,
                    effectStyle: idea.style,
                  })
                }
                className="rounded-xl border border-white/[0.08] bg-black/35 px-3 py-2 text-left text-[11px] leading-snug text-zinc-300 transition hover:border-pulse-pink/45 hover:bg-pulse-pink/[0.07] hover:text-white"
              >
                « {idea.caption} »
              </button>
            ))}
          </div>
        </div>

        {/* Text Style & Position */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-[11px] font-bold text-zinc-400">
              Style du texte
            </label>
            <div className="grid grid-cols-3 gap-1.5">
              {TEXT_STYLES.map((st) => (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => onChange({ ...config, textStyle: st.id })}
                  className={`rounded-xl border px-2 py-2 text-center transition ${
                    config.textStyle === st.id
                      ? "border-pulse-cyan bg-pulse-cyan/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:text-white"
                  }`}
                >
                  <p className="text-[11px] font-extrabold">{st.label}</p>
                  <p className="text-[9px] opacity-75">{st.desc}</p>
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-[11px] font-bold text-zinc-400">
              Position sur l&apos;écran
            </label>
            <div className="grid grid-cols-3 gap-1.5">
              {TEXT_POSITIONS.map((pos) => (
                <button
                  key={pos.id}
                  type="button"
                  onClick={() => onChange({ ...config, textPosition: pos.id })}
                  className={`rounded-xl border px-2 py-2.5 text-[11px] font-bold transition ${
                    config.textPosition === pos.id
                      ? "border-pulse-pink bg-pulse-pink/15 text-white"
                      : "border-white/10 bg-black/35 text-zinc-400 hover:text-white"
                  }`}
                >
                  {pos.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* 2. Photo(s) ou Vidéo(s) de la situation */}
      <section className="studio-card space-y-3.5 rounded-3xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-cyan/15 text-pulse-cyan ring-1 ring-pulse-cyan/25">
              <ImagePlus className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-black text-white">
                2. Photo(s) ou Vidéo(s) de réaction
              </h3>
              <p className="text-[11px] text-zinc-400">
                L&apos;IA les trouve automatiquement pour ta phrase — ou importe les tiennes
              </p>
            </div>
          </div>
        </div>

        {/* 1-Click AI Auto-Finder Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-2xl border border-pulse-cyan/35 bg-gradient-to-r from-pulse-cyan/10 via-pulse-violet/10 to-pulse-pink/10 p-3">
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-1.5 text-xs font-black text-white">
              <Sparkles className="h-3.5 w-3.5 text-pulse-cyan" />
              Recherche Auto IA selon ta phrase
            </p>
            <p className="text-[10px] text-zinc-300">
              {config.media1Id
                ? "Pas convaincu ? Relance pour piocher d'autres réactions."
                : "Même sans rien importer, l'IA choisira automatiquement les visuels au clic sur Créer."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <div className="flex rounded-xl border border-white/15 bg-black/50 p-0.5 text-[10px]">
              <button
                type="button"
                onClick={() =>
                  onChange({ ...config, autoMediaKind: "image", autoFindMedia: true })
                }
                className={`rounded-lg px-2.5 py-1 font-bold transition ${
                  config.autoMediaKind === "image"
                    ? "bg-pulse-cyan text-black"
                    : "text-zinc-300 hover:text-white"
                }`}
              >
                Photos
              </button>
              <button
                type="button"
                onClick={() =>
                  onChange({ ...config, autoMediaKind: "video", autoFindMedia: true })
                }
                className={`rounded-lg px-2.5 py-1 font-bold transition ${
                  config.autoMediaKind === "video"
                    ? "bg-pulse-pink text-white"
                    : "text-zinc-300 hover:text-white"
                }`}
              >
                Vidéos YT
              </button>
            </div>
            <button
              type="button"
              disabled={findingAutoMedia || !config.captionText.trim()}
              onClick={() => handleAutoFindMedia()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3 py-1.5 text-[11px] font-black text-black shadow transition hover:bg-pulse-cyan disabled:opacity-50"
            >
              {findingAutoMedia ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {findingAutoMedia
                ? "Recherche..."
                : config.media1Id
                ? "Changer (IA)"
                : "Trouver (IA)"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {/* SLOT 1: Avant / Principal */}
          <div className="space-y-2.5 rounded-2xl border border-white/10 bg-black/40 p-3.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-extrabold text-white">
                Média 1 (Avant / Principal) *
              </span>
              <div className="flex rounded-lg border border-white/10 bg-black/50 p-0.5 text-[10px]">
                <button
                  type="button"
                  onClick={() => setSlot1Mode("upload")}
                  className={`rounded-md px-2 py-0.5 font-bold ${
                    slot1Mode === "upload"
                      ? "bg-pulse-cyan text-black"
                      : "text-zinc-400"
                  }`}
                >
                  Photo/Vidéo
                </button>
                <button
                  type="button"
                  onClick={() => setSlot1Mode("youtube")}
                  className={`rounded-md px-2 py-0.5 font-bold ${
                    slot1Mode === "youtube"
                      ? "bg-red-500 text-white"
                      : "text-zinc-400"
                  }`}
                >
                  YouTube
                </button>
              </div>
            </div>

            {slot1Mode === "upload" ? (
              <>
                <input
                  ref={fileInput1Ref}
                  type="file"
                  accept="image/*,video/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void handleUploadSlot(1, f);
                    e.target.value = "";
                  }}
                />
                {config.media1PreviewUrl ? (
                  <div className="relative overflow-hidden rounded-xl border border-pulse-cyan/40 bg-black">
                    {config.media1Kind === "video" ? (
                      <video
                        src={config.media1PreviewUrl}
                        muted
                        loop
                        autoPlay
                        playsInline
                        className="h-32 w-full object-cover"
                      />
                    ) : (
                      <img
                        src={config.media1PreviewUrl}
                        alt="Média 1"
                        className="h-32 w-full object-cover"
                      />
                    )}
                    <div className="flex items-center justify-between bg-black/80 px-2.5 py-1.5 text-[10px]">
                      <span className="truncate font-bold text-white">
                        {config.media1Name}
                      </span>
                      <button
                        type="button"
                        onClick={() => clearSlot(1)}
                        className="text-red-400 hover:text-red-300"
                        aria-label="Retirer média 1"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ) : (
                  <button
                    type="button"
                    disabled={uploadingSlot === 1}
                    onClick={() => fileInput1Ref.current?.click()}
                    className="flex h-32 w-full flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/20 bg-white/[0.02] text-zinc-300 transition hover:border-pulse-cyan/60 hover:bg-pulse-cyan/5"
                  >
                    {uploadingSlot === 1 ? (
                      <Loader2 className="h-5 w-5 animate-spin text-pulse-cyan" />
                    ) : (
                      <Upload className="h-5 w-5 text-pulse-cyan" />
                    )}
                    <span className="text-xs font-bold">
                      Choisir une photo ou vidéo
                    </span>
                    <span className="text-[10px] text-zinc-500">
                      JPG, PNG, WEBP, MP4, MOV
                    </span>
                  </button>
                )}
              </>
            ) : (
              <div className="space-y-2">
                <div className="flex items-center gap-2 rounded-xl border border-white/15 bg-black/55 px-2.5 py-2">
                  <Youtube className="h-4 w-4 shrink-0 text-red-500" />
                  <input
                    type="url"
                    value={config.youtubeUrl1}
                    onChange={(e) =>
                      onChange({ ...config, youtubeUrl1: e.target.value })
                    }
                    placeholder="https://youtu.be/..."
                    className="w-full bg-transparent text-xs text-white placeholder:text-zinc-500 focus:outline-none"
                  />
                </div>
                <div className="flex items-center justify-between text-[10px] text-zinc-400">
                  <span>Commencer à (secondes)</span>
                  <input
                    type="number"
                    min={0}
                    max={7200}
                    value={config.youtubeStart1}
                    onChange={(e) =>
                      onChange({
                        ...config,
                        youtubeStart1: Number(e.target.value) || 0,
                      })
                    }
                    className="w-20 rounded-lg border border-white/10 bg-black/60 px-2 py-1 text-center text-xs text-white"
                  />
                </div>
              </div>
            )}
          </div>

          {/* SLOT 2: Drop / 2ème Réaction (Optionnel) */}
          <div className="space-y-2.5 rounded-2xl border border-white/10 bg-black/40 p-3.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-extrabold text-white">
                Média 2 (Au Drop / Split)
              </span>
              <div className="flex rounded-lg border border-white/10 bg-black/50 p-0.5 text-[10px]">
                <button
                  type="button"
                  onClick={() => setSlot2Mode("upload")}
                  className={`rounded-md px-2 py-0.5 font-bold ${
                    slot2Mode === "upload"
                      ? "bg-pulse-pink text-white"
                      : "text-zinc-400"
                  }`}
                >
                  Photo/Vidéo
                </button>
                <button
                  type="button"
                  onClick={() => setSlot2Mode("youtube")}
                  className={`rounded-md px-2 py-0.5 font-bold ${
                    slot2Mode === "youtube"
                      ? "bg-red-500 text-white"
                      : "text-zinc-400"
                  }`}
                >
                  YouTube
                </button>
              </div>
            </div>

            {slot2Mode === "upload" ? (
              <>
                <input
                  ref={fileInput2Ref}
                  type="file"
                  accept="image/*,video/*"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void handleUploadSlot(2, f);
                    e.target.value = "";
                  }}
                />
                {config.media2PreviewUrl ? (
                  <div className="relative overflow-hidden rounded-xl border border-pulse-pink/40 bg-black">
                    {config.media2Kind === "video" ? (
                      <video
                        src={config.media2PreviewUrl}
                        muted
                        loop
                        autoPlay
                        playsInline
                        className="h-32 w-full object-cover"
                      />
                    ) : (
                      <img
                        src={config.media2PreviewUrl}
                        alt="Média 2"
                        className="h-32 w-full object-cover"
                      />
                    )}
                    <div className="flex items-center justify-between bg-black/80 px-2.5 py-1.5 text-[10px]">
                      <span className="truncate font-bold text-white">
                        {config.media2Name}
                      </span>
                      <button
                        type="button"
                        onClick={() => clearSlot(2)}
                        className="text-red-400 hover:text-red-300"
                        aria-label="Retirer média 2"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ) : (
                  <button
                    type="button"
                    disabled={uploadingSlot === 2}
                    onClick={() => fileInput2Ref.current?.click()}
                    className="flex h-32 w-full flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/15 bg-white/[0.02] text-zinc-400 transition hover:border-pulse-pink/60 hover:bg-pulse-pink/5 hover:text-zinc-200"
                  >
                    {uploadingSlot === 2 ? (
                      <Loader2 className="h-5 w-5 animate-spin text-pulse-pink" />
                    ) : (
                      <Video className="h-5 w-5 text-pulse-pink" />
                    )}
                    <span className="text-xs font-bold">
                      2e photo/vidéo (optionnel)
                    </span>
                    <span className="text-[10px] text-zinc-500">
                      Pour le Switch ou Split-Screen au Drop
                    </span>
                  </button>
                )}
              </>
            ) : (
              <div className="space-y-2">
                <div className="flex items-center gap-2 rounded-xl border border-white/15 bg-black/55 px-2.5 py-2">
                  <Youtube className="h-4 w-4 shrink-0 text-red-500" />
                  <input
                    type="url"
                    value={config.youtubeUrl2}
                    onChange={(e) =>
                      onChange({ ...config, youtubeUrl2: e.target.value })
                    }
                    placeholder="https://youtu.be/... (optionnel)"
                    className="w-full bg-transparent text-xs text-white placeholder:text-zinc-500 focus:outline-none"
                  />
                </div>
                <div className="flex items-center justify-between text-[10px] text-zinc-400">
                  <span>Commencer à (secondes)</span>
                  <input
                    type="number"
                    min={0}
                    max={7200}
                    value={config.youtubeStart2}
                    onChange={(e) =>
                      onChange({
                        ...config,
                        youtubeStart2: Number(e.target.value) || 0,
                      })
                    }
                    className="w-20 rounded-lg border border-white/10 bg-black/60 px-2 py-1 text-center text-xs text-white"
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* 3. Style de Montage, Effet Drop Rage & Durée */}
      <section className="studio-card space-y-4 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-pink/15 text-pulse-pink ring-1 ring-pulse-pink/25">
            <Wand2 className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-black text-white">
              3. Effet Drop &amp; Rythme Mème
            </h3>
            <p className="text-[11px] text-zinc-400">
              Reproduit le switch choc + filtre rouge saturé + Vine Boom
            </p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {EFFECT_STYLES.map((ef) => {
            const active = config.effectStyle === ef.id;
            return (
              <button
                key={ef.id}
                type="button"
                onClick={() => onChange({ ...config, effectStyle: ef.id })}
                className={`relative rounded-2xl border p-3 text-left transition ${
                  active
                    ? "border-pulse-pink bg-pulse-pink/15 text-white shadow-[0_0_20px_rgba(254,44,85,0.18)]"
                    : "border-white/10 bg-black/35 text-zinc-400 hover:border-white/20 hover:text-zinc-200"
                }`}
              >
                {ef.badge && (
                  <span className="absolute right-2 top-2 rounded-full bg-pulse-pink px-1.5 py-0.5 text-[8px] font-black uppercase text-white">
                    {ef.badge}
                  </span>
                )}
                <p className="pr-8 text-xs font-extrabold text-white">
                  {ef.label}
                </p>
                <p className="mt-0.5 text-[10px] leading-snug text-zinc-400">
                  {ef.desc}
                </p>
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="text-zinc-400">Durée du mème</span>
              <span className="font-black tabular-nums text-pulse-cyan">
                {config.targetDuration}s
              </span>
            </div>
            <div className="grid grid-cols-5 gap-1.5">
              {[6, 8, 10, 12, 15].map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => onChange({ ...config, targetDuration: d })}
                  className={`rounded-xl py-1.5 text-xs font-bold transition ${
                    config.targetDuration === d
                      ? "bg-white text-black shadow"
                      : "bg-white/[0.06] text-zinc-400 hover:text-white"
                  }`}
                >
                  {d}s
                </button>
              ))}
            </div>
          </div>

          {config.effectStyle !== "classic" && (
            <div className="rounded-2xl border border-white/[0.08] bg-black/35 p-3">
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="text-zinc-400">Moment du Drop</span>
                <span className="font-black tabular-nums text-pulse-pink">
                  {(config.targetDuration * config.dropRatio).toFixed(1)}s
                </span>
              </div>
              <input
                type="range"
                min={0.25}
                max={0.7}
                step={0.05}
                value={config.dropRatio}
                onChange={(e) =>
                  onChange({ ...config, dropRatio: Number(e.target.value) })
                }
                className="w-full"
              />
            </div>
          )}
        </div>

        {config.effectStyle !== "classic" && (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
              <div className="flex items-center gap-2">
                <Flame className="h-4 w-4 text-red-500" />
                <div>
                  <p className="text-xs font-bold text-white">
                    Filtre Rage Rouge (Deep-Fried)
                  </p>
                  <p className="text-[10px] text-zinc-400">
                    Saturation rouge choc au Drop
                  </p>
                </div>
              </div>
              <input
                type="checkbox"
                checked={config.redRageFilter}
                onChange={(e) =>
                  onChange({ ...config, redRageFilter: e.target.checked })
                }
                className="h-4 w-4 accent-pulse-pink"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
              <div className="flex items-center gap-2">
                <Zap className="h-4 w-4 text-amber-400" />
                <div>
                  <p className="text-xs font-bold text-white">
                    Vine Boom + Bass-Boost
                  </p>
                  <p className="text-[10px] text-zinc-400">
                    Gros impact sub-bass au Drop
                  </p>
                </div>
              </div>
              <input
                type="checkbox"
                checked={config.bassBoostDrop}
                onChange={(e) =>
                  onChange({ ...config, bassBoostDrop: e.target.checked })
                }
                className="h-4 w-4 accent-pulse-cyan"
              />
            </label>
          </div>
        )}
      </section>

      {/* 4. Son TikTok / Musique & Watermark */}
      <section className="studio-card space-y-3.5 rounded-3xl p-4 sm:p-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-pulse-violet/20 text-pulse-cyan">
            <Music2 className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-black text-white">
              4. Son TikTok &amp; Signature
            </h3>
            <p className="text-[11px] text-zinc-400">
              Colle un son YouTube tendance ou utilise un beat intégré
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          <div className="flex items-center gap-2 rounded-2xl border border-white/15 bg-black/45 px-3 py-2 sm:col-span-2">
            <Youtube className="h-4 w-4 shrink-0 text-red-500" />
            <input
              type="url"
              value={config.musicYoutubeUrl}
              onChange={(e) =>
                onChange({ ...config, musicYoutubeUrl: e.target.value })
              }
              placeholder="Lien YouTube d'un son mème / TikTok (optionnel)"
              className="w-full bg-transparent text-xs text-white placeholder:text-zinc-500 focus:outline-none"
            />
          </div>
          <div className="flex items-center justify-between rounded-2xl border border-white/10 bg-black/45 px-3 py-2 text-xs">
            <span className="text-zinc-400">Début (s)</span>
            <input
              type="number"
              min={0}
              max={600}
              value={config.audioStartSec}
              onChange={(e) =>
                onChange({
                  ...config,
                  audioStartSec: Number(e.target.value) || 0,
                })
              }
              className="w-16 rounded-lg border border-white/10 bg-black/60 px-2 py-0.5 text-center text-xs text-white"
            />
          </div>
        </div>

        {!config.musicYoutubeUrl.trim() && (
          <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-6">
            {MUSIC_OPTIONS.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onChange({ ...config, musicPreset: m.id })}
                className={`rounded-xl border px-2 py-2 text-[11px] font-bold transition ${
                  config.musicPreset === m.id
                    ? "border-pulse-cyan bg-pulse-cyan/15 text-white"
                    : "border-white/10 bg-black/35 text-zinc-400 hover:text-white"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <div className="mb-1 flex items-center justify-between text-xs">
              <span className="flex items-center gap-1.5 text-zinc-400">
                <Volume2 className="h-3.5 w-3.5 text-pulse-cyan" />
                Volume audio
              </span>
              <span className="font-bold tabular-nums text-white">
                {Math.round(config.musicVolume * 100)}%
              </span>
            </div>
            <input
              type="range"
              min={0.1}
              max={1}
              step={0.05}
              value={config.musicVolume}
              onChange={(e) =>
                onChange({ ...config, musicVolume: Number(e.target.value) })
              }
              className="w-full"
            />
          </div>

          <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/35 px-3.5 py-2.5">
            <AtSign className="h-4 w-4 shrink-0 text-pulse-cyan" />
            <input
              type="text"
              value={config.watermarkText}
              onChange={(e) =>
                onChange({ ...config, watermarkText: e.target.value })
              }
              placeholder="@clip.rd54"
              className="w-full bg-transparent text-xs font-bold text-white placeholder:text-zinc-500 focus:outline-none"
            />
          </div>
        </div>
      </section>
    </div>
  );
}
