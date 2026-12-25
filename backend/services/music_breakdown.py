"""
Music Video Breakdown Engine — Studio @decode.rap Documentary Pipeline.

Uses Gemini 2.5 Flash Multimodal Vision + timestamped lyrics to direct an 8–13 scene
editorial decoding alternating between:
- Real cinema-graded music video clips
- Full-volume real Lyric Breaks (music swells to 100% with golden italic serif lyrics!)
- Archival Wikipedia Polaroids, full-bleed B&W portrait stats, twin circular comparisons
- Frosted-glass pull-quote cards, kinetic word breakdowns (A ↓ B / red X stamp)
- 30fps starry-navy minimalist 2D vectors & bespoke 3-layer animated SVGs
- Studio human voiceover via single-call Gemini 2.5 Flash Preview TTS + 44.1kHz mastering
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from models import (
    CaptionStyle,
    MusicPreset,
    TitleOverlayMode,
    TranscriptSegment,
)
from services.breakdown_renderer import (
    extract_artist_portrait,
    fetch_archival_photo,
    load_breakdown_fonts,
    render_clip_overlay_scene_mp4,
    render_motion_graphics_scene_mp4,
)
from services.editor import resolve_ffmpeg_bin
from services.morale_svg_art import generate_layered_morale_svgs
from services.music import prepare_background_music
from services.voiceover import synthesize_scenes_voiceover

ANGLE_PROMPTS = {
    "all_secrets": "tous les secrets cachés, références historiques/culturelles, jeux de mots, doubles sens dans le titre/les paroles et symboles visuels que 99% des auditeurs ratent",
    "hidden_symbols": "les symboles cachés, métaphores visuelles, couleurs, objets, chiffres et doubles sens dans les paroles et l'image",
    "cinema_refs": "les références cinéma, figures historiques, manga, pop-culture et plans inspirés de films cultes",
    "story_theory": "l'histoire secrète racontée dans le son et le clip, les liens avec la vie de l'artiste et les théories les plus folles",
}

VALID_SCENE_TYPES = {
    "clip_hook",
    "clip_scene",
    "lyric_break",
    "polaroid_photo",
    "portrait_stat",
    "dual_compare",
    "quote_card",
    "typography_reveal",
    "vector_motion",
    "outro_question",
}

VALID_VECTOR_TEMPLATES = {
    "spotlight_podium",
    "group_highlight",
    "city_skyline",
    "open_book",
    "broken_chain",
    "custom_svg",
}


def _clean_song_label(source_title: str, channel: str) -> str:
    raw = re.sub(r"[\(\[][^\)\]]*[\)\]]", "", source_title or "")
    raw = re.sub(r"\b(clip\s+officiel|official\s+music\s+video|official\s+video|audio|lyrics|hd|4k)\b", "", raw, flags=re.I)
    raw = re.sub(r"\s+", " ", raw).strip(" -|•—:")
    if " - " in raw:
        parts = [p.strip() for p in raw.split(" - ", 1)]
        return f"{parts[0]} • {parts[1]}"[:34].upper()
    if channel and channel.lower() not in raw.lower():
        ch = re.sub(r"\s*-\s*topic$", "", channel, flags=re.I).strip()
        return f"{ch} • {raw}"[:34].upper()
    return (raw or "DÉCRYPTAGE CLIP")[:34].upper()


def extract_music_video_keyframes(
    source_video: Path, video_duration: float, work_dir: Path, count: int = 10
) -> List[Tuple[float, Path]]:
    """
    Extracts evenly-spaced visual frames from the real music video so Gemini 2.5 Flash
    Vision can literally SEE the scenes, artist portraits, symbols, clothing, and locations.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    frames_dir = work_dir / "keyframes"
    frames_dir.mkdir(parents=True, exist_ok=True)
    total = max(20.0, video_duration)
    usable_start = min(8.0, total * 0.05)
    usable_end = max(usable_start + 5.0, total * 0.94)

    keyframes: List[Tuple[float, Path]] = []
    for i in range(count):
        ts = usable_start + (usable_end - usable_start) * (i / max(1, count - 1))
        out_jpg = frames_dir / f"frame_{i:02d}.jpg"
        try:
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{ts:.2f}",
                    "-i",
                    str(source_video),
                    "-vframes",
                    "1",
                    "-vf",
                    "scale=512:-2",
                    "-q:v",
                    "4",
                    str(out_jpg),
                ],
                capture_output=True,
                check=False,
                timeout=20,
            )
        except subprocess.TimeoutExpired:
            continue
        if out_jpg.exists() and out_jpg.stat().st_size > 1000:
            keyframes.append((round(ts, 1), out_jpg))

    return keyframes


