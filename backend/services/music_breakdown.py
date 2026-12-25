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
from services.breakdown_themes import (
    VALID_MOTIFS,
    VALID_THEMES,
    fetch_album_cover,
    resolve_theme_name,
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
    "album_vinyl",
    "calendar_date",
    "red_stamp",
    "clip_icons",
    "quote_card",
    "typography_reveal",
    "vector_motion",
    "outro_question",
    "subscribe_cta",
}

VALID_VECTOR_TEMPLATES = {
    "spotlight_podium",
    "group_highlight",
    "city_skyline",
    "open_book",
    "broken_chain",
    "crown_throne",
    "clock_hourglass",
    "padlock_reveal",
    "phone_lockscreen",
    "speedometer_dial",
    "custom_svg",
}

MOTION_SCENE_TYPES = {
    "polaroid_photo",
    "portrait_stat",
    "dual_compare",
    "album_vinyl",
    "calendar_date",
    "typography_reveal",
    "vector_motion",
    "subscribe_cta",
}

_FR_STOPWORDS = {
    "le", "la", "les", "un", "une", "des", "de", "du", "au", "aux", "et", "ou",
    "que", "qui", "quoi", "ce", "cet", "cette", "ces", "je", "tu", "il", "elle",
    "on", "nous", "vous", "ils", "elles", "me", "te", "se", "ne", "pas", "plus",
    "en", "dans", "sur", "pour", "par", "avec", "sans", "est", "sont", "ai", "as",
    "ma", "ta", "sa", "mon", "ton", "son", "mes", "tes", "ses", "tout", "tous",
    "c", "d", "j", "l", "m", "n", "s", "t", "y", "a",
}


def _norm_tokens(text: str) -> List[str]:
    import unicodedata

    raw = unicodedata.normalize("NFKD", (text or "").lower())
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch))
    toks = re.findall(r"[a-z0-9]+", raw)
    return [t for t in toks if len(t) >= 3 and t not in _FR_STOPWORDS]


def _estimate_script_duration(scenes: List[Dict[str, Any]], pacing_speed: float = 1.05) -> float:
    """Calibrated duration estimator balanced across Gemini TTS & calm Edge Multilingual (~2.32 w/s)."""
    total = 0.0
    wps = 2.30 * max(0.95, min(1.18, float(pacing_speed)))
    for sc in scenes:
        st = str(sc.get("scene_type") or "clip_scene").strip().lower()
        if st == "lyric_break":
            total += max(2.8, min(4.2, float(sc.get("duration_sec") or 3.8)))
        else:
            words = len(str(sc.get("narration") or "").split())
            total += max(2.4, (words / wps) + 0.22)
    return round(total, 1)


def _snap_lyric_break_to_transcript(
    lyric_lines: List[str],
    segs: List[TranscriptSegment],
    claimed_ts: float,
    video_duration: float,
    used_ranges: List[Tuple[float, float]],
) -> Optional[Tuple[float, float]]:
    """
    Aligns a lyric_break's clip_timestamp & duration directly onto the REAL sung bars
    in the timestamped transcript so audio NEVER plays the wrong verse!
    Returns (snapped_start, duration_sec) or None if no reliable transcript match exists.
    """
    if not segs or not lyric_lines:
        return None
    target_toks = _norm_tokens(" ".join(lyric_lines))
    if len(target_toks) < 2:
        return None
    target_set = set(target_toks)

    best_score = 0.0
    best_match: Optional[Tuple[float, float]] = None

    for i in range(len(segs)):
        for span in (1, 2, 3):
            j = min(len(segs), i + span)
            win_segs = segs[i:j]
            win_start = float(win_segs[0].start)
            win_end = float(win_segs[-1].end)
            win_dur = win_end - win_start
            if win_dur > 7.5 or win_start >= max(4.0, video_duration - 3.5):
                continue
            # Avoid overlapping an already-used lyric break window
            if any(not (win_end < us - 1.5 or win_start > ue + 1.5) for us, ue in used_ranges):
                continue

            win_toks = set(_norm_tokens(" ".join(s.text for s in win_segs)))
            if not win_toks:
                continue
            overlap = len(target_set & win_toks)
            if overlap == 0:
                continue
            recall = overlap / float(len(target_set))
            precision = overlap / float(len(win_toks))
            score = 0.72 * recall + 0.28 * precision
            # Small tie-breaker preferring match closer to Gemini's claimed timestamp
            dist_pen = min(0.08, abs(win_start - claimed_ts) / 600.0)
            adj_score = score - dist_pen
            if adj_score > best_score:
                best_score = adj_score
                snapped_start = max(0.5, win_start - 0.15)
                snapped_dur = max(3.0, min(4.1, (win_end - snapped_start) + 0.30))
                best_match = (round(snapped_start, 2), round(snapped_dur, 2))

    if best_match and best_score >= 0.38:
        return best_match
    return None


def _extract_narration(sc: Dict[str, Any]) -> str:
    """Extracts spoken narration even if the LLM used an alternate key name."""
    for key in ("narration", "voiceover", "voice_over", "script", "text", "commentary"):
        val = str(sc.get(key) or "").strip()
        if val:
            return val
    return ""


