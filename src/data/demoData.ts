import {
  ClipGenerationConfig,
  ClipItem,
  MusicPreset,
  ViralSuggestion,
} from "@/types/clip";

export const NICHE_LIST = [
  { id: "all", label: "Tout", emoji: "🔥" },
  { id: "podcasts", label: "Podcasts", emoji: "🎙️" },
  { id: "business", label: "Business", emoji: "💸" },
  { id: "tech", label: "Tech & IA", emoji: "🤖" },
  { id: "sport", label: "Sport", emoji: "⚡" },
  { id: "humour", label: "Humour", emoji: "😂" },
  { id: "storytelling", label: "Storytelling", emoji: "🎬" },
  { id: "gaming", label: "Gaming", emoji: "🎮" },
];

export const DURATION_PRESETS = [
  {
    id: "15" as const,
    label: "15s",
    min: 12,
    max: 18,
    tag: "Ultra punchy",
    desc: "Replay en boucle max",
  },
  {
    id: "30" as const,
    label: "30s",
    min: 25,
    max: 35,
    tag: "Sweet spot FYP",
    desc: "Idéal Pour Toi & Reels",
  },
  {
    id: "45" as const,
    label: "45s",
    min: 40,
    max: 50,
    tag: "Story rapide",
    desc: "Twist + valeur ajoutée",
  },
  {
    id: "60" as const,
    label: "60s+",
    min: 61,
    max: 75,
    tag: "Monétisable",
    desc: "Éligible fonds créateurs",
  },
  {
    id: "90" as const,
    label: "90s",
    min: 80,
    max: 95,
    tag: "Deep Dive",
    desc: "Podcasts & storytelling",
  },
  {
    id: "custom" as const,
    label: "Libre",
    min: 20,
    max: 60,
    tag: "Sur-mesure",
    desc: "Choisis min & max",
  },
];

export interface MusicTrackOption {
  id: MusicPreset;
  name: string;
  vibe: string;
  bpm: string;
  bestFor: string;
  accent: string;
}

export const MUSIC_TRACKS: MusicTrackOption[] = [
  {
    id: "auto_ai",
    name: "IA Auto-Match",
    vibe: "S'adapte à l'émotion de la scène",
    bpm: "Auto",
    bestFor: "Recommandé",
    accent: "from-pulse-cyan/25 to-pulse-violet/20 border-pulse-cyan/40",
  },
  {
    id: "phonk_drive",
    name: "Phonk Dark Drive",
    vibe: "Basses lourdes & énergie choc",
    bpm: "132 BPM",
    bestFor: "Sport / Mindset",
    accent: "from-pulse-pink/25 to-red-600/20 border-pulse-pink/40",
  },
  {
    id: "suspense_story",
    name: "Tension Cinéma",
    vibe: "Nappes sombres & montée suspense",
    bpm: "96 BPM",
    bestFor: "Story / Mystère",
    accent: "from-amber-500/20 to-orange-600/15 border-amber-500/35",
  },
  {
    id: "luxury_trap",
    name: "Luxury Ambition",
    vibe: "Beat trap propre & premium",
    bpm: "118 BPM",
    bestFor: "Business / Podcast",
    accent: "from-violet-500/25 to-indigo-600/15 border-violet-500/40",
  },
  {
    id: "hype_electro",
    name: "Electro Punch",
    vibe: "Rythme rapide anti-scroll",
    bpm: "128 BPM",
    bestFor: "Tech / Gaming",
    accent: "from-emerald-500/20 to-cyan-500/15 border-emerald-400/35",
  },
  {
    id: "lofi_podcast",
    name: "Lofi Studio",
    vibe: "Fond discret & chaleureux",
    bpm: "88 BPM",
    bestFor: "Interviews",
    accent: "from-sky-500/20 to-blue-600/15 border-sky-400/35",
  },
  {
    id: "none",
    name: "Voix pure",
    vibe: "Aucune musique ajoutée",
    bpm: "—",
    bestFor: "Original",
    accent: "from-zinc-800/70 to-zinc-900/70 border-zinc-700",
  },
];

