import { useEffect, useRef, useState } from "react";
import {
  AtSign,
  CheckCircle2,
  ClipboardPaste,
  Film,
  Flame,
  Loader2,
  Music2,
  Palette,
  Plus,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
  Youtube,
  Zap,
} from "lucide-react";
import { CAPTION_STYLES, extractYoutubeId } from "@/data/demoData";
import {
  deleteCoreAudioFile,
  fetchCoreAudioStatus,
  uploadCoreAudioFile,
} from "@/lib/api";
import {
  CoreAudioMix,
  CoreAudioStatus,
  CoreColorGrade,
  CoreMusicStyle,
  CoreVibe,
  EditCoreConfig,
} from "@/types/clip";

interface EditCorePanelProps {
  config: EditCoreConfig;
  onChange: (next: EditCoreConfig) => void;
}

const CORE_TEMPLATES: Array<{
  id: string;
  label: string;
  badge: string;
  patch: Partial<EditCoreConfig>;
}> = [
  {
    id: "maes_omerta",
    label: "🔥 Maes Omerta (Quote → Drop Rouge)",
    badge: "Serif Or + Titre Rouge + B&W/HDR",
    patch: {
      vibe: "hard_edit",
      colorGrade: "bw_impact",
      musicStyle: "luxury_trap",
      audioMix: "edit_drop",
      musicVolume: 0.58,
      targetDuration: 24,
      clipCount: 12,
      captionStyle: "luxury_white",
      beatFlash: true,
      velocityEffects: true,
      cinemaBars: false,
      showTitle: true,
      transitionSfx: false,
    },
  },
  {
    id: "hdr_gloss_luxury",
    label: "💎 HDR Gloss 4K (Topaz Luxury)",
    badge: "HDR Ultra-Net + Beat-Drop",
    patch: {
      vibe: "dark_street",
      colorGrade: "hdr_gloss",
      musicStyle: "luxury_trap",
      audioMix: "edit_drop",
      musicVolume: 0.60,
      targetDuration: 24,
      clipCount: 13,
      captionStyle: "none",
      beatFlash: true,
      velocityEffects: true,
      cinemaBars: false,
      showTitle: true,
      transitionSfx: false,
    },
  },
  {
    id: "reelle_vie_core",
    label: "🥀 Réelle Vie Core (Pur Cinéma)",
    badge: "35mm Halation + Sans Titre",
    patch: {
      vibe: "nostalgie_core",
      colorGrade: "nostalgie_35mm",
      musicStyle: "slowed_reverb",
      audioMix: "core_blend",
      musicVolume: 0.44,
      targetDuration: 28,
      clipCount: 10,
      captionStyle: "none",
      beatFlash: false,
      velocityEffects: true,
      cinemaBars: false,
      showTitle: false,
      transitionSfx: false,
    },
  },
  {
    id: "hard_edit",
    label: "⚡ Hard Edit / Beat Drop",
    badge: "Velocity + Shake + RGB + 14 cuts",
    patch: {
      vibe: "hard_edit",
      colorGrade: "dark_cinema",
      musicStyle: "phonk_drive",
      audioMix: "edit_drop",
      musicVolume: 0.62,
      targetDuration: 24,
      clipCount: 14,
      captionStyle: "none",
      beatFlash: true,
      velocityEffects: true,
      cinemaBars: false,
      showTitle: true,
      transitionSfx: false,
    },
  },
  {
    id: "funny_core",
    label: "😂 Funny / Moments Cultes",
    badge: "Rires & Jump-Cuts",
    patch: {
      vibe: "funny_core",
      colorGrade: "clean_vibrant",
      musicStyle: "lofi_podcast",
      audioMix: "core_blend",
      musicVolume: 0.24,
      targetDuration: 32,
      clipCount: 11,
      captionStyle: "hormozi",
      beatFlash: false,
      velocityEffects: false,
      cinemaBars: false,
      showTitle: true,
      transitionSfx: false,
    },
  },
];