def _enforce_breakdown_variety(
    script: Dict[str, Any],
    source_title: str,
    channel: str,
    video_duration: float,
) -> Dict[str, Any]:
    """
    Guarantees a dynamic, @decode.rap-grade visual rhythm:
    - Never repeats identical motion templates back-to-back
    - Keeps valid timestamps inside [0, video_duration - 5]
    - Ensures opening is clip_hook and closing is outro_question
    """
    scenes = script.get("scenes") or []
    if not scenes:
        return script

    if not str(script.get("song_label") or "").strip():
        script["song_label"] = _clean_song_label(source_title, channel)

    max_ts = max(5.0, video_duration - 6.0)
    prev_type = ""
    used_vectors: set = set()
    lyric_breaks = 0

    for idx, sc in enumerate(scenes):
        st = str(sc.get("scene_type") or "clip_scene").strip().lower()
        if st not in VALID_SCENE_TYPES:
            st = "clip_scene"

        if idx == 0:
            st = "clip_hook"
        elif idx == len(scenes) - 1:
            st = "outro_question"
        elif st == "lyric_break":
            lyric_breaks += 1
            if lyric_breaks > 2:
                st = "quote_card"

        # Anti-repetition on consecutive scenes (allow clip_scene after lyric_break, avoid identical motion duplicates)
        if idx > 0 and st == prev_type and st not in ("clip_scene",):
            if st == "vector_motion":
                st = "quote_card"
            elif st == "polaroid_photo":
                st = "portrait_stat"
            else:
                st = "clip_scene"

        if st == "vector_motion":
            vtpl = str(sc.get("vector_template") or "spotlight_podium").strip().lower()
            if vtpl not in VALID_VECTOR_TEMPLATES or (vtpl != "custom_svg" and vtpl in used_vectors):
                vtpl = "custom_svg"
            if vtpl != "custom_svg":
                used_vectors.add(vtpl)
            sc["vector_template"] = vtpl
            if vtpl == "custom_svg" and len(str(sc.get("art_prompt") or "").strip()) < 15:
                sc["art_prompt"] = (
                    f"Minimalist flat 2D editorial vector icon illustrating: "
                    f"{str(sc.get('narration') or source_title)[:140]}"
                )

        try:
            ts = float(sc.get("clip_timestamp", (idx + 0.5) * (max_ts / max(1, len(scenes)))))
        except (TypeError, ValueError):
            ts = (idx + 0.5) * (max_ts / max(1, len(scenes)))
        sc["clip_timestamp"] = round(max(1.0, min(max_ts, ts)), 1)
        sc["scene_type"] = st
        prev_type = st

    return script