def _synthesize_fallback_narration(sc: Dict[str, Any], song_label: str) -> str:
    """Prevents any motion-graphics scene from ever being silently dropped due to empty narration."""
    st = str(sc.get("scene_type") or "").strip().lower()
    if st == "quote_card":
        q = str(sc.get("quote_text") or "").strip()
        if q:
            return f"Écoute bien le poids de cette phrase : {q}."
    if st == "typography_reveal":
        wt = str(sc.get("word_top") or "").strip()
        wb = str(sc.get("word_bottom") or "").strip()
        if wt and wb:
            return f"Derrière {wt}, c'est en réalité toute l'idée de {wb} qui se cache dans ce passage."
        if wt:
            return f"Ce mot clé, {wt}, résume à lui seul la bascule cachée du morceau."
    if st == "polaroid_photo":
        pq = str(sc.get("photo_query") or sc.get("photo_caption") or "").strip()
        if pq:
            return f"Cette référence directe à {pq} donne une toute autre dimension au morceau."
    if st == "portrait_stat":
        sg = str(sc.get("stat_gold") or "").strip()
        sw = str(sc.get("stat_white") or "").strip()
        label = f"{sg} {sw}".strip()
        if label:
            return f"Un détail marquant : {label}, qui explique pourquoi ce texte a autant marqué le public."
    if st == "dual_compare":
        pq = str(sc.get("photo_query") or "").strip()
        if pq:
            return f"Le parallèle entre {pq} et l'univers de l'artiste est totalement assumé dans ce morceau."
    if st == "vector_motion":
        pt = str(sc.get("pill_text") or "").strip()
        if pt:
            return f"Sur ce point précis, {pt.lower()}, la symbolique visuelle du clip répond exactement aux paroles."
    if st == "outro_question":
        return "Et toi, quel autre morceau tu veux qu'on décrypte dans le prochain épisode ?"
    if st == "subscribe_cta":
        return "Abonne-toi et j'analyserai le son le plus liké en commentaire."
    if st == "album_vinyl":
        alb = str(sc.get("pill_text") or sc.get("album_query") or song_label).strip()
        return f"À sa sortie, ce projet autour de {alb} a marqué toute une génération d'auditeurs."
    if st == "calendar_date":
        yr = str(sc.get("calendar_year") or "").strip()
        mo = str(sc.get("calendar_month") or "").strip()
        return f"Cette date précise, {mo} {yr}, donne aujourd'hui un tout autre poids à ce passage."
    if st == "red_stamp":
        st_txt = str(sc.get("stamp_text") or "ce détail caché").strip()
        return f"C'est précisément ce point, {st_txt.lower()}, que presque tout le monde rate à la première écoute."
    if st == "clip_icons":
        return "Regarde bien ce plan précis du clip : la mise en scène confirme mot pour mot ce qu'il raconte."
    return f"Regarde bien ce détail caché dans {song_label}, presque personne ne le remarque à la première écoute."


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
    target_duration: int = 55,
    segs: Optional[List[TranscriptSegment]] = None,
    visual_theme: str = "auto",
    include_subscribe_cta: bool = True,
) -> Dict[str, Any]:
    """
    Guarantees a dynamic, @decode.rap++-grade visual rhythm, duration fidelity & synced lyrics:
    - Resolves bespoke per-song visual_theme & top-right signature motif_icon
    - Never drops motion scenes due to empty narration
    - Aligns EVERY lyric_break directly onto the real timestamped transcript (zero wrong audio!)
    - Guarantees >= 52% rich themed motion/documentary scenes (zero clip-only videos!)
    - Ends cleanly with animated subscribe_cta (or outro_question if disabled)
    """
    scenes = script.get("scenes") or []
    if not scenes:
        return script

    if not str(script.get("song_label") or "").strip():
        script["song_label"] = _clean_song_label(source_title, channel)
    song_label = str(script["song_label"])

    # Resolve theme (respect explicit user override, else AI suggestion, else smart song-title match)
    ai_theme = str(script.get("visual_theme") or "").strip().lower()
    if visual_theme and visual_theme != "auto" and visual_theme in VALID_THEMES:
        script["visual_theme"] = visual_theme
    elif ai_theme in VALID_THEMES:
        script["visual_theme"] = ai_theme
    else:
        script["visual_theme"] = resolve_theme_name("auto", f"{source_title} {song_label}")

    ai_motif = str(script.get("motif_icon") or "").strip().lower()
    script["motif_icon"] = ai_motif if ai_motif in VALID_MOTIFS else "crown"

    max_ts = max(5.0, video_duration - 6.0)
    max_lyric_breaks = 1 if target_duration <= 35 else (2 if target_duration <= 72 else 3)
    prev_type = ""
    used_vectors: set = set()
    used_photo_queries: set = set()
    used_lyric_sigs: set = set()
    used_lyric_ranges: List[Tuple[float, float]] = []
    lyric_breaks = 0

    vector_cycle = [
        "padlock_reveal",
        "crown_throne",
        "city_skyline",
        "speedometer_dial",
        "open_book",
        "phone_lockscreen",
        "group_highlight",
        "clock_hourglass",
        "spotlight_podium",
        "broken_chain",
        "custom_svg",
    ]

    def _next_vector() -> str:
        for cand in vector_cycle:
            if cand == "custom_svg" or cand not in used_vectors:
                if cand != "custom_svg":
                    used_vectors.add(cand)
                return cand
        return "custom_svg"

    for idx, sc in enumerate(scenes):
        st = str(sc.get("scene_type") or "clip_scene").strip().lower()
        if st not in VALID_SCENE_TYPES:
            st = "clip_scene"

        if idx == 0:
            st = "clip_hook"
        elif idx == len(scenes) - 1:
            st = "subscribe_cta" if include_subscribe_cta else "outro_question"

        # Normalize narration early so no valid scene is ever dropped downstream
        narr = _extract_narration(sc)

        try:
            ts = float(sc.get("clip_timestamp", (idx + 0.5) * (max_ts / max(1, len(scenes)))))
        except (TypeError, ValueError):
            ts = (idx + 0.5) * (max_ts / max(1, len(scenes)))
        ts = round(max(1.0, min(max_ts, ts)), 1)

        if st == "lyric_break":
            raw_lyr = sc.get("lyric_lines") or []
            if isinstance(raw_lyr, str):
                raw_lyr = [ln.strip() for ln in raw_lyr.split("\n") if ln.strip()]
            lyr_list = [str(x).strip() for x in raw_lyr if str(x).strip()][:2]
            lyr_sig = " ".join(_norm_tokens(" ".join(lyr_list))[:6])

            # Reject excess or duplicate lyric breaks -> convert cleanly to quote_card / vector_motion
            if lyric_breaks >= max_lyric_breaks or (lyr_sig and lyr_sig in used_lyric_sigs):
                st = "quote_card" if lyr_list else "vector_motion"
                if st == "quote_card":
                    sc["quote_text"] = " / ".join(lyr_list)[:74]
                    if not narr:
                        narr = f"Écoute bien cette phase clé : {' '.join(lyr_list)[:100]}."
            else:
                # Snap timestamp tightly to actual transcript lyrics!
                snapped = (
                    _snap_lyric_break_to_transcript(lyr_list, segs or [], ts, video_duration, used_lyric_ranges)
                    if segs
                    else None
                )
                if snapped is not None:
                    ts, snap_dur = snapped
                    sc["duration_sec"] = snap_dur
                    used_lyric_ranges.append((ts, ts + snap_dur))
                    if lyr_sig:
                        used_lyric_sigs.add(lyr_sig)
                    lyric_breaks += 1
                    sc["lyric_lines"] = lyr_list
                    narr = ""
                elif segs:
                    # Transcript exists, yet lyric_lines did NOT match ANY real timestamp -> convert to quote_card
                    # so audio NEVER contradicts on-screen lyrics!
                    st = "quote_card"
                    if lyr_list and not sc.get("quote_text"):
                        sc["quote_text"] = " / ".join(lyr_list)[:74]
                    if not narr and lyr_list:
                        narr = f"Regarde le vrai sens de cette phrase : {' '.join(lyr_list)[:100]}."
                else:
                    # No transcript at all (instrumental/no captions): keep claimed timestamp safely
                    sc["duration_sec"] = round(max(3.0, min(4.2, float(sc.get("duration_sec") or 3.5))), 2)
                    used_lyric_ranges.append((ts, ts + sc["duration_sec"]))
                    if lyr_sig:
                        used_lyric_sigs.add(lyr_sig)
                    lyric_breaks += 1
                    narr = ""

        # Deduplicate repeated photo_query ONLY within identical archival types
        # (allows polaroid_photo("Charles Aznavour") + dual_compare("Charles Aznavour")!)
        if st in ("polaroid_photo", "dual_compare", "portrait_stat"):
            pq = str(sc.get("photo_query") or "").strip()
            pq_key = f"{st}:{pq.lower()}" if pq else ""
            if pq_key and pq_key in used_photo_queries:
                st = "vector_motion"
                sc["vector_template"] = _next_vector()
                if not sc.get("pill_text"):
                    sc["pill_text"] = str(sc.get("photo_caption") or pq or "SYMBOLE CACHÉ").upper()[:30]
            elif pq_key:
                used_photo_queries.add(pq_key)

        # Anti-repetition on consecutive identical scene types
        if idx > 0 and st == prev_type:
            if st == "clip_scene":
                st = "vector_motion"
            elif st == "vector_motion":
                st = "typography_reveal"
            elif st == "polaroid_photo":
                st = "portrait_stat"
            elif st == "quote_card":
                st = "vector_motion"
            elif st != "lyric_break":
                st = "clip_scene"

        if st == "vector_motion":
            vtpl = str(sc.get("vector_template") or "").strip().lower()
            if vtpl not in VALID_VECTOR_TEMPLATES or (vtpl != "custom_svg" and vtpl in used_vectors):
                vtpl = _next_vector()
            elif vtpl != "custom_svg":
                used_vectors.add(vtpl)
            sc["vector_template"] = vtpl
            if vtpl == "custom_svg" and len(str(sc.get("art_prompt") or "").strip()) < 15:
                sc["art_prompt"] = (
                    f"Minimalist flat 2D editorial vector icon in midnight navy, warm gold and cream illustrating: "
                    f"{(narr or song_label)[:140]}"
                )
            if not str(sc.get("pill_text") or "").strip():
                sc["pill_text"] = str(sc.get("badge") or "DÉTAIL CACHÉ").upper()[:28]

        if st == "typography_reveal":
            if not str(sc.get("word_top") or "").strip():
                toks = _norm_tokens(narr or song_label)
                sc["word_top"] = (toks[0] if toks else "SECRET").upper()[:16]
            if not str(sc.get("word_bottom") or "").strip() and str(sc.get("typo_mode") or "transform") != "strike_x":
                toks = _norm_tokens(narr or song_label)
                sc["word_bottom"] = (toks[1] if len(toks) > 1 else "VÉRITÉ").upper()[:16]

        if st != "lyric_break":
            final_narr = narr or _synthesize_fallback_narration({**sc, "scene_type": st}, song_label)
            if final_narr and final_narr[0].islower():
                final_narr = final_narr[0].upper() + final_narr[1:]
            sc["narration"] = final_narr
        else:
            sc["narration"] = ""

        sc["clip_timestamp"] = ts
        sc["scene_type"] = st
        prev_type = st

    # Guarantee at least 50% of inner scenes are rich starry-navy documentary motion scenes
    # so a breakdown can NEVER degenerate into a clip-only video!
    inner_indices = list(range(1, max(1, len(scenes) - 1)))
    if inner_indices:
        motion_count = sum(1 for i in inner_indices if scenes[i].get("scene_type") in MOTION_SCENE_TYPES)
        min_motion = max(2, int(round(len(inner_indices) * 0.52)))
        upgrade_cycle = ["vector_motion", "typography_reveal", "portrait_stat", "vector_motion", "quote_card"]
        up_ptr = 0
        for i in inner_indices:
            if motion_count >= min_motion:
                break
            st_i = scenes[i].get("scene_type")
            if st_i == "clip_scene":
                new_st = upgrade_cycle[up_ptr % len(upgrade_cycle)]
                up_ptr += 1
                prev_st = scenes[i - 1].get("scene_type")
                next_st = scenes[i + 1].get("scene_type") if i + 1 < len(scenes) else ""
                if new_st in (prev_st, next_st):
                    new_st = "vector_motion" if prev_st != "vector_motion" else "typography_reveal"
                scenes[i]["scene_type"] = new_st
                narr_i = str(scenes[i].get("narration") or "")
                toks = _norm_tokens(narr_i)
                if new_st == "vector_motion":
                    scenes[i]["vector_template"] = _next_vector()
                    scenes[i]["pill_text"] = (
                        " ".join(toks[:2]).upper() if toks else "SYMBOLE CACHÉ"
                    )[:28]
                    scenes[i]["pill_style"] = "crimson" if (up_ptr % 2 == 0) else "dark"
                    if scenes[i]["vector_template"] == "custom_svg":
                        scenes[i]["art_prompt"] = (
                            f"Minimalist flat 2D editorial vector icon in midnight navy, gold and cream for: {narr_i[:140]}"
                        )
                elif new_st == "typography_reveal":
                    scenes[i]["typo_mode"] = "pair"
                    scenes[i]["word_top"] = (toks[0] if toks else "TEXTE").upper()[:16]
                    scenes[i]["word_bottom"] = (toks[1] if len(toks) > 1 else "SENS").upper()[:16]
                elif new_st == "portrait_stat":
                    scenes[i]["stat_gold"] = (toks[0] if toks else "CLÉ").upper()[:12]
                    scenes[i]["stat_white"] = (toks[1] if len(toks) > 1 else "CACHÉE").upper()[:12]
                if new_st in MOTION_SCENE_TYPES:
                    motion_count += 1

    # Soft upper-duration cap: if Gemini overshot target_duration by > 24%, trim redundant
    # trailing clip_scene/quote_card fillers (keeping hook, outro, lyric_breaks, polaroids!)
    max_acceptable = max(38.0, target_duration * 1.18)
    while len(scenes) > 6 and _estimate_script_duration(scenes) > max_acceptable:
        drop_idx = None
        for cand_types in (("clip_scene",), ("quote_card",), ("vector_motion", "typography_reveal")):
            for ci in range(len(scenes) - 2, 0, -1):
                if scenes[ci].get("scene_type") in cand_types:
                    drop_idx = ci
                    break
            if drop_idx is not None:
                break
        if drop_idx is None:
            break
        scenes.pop(drop_idx)

    script["scenes"] = scenes
    return script