export const CREATOR_PRESETS: Array<{
  id: string;
  label: string;
  badge: string;
  patch: Partial<ClipGenerationConfig>;
}> = [
  {
    id: "viral-podcast",
    label: "Podcast Viral",
    badge: "45s • Hormozi",
    patch: {
      durationPreset: "45",
      minDuration: 40,
      maxDuration: 50,
      captionStyle: "hormozi",
      framingMode: "auto_9_16",
      pacingSpeed: 1.05,
      musicPreset: "luxury_trap",
      musicVolume: 0.2,
      musicAutoDuck: true,
      addHookBanner: true,
      titleOverlayMode: "hook_3s",
      autoZoom: true,
      addSfxHook: true,
    },
  },
  {
    id: "business-monetize",
    label: "Monétisable 60s+",
    badge: "65s • Pro",
    patch: {
      durationPreset: "60",
      minDuration: 61,
      maxDuration: 75,
      captionStyle: "hormozi",
      framingMode: "blur_cinema",
      pacingSpeed: 1.05,
      musicPreset: "auto_ai",
      musicVolume: 0.18,
      musicAutoDuck: true,
      addHookBanner: true,
      titleOverlayMode: "hook_3s",
      autoZoom: true,
      addSfxHook: true,
    },
  },
  {
    id: "sport-phonk",
    label: "Choc Phonk",
    badge: "15s • Turbo",
    patch: {
      durationPreset: "15",
      minDuration: 12,
      maxDuration: 18,
      captionStyle: "mrbeast",
      framingMode: "auto_9_16",
      pacingSpeed: 1.1,
      musicPreset: "phonk_drive",
      musicVolume: 0.3,
      musicAutoDuck: true,
      addHookBanner: true,
      titleOverlayMode: "hook_3s",
      autoZoom: true,
      addSfxHook: true,
    },
  },
  {
    id: "story-suspense",
    label: "Story Suspense",
    badge: "30s • Néon",
    patch: {
      durationPreset: "30",
      minDuration: 25,
      maxDuration: 35,
      captionStyle: "neon",
      framingMode: "split_screen",
      pacingSpeed: 1.05,
      musicPreset: "suspense_story",
      musicVolume: 0.24,
      musicAutoDuck: true,
      addHookBanner: true,
      titleOverlayMode: "hook_3s",
      autoZoom: true,
      addSfxHook: true,
    },
  },
];

export const CAPTION_STYLES = [
  {
    id: "hormozi" as const,
    name: "Hormozi Bold",
    previewWords: ["CE", "SECRET", "EXPLOSE"],
    highlightIndex: 1,
    bg: "from-yellow-500/20 to-orange-500/10",
    wordClass:
      "font-black uppercase tracking-tight text-white drop-shadow-[0_2px_4px_rgba(0,0,0,0.95)]",
    highlightClass: "text-yellow-300 scale-110",
  },
  {
    id: "luxury_white" as const,
    name: "Mindset Luxe",
    previewWords: ["Reste", "focus", "toujours"],
    highlightIndex: 1,
    bg: "from-zinc-700/35 to-amber-500/15",
    wordClass:
      "font-extrabold tracking-tight text-white drop-shadow-[0_3px_6px_rgba(0,0,0,0.95)]",
    highlightClass: "text-amber-300",
  },
  {
    id: "mrbeast" as const,
    name: "MrBeast Pop",
    previewWords: ["TU", "VAS", "HALLUCINER"],
    highlightIndex: 2,
    bg: "from-emerald-500/20 to-cyan-500/10",
    wordClass:
      "font-black uppercase text-white drop-shadow-[0_3px_0_rgba(0,0,0,1)]",
    highlightClass: "bg-lime-400 text-black px-1.5 rounded-md",
  },
  {
    id: "neon" as const,
    name: "Néon TikTok",
    previewWords: ["REGARDE", "LA", "FIN"],
    highlightIndex: 0,
    bg: "from-pulse-pink/25 to-pulse-cyan/15",
    wordClass: "font-extrabold uppercase text-white",
    highlightClass:
      "text-pulse-cyan drop-shadow-[0_0_10px_rgba(37,244,238,0.9)]",
  },
  {
    id: "minimal" as const,
    name: "Minimal Luxe",
    previewWords: ["L'erreur", "à", "éviter"],
    highlightIndex: 0,
    bg: "from-white/10 to-white/5",
    wordClass: "font-semibold text-white/90 bg-black/60 px-2 py-0.5 rounded",
    highlightClass: "text-white underline decoration-pulse-pink decoration-2",
  },
  {
    id: "none" as const,
    name: "Sans texte",
    previewWords: ["Vidéo", "brute"],
    highlightIndex: -1,
    bg: "from-zinc-800/60 to-zinc-900/60",
    wordClass: "text-zinc-400 text-xs",
    highlightClass: "",
  },
];

