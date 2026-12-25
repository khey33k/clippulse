import json
import math
import os
import re
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_POLLINATIONS_LOCK = threading.Lock()
_POLLINATIONS_LAST_TS = 0.0

import httpx

from models import (
    CaptionStyle,
    MusicPreset,
    TitleOverlayMode,
    TranscriptSegment,
)
from services.character_animator import render_animated_character_scene
from services.editor import (
    _build_concat_caption_stream,
    _escape_ffmpeg_path,
    _find_bold_font_path,
    ffmpeg_supports_ass,
    generate_tiktok_ass_file,
    resolve_ffmpeg_bin,
)
from services.music import prepare_background_music
from services.voiceover import synthesize_french_voiceover, synthesize_scenes_voiceover
from services.youtube import _ytdlp_cookie_args, _ytdlp_js_args

CURATED_STORY_IDEAS: List[Dict[str, Any]] = [
    {
        "id": "story-prisonnier-banque",
        "category": "mystere",
        "title": "Chaque nuit, ce prisonnier s'évade de sa cellule... pour rentrer dormir avant l'aube",
        "hook": "IL S'ÉVADE CHAQUE NUIT ET REVIENT EN PRISON",
        "duration_rec": 60,
        "music_rec": "suspense_story",
        "why": "Format fable 2D illustrée ultra-viral (@curioclips31) avec chute géniale sur les 30 sacs d'or.",
    },
    {
        "id": "story-petrov-1983",
        "category": "histoire",
        "title": "1983 : L'homme qui a empêché la 3e Guerre Mondiale en 4 minutes (Histoire Vraie)",
        "hook": "HISTOIRE VRAIE N°01 • 4 MINUTES AVANT L'APOCALYPSE",
        "duration_rec": 60,
        "music_rec": "suspense_story",
        "why": "Format Pixel Art Rétro Rouge (@pixels.stories.fr) avec chrono tendu seconde par seconde.",
    },
    {
        "id": "story-sac-argent",
        "category": "psycho",
        "title": "Si tu trouves un sac rempli d'argent : deux choses peuvent t'arriver",
        "hook": "DEUX CHOSES PEUVENT T'ARRIVER",
        "duration_rec": 45,
        "music_rec": "suspense_story",
        "why": "Format dilemme à choix multiples (@dabydetsvet72) avec rétention maximale jusqu'au twist.",
    },
    {
        "id": "story-vtc-nuit",
        "category": "mystere",
        "title": "Ce chauffeur VTC a verrouillé les portes de sa voiture à 2h du matin",
        "hook": "NE MONTE JAMAIS SANS VÉRIFIER LA PLAQUE",
        "duration_rec": 55,
        "music_rec": "suspense_story",
        "why": "Format thriller POV nocturne (@sixieme.sens.fr) qui déclenche des milliers de commentaires.",
    },
    {
        "id": "story-anvers",
        "category": "mystere",
        "title": "Le braquage impossible des diamants d'Anvers (100M€ volés sans arme)",
        "hook": "100 MILLIONS VOLÉS SANS UNE SEULE ARME",
        "duration_rec": 60,
        "music_rec": "suspense_story",
        "why": "Twist incroyable sur la sécurité biométrique déjouée avec de la laque à cheveux.",
    },
    {
        "id": "story-pnl-silence",
        "category": "rap",
        "title": "Comment PNL a conquis la France sans jamais faire une seule interview TV",
        "hook": "ZERO INTERVIEW, MILLIARDS DE STREAMS",
        "duration_rec": 45,
        "music_rec": "luxury_trap",
        "why": "Stratégie marketing géniale basée sur la rareté et l'esthétique cinéma.",
    },
    {
        "id": "story-titanic-cle",
        "category": "histoire",
        "title": "La petite clé oubliée qui aurait pu empêcher le naufrage du Titanic",
        "hook": "UNE SIMPLE CLÉ A COULÉ LE TITANIC",
        "duration_rec": 45,
        "music_rec": "suspense_story",
        "why": "Détail historique méconnu qui déclenche énormément de partages & commentaires.",
    },
    {
        "id": "story-netflix-blockbuster",
        "category": "business",
        "title": "Le jour où Blockbuster a ri au nez de Netflix pour 50 millions de dollars",
        "hook": "LA PIRE ERREUR BUSINESS DE L'HISTOIRE",
        "duration_rec": 45,
        "music_rec": "luxury_trap",
        "why": "Format revanche business ultra-performant sur les Pour Toi.",
    },
    {
        "id": "story-psycho-3sec",
        "category": "psycho",
        "title": "L'effet psychologique caché qui fait que tu ne peux pas oublier quelqu'un",
        "hook": "TON CERVEAU TE PIÈGE SANS QUE TU SACHES",
        "duration_rec": 30,
        "music_rec": "lofi_podcast",
        "why": "Taux d'enregistrement (favoris) très élevé sur TikTok & Reels.",
    },
    {
        "id": "story-jordan-nike",
        "category": "sport",
        "title": "Comment Nike a payé les amendes de Michael Jordan pour créer un empire",
        "hook": "5000$ D'AMENDE PAR MATCH... UN COUP DE GÉNIE",
        "duration_rec": 45,
        "music_rec": "phonk_drive",
        "why": "Histoire de rébellion + chiffre choc dès la 2e seconde.",
    },
]


def _extract_json_obj(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not m:
        raise ValueError("JSON introuvable")
    return json.loads(m.group(0))


def _call_llm_json(prompt: str) -> Dict[str, Any]:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.65,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return _extract_json_obj(text)

    if openai_key:
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": model,
            "temperature": 0.65,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Tu es un scénariste TikTok viral. Réponds uniquement en JSON valide."},
                {"role": "user", "content": prompt},
            ],
        }
        headers = {"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"}
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            text = resp.json()["choices"][0]["message"]["content"]
            return _extract_json_obj(text)

    raise RuntimeError("NO_LLM_KEY")


def generate_story_ideas(category: str = "all") -> List[Dict[str, Any]]:
    base = [
        i for i in CURATED_STORY_IDEAS if category == "all" or i["category"] == category
    ]
    if not os.getenv("GEMINI_API_KEY") and not os.getenv("OPENAI_API_KEY"):
        return base

    prompt = f"""
Propose 4 idées ORIGINALES et ULTRA-VIRALES d'histoires à raconter en voix-off animée sur TikTok France (catégorie: {category}).
Chaque idée doit avoir un hook choc, un mystère ou un twist fort.
Réponds en JSON :
{{
  "ideas": [
    {{
      "id": "ia-1",
      "category": "{category if category != 'all' else 'mystere'}",
      "title": "Titre précis et intrigant de l'histoire",
      "hook": "HOOK COURT EN MAJUSCULES (5-7 mots)",
      "duration_rec": 45,
      "music_rec": "suspense_story",
      "why": "Pourquoi cette histoire explose la rétention sur TikTok"
    }}
  ]
}}
"""
    try:
        data = _call_llm_json(prompt)
        ai_ideas = data.get("ideas") or []
        return ai_ideas[:4] + base[:4]
    except Exception:
        return base


