"""
Reportage Series Engine — Turns long YouTube documentaries / reportages into a cohesive,
chronological TikTok / Reels / Shorts series ("Partie 1/5", "Partie 2/5", ..., "Partie 5/5")
centered on the single most captivating continuous narrative arc, with sentence-clean cuts
and high-retention cliffhangers between parts.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from models import ReportageArcMode, TranscriptSegment


# Documentary tension & story-hook keywords (FR + EN) used for full-length arc scoring
REPORTAGE_TENSION_KEYWORDS = [
    "police",
    "perquisition",
    "flagrant",
    "interpellation",
    "cartel",
    "trafic",
    "prison",
    "cellule",
    "danger",
    "menace",
    "caméra cachée",
    "infiltration",
    "secret",
    "vérité",
    "scandale",
    "arnaque",
    "piège",
    "million",
    "milliard",
    "argent",
    "braquage",
    "évasion",
    "fuite",
    "enquête",
    "révélation",
    "interdit",
    "clandestin",
    "témoignage",
    "exclusif",
    "choc",
    "incroyable",
    "jamais",
    "soudain",
    "pourquoi",
    "comment",
    "découverte",
    "suspect",
    "victime",
    "crime",
    "meurtre",
    "dossier",
    "opération",
    "alerte",
    "tension",
    "risque",
    "pression",
    "secret",
    "exposed",
    "police",
    "arrest",
    "caught",
]

CLIFFHANGER_END_WORDS = (
    "mais",
    "sauf que",
    "pourtant",
    "soudain",
    "tout à coup",
    "à ce moment",
    "et là",
    "ce qu'il",
    "ce qu'ils",
    "ce qu'elle",
    "la vérité",
    "découvrir",
    "personne",
    "impossible",
    "trop tard",
    "attention",
    "?",
    "!",
)


def parse_timecode_to_seconds(raw: str) -> float:
    """Parses 'MM:SS', 'HH:MM:SS', or plain seconds string into float seconds."""
    text = (raw or "").strip()
    if not text:
        return 0.0
    if ":" in text:
        parts = [p.strip() for p in text.split(":") if p.strip()]
        try:
            nums = [float(p) for p in parts]
        except ValueError:
            return 0.0
        if len(nums) == 2:
            return max(0.0, nums[0] * 60.0 + nums[1])
        if len(nums) == 3:
            return max(0.0, nums[0] * 3600.0 + nums[1] * 60.0 + nums[2])
        return 0.0
    try:
        return max(0.0, float(text.replace(",", ".")))
    except ValueError:
        return 0.0


def format_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    h = s // 3600
    m = (s % 3600) // 60
    r = s % 60
    return f"{h}:{m:02d}:{r:02d}" if h > 0 else f"{m:02d}:{r:02d}"


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError("Réponse JSON objet introuvable")
    return json.loads(match.group(0))


def _call_llm_json_object(prompt: str) -> Optional[Dict[str, Any]]:
    gemini_key = os.getenv("GEMINI_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={gemini_key}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.35,
                "responseMimeType": "application/json",
            },
        }
        try:
            with httpx.Client(timeout=50.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                return _extract_json_object(text)
        except Exception:
            pass

    if openai_key:
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": model,
            "temperature": 0.35,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Tu es un monteur TV & TikTok expert en séries documentaires "
                        "(Partie 1, 2, 3, 4, 5). Réponds uniquement en JSON objet valide."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {openai_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=50.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                text = resp.json()["choices"][0]["message"]["content"]
                return _extract_json_object(text)
        except Exception:
            pass

    return None


def _clean_series_title(raw: str, fallback: str) -> str:
    """
    Preserves viral French TikTok story hooks in clean sentence-case (up to 92 chars)
    like "Il s'est fait voler 1600€ sur son compte CPF et confronte les escros"
    instead of truncated ALL-CAPS headers.
    """
    txt = (raw or "").strip()
    if not txt:
        txt = fallback or "Ce reportage choque tout le monde"
    # Strip YouTube brackets/channel suffixes like " | Enquête Exclusive", "[Documentaire]"
    txt = re.sub(r"[\(\[][^\)\]]*[\)\]]", "", txt)
    txt = re.split(r"\s*[\|•—]\s*", txt)[0]
    txt = re.sub(r"\s+", " ", txt).strip()
    if len(txt) > 92:
        words = txt.split()
        out = ""
        for w in words:
            if len(out) + len(w) + 1 > 92:
                break
            out = f"{out} {w}".strip()
        txt = out or txt[:92]
    if not txt:
        return "Ce reportage choque tout le monde"
    # Convert screaming ALL-CAPS fallback titles into natural readable sentence case
    if txt.isupper() and len(txt) > 10:
        txt = txt[0] + txt[1:].lower()
    elif txt[0].islower():
        txt = txt[0].upper() + txt[1:]
    return txt


def _build_full_doc_overview(
    segments: List[TranscriptSegment],
    video_duration: float,
    max_blocks: int = 55,
    max_chars: int = 18000,
) -> str:
    """
    Compresses even a 2-hour documentary transcript into <=55 evenly distributed
    chapter blocks covering 100% of the video so the LLM never misses the climax!
    """
    usable = [s for s in segments if s.text.strip()]
    if not usable:
        return ""
    total_dur = max(video_duration, usable[-1].end, 60.0)
    block_dur = max(25.0, total_dur / float(max_blocks))

    blocks: List[str] = []
    char_budget_per_block = max(120, max_chars // max(1, max_blocks))
    cur_start = 0.0
    seg_idx = 0
    n_segs = len(usable)

    while cur_start < total_dur and len(blocks) < max_blocks:
        cur_end = min(total_dur, cur_start + block_dur)
        texts: List[str] = []
        while seg_idx < n_segs and usable[seg_idx].start < cur_end:
            if usable[seg_idx].end > cur_start:
                texts.append(usable[seg_idx].text.strip())
            seg_idx += 1
        joined = " ".join(texts).strip()
        if joined:
            excerpt = joined[:char_budget_per_block].strip()
            blocks.append(
                f"[{cur_start:.0f}s–{cur_end:.0f}s | {format_mmss(cur_start)}–{format_mmss(cur_end)}] {excerpt}"
            )
        cur_start = cur_end

    return "\n".join(blocks)


def _score_window_segments(
    window_segs: List[TranscriptSegment],
    focus_tokens: List[str],
) -> float:
    """
    Scores a candidate documentary arc window by average per-segment narrative tension
    and topic relevance — ensuring a pure, cohesive, non-stop gripping chapter always
    beats a diluted bridge window spanning boring filler between two unrelated scenes!
    """
    if not window_segs:
        return 0.0
    seg_scores: List[float] = []
    total_words = 0
    for seg in window_segs:
        txt = seg.text.strip()
        if not txt:
            continue
        low = txt.lower()
        words = low.split()
        total_words += len(words)
        t_hits = sum(1 for kw in REPORTAGE_TENSION_KEYWORDS if kw in low)
        punct = txt.count("?") * 1.5 + txt.count("!") * 1.2
        f_hits = sum(1 for tok in focus_tokens if len(tok) >= 3 and tok in low)
        # Focus topic dominates when user explicitly asks for a specific chapter!
        seg_sc = min(16.0, len(words) * 0.45) + t_hits * 4.5 + min(6.0, punct) + f_hits * 36.0
        seg_scores.append(seg_sc)

    if not seg_scores or total_words < 15:
        return 0.0
    mean_sc = sum(seg_scores) / float(len(seg_scores))
    # Mild reward for strong opening hook in the first 15% of the arc
    head_n = max(1, len(seg_scores) // 6)
    head_bonus = (sum(seg_scores[:head_n]) / float(head_n)) * 0.25
    return mean_sc + head_bonus


def _heuristic_find_best_arc(
    segments: List[TranscriptSegment],
    video_duration: float,
    arc_duration: float,
    focus_topic: str = "",
) -> Tuple[float, float]:
    """
    Scans 100% of the documentary with a sliding window of length `arc_duration`
    to find the single highest-tension continuous story sequence.
    """
    usable = [s for s in segments if s.text.strip()]
    total_dur = max(video_duration, usable[-1].end if usable else 0.0, arc_duration)
    if total_dur <= arc_duration + 6.0:
        return 0.0, total_dur

    # Avoid intro (first 3%) and end credits (last 4%) on long documentaries
    min_start = min(total_dur * 0.03, 90.0) if total_dur > 240.0 else 0.0
    max_start = max(min_start, total_dur - arc_duration - (total_dur * 0.03 if total_dur > 240.0 else 0.0))

    if not usable:
        # No transcript available: pick prime narrative zone (~15% into doc)
        s0 = min(max_start, max(min_start, total_dur * 0.15))
        return round(s0, 2), round(min(total_dur, s0 + arc_duration), 2)

    focus_tokens = [
        t for t in re.findall(r"[a-zA-ZÀ-ÿ0-9]{3,}", (focus_topic or "").lower())
        if t not in ("les", "des", "une", "pour", "dans", "avec", "sur", "que", "qui", "est")
    ]

    step = max(8.0, min(20.0, arc_duration / 15.0))
    best_score = -1.0
    best_start = min_start

    t = min_start
    while t <= max_start + 0.1:
        t_end = min(total_dur, t + arc_duration)
        win_segs = [s for s in usable if s.end > t and s.start < t_end]
        sc = _score_window_segments(win_segs, focus_tokens)
        # Mild bonus for story development zone (8%–82% of documentary)
        pos_ratio = t / max(1.0, total_dur)
        if not focus_tokens and 0.08 <= pos_ratio <= 0.82:
            sc += 1.5
        if sc > best_score:
            best_score = sc
            best_start = t
        t += step

    # Snap start cleanly to the nearest transcript segment start
    snap_start = _snap_time_to_boundary(usable, best_start, max_delta=8.0, prefer="start")
    snap_start = max(0.0, min(max(0.0, total_dur - 15.0), snap_start))
    snap_end = min(total_dur, snap_start + arc_duration)
    return round(snap_start, 2), round(snap_end, 2)


def _snap_time_to_boundary(
    segments: List[TranscriptSegment],
    target_t: float,
    max_delta: float = 10.0,
    prefer: str = "end",
    min_t: Optional[float] = None,
    max_t: Optional[float] = None,
) -> float:
    """
    Snaps a proposed cut timestamp to the cleanest natural sentence or pause boundary
    in `segments` so we NEVER cut mid-word or mid-sentence.
    """
    if not segments:
        return round(target_t, 2)

    best_t = target_t
    best_score = -1e9

    for idx, seg in enumerate(segments):
        cand = seg.start if prefer == "start" else seg.end
        if min_t is not None and cand < min_t:
            continue
        if max_t is not None and cand > max_t:
            continue
        delta = abs(cand - target_t)
        if delta > max_delta:
            continue

        # Base proximity score
        score = 10.0 - (delta / max(1.0, max_delta)) * 8.0
        txt = seg.text.strip()

        if prefer == "end":
            # Reward complete sentence punctuation
            if txt.endswith(("?", "!")):
                score += 6.0
            elif txt.endswith((".", "…")):
                score += 4.5
            elif txt.endswith((",", ";", ":")):
                score += 1.5
            # Reward cliffhanger phrasing right before cut!
            low = txt.lower()
            if any(cw in low for cw in CLIFFHANGER_END_WORDS):
                score += 3.5
            # Reward real vocal pause after this segment
            if idx + 1 < len(segments):
                gap = segments[idx + 1].start - seg.end
                if gap >= 0.35:
                    score += min(4.0, gap * 3.0)
        else:
            # Prefer starting right after a sentence end or pause
            if idx == 0:
                score += 2.0
            else:
                prev_txt = segments[idx - 1].text.strip()
                gap = seg.start - segments[idx - 1].end
                if prev_txt.endswith((".", "?", "!", "…")):
                    score += 5.0
                if gap >= 0.35:
                    score += min(3.5, gap * 2.5)

        if score > best_score:
            best_score = score
            best_t = cand

    return round(best_t, 2)


def _select_arc_with_ai(
    segments: List[TranscriptSegment],
    video_duration: float,
    arc_duration: float,
    part_count: int,
    part_duration: int,
    source_title: str,
    focus_topic: str = "",
) -> Optional[Tuple[float, float, str, str]]:
    """
    Pass 1: Sends a full-documentary chapter overview to Gemini/OpenAI to pick the
    single most captivating continuous story arc across the ENTIRE documentary.
    """
    overview = _build_full_doc_overview(segments, video_duration)
    if not overview:
        return None

    focus_clause = (
        f'\nPRIORITÉ ABSOLUE : l\'utilisateur veut couper le passage qui parle de : "{focus_topic}".'
        if focus_topic.strip()
        else "\nChoisis le passage continu le PLUS CAPTIVANT, haletant et viral de tout le reportage (tension, révélation, immersion, retournement de situation — évite l'intro générique et le générique de fin)."
    )

    prompt = f"""Tu es un réalisateur TikTok expert en séries de reportages (Partie 1, 2, 3, 4, 5).