export const VIRAL_SUGGESTIONS: ViralSuggestion[] = [
  {
    id: "sug-1",
    title:
      "Interview Legend / Podcast : Les secrets de discipline qui changent une vie",
    channel: "Format Podcast FR",
    youtubeUrl: "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    thumbnail:
      "https://images.unsplash.com/photo-1590602847861-f357a9332bbc?w=800&auto=format&fit=crop&q=80",
    durationLabel: "58:20",
    viewsLabel: "1.4M vues",
    niche: "podcasts",
    viralPotential: 97,
    recommendedDuration: "45",
    whyItWorks:
      "Les anecdotes personnelles avec une rupture de ton dans les 3 premières secondes génèrent +65% de watch-time sur les Pour Toi.",
    suggestedHooks: [
      "« Personne n'ose dire cette vérité en interview... »",
      "« Le moment exact où tout a basculé pour lui »",
    ],
  },
  {
    id: "sug-2",
    title:
      "Comment l'IA crée des business à 10k€/mois en 2026 (Étude de cas complète)",
    channel: "Tech & Business",
    youtubeUrl: "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
    thumbnail:
      "https://images.unsplash.com/photo-1677442136019-21780ecad995?w=800&auto=format&fit=crop&q=80",
    durationLabel: "24:15",
    viewsLabel: "890K vues",
    niche: "tech",
    viralPotential: 95,
    recommendedDuration: "30",
    whyItWorks:
      "Les démos visuelles d'outils IA + chiffres concrets déclenchent énormément d'enregistrements (favoris) — le signal #1 de l'algorithme TikTok.",
    suggestedHooks: [
      "« Cet outil gratuit remplace 3 logiciels payants »",
      "« Enregistre cette vidéo avant que tout le monde l'utilise »",
    ],
  },
  {
    id: "sug-3",
    title: "3 erreurs d'argent qui bloquent 90% des jeunes de 18 à 30 ans",
    channel: "Finance Nouvelle Génération",
    youtubeUrl: "https://www.youtube.com/watch?v=M7lc1UVf-VE",
    thumbnail:
      "https://images.unsplash.com/photo-1579621970563-ebec7560ff3e?w=800&auto=format&fit=crop&q=80",
    durationLabel: "18:42",
    viewsLabel: "620K vues",
    niche: "business",
    viralPotential: 93,
    recommendedDuration: "60",
    whyItWorks:
      "Les listes chiffrées en 60s+ sont éligibles à la monétisation TikTok et créent un fort débat en commentaires.",
    suggestedHooks: [
      "« Si tu as moins de 30 ans, arrête de faire ça aujourd'hui »",
      "« L'erreur n°3 te coûte littéralement des milliers d'euros »",
    ],
  },
  {
    id: "sug-4",
    title:
      "Transformation physique & mental d'athlète : dans les coulisses d'une prépa extrême",
    channel: "Performance Lab",
    youtubeUrl: "https://www.youtube.com/watch?v=ysz5S6PUM-U",
    thumbnail:
      "https://images.unsplash.com/photo-1517836357463-d25dfeac3438?w=800&auto=format&fit=crop&q=80",
    durationLabel: "32:10",
    viewsLabel: "2.1M vues",
    niche: "sport",
    viralPotential: 96,
    recommendedDuration: "15",
    whyItWorks:
      "Format ultra-rapide 15-20s avec coupes nerveuses et musique Phonk : parfait pour le replay en boucle (loop > 120%).",
    suggestedHooks: [
      "« 5h du matin. Zéro excuse. Regarde le résultat »",
      "« Ce que les gens ne voient jamais avant la victoire »",
    ],
  },
  {
    id: "sug-5",
    title: "L'histoire vraie la plus folle d'un braquage qui a mal tourné",
    channel: "Dossiers Mystères",
    youtubeUrl: "https://www.youtube.com/watch?v=jNQXAC9IVRw",
    thumbnail:
      "https://images.unsplash.com/photo-1485846234645-a62644f84728?w=800&auto=format&fit=crop&q=80",
    durationLabel: "41:05",
    viewsLabel: "1.8M vues",
    niche: "storytelling",
    viralPotential: 94,
    recommendedDuration: "60",
    whyItWorks:
      "Le suspense narratif + fond sonore tension + fin ouverte (« Partie 2 ? ») explose la rétention moyenne.",
    suggestedHooks: [
      "« Personne n'avait remarqué ce détail sur la caméra... »",
      "« 48 heures plus tard, la police découvre l'impensable »",
    ],
  },
  {
    id: "sug-6",
    title:
      "Best-of débats & punchlines improbables sur plateau (Spécial Clash)",
    channel: "Late Night Clips",
    youtubeUrl: "https://www.youtube.com/watch?v=ScMzIvxBSi4",
    thumbnail:
      "https://images.unsplash.com/photo-1516280440614-37939bbacd81?w=800&auto=format&fit=crop&q=80",
    durationLabel: "51:30",
    viewsLabel: "3.2M vues",
    niche: "humour",
    viralPotential: 98,
    recommendedDuration: "30",
    whyItWorks:
      "Les réactions spontanées en split-screen déclenchent des partages massifs en DM entre amis sur TikTok & Reels.",
    suggestedHooks: [
      "« Il a osé lui répondre ça en direct 💀 »",
      "« Attends sa réaction à la 12e seconde 😂 »",
    ],
  },
];