def analyze_music_video_with_vision(
    source_title: str,
    channel: str,
    video_duration: float,
    keyframes: List[Tuple[float, Path]],
    lyrics_excerpt: str,
    angle: str = "all_secrets",
    target_duration: int = 55,
    custom_focus: str = "",
) -> Dict[str, Any]:
    """
    Uses Gemini 2.5 Flash Multimodal Vision + timestamped lyrics to author an authentic
    @decode.rap-style French TikTok documentary breakdown (8–13 tightly paced scenes!).
    """
    angle_desc = ANGLE_PROMPTS.get(angle, ANGLE_PROMPTS["all_secrets"])
    song_label = _clean_song_label(source_title, channel)
    scene_count = max(8, min(13, round(target_duration / 5.2)))
    target_words = max(85, int(target_duration * 2.35))
    ts_summary = ", ".join(f"Image {i+1} = {ts}s" for i, (ts, _) in enumerate(keyframes))

    prompt = f"""Tu es le réalisateur & scénariste de la chaîne TikTok virale "@decode.rap" (vidéos à 2M+ vues qui décodent les paroles, références historiques, doubles sens et clips de Ninho, PNL, Damso, Booba, SCH, Orelsan, Travis Scott...).

MORCEAU / CLIP ANALYSÉ :
- Titre : "{source_title}"
- Artiste / Chaîne : "{channel}"
- Pilule chanson : "{song_label}"
- Durée : {video_duration:.0f}s
- Angle demandé : {angle_desc}
{f"- Précision utilisateur : {custom_focus}" if custom_focus else ""}
{f"- Paroles horodatées extraites :{chr(10)}{lyrics_excerpt[:3500]}" if lyrics_excerpt else ""}
- Images clés du clip (jointes ci-dessous) : {ts_summary}

MISSION :
Écris un décryptage **ULTRA-CAPTIVANT, CULTUREL ET RYTHMÉ** (~{target_duration}s, ~{target_words} mots au total) en EXACTEMENT {scene_count} scènes courtes (3 à 6 s chacune) qui alternent dynamiquement entre **le vrai clip**, **1 à 2 vrais Lyric Breaks où on laisse passer le son original pendant 3,5 s**, et **des visuels documentaires bleu nuit étoilé** (Polaroïd d'archive, portrait N&B + gros chiffre or, double cercle comparatif, carte citation, typographie cinétique, vecteurs 2D animés) !

TYPES DE SCÈNES DISPONIBLES (`scene_type`) — VARIE AU MAXIMUM (ZÉRO RÉPÉTITION CONSÉCUTIVE) :
1. `"clip_hook"` (OBLIGATOIRE en scène 1) : Question choc d'accroche sur le vrai clip (ex: "Pourquoi Ninho dit qu'il va peut-être mourir comme Malcolm ?").
2. `"lyric_break"` (1 ou 2 fois dans la vidéo !!) : La voix-off s'arrête 3,5 s et laisse jouer le VRAI morceau à 100 % à `clip_timestamp` ! Indique `narration: ""` (vide !), `duration_sec: 3.6`, et `lyric_lines: ["Ligne 1 exacte de la punchline", "Ligne 2 exacte"]`. Choisis un timestamp réel où cette punchline est chantée/rappée !
3. `"polaroid_photo"` : Photo d'archive style Polaroïd inclinée sur fond bleu nuit étoilé. Indique `photo_query` (nom exact Wikipédia FR/EN d'une vraie figure historique, lieu, film ou artiste ex: `"Malcolm X"`, `"Al Pacino"`, `"Tour Eiffel"`, `"Harlem"`) et `photo_caption` (court texte manuscrit sous la photo).
4. `"portrait_stat"` : Portrait plein écran N&B dramatique + GROS CHIFFRE / MOT OR & BLANC en haut (ex: `stat_gold: "39"`, `stat_white: "ANS"` ou `stat_white: "LITTLE"`, `stat_gold: "X"`, `strike_first: true`) + `photo_query` (ou vide pour l'artiste).
5. `"dual_compare"` : Deux portraits circulaires dorés côte à côte sur fond bleu nuit étoilé (gauche = `photo_query`, droite = l'artiste tiré du clip à `clip_timestamp`).
6. `"quote_card"` : Vrai plan sombre du clip + élégante carte citation vitrée en haut : `quote_text` (la punchline courte sans guillemets) et `quote_highlight` (1 mot clé doré dans cette citation).
7. `"typography_reveal"` : Révélation typographique géante sur fond bleu nuit étoilé ! Choisis `typo_mode` :
   - `"transform"` : `word_top` → flèche dorée `↓` → `word_bottom` (ex: `NINHO` ↓ `NIÑO`, `AU DD` ↓ `DEAL`)
   - `"strike_x"` : `word_top` barré d'une grande croix rouge `X` (effacement / rejet / rupture)
   - `"pair"` : deux noms empilés `word_top` (blanc) / `word_bottom` (or)
8. `"vector_motion"` : Scène vectorielle 2D minimaliste animée sur fond bleu nuit étoilé + pilule en haut (`pill_text` ex `"NEW YORK • 1965"` ou `"SON ANCIEN MOUVEMENT"`, `pill_style`: `"dark"` ou `"crimson"`). Choisis `vector_template` parmi :
   - `"spotlight_podium"` (discours, scène, prise de parole, micro)
   - `"group_highlight"` (trahison, entourage, faux amis, mouvement, isolement parmi le groupe)
   - `"city_skyline"` (quartier, ville, nuit, rue, cité, ascension urbaine)
   - `"open_book"` (apprentissage, écriture, autodidacte, histoire, dictionnaire, savoir)
   - `"broken_chain"` (libération, esclavage, rupture, chaînes)
   - `"custom_svg"` (pour TOUTE autre métaphore concrète -> écris un `art_prompt` EN ANGLAIS ultra-simple style flat 2D minimaliste bleu nuit/or, sans texte !)
9. `"clip_scene"` : Plan réel du clip (avec transition narration vers un `lyric_break`, ex: "Et écoute bien ce refrain...").
10. `"outro_question"` (OBLIGATOIRE en dernière scène) : Question finale courte qui déclenche les commentaires (`outro_top: "QUEL SON"`, `outro_bottom: "APRÈS ?"`, narration: "Et toi, quel son tu veux qu'on décode après ?").

RÈGLES DE QUALITÉ ABSOLUE :
- Français oral **naturel, posé, profond, style documentaire rap** — phrases courtes (8 à 16 mots max par scène hors lyric_break !), SANS emojis ni astérisques dans `narration`.
- `highlight_words` : 1 à 2 mots clés exacts de `narration` (surlignés en or `#F4B93B` dans les sous-titres).
- `clip_timestamp` : timestamp RÉEL entre 2 et {max(10, int(video_duration - 8))} s.
- Base-toi sur les VRAIES références culturelles/paroles de ce morceau (ne fabrique pas de faux faits historiques).

Réponds UNIQUEMENT en JSON valide :
{{
  "title": "Titre viral court (ex: Le secret caché derrière Malcolm de Ninho)",
  "song_label": "{song_label}",
  "hook_text": "ACCROCHE COURTE",
  "viral_score": 97,
  "score_breakdown": {{"hook": 98, "retention": 97, "emotion": 96, "pacing": 96}},
  "caption_text": "Légende courte + question pour les commentaires 👇",
  "hashtags": ["#pourtoi", "#fyp", "#decryptage", "#rapfrancais", "#clip", "#cliprd"],
  "reason": "Décryptage documentaire rythmé style @decode.rap avec extraits audio réels et visuels d'archive.",
  "scenes": [
    {{
      "scene_type": "clip_hook",
      "clip_timestamp": 12.0,
      "narration": "Pourquoi cet artiste lâche une phrase qui cache tout le sens du morceau ?",
      "highlight_words": ["phrase", "sens"]
    }},
    {{
      "scene_type": "lyric_break",
      "clip_timestamp": 22.0,
      "duration_sec": 3.6,
      "narration": "",
      "lyric_lines": ["Première ligne de la punchline", "Deuxième ligne marquante"]
    }}
  ]
}}
"""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"

        parts: List[Dict[str, Any]] = [{"text": prompt}]
        for _ts, jpg_path in keyframes[:8]:
            b64 = base64.b64encode(jpg_path.read_bytes()).decode("ascii")
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.55,
                "responseMimeType": "application/json",
            },
        }
        for attempt in range(3):
            try:
                with httpx.Client(timeout=65.0) as client:
                    resp = client.post(url, json=payload)
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                        time.sleep(1.8 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
                    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
                    if m:
                        parsed = json.loads(m.group(0))
                        if parsed.get("scenes"):
                            return _enforce_breakdown_variety(parsed, source_title, channel, video_duration)
            except Exception:
                if attempt < 2:
                    time.sleep(1.5)

    # Rich editorial fallback if no API key or temporary API failure
    step = max(8.0, (video_duration - 14.0) / 6.0)
    fallback = {
        "title": f"Le sens caché de {source_title[:52]}",
        "song_label": song_label,
        "hook_text": f"LE SECRET CACHÉ DE {song_label[:26]}",
        "viral_score": 95,
        "score_breakdown": {"hook": 97, "retention": 95, "emotion": 94, "pacing": 95},
        "caption_text": f"Tu avais compris tout le sens caché de {source_title} ? Dis-moi quel son tu veux ensuite 👇",
        "hashtags": ["#pourtoi", "#fyp", "#decryptage", "#rapfrancais", "#clip", "#cliprd"],
        "reason": "Décryptage documentaire rythmé avec visuels animés bleu nuit étoilé.",
        "scenes": [
            {
                "scene_type": "clip_hook",
                "clip_timestamp": round(min(video_duration * 0.08, 12.0), 1),
                "narration": f"Presque tout le monde écoute {source_title} sans voir le double sens caché dès les premières secondes.",
                "highlight_words": ["double", "caché"],
            },
            {
                "scene_type": "lyric_break",
                "clip_timestamp": round(min(video_duration * 0.18, 25.0), 1),
                "duration_sec": 3.4,
                "narration": "",
                "lyric_lines": [song_label, "Écoute bien ce passage clé…"],
            },
            {
                "scene_type": "vector_motion",
                "clip_timestamp": round(step * 2, 1),
                "vector_template": "city_skyline",
                "pill_text": "L'ORIGINE DU MORCEAU",
                "pill_style": "dark",
                "narration": "Derrière l'esthétique sombre du clip, chaque décor raconte une histoire de rue et d'ascension silencieuse.",
                "highlight_words": ["décor", "ascension"],
            },
            {
                "scene_type": "quote_card",
                "clip_timestamp": round(step * 3, 1),
                "quote_text": "Chaque plan du clip répond directement au texte",
                "quote_highlight": "texte",
                "narration": "Regarde bien l'image : la mise en scène oppose la lumière du succès et la méfiance de l'entourage.",
                "highlight_words": ["lumière", "méfiance"],
            },
            {
                "scene_type": "vector_motion",
                "clip_timestamp": round(step * 4, 1),
                "vector_template": "group_highlight",
                "pill_text": "L'ISOLEMENT AU SOMMET",
                "pill_style": "crimson",
                "narration": "Plus tu montes haut, moins tu peux faire confiance à ceux qui t'entourent vraiment.",
                "highlight_words": ["confiance", "sommet"],
            },
            {
                "scene_type": "outro_question",
                "clip_timestamp": round(step * 5, 1),
                "outro_top": "QUEL SON",
                "outro_bottom": "APRÈS ?",
                "narration": "Et toi, quel autre son ou clip tu veux qu'on décode après ?",
                "highlight_words": ["décode"],
            },
        ],
    }
    return _enforce_breakdown_variety(fallback, source_title, channel, video_duration)


def _phrases_to_editorial_blocks(
    phrases: List[TranscriptSegment], narration: str, seg_dur: float
) -> List[Tuple[float, float, str]]:
    """Groups word/phrase segments into crisp 2-4 word @decode.rap subtitle beats."""
    if not phrases:
        words = narration.split()
        if not words:
            return []
        chunk_sz = 3
        chunks = [" ".join(words[i : i + chunk_sz]) for i in range(0, len(words), chunk_sz)]
        per = seg_dur / float(max(1, len(chunks)))
        return [(round(i * per, 3), round((i + 1) * per, 3), ch) for i, ch in enumerate(chunks)]

    blocks: List[Tuple[float, float, str]] = []
    buf: List[str] = []
    b_start = phrases[0].start
    b_end = phrases[0].end
    for ph in phrases:
        cand = " ".join(buf + [ph.text]).strip()
        if buf and (len(cand) > 24 or len(cand.split()) > 4):
            blocks.append((b_start, b_end, " ".join(buf)))
            buf = [ph.text]
            b_start = ph.start
            b_end = ph.end
        else:
            buf.append(ph.text)
            b_end = ph.end
    if buf:
        blocks.append((b_start, max(b_end, seg_dur), " ".join(buf)))
    return blocks


def _make_silence_wav(dur_sec: float, out_wav: Path) -> Path:
    ffmpeg_bin = resolve_ffmpeg_bin()
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            f"{max(0.1, dur_sec):.3f}",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(out_wav),
        ],
        check=True,
        capture_output=True,
        timeout=25,
    )
    return out_wav


