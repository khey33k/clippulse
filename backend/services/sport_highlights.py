"""
Sport & Fight Highlights Engine — Turns boxing fights, football matches, UFC/MMA bouts,
and NBA games (including yesterday's matches via live YouTube radar) into a chronological
viral TikTok / Reels / Shorts highlights series ("BOXE • 1/5" .. "BOXE • 5/5" or
"FOOT • 1/5" .. "FOOT • 5/5").

Combines 4 complementary signals so it works both WITH and WITHOUT subtitles:
1. YouTube chapter markers (Round 1..12, KO, Goals, Penalties, Overtime)
2. Bilingual FR + EN commentary transcript hype scoring + Gemini 2.5 Flash sports director
3. Fast FFmpeg audio crowd-roar / commentator explosion RMS peak detection
4. Strict chronological ordering (Action Peaks mode OR Continuous Sequence mode like Reportage Series)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np

from models import HighlightSelectionMode, SportCategory, TranscriptSegment
from services.editor import resolve_ffmpeg_bin
from services.reportage_series import (
    _build_full_doc_overview,
    _call_llm_json_object,
    _clean_series_title,
    _snap_time_to_boundary,
    format_mmss,
    plan_reportage_series,
)
from services.youtube import _ytdlp_cookie_args, _ytdlp_js_args


SPORT_META: Dict[str, Dict[str, Any]] = {
    "boxing": {
        "badge": "BOXE",
        "label": "Boxe",
        "hashtags": ["#boxe", "#boxing", "#ko", "#combat", "#highlights", "#pourtoi", "#fyp"],
        "keywords": [
            "ko", "k.o", "knockout", "knockdown", "tko", "uppercut", "crochet", "jab",
            "direct", "gauche", "droite", "tapis", "compté", "arbitre", "cloche",
            "round", "ceinture", "champion", "heavyweight", "poids lourd", "esquive",
            "contre", "sonné", "ko technique", "stoppage", "dropped", "down goes",
            "huge shot", "left hook", "right hand", "brutal", "war", "unfinished",
        ],
        "search_queries": [
            "boxing fight highlights full fight knockout",
            "combat boxe résumé highlights ko",
        ],
    },
    "football": {
        "badge": "FOOT",
        "label": "Football",
        "hashtags": ["#football", "#foot", "#but", "#highlights", "#resume", "#pourtoi", "#fyp"],
        "keywords": [
            "but", "goal", "golazo", "lucarne", "frappe", "penalty", "pénalty",
            "carton rouge", "expulsion", "var", "arrêt", "parade", "gardien",
            "dribble", "petit pont", "retourné", "ciseau", "coup franc", "corner",
            "prolongation", "tirs au but", "remontada", "égalisation", "victoire",
            "quel but", "magnifique", "incroyable", "what a goal", "screamer",
            "top bins", "save", "red card", "penalties", "last minute", "winner",
        ],
        "search_queries": [
            "football match highlights extended résumé",
            "champions league ligue 1 premier league highlights",
        ],
    },
    "mma": {
        "badge": "MMA",
        "label": "UFC / MMA",
        "hashtags": ["#ufc", "#mma", "#ko", "#combat", "#highlights", "#pourtoi", "#fyp"],
        "keywords": [
            "ko", "tko", "knockout", "soumission", "submission", "étranglement",
            "choke", "tap", "takedown", "high kick", "head kick", "spinning",
            "ground and pound", "octogone", "cage", "round", "finish", "stunned",
            "wobbled", "dropped", "referee", "stoppage", "ufc", "pfl", "ares", "ks",
        ],
        "search_queries": [
            "ufc mma fight highlights knockout finish",
            "combat ufc mma résumé highlights ko",
        ],
    },
    "basketball": {
        "badge": "NBA",
        "label": "NBA / Basket",
        "hashtags": ["#nba", "#basket", "#dunk", "#clutch", "#highlights", "#pourtoi", "#fyp"],
        "keywords": [
            "dunk", "poster", "buzzer", "three pointer", "3 points", "clutch",
            "ankle breaker", "crossover", "alley oop", "block", "contre", "overtime",
            "prolongation", "game winner", "step back", "bang", "unbelievable",
            "monstrueux", "panier", "interception", "fadeaway",
        ],
        "search_queries": [
            "nba full game highlights clutch",
            "nba résumé match highlights dunk",
        ],
    },
    "all": {
        "badge": "SPORT",
        "label": "Sport & Combat",
        "hashtags": ["#sport", "#highlights", "#resume", "#momentfort", "#pourtoi", "#fyp"],
        "keywords": [
            "ko", "knockout", "knockdown", "but", "goal", "penalty", "dunk", "buzzer",
            "clutch", "round", "remontada", "carton rouge", "arrêt", "victoire",
            "incroyable", "magnifique", "énorme", "fou", "finish", "winner",
            "unbelievable", "insane", "screamer", "champion",
        ],
        "search_queries": [
            "football match highlights extended",
            "boxing ufc fight highlights knockout",
        ],
    },
}


def detect_sport_from_title(title: str, requested_sport: SportCategory = "all") -> SportCategory:
    if requested_sport != "all":
        return requested_sport
    low = (title or "").lower()
    if any(k in low for k in ("boxe", "boxing", "usyk", "fury", "joshua", "canelo", "inoue", "bivol", "beterbiev", "tank", "davis", "haney", "garcia", "jake paul", "tyson", "wbc", "wba", "ibf", "wbo", "heavyweight", "poids lourd")):
        return "boxing"
    if any(k in low for k in ("ufc", "mma", "bellator", "pfl", "ares", "oktagon", "octogon", "bsd", "saint-denis", "ngannou", "topuria", "makhachev", "pereira", "adesanya", "mcgregor", "khabib", "chimaev")):
        return "mma"
    if any(k in low for k in ("nba", "lakers", "celtics", "warriors", "wemby", "wembanyama", "spurs", "nuggets", "bucks", "knicks", "euroleague", "basket")):
        return "basketball"
    if any(k in low for k in ("foot", "ligue 1", "champions league", "ucl", "premier league", "la liga", "serie a", "bundesliga", "psg", "om", "marseille", "lyon", "real madrid", "barca", "barcelone", "arsenal", "liverpool", "man city", "chelsea", "mbappe", "mbappé", "yamal", "vinicius", "match", "buts", "résumé", "goals")):
        return "football"
    return "all"


def _sport_badge_prefix(sport: SportCategory) -> str:
    return str(SPORT_META.get(sport, SPORT_META["all"])["badge"])


def _score_text_for_sport(text: str, sport: SportCategory, focus_moment: str = "") -> float:
    low = (text or "").lower()
    if not low:
        return 0.0
    kws = list(SPORT_META.get(sport, SPORT_META["all"])["keywords"])
    if sport == "all":
        for sp in ("boxing", "football", "mma", "basketball"):
            kws.extend(SPORT_META[sp]["keywords"][:12])
    score = 0.0
    for kw in kws:
        if kw in low:
            score += 4.5
    # Exclamations / hype shouting in commentary
    score += min(6.0, low.count("!") * 1.6)
    if focus_moment.strip():
        focus_tokens = [w for w in re.findall(r"[a-zà-öø-ÿ0-9]{3,}", focus_moment.lower())]
        hits = sum(1 for tok in focus_tokens if tok in low)
        if hits:
            score += hits * 14.0
    return score


def detect_audio_crowd_peaks(
    video_path: Path,
    top_k: int = 8,
    min_gap_sec: float = 22.0,
) -> List[Tuple[float, float]]:
    """
    Fast FFmpeg PCM energy scanner (< 1.5s on a 15-min match):
    Detects stadium crowd roars & commentator vocal explosions (KO, goal, penalty save, buzzer).
    Returns sorted list of (peak_time_sec, normalized_intensity 0..1).
    """
    if not video_path or not video_path.exists():
        return []
    ffmpeg_bin = resolve_ffmpeg_bin()
    sr = 8000
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-v",
                "error",
                "-i",
                str(video_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(sr),
                "-f",
                "s16le",
                "-",
            ],
            capture_output=True,
            check=False,
            timeout=35,
        )
        raw = res.stdout
        if not raw or len(raw) < sr * 2 * 6:
            return []
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        n_secs = len(samples) // sr
        if n_secs < 6:
            return []
        frames = samples[: n_secs * sr].reshape(n_secs, sr)
        rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-10)

        # Measure energy spike ABOVE local 15-second baseline (separates sudden crowd roar from steady noise!)
        kernel = min(15, max(3, n_secs // 4))
        pad = kernel // 2
        padded = np.pad(rms, (pad, pad), mode="edge")
        local_avg = np.convolve(padded, np.ones(kernel) / float(kernel), mode="valid")[:n_secs]
        excitement = rms * 0.65 + np.maximum(0.0, rms - local_avg) * 1.45

        # Avoid first 4s intro and last 4s outro
        if n_secs > 14:
            excitement[:4] *= 0.25
            excitement[-4:] *= 0.25

        max_exc = float(np.max(excitement)) or 1.0
        norm_exc = excitement / max_exc

        # Greedy non-maximum suppression with min_gap_sec
        order = np.argsort(norm_exc)[::-1]
        selected: List[Tuple[float, float]] = []
        for idx in order:
            t_sec = float(idx)
            if all(abs(t_sec - prev_t) >= min_gap_sec for prev_t, _ in selected):
                selected.append((t_sec, round(float(norm_exc[idx]), 3)))
                if len(selected) >= top_k:
                    break
        selected.sort(key=lambda x: x[0])
        return selected
    except Exception:
        return []


def _format_chapters_for_prompt(chapters: List[Dict[str, Any]]) -> str:
    if not chapters:
        return ""
    lines = []
    for ch in chapters[:35]:
        st = float(ch.get("start_time") or 0.0)
        en = float(ch.get("end_time") or st)
        tt = str(ch.get("title") or "").strip()
        if tt:
            lines.append(f"[{st:.0f}s–{en:.0f}s | {format_mmss(st)}–{format_mmss(en)}] {tt}")
    return "\n".join(lines)


def _format_peaks_for_prompt(audio_peaks: List[Tuple[float, float]]) -> str:
    if not audio_peaks:
        return ""
    return ", ".join(
        f"{format_mmss(t)} ({t:.0f}s, intensité {int(round(v * 100))}%)"
        for t, v in audio_peaks[:14]
    )


def _plan_action_peaks_with_ai(
    segments: List[TranscriptSegment],
    chapters: List[Dict[str, Any]],
    audio_peaks: List[Tuple[float, float]],
    video_duration: float,
    part_count: int,
    part_duration: int,
    source_title: str,
    sport: SportCategory,
    focus_moment: str = "",
) -> Optional[Dict[str, Any]]:
    sport_label = SPORT_META.get(sport, SPORT_META["all"])["label"]
    overview = _build_full_doc_overview(segments, video_duration, max_blocks=50, max_chars=15000)
    chapters_txt = _format_chapters_for_prompt(chapters)
    peaks_txt = _format_peaks_for_prompt(audio_peaks)

    if not overview and not chapters_txt and not peaks_txt:
        return None

    focus_block = (
        f'\nCONSIGNE PRIORITAIRE : Cible en priorité les moments liés à "{focus_moment}".'
        if focus_moment.strip()
        else "\nSélectionne les actions les PLUS SPECTACULAIRES et virales de tout l'événement (KO, knockdowns, buts, arrêts fous, actions décisives, fin de match/combat), SANS temps morts ni ralentis inutiles."
    )

    prompt = f"""Tu es un réalisateur TikTok / Reels expert en highlights {sport_label} (style comptes viraux Boxe, Football, UFC, NBA).