def analyze_music_video_with_vision(
    source_title: str,
    channel: str,
    video_duration: float,
    keyframes: List[Tuple[float, Path]],
    lyrics_excerpt: str,
    angle: str = "all_secrets",
    target_duration: int = 90,
    custom_focus: str = "",
    segs: Optional[List[TranscriptSegment]] = None,
    visual_theme: str = "auto",
    include_subscribe_cta: bool = True,
) -> Dict[str, Any]:
    """
    Uses Gemini 2.5 Flash Multimodal Vision + timestamped lyrics to author a next-gen
    viral rap documentary breakdown (learned from 9 trending @decode.rap benchmarks!):
    - Beat 1: 2s question hook -> IMMEDIATE Karaoke Lyric Break #1!
    - Beat 2: Word-by-word double-meaning / etymology / album vinyl reveal
    - Beat 3: Mandatory retention loop at ~25% ('Et reste jusqu'au bout parce que...')
    - Beat 4: Escalating acts (2 more synced Karaoke Lyric Breaks, Polaroids, B&W portrait stats,
      dual circular compare, red stamps, calendar dates, floating clip icons, bespoke 2D vectors)
    - Beat 5: Thesis payoff tying all clues together
    - Beat 6: Animated cursor-click Subscribe CTA ('Propose ton son en commentaire')
    """
    angle_desc = ANGLE_PROMPTS.get(angle, ANGLE_PROMPTS["all_secrets"])
    song_label = _clean_song_label(source_title, channel)
    lyric_break_goal = 1 if target_duration <= 35 else (2 if target_duration <= 72 else 3)
    scene_count = max(6, min(15, round(target_duration / 6.0)))
    spoken_scenes_goal = max(4, scene_count - lyric_break_goal)
    spoken_budget_sec = max(16.0, float(target_duration) - lyric_break_goal * 3.8)
    target_words = max(54, int(round(spoken_budget_sec * 2.32)))
    words_per_scene_min = max(9, int(round((target_words / spoken_scenes_goal) * 0.85)))
    words_per_scene_max = max(words_per_scene_min + 4, int(round((target_words / spoken_scenes_goal) * 1.18)))
    ts_summary = ", ".join(f"Image {i+1} = {ts}s" for i, (ts, _) in enumerate(keyframes))
    closing_type = "subscribe_cta" if include_subscribe_cta else "outro_question"

    prompt = f"""Tu es le directeur créatif & scénariste #1 mondial des décryptages rap viraux TikTok (format "@decode.rap" amélioré, vidéos à 2M–8M de vues qui décortiquent les doubles sens, jeux de mots, samples d'interviews, références historiques/cinéma et plans cachés de Ninho, PNL, Werenoi, Bouss, Damso, Booba, SCH, Orelsan...).

MORCEAU / CLIP ANALYSÉ :
- Titre : "{source_title}"
- Artiste / Chaîne : "{channel}"
- Pilule chanson : "{song_label}"
- Durée du clip : {video_duration:.0f}s
- Durée CIBLE IMPÉRATIVE du décryptage : **{target_duration} secondes** (~{target_words} mots narrés au total + {lyric_break_goal} Lyric Break(s) Karaoké!)
- Angle demandé : {angle_desc}
{f"- Précision utilisateur : {custom_focus}" if custom_focus else ""}
{f"- Paroles & dialogues horodatés extraits :{chr(10)}{lyrics_excerpt[:6500]}" if lyrics_excerpt else ""}
- Images clés du clip (jointes ci-dessous) : {ts_summary}

STRUCTURE NARRATIVE VIRALE EN 6 TEMPS (OBLIGATOIRE — C'EST CE QUI FAIT EXPLOSER LE WATCH-TIME) :
1. **SCÈNE 1 (`clip_hook`) — Question choc ultra-courte (2–3s)** : Ex: "Pourquoi Ninho a appelé ce son Jefe ?" ou "Pourquoi PNL se dit seul sous la capuche ?".
2. **SCÈNE 2 (`lyric_break` #1 IMMÉDIAT !)** : Dès la 3e seconde, laisse entrer le VRAI son à 100 % avec les paroles karaoké géantes de la phrase qui pose l'énigme !
3. **SCÈNES 3–4 — Décorticage chirurgical** : Décortique le 1er double sens mot par mot (`typography_reveal` `split_word`/`transform`, `album_vinyl` ou `vector_motion`).
4. **SCÈNE 5 — BOUCLE DE RÉTENTION OBLIGATOIRE** : Glisse naturellement dans la narration une accroche de rétention du style : *"Et reste jusqu'au bout parce que [le sample caché / le deuxième couplet / la toute fin du son] cache encore un secret que presque personne n'a capté."*
5. **SCÈNES 6 à {scene_count - 2} — Escalade culturelle & révélations** : Alterne 1 à {max(1, lyric_break_goal - 1)} autres `lyric_break`s différents, des visuels documentaires d'archive (`polaroid_photo`, `portrait_stat`, `dual_compare`, `album_vinyl`, `calendar_date`), des effets cinéma sur le clip (`red_stamp`, `clip_icons`, `quote_card`) et des métaphores 2D animées (`vector_motion`, `typography_reveal`) !
6. **AVANT-DERNIÈRE SCÈNE — Payoff / Révélation finale** : Relie TOUS les indices dans une phrase finale brillante ("Alors [Titre], ce n'est pas juste X, c'est...").
7. **DERNIÈRE SCÈNE (`{closing_type}`)** : Call-to-action final court et efficace ("Abonne-toi et j'analyserai le son le plus liké en commentaire.").

DIRECTION ARTISTIQUE SUR-MESURE POUR CE MORCEAU :
- Choisis `"visual_theme"` adapté à l'ambiance exacte du son parmi :
  - `"midnight_navy"` (nuit, rue, mélancolie, PNL, Malcolm, classique)
  - `"luxury_espresso"` (luxe, mode, Fendi, Jefe, succès sombre, richesse)
  - `"crimson_noir"` (guerre, tragédie, trahison, hommage, intensité, Boussole)
  - `"sunburst_gold"` (voiture de luxe, couronne, or, diamant, pyramide, C63, sommet)
  - `"cosmic_cyan"` (planète, espace, pluie, ciel, émotion, Uranus, Angela)
  - `"emerald_noir"` (argent, billets, business, indépendance, biff)
- Choisis `"motif_icon"` (petit badge discret en haut à droite) parmi : `"moon"`, `"crown"`, `"mic"`, `"pyramid"`, `"diamond"`, `"flame"`, `"sprout"`, `"music"`.

INTELLIGENCE CULTURELLE & AUTHENTICITÉ :
- **Samples / Interviews / Voix dans le morceau** : Repère en priorité tout extrait parlé / interview / film présent dans la transcription (ex: Charles Aznavour dans *Jefe*). Identifie la personnalité réelle avec certitude et consacre-lui Polaroïd + comparaison circulaire `dual_compare` !
- **ZÉRO piège sur les fautes d'auto-transcription YouTube** : Les sous-titres automatiques déforment parfois l'argot, les prénoms ou les mots anglais. Ignore complètement ces fautes d'écoute (ne les cite jamais et ne fais JAMAIS de blague ni de jeu de mots dessus) — analyse uniquement les VRAIES paroles, la vraie étymologie du titre, les vraies références culturelles et les vrais plans visibles sur les images !
- **ZÉRO répétition** : Chaque `lyric_break` utilise un passage DIFFÉRENT et copié fidèlement des paroles horodatées.

CATALOGUE COMPLET DES 14 TYPES DE SCÈNES (`scene_type`) — VARIE AU MAXIMUM (ZÉRO RÉPÉTITION CONSÉCUTIVE) :
1. `"clip_hook"` (scène 1) : Question choc d'accroche sur le vrai clip (`narration` obligatoire).
2. `"lyric_break"` ({lyric_break_goal} fois, passages DIFFÉRENTS !) : Son réel à 100 % + **KARAOKÉ GÉANT MOT-PAR-MOT** ! `narration: ""`, `duration_sec: 3.8`, `lyric_lines: ["Ligne 1 exacte des paroles", "Ligne 2 exacte"]`, `clip_timestamp` EXACT tiré de la transcription !
3. `"album_vinyl"` (TRÈS VIRAL !) : Vraie pochette officielle de l'album/single + **disque vinyle noir qui sort et tourne à 30fps** ! Indique `album_query` (ex: `"Ninho Jefe"`, `"PNL Deux Frères"`, `"Werenoi Pyramide"`), `pill_text` (ex: `"ALBUM • JEFE"`), `narration` obligatoire !
4. `"polaroid_photo"` : Photo d'archive style Polaroïd inclinée sur fond thématique (`photo_query` nom exact Wikipédia FR/EN ex: `"Charles Aznavour"`, `"Malcolm X"`, `"Al Pacino"`, `photo_caption`, `narration` obligatoire).
5. `"portrait_stat"` : Portrait plein écran N&B dramatique + GROS CHIFFRE / MOT OR & BLANC ultra-court en haut (`stat_gold` + `stat_white`, MAX 1 mot chacun ex: `"39"` + `"ANS"`, `"1ER"` + `"ALBUM"`, `"DIAMANT"` + `""`, `strike_first` bool) + `photo_query` + `narration` obligatoire.
6. `"dual_compare"` : Deux portraits circulaires dorés côte à côte (gauche = `photo_query`, droite = l'artiste) + `narration` obligatoire.
7. `"calendar_date"` : Carte calendrier blanche à en-tête rouge qui pop à l'écran (`calendar_month`: `"DÉC"` / `"MAI"` / `"1965"`, `calendar_year`: `"2021"` / `"2025"`, `pill_text` optionnel) + `narration` obligatoire (idéal pour sortie d'album, date clé, hommage !).
8. `"red_stamp"` : Plan réel du clip en N&B dramatique + **TAMPON ROUGE QUI CLAQUE À L'ÉCRAN** (`stamp_text` court en majuscules ex: `"DOUBLE SENS"`, `"CACHÉ"`, `"SANS PITIÉ"`, `"LE PRIX DU TRÔNE"`) + `narration` obligatoire !
9. `"clip_icons"` : Plan sombre réel du clip + **icônes animées qui flottent sur l'image** (`clip_icon` parmi `"eyes"` pour regards/jalousie, `"padlock"` pour secret/isolement/prison, `"crown"` pour trône/pouvoir, `"diamond"` pour luxe/certification) + `narration` obligatoire !
10. `"quote_card"` : Plan sombre du clip + carte citation vitrée (`quote_text`, `quote_highlight`, optionnel `source_pill` ex `"SELON SOCIETY"` ou `compare_left`/`compare_right` ex `"DISQUE D'OR"` / `"DISQUE DE DIAMANT"`) + `narration` obligatoire.
11. `"typography_reveal"` : Révélation typographique cinétique sur fond thématique (`narration` obligatoire). Modes `typo_mode` :
    - `"split_word"` : Un seul mot coupé en 2 couleurs (`word_top`: `"ANGE"`, `word_bottom`: `"LA"` ou `"JE"`, `"FE"`!)
    - `"transform"` : `word_top` ↓ `word_bottom` (ex: `JEFE` ↓ `CHEF`)
    - `"strike_bar"` : Icône silhouette + mot barré d'une ligne rouge (`word_top`: `"FAUX AMIS"` ou `"3AMI"`)
    - `"stacked_serif"` : Gros titre impact + ligne italique dorée dessous (`word_top`: `"LA PHRASE"`, `word_bottom`: `"qui change tout"`)
    - `"strike_x"` : Mot barré d'une grande croix rouge `X`
    - `"pair"` : Deux mots empilés blanc / accent
12. `"vector_motion"` : Scène vectorielle 2D minimaliste animée + pilule en haut (`pill_text`, `pill_style`: `"dark"` ou `"crimson"`, optionnel `source_pill` blanc au-dessus) + `narration` obligatoire. Templates `vector_template` :
    - `"padlock_reveal"` (secret, verrou, prison, isolement, protection)
    - `"phone_lockscreen"` (réseaux sociaux, likes, notifications, célébrité, nuit `clock_text`: `"03:12"`)
    - `"speedometer_dial"` (vitesse, compteur, voiture, montre, chiffres `dial_value`: `"250 KM/H"`)
    - `"crown_throne"` (trône, roi, chef, couronne, pouvoir, prix du sommet)
    - `"spotlight_podium"` (discours, scène, interview, micro)
    - `"group_highlight"` (jalousie, entourage, trahison, isolement face à la foule)
    - `"city_skyline"` (Paris, quartier, ville, Champs-Élysées, ascension)
    - `"open_book"` (apprentissage, sagesse, savoir, proverbe, transmission)
    - `"clock_hourglass"` (temps, destin, patience, héritage)
    - `"broken_chain"` (libération, indépendance, rupture)
    - `"custom_svg"` (métaphore unique -> `art_prompt` EN ANGLAIS style flat 2D minimaliste sans texte)
13. `"clip_scene"` : Plan réel du clip avec `pill_text` optionnel ou `compare_left`/`compare_right` (`narration` obligatoire).
14. `"{closing_type}"` (OBLIGATOIRE en dernière scène !) :
    - Si `"subscribe_cta"` : `cta_top: "Propose ton son"`, `cta_bottom: "en commentaire"`, `narration: "Abonne-toi et j'analyserai le son le plus liké en commentaire."`
    - Si `"outro_question"` : `outro_top: "QUEL SON"`, `outro_bottom: "APRÈS ?"`, `narration: "Et toi, quel son tu veux qu'on décode après ?"`

RÈGLES DE QUALITÉ ABSOLUE :
- Français oral **naturel, posé, incisif, style documentaire rap** — SANS emojis ni astérisques dans `narration`.
- **TOUTE scène autre que `lyric_break` DOIT avoir une `narration` fluide de {words_per_scene_min} à {words_per_scene_max} mots** (~{target_words} mots au total !).
- **AU MOINS {max(4, scene_count // 2)} scènes** doivent être des scènes motion-graphics / archives (`album_vinyl`, `polaroid_photo`, `portrait_stat`, `dual_compare`, `calendar_date`, `typography_reveal`, `vector_motion`, `subscribe_cta`).
- `highlight_words` : 1 à 2 mots clés exacts tirés de `narration`.
- `clip_timestamp` : timestamp RÉEL entre 2 et {max(10, int(video_duration - 8))} s.

Réponds UNIQUEMENT en JSON valide contenant EXACTEMENT {scene_count} scènes dans `"scenes"` :
{{
  "title": "Pourquoi [Artiste] a caché ce secret dans [Titre]",
  "song_label": "{song_label}",
  "visual_theme": "luxury_espresso",
  "motif_icon": "crown",
  "album_query": "{song_label.replace('•', '').strip()}",
  "hook_text": "ACCROCHE COURTE",
  "viral_score": 98,
  "score_breakdown": {{"hook": 99, "retention": 98, "emotion": 97, "pacing": 97}},
  "caption_text": "Tu avais capté ce secret dans {song_label} ? Propose le prochain son en commentaire 👇",
  "hashtags": ["#pourtoi", "#fyp", "#decryptage", "#rapfrancais", "#clip", "#cliprd"],
  "reason": "Décryptage documentaire viral en 6 temps avec karaoké synchronisé, boucle de rétention, vinyle d'album et visuels thématiques.",
  "scenes": [
    {{
      "scene_type": "clip_hook",
      "clip_timestamp": 12.0,
      "narration": "Question courte et percutante de {words_per_scene_min} à {words_per_scene_max} mots qui intrigue dès la première seconde.",
      "highlight_words": ["secret"]
    }},
    {{
      "scene_type": "lyric_break",
      "clip_timestamp": 30.7,
      "duration_sec": 3.8,
      "narration": "",
      "lyric_lines": ["Première ligne exacte des paroles", "Deuxième ligne exacte"]
    }},
    {{
      "scene_type": "album_vinyl",
      "clip_timestamp": 44.0,
      "album_query": "{song_label.replace('•', '').strip()}",
      "pill_text": "LE PROJET",
      "narration": "Analyse fluide de {words_per_scene_min} à {words_per_scene_max} mots expliquant la genèse du morceau et son double sens.",
      "highlight_words": ["double", "sens"]
    }},
    {{
      "scene_type": "red_stamp",
      "clip_timestamp": 65.0,
      "stamp_text": "DOUBLE SENS",
      "narration": "Et reste jusqu'au bout parce que le passage suivant cache une référence encore plus folle que presque personne n'a captée.",
      "highlight_words": ["référence", "captée"]
    }},
    {{
      "scene_type": "{closing_type}",
      "clip_timestamp": {max(10, int(video_duration - 10))}.0,
      "cta_top": "Propose ton son",
      "cta_bottom": "en commentaire",
      "narration": "Abonne-toi et j'analyserai le son le plus liké en commentaire.",
      "highlight_words": ["commentaire"]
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
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
            },
        }

        best_parsed: Optional[Dict[str, Any]] = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=75.0) as client:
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
                            best_parsed = _enforce_breakdown_variety(
                                parsed,
                                source_title,
                                channel,
                                video_duration,
                                target_duration=target_duration,
                                segs=segs,
                                visual_theme=visual_theme,
                                include_subscribe_cta=include_subscribe_cta,
                            )
                            break
            except Exception:
                if attempt < 2:
                    time.sleep(1.5)

        if best_parsed and best_parsed.get("scenes"):
            # Duration & depth guardrail: if Gemini produced a script significantly shorter than
            # target_duration (e.g. 20-50s when user requested 90s!), run ONE fast expansion pass!
            est_dur = _estimate_script_duration(best_parsed["scenes"])
            min_acceptable = max(24.0, target_duration * 0.80)
            if est_dur < min_acceptable or len(best_parsed["scenes"]) < max(6, int(scene_count * 0.78)):
                missing_sec = max(10, int(round(target_duration - est_dur)))
                expand_prompt = f"""Ton scénario de décryptage ci-dessous ne dure que ~{est_dur:.0f}s ({len(best_parsed['scenes'])} scènes), alors que l'utilisateur a IMPÉRATIVEMENT demandé **{target_duration} secondes** ({scene_count} scènes, ~{target_words} mots narrés au total) !