export function extractYoutubeId(url: string): string | null {
  if (!url) return null;
  const patterns = [
    /(?:youtube\.com\/watch\?(?:[^#\s]*&)?v=|youtu\.be\/|youtube\.com\/(?:shorts|live|embed)\/)([a-zA-Z0-9_-]{11})/,
    /^([a-zA-Z0-9_-]{11})$/,
  ];
  for (const regex of patterns) {
    const match = url.trim().match(regex);
    if (match) return match[1];
  }
  return null;
}

export function buildDemoClips(config: ClipGenerationConfig): ClipItem[] {
  const videoId = extractYoutubeId(config.youtubeUrl) || "dQw4w9WgXcQ";
  const thumb = `https://img.youtube.com/vi/${videoId}/hqdefault.jpg`;
  const targetMid = Math.round((config.minDuration + config.maxDuration) / 2);

  const templates = [
    {
      title: "Le retournement de situation que personne n'attendait",
      hookText: "ATTENDS LA FIN 😱",
      viralScore: 96,
      scoreBreakdown: { hook: 98, retention: 95, emotion: 94, pacing: 97 },
      startTime: 142,
      captionText:
        "Le moment exact où tout bascule 🔥 Dis-moi en commentaire si tu t'y attendais !",
      hashtags: ["#pourtoi", "#fyp", "#viral", "#clip", "#tiktokfrance"],
      reason:
        "Hook choc dans les 2 premières secondes + montée musicale jusqu'à la punchline finale.",
      transcriptExcerpt:
        "Tout le monde pensait que c'était terminé... mais regarde ce qui s'est passé juste après cette phrase.",
    },
    {
      title: "La vérité brutale sur ce qui fait vraiment la différence",
      hookText: "PERSONNE NE TE DIT ÇA 💡",
      viralScore: 92,
      scoreBreakdown: { hook: 93, retention: 91, emotion: 89, pacing: 94 },
      startTime: 418,
      captionText:
        "Enregistre ce clip pour ne jamais oublier ce conseil ⚡ Tu valides ?",
      hashtags: ["#pourtoi", "#mindset", "#conseil", "#reels", "#astuce"],
      reason:
        "Forte valeur actionnable avec une formulation clivante qui incite aux favoris et commentaires.",
      transcriptExcerpt:
        "Arrête de copier ce que fait la majorité. Voici la seule règle qui multiplie tes résultats par dix.",
    },
    {
      title: "Réaction imprévisible en plein milieu de la séquence",
      hookText: "SA RÉACTION EST FOLLE 💀",
      viralScore: 89,
      scoreBreakdown: { hook: 90, retention: 88, emotion: 93, pacing: 86 },
      startTime: 785,
      captionText:
        "Impossible de garder son sérieux à la seconde 14 😂 Envoie ça à un pote !",
      hashtags: ["#pourtoi", "#drole", "#moment", "#fypシ", "#shorts"],
      reason:
        "Pic émotionnel fort et rythme rapide, idéal pour le partage en DM sur TikTok et Instagram Reels.",
      transcriptExcerpt:
        "Il venait à peine de finir sa phrase que toute la salle a explosé de rire...",
    },
    {
      title: "Le détail caché qui explique toute l'histoire",
      hookText: "TU AVAIS REMARQUÉ ? 👀",
      viralScore: 87,
      scoreBreakdown: { hook: 89, retention: 87, emotion: 84, pacing: 88 },
      startTime: 1120,
      captionText:
        "99% des gens passent à côté de ce détail... Regarde bien 👀",
      hashtags: ["#pourtoi", "#storytime", "#incroyable", "#fyp", "#decouverte"],
      reason:
        "Effet de curiosité immédiat qui maintient le spectateur jusqu'à la révélation.",
      transcriptExcerpt:
        "Si tu mets pause exactement ici, tu comprends immédiatement pourquoi rien n'était un hasard.",
    },
  ];

  const count = Math.max(1, Math.min(6, config.clipCount));
  return Array.from({ length: count }, (_, idx) => {
      const tpl = templates[idx % templates.length];
      const duration = Math.max(
        config.minDuration,
        Math.min(config.maxDuration, targetMid + (idx % 2 === 0 ? 2 : -2))
      );
      const offsetStart = tpl.startTime + Math.floor(idx / templates.length) * 240;
      return {
        id: `demo-${Date.now()}-${idx}`,
        title: tpl.title,
        hookText: tpl.hookText,
        viralScore: tpl.viralScore,
        scoreBreakdown: tpl.scoreBreakdown,
        startTime: offsetStart,
        endTime: offsetStart + duration,
        duration,
        videoUrl: null,
        thumbnailUrl: thumb,
        sourceTitle: `Vidéo YouTube (${videoId})`,
        sourceUrl: config.youtubeUrl,
        captionText: tpl.captionText,
        hashtags: tpl.hashtags,
        reason: tpl.reason,
        transcriptExcerpt: tpl.transcriptExcerpt,
        captionStyle: config.captionStyle,
        framingMode: config.framingMode,
        musicPreset: config.musicPreset,
        watermarkText: config.watermarkText,
        titleOverlayMode: config.addHookBanner ? config.titleOverlayMode : "none",
        montageMode: "best_moments",
        createdAt: new Date().toISOString(),
        isDemo: true,
      };
    });
}
