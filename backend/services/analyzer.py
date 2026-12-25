import json
import os
import re
from typing import Any, Dict, List

import httpx

from models import TranscriptSegment


HOOK_KEYWORDS = [
    "secret",
    "jamais",
    "vérité",
    "erreur",
    "pourquoi",
    "comment",
    "incroyable",
    "personne",
    "attention",
    "regarde",
    "argent",
    "million",
    "fou",
    "choc",
    "pire",
    "meilleur",
    "astuce",
    "résultat",
    "never",
    "secret",
    "mistake",
    "truth",
    "crazy",
    "insane",
]


def get_active_ai_provider() -> str:
    if os.getenv("GEMINI_API_KEY"):
        return "Gemini 2.5 Flash"
    if os.getenv("OPENAI_API_KEY"):
        return "OpenAI GPT-4o-mini"
    return "Heuristique locale"


def _build_transcript_prompt_text(segments: List[TranscriptSegment], max_chars: int = 24000) -> str:
    lines: List[str] = []
    total = 0
    for seg in segments:
        if not seg.text:
            continue
        line = f"[{seg.start:.1f}s - {seg.end:.1f}s] {seg.text}"
        if total + len(line) > max_chars:
            break
        lines.append(line)
        total += len(line) + 1
    return "\n".join(lines)


def _extract_json_array(raw_text: str) -> List[Dict[str, Any]]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\[.*\]", cleaned, re.DOTALL)
    if not match:
        raise ValueError("Réponse JSON introuvable")
    return json.loads(match.group(0))