PAROLES HORODATÉES DE RÉFÉRENCE :
{lyrics_excerpt[:5500]}

SCÉNARIO ACTUEL TROP COURT :
{json.dumps(best_parsed, ensure_ascii=False)}

TÂCHE :
Enrichis et complète ce scénario JSON pour atteindre **EXACTEMENT {scene_count} scènes** et **~{target_words} mots narrés au total** (+{missing_sec}s manquantes) :
- Garde le début (`clip_hook`) et la fin (`outro_question`), et insère de NOUVELLES analyses passionnantes (double sens, symbolique visuelle du clip, sample/interview cachée, opposition thématique, psychologie de l'artiste) en utilisant des scènes variées (`polaroid_photo`, `portrait_stat`, `dual_compare`, `typography_reveal`, `vector_motion`, `quote_card`, et jusqu'à {lyric_break_goal} `lyric_break`s différents).
- Chaque scène narrée DOIT faire **{words_per_scene_min} à {words_per_scene_max} mots** (jamais vide !).
- ZÉRO doublon de `photo_query`, ZÉRO doublon de `lyric_break`.
- Retourne UNIQUEMENT le JSON complet mis à jour."""
                try:
                    with httpx.Client(timeout=75.0) as client:
                        r2 = client.post(
                            url,
                            json={
                                "contents": [{"parts": [{"text": expand_prompt}]}],
                                "generationConfig": {
                                    "temperature": 0.55,
                                    "maxOutputTokens": 8192,
                                    "responseMimeType": "application/json",
                                },
                            },
                        )
                        if r2.status_code == 200:
                            raw2 = r2.json()["candidates"][0]["content"]["parts"][0]["text"]
                            c2 = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw2.strip())
                            m2 = re.search(r"\{.*\}", c2, re.DOTALL)
                            if m2:
                                expanded = json.loads(m2.group(0))
                                if expanded.get("scenes"):
                                    expanded_clean = _enforce_breakdown_variety(
                                        expanded,
                                        source_title,
                                        channel,
                                        video_duration,
                                        target_duration=target_duration,
                                        segs=segs,
                                        visual_theme=visual_theme,
                                        include_subscribe_cta=include_subscribe_cta,
                                    )
                                    if _estimate_script_duration(expanded_clean["scenes"]) > est_dur:
                                        return expanded_clean
                except Exception:
                    pass
            return best_parsed

    # Rich editorial fallback scaled to target_duration if no API key or temporary API failure
    step = max(8.0, (video_duration - 14.0) / 8.0)
    fallback_scenes: List[Dict[str, Any]] = [
        {
            "scene_type": "clip_hook",
            "clip_timestamp": round(min(video_duration * 0.08, 12.0), 1),
            "narration": f"Presque tout le monde écoute {song_label} en boucle sans remarquer les détails cachés dès les premières secondes du clip.",
            "highlight_words": ["détails", "cachés"],
        },
        {
            "scene_type": "lyric_break",
            "clip_timestamp": round(min(video_duration * 0.18, 28.0), 1),
            "duration_sec": 3.5,
            "narration": "",
            "lyric_lines": [song_label, "Écoute bien ce passage clé…"],
        },
        {
            "scene_type": "vector_motion",
            "clip_timestamp": round(step * 2, 1),
            "vector_template": "city_skyline",
            "pill_text": "L'ORIGINE DU MORCEAU",
            "pill_style": "dark",
            "narration": "Derrière l'esthétique sombre et cinématographique du clip, chaque décor raconte une trajectoire de rue et d'ascension silencieuse.",
            "highlight_words": ["esthétique", "ascension"],
        },
        {
            "scene_type": "quote_card",
            "clip_timestamp": round(step * 3, 1),
            "quote_text": "Chaque plan du clip répond directement au texte",
            "quote_highlight": "texte",
            "narration": "Regarde bien la mise en scène : les jeux de lumière opposent en permanence la réussite publique et le poids de la solitude.",
            "highlight_words": ["réussite", "solitude"],
        },
        {
            "scene_type": "vector_motion",
            "clip_timestamp": round(step * 4, 1),
            "vector_template": "crown_throne",
            "pill_text": "LE PRIX DU SOMMET",
            "pill_style": "crimson",
            "narration": "Monter sur le trône ne se fait jamais gratuitement, et toute la structure du refrain insiste sur les cicatrices laissées en chemin.",
            "highlight_words": ["trône", "cicatrices"],
        },
        {
            "scene_type": "typography_reveal",
            "clip_timestamp": round(step * 5, 1),
            "typo_mode": "pair",
            "word_top": "SUCCÈS",
            "word_bottom": "SACRIFICE",
            "narration": "C'est cette dualité permanente entre ambition démesurée et méfiance de l'entourage qui donne toute sa profondeur au morceau.",
            "highlight_words": ["ambition", "méfiance"],
        },
        {
            "scene_type": "vector_motion",
            "clip_timestamp": round(step * 6, 1),
            "vector_template": "group_highlight",
            "pill_text": "L'ISOLEMENT AU SOMMET",
            "pill_style": "dark",
            "narration": "Plus l'artiste s'élève au-dessus de la mêlée, plus le cercle de confiance se rétrécit autour de lui.",
            "highlight_words": ["confiance", "rétrécit"],
        },
        {
            "scene_type": "outro_question",
            "clip_timestamp": round(step * 7, 1),
            "outro_top": "QUEL SON",
            "outro_bottom": "APRÈS ?",
            "narration": "Et toi, quel autre morceau ou clip culte tu veux qu'on décrypte dans le prochain épisode ?",
            "highlight_words": ["décrypte"],
        },
    ]
    fallback = {
        "title": f"Le sens caché de {source_title[:52]}",
        "song_label": song_label,
        "hook_text": f"LE SECRET CACHÉ DE {song_label[:26]}",
        "viral_score": 95,
        "score_breakdown": {"hook": 97, "retention": 95, "emotion": 94, "pacing": 95},
        "caption_text": f"Tu avais compris tout le sens caché de {source_title} ? Dis-moi quel son tu veux ensuite 👇",
        "hashtags": ["#pourtoi", "#fyp", "#decryptage", "#rapfrancais", "#clip", "#cliprd"],
        "reason": "Décryptage documentaire rythmé avec visuels animés bleu nuit étoilé.",
        "scenes": fallback_scenes,
    }
    return _enforce_breakdown_variety(
        fallback,
        source_title,
        channel,
        video_duration,
        target_duration=target_duration,
        segs=segs,
        visual_theme=visual_theme,
        include_subscribe_cta=include_subscribe_cta,
    )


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
    visual_theme: str = "auto",
) -> Tuple[Path, Path, float]:
    """
    Renders a studio-grade @decode.rap++ Music Video Breakdown MP4:
    - Bespoke per-song atmospheric theme (Midnight Navy, Luxury Espresso, Crimson Noir,
      Sunburst Gold, Cosmic Cyan, Emerald Noir) + top-right signature motif badge
    - Batch human French voiceover (Gemini 2.5 Flash Preview TTS + 44.1kHz mastered Edge fallback)
    - Real full-volume Lyric Breaks synced 1:1 with animated word-by-word Impact Karaoke
    - Official iTunes album cover + spinning vinyl disc, Wikipedia archival Polaroids,
      B&W portrait stats, twin circular comparisons, spring calendar cards, slamming red stamps,
      floating clip icons, kinetic etymology typography, 10 animated 2D vectors & 3-layer SVGs
    - Animated cursor-click Subscribe CTA screen + synced micro-SFX + VideoToolbox encoding!
    """
    from services.sfx import mix_sfx_events_into_wav
    from services.transitions import stitch_clips_with_transitions

    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    scale = out_w / 1080.0
    work_dir.mkdir(parents=True, exist_ok=True)

    raw_scenes = script.get("scenes") or []
    if not raw_scenes:
        raise RuntimeError("Aucune séquence de décryptage générée.")

    song_label = str(script.get("song_label") or script.get("title") or "DÉCRYPTAGE").strip()
    active_theme = resolve_theme_name(
        visual_theme if (visual_theme and visual_theme != "auto") else str(script.get("visual_theme") or "auto"),
        song_label,
    )
    active_motif = str(script.get("motif_icon") or "crown").strip().lower()
    if active_motif not in VALID_MOTIFS:
        active_motif = "crown"

    # Keep ALL valid scenes (never silently drop motion scenes if narration was omitted!)
    scenes: List[Dict[str, Any]] = []
    for sc in raw_scenes:
        st = str(sc.get("scene_type") or "clip_scene").strip().lower()
        narr = _extract_narration(sc)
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
            scenes.append({**sc, "narration": ""})
        else:
            safe_narr = narr or _synthesize_fallback_narration(sc, song_label)
            scenes.append({**sc, "narration": safe_narr})

    if not scenes:
        raise RuntimeError("Aucune narration valide générée pour le décryptage du clip.")

    # 1. Pre-fetch archival Wikipedia photos, artist portrait (prefer clean Wikipedia artist portrait
    #    or mid-video frame — NEVER the 0-12s label intro card!), and any custom_svg 3-layer artwork!
    photos_dir = work_dir / "photos"
    photos_dir.mkdir(parents=True, exist_ok=True)
    photo_map: Dict[int, Path] = {}
    artist_name = song_label.split("•")[0].strip() if "•" in song_label else ""
    mid_ts = max(18.0, min(video_duration * 0.30, max(18.0, video_duration - 15.0)))
    clip_fallback_portrait = extract_artist_portrait(
        source_video,
        timestamp=mid_ts,
        out_jpg=photos_dir / "artist_clip_mid.jpg",
    )
    artist_portrait_path = (
        fetch_archival_photo(artist_name, photos_dir / "artist_hero.jpg", clip_fallback_portrait)
        if len(artist_name) >= 2
        else clip_fallback_portrait
    ) or clip_fallback_portrait

    photo_jobs: List[Tuple[int, str, Path]] = []
    album_jobs: List[Tuple[int, str, Path]] = []
    svg_targets: List[Tuple[str, int, Dict[str, Any]]] = []
    default_album_q = str(script.get("album_query") or song_label.replace("•", " ")).strip()
    for idx, sc in enumerate(scenes):
        st = str(sc.get("scene_type") or "")
        pq = str(sc.get("photo_query") or "").strip()
        if st in ("polaroid_photo", "portrait_stat", "dual_compare") and pq:
            photo_jobs.append((idx, pq, photos_dir / f"arch_{idx:02d}.jpg"))
        if st == "album_vinyl":
            aq = str(sc.get("album_query") or default_album_q).strip()
            album_jobs.append((idx, aq, photos_dir / f"album_{idx:02d}.jpg"))
        if st == "vector_motion" and str(sc.get("vector_template") or "") == "custom_svg":
            svg_targets.append((f"bd_svg_{idx:02d}", idx, {**sc, "mood": "cool"}))

    album_map: Dict[int, Path] = {}
    svg_cache: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        photo_futs = [
            (idx, pool.submit(fetch_archival_photo, pq, dst, artist_portrait_path))
            for idx, pq, dst in photo_jobs
        ]
        album_futs = [
            (idx, pool.submit(fetch_album_cover, aq, dst, artist_portrait_path))
            for idx, aq, dst in album_jobs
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
        for idx, fut in album_futs:
            try:
                a_res = fut.result(timeout=18)
                if a_res and a_res.exists():
                    album_map[idx] = a_res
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

    # 3. Pre-compute exact scene timings & render all scenes in parallel (2.5x faster!)
    video_segments: List[Optional[Path]] = [None] * len(scenes)
    scene_durations: List[float] = []
    voice_track_pieces: List[Tuple[Path, bool]] = []  # (audio_path, is_lyric_break_full_song)
    lyric_break_windows: List[Tuple[float, float]] = []
    sfx_events: List[Tuple[float, str, float]] = [(0.03, "boom", 0.30)]

    timeline_offset = 0.0
    motion_types = MOTION_SCENE_TYPES
    render_tasks: List[Dict[str, Any]] = []

    for idx, sc in enumerate(scenes):
        st = str(sc.get("scene_type") or "clip_scene").strip().lower()
        clip_ts = float(sc.get("clip_timestamp") or min(max(2.0, video_duration - 10.0), idx * 14.0))
        seg_mp4 = work_dir / f"bd_scene_{idx:02d}.mp4"

        if st == "lyric_break":
            seg_dur = round(max(2.6, min(4.2, float(sc.get("duration_sec") or 3.6))), 3)
            safe_ts = max(0.0, min(max(0.0, video_duration - seg_dur - 0.8), clip_ts))
            excerpt_wav = _extract_song_excerpt_wav(
                source_video, safe_ts, seg_dur, work_dir / f"bd_lyric_{idx:02d}.wav"
            )
            if excerpt_wav is None:
                excerpt_wav = _make_silence_wav(seg_dur, work_dir / f"bd_lyric_sil_{idx:02d}.wav")
            voice_track_pieces.append((excerpt_wav, True))
            lyric_break_windows.append((timeline_offset, timeline_offset + seg_dur))
            scene_durations.append(seg_dur)
            render_tasks.append(
                {
                    "idx": idx,
                    "kind": "clip",
                    "scene": sc,
                    "safe_ts": safe_ts,
                    "seg_dur": seg_dur,
                    "abs_start_t": timeline_offset,
                    "blocks": [],
                    "seg_mp4": seg_mp4,
                }
            )
            timeline_offset += seg_dur
            continue

        v_mp3, v_dur, v_phrases = voice_by_idx[idx]
        pad_tail = 0.16
        seg_dur = round(v_dur + pad_tail, 3)
        blocks = _phrases_to_editorial_blocks(v_phrases, str(sc.get("narration") or ""), v_dur)
        safe_ts = max(0.0, min(max(0.0, video_duration - seg_dur - 0.8), clip_ts))

        if st in motion_types:
            if st == "typography_reveal" and str(sc.get("typo_mode") or "") in ("strike_x", "strike_bar"):
                sfx_events.append((round(timeline_offset + seg_dur * 0.28, 3), "boom", 0.36))
            elif st in ("polaroid_photo", "dual_compare", "album_vinyl"):
                sfx_events.append((round(timeline_offset + 0.05, 3), "shutter", 0.30))
            elif st in ("portrait_stat", "calendar_date"):
                sfx_events.append((round(timeline_offset + 0.04, 3), "pop", 0.32))
            elif st == "subscribe_cta":
                # Crisp click pop right when the animated cursor clicks 'S'abonner' -> 'Abonné ✓'!
                sfx_events.append((round(timeline_offset + seg_dur * 0.52, 3), "pop", 0.38))
            render_tasks.append(
                {
                    "idx": idx,
                    "kind": "motion",
                    "scene": sc,
                    "safe_ts": safe_ts,
                    "seg_dur": seg_dur,
                    "abs_start_t": timeline_offset,
                    "blocks": blocks,
                    "seg_mp4": seg_mp4,
                }
            )
        else:
            if st == "red_stamp":
                sfx_events.append((round(timeline_offset + 0.14, 3), "boom", 0.38))
            render_tasks.append(
                {
                    "idx": idx,
                    "kind": "clip",
                    "scene": sc,
                    "safe_ts": safe_ts,
                    "seg_dur": seg_dur,
                    "abs_start_t": timeline_offset,
                    "blocks": blocks,
                    "seg_mp4": seg_mp4,
                }
            )

        voice_track_pieces.append((v_mp3, False))
        scene_durations.append(seg_dur)
        timeline_offset += seg_dur

    def _run_scene_task(task: Dict[str, Any]) -> Tuple[int, Path]:
        t_idx = task["idx"]
        # Per-thread font handles avoid FreeType FT_Face contention across concurrent renders
        local_fonts = load_breakdown_fonts(scale)
        if task["kind"] == "motion":
            out_p = render_motion_graphics_scene_mp4(
                scene=task["scene"],
                scene_dur=task["seg_dur"],
                abs_start_t=task["abs_start_t"],
                blocks=task["blocks"],
                fonts=local_fonts,
                out_w=out_w,
                out_h=out_h,
                song_label=song_label,
                watermark=watermark_text,
                out_mp4=task["seg_mp4"],
                photo_path=photo_map.get(t_idx),
                artist_photo_path=artist_portrait_path,
                svg_layers=svg_cache.get(f"bd_svg_{t_idx:02d}"),
                theme_name=active_theme,
                motif_icon=active_motif,
                album_cover_path=album_map.get(t_idx),
            )
        else:
            out_p = render_clip_overlay_scene_mp4(
                source_video=source_video,
                clip_ts=task["safe_ts"],
                scene_dur=task["seg_dur"],
                scene=task["scene"],
                blocks=task["blocks"],
                fonts=local_fonts,
                out_w=out_w,
                out_h=out_h,
                song_label=song_label,
                watermark=watermark_text,
                out_mp4=task["seg_mp4"],
                work_dir=work_dir,
                idx=t_idx,
                theme_name=active_theme,
                motif_icon=active_motif,
            )
        return t_idx, out_p

    render_workers = 1 if low_mem else 3
    if render_workers == 1:
        for task in render_tasks:
            t_i, t_p = _run_scene_task(task)
            video_segments[t_i] = t_p
    else:
        with ThreadPoolExecutor(max_workers=render_workers) as rpool:
            futs = [rpool.submit(_run_scene_task, task) for task in render_tasks]
            for fut in futs:
                t_i, t_p = fut.result()
                video_segments[t_i] = t_p

    final_video_segments: List[Path] = [p for p in video_segments if p is not None]
    total_duration = round(timeline_offset, 2)

    # 4. Stitch all scenes cleanly with crisp 0.16s editorial transitions + subtle whoosh SFX
    stitched_v = work_dir / "bd_stitched.mp4"
    stitched_v, tr_ts = stitch_clips_with_transitions(
        clip_paths=final_video_segments,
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