Voici le résumé chronologique complet du reportage YouTube "{source_title}" (durée totale : {video_duration:.0f}s = {format_mmss(video_duration)}).

OBJECTIF :
Identifie LA MEILLEURE séquence narrative CONTINUE d'environ {arc_duration:.0f} secondes (entre {arc_duration * 0.85:.0f}s et {arc_duration * 1.15:.0f}s) pour la découper ensuite en {part_count} épisodes qui se suivent (~{part_duration}s chacun).{focus_clause}

Retourne UNIQUEMENT un objet JSON valide avec ces clés exactes :
{{
  "arc_start": 420.0,
  "arc_end": {420.0 + arc_duration:.1f},
  "series_title": "TITRE COURT CHOC EN MAJUSCULES (3-6 MOTS)",
  "arc_summary": "Résumé en 1 phrase de pourquoi ce chapitre va rendre les spectateurs accros du début à la fin"
}}

CONTENU DU REPORTAGE :
{overview}
"""
    data = _call_llm_json_object(prompt)
    if not data:
        return None
    try:
        a_start = float(data.get("arc_start", 0.0))
        a_end = float(data.get("arc_end", a_start + arc_duration))
    except (TypeError, ValueError):
        return None

    total_dur = max(video_duration, segments[-1].end if segments else arc_duration)
    a_start = max(0.0, min(max(0.0, total_dur - 20.0), a_start))
    if a_end <= a_start + max(25.0, part_count * 12.0):
        a_end = min(total_dur, a_start + arc_duration)
    # Clamp arc length within sensible bounds around requested target
    if a_end - a_start > arc_duration * 1.45:
        a_end = min(total_dur, a_start + arc_duration * 1.25)
    elif a_end - a_start < arc_duration * 0.65:
        a_end = min(total_dur, a_start + arc_duration)

    s_title = str(data.get("series_title") or "").strip()
    summary = str(data.get("arc_summary") or "").strip()
    return round(a_start, 2), round(a_end, 2), s_title, summary


def _build_arc_verbatim_prompt(
    segments: List[TranscriptSegment],
    arc_start: float,
    arc_end: float,
    max_chars: int = 24000,
) -> str:
    lines: List[str] = []
    total = 0
    for seg in segments:
        if not seg.text.strip():
            continue
        if seg.end < arc_start - 10.0 or seg.start > arc_end + 25.0:
            continue
        line = f"[{seg.start:.1f}s - {seg.end:.1f}s] {seg.text.strip()}"
        if total + len(line) > max_chars:
            break
        lines.append(line)
        total += len(line) + 1
    return "\n".join(lines)


def _refine_parts_with_ai(
    segments: List[TranscriptSegment],
    arc_start: float,
    arc_end: float,
    part_count: int,
    part_duration: int,
    source_title: str,
    series_title_hint: str,
) -> Optional[Dict[str, Any]]:
    """
    Pass 2: Sends the full verbatim transcript of the winning arc to Gemini/OpenAI so
    every cut between Partie k and Partie k+1 lands on a crisp sentence-end cliffhanger!
    """
    verbatim = _build_arc_verbatim_prompt(segments, arc_start, arc_end)
    if not verbatim:
        return None

    min_part = max(18, int(part_duration * 0.68))
    max_part = min(135, int(part_duration * 1.32))

    prompt = f"""Tu es un monteur TikTok pro spécialisé dans les séries de reportages virales (Partie 1, Partie 2, ..., Partie {part_count}).