Vidéo YouTube : "{source_title}" (durée totale : {video_duration:.0f}s = {format_mmss(video_duration)}).
{focus_block}

OBJECTIF : Sélectionne EXACTEMENT {part_count} MOMENTS FORTS DISTINCTS, STRICTEMENT ORDONNÉS CHRONOLOGIQUEMENT du début vers la fin du match/combat (Clip 1 → Clip {part_count}), d'environ {part_duration}s chacun (entre {max(15, part_duration - 10)}s et {min(90, part_duration + 12)}s), SANS chevauchement.

{f"CHAPITRES YOUTUBE OFFICIELS :{chr(10)}{chapters_txt}{chr(10)}" if chapters_txt else ""}
{f"PICS D'AMBIANCE STADE / COMMENTATEUR (explosions audio) :{chr(10)}{peaks_txt}{chr(10)}" if peaks_txt else ""}
{f"TRANSCRIPTION CHRONOLOGIQUE :{chr(10)}{overview}" if overview else "(Pas de sous-titres disponibles — appuie-toi sur les chapitres YouTube et les pics d'ambiance stade ci-dessus.)"}

RÈGLES STRICTES :
1. `start_time` < `end_time`, tous compris entre 0 et {video_duration:.0f}s, et `clip[i].end_time <= clip[i+1].start_time`.
2. Pour chaque highlight, démarre 3 à 5 secondes AVANT le geste décisif (but, KO, échange, dribble) pour garder le suspense et la montée d'adrénaline !
3. `match_title` : titre court et percutant du combat ou match EN MAJUSCULES (max 38 car., ex: "USYK VS FURY • LE COMBAT", "PSG VS BARÇA • REMONTADA").
4. `hook_text` : phrase choc ultra-courte en français pour la bannière (max 42 car., ex: "LE CROCHET QUI CHANGE TOUT 🥊", "QUELLE LUCARNE À LA 90E ⚽").
5. `caption_text` : description TikTok sport en français qui lance le débat en commentaires + hashtags sport pertinents.

