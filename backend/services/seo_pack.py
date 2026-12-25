"""SEO TikTok pack per clip: 2 title variants, search keywords, 3 pinned-comment ideas.

Uses Gemini when a key is available (cached on disk), otherwise a deterministic offline heuristic.
No import of core.state here so it stays testable and free of side effects.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from models import ClipModel

_LOCK = threading.Lock()

_MODE_KEYWORDS: Dict[str, List[str]] = {
    "reportage_series": ["reportage", "documentaire", "histoire vraie", "partie suivante"],
    "sport_highlights": ["highlights", "résumé match", "combat boxe", "ko", "moment fort sport"],
    "edit_core": ["edit", "edit football", "velocity edit", "core"],
    "satisfying_ball": ["satisfaisant", "asmr", "anneaux", "balle satisfaisante"],
    "story_voiceover": ["histoire", "storytime", "mystère"],
    "music_breakdown": ["décryptage clip", "analyse clip", "secrets cachés"],
    "motion_2d": ["morale", "mindset", "leçon de vie"],
    "meme_pov": ["pov", "humour", "mème tiktok", "trop vrai", "drole"],
    "best_moments": ["interview", "moment fort", "clip viral"],
}

_STOP = {
    "dans", "pour", "avec", "cette", "elle", "mais", "tout", "plus", "sont", "nous", "vous",
    "leur", "comme", "être", "avoir", "fait", "sans", "sous", "alors", "aussi", "partie",
    "quand", "donc", "très", "même", "bien", "cela", "ceux", "chez", "entre", "depuis",
}


def _sig(clip: ClipModel) -> str:
    raw = f"{clip.title}|{clip.hook_text}|{clip.caption_text}|{clip.montage_mode}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


def _clean_topic(title: str) -> str:
    t = re.sub(r"^partie\s+\d+\s*/\s*\d+\s*[—\-:|•]*\s*", "", title or "", flags=re.I).strip()
    return t or (title or "ce moment").strip()


def heuristic_seo_pack(clip: ClipModel) -> Dict[str, Any]:
    topic = _clean_topic(clip.title)[:70]
    hook = (clip.hook_text or topic).strip()
    words = [
        w.lower()
        for w in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ']{5,}", f"{topic} {clip.source_title or ''}")
        if w.lower() not in _STOP
    ]
    seen: List[str] = []
    for w in words:
        if w not in seen:
            seen.append(w)
    tag_words = [h.lstrip("#").lower() for h in (clip.hashtags or []) if h.strip() and h.lstrip("#").lower() not in ("fyp", "pourtoi")]
    keywords: List[str] = []
    for k in [*seen[:4], *tag_words[:3], *_MODE_KEYWORDS.get(clip.montage_mode, [])[:2]]:
        if k and k not in keywords:
            keywords.append(k)
    keywords = keywords[:7]

    titles = [hook[:80], f"Tu savais ça sur {topic[:48]} ?"]
    comments = [
        "Honnêtement, tu aurais réagi comment à sa place ? Dis-le en commentaire 👇",
        "Team « j'y crois » ou team « impossible » ? Écris ton camp 👇",
        "Tag quelqu'un qui doit absolument voir ça 🔥",
    ]
    if clip.montage_mode == "reportage_series":
        comments[0] = "Tu veux la suite tout de suite ? Commente « SUITE » 👇"
    elif clip.montage_mode == "sport_highlights":
        comments[0] = "Note cette action sur 10 ! Qui méritait de gagner selon toi ? 👇🔥"
    elif clip.montage_mode == "satisfying_ball":
        comments[0] = "T'as reconnu le son avant le dernier anneau ? Écris le titre 👇"
    elif clip.montage_mode == "edit_core":
        comments[0] = "Quel moment t'a donné le plus de frissons ? Dis-le en commentaire 👇"
    return {
        "title_variants": titles,
        "search_keywords": keywords,
        "pinned_comments": comments,
        "source": "heuristic",
    }


def _gemini_seo(clip: ClipModel) -> Optional[Dict[str, Any]]:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    prompt = f"""Tu es expert SEO TikTok France. Pour ce clip :
Titre : {clip.title}
Accroche : {clip.hook_text}
Légende : {clip.caption_text}
Extrait : {(clip.transcript_excerpt or '')[:400]}
Type : {clip.montage_mode}

Réponds en JSON strict :
{{"title_variants": ["titre A court et choc (<70 car.)", "titre B en forme de question"],
 "search_keywords": ["5 à 7 expressions que les gens tapent dans la barre de recherche TikTok (minuscules)"],
 "pinned_comments": ["3 commentaires à épingler, chacun termine par 👇 ou 🔥, qui poussent à commenter"]}}"""
    try:
        with httpx.Client(timeout=14.0) as client:
            r = client.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"},
                },
            )
            if r.status_code != 200:
                return None
            raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if not m:
                return None
            data = json.loads(m.group(0))
    except Exception:
        return None

    def _clean_list(v: Any, n: int, maxlen: int) -> List[str]:
        out: List[str] = []
        for item in v if isinstance(v, list) else []:
            s = re.sub(r"\s+", " ", str(item)).strip()[:maxlen]
            if s and s not in out:
                out.append(s)
        return out[:n]

    titles = _clean_list(data.get("title_variants"), 2, 90)
    kws = _clean_list(data.get("search_keywords"), 7, 40)
    comments = _clean_list(data.get("pinned_comments"), 3, 160)
    if len(titles) < 2 or len(kws) < 3 or len(comments) < 2:
        return None
    return {
        "title_variants": titles,
        "search_keywords": [k.lower() for k in kws],
        "pinned_comments": comments,
        "source": "gemini",
    }


def get_seo_pack(clip: ClipModel, cache_dir: Path, *, allow_ai: bool = True) -> Dict[str, Any]:
    """Cached SEO pack; regenerates when the clip text changed or a heuristic entry can be upgraded."""
    cache_file = cache_dir / "seo_cache.json"
    sig = _sig(clip)
    has_key = bool(os.getenv("GEMINI_API_KEY", "").strip()) and allow_ai
    with _LOCK:
        cache: Dict[str, Any] = {}
        if cache_file.exists():
            try:
                cache = json.loads(cache_file.read_text(encoding="utf-8"))
            except Exception:
                cache = {}
        entry = cache.get(clip.id)
        if entry and entry.get("sig") == sig and (entry["pack"].get("source") == "gemini" or not has_key):
            return entry["pack"]

    pack = (_gemini_seo(clip) if has_key else None) or heuristic_seo_pack(clip)

    with _LOCK:
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
        except Exception:
            cache = {}
        cache[clip.id] = {"sig": sig, "pack": pack}
        if len(cache) > 400:
            for old in list(cache.keys())[:-400]:
                cache.pop(old, None)
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = cache_file.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            tmp.replace(cache_file)
        except OSError:
            pass
    return pack