const VIBE_OPTIONS: Array<{
  id: CoreVibe;
  emoji: string;
  title: string;
  desc: string;
}> = [
  {
    id: "nostalgie_core",
    emoji: "🥀",
    title: "Core / Nostalgie",
    desc: "Moments vrais, grain 35mm, Slowed+Reverb & voix audibles",
  },
  {
    id: "hard_edit",
    emoji: "⚡",
    title: "Hard Edit Beat-Drop",
    desc: "Phrase choc → Flash blanc + zooms Velocity calés sur le beat",
  },
  {
    id: "funny_core",
    emoji: "😂",
    title: "Funny / Culte Core",
    desc: "Fous rires, vannes & réactions en jump-cuts rythmés",
  },
  {
    id: "dark_street",
    emoji: "🔥",
    title: "Street / Rap Cinéma",
    desc: "Ambiance sombre contrastée, 808 Cloud-Trap & plans intenses",
  },
];

const COLOR_GRADES: Array<{ id: CoreColorGrade; label: string; dot: string }> = [
  { id: "auto", label: "Auto Vibe", dot: "bg-gradient-to-tr from-pulse-pink to-pulse-cyan" },
  { id: "bw_impact", label: "B&W / HDR Impact 🔥", dot: "bg-gradient-to-r from-zinc-100 to-rose-500" },
  { id: "hdr_gloss", label: "HDR Gloss 4K 💎", dot: "bg-sky-400" },
  { id: "nostalgie_35mm", label: "35mm Nostalgie", dot: "bg-amber-400" },
  { id: "dark_cinema", label: "Dark Cinéma", dot: "bg-cyan-700" },
  { id: "vhs_retro", label: "VHS Rétro", dot: "bg-rose-400" },
  { id: "clean_vibrant", label: "Net & Vibrant", dot: "bg-emerald-400" },
];

const MUSIC_OPTIONS: Array<{
  id: CoreMusicStyle;
  label: string;
  sub: string;
}> = [
  { id: "slowed_reverb", label: "Slowed + Reverb Core", sub: "78 BPM • Drop calé" },
  { id: "phonk_drive", label: "Phonk Beat-Drop", sub: "132 BPM • 808 + Drop" },
  { id: "luxury_trap", label: "Cloud Trap / PNL", sub: "122 BPM • Dark Rap" },
  { id: "youtube_sound", label: "Lien YouTube (Son)", sub: "Colle 1 instru / son TikTok" },
  { id: "lofi_podcast", label: "Lo-Fi Chill", sub: "84 BPM • Funny Core" },
  { id: "custom_core", label: "Mon Fichier MP3", sub: "BPM & Drop auto" },
];

const AUDIO_MIX_OPTIONS: Array<{
  id: CoreAudioMix;
  label: string;
  desc: string;
}> = [
  {
    id: "core_blend",
    label: "Voix + Musique (Core)",
    desc: "On entend bien les phrases & rires + musique auto-duckée",
  },
  {
    id: "edit_drop",
    label: "Intro Voix → Drop (Edit)",
    desc: "Phrase culte au début puis explosion musicale au beat drop",
  },
  {
    id: "music_only",
    label: "Musique Pure",
    desc: "100% montage esthétique calé sur le son",
  },
];