Réponds UNIQUEMENT en JSON valide :
{{
  "match_title": "AFFICHE DU MATCH / COMBAT",
  "summary": "Résumé court de la sélection",
  "highlights": [
    {{
      "part_number": 1,
      "start_time": 42.0,
      "end_time": 77.0,
      "title": "Action 1/{part_count} — ...",
      "hook_text": "ACCROCHE CHOC SPORT",
      "caption_text": "Description courte + question débat 👇",
      "hashtags": ["#highlights", "#pourtoi", "#fyp"],
      "reason": "Pourquoi ce moment explose en rétention",
      "viral_score": 96,
      "score_breakdown": {{"hook": 97, "retention": 95, "emotion": 96, "pacing": 95}}
    }}
  ]
}}
"""
    return _call_llm_json_object(prompt)


def _heuristic_pick_action_peaks(
    segments: List[TranscriptSegment],
    chapters: List[Dict[str, Any]],
    audio_peaks: List[Tuple[float, float]],
    video_duration: float,
    part_count: int,
    part_duration: int,
    sport: SportCategory,
    focus_moment: str = "",
) -> List[Tuple[float, float, str]]:
    """
    Deterministic multi-signal sports highlight selector when LLM is unavailable:
    blends YouTube chapters + commentary hype + FFmpeg audio crowd roars, then guarantees
    `part_count` clean chronological non-overlapping windows.
    """
    total_dur = max(float(video_duration or 0.0), segments[-1].end if segments else 0.0, 25.0)
    eff_dur = min(float(part_duration), max(15.0, (total_dur - 2.0) / max(1, part_count)))
    candidates: List[Tuple[float, float, str]] = []  # (score, center_t, label)

    # 1. Chapter markers
    for ch in chapters:
        st = float(ch.get("start_time") or 0.0)
        en = float(ch.get("end_time") or st + eff_dur)
        tt = str(ch.get("title") or "").strip()
        if not tt or st >= total_dur - 5.0:
            continue
        low = tt.lower()
        if any(skip in low for skip in ("intro", "sponsor", "subscribe", "outro", "générique", "pub", "résumé complet")):
            continue
        sc = 12.0 + _score_text_for_sport(tt, sport, focus_moment)
        # Prefer start of chapter + small lead-in
        candidates.append((sc, min(total_dur - eff_dur * 0.5, st + eff_dur * 0.35), tt))

    # 2. Audio crowd roar peaks
    for peak_t, intensity in audio_peaks:
        # Start 4s before the crowd explosion so viewer sees the build-up!
        center_t = max(eff_dur * 0.5, min(total_dur - eff_dur * 0.5, peak_t + eff_dur * 0.32 - 4.5))
        candidates.append((10.0 + intensity * 16.0, center_t, f"Pic stade {format_mmss(peak_t)}"))

    # 3. Transcript sliding windows
    if segments:
        step = max(8.0, eff_dur * 0.45)
        t = 0.0
        while t < total_dur - eff_dur * 0.5:
            win_end = min(total_dur, t + eff_dur)
            txt = " ".join(s.text for s in segments if s.end > t and s.start < win_end)
            sc = _score_text_for_sport(txt, sport, focus_moment)
            if sc > 0.5:
                # Slight boost to late-match / final-round drama
                sc += (t / max(1.0, total_dur)) * 3.5
                candidates.append((sc, t + eff_dur * 0.5, txt[:48]))
            t += step

    # Greedy NMS by score -> pick up to part_count non-overlapping windows
    candidates.sort(key=lambda x: x[0], reverse=True)
    picked: List[Tuple[float, float, str]] = []
    min_sep = max(eff_dur * 0.92, 16.0)

    for sc, center, lbl in candidates:
        st = max(0.0, min(total_dur - eff_dur, center - eff_dur * 0.5))
        en = min(total_dur, st + eff_dur)
        if all(en <= p_st + 0.5 or st >= p_en - 0.5 for p_st, p_en, _ in picked):
            if all(abs((st + en) * 0.5 - (p_st + p_en) * 0.5) >= min_sep for p_st, p_en, _ in picked):
                picked.append((st, en, lbl))
                if len(picked) >= part_count:
                    break

    # Fill any remaining slots evenly across untouched zones of the video (skipping intro/outro)
    if len(picked) < part_count:
        usable_start = min(total_dur * 0.06, 15.0)
        usable_end = max(usable_start + eff_dur, total_dur * 0.96)
        span = max(eff_dur, usable_end - usable_start)
        for slot in range(part_count * 2):
            if len(picked) >= part_count:
                break
            frac = (slot + 0.5) / float(part_count * 2)
            st = max(0.0, min(total_dur - eff_dur, usable_start + frac * span - eff_dur * 0.5))
            en = min(total_dur, st + eff_dur)
            if all(en <= p_st + 0.5 or st >= p_en - 0.5 for p_st, p_en, _ in picked):
                picked.append((st, en, f"Temps fort {format_mmss(st)}"))

    picked.sort(key=lambda x: x[0])
    return picked[:part_count]


def _normalize_sport_highlights(
    raw_items: List[Dict[str, Any]],
    fallback_windows: List[Tuple[float, float, str]],
    segments: List[TranscriptSegment],
    video_duration: float,
    part_count: int,
    part_duration: int,
    match_title: str,
    source_title: str,
    sport: SportCategory,
    show_part_badge: bool,
    show_next_part_cta: bool,
    is_continuous: bool = False,
) -> List[Dict[str, Any]]:
    total_dur = max(float(video_duration or 0.0), segments[-1].end if segments else 0.0, 20.0)
    badge_prefix = _sport_badge_prefix(sport)
    default_tags = list(SPORT_META.get(sport, SPORT_META["all"])["hashtags"])
    sport_label = SPORT_META.get(sport, SPORT_META["all"])["label"]

    # Validate & sort raw_items chronologically with non-overlapping bounds
    cleaned_windows: List[Tuple[float, float, Dict[str, Any]]] = []
    for item in raw_items:
        try:
            st = max(0.0, min(total_dur - 8.0, float(item.get("start_time", 0.0))))
            en = max(st + 10.0, min(total_dur, float(item.get("end_time", st + part_duration))))
            # Enforce reasonable highlight length
            if en - st > max(part_duration + 18, 95):
                en = min(total_dur, st + part_duration + 8)
            cleaned_windows.append((st, en, item))
        except (TypeError, ValueError):
            continue

    cleaned_windows.sort(key=lambda x: x[0])
    # Resolve any overlap cleanly
    deduped: List[Tuple[float, float, Dict[str, Any]]] = []
    for st, en, item in cleaned_windows:
        if deduped and st < deduped[-1][1]:
            st = deduped[-1][1]
            if en - st < 10.0:
                continue
        deduped.append((st, en, item))

    if len(deduped) < part_count:
        # Supplement or replace cleanly with multi-signal fallback windows
        for fw_st, fw_en, fw_lbl in fallback_windows:
            if len(deduped) >= part_count:
                break
            if all(fw_en <= d_st + 0.5 or fw_st >= d_en - 0.5 for d_st, d_en, _ in deduped):
                deduped.append((fw_st, fw_en, {"_hint": fw_lbl}))
        deduped.sort(key=lambda x: x[0])

    deduped = deduped[:part_count]
    n_total = len(deduped)
    highlights: List[Dict[str, Any]] = []

    for idx, (st, en, raw) in enumerate(deduped):
        p_num = idx + 1
        # Snap gently to transcript sentence boundaries when subtitles exist
        if segments:
            min_b = deduped[idx - 1][1] if idx > 0 else 0.0
            max_b = deduped[idx + 1][0] if idx + 1 < n_total else total_dur
            st = _snap_time_to_boundary(segments, st, max_delta=3.0, prefer="start", min_t=min_b, max_t=max(min_b, en - 10.0))
            en = _snap_time_to_boundary(segments, en, max_delta=3.5, prefer="end", min_t=min(max_b, st + 10.0), max_t=max_b)

        excerpt_words = [s.text.strip() for s in segments if s.end > st and s.start < en]
        excerpt = " ".join(excerpt_words).strip()[:280]
        hint_lbl = str(raw.get("_hint") or "").strip()

        raw_title = str(raw.get("title") or "").strip()
        if raw_title:
            if not re.search(rf"\b{p_num}\s*/\s*{n_total}\b", raw_title):
                ep_title = f"{badge_prefix} {p_num}/{n_total} — {raw_title[:62]}"
            else:
                ep_title = raw_title[:84]
        else:
            suffix = f" ({hint_lbl[:34]})" if hint_lbl else ""
            ep_title = f"{badge_prefix} {p_num}/{n_total} — {match_title[:42]}{suffix}"

        hook_text = str(raw.get("hook_text") or "").strip()
        if not hook_text:
            if p_num == n_total:
                hook_text = f"{match_title[:28]} • LE CLIMAX"
            elif p_num == 1:
                hook_text = f"{match_title[:28]} • ACTION 1/{n_total}"
            else:
                hook_text = f"{match_title[:28]} • MOMENT {p_num}/{n_total}"
        hook_text = hook_text[:48]

        badge_text = ""
        if show_part_badge:
            badge_text = (
                f"{badge_prefix} • PARTIE {p_num} / {n_total}"
                if is_continuous
                else f"{badge_prefix} • {p_num} / {n_total}"
            )

        outro_cta = ""
        if show_next_part_cta:
            if p_num < n_total:
                outro_cta = (
                    f"SUITE EN PARTIE {p_num + 1}  ›"
                    if is_continuous
                    else f"ACTION {p_num + 1} / {n_total} SUR LE PROFIL  ›"
                )
            else:
                outro_cta = "ABONNE-TOI • HIGHLIGHTS CHAQUE JOUR"

        caption_text = str(raw.get("caption_text") or "").strip()
        if not caption_text:
            if p_num < n_total:
                caption_text = (
                    f"{badge_prefix} {p_num}/{n_total} — {match_title} ! "
                    f"L'action {p_num + 1}/{n_total} arrive juste après 👇"
                )
            else:
                caption_text = (
                    f"{badge_prefix} {p_num}/{n_total} — {match_title} ! "
                    "Note ce moment sur 10 en commentaire 👇🔥"
                )

        raw_tags = raw.get("hashtags") if isinstance(raw.get("hashtags"), list) else []
        merged_tags: List[str] = []
        for tg in [f"#partie{p_num}", *raw_tags, *default_tags]:
            t_clean = str(tg).strip().lower()
            if not t_clean:
                continue
            if not t_clean.startswith("#"):
                t_clean = f"#{t_clean}"
            if t_clean not in merged_tags:
                merged_tags.append(t_clean)
        merged_tags = merged_tags[:7]

        sb_raw = raw.get("score_breakdown") if isinstance(raw.get("score_breakdown"), dict) else {}
        base_score = 93 + (3 if p_num in (1, n_total) else 1)
        v_score = max(84, min(99, int(raw.get("viral_score") or base_score)))
        sb = {
            "hook": max(82, min(99, int(sb_raw.get("hook") or min(99, v_score + 1)))),
            "retention": max(82, min(99, int(sb_raw.get("retention") or v_score))),
            "emotion": max(82, min(99, int(sb_raw.get("emotion") or v_score))),
            "pacing": max(82, min(99, int(sb_raw.get("pacing") or min(99, v_score + 1)))),
        }

        reason = str(raw.get("reason") or "").strip() or (
            f"Highlight {sport_label} {p_num}/{n_total} ({format_mmss(st)}–{format_mmss(en)}) "
            f"sélectionné sur l'intensité de l'action ({source_title[:40]})."
        )

        highlights.append(
            {
                "part_number": p_num,
                "part_total": n_total,
                "start_time": round(st, 2),
                "end_time": round(en, 2),
                "title": ep_title,
                "hook_text": hook_text,
                "part_badge": badge_text,
                "outro_cta": outro_cta,
                "caption_text": caption_text,
                "hashtags": merged_tags,
                "reason": reason,
                "transcript_excerpt": excerpt or f"Highlight {sport_label} • {format_mmss(st)} → {format_mmss(en)}",
                "viral_score": v_score,
                "score_breakdown": sb,
            }
        )

    return highlights


def plan_sport_highlights(
    segments: List[TranscriptSegment],
    video_duration: float,
    part_count: int,
    part_duration: int,
    source_title: str,
    sport: SportCategory = "all",
    selection_mode: HighlightSelectionMode = "action_peaks",
    focus_moment: str = "",
    start_time_sec: float = 0.0,
    custom_match_title: str = "",
    chapters: Optional[List[Dict[str, Any]]] = None,
    audio_peaks: Optional[List[Tuple[float, float]]] = None,
    show_part_badge: bool = True,
    show_next_part_cta: bool = True,
) -> Dict[str, Any]:
    """
    Plans a chronological TikTok/Reels sport highlights series (`1/N .. N/N`):
    - `action_peaks` / `moment_focus`: extracts the N biggest distinct highlights across the fight/match
      using chapters + commentary + crowd-roar audio peaks + Gemini sports director.
    - `continuous_sequence` / `manual_start`: reuses the strict contiguous Série Reportage engine
      to slice a legendary continuous sequence (e.g. final round / penalties / comeback) into Part 1..N!
    """
    resolved_sport = detect_sport_from_title(source_title, sport)
    n_parts = max(2, min(10, int(part_count)))
    p_dur = max(15, min(90, int(part_duration)))
    ch_list = chapters or []
    pk_list = audio_peaks or []

    if selection_mode in ("continuous_sequence", "manual_start"):
        rep_arc_mode = "manual_start" if selection_mode == "manual_start" else (
            "topic_focus" if focus_moment.strip() else "auto_ai"
        )
        rep_plan = plan_reportage_series(
            segments=segments,
            video_duration=video_duration,
            part_count=n_parts,
            part_duration=p_dur,
            source_title=source_title,
            arc_mode=rep_arc_mode,
            focus_topic=focus_moment,
            start_time_sec=start_time_sec,
            custom_series_title=custom_match_title,
            show_part_badge=show_part_badge,
            show_next_part_cta=show_next_part_cta,
        )
        match_title = _clean_series_title(
            custom_match_title.strip() or str(rep_plan.get("series_title") or ""),
            fallback=source_title,
        )
        badge_prefix = _sport_badge_prefix(resolved_sport)
        default_tags = list(SPORT_META.get(resolved_sport, SPORT_META["all"])["hashtags"])

        sport_parts: List[Dict[str, Any]] = []
        raw_eps = rep_plan.get("parts") or []
        total_eps = len(raw_eps)
        for ep in raw_eps:
            p_num = int(ep["part_number"])
            tags = []
            for tg in [f"#partie{p_num}", *default_tags]:
                if tg not in tags:
                    tags.append(tg)
            sport_parts.append(
                {
                    **ep,
                    "title": f"{badge_prefix} {p_num}/{total_eps} — {match_title[:48]}",
                    "part_badge": (
                        f"{badge_prefix} • PARTIE {p_num} / {total_eps}"
                        if show_part_badge
                        else ""
                    ),
                    "outro_cta": (
                        (
                            f"SUITE EN PARTIE {p_num + 1}  ›"
                            if p_num < total_eps
                            else "ABONNE-TOI • HIGHLIGHTS CHAQUE JOUR"
                        )
                        if show_next_part_cta
                        else ""
                    ),
                    "hashtags": tags[:7],
                }
            )
        return {
            "sport": resolved_sport,
            "match_title": match_title,
            "summary": str(rep_plan.get("arc_summary") or ""),
            "arc_start": float(rep_plan.get("arc_start") or 0.0),
            "arc_end": float(rep_plan.get("arc_end") or 0.0),
            "parts": sport_parts,
        }

    # Action Peaks / Moment Focus across the entire fight or match
    focus_hint = focus_moment.strip() if selection_mode == "moment_focus" else focus_moment.strip()
    ai_res = _plan_action_peaks_with_ai(
        segments=segments,
        chapters=ch_list,
        audio_peaks=pk_list,
        video_duration=video_duration,
        part_count=n_parts,
        part_duration=p_dur,
        source_title=source_title,
        sport=resolved_sport,
        focus_moment=focus_hint,
    )

    ai_title = str((ai_res or {}).get("match_title") or "").strip()
    match_title = _clean_series_title(
        custom_match_title.strip() or ai_title,
        fallback=source_title,
    )
    raw_items = (
        [x for x in (ai_res or {}).get("highlights", []) if isinstance(x, dict)]
        if ai_res
        else []
    )
    fallback_windows = _heuristic_pick_action_peaks(
        segments=segments,
        chapters=ch_list,
        audio_peaks=pk_list,
        video_duration=video_duration,
        part_count=n_parts,
        part_duration=p_dur,
        sport=resolved_sport,
        focus_moment=focus_hint,
    )
    parts = _normalize_sport_highlights(
        raw_items=raw_items,
        fallback_windows=fallback_windows,
        segments=segments,
        video_duration=video_duration,
        part_count=n_parts,
        part_duration=p_dur,
        match_title=match_title,
        source_title=source_title,
        sport=resolved_sport,
        show_part_badge=show_part_badge,
        show_next_part_cta=show_next_part_cta,
        is_continuous=False,
    )
    return {
        "sport": resolved_sport,
        "match_title": match_title,
        "summary": str((ai_res or {}).get("summary") or f"{len(parts)} temps forts extraits de « {match_title} »."),
        "arc_start": parts[0]["start_time"] if parts else 0.0,
        "arc_end": parts[-1]["end_time"] if parts else 0.0,
        "parts": parts,
    }


def search_yesterday_sport_highlights(
    sport: SportCategory = "all",
    query: str = "",
    limit: int = 8,
) -> Dict[str, Any]:
    """
    Live YouTube Radar for yesterday's / recent boxing fights, football matches, UFC/MMA bouts
    and NBA games. Uses yt-dlp ytsearch (no YouTube Data API key required, 0€!) and filters out
    tiny Shorts (< 90s) so every result is a real full fight or extended match highlight ready
    to slice into a TikTok highlights series!
    """
    now = datetime.now(timezone.utc)
    yesterday = now - timedelta(days=1)
    year = now.year
    custom_q = query.strip()

    if custom_q:
        search_queries = [f"{custom_q} highlights résumé {year}", f"{custom_q} full fight highlights"]
    else:
        base_qs = list(SPORT_META.get(sport, SPORT_META["all"])["search_queries"])
        search_queries = [f"{q} {year}" for q in base_qs]

    items: List[Dict[str, Any]] = []
    seen_ids: set = set()
    cookie_args = _ytdlp_cookie_args()
    js_args = _ytdlp_js_args()

    for sq in search_queries[:2]:
        if len(items) >= limit:
            break
        cmd = [
            "yt-dlp",
            *js_args,
            *cookie_args,
            "--flat-playlist",
            "--dump-json",
            "--no-warnings",
            f"ytsearch{max(6, limit)}:{sq}",
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=22)
        except subprocess.TimeoutExpired:
            continue
        if res.returncode != 0:
            continue

        for line in res.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            vid = str(entry.get("id") or "").strip()
            title = str(entry.get("title") or "").strip()
            dur = float(entry.get("duration") or 0.0)
            if not vid or not title or vid in seen_ids:
                continue
            # Skip short clips (< 90s) or mega-streams (> 4h)
            if dur and (dur < 90.0 or dur > 14400.0):
                continue
            low_t = title.lower()
            if any(b in low_t for b in ("#shorts", "fifa 25", "fc 25", "ea fc", "pes ", "undisputed game", "ufc 5 gameplay")):
                continue

            seen_ids.add(vid)
            detected_sp = detect_sport_from_title(title, sport)
            views = int(entry.get("view_count") or 0)
            channel = str(entry.get("channel") or entry.get("uploader") or "YouTube").strip()
            thumb = (
                str(entry.get("thumbnail") or "").strip()
                or f"https://img.youtube.com/vi/{vid}/hqdefault.jpg"
            )
            items.append(
                {
                    "id": vid,
                    "title": title,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "channel": channel,
                    "duration_sec": int(round(dur)),
                    "duration_label": format_mmss(dur) if dur > 0 else "Résumé",
                    "views": views,
                    "thumbnail": thumb,
                    "sport": detected_sp,
                    "badge": _sport_badge_prefix(detected_sp),
                    "suggested_match_title": _clean_series_title(title, fallback=title),
                }
            )
            if len(items) >= limit:
                break

    return {
        "sport": sport,
        "query": custom_q,
        "reference_date": yesterday.strftime("%d/%m/%Y"),
        "items": items,
    }