def _extract_song_excerpt_wav(
    source_video: Path, start_sec: float, dur_sec: float, out_wav: Path
) -> Optional[Path]:
    """Extracts the exact real song excerpt for a full-volume Lyric Break with buttery fades."""
    ffmpeg_bin = resolve_ffmpeg_bin()
    fade_out_st = max(0.2, dur_sec - 0.22)
    res = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{max(0.0, start_sec):.2f}",
            "-t",
            f"{max(0.5, dur_sec):.3f}",
            "-i",
            str(source_video),
            "-vn",
            "-af",
            f"aresample=44100,loudnorm=I=-13.5:TP=-1.5:LRA=9,aresample=44100,afade=t=in:st=0:d=0.18,afade=t=out:st={fade_out_st:.3f}:d=0.22",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(out_wav),
        ],
        capture_output=True,
        check=False,
        timeout=35,
    )
    if res.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 2000:
        return out_wav
    return None


def render_music_breakdown_video(
    source_video: Path,
    video_duration: float,
    script: Dict[str, Any],
    voice_key: str,
    audio_mode: str,  # "original_clip_audio" or "royalty_free_bed"
    music_preset: MusicPreset,
    music_volume: float,
    caption_style: CaptionStyle,
    pacing_speed: float,
    title_overlay_mode: TitleOverlayMode,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
) -> Tuple[Path, Path, float]:
    """
    Renders a studio-grade @decode.rap Music Video Breakdown MP4:
    - Single-batch human French voiceover (Gemini 2.5 Flash Preview TTS + 44.1kHz mastered Edge fallback)
    - Real full-volume Lyric Breaks synced 1:1 with the music video audio + golden italic lyrics
    - Archival Wikipedia Polaroids, B&W portrait stats, twin circular comparisons, frosted quote cards,
      kinetic word transforms, and 30fps starry-navy 2D vectors / bespoke 3-layer SVGs
    - Smooth cinema crossfades + synced micro-SFX + Apple Silicon VideoToolbox hardware encoding!
    """
    from services.sfx import mix_sfx_events_into_wav
    from services.transitions import stitch_clips_with_transitions

    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    scale = out_w / 1080.0
    fonts = load_breakdown_fonts(scale)
    work_dir.mkdir(parents=True, exist_ok=True)

    raw_scenes = script.get("scenes") or []
    if not raw_scenes:
        raise RuntimeError("Aucune séquence de décryptage générée.")

    song_label = str(script.get("song_label") or script.get("title") or "DÉCRYPTAGE").strip()

    # Keep only valid scenes (convert lyric_break to quote_card if royalty-free mode requested)
    scenes: List[Dict[str, Any]] = []
    for sc in raw_scenes:
        st = str(sc.get("scene_type") or "clip_scene").strip().lower()
        narr = str(sc.get("narration") or "").strip()
        if st == "lyric_break":
            if audio_mode != "original_clip_audio":
                # Royalty-free anti-copyright mode: turn lyric_break into spoken quote_card if it has text
                lyr = sc.get("lyric_lines") or []
                q_line = " / ".join(str(x) for x in lyr[:2]).strip() if isinstance(lyr, list) else str(lyr)
                if not narr and q_line:
                    sc = {
                        **sc,
                        "scene_type": "quote_card",
                        "quote_text": q_line[:74],
                        "narration": f"Écoute bien cette phase : {q_line[:110]}.",
                    }
                    scenes.append(sc)
                continue
            scenes.append(sc)
        elif narr:
            scenes.append(sc)

    if not scenes:
        raise RuntimeError("Aucune narration valide générée pour le décryptage du clip.")

    # 1. Pre-fetch archival Wikipedia photos, artist portraits, and any custom_svg 3-layer artwork in parallel!
    photos_dir = work_dir / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    photo_map: Dict[int, Path] = {}
    artist_portrait_path = extract_artist_portrait(
        source_video,
        timestamp=float(scenes[0].get("clip_timestamp") or min(12.0, video_duration * 0.15)),
        out_jpg=photos_dir / "artist_hero.jpg",
    )

    photo_jobs: List[Tuple[int, str, Path]] = []
    svg_targets: List[Tuple[str, int, Dict[str, Any]]] = []
    for idx, sc in enumerate(scenes):
        st = str(sc.get("scene_type") or "")
        pq = str(sc.get("photo_query") or "").strip()
        if st in ("polaroid_photo", "portrait_stat", "dual_compare") and pq:
            photo_jobs.append((idx, pq, photos_dir / f"arch_{idx:02d}.jpg"))
        if st == "vector_motion" and str(sc.get("vector_template") or "") == "custom_svg":
            svg_targets.append((f"bd_svg_{idx:02d}", idx, {**sc, "mood": "cool"}))

    svg_cache: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        photo_futs = [
            (idx, pool.submit(fetch_archival_photo, pq, dst, artist_portrait_path))
            for idx, pq, dst in photo_jobs
        ]
        svg_fut = (
            pool.submit(
                generate_layered_morale_svgs,
                svg_targets,
                song_label,
                max(520, int(760 * scale)),
                work_dir / "svgs",
            )
            if svg_targets
            else None
        )
        for idx, fut in photo_futs:
            try:
                p_res = fut.result(timeout=20)
                if p_res and p_res.exists():
                    photo_map[idx] = p_res
            except Exception:
                pass
        if svg_fut is not None:
            try:
                svg_cache = svg_fut.result(timeout=65) or {}
            except Exception:
                svg_cache = {}

    # 2. Synthesize ALL spoken scenes in ONE single human Gemini 2.5 Flash TTS batch!
    spoken_indices = [i for i, sc in enumerate(scenes) if str(sc.get("scene_type") or "") != "lyric_break"]
    spoken_texts = [str(scenes[i].get("narration") or "").strip() for i in spoken_indices]
    spoken_out_paths = [work_dir / f"bd_voice_{i:02d}.mp3" for i in spoken_indices]
    voice_results = synthesize_scenes_voiceover(
        narrations=spoken_texts,
        out_mp3s=spoken_out_paths,
        voice_key=voice_key,
        speed_multiplier=pacing_speed,
    )
    voice_by_idx: Dict[int, Tuple[Path, float, List[TranscriptSegment]]] = {
        idx: res for idx, res in zip(spoken_indices, voice_results)
    }

    # 3. Render every scene (real cinema clips, lyric breaks, Polaroids, portrait stats, dual compare,
    #    quote cards, kinetic typography, starry-navy 2D vectors) + build synchronized audio segments!
    video_segments: List[Path] = []
    scene_durations: List[float] = []
    voice_track_pieces: List[Tuple[Path, bool]] = []  # (audio_path, is_lyric_break_full_song)
    lyric_break_windows: List[Tuple[float, float]] = []
    sfx_events: List[Tuple[float, str, float]] = [(0.03, "boom", 0.30)]

    timeline_offset = 0.0
    motion_types = {"polaroid_photo", "portrait_stat", "dual_compare", "typography_reveal", "vector_motion"}

    for idx, sc in enumerate(scenes):
        st = str(sc.get("scene_type") or "clip_scene").strip().lower()
        clip_ts = float(sc.get("clip_timestamp") or min(max(2.0, video_duration - 10.0), idx * 14.0))
        seg_mp4 = work_dir / f"bd_scene_{idx:02d}.mp4"

        if st == "lyric_break":
            seg_dur = round(max(2.6, min(4.6, float(sc.get("duration_sec") or 3.5))), 3)
            safe_ts = max(0.0, min(max(0.0, video_duration - seg_dur - 0.8), clip_ts))
            render_clip_overlay_scene_mp4(
                source_video=source_video,
                clip_ts=safe_ts,
                scene_dur=seg_dur,
                scene=sc,
                blocks=[],
                fonts=fonts,
                out_w=out_w,
                out_h=out_h,
                song_label=song_label,
                watermark=watermark_text,
                out_mp4=seg_mp4,
                work_dir=work_dir,
                idx=idx,
            )
            excerpt_wav = _extract_song_excerpt_wav(
                source_video, safe_ts, seg_dur, work_dir / f"bd_lyric_{idx:02d}.wav"
            )
            if excerpt_wav is None:
                excerpt_wav = _make_silence_wav(seg_dur, work_dir / f"bd_lyric_sil_{idx:02d}.wav")
            voice_track_pieces.append((excerpt_wav, True))
            lyric_break_windows.append((timeline_offset, timeline_offset + seg_dur))
            video_segments.append(seg_mp4)
            scene_durations.append(seg_dur)
            timeline_offset += seg_dur
            continue

        v_mp3, v_dur, v_phrases = voice_by_idx[idx]
        pad_tail = 0.16
        seg_dur = round(v_dur + pad_tail, 3)
        blocks = _phrases_to_editorial_blocks(v_phrases, str(sc.get("narration") or ""), v_dur)
        safe_ts = max(0.0, min(max(0.0, video_duration - seg_dur - 0.8), clip_ts))

        if st in motion_types:
            render_motion_graphics_scene_mp4(
                scene=sc,
                scene_dur=seg_dur,
                abs_start_t=timeline_offset,
                blocks=blocks,
                fonts=fonts,
                out_w=out_w,
                out_h=out_h,
                song_label=song_label,
                watermark=watermark_text,
                out_mp4=seg_mp4,
                photo_path=photo_map.get(idx),
                artist_photo_path=artist_portrait_path,
                svg_layers=svg_cache.get(f"bd_svg_{idx:02d}"),
            )
            if st == "typography_reveal" and str(sc.get("typo_mode") or "") == "strike_x":
                sfx_events.append((round(timeline_offset + seg_dur * 0.28, 3), "boom", 0.36))
            elif st in ("polaroid_photo", "dual_compare"):
                sfx_events.append((round(timeline_offset + 0.05, 3), "shutter", 0.30))
            elif st == "portrait_stat":
                sfx_events.append((round(timeline_offset + 0.04, 3), "pop", 0.32))
        else:
            render_clip_overlay_scene_mp4(
                source_video=source_video,
                clip_ts=safe_ts,
                scene_dur=seg_dur,
                scene=sc,
                blocks=blocks,
                fonts=fonts,
                out_w=out_w,
                out_h=out_h,
                song_label=song_label,
                watermark=watermark_text,
                out_mp4=seg_mp4,
                work_dir=work_dir,
                idx=idx,
            )

        voice_track_pieces.append((v_mp3, False))
        video_segments.append(seg_mp4)
        scene_durations.append(seg_dur)
        timeline_offset += seg_dur

    total_duration = round(timeline_offset, 2)

    # 4. Stitch all scenes cleanly with crisp 0.16s editorial transitions + subtle whoosh SFX
    stitched_v = work_dir / "bd_stitched.mp4"
    stitched_v, tr_ts = stitch_clips_with_transitions(
        clip_paths=video_segments,
        clip_durations=scene_durations,
        out_mp4=stitched_v,
        transition_dur=0.16,
        style="breakdown",
    )
    for tc in tr_ts:
        # Don't drop a whoosh on top of a lyric break entrance (keep music transition clean!)
        if not any(abs(tc - lb_s) < 0.25 for lb_s, _ in lyric_break_windows):
            sfx_events.append((max(0.0, round(tc - 0.06, 3)), "whoosh", 0.24))

    # 5. Stitch primary audio (human voiceover on spoken acts + 100% real song excerpts on Lyric Breaks!)
    a_inputs: List[str] = []
    a_filters: List[str] = []
    for i, (ap, is_lyric) in enumerate(voice_track_pieces):
        a_inputs.extend(["-i", str(ap)])
        if is_lyric:
            a_filters.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}]")
        else:
            a_filters.append(
                f"[{i}:a]highpass=f=75,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur=0.16[a{i}]"
            )
    concat_in = "".join(f"[a{i}]" for i in range(len(voice_track_pieces)))
    a_filters.append(f"{concat_in}concat=n={len(voice_track_pieces)}:v=0:a=1[vo_all]")
    full_primary_wav = work_dir / "bd_primary.wav"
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
            str(full_primary_wav),
        ],
        check=True,
        capture_output=True,
        timeout=90,
    )
    full_primary_wav = mix_sfx_events_into_wav(full_primary_wav, sfx_events, work_dir / "bd_primary_sfx.wav")

    # 6. Background bed (soft original clip instrumental OR royalty-free bed — muted cleanly during Lyric Breaks!)
    bgm_file: Optional[Path] = None
    if audio_mode == "original_clip_audio":
        orig_audio = work_dir / "orig_clip_bgm.wav"
        start_music = min(20.0, max(0.0, video_duration * 0.14))
        try:
            r_a = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{start_music:.2f}",
                    "-t",
                    f"{total_duration:.2f}",
                    "-i",
                    str(source_video),
                    "-vn",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    str(orig_audio),
                ],
                capture_output=True,
                check=False,
                timeout=45,
            )
            if r_a.returncode == 0 and orig_audio.exists() and orig_audio.stat().st_size > 2000:
                bgm_file = orig_audio
        except subprocess.TimeoutExpired:
            pass

    if bgm_file is None and music_preset != "none":
        bgm_file = prepare_background_music(
            preset=music_preset,
            duration_sec=total_duration,
            add_sfx_hook=False,
            output_wav=work_dir / "bd_bgm.wav",
            title=song_label,
        )

    # 7. Final mux (clean 44.1 kHz stereo AAC + stream copy video when possible -> takes < 2 seconds!)
    cmd = [ffmpeg_bin, "-y", "-i", str(stitched_v), "-i", str(full_primary_wav)]
    if bgm_file and bgm_file.exists():
        vol = max(0.08, min(0.32, music_volume))
        fade_out = max(0.5, total_duration - 0.75)
        cmd.extend(["-stream_loop", "-1", "-t", f"{total_duration:.2f}", "-i", str(bgm_file)])

        # Silence background bed during full-volume Lyric Breaks so there is ZERO double-song clash!
        mute_clauses = [
            f"volume=0:enable='between(t,{max(0.0, s - 0.12):.2f},{e + 0.12:.2f})'"
            for s, e in lyric_break_windows
        ]
        bgm_chain = f"[2:a]volume={vol:.3f},afade=t=in:st=0:d=0.2,afade=t=out:st={fade_out:.2f}:d=0.75"
        if mute_clauses:
            bgm_chain += "," + ",".join(mute_clauses)
        bgm_chain += "[bgm_r]"

        af = (
            f"[1:a]asplit=2[vo_m][vo_sc];"
            f"{bgm_chain};"
            f"[bgm_r][vo_sc]sidechaincompress=threshold=0.018:ratio=7:attack=15:release=260[bgm_d];"
            f"[vo_m][bgm_d]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,aresample=44100[aout]"
        )
        cmd.extend(["-filter_complex", af, "-map", "0:v", "-map", "[aout]"])
    else:
        cmd.extend(["-map", "0:v", "-map", "1:a"])

    cmd.extend(
        [
            "-t",
            f"{total_duration:.2f}",
            "-c:v",
            "copy",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-b:a",
            "160k",
            str(output_mp4),
        ]
    )

    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
    if res.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"Erreur mux final Décryptage Clip : {res.stderr[-450:]}")

    try:
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                f"{min(1.2, total_duration / 4):.2f}",
                "-i",
                str(output_mp4),
                "-vframes",
                "1",
                "-q:v",
                "2",
                str(output_thumb),
            ],
            capture_output=True,
            check=False,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        pass

    return output_mp4, output_thumb, total_duration
