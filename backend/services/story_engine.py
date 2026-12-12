import json
import math
import os
import re
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
from services.voiceover import synthesize_french_voiceover

CURATED_STORY_IDEAS: List[Dict[str, Any]] = [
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
    target_words = max(65, int(target_duration * 2.7))
    scene_count = max(4, min(7, round(target_duration / 9)))

    prompt = f"""
Écris un script TikTok/Reels ULTRA-CAPTIVANT en français pour une vidéo animée avec voix-off sur le sujet :
"{topic}"
{f"CONTEXTE SOURCE (vidéo/infos) : {source_context[:6000]}" if source_context else ""}

OBJECTIFS :
- Durée cible : ~{target_duration} secondes (environ {target_words} mots au total).
- Découpe exactement en {scene_count} scènes dynamiques.
- Scène 1 = HOOK CHOC de 3 secondes qui stoppe immédiatement le scroll (zéro intro molle type "Bonjour aujourd'hui").
- Chaque scène contient :
  - `chapter_badge` : micro-badge court (2-3 mots max, ex: "LE SECRET", "LE TWIST", "LA PREUVE", "LA CHUTE")
  - `narration` : texte fluide, oral, percutant en français naturel (sans emojis ni astérisques dans narration car lu par synthèse vocale !)
  - `visual_prompt` : description visuelle cinématographique EN ANGLAIS ultra-détaillée pour générer une illustration verticale 9:16 avec un personnage en action (ambiance dramatique, éclairage cinéma, zéro texte dans l'image)
  - `character_scene` : choisis la scène de personnage animé la plus adaptée parmi "night_chase" (fuite/course de nuit en ville), "confrontation" (face-à-face tendu 2 personnages sous projecteur), "mystery_clue" (enquêteur/personnage à la lampe torche devant un dossier secret), "vault_heist" (infiltration/plan/lasers/trésor), "shock_twist" (gros plan visage choqué + lignes d'impact), "triumph_finale" (sommet/victoire/chute épique)
  - `motion` : un parmi "zoom_in", "zoom_out", "pan_left", "pan_right"
  - `accent_hex` : couleur hex néon qui colle à l'ambiance de la scène (ex: "#FE2C55", "#25F4EE", "#F59E0B", "#8B5CF6")

Réponds UNIQUEMENT en JSON valide :
{{
  "title": "Titre court viral de la vidéo",
  "hook_text": "TITRE CHOC HAUT DE VIDÉO (4-7 mots)",
  "viral_score": 95,
  "score_breakdown": {{"hook": 97, "retention": 95, "emotion": 94, "pacing": 96}},
  "caption_text": "Légende TikTok engageante avec question pour commentaires",
  "hashtags": ["#pourtoi", "#fyp", "#storytime", "#incroyable", "#cliprd"],
  "reason": "Pourquoi ce storytelling va exploser sur les Pour Toi",
  "scenes": [
    {{
      "chapter_badge": "LE DÉBUT",
      "narration": "Texte parlé fluide sans emoji.",
      "visual_prompt": "Cinematic vertical 9:16 illustration...",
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


def try_fetch_ai_illustration(
    visual_prompt: str,
    animation_style: str,
    scene_idx: int,
    out_img: Path,
) -> Optional[Path]:
    """
    Tries optional HuggingFace FLUX.1-schnell (if HF_TOKEN set) or Pollinations.
    Returns None cleanly on 402/429 so caller renders a real 30fps animated character
    scene instead of a static text box!
    """
    if animation_style not in ("ai_cinematic", "comic_dark"):
        return None

    style_suffix = (
        "dark graphic novel comic book art, expressive character in action, bold ink shadows, neon rim lighting, vertical 9:16, no text"
        if animation_style == "comic_dark"
        else "cinematic movie still, expressive character in action, dramatic moody lighting, photorealistic, vertical 9:16, no text"
    )
    full_prompt = f"{visual_prompt}, {style_suffix}"

    # 1. Optional HuggingFace free inference token (FLUX.1-schnell via HF Router + legacy fallback)
    hf_token = os.getenv("HF_TOKEN", "").strip()
    if hf_token:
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
                    if r.status_code == 200 and "image" in r.headers.get("content-type", "") and len(r.content) > 15000:
                        out_img.write_bytes(r.content)
                        return out_img
            except Exception:
                continue

    # 2. Pollinations (note: anonymous quota may return 402 after 1st image -> falls back to 30fps animated character!)
    encoded = urllib.parse.quote(full_prompt[:450])
    seed = 1000 + scene_idx * 137
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1344&nologo=true&seed={seed}"
    try:
        with httpx.Client(timeout=18.0, follow_redirects=True) as client:
            res = client.get(url)
            ctype = res.headers.get("content-type", "")
            if res.status_code == 200 and "image" in ctype and len(res.content) > 15000:
                out_img.write_bytes(res.content)
                return out_img
    except Exception:
        pass

    return None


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
    Creates a smooth 30fps Ken Burns animated video segment from a still illustration
    (zoom-in / zoom-out / smooth pan) with subtle cinematic fade-in.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    fps = 30
    total_frames = max(15, int(math.ceil(duration_sec * fps)))

    # Smooth zoompan expression for lively TikTok animation
    if motion == "zoom_out":
        zp = f"zoompan=z='max(1.0,1.16-0.16*on/{total_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"
    elif motion == "pan_left":
        zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{total_frames})':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"
    elif motion == "pan_right":
        zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*(on/{total_frames})':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"
    else:
        zp = f"zoompan=z='min(1.16,1.0+0.16*on/{total_frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={out_w}x{out_h}:fps={fps}"

    vf = (
        f"scale={int(out_w * 1.25)}:{int(out_h * 1.25)}:force_original_aspect_ratio=increase,"
        f"crop={int(out_w * 1.25)}:{int(out_h * 1.25)},"
        f"{zp},fade=t=in:st=0:d=0.18,format=yuv420p"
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
        "22",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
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
        f"crop={out_w}:{out_h},fps=30,fade=t=in:st=0:d=0.15,format=yuv420p"
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{max(0.0, start_sec):.2f}",
        "-t",
        f"{duration_sec:.3f}",
        "-i",
        str(source_video),
        "-an",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "22",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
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

    voice_files: List[Path] = []
    video_clips: List[Path] = []
    all_segments: List[TranscriptSegment] = []
    timeline_offset = 0.0

    for idx, scene in enumerate(scenes):
        narration = str(scene.get("narration") or "").strip()
        if not narration:
            continue

        v_mp3 = work_dir / f"voice_{idx:02d}.mp3"
        _, seg_dur, seg_phrases = synthesize_french_voiceover(
            text=narration,
            out_mp3=v_mp3,
            voice_key=voice_key,
            speed_multiplier=pacing_speed,
        )
        # Small dramatic pause between scenes (0.15s)
        scene_dur = round(seg_dur + 0.12, 3)

        for ph in seg_phrases:
            all_segments.append(
                TranscriptSegment(
                    start=round(timeline_offset + ph.start, 3),
                    end=round(timeline_offset + ph.end, 3),
                    text=ph.text,
                )
            )
        voice_files.append(v_mp3)

        seg_mp4 = work_dir / f"scene_{idx:02d}.mp4"
        default_cycle = [
            "night_chase",
            "mystery_clue",
            "confrontation",
            "vault_heist",
            "shock_twist",
            "triumph_finale",
        ]
        char_scene = str(scene.get("character_scene") or default_cycle[idx % len(default_cycle)])

        if animation_style == "youtube_broll" and source_video and source_video.exists():
            usable = max(10.0, source_duration - scene_dur - 2.0)
            broll_start = (usable * (idx + 0.5)) / max(1, len(scenes))
            _cut_broll_segment(source_video, broll_start, scene_dur, seg_mp4, out_w, out_h)
        elif animation_style == "animated_character":
            render_animated_character_scene(
                scene_type=char_scene,
                accent_hex=str(scene.get("accent_hex") or "#FE2C55"),
                duration_sec=scene_dur,
                out_mp4=seg_mp4,
                out_w=out_w,
                out_h=out_h,
            )
        else:
            art_path = try_fetch_ai_illustration(
                visual_prompt=str(scene.get("visual_prompt") or narration),
                animation_style=animation_style,
                scene_idx=idx,
                out_img=work_dir / f"art_{idx:02d}.jpg",
            )
            if art_path is not None:
                _animate_image_to_clip(
                    image_path=art_path,
                    duration_sec=scene_dur,
                    motion=str(scene.get("motion") or "zoom_in"),
                    out_mp4=seg_mp4,
                    out_w=out_w,
                    out_h=out_h,
                    chapter_badge=str(scene.get("chapter_badge") or ""),
                )
            else:
                # Never fall back to boring text boxes: render a live 30fps animated character!
                render_animated_character_scene(
                    scene_type=char_scene,
                    accent_hex=str(scene.get("accent_hex") or "#FE2C55"),
                    duration_sec=scene_dur,
                    out_mp4=seg_mp4,
                    out_w=out_w,
                    out_h=out_h,
                )

        video_clips.append(seg_mp4)
        timeline_offset += scene_dur

    total_duration = round(timeline_offset, 2)

    # Concatenate animated video scenes
    v_list = work_dir / "v_concat.txt"
    v_list.write_text(
        "\n".join(f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in video_clips) + "\n",
        encoding="utf-8",
    )
    raw_video = work_dir / "stitched_video.mp4"
    subprocess.run(
        [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(v_list), "-c", "copy", str(raw_video)],
        check=True,
        capture_output=True,
    )

    # Concatenate neural voiceover audio with subtle 0.12s breath padding between scenes
    a_inputs: List[str] = []
    a_filters: List[str] = []
    for i, vf in enumerate(voice_files):
        a_inputs.extend(["-i", str(vf)])
        a_filters.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur=0.12[a{i}]")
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
    )

    # Prepare background music bed
    music_file = prepare_background_music(
        preset=music_preset,
        duration_sec=total_duration,
        add_sfx_hook=add_sfx_hook,
        output_wav=work_dir / "story_bgm.wav",
        title=str(script.get("title") or ""),
    )

    # Generate subtitles + hook + @clip.rd watermark
    hook_text = str(script.get("hook_text") or script.get("title") or "")
    use_ass = ffmpeg_supports_ass()
    ass_path: Optional[Path] = None
    caption_concat: Optional[Path] = None
    hook_overlay: Optional[Tuple[Path, float, float]] = None
    watermark_png: Optional[Path] = None

    if use_ass:
        ass_path = generate_tiktok_ass_file(
            segments=all_segments,
            clip_start=0.0,
            clip_end=total_duration,
            pacing_speed=1.0,
            caption_style=caption_style,
            hook_text=hook_text,
            title_overlay_mode=title_overlay_mode,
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
            title_overlay_mode=title_overlay_mode,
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

    filter_parts: List[str] = []
    if ass_path:
        filter_parts.append(f"[0:v]ass='{_escape_ffmpeg_path(ass_path)}'[v0]")
        last_v = "v0"
    else:
        last_v = "0:v"
        if cap_idx is not None:
            filter_parts.append(f"[{cap_idx}:v]scale={out_w}:{out_h},fps=30[cap_s]")
            filter_parts.append(f"[{last_v}][cap_s]overlay=0:0:shortest=1[v_cap]")
            last_v = "v_cap"
        if hook_idx is not None and hook_overlay:
            _, hs, he = hook_overlay
            filter_parts.append(f"[{hook_idx}:v]scale={out_w}:{out_h}[hook_s]")
            filter_parts.append(f"[{last_v}][hook_s]overlay=0:0:shortest=1:enable='between(t,{hs:.2f},{he:.2f})'[v_hook]")
            last_v = "v_hook"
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

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur rendu Histoire Animée : {res.stderr[-450:]}")

    subprocess.run(
        [ffmpeg_bin, "-y", "-ss", "1.0", "-i", str(output_mp4), "-vframes", "1", "-q:v", "3", str(output_thumb)],
        capture_output=True,
        check=False,
    )
    return output_mp4, output_thumb, total_duration