def generate_story_script(
    topic: str,
    target_duration: int = 45,
    source_context: str = "",
    animation_style: str = "ai_cinematic",
) -> Dict[str, Any]:
    target_words = max(70, int(target_duration * 2.6))
    # Sweet-spot pacing: 5 to 8 rich, distinct scenes (~6s per scene)
    scene_count = max(5, min(8, round(target_duration / 6.5)))

    style_brief = {
        "cartoon_2d": (
            "STYLE STORYBOOK CARTOON 2D (@curioclips31 / @1jour1histoireoff5) : "
            "Crée UN personnage principal récurrent reconnaissable (tenue + petit accessoire signature dans `visual_bible`, "
            "ex: 'charming 2D bold-outline storybook character with striped shirt and little cap') qui apparaît dans CHAQUE scène "
            "dans des décors variés (intérieur, rue, vue en coupe, gros plan). Termine par une chute / morale intelligente."
        ),
        "pixel_retro": (
            "STYLE HISTOIRE VRAIE PIXEL RÉTRO ROUGE (@pixels.stories.fr) : "
            "Ton documentaire tendu minute par minute. Ajoute dans le JSON `dossier_code` (ex: 'HISTOIRE VRAIE N°01'), "
            "`location_tag` (ex: 'MOSCOU • 1983' ou 'ANVERS • 2003') et `start_clock` (ex: '00:14:40'). "
            "Décris des plans graphiques forts à fort contraste (silhouettes, écrans radar, couloirs, plans rapprochés)."
        ),
        "thriller_pov": (
            "STYLE THRILLER POV / DILEMME (@sixieme.sens.fr / @dabydetsvet72) : "
            "Narration immersive à la 1re ou 2e personne ('Je...' ou 'Tu...'), ambiance nocturne tendue. "
            "Ajoute `twist_flash_text` (3-5 mots MAJUSCULES, ex: 'DEUX CHOSES PEUVENT ARRIVER' ou 'IL VERROUILLE LES PORTES') "
            "qui claque sur écran noir juste après la scène 1 !"
        ),
    }.get(
        animation_style,
        "STYLE CINÉMA DOCUMENTAIRE : plans cinématographiques réalistes variés collés mot pour mot à chaque scène.",
    )

    prompt = f"""
Écris un script TikTok/Reels ULTRA-CAPTIVANT en français pour une vidéo animée avec voix-off sur le sujet :
"{topic}"
{f"CONTEXTE SOURCE (vidéo/infos) : {source_context[:6000]}" if source_context else ""}

{style_brief}

OBJECTIFS :
- Durée cible : ~{target_duration} secondes (environ {target_words} mots au total).
- Découpe exactement en {scene_count} scènes dynamiques (1 à 2 phrases courtes, naturelles et fluides par scène).
- Scène 1 = HOOK CHOC de 3 secondes qui stoppe immédiatement le scroll (zéro intro molle type "Bonjour aujourd'hui").
- `visual_bible` : une phrase courte EN ANGLAIS décrivant l'univers visuel ET le personnage récurrent du sujet.
- RÈGLES STRICTES DE CORRESPONDANCE VISUELLE (100 % ANCRÉ À CHAQUE PHRASE) :
  - Chaque `visual_prompt` (EN ANGLAIS) doit décrire une **SCÈNE CONCRÈTE** qui illustre LITTÉRALEMENT ce que dit la `narration` de cette scène.
  - **INTERDICTION ABSOLUE** de crânes, monstres ou images abstraites hors-sujet !
  - Zéro texte dans l'image. Varie les plans (close-up, wide shot, cutaway/vue en coupe, over-the-shoulder).
- Chaque scène contient :
  - `chapter_badge` : micro-badge court (2-3 mots max, ex: "LE SILENCE", "LA STRATÉGIE", "LE TWIST")
  - `narration` : texte parlé fluide, naturel, oral en français (sans emojis ni astérisques !)
  - `visual_prompt` : description visuelle EN ANGLAIS ancrée 100 % à la phrase exacte de la scène (zéro texte dans l'image)
  - `broll_query` : requête de recherche vidéo documentaire EN ANGLAIS courte (3-5 mots)
  - `character_scene` : choisis une scène DIFFÉRENTE à chaque acte parmi "night_chase", "confrontation", "mystery_clue", "vault_heist", "shock_twist", "triumph_finale"
  - `motion` : alterne entre "zoom_in", "zoom_out", "pan_left", "pan_right"
  - `accent_hex` : couleur hex qui colle à l'ambiance (ex: "#FE2C55", "#25F4EE", "#F59E0B", "#8B5CF6")

Réponds UNIQUEMENT en JSON valide :
{{
  "title": "Titre court viral de la vidéo",
  "hook_text": "TITRE CHOC HAUT DE VIDÉO (4-7 mots)",
  "visual_bible": "Consistent protagonist & visual style in English",
  "dossier_code": "HISTOIRE VRAIE N°01",
  "location_tag": "PARIS • 2026",
  "start_clock": "00:14:40",
  "twist_flash_text": "DEUX CHOSES PEUVENT ARRIVER",
  "viral_score": 95,
  "score_breakdown": {{"hook": 97, "retention": 95, "emotion": 94, "pacing": 96}},
  "caption_text": "Légende TikTok engageante avec question pour commentaires",
  "hashtags": ["#pourtoi", "#fyp", "#storytime", "#incroyable", "#cliprd"],
  "reason": "Pourquoi ce storytelling va exploser sur les Pour Toi",
  "scenes": [
    {{
      "chapter_badge": "LE DÉBUT",
      "narration": "Texte parlé fluide sans emoji.",
      "visual_prompt": "Cinematic vertical 9:16 scene...",
      "broll_query": "short english visual keywords",
      "character_scene": "vault_heist",
      "motion": "zoom_in",
      "accent_hex": "#FE2C55"
    }}
  ]
}}
"""
    try:
        script = _call_llm_json(prompt)
        if script.get("scenes"):
            return script
    except Exception:
        pass

    # Clean deterministic fallback if no AI key configured
    return {
        "title": topic[:75],
        "hook_text": topic[:48].upper(),
        "viral_score": 92,
        "score_breakdown": {"hook": 93, "retention": 91, "emotion": 92, "pacing": 92},
        "caption_text": f"Tu connaissais cette histoire sur {topic} ? Dis-moi en commentaire !",
        "hashtags": ["#pourtoi", "#fyp", "#storytime", "#histoire", "#cliprd"],
        "reason": "Narration rythmée en 4 actes avec hook immédiat et chute mémorable.",
        "scenes": [
            {
                "chapter_badge": "LE SECRET",
                "narration": f"Presque personne ne connaît la vraie histoire derrière {topic}. Et pourtant, ce qui va suivre va te surprendre.",
                "visual_prompt": f"Cinematic dark moody vertical 9:16 scene illustrating {topic}, dramatic volumetric lighting, ultra detailed, no text",
                "motion": "zoom_in",
                "accent_hex": "#FE2C55",
            },
            {
                "chapter_badge": "LE CONTEXTE",
                "narration": "Tout commence au moment où tout le monde pensait que c'était impossible. Un seul détail a tout fait basculer.",
                "visual_prompt": f"Dramatic atmospheric film still related to {topic}, neon highlights, shallow depth of field, 9:16, no text",
                "motion": "pan_right",
                "accent_hex": "#25F4EE",
            },
            {
                "chapter_badge": "LE TWIST",
                "narration": "Personne ne l'avait vu venir. En quelques secondes, la situation s'est complètement retournée sous les yeux de tous.",
                "visual_prompt": f"Intense suspenseful climax artwork about {topic}, dramatic shadows and glowing embers, vertical 9:16, no text",
                "motion": "zoom_out",
                "accent_hex": "#F59E0B",
            },
            {
                "chapter_badge": "LA LEÇON",
                "narration": "Aujourd'hui encore, cette histoire reste l'une des plus folles jamais racontées. Abonne-toi pour la prochaine !",
                "visual_prompt": f"Epic cinematic final shot symbolizing {topic}, golden hour rim light, vertical 9:16 masterpiece, no text",
                "motion": "zoom_in",
                "accent_hex": "#8B5CF6",
            },
        ],
    }


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        return (254, 44, 85)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (254, 44, 85)