def _call_gemini(prompt: str, api_key: str) -> List[Dict[str, Any]]:
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }
    with httpx.Client(timeout=45.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return _extract_json_array(text)


def _call_openai(prompt: str, api_key: str) -> List[Dict[str, Any]]:
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    url = "https://api.openai.com/v1/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.4,
        "messages": [
            {
                "role": "system",
                "content": "Tu es un monteur TikTok/Reels expert en rétention virale. Réponds uniquement en JSON valide (un tableau d'objets).",
            },
            {"role": "user", "content": prompt},
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=45.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"]
        return _extract_json_array(text)


def _heuristic_detect_clips(
    segments: List[TranscriptSegment],
    video_duration: float,
    min_duration: int,
    max_duration: int,
    clip_count: int,
    source_title: str,
) -> List[Dict[str, Any]]:
    target_len = float(round((min_duration + max_duration) / 2))
    total_dur = max(video_duration, target_len + 2.0)

    has_text = any(bool(s.text.strip()) for s in segments)
    candidates: List[Dict[str, Any]] = []

    if has_text:
        for i, seg in enumerate(segments):
            start = seg.start
            if start + min_duration > total_dur:
                continue
            window_texts: List[str] = []
            end = start
            for j in range(i, len(segments)):
                window_texts.append(segments[j].text)
                end = segments[j].end
                if end - start >= target_len:
                    break
            dur = end - start
            if dur < min_duration:
                end = min(total_dur, start + min_duration)
                dur = end - start
            if dur > max_duration:
                end = start + max_duration
                dur = max_duration

            joined = " ".join(window_texts)
            lower = joined.lower()
            words = joined.split()
            wpm = (len(words) / max(dur, 1.0)) * 60.0

            keyword_hits = sum(1 for kw in HOOK_KEYWORDS if kw in lower)
            punct_hits = joined.count("?") * 2 + joined.count("!") * 2
            pacing_score = min(98, max(72, int(68 + (wpm / 190.0) * 28)))
            hook_score = min(98, 76 + keyword_hits * 5 + min(12, punct_hits * 3))
            emotion_score = min(97, 75 + punct_hits * 4 + keyword_hits * 3)
            retention_score = min(97, int((hook_score + pacing_score) / 2))
            viral_score = int((hook_score * 0.35) + (retention_score * 0.3) + (emotion_score * 0.2) + (pacing_score * 0.15))

            candidates.append(
                {
                    "start_time": round(start, 2),
                    "end_time": round(end, 2),
                    "viral_score": viral_score,
                    "score_breakdown": {
                        "hook": hook_score,
                        "retention": retention_score,
                        "emotion": emotion_score,
                        "pacing": pacing_score,
                    },
                    "title": (joined[:62].strip() + "...") if len(joined) > 62 else (joined or source_title),
                    "hook_text": "ATTENDS LA SUITE 🔥" if keyword_hits >= 2 else "MOMENT CLÉ ⚡",
                    "caption_text": f"Passage fort extrait de {source_title} 🔥 Dis-moi ce que tu en penses !",
                    "hashtags": ["#pourtoi", "#fyp", "#viral", "#clip", "#tiktokfrance"],
                    "reason": f"Rythme dense ({int(wpm)} mots/min) avec {keyword_hits} marqueur(s) d'accroche fort(s).",
                    "transcript_excerpt": joined[:140].strip(),
                }
            )

        candidates.sort(key=lambda c: c["viral_score"], reverse=True)

    # Deduplicate overlapping segments
    picked: List[Dict[str, Any]] = []
    for cand in candidates:
        overlaps = any(
            not (cand["end_time"] <= p["start_time"] + 3 or cand["start_time"] >= p["end_time"] - 3)
            for p in picked
        )
        if not overlaps:
            picked.append(cand)
        if len(picked) >= clip_count:
            break

    # If still not enough clips (e.g., short video or no transcript), slice smartly across video
    if len(picked) < clip_count:
        usable = max(1.0, total_dur - target_len)
        missing = clip_count - len(picked)
        for idx in range(missing):
            ratio = (idx + 1) / (missing + 1)
            start = round(max(0.0, min(usable, usable * ratio)), 2)
            end = round(min(total_dur, max(start + 6.0, start + target_len)), 2)
            if end - start < 4.0 and total_dur > 4.0:
                start = round(max(0.0, total_dur - target_len), 2)
                end = round(total_dur, 2)
            picked.append(
                {
                    "start_time": start,
                    "end_time": end,
                    "viral_score": max(80, 91 - idx * 3),
                    "score_breakdown": {"hook": 87, "retention": 86, "emotion": 84, "pacing": 88},
                    "title": f"Extrait fort #{len(picked) + 1} — {source_title[:42]}",
                    "hook_text": "REGARDE CE PASSAGE 👀",
                    "caption_text": f"Le meilleur moment de {source_title} 🔥",
                    "hashtags": ["#pourtoi", "#fyp", "#reels", "#shorts", "#viral"],
                    "reason": "Séquence calibrée à la durée idéale pour la rétention Pour Toi.",
                    "transcript_excerpt": "",
                }
            )

    return picked[:clip_count]


def detect_viral_scenes(
    segments: List[TranscriptSegment],
    video_duration: float,
    min_duration: int,
    max_duration: int,
    clip_count: int,
    source_title: str,
    target_platform: str = "tiktok",
) -> List[Dict[str, Any]]:
    transcript_text = _build_transcript_prompt_text(segments)
    gemini_key = os.getenv("GEMINI_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    if transcript_text and (gemini_key or openai_key):
        prompt = f"""
Tu es le monteur viral derrière les plus gros comptes TikTok FR mindset, interviews & podcasts (500K–5M vues par clip).
Analyse cette transcription de la vidéo YouTube "{source_title}" (durée totale {video_duration:.1f}s) et sélectionne les {clip_count} MEILLEURES scènes virales pour {target_platform.upper()} (Pour Toi / FYP).

PLAYBOOK VIRAL APPRIS DES MEILLEURS CLIPS TENDANCE :
1. **Zéro échauffement mou** : coupe DIRECTEMENT sur la phrase choc / vérité brutale / question qui stoppe le scroll (JAMAIS sur « euh alors bonjour », « donc voilà », « pour répondre à ta question »).
2. **Arc complet dans chaque clip** : chaque extrait doit contenir (a) une punchline d'accroche forte dans les 2 premières secondes, (b) un développement concret ou une histoire vraie, (c) une phrase de conclusion percutante (« mic-drop »).
3. **Sujets les plus viraux en priorité** : vérités brutes sur l'argent, la discipline, la solitude, la psychologie, les relations, les erreurs fatales, anecdotes choquantes, prises de position clivantes ou confessions émouvantes.
4. **Durée stricte** : chaque clip DOIT durer entre {min_duration} et {max_duration} secondes (`end_time - start_time`), sans chevauchement, sans jamais couper un mot.
5. **Hook natif TikTok naturel** : écris `hook_text` en **français naturel (majuscule seulement au début, PAS TOUT EN MAJUSCULES !)** comme un vrai titre de carte TikTok virale (5 à 10 mots max, ex: "La vraie raison pour laquelle tu restes bloqué", "Ce conseil sur l'argent change tout").
6. **Look visuel recommandé (`visual_look`)** : choisis pour chaque clip le meilleur rendu cinéma parmi :
   - `"dark_mindset"` : interview mindset, discipline, succès, sport, business sérieux (étalonnage sombre contrasté viral)
   - `"noir_bw"` : confession profonde, vérité dure, moment philosophique intense (noir & blanc luxe contrasté)
   - `"podcast_card"` : podcast conversationnel, débat, anecdote moderne (naturel net + carte titre blanche TikTok)
   - `"natural"` : humour, vlog, divertissement, gaming

Retourne UNIQUEMENT un tableau JSON de {clip_count} objets ayant exactement ces clés :
[
  {{
    "start_time": 120.5,
    "end_time": 154.0,
    "title": "Titre viral naturel et précis",
    "hook_text": "La vraie raison pour laquelle 99 % abandonnent",
    "visual_look": "dark_mindset",
    "viral_score": 95,
    "score_breakdown": {{"hook": 97, "retention": 94, "emotion": 93, "pacing": 95}},
    "caption_text": "Tu es d'accord avec lui ou il exagère ? Dis-le en commentaire 👇",
    "hashtags": ["#mindset", "#pourtoi", "#fyp", "#motivation", "#interview", "#viral"],
    "reason": "Démarre sur une vérité choc sans temps mort et conclut sur une punchline mémorable.",
    "transcript_excerpt": "Les 1-2 phrases les plus fortes du passage"
  }}
]

TRANSCRIPTION :
{transcript_text}
"""
        try:
            raw_clips = (
                _call_gemini(prompt, gemini_key)
                if gemini_key
                else _call_openai(prompt, openai_key or "")
            )
            valid_looks = {"dark_mindset", "noir_bw", "podcast_card", "natural"}
            validated: List[Dict[str, Any]] = []
            for item in raw_clips:
                s = max(0.0, float(item.get("start_time", 0)))
                e = min(video_duration or (s + max_duration), float(item.get("end_time", s + min_duration)))
                if e - s < max(6.0, min_duration * 0.7):
                    e = min(video_duration or (s + min_duration), s + min_duration)
                if e - s > max_duration + 3:
                    e = s + max_duration
                if e <= s + 4:
                    continue
                sb = item.get("score_breakdown") or {}
                v_look = str(item.get("visual_look") or "dark_mindset").strip().lower()
                if v_look not in valid_looks:
                    v_look = "dark_mindset"
                validated.append(
                    {
                        "start_time": round(s, 2),
                        "end_time": round(e, 2),
                        "title": str(item.get("title") or source_title)[:90],
                        "hook_text": str(item.get("hook_text") or "Ce passage change tout")[:68],
                        "visual_look": v_look,
                        "viral_score": max(60, min(99, int(item.get("viral_score", 88)))),
                        "score_breakdown": {
                            "hook": max(60, min(99, int(sb.get("hook", 90)))),
                            "retention": max(60, min(99, int(sb.get("retention", 88)))),
                            "emotion": max(60, min(99, int(sb.get("emotion", 87)))),
                            "pacing": max(60, min(99, int(sb.get("pacing", 89)))),
                        },
                        "caption_text": str(item.get("caption_text") or "Tu en penses quoi ? 👇"),
                        "hashtags": list(item.get("hashtags") or ["#pourtoi", "#fyp", "#viral"])[:6],
                        "reason": str(item.get("reason") or "Passage à fort potentiel de rétention."),
                        "transcript_excerpt": str(item.get("transcript_excerpt") or "")[:160],
                    }
                )
            if validated:
                validated.sort(key=lambda c: c["viral_score"], reverse=True)
                return validated[:clip_count]
        except Exception:
            # Seamlessly fall back to local heuristic analyzer
            pass

    return _heuristic_detect_clips(
        segments=segments,
        video_duration=video_duration,
        min_duration=min_duration,
        max_duration=max_duration,
        clip_count=clip_count,
        source_title=source_title,
    )