Découpe cet extrait continu du reportage "{source_title}" (entre {arc_start:.1f}s et {arc_end:.1f}s) en EXACTEMENT {part_count} PARTIES CHRONOLOGIQUES QUI SE SUIVENT.

RÈGLES STRICTES :
1. CONTINUITÉ PARFAITE : la Partie 2 DOIT commencer exactement où la Partie 1 s'arrête (`part[k+1].start_time == part[k].end_time`), idem jusqu'à la Partie {part_count}. Ne saute AUCUNE phrase importante et ne fais AUCUN chevauchement !
2. DURÉE PAR PARTIE : vise ~{part_duration}s par partie (toujours entre {min_part}s et {max_part}s).
3. COUPURES CLIFFHANGER : ne coupe JAMAIS au milieu d'un mot ou d'une phrase. Pour les Parties 1 à {part_count - 1}, termine sur un moment de suspense, une révélation en cours ou une question forte qui oblige le spectateur à cliquer sur la Partie suivante !
4. LANGUE & ORTHOGRAPHE IMPECCABLES : Français naturel, vivant, sans faute d'orthographe, style comptes reportage TikTok à 2M+ vues (@actus.magazine / @reportagefr8).
5. TITRE DE SÉRIE VIRAL (TRÈS IMPORTANT) : écris un titre narratif naturel en **phrase normale (PAS tout en majuscules !)** de 45 à 88 caractères qui résume l'enjeu humain, le conflit ou un chiffre concret (ex: "Il s'est fait voler 1600€ sur son compte CPF et décide d'aller confronter les escros", "Au cœur d'une prison pour femmes en France", "{series_title_hint or 'Une enquête choc en caméra cachée'}").