def _create_procedural_scene_art(
    out_png: Path,
    chapter_badge: str,
    title_hint: str,
    accent_hex: str,
    scene_idx: int,
    width: int = 1080,
    height: int = 1920,
) -> Path:
    """
    High-aesthetic procedural dark cinematic motion-graphic artwork fallback
    (guarantees gorgeous 9:16 visuals even if AI image endpoint is rate-limited/offline).
    """
    from PIL import Image, ImageDraw, ImageFilter, ImageFont  # type: ignore

    ar, ag, ab = _hex_to_rgb(accent_hex)
    img = Image.new("RGB", (width, height), (8, 8, 15))
    draw = ImageDraw.Draw(img)

    # Atmospheric radial light orbs
    orb_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(orb_layer)
    cx = int(width * (0.3 + 0.4 * ((scene_idx % 3) / 2.0)))
    cy = int(height * (0.28 + 0.14 * (scene_idx % 2)))
    od.ellipse([cx - 520, cy - 520, cx + 520, cy + 520], fill=(ar, ag, ab, 145))
    od.ellipse(
        [width - cx - 420, height - cy - 420, width - cx + 420, height - cy + 420],
        fill=(37, 244, 238, 85),
    )
    orb_layer = orb_layer.filter(ImageFilter.GaussianBlur(radius=140))
    img = Image.alpha_composite(img.convert("RGBA"), orb_layer).convert("RGBA")

    # Subtle architectural grid lines for pro documentary feel
    gd = ImageDraw.Draw(img)
    for y in range(0, height, 120):
        gd.line([(0, y), (width, y)], fill=(255, 255, 255, 10), width=1)
    for x in range(0, width, 120):
        gd.line([(x, 0), (x, height)], fill=(255, 255, 255, 10), width=1)

    # Glowing center documentary frame + chapter emblem
    font_path = _find_bold_font_path()
    big_font = ImageFont.truetype(font_path, 74) if font_path else ImageFont.load_default()
    sub_font = ImageFont.truetype(font_path, 42) if font_path else ImageFont.load_default()

    # Large translucent scene number watermark in background
    num_text = f"0{scene_idx + 1}"
    gd.text((90, 480), num_text, font=ImageFont.truetype(font_path, 260) if font_path else big_font, fill=(255, 255, 255, 18))

    # Central dramatic accent card
    card_y0, card_y1 = 760, 1140
    gd.rounded_rectangle([90, card_y0, width - 90, card_y1], radius=42, fill=(14, 14, 24, 195), outline=(ar, ag, ab, 180), width=4)

    clean_badge = re.sub(r"[^\w\s!?.,:'’\-À-ÖØ-öø-ÿŒœ#]", "", chapter_badge.upper()).strip() or f"ACTE {scene_idx + 1}"
    bb = gd.textbbox((0, 0), clean_badge, font=sub_font)
    bw = bb[2] - bb[0]
    gd.rounded_rectangle([(width - bw) // 2 - 30, card_y0 + 46, (width + bw) // 2 + 30, card_y0 + 114], radius=24, fill=(ar, ag, ab, 235))
    gd.text(((width - bw) // 2 - bb[0], card_y0 + 58 - bb[1]), clean_badge, font=sub_font, fill=(255, 255, 255, 255))

    clean_hint = re.sub(r"[^\w\s!?.,:'’\-À-ÖØ-öø-ÿŒœ]", "", title_hint).strip()[:52]
    if clean_hint:
        hb = gd.textbbox((0, 0), clean_hint, font=sub_font)
        hw = hb[2] - hb[0]
        gd.text(((width - hw) // 2 - hb[0], card_y0 + 190), clean_hint, font=sub_font, fill=(245, 245, 250, 235))

    img.convert("RGB").save(out_png, quality=92)
    return out_png


def _save_valid_image_as_jpg(
    raw_bytes: bytes, out_jpg: Path, crop_bottom_pct: float = 0.0
) -> Optional[Path]:
    """Validates image bytes with Pillow (min 300px) and writes a clean RGB JPEG."""
    if not raw_bytes or len(raw_bytes) < 8000:
        return None
    try:
        import io
        from PIL import Image  # type: ignore

        with Image.open(io.BytesIO(raw_bytes)) as im:
            im.load()
            w, h = im.size
            if w < 300 or h < 300:
                return None
            if crop_bottom_pct > 0.0:
                keep_h = max(256, int(h * (1.0 - min(0.18, crop_bottom_pct))))
                im = im.crop((0, 0, w, keep_h))
            im.convert("RGB").save(out_jpg, format="JPEG", quality=93)
        return out_jpg
    except Exception:
        return None


def _try_hf_spaces_flux(
    full_prompt: str,
    out_img: Path,
    hf_token: str,
    state: Dict[str, Any],
) -> Optional[Path]:
    """
    Calls free public FLUX.1 HuggingFace Spaces via Gradio SSE API (0 € / zero key!).
    Returns high-craft 9:16 AI illustrations in ~5-9s. Stops trying ZeroGPU spaces
    for the rest of the job immediately if IP quota is temporarily reached.
    """
    if state.get("hf_spaces_exhausted"):
        return None

    headers: Dict[str, str] = {}
    if hf_token:
        headers["Authorization"] = f"Bearer {hf_token}"

    spaces = [
        (
            "https://black-forest-labs-flux-1-schnell.hf.space/gradio_api/call/infer",
            [full_prompt[:420], 0, True, 768, 1344, 4],
        ),
        (
            "https://multimodalart-flux-1-merged.hf.space/gradio_api/call/infer",
            [full_prompt[:420], 0, True, 768, 1344, 3.5, 4],
        ),
        (
            "https://evalstate-flux1-schnell.hf.space/gradio_api/call/infer",
            [full_prompt[:420], 0, True, 576, 1024, 4],
        ),
    ]

    with httpx.Client(timeout=32.0, follow_redirects=True, headers=headers) as client:
        for endpoint, data in spaces:
            try:
                r = client.post(endpoint, json={"data": data}, timeout=12.0)
                if r.status_code != 200:
                    continue
                eid = r.json().get("event_id")
                if not eid:
                    continue
                r2 = client.get(f"{endpoint}/{eid}", timeout=32.0)
                if "event: error" in r2.text:
                    state["hf_spaces_exhausted"] = True
                    return None
                for line in r2.text.splitlines():
                    if line.startswith("data: "):
                        arr = json.loads(line[6:])
                        if isinstance(arr, list) and arr and isinstance(arr[0], dict):
                            img_url = arr[0].get("url")
                            if img_url:
                                img_resp = client.get(img_url, timeout=20.0)
                                saved = _save_valid_image_as_jpg(img_resp.content, out_img)
                                if saved:
                                    return saved
            except Exception:
                continue
    return None


def try_fetch_ai_illustration(
    visual_prompt: str,
    animation_style: str,
    scene_idx: int,
    out_img: Path,
    state: Optional[Dict[str, Any]] = None,
) -> Optional[Path]:
    """
    Generates a bespoke, unique 9:16 AI illustration for the scene via:
    1. HuggingFace Inference Router FLUX.1-schnell (if HF_TOKEN configured)
    2. Free public FLUX.1 Spaces (0 €, zero API key required!)
    3. Pollinations fallback
    """
    if animation_style == "youtube_broll":
        return None

    run_state = state if state is not None else {}

    if animation_style == "cartoon_2d":
        style_suffix = (
            "charming 2D French cartoon storybook illustration like Curioclips, clean bold black outlines, "
            "warm expressive flat colors, rich detailed interior or town background, appealing expressive character, "
            "vertical 9:16, no text, no watermark"
        )
    elif animation_style == "pixel_retro":
        style_suffix = (
            "high-contrast noir thriller dramatic graphic illustration, bold silhouettes and glowing light sources, "
            "retro computer terminal atmosphere, vertical 9:16, no text, no watermark"
        )
    elif animation_style == "thriller_pov":
        style_suffix = (
            "moody nocturnal POV thriller 2D stylized animation like Sixieme Sens, rain on glass, "
            "deep midnight blue shadows and warm dashboard glow, suspenseful framing, vertical 9:16, no text, no watermark"
        )
    elif animation_style == "comic_dark":
        style_suffix = (
            "dark graphic novel comic book illustration, bold ink shadows, neo-noir anime lighting, "
            "expressive character in action, vertical 9:16, no text, no watermark"
        )
    elif animation_style == "animated_character":
        style_suffix = (
            "3D stylized animated movie scene like Arcane and Spider-Verse, expressive animated character in action, "
            "vibrant cinematic rim lighting, ultra detailed, vertical 9:16, no text, no watermark"
        )
    else:
        style_suffix = (
            "cinematic Hollywood 35mm movie still, dramatic volumetric lighting, photorealistic, "
            "shallow depth of field, IMAX color grading, vertical 9:16, no text, no watermark"
        )

    full_prompt = f"{visual_prompt}, {style_suffix}"

    # 1. Optional HuggingFace free inference token (FLUX.1-schnell via HF Router + legacy fallback)
    hf_token = os.getenv("HF_TOKEN", "").strip()
    if hf_token and not run_state.get("hf_router_failed"):
        hf_endpoints = [
            "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
            "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell",
        ]
        for hf_url in hf_endpoints:
            try:
                with httpx.Client(timeout=35.0, follow_redirects=True) as client:
                    r = client.post(
                        hf_url,
                        headers={"Authorization": f"Bearer {hf_token}"},
                        json={"inputs": full_prompt[:450]},
                    )
                    if r.status_code == 200 and "image" in r.headers.get("content-type", ""):
                        saved = _save_valid_image_as_jpg(r.content, out_img)
                        if saved:
                            return saved
                    elif r.status_code in (401, 402, 403):
                        run_state["hf_router_failed"] = True
                        break
            except Exception:
                continue

    # 2. Pollinations AI 9:16 (serialized with 1.2s spacing so parallel threads NEVER trigger 429!)
    global _POLLINATIONS_LAST_TS
    if not run_state.get("pollinations_exhausted"):
        encoded = urllib.parse.quote(full_prompt[:460])
        seed = 2026 + scene_idx * 197
        for attempt in range(2):
            with _POLLINATIONS_LOCK:
                gap = time.time() - _POLLINATIONS_LAST_TS
                if gap < 1.25:
                    time.sleep(1.25 - gap)
                _POLLINATIONS_LAST_TS = time.time()
            url = (
                f"https://image.pollinations.ai/prompt/{encoded}"
                f"?width=768&height=1344&model=flux&nologo=true&seed={seed + attempt * 31}"
            )
            try:
                with httpx.Client(
                    timeout=28.0,
                    follow_redirects=True,
                    headers={"User-Agent": "ClipPulseStudio/3.0"},
                ) as client:
                    res = client.get(url)
                    if res.status_code == 402:
                        run_state["pollinations_exhausted"] = True
                        break
                    if res.status_code == 429:
                        time.sleep(2.5)
                        continue
                    if res.status_code == 200 and "image" in res.headers.get("content-type", ""):
                        saved = _save_valid_image_as_jpg(res.content, out_img, crop_bottom_pct=0.09)
                        if saved:
                            return saved
            except Exception:
                continue

    # 3. Free public FLUX.1 Spaces fallback
    space_img = _try_hf_spaces_flux(full_prompt, out_img, hf_token, run_state)
    if space_img is not None:
        return space_img

    return None


def _resolve_ytdlp_bin() -> str:
    venv_bin = Path(__file__).resolve().parent.parent / ".venv" / "bin" / "yt-dlp"
    if venv_bin.exists():
        return str(venv_bin)
    return "yt-dlp"


def _fetch_unique_scene_broll(
    query: str,
    duration_sec: float,
    out_mp4: Path,
    out_w: int,
    out_h: int,
    work_dir: Path,
    scene_idx: int,
    used_video_ids: set,
    state_lock: Optional[Any] = None,
) -> Optional[Path]:
    """
    Fetches a 100% UNIQUE, real HD cinematic video clip matching the scene's exact
    topic via yt-dlp --download-sections (only downloads ~10s of footage!), then
    crops 9:16 with cinema color grading and exact duration.
    """
    clean_q = re.sub(r"[^\w\s\-]", " ", query).strip()
    if len(clean_q) < 4:
        return None

    ytdlp = _resolve_ytdlp_bin()
    search_q = f"{clean_q} cinematic stock footage 4k"
    banned_words = (
        "sound effect",
        "sfx",
        "audio",
        "diy",
        "arduino",
        "how to",
        "tutorial",
        "review",
        "unboxing",
        "podcast",
        "reaction",
        "gameplay",
        "minecraft",
        "roblox",
        "fortnite",
        "gta",
        "avengers",
        "iron man",
        "marvel",
        "spiderman",
        "batman",
        "superhero",
        "movie clip",
        "trailer",
        "lyrics",
        "karaoke",
    )

    try:
        meta_cmd = [
            ytdlp,
            "--no-playlist",
            "--flat-playlist",
            "--dump-json",
            f"ytsearch8:{search_q}",
        ]
        meta_res = subprocess.run(meta_cmd, capture_output=True, text=True, timeout=14, check=False)
        if meta_res.returncode != 0:
            return None

        chosen_url: Optional[str] = None
        chosen_id: Optional[str] = None
        chosen_dur: float = 60.0

        for line in meta_res.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue
            vid = str(item.get("id") or "").strip()
            dur = float(item.get("duration") or 0.0)
            title_low = str(item.get("title") or "").lower()
            if not vid:
                continue
            if any(bw in title_low for bw in banned_words):
                continue
            if 15.0 <= dur <= 720.0:
                if state_lock is not None:
                    with state_lock:
                        if vid in used_video_ids:
                            continue
                        used_video_ids.add(vid)
                else:
                    if vid in used_video_ids:
                        continue
                    used_video_ids.add(vid)
                chosen_id = vid
                chosen_url = f"https://www.youtube.com/watch?v={vid}"
                chosen_dur = dur
                break

        if not chosen_url or not chosen_id:
            return None

        raw_dl = work_dir / f"broll_raw_{scene_idx:02d}.mp4"
        if raw_dl.exists():
            raw_dl.unlink()

        start_s = min(max(8.0, chosen_dur * 0.22), max(5.0, chosen_dur - duration_sec - 4.0))
        end_s = min(chosen_dur - 1.0, start_s + max(duration_sec + 2.5, 9.0))
        fmt_sec = lambda s: f"{int(s // 60)}:{int(s % 60):02d}"

        dl_cmd = [
            ytdlp,
            "--no-playlist",
            *_ytdlp_js_args(),
            *_ytdlp_cookie_args(),
            "--extractor-args",
            "youtube:player_client=default,-visionos",
            "--download-sections",
            f"*{fmt_sec(start_s)}-{fmt_sec(end_s)}",
            "-f",
            "bestvideo[height<=720][ext=mp4]/best[height<=720][ext=mp4]/best[height<=720]",
            "-o",
            str(raw_dl),
            chosen_url,
        ]
        subprocess.run(dl_cmd, capture_output=True, text=True, timeout=26, check=False)
        if not raw_dl.exists() or raw_dl.stat().st_size < 25000:
            return None

        _cut_broll_segment(raw_dl, 0.2, duration_sec, out_mp4, out_w, out_h)
        if out_mp4.exists() and out_mp4.stat().st_size > 25000:
            return out_mp4
    except Exception:
        return None
    return None


def _fetch_unique_openverse_photo(
    query: str,
    out_img: Path,
    used_photo_urls: set,
    state_lock: Optional[Any] = None,
) -> Optional[Path]:
    """
    Ultra-fast (~0.7s) free Creative Commons high-res photography search via Openverse API.
    Guarantees a 100% unique visual per scene with zero API key required.
    """
    clean_q = re.sub(r"[^\w\s\-]", " ", query).strip()
    if len(clean_q) < 3:
        return None
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            r = client.get(
                "https://api.openverse.org/v1/images/",
                params={"q": clean_q[:80], "page_size": 8},
                headers={"User-Agent": "ClipPulse/1.5"},
            )
            if r.status_code != 200:
                return None
            results = r.json().get("results") or []
            for item in results:
                img_url = str(item.get("url") or "").strip()
                if not img_url or img_url.lower().endswith(".svg"):
                    continue
                if state_lock is not None:
                    with state_lock:
                        if img_url in used_photo_urls:
                            continue
                        used_photo_urls.add(img_url)
                else:
                    if img_url in used_photo_urls:
                        continue
                    used_photo_urls.add(img_url)
                try:
                    ir = client.get(img_url, timeout=10.0)
                    if ir.status_code == 200:
                        saved = _save_valid_image_as_jpg(ir.content, out_img)
                        if saved:
                            return saved
                except Exception:
                    continue
    except Exception:
        return None
    return None


def _apply_pixel_retro_dither(in_img: Path, out_img: Path) -> Path:
    """
    Transforms any scene illustration into authentic @pixels.stories.fr (st_04)
    black + neon crimson/magenta 4x4 Bayer ordered-dithered retro CRT pixel art!
    """
    import numpy as np
    from PIL import Image  # type: ignore

    im = Image.open(in_img).convert("RGB")
    # Downsample to crisp pixel-art grid (~216x384 -> 5x crisp pixel blocks at 1080x1920!)
    pw, ph = 216, 384
    im_s = im.resize((pw, ph), Image.Resampling.LANCZOS)
    arr = np.asarray(im_s, dtype=np.float32)
    # Luminance with high-contrast S-boost so silhouettes & focal highlights pop cleanly
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
    lum = np.clip((lum - 0.10) / 0.82, 0.0, 1.0) ** 0.92

    bayer4 = (
        np.array(
            [
                [0, 8, 2, 10],
                [12, 4, 14, 6],
                [3, 11, 1, 9],
                [15, 7, 13, 5],
            ],
            dtype=np.float32,
        )
        / 16.0
        - 0.5
    )
    tile_b = np.tile(bayer4, (ph // 4 + 1, pw // 4 + 1))[:ph, :pw]
    dithered = np.clip(lum + tile_b * 0.24, 0.0, 1.0)

    # 4-tone obsidian -> deep crimson -> electric neon red-pink -> crisp rose-white phosphor!
    palette = np.array(
        [
            [7, 4, 11],
            [115, 14, 42],
            [238, 38, 86],
            [255, 218, 232],
        ],
        dtype=np.uint8,
    )
    idx = np.clip((dithered * 3.0 + 0.5).astype(np.int32), 0, 3)
    px_rgb = palette[idx]

    # Nearest-neighbor crisp pixel upscale to 1080x1920 + subtle dark CRT scanlines every 5px!
    up = np.asarray(
        Image.fromarray(px_rgb, mode="RGB").resize((1080, 1920), Image.Resampling.NEAREST),
        dtype=np.float32,
    )
    up[::5, :, :] *= 0.80
    Image.fromarray(np.clip(up, 0, 255).astype(np.uint8), mode="RGB").save(out_img, quality=94)
    return out_img


def _build_pixel_retro_hud_png(
    dossier_code: str,
    location_tag: str,
    clock_text: str,
    out_png: Path,
) -> Optional[Path]:
    """
    Renders the signature @pixels.stories.fr (st_04) crimson HUD overlay:
    - Top-left glowing crimson pill ('HISTOIRE VRAIE N°01')
    - Top-right blinking red REC dot + clock & location ('00:14:47 • MOSCOU 1983')
    """
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont  # type: ignore
    except ImportError:
        return None

    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    glow = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    gdraw = ImageDraw.Draw(glow)

    mono_candidates = [
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/SFNSMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ]
    mono_fp = next((p for p in mono_candidates if Path(p).exists()), None) or _find_bold_font_path()
    f_badge = ImageFont.truetype(mono_fp, 28) if mono_fp else ImageFont.load_default()
    f_clock = ImageFont.truetype(mono_fp, 26) if mono_fp else ImageFont.load_default()

    # Top-left dossier pill
    code = re.sub(r"[^\w\s°#\-•À-ÖØ-öø-ÿ]", "", (dossier_code or "HISTOIRE VRAIE N°01").upper()).strip()[:26]
    bb = draw.textbbox((0, 0), code, font=f_badge)
    bw, bh = bb[2] - bb[0], bb[3] - bb[1]
    x0, y0 = 46, 138
    x1, y1 = x0 + bw + 38, y0 + bh + 24
    gdraw.rounded_rectangle([x0, y0, x1, y1], radius=12, fill=(244, 38, 86, 185))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=12))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=12, fill=(22, 6, 14, 232), outline=(244, 42, 90, 250), width=3)
    draw.text((x0 + 19 - bb[0], y0 + 12 - bb[1]), code, font=f_badge, fill=(255, 224, 234, 255))

    # Top-right clock & location tag
    right_lbl = f"{clock_text.strip() or '00:14:47'}  {location_tag.strip().upper()[:18]}"
    rbb = draw.textbbox((0, 0), right_lbl, font=f_clock)
    rw, rh = rbb[2] - rbb[0], rbb[3] - rbb[1]
    rx = 1080 - 46 - rw
    ry = 148
    # Red REC indicator dot
    draw.ellipse([rx - 26, ry + rh // 2 - 7, rx - 12, ry + rh // 2 + 7], fill=(255, 48, 88, 255))
    draw.text((rx - rbb[0], ry - rbb[1]), right_lbl, font=f_clock, fill=(255, 212, 224, 238))

    # Subtle framing scanline bars top & bottom
    draw.line([(46, 206), (1034, 206)], fill=(244, 42, 90, 95), width=2)
    img.save(out_png)
    return out_png


def _try_gemini_story_svg_art(
    scene: Dict[str, Any],
    scene_idx: int,
    topic: str,
    animation_style: str,
    visual_bible: str,
    out_img: Path,
) -> Optional[Path]:
    """
    Fast, 0 €, watermark-free bespoke 9:16 storybook illustration via Gemini 2.5 Flash SVG + resvg_py!
    Guarantees every Cartoon 2D / Pixel Retro / Thriller POV scene gets an illustration LITERALLY
    matching the spoken sentence even if external Flux/Pollinations APIs are rate-limited!
    """
    try:
        import resvg_py  # type: ignore
        from io import BytesIO
        from PIL import Image  # type: ignore
    except Exception:
        return None

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        return None

    narration = str(scene.get("narration") or "").strip()
    vprompt = str(scene.get("visual_prompt") or narration).strip()

    style_desc = {
        "cartoon_2d": (
            "charming bold-outline 2D French storybook cartoon (style @curioclips31 / @1jour1histoireoff5): "
            "warm detailed background scene, expressive cartoon character with crisp dark ink outlines (#1C1B22 stroke-width 5), "
            "vibrant warm colors, rich props"
        ),
        "pixel_retro": (
            "dramatic high-contrast noir silhouette illustration (will be Bayer-dithered into red/black retro pixel art): "
            "strong stark light vs shadow contrast, bold recognizable silhouettes, radar screens, rooms, buildings, faces"
        ),
        "thriller_pov": (
            "moody nocturnal POV thriller 2D animation (style @sixieme.sens.fr): "
            "deep midnight blue night lighting, rain streaks, car interior or dark hallway, warm amber lamp or phone screen glow"
        ),
    }.get(
        animation_style,
        "cinematic stylized 2D graphic-novel illustration with dramatic volumetric lighting and expressive characters",
    )

    prompt = (
        f'Create ONE rich, full-bleed vertical 9:16 SVG illustration (viewBox="0 0 720 1280") '
        f'in this style: {style_desc}.\n'
        f'STORY TOPIC: "{topic}"\n'
        f'CONSISTENT CHARACTER / WORLD BIBLE: "{visual_bible}"\n'
        f'SCENE #{scene_idx + 1} NARRATION: "{narration}"\n'
        f'SCENE VISUAL TO DRAW: "{vprompt}"\n\n'
        'RULES:\n'
        '1. Fill the ENTIRE 720x1280 vertical canvas with a full rich background sky/room/environment + clear foreground subject!\n'
        '2. Use 45-80 clean vector shapes & <linearGradient>/<radialGradient> in <defs> so it looks like a polished studio cartoon frame.\n'
        '3. ZERO <text> or <tspan> elements (no words, no letters inside the artwork!).\n'
        '4. Output ONLY raw valid XML from <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 1280"> to </svg>.'
    )

    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
    try:
        with httpx.Client(timeout=42.0) as client:
            r = client.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.55, "maxOutputTokens": 4096},
                },
            )
            if r.status_code != 200:
                return None
            raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            m = re.search(r"<svg\b[^>]*>.*</svg>", raw, re.S | re.I)
            if not m:
                return None
            svg_s = re.sub(r"<text\b[^>]*>.*?</text>", "", m.group(0), flags=re.S | re.I)
            svg_s = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", svg_s)
            png_bytes = resvg_py.svg_to_bytes(svg_string=svg_s, width=1080, height=1920)
            if not png_bytes or len(png_bytes) < 4000:
                return None
            Image.open(BytesIO(png_bytes)).convert("RGB").save(out_img, format="JPEG", quality=93)
            return out_img
    except Exception:
        return None


def _build_twist_flash_png(flash_text: str, out_png: Path) -> Optional[Path]:
    """Renders the dramatic black-screen giant white text flash (@dabydetsvet72 'DEUX CHOSES PEUVENT ARRIVER')."""
    clean = re.sub(r"[^\w\s!?.,:'’\-À-ÖØ-öø-ÿŒœ]", "", (flash_text or "").upper()).strip()
    if not clean:
        return None
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont  # type: ignore
    except ImportError:
        return None
    img = Image.new("RGBA", (1080, 1920), (4, 4, 8, 255))
    glow = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    fp = _find_bold_font_path()
    font = ImageFont.truetype(fp, 86) if fp else ImageFont.load_default()
    draw = ImageDraw.Draw(img)
    gdraw = ImageDraw.Draw(glow)
    words = clean.split()
    lines: List[str] = []
    cur: List[str] = []
    for wd in words:
        cand = " ".join(cur + [wd])
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= 920 or not cur:
            cur.append(wd)
        else:
            lines.append(" ".join(cur))
            cur = [wd]
    if cur:
        lines.append(" ".join(cur))
    lines = lines[:3]
    line_h = 104
    y = 960 - (len(lines) * line_h) // 2
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        tx = (1080 - (bb[2] - bb[0])) // 2 - bb[0]
        gdraw.text((tx, y), ln, font=font, fill=(255, 255, 255, 190))
        y += line_h
    glow = glow.filter(ImageFilter.GaussianBlur(radius=16))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)
    y = 960 - (len(lines) * line_h) // 2
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        tx = (1080 - (bb[2] - bb[0])) // 2 - bb[0]
        draw.text((tx, y), ln, font=font, fill=(255, 255, 255, 255))
        y += line_h
    img.save(out_png)
    return out_png


def _animate_image_to_clip(
    image_path: Path,
    duration_sec: float,
    motion: str,
    out_mp4: Path,
    out_w: int,
    out_h: int,
    chapter_badge: str = "",
) -> Path:
    """
    Creates a dynamic 30fps viral TikTok animated clip from a still AI illustration or HD photo:
    - Smooth Ken Burns motion (zoom-in / zoom-out / dynamic pan)
    - Subtle cinema contrast/saturation polish + dark atmospheric vignette
    - Crisp flash/fade transition at cut start
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    fps = 30
    total_frames = max(15, int(math.ceil(duration_sec * fps)))

    if motion == "zoom_out":
        zp = f"zoompan=z='max(1.0,1.18-0.18*on/{total_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"
    elif motion == "pan_left":
        zp = f"zoompan=z='1.14':x='(iw-iw/zoom)*(1-on/{total_frames})':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"
    elif motion == "pan_right":
        zp = f"zoompan=z='1.14':x='(iw-iw/zoom)*(on/{total_frames})':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"
    else:
        zp = f"zoompan=z='min(1.18,1.0+0.18*on/{total_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"

    vf = (
        f"scale={int(out_w * 1.25)}:{int(out_h * 1.25)}:force_original_aspect_ratio=increase,"
        f"crop={int(out_w * 1.25)}:{int(out_h * 1.25)},"
        f"{zp},"
        f"eq=contrast=1.08:saturation=1.14:brightness=-0.01,"
        f"vignette=PI/5,"
        f"fade=t=in:st=0:d=0.16,format=yuv420p"
    )

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(image_path),
        "-vf",
        vf,
        "-t",
        f"{duration_sec:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur animation scène : {res.stderr[-300:]}")
    return out_mp4


def _cut_broll_segment(
    source_video: Path,
    start_sec: float,
    duration_sec: float,
    out_mp4: Path,
    out_w: int,
    out_h: int,
) -> Path:
    ffmpeg_bin = resolve_ffmpeg_bin()
    vf = (
        f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
        f"crop={out_w}:{out_h},fps=30,"
        f"eq=contrast=1.08:saturation=1.12:brightness=-0.03,"
        f"vignette=PI/5,"
        f"tpad=stop_mode=clone:stop_duration=4,"
        f"fade=t=in:st=0:d=0.15,format=yuv420p"
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{max(0.0, start_sec):.2f}",
        "-i",
        str(source_video),
        "-t",
        f"{duration_sec:.3f}",
        "-an",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "21",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur découpe B-roll : {res.stderr[-300:]}")
    return out_mp4


def _create_badge_overlay_png(badge_text: str, out_png: Path) -> Optional[Path]:
    clean = re.sub(r"[^\w\s!?.,:'’\-À-ÖØ-öø-ÿŒœ#]", "", badge_text.upper()).strip()
    if not clean:
        return None
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except ImportError:
        return None

    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fp = _find_bold_font_path()
    font = ImageFont.truetype(fp, 34) if fp else ImageFont.load_default()
    bb = draw.textbbox((0, 0), clean, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 28, 14
    x0 = (1080 - tw) // 2 - pad_x
    x1 = (1080 + tw) // 2 + pad_x
    y0 = 335
    y1 = y0 + th + pad_y * 2
    draw.rounded_rectangle([x0, y0, x1, y1], radius=22, fill=(15, 15, 25, 215), outline=(37, 244, 238, 220), width=3)
    draw.text(((1080 - tw) // 2 - bb[0], y0 + pad_y - bb[1]), clean, font=font, fill=(37, 244, 238, 255))
    img.save(out_png)
    return out_png


def render_animated_story_video(
    script: Dict[str, Any],
    voice_key: str,
    animation_style: str,
    caption_style: CaptionStyle,
    music_preset: MusicPreset,
    music_volume: float,
    music_auto_duck: bool,
    add_sfx_hook: bool,
    pacing_speed: float,
    title_overlay_mode: TitleOverlayMode,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
    source_video: Optional[Path] = None,
    source_duration: float = 0.0,
) -> Tuple[Path, Path, float]:
    """
    Renders a full animated 9:16 narrated story MP4:
    1. Neural French voiceover per scene with millisecond word timestamps
    2. Animated 9:16 AI illustrations (Ken Burns) or YouTube B-roll
    3. Zero-overlap karaoke captions + Hook/Title Banner + @clip.rd watermark
    4. Attention-grabbing background music + Sidechain Auto-Ducking
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    scenes = script.get("scenes") or []
    if not scenes:
        raise RuntimeError("Aucune scène générée pour l'histoire.")

    from concurrent.futures import ThreadPoolExecutor
    import threading
    from services.sfx import mix_sfx_events_into_wav
    from services.transitions import stitch_clips_with_transitions

    valid_scenes = [sc for sc in scenes if str(sc.get("narration") or "").strip()]
    if not valid_scenes:
        raise RuntimeError("Aucune narration valide générée.")

    visual_bible = str(script.get("visual_bible") or "").strip()

    # Shared thread-safe state to guarantee 100% UNIQUE visuals across every scene (ZERO repetition!)
    state_lock = threading.Lock()
    ai_state: Dict[str, Any] = {}
    used_video_ids: set = set()
    used_photo_urls: set = set()
    used_char_scenes: set = set()
    default_cycle = [
        "vault_heist",
        "mystery_clue",
        "confrontation",
        "night_chase",
        "shock_twist",
        "triumph_finale",
    ]
    motions_cycle = ["zoom_in", "pan_right", "zoom_out", "pan_left"]

    assigned_chars: List[str] = []
    for idx, sc in enumerate(valid_scenes):
        raw_char = str(sc.get("character_scene") or "").strip()
        if raw_char not in default_cycle or raw_char in used_char_scenes:
            remaining = [c for c in default_cycle if c not in used_char_scenes]
            chosen_c = remaining[0] if remaining else default_cycle[idx % len(default_cycle)]
        else:
            chosen_c = raw_char
        used_char_scenes.add(chosen_c)
        assigned_chars.append(chosen_c)

    # Pre-synthesize ALL story scene voiceovers in ONE Gemini TTS batch (or studio-mastered Edge fallback!)
    story_narrations = [str(sc.get("narration") or "").strip() for sc in valid_scenes]
    story_voice_paths = [work_dir / f"voice_{idx:02d}.mp3" for idx in range(len(valid_scenes))]
    pre_voices = synthesize_scenes_voiceover(
        narrations=story_narrations,
        out_mp3s=story_voice_paths,
        voice_key=voice_key,
        speed_multiplier=pacing_speed,
    )

    def _build_single_scene(idx: int) -> Tuple[int, Path, float, List[TranscriptSegment], Path]:
        scene = valid_scenes[idx]
        narration = story_narrations[idx]
        v_mp3, seg_dur, seg_phrases = pre_voices[idx]
        scene_dur = round(seg_dur + 0.14, 3)

        seg_mp4 = work_dir / f"scene_{idx:02d}.mp4"
        motion = str(scene.get("motion") or motions_cycle[idx % len(motions_cycle)])
        raw_prompt = str(scene.get("visual_prompt") or narration)
        visual_prompt = f"{raw_prompt}, {visual_bible}" if visual_bible else raw_prompt

        broll_query = str(scene.get("broll_query") or "").strip()
        if not broll_query:
            words = [w for w in re.findall(r"[A-Za-z0-9]+", raw_prompt) if len(w) > 3]
            broll_query = " ".join(words[:5]) or str(script.get("title") or "cinematic dark night")

        if animation_style == "youtube_broll" and source_video and source_video.exists():
            usable = max(0.0, source_duration - scene_dur - 0.5)
            broll_start = (usable * (idx + 0.5)) / max(1, len(valid_scenes))
            _cut_broll_segment(source_video, broll_start, scene_dur, seg_mp4, out_w, out_h)
            return idx, v_mp3, scene_dur, seg_phrases, seg_mp4

        # 1. Bespoke consistent AI illustration via FLUX.1 (HF Router / Free FLUX Spaces / Pollinations)
        art_path = try_fetch_ai_illustration(
            visual_prompt=visual_prompt,
            animation_style=animation_style,
            scene_idx=idx,
            out_img=work_dir / f"art_{idx:02d}.jpg",
            state=ai_state,
        )
        # 1b. Watermark-free 0 € Gemini 2.5 Flash bespoke 9:16 SVG Storybook Illustration fallback
        #     (guarantees 100% scene-matched Cartoon 2D / Pixel Retro / Thriller POV art even when Flux rate-limits!)
        if art_path is None and animation_style in ("cartoon_2d", "pixel_retro", "thriller_pov", "comic_dark"):
            art_path = _try_gemini_story_svg_art(
                scene=scene,
                scene_idx=idx,
                topic=str(script.get("title") or ""),
                animation_style=animation_style,
                visual_bible=visual_bible,
                out_img=work_dir / f"svg_art_{idx:02d}.jpg",
            )
        if art_path is not None:
            if animation_style == "pixel_retro":
                art_path = _apply_pixel_retro_dither(art_path, work_dir / f"px_art_{idx:02d}.jpg")
            _animate_image_to_clip(
                image_path=art_path,
                duration_sec=scene_dur,
                motion=motion,
                out_mp4=seg_mp4,
                out_w=out_w,
                out_h=out_h,
                chapter_badge=str(scene.get("chapter_badge") or ""),
            )
            return idx, v_mp3, scene_dur, seg_phrases, seg_mp4

        # 2. Unlimited 0 € real HD cinematic video B-roll matched to THIS exact scene (atomic thread-safe dedup)
        if animation_style != "pixel_retro":
            broll_ok = _fetch_unique_scene_broll(
                query=broll_query,
                duration_sec=scene_dur,
                out_mp4=seg_mp4,
                out_w=out_w,
                out_h=out_h,
                work_dir=work_dir,
                scene_idx=idx,
                used_video_ids=used_video_ids,
                state_lock=state_lock,
            )
            if broll_ok is not None:
                return idx, v_mp3, scene_dur, seg_phrases, seg_mp4

        # 3. Ultra-fast unique high-res photography (Openverse CC) + 30fps Ken Burns (atomic thread-safe dedup)
        photo_path = _fetch_unique_openverse_photo(
            query=broll_query,
            out_img=work_dir / f"photo_{idx:02d}.jpg",
            used_photo_urls=used_photo_urls,
            state_lock=state_lock,
        )
        if photo_path is not None:
            if animation_style == "pixel_retro":
                photo_path = _apply_pixel_retro_dither(photo_path, work_dir / f"px_photo_{idx:02d}.jpg")
            _animate_image_to_clip(
                image_path=photo_path,
                duration_sec=scene_dur,
                motion=motion,
                out_mp4=seg_mp4,
                out_w=out_w,
                out_h=out_h,
                chapter_badge=str(scene.get("chapter_badge") or ""),
            )
            return idx, v_mp3, scene_dur, seg_phrases, seg_mp4

        # 4. Offline-only fallback: strictly non-repeating 30fps graphic-novel scene (or dithered procedural for pixel_retro)
        if animation_style == "pixel_retro":
            proc = _create_procedural_scene_art(
                work_dir / f"proc_{idx:02d}.jpg",
                str(scene.get("chapter_badge") or f"ACTE {idx + 1}"),
                str(script.get("title") or ""),
                "#FF2A55",
                idx,
            )
            px_p = _apply_pixel_retro_dither(proc, work_dir / f"px_proc_{idx:02d}.jpg")
            _animate_image_to_clip(px_p, scene_dur, motion, seg_mp4, out_w, out_h)
            return idx, v_mp3, scene_dur, seg_phrases, seg_mp4
        render_animated_character_scene(
            scene_type=assigned_chars[idx],
            accent_hex=str(scene.get("accent_hex") or "#FE2C55"),
            duration_sec=scene_dur,
            out_mp4=seg_mp4,
            out_w=out_w,
            out_h=out_h,
        )
        return idx, v_mp3, scene_dur, seg_phrases, seg_mp4

    # Parallel scene generation (up to 3 workers -> ~2.5x-3x faster!)
    max_workers = 1 if low_mem else min(3, len(valid_scenes))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        scene_results = list(pool.map(_build_single_scene, range(len(valid_scenes))))
    scene_results.sort(key=lambda r: r[0])

    voice_files: List[Path] = []
    video_clips: List[Path] = []
    clip_durations: List[float] = []
    all_segments: List[TranscriptSegment] = []
    timeline_offset = 0.0

    for _idx, v_mp3, scene_dur, seg_phrases, seg_mp4 in scene_results:
        for ph in seg_phrases:
            all_segments.append(
                TranscriptSegment(
                    start=round(timeline_offset + ph.start, 3),
                    end=round(timeline_offset + ph.end, 3),
                    text=ph.text,
                )
            )
        voice_files.append(v_mp3)
        video_clips.append(seg_mp4)
        clip_durations.append(scene_dur)
        timeline_offset += scene_dur

    total_duration = round(timeline_offset, 2)

    # Stitch animated scenes with real FFmpeg xfade cinema transitions (100% synced!)
    raw_video = work_dir / "stitched_video.mp4"
    raw_video, transition_ts = stitch_clips_with_transitions(
        clip_paths=video_clips,
        clip_durations=clip_durations,
        out_mp4=raw_video,
        transition_dur=0.22,
        style="dynamic",
    )

    # Concatenate neural voiceover audio with subtle 0.14s breath padding between scenes
    a_inputs: List[str] = []
    a_filters: List[str] = []
    for i, vf in enumerate(voice_files):
        a_inputs.extend(["-i", str(vf)])
        a_filters.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur=0.14[a{i}]")
    concat_in = "".join(f"[a{i}]" for i in range(len(voice_files)))
    a_filters.append(f"{concat_in}concat=n={len(voice_files)}:v=0:a=1[vo_all]")
    full_voice = work_dir / "full_voice.wav"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            *a_inputs,
            "-filter_complex",
            ";".join(a_filters),
            "-map",
            "[vo_all]",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(full_voice),
        ],
        check=True,
        capture_output=True,
        timeout=90,
    )

    # Mix synced studio SFX (boom on hook + whoosh on every scene cut!)
    if add_sfx_hook:
        sfx_events: List[Tuple[float, str, float]] = [(0.02, "boom", 0.40)]
        for t_i, t_cut in enumerate(transition_ts):
            kind = "boom" if t_i == len(transition_ts) - 1 else "whoosh"
            vol = 0.36 if kind == "boom" else 0.42
            sfx_events.append((max(0.0, t_cut - 0.08), kind, vol))
        full_voice = mix_sfx_events_into_wav(full_voice, sfx_events, work_dir / "full_voice_sfx.wav")

    # Prepare background music bed
    music_file = prepare_background_music(
        preset=music_preset,
        duration_sec=total_duration,
        add_sfx_hook=add_sfx_hook,
        output_wav=work_dir / "story_bgm.wav",
        title=str(script.get("title") or ""),
    )

    # Generate subtitles + hook + @clip.rd watermark + Pack-05 signature overlays (Pixel Retro HUD / Thriller Twist Flash!)
    hook_text = str(script.get("hook_text") or script.get("title") or "")
    use_ass = ffmpeg_supports_ass()
    ass_path: Optional[Path] = None
    caption_concat: Optional[Path] = None
    hook_overlay: Optional[Tuple[Path, float, float]] = None
    watermark_png: Optional[Path] = None

    pixel_hud_png: Optional[Path] = None
    if animation_style == "pixel_retro":
        pixel_hud_png = _build_pixel_retro_hud_png(
            dossier_code=str(script.get("dossier_code") or "HISTOIRE VRAIE N°01"),
            location_tag=str(script.get("location_tag") or "DOSSIER SECRET"),
            clock_text=str(script.get("start_clock") or "00:14:47"),
            out_png=work_dir / "pixel_retro_hud.png",
        )

    twist_flash_png: Optional[Path] = None
    twist_flash_t: float = 0.0
    if animation_style == "thriller_pov" and len(clip_durations) >= 2:
        ftxt = str(script.get("twist_flash_text") or "").strip()
        if ftxt:
            twist_flash_png = _build_twist_flash_png(ftxt, work_dir / "thriller_twist_flash.png")
            twist_flash_t = max(1.8, float(clip_durations[0]) - 0.15)

    eff_story_title_mode: TitleOverlayMode = (
        "none" if animation_style == "pixel_retro" else title_overlay_mode
    )

    if use_ass:
        ass_path = generate_tiktok_ass_file(
            segments=all_segments,
            clip_start=0.0,
            clip_end=total_duration,
            pacing_speed=1.0,
            caption_style=caption_style,
            hook_text=hook_text,
            title_overlay_mode=eff_story_title_mode,
            watermark_text=watermark_text,
            output_ass=work_dir / "story.ass",
        )
    else:
        caption_concat, hook_overlay, watermark_png = _build_concat_caption_stream(
            segments=all_segments,
            clip_start=0.0,
            clip_end=total_duration,
            pacing_speed=1.0,
            final_duration=total_duration,
            caption_style=caption_style,
            hook_text=hook_text,
            title_overlay_mode=eff_story_title_mode,
            watermark_text=watermark_text,
            overlay_dir=work_dir / "story_overlays",
        )

    cmd = [ffmpeg_bin, "-y", "-i", str(raw_video), "-i", str(full_voice)]
    next_idx = 2

    music_idx: Optional[int] = None
    if music_file and music_file.exists():
        cmd.extend(["-stream_loop", "-1", "-t", f"{total_duration:.2f}", "-i", str(music_file)])
        music_idx = next_idx
        next_idx += 1

    cap_idx: Optional[int] = None
    if caption_concat and caption_concat.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(caption_concat)])
        cap_idx = next_idx
        next_idx += 1

    hook_idx: Optional[int] = None
    if hook_overlay:
        cmd.extend(["-loop", "1", "-i", str(hook_overlay[0])])
        hook_idx = next_idx
        next_idx += 1

    wm_idx: Optional[int] = None
    if watermark_png and watermark_png.exists():
        cmd.extend(["-loop", "1", "-i", str(watermark_png)])
        wm_idx = next_idx
        next_idx += 1

    px_hud_idx: Optional[int] = None
    if pixel_hud_png and pixel_hud_png.exists():
        cmd.extend(["-loop", "1", "-i", str(pixel_hud_png)])
        px_hud_idx = next_idx
        next_idx += 1

    twist_idx: Optional[int] = None
    if twist_flash_png and twist_flash_png.exists():
        cmd.extend(["-loop", "1", "-i", str(twist_flash_png)])
        twist_idx = next_idx
        next_idx += 1

    filter_parts: List[str] = []
    if ass_path:
        filter_parts.append(f"[0:v]ass='{_escape_ffmpeg_path(ass_path)}'[v0]")
        last_v = "v0"
    else:
        last_v = "0:v"
        if twist_idx is not None:
            t_s = max(0.5, twist_flash_t)
            t_e = min(total_duration - 0.3, t_s + 0.95)
            filter_parts.append(f"[{twist_idx}:v]scale={out_w}:{out_h}[tw_s]")
            filter_parts.append(f"[{last_v}][tw_s]overlay=0:0:shortest=1:enable='between(t,{t_s:.2f},{t_e:.2f})'[v_tw]")
            last_v = "v_tw"
        if cap_idx is not None:
            filter_parts.append(f"[{cap_idx}:v]scale={out_w}:{out_h},fps=30[cap_s]")
            filter_parts.append(f"[{last_v}][cap_s]overlay=0:0:shortest=1[v_cap]")
            last_v = "v_cap"
        if hook_idx is not None and hook_overlay:
            _, hs, he = hook_overlay
            filter_parts.append(f"[{hook_idx}:v]scale={out_w}:{out_h}[hook_s]")
            filter_parts.append(f"[{last_v}][hook_s]overlay=0:0:shortest=1:enable='between(t,{hs:.2f},{he:.2f})'[v_hook]")
            last_v = "v_hook"
        if px_hud_idx is not None:
            filter_parts.append(f"[{px_hud_idx}:v]scale={out_w}:{out_h}[px_s]")
            filter_parts.append(f"[{last_v}][px_s]overlay=0:0:shortest=1[v_px]")
            last_v = "v_px"
        if wm_idx is not None:
            filter_parts.append(f"[{wm_idx}:v]scale={out_w}:{out_h}[wm_s]")
            filter_parts.append(f"[{last_v}][wm_s]overlay=0:0:shortest=1[v_wm]")
            last_v = "v_wm"

    filter_parts.append(f"[{last_v}]format=yuv420p[vout]")

    # Audio mix: voice loudnorm + auto-ducked background music
    if music_idx is not None:
        vol = max(0.05, min(0.55, music_volume))
        fade_out = max(0.5, total_duration - 0.8)
        if music_auto_duck:
            filter_parts.append(
                f"[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9,asplit=2[vo_main][vo_sc];"
                f"[{music_idx}:a]volume={vol:.3f},afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out:.2f}:d=0.8[bgm_r];"
                f"[bgm_r][vo_sc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=260[bgm_d];"
                f"[vo_main][bgm_d]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        else:
            filter_parts.append(
                f"[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9[vo_main];"
                f"[{music_idx}:a]volume={vol:.3f},afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out:.2f}:d=0.8[bgm_r];"
                f"[vo_main][bgm_r]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
    else:
        filter_parts.append("[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9[aout]")

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-t",
            f"{total_duration:.2f}",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "22",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(output_mp4),
        ]
    )

    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=240)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur rendu Histoire Animée : {res.stderr[-450:]}")

    try:
        subprocess.run(
            [ffmpeg_bin, "-y", "-ss", "1.0", "-i", str(output_mp4), "-vframes", "1", "-q:v", "3", str(output_thumb)],
            capture_output=True,
            check=False,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        pass
    return output_mp4, output_thumb, total_duration