export function EditCorePanel({ config, onChange }: EditCorePanelProps) {
  const [coreAudio, setCoreAudio] = useState<CoreAudioStatus | null>(null);
  const [uploadingAudio, setUploadingAudio] = useState(false);
  const [audioMsg, setAudioMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    fetchCoreAudioStatus().then((st) => {
      if (st) setCoreAudio(st);
    });
  }, []);

  const updateUrlAt = (index: number, value: string) => {
    const next = [...config.youtubeUrls];
    next[index] = value;
    onChange({ ...config, youtubeUrls: next });
  };

  const addEpisodeUrl = () => {
    if (config.youtubeUrls.length >= 4) return;
    onChange({ ...config, youtubeUrls: [...config.youtubeUrls, ""] });
  };

  const removeEpisodeUrl = (index: number) => {
    if (config.youtubeUrls.length <= 1) return;
    onChange({
      ...config,
      youtubeUrls: config.youtubeUrls.filter((_, i) => i !== index),
    });
  };

  const pasteIntoIndex = async (index: number) => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) updateUrlAt(index, text.trim());
    } catch {
      // Clipboard permission ignored
    }
  };

  const handleUploadCustomAudio = async (file: File | undefined) => {
    if (!file) return;
    setUploadingAudio(true);
    setAudioMsg(null);
    try {
      const st = await uploadCoreAudioFile(file);
      setCoreAudio(st);
      onChange({ ...config, musicStyle: "custom_core" });
      setAudioMsg(`✓ Son importé (${st.sizeMb} Mo) — BPM & Beat Drop détectés automatiquement !`);
    } catch (err) {
      setAudioMsg(`Erreur : ${err instanceof Error ? err.message : "Échec de l'import audio"}`);
    } finally {
      setUploadingAudio(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleDeleteCustomAudio = async () => {
    setAudioMsg(null);
    try {
      const st = await deleteCoreAudioFile();
      setCoreAudio(st);
      if (config.musicStyle === "custom_core") {
        onChange({ ...config, musicStyle: "slowed_reverb" });
      }
      setAudioMsg("Son perso supprimé.");
    } catch (err) {
      setAudioMsg(`Erreur : ${err instanceof Error ? err.message : "Échec de la suppression"}`);
    }
  };

  const validUrlCount = config.youtubeUrls.filter((u) => Boolean(extractYoutubeId(u))).length;

  return (
    <div className="space-y-5">
      {/* 1-Click Core / Edit Presets */}
      <div className="no-scrollbar flex snap-x snap-mandatory gap-2 overflow-x-auto pb-1">
        {CORE_TEMPLATES.map((tpl) => (
          <button
            key={tpl.id}
            type="button"
            onClick={() => onChange({ ...config, ...tpl.patch })}
            className="flex shrink-0 snap-start items-center gap-2 rounded-2xl border border-white/10 bg-white/[0.04] px-3.5 py-2 text-left transition hover:border-pulse-cyan/40 hover:bg-white/[0.08] active:scale-95"
          >
            <Zap className="h-3.5 w-3.5 text-pulse-pink" />
            <div>
              <p className="text-xs font-bold text-white">{tpl.label}</p>
              <p className="text-[10px] text-zinc-400">{tpl.badge}</p>
            </div>
          </button>
        ))}
      </div>

      {/* 1. Sources YouTube (1 vidéo ou Série multi-épisodes !) */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-pulse-pink/20 text-xs font-black text-pulse-pink">
              1
            </span>
            <div>
              <h3 className="text-sm font-bold text-white">
                Vidéo ou Série YouTube (1 à 4 épisodes)
              </h3>
              <p className="text-[11px] text-zinc-400">
                Ex : 1 interview ou plusieurs épisodes de « La Réelle Vie de Maes » compilés en 1 Edit Core !
              </p>
            </div>
          </div>
          {validUrlCount > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-1 text-[10px] font-bold text-emerald-300">
              <CheckCircle2 className="h-3 w-3" />
              {validUrlCount} source{validUrlCount > 1 ? "s" : ""} prête{validUrlCount > 1 ? "s" : ""}
            </span>
          )}
        </div>

        <div className="space-y-2.5">
          {config.youtubeUrls.map((url, idx) => {
            const vid = extractYoutubeId(url);
            return (
              <div key={idx} className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <div className="relative flex-1">
                    <Youtube className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-red-500" />
                    <input
                      type="url"
                      value={url}
                      onChange={(e) => updateUrlAt(idx, e.target.value)}
                      placeholder={
                        idx === 0
                          ? "Colle le lien YouTube (ex: La Réelle Vie de Maes Ep. 1, interview...)"
                          : `Lien YouTube Épisode #${idx + 1} (optionnel)`
                      }
                      className="w-full rounded-2xl border border-white/10 bg-black/50 py-3 pl-10 pr-24 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan/70 focus:outline-none sm:text-sm"
                    />
                    <button
                      type="button"
                      onClick={() => pasteIntoIndex(idx)}
                      className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-1 rounded-xl bg-white/[0.08] px-2.5 py-1.5 text-[11px] font-semibold text-zinc-200 transition hover:bg-white/15"
                    >
                      <ClipboardPaste className="h-3 w-3" />
                      Coller
                    </button>
                  </div>
                  {config.youtubeUrls.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeEpisodeUrl(idx)}
                      title="Retirer cet épisode"
                      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl border border-white/10 bg-white/[0.04] text-zinc-400 hover:border-red-500/40 hover:text-red-400"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>

                {vid ? (
                  <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.08] bg-black/40 p-2">
                    <img
                      src={`https://img.youtube.com/vi/${vid}/mqdefault.jpg`}
                      alt="Miniature YouTube"
                      className="h-10 w-16 rounded-lg object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[11px] font-bold text-white">
                        Source #{idx + 1} détectée ({vid})
                      </p>
                      <p className="text-[10px] text-zinc-400">
                        Découpe chirurgicale rapide des meilleurs micro-moments
                      </p>
                    </div>
                  </div>
                ) : url.trim() ? (
                  <p className="px-1 text-[11px] font-semibold text-red-400">
                    Lien YouTube invalide — colle une URL YouTube valide ou vide ce champ.
                  </p>
                ) : null}
              </div>
            );
          })}
        </div>

        {config.youtubeUrls.length < 4 && (
          <button
            type="button"
            onClick={addEpisodeUrl}
            className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-2xl border border-dashed border-white/15 bg-white/[0.02] py-2.5 text-xs font-bold text-zinc-300 transition hover:border-pulse-cyan/50 hover:bg-pulse-cyan/5 hover:text-white"
          >
            <Plus className="h-3.5 w-3.5 text-pulse-cyan" />
            Ajouter un autre épisode de la série (jusqu&apos;à 4 liens)
          </button>
        )}
      </section>

      {/* 2. Vibe & Ambiance Edit / Core */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3 flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-pulse-cyan/20 text-xs font-black text-pulse-cyan">
            2
          </span>
          <h3 className="text-sm font-bold text-white">
            Style d&apos;Edit / Core &amp; Étalonnage Cinéma
          </h3>
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
          {VIBE_OPTIONS.map((v) => {
            const active = config.vibe === v.id;
            return (
              <button
                key={v.id}
                type="button"
                onClick={() =>
                  onChange({
                    ...config,
                    vibe: v.id,
                    audioMix:
                      v.id === "hard_edit" || v.id === "dark_street"
                        ? "edit_drop"
                        : "core_blend",
                    beatFlash: v.id === "hard_edit" || v.id === "dark_street",
                  })
                }
                className={`flex items-start gap-3 rounded-2xl border p-3.5 text-left transition ${
                  active
                    ? "border-pulse-cyan/70 bg-gradient-to-br from-pulse-pink/15 via-black/40 to-pulse-cyan/15 shadow-neonCyan"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <span className="text-xl leading-none">{v.emoji}</span>
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-black text-white">{v.title}</p>
                  <p className="mt-0.5 text-[11px] leading-snug text-zinc-400">
                    {v.desc}
                  </p>
                </div>
              </button>
            );
          })}
        </div>

        {/* Titre Core affiché (ON/OFF) + Étalonnage */}
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <label className="flex items-center gap-1.5 text-[11px] font-bold text-zinc-300">
                <Sparkles className="h-3.5 w-3.5 text-pulse-pink" />
                Titre affiché à l&apos;écran
              </label>
              <button
                type="button"
                onClick={() =>
                  onChange({ ...config, showTitle: !config.showTitle })
                }
                className={`flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-bold transition ${
                  config.showTitle
                    ? "border-pulse-pink/50 bg-pulse-pink/15 text-pulse-pink"
                    : "border-white/10 bg-white/[0.04] text-zinc-400 hover:text-white"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    config.showTitle ? "bg-pulse-pink" : "bg-zinc-500"
                  }`}
                />
                {config.showTitle ? "Activé" : "Désactivé"}
              </button>
            </div>
            {config.showTitle ? (
              <input
                type="text"
                value={config.coreTitle}
                onChange={(e) => onChange({ ...config, coreTitle: e.target.value })}
                placeholder='ex: la réelle vie de maes (vide = auto IA)'
                className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
              />
            ) : (
              <div className="rounded-xl border border-dashed border-white/10 bg-black/30 px-3 py-2.5 text-[11px] text-zinc-500">
                Aucun titre incrusté — vidéo 100 % propre sans texte au début
              </div>
            )}
          </div>

          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold text-zinc-300">
              <Palette className="h-3.5 w-3.5 text-pulse-cyan" />
              Filtre / Étalonnage Cinéma
            </label>
            <div className="flex flex-wrap gap-1.5">
              {COLOR_GRADES.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => onChange({ ...config, colorGrade: g.id })}
                  className={`flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 text-[11px] font-bold transition ${
                    config.colorGrade === g.id
                      ? "border-pulse-cyan bg-pulse-cyan/15 text-white"
                      : "border-white/10 bg-white/[0.04] text-zinc-400 hover:text-white"
                  }`}
                >
                  <span className={`h-2 w-2 rounded-full ${g.dot}`} />
                  {g.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Durée & Nombre de plans */}
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/[0.08] bg-black/30 p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[11px] font-bold text-zinc-300">Durée cible de l&apos;Edit</span>
              <span className="text-xs font-black text-pulse-cyan">{config.targetDuration}s</span>
            </div>
            <div className="grid grid-cols-4 gap-1.5">
              {[20, 32, 45, 60].map((d) => (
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

          <div className="rounded-2xl border border-white/[0.08] bg-black/30 p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[11px] font-bold text-zinc-300">Nombre de plans / cuts</span>
              <span className="text-xs font-black text-pulse-pink">{config.clipCount} plans</span>
            </div>
            <div className="grid grid-cols-4 gap-1.5">
              {[8, 11, 14, 18].map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => onChange({ ...config, clipCount: c })}
                  className={`rounded-xl py-1.5 text-xs font-extrabold transition ${
                    config.clipCount === c
                      ? "bg-pulse-cyan text-black shadow"
                      : "bg-white/[0.06] text-zinc-400 hover:text-white"
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* 3. Musique Beat-Sync + Import MP3 TikTok */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-pulse-violet/25 text-xs font-black text-pulse-violet">
              3
            </span>
            <div>
              <h3 className="text-sm font-bold text-white">
                Son &amp; Synchronisation Beat-Drop
              </h3>
              <p className="text-[11px] text-zinc-400">
                Chaque cut se cale automatiquement sur le BPM (même avec ton propre son MP3 TikTok !)
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {MUSIC_OPTIONS.map((m) => {
            const active = config.musicStyle === m.id;
            const disabledCustom = m.id === "custom_core" && !coreAudio?.hasCustomAudio;
            return (
              <button
                key={m.id}
                type="button"
                disabled={disabledCustom}
                title={disabledCustom ? "Importe d'abord un fichier MP3 ci-dessous" : undefined}
                onClick={() => onChange({ ...config, musicStyle: m.id })}
                className={`rounded-2xl border p-3 text-left transition disabled:cursor-not-allowed disabled:opacity-45 ${
                  active
                    ? "border-pulse-pink/70 bg-pulse-pink/10 shadow"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <div className="flex items-center gap-1.5">
                  <Music2 className={`h-3.5 w-3.5 ${active ? "text-pulse-pink" : "text-zinc-400"}`} />
                  <span className="truncate text-xs font-bold text-white">{m.label}</span>
                </div>
                <p className="mt-0.5 text-[10px] text-zinc-400">{m.sub}</p>
              </button>
            );
          })}
        </div>

        {/* Direct YouTube Soundtrack / Instrumental URL Input */}
        {config.musicStyle === "youtube_sound" && (
          <div className="mt-3 rounded-2xl border border-pulse-pink/35 bg-pulse-pink/[0.05] p-3">
            <label className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-white">
              <Youtube className="h-3.5 w-3.5 text-red-500" />
              Lien YouTube du son / instru TikTok (Slowed+Reverb, Phonk, PNL...)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="url"
                value={config.musicYoutubeUrl}
                onChange={(e) =>
                  onChange({ ...config, musicYoutubeUrl: e.target.value })
                }
                placeholder="https://youtube.com/watch?v=... (ex: PNL slowed reverb, Interstellar slowed)"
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
            {extractYoutubeId(config.musicYoutubeUrl) ? (
              <p className="mt-1.5 flex items-center gap-1 text-[11px] font-semibold text-emerald-400">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Son YouTube prêt — ClipPulse va détecter son BPM &amp; son Beat Drop réel !
              </p>
            ) : config.musicYoutubeUrl.trim() ? (
              <p className="mt-1.5 text-[11px] font-semibold text-red-400">
                Colle un lien YouTube valide pour la musique.
              </p>
            ) : (
              <p className="mt-1.5 text-[10px] text-zinc-400">
                Astuce : un vrai son TikTok slowed+reverb ou phonk multiplie par 3 le rendu pro de ton Edit !
              </p>
            )}
          </div>
        )}

        {/* Inline Custom TikTok MP3 Uploader */}
        <div className="mt-3 rounded-2xl border border-pulse-cyan/25 bg-pulse-cyan/[0.04] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-xs font-bold text-white">
                Importer ton propre son TikTok (MP3 / WAV / M4A)
              </p>
              <p className="text-[10px] text-zinc-400">
                {coreAudio?.hasCustomAudio
                  ? `Actif : ${coreAudio.filename} (${coreAudio.sizeMb} Mo) — BPM & Drop auto-détectés`
                  : "Ex: instru Maes slowed+reverb, PNL, Phonk… ClipPulse détecte le BPM et cale les cuts dessus !"}
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              <input
                ref={fileRef}
                type="file"
                accept=".mp3,.wav,.m4a,audio/*"
                className="hidden"
                onChange={(e) => handleUploadCustomAudio(e.target.files?.[0])}
              />
              <button
                type="button"
                disabled={uploadingAudio}
                onClick={() => fileRef.current?.click()}
                className="flex items-center gap-1.5 rounded-xl bg-pulse-cyan px-3 py-1.5 text-[11px] font-black text-black transition hover:brightness-110 disabled:opacity-50"
              >
                {uploadingAudio ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Upload className="h-3.5 w-3.5" />
                )}
                {coreAudio?.hasCustomAudio ? "Remplacer MP3" : "Choisir MP3"}
              </button>
              {coreAudio?.hasCustomAudio && (
                <button
                  type="button"
                  onClick={handleDeleteCustomAudio}
                  className="rounded-xl border border-white/10 bg-white/5 p-1.5 text-zinc-400 hover:text-red-400"
                  title="Supprimer le son perso"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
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
        </div>

        {/* Audio Mix Mode */}
        <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
          {AUDIO_MIX_OPTIONS.map((am) => {
            const active = config.audioMix === am.id;
            return (
              <button
                key={am.id}
                type="button"
                onClick={() => onChange({ ...config, audioMix: am.id })}
                className={`rounded-2xl border p-2.5 text-left transition ${
                  active
                    ? "border-pulse-cyan/70 bg-pulse-cyan/10"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <p className="text-[11px] font-black text-white">{am.label}</p>
                <p className="mt-0.5 text-[10px] leading-snug text-zinc-400">{am.desc}</p>
              </button>
            );
          })}
        </div>

        {/* Music Volume Slider */}
        <div className="mt-3 rounded-2xl border border-white/[0.08] bg-black/30 p-3">
          <div className="mb-1.5 flex items-center justify-between text-xs">
            <span className="flex items-center gap-1.5 font-semibold text-zinc-300">
              <Volume2 className="h-3.5 w-3.5 text-pulse-pink" />
              Volume de la musique Edit / Core
            </span>
            <span className="font-black tabular-nums text-white">
              {Math.round(config.musicVolume * 100)}%
            </span>
          </div>
          <input
            type="range"
            min={0.12}
            max={0.85}
            step={0.02}
            value={config.musicVolume}
            onChange={(e) =>
              onChange({ ...config, musicVolume: parseFloat(e.target.value) })
            }
            className="w-full accent-pulse-pink"
          />
        </div>
      </section>

      {/* 4. Finitions Pro (Sous-titres, Suivi Visage, Flash Blanc, @clip.rd) */}
      <section className="studio-card rounded-3xl p-4 sm:p-5">
        <div className="mb-3 flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-amber-500/20 text-xs font-black text-amber-300">
            4
          </span>
          <h3 className="text-sm font-bold text-white">
            Finitions Edit Pro &amp; Signature @clip.rd
          </h3>
        </div>

        {/* Subtitles */}
        <div className="mb-3">
          <p className="mb-2 text-[11px] font-bold text-zinc-400">
            Sous-titres sur les phrases parlées
          </p>
          <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-5">
            {CAPTION_STYLES.map((st) => (
              <button
                key={st.id}
                type="button"
                onClick={() => onChange({ ...config, captionStyle: st.id })}
                className={`rounded-xl border px-2 py-2 text-[11px] font-bold transition ${
                  config.captionStyle === st.id
                    ? "border-pulse-cyan bg-pulse-cyan/15 text-white"
                    : "border-white/10 bg-white/[0.03] text-zinc-400 hover:text-white"
                }`}
              >
                {st.name}
              </button>
            ))}
          </div>
        </div>

        {/* Toggles + Watermark */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          <button
            type="button"
            onClick={() =>
              onChange({ ...config, velocityEffects: !config.velocityEffects })
            }
            className={`flex items-center justify-between rounded-2xl border p-3 text-left transition ${
              config.velocityEffects
                ? "border-pulse-pink/55 bg-pulse-pink/10"
                : "border-white/10 bg-white/[0.03]"
            }`}
          >
            <div>
              <p className="flex items-center gap-1 text-xs font-bold text-white">
                <Zap className="h-3.5 w-3.5 text-pulse-pink" />
                Velocity + Shake + RGB
              </p>
              <p className="text-[10px] text-zinc-400">
                Slow-mo + impact caméra
              </p>
            </div>
            <span
              className={`h-5 w-9 shrink-0 rounded-full p-0.5 transition ${
                config.velocityEffects ? "bg-pulse-pink" : "bg-zinc-700"
              }`}
            >
              <span
                className={`block h-4 w-4 rounded-full bg-white transition ${
                  config.velocityEffects ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </span>
          </button>

          <button
            type="button"
            onClick={() => onChange({ ...config, beatFlash: !config.beatFlash })}
            className={`flex items-center justify-between rounded-2xl border p-3 text-left transition ${
              config.beatFlash
                ? "border-pulse-cyan/50 bg-pulse-cyan/10"
                : "border-white/10 bg-white/[0.03]"
            }`}
          >
            <div>
              <p className="flex items-center gap-1 text-xs font-bold text-white">
                <Flame className="h-3.5 w-3.5 text-pulse-cyan" />
                Flash Beat-Drop
              </p>
              <p className="text-[10px] text-zinc-400">
                Dip noir → Flash blanc
              </p>
            </div>
            <span
              className={`h-5 w-9 shrink-0 rounded-full p-0.5 transition ${
                config.beatFlash ? "bg-pulse-cyan" : "bg-zinc-700"
              }`}
            >
              <span
                className={`block h-4 w-4 rounded-full bg-white transition ${
                  config.beatFlash ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </span>
          </button>

          <button
            type="button"
            onClick={() =>
              onChange({ ...config, cinemaBars: !config.cinemaBars })
            }
            className={`flex items-center justify-between rounded-2xl border p-3 text-left transition ${
              config.cinemaBars
                ? "border-amber-400/50 bg-amber-500/10"
                : "border-white/10 bg-white/[0.03]"
            }`}
          >
            <div>
              <p className="flex items-center gap-1 text-xs font-bold text-white">
                <Sparkles className="h-3.5 w-3.5 text-amber-300" />
                Bandes Cinéma 2.35:1
              </p>
              <p className="text-[10px] text-zinc-400">
                Cadre film Netflix / Rap
              </p>
            </div>
            <span
              className={`h-5 w-9 shrink-0 rounded-full p-0.5 transition ${
                config.cinemaBars ? "bg-amber-400" : "bg-zinc-700"
              }`}
            >
              <span
                className={`block h-4 w-4 rounded-full bg-white transition ${
                  config.cinemaBars ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </span>
          </button>

          <button
            type="button"
            onClick={() => onChange({ ...config, faceTracking: !config.faceTracking })}
            className={`flex items-center justify-between rounded-2xl border p-3 text-left transition ${
              config.faceTracking
                ? "border-pulse-pink/50 bg-pulse-pink/10"
                : "border-white/10 bg-white/[0.03]"
            }`}
          >
            <div>
              <p className="flex items-center gap-1 text-xs font-bold text-white">
                <Film className="h-3.5 w-3.5 text-pulse-pink" />
                Suivi Visage IA
              </p>
              <p className="text-[10px] text-zinc-400">Cadre sur chaque cut</p>
            </div>
            <span
              className={`h-5 w-9 shrink-0 rounded-full p-0.5 transition ${
                config.faceTracking ? "bg-pulse-pink" : "bg-zinc-700"
              }`}
            >
              <span
                className={`block h-4 w-4 rounded-full bg-white transition ${
                  config.faceTracking ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </span>
          </button>

          <button
            type="button"
            onClick={() =>
              onChange({ ...config, transitionSfx: !config.transitionSfx })
            }
            className={`flex items-center justify-between rounded-2xl border p-3 text-left transition ${
              config.transitionSfx
                ? "border-pulse-cyan/50 bg-pulse-cyan/10"
                : "border-white/10 bg-white/[0.03]"
            }`}
          >
            <div>
              <p className="flex items-center gap-1 text-xs font-bold text-white">
                <Volume2 className="h-3.5 w-3.5 text-pulse-cyan" />
                Bruitages transitions
              </p>
              <p className="text-[10px] text-zinc-400">
                Whoosh / boom / riser SFX
              </p>
            </div>
            <span
              className={`h-5 w-9 shrink-0 rounded-full p-0.5 transition ${
                config.transitionSfx ? "bg-pulse-cyan" : "bg-zinc-700"
              }`}
            >
              <span
                className={`block h-4 w-4 rounded-full bg-white transition ${
                  config.transitionSfx ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </span>
          </button>

          <div className="rounded-2xl border border-white/10 bg-black/40 p-2.5">
            <label className="mb-1 flex items-center gap-1 text-[10px] font-bold text-zinc-400">
              <AtSign className="h-3 w-3 text-pulse-cyan" />
              Watermark bas milieu
            </label>
            <input
              type="text"
              value={config.watermarkText}
              onChange={(e) => onChange({ ...config, watermarkText: e.target.value })}
              placeholder="@clip.rd"
              className="w-full bg-transparent text-xs font-bold text-white focus:outline-none"
            />
          </div>
        </div>
      </section>
    </div>
  );
}