Retourne UNIQUEMENT un objet JSON valide :
{{
  "series_title": "Phrase narrative virale naturelle (45-88 caractères, majuscule seulement au début)",
  "arc_summary": "Résumé en 1 phrase du fil conducteur de cette série",
  "parts": [
    {{
      "part_number": 1,
      "start_time": {arc_start:.1f},
      "end_time": {arc_start + part_duration:.1f},
      "episode_hook": "Accroche courte naturelle de cet épisode",
      "viral_score": 95,
      "score_breakdown": {{"hook": 96, "retention": 95, "emotion": 93, "pacing": 92}},
      "caption_text": "Partie 1/{part_count} — Phrase courte qui accroche. Partie 2 déjà postée sur le profil 👇",
      "hashtags": ["#reportage", "#enquete", "#partie1", "#pourtoi", "#fyp", "#storytime"],
      "cliffhanger_reason": "Pourquoi la fin de cette partie donne envie de voir la Partie 2"
    }}
  ]
}}

TRANSCRIPTION VERBATIM DU PASSAGE :
{verbatim}
"""
    return _call_llm_json_object(prompt)


def _normalize_and_validate_parts(
    raw_parts: List[Dict[str, Any]],
    segments: List[TranscriptSegment],
    arc_start: float,
    arc_end: float,
    video_duration: float,
    part_count: int,
    part_duration: int,
    series_title: str,
    source_title: str,
    show_part_badge: bool,
    show_next_part_cta: bool,
) -> List[Dict[str, Any]]:
    """
    Guarantees strictly contiguous, zero-gap, zero-overlap, sentence-snapped episodes
    (Partie 1/N .. Partie N/N) with rich TikTok series metadata.
    """
    usable = [s for s in segments if s.text.strip()]
    total_dur = max(video_duration, usable[-1].end if usable else 0.0, arc_end, 15.0)
    eff_arc_start = max(0.0, min(max(0.0, total_dur - 12.0), arc_start))
    eff_arc_end = max(eff_arc_start + 12.0, min(total_dur, arc_end))
    eff_span = eff_arc_end - eff_arc_start
    nominal_part = max(8.0, eff_span / float(max(1, part_count)))

    # Build strictly monotonic boundary array [b0, b1, ..., bN]
    boundaries: List[float] = [round(eff_arc_start, 2)]

    ai_ok = len(raw_parts) >= part_count
    if ai_ok:
        # Take AI's start for part 1 if valid & close to arc_start
        try:
            first_s = float(raw_parts[0].get("start_time", eff_arc_start))
            if 0.0 <= first_s < total_dur - 12.0 and abs(first_s - eff_arc_start) <= max(45.0, part_duration):
                boundaries[0] = _snap_time_to_boundary(
                    usable, first_s, max_delta=4.0, prefer="start", min_t=0.0, max_t=total_dur - 10.0
                )
        except (TypeError, ValueError):
            pass

    min_step = max(8.0, min(float(part_duration) * 0.55, nominal_part * 0.65))
    max_step = max(min_step + 10.0, min(145.0, max(float(part_duration) * 1.4, nominal_part * 1.45)))

    for k in range(1, part_count + 1):
        prev_b = boundaries[-1]
        remaining_parts = part_count - k
        max_allowed = total_dur - remaining_parts * max(6.0, min_step * 0.65)
        ideal_b = min(max_allowed, prev_b + nominal_part)

        proposed = ideal_b
        if ai_ok and k - 1 < len(raw_parts):
            try:
                ai_end = float(raw_parts[k - 1].get("end_time", ideal_b))
                if prev_b + min_step <= ai_end <= min(max_allowed, prev_b + max_step):
                    proposed = ai_end
            except (TypeError, ValueError):
                pass

        if k == part_count and not ai_ok:
            proposed = min(total_dur, eff_arc_end)

        # Snap cleanly to sentence/pause boundary without violating min/max duration!
        snapped = _snap_time_to_boundary(
            usable,
            proposed,
            max_delta=min(9.0, max(2.5, nominal_part * 0.16)),
            prefer="end",
            min_t=prev_b + min_step,
            max_t=min(max_allowed, prev_b + max_step),
        )
        snapped = max(prev_b + 5.0, min(total_dur, snapped))
        if snapped <= prev_b + 3.5:
            snapped = min(total_dur, prev_b + max(5.0, nominal_part))
        boundaries.append(round(snapped, 2))

    # Build final standardized episode dicts
    series_tag = re.sub(r"[^a-z0-9]", "", series_title.lower())[:18]
    episodes: List[Dict[str, Any]] = []

    for idx in range(part_count):
        p_num = idx + 1
        s_t = boundaries[idx]
        e_t = boundaries[idx + 1]
        if e_t <= s_t + 3.0:
            continue

        raw = raw_parts[idx] if idx < len(raw_parts) else {}
        part_text = " ".join(
            s.text.strip() for s in usable if s.end > s_t + 0.1 and s.start < e_t - 0.1
        ).strip()

        ep_hook = str(raw.get("episode_hook") or "").strip().upper()
        if not ep_hook:
            ep_hook = (
                "LE DÉBUT DE L'ENQUÊTE"
                if p_num == 1
                else ("LE DÉNOUEMENT FINAL" if p_num == part_count else f"LA SUITE CHOC #{p_num}")
            )
        ep_hook = ep_hook[:48]

        badge_text = f"Partie {p_num}" if show_part_badge else ""
        if show_next_part_cta:
            outro_cta = (
                f"Partie {p_num + 1} déjà postée"
                if p_num < part_count
                else "Fin de la série • Abonne-toi"
            )
        else:
            outro_cta = ""

        # Top video card carries the clean natural French story hook + inline (Partie N)
        banner_hook = (
            f"{series_title} (Partie {p_num})"
            if (series_title and show_part_badge)
            else (series_title or ep_hook)
        )

        default_caption = (
            f"Partie {p_num}/{part_count} — {series_title} "
            + (
                f"Partie {p_num + 1} déjà sur le profil 👇 Abonne-toi pour ne rien rater !"
                if p_num < part_count
                else "Fin de la série ! Dis-moi ce que tu en as pensé en commentaire 👇"
            )
        )
        caption_text = str(raw.get("caption_text") or "").strip() or default_caption
        if f"partie {p_num}" not in caption_text.lower():
            caption_text = f"Partie {p_num}/{part_count} — {caption_text}"

        raw_tags = raw.get("hashtags") if isinstance(raw.get("hashtags"), list) else []
        hashtags: List[str] = []
        base_tags = [
            f"#partie{p_num}",
            "#reportage",
            "#enquete",
            "#pourtoi",
            "#fyp",
        ]
        if series_tag and len(series_tag) >= 4:
            base_tags.append(f"#{series_tag}")
        for tag in [*raw_tags, *base_tags]:
            t_clean = str(tag).strip()
            if not t_clean:
                continue
            if not t_clean.startswith("#"):
                t_clean = f"#{t_clean}"
            if t_clean.lower() not in {h.lower() for h in hashtags}:
                hashtags.append(t_clean)
            if len(hashtags) >= 7:
                break

        sb_raw = raw.get("score_breakdown") if isinstance(raw.get("score_breakdown"), dict) else {}
        base_score = 96 if p_num == 1 else (94 if p_num == part_count else max(89, 95 - idx))
        viral_score = int(raw.get("viral_score") or base_score)
        viral_score = max(78, min(99, viral_score))

        reason = str(raw.get("cliffhanger_reason") or "").strip() or (
            f"Épisode {p_num}/{part_count} continu ({format_mmss(s_t)} → {format_mmss(e_t)}) "
            + (
                f"coupé sur une fin de phrase en suspense pour renvoyer vers la Partie {p_num + 1}."
                if p_num < part_count
                else "concluant l'arc narratif complet du reportage."
            )
        )

        episodes.append(
            {
                "part_number": p_num,
                "total_parts": part_count,
                "start_time": s_t,
                "end_time": e_t,
                "part_badge": badge_text,
                "outro_cta": outro_cta,
                "series_title": series_title,
                "episode_hook": ep_hook,
                "title": f"Partie {p_num}/{part_count} — {series_title.capitalize()}",
                "hook_text": banner_hook,
                "viral_score": viral_score,
                "score_breakdown": {
                    "hook": int(sb_raw.get("hook", min(99, viral_score + 1))),
                    "retention": int(sb_raw.get("retention", viral_score)),
                    "emotion": int(sb_raw.get("emotion", max(82, viral_score - 2))),
                    "pacing": int(sb_raw.get("pacing", max(84, viral_score - 1))),
                },
                "caption_text": caption_text,
                "hashtags": hashtags,
                "reason": reason,
                "transcript_excerpt": part_text[:150] if part_text else f"{source_title[:80]} ({format_mmss(s_t)})",
            }
        )

    return episodes


def plan_reportage_series(
    segments: List[TranscriptSegment],
    video_duration: float,
    part_count: int,
    part_duration: int,
    source_title: str,
    arc_mode: ReportageArcMode = "auto_ai",
    focus_topic: str = "",
    start_time_sec: float = 0.0,
    custom_series_title: str = "",
    show_part_badge: bool = True,
    show_next_part_cta: bool = True,
) -> Dict[str, Any]:
    """
    Full 2-pass Reportage Series planner:
    1. Locates the single best continuous narrative arc (Auto IA across 100% of documentary,
       topic-guided search, or exact user start timecode).
    2. Slices that arc into `part_count` strictly consecutive, sentence-aligned, cliffhanger
       episodes (Partie 1/N .. Partie N/N).
    """
    n_parts = max(2, min(10, int(part_count)))
    p_dur = max(20, min(120, int(part_duration)))
    usable = [s for s in segments if s.text.strip()]
    total_dur = max(float(video_duration or 0.0), usable[-1].end if usable else 0.0, 20.0)

    # Adapt arc length cleanly if source video is shorter than requested total
    requested_arc = float(n_parts * p_dur)
    eff_arc_dur = min(requested_arc, max(20.0, total_dur - 1.0))

    ai_series_title = ""
    arc_summary = ""

    if arc_mode == "manual_start":
        max_start = max(0.0, total_dur - min(eff_arc_dur, max(20.0, n_parts * 12.0)))
        a_start = max(0.0, min(max_start, float(start_time_sec)))
        a_start = _snap_time_to_boundary(usable, a_start, max_delta=5.0, prefer="start", min_t=0.0, max_t=max_start)
        a_end = min(total_dur, a_start + eff_arc_dur)
    else:
        topic_hint = focus_topic.strip() if arc_mode == "topic_focus" else ""
        ai_arc = _select_arc_with_ai(
            segments=usable,
            video_duration=total_dur,
            arc_duration=eff_arc_dur,
            part_count=n_parts,
            part_duration=p_dur,
            source_title=source_title,
            focus_topic=topic_hint,
        )
        if ai_arc is not None:
            a_start, a_end, ai_series_title, arc_summary = ai_arc
        else:
            a_start, a_end = _heuristic_find_best_arc(
                segments=usable,
                video_duration=total_dur,
                arc_duration=eff_arc_dur,
                focus_topic=topic_hint,
            )

    series_title = _clean_series_title(
        custom_series_title.strip() or ai_series_title,
        fallback=source_title,
    )

    # Pass 2: Precision cliffhanger slicing on the full verbatim arc transcript
    raw_parts: List[Dict[str, Any]] = []
    ai_slice = _refine_parts_with_ai(
        segments=usable,
        arc_start=a_start,
        arc_end=a_end,
        part_count=n_parts,
        part_duration=p_dur,
        source_title=source_title,
        series_title_hint=series_title,
    )
    if ai_slice:
        if not custom_series_title.strip() and str(ai_slice.get("series_title") or "").strip():
            series_title = _clean_series_title(str(ai_slice["series_title"]), fallback=series_title)
        if str(ai_slice.get("arc_summary") or "").strip():
            arc_summary = str(ai_slice["arc_summary"]).strip()
        if isinstance(ai_slice.get("parts"), list):
            raw_parts = [p for p in ai_slice["parts"] if isinstance(p, dict)]

    episodes = _normalize_and_validate_parts(
        raw_parts=raw_parts,
        segments=usable,
        arc_start=a_start,
        arc_end=a_end,
        video_duration=total_dur,
        part_count=n_parts,
        part_duration=p_dur,
        series_title=series_title,
        source_title=source_title,
        show_part_badge=show_part_badge,
        show_next_part_cta=show_next_part_cta,
    )

    if not arc_summary:
        arc_summary = (
            f"Série continue de {len(episodes)} parties ({format_mmss(episodes[0]['start_time'])} → "
            f"{format_mmss(episodes[-1]['end_time'])}) extraite de « {source_title[:55]} »."
            if episodes
            else f"Série reportage extraite de « {source_title[:55]} »."
        )

    return {
        "series_title": series_title,
        "arc_summary": arc_summary,
        "arc_start": episodes[0]["start_time"] if episodes else a_start,
        "arc_end": episodes[-1]["end_time"] if episodes else a_end,
        "parts": episodes,
    }
