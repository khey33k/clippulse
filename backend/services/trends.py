import json
import subprocess
from typing import List

from models import ViralSuggestionModel


NICHE_QUERIES = {
    "all": "podcast interview france histoire incroyable",
    "podcasts": "podcast interview france legend 2025 2026",
    "business": "business argent entrepreneur interview france",
    "tech": "intelligence artificielle ia outils revolution france",
    "sport": "documentaire sport motivation mental athlete france",
    "humour": "best of debat drole interview france",
    "storytelling": "histoire vraie mystere incroyable documentaire france",
    "gaming": "gaming best of moments forts france",
}


def _format_duration(seconds: float) -> str:
    sec = int(seconds or 0)
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _format_views(views: int) -> str:
    if views >= 1_000_000:
        return f"{views / 1_000_000:.1f}M vues"
    if views >= 1_000:
        return f"{views // 1_000}K vues"
    return f"{views} vues"


def discover_viral_videos(niche: str = "all", query: str = "", limit: int = 8) -> List[ViralSuggestionModel]:
    search_term = query.strip() if query.strip() else NICHE_QUERIES.get(niche, NICHE_QUERIES["all"])
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
        f"ytsearch{limit + 4}:{search_term}",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=20)
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return []
    entries = data.get("entries") or []
    suggestions: List[ViralSuggestionModel] = []

    for entry in entries:
        vid = entry.get("id")
        if not vid:
            continue
        duration = float(entry.get("duration") or 0)
        # Prefer medium/long videos (>= 3 min) which yield multiple great clips
        if duration and duration < 150:
            continue

        views = int(entry.get("view_count") or 0)
        title = entry.get("title") or "Vidéo YouTube"
        channel = entry.get("channel") or entry.get("uploader") or "YouTube"

        # Compute viral clipping score based on views & format
        base_score = 82
        if views >= 1_000_000:
            base_score += 13
        elif views >= 250_000:
            base_score += 9
        elif views >= 50_000:
            base_score += 5
        if 600 <= duration <= 4200:
            base_score += 3
        viral_potential = min(98, base_score)

        rec_duration = "45" if duration >= 1200 else "30"
        if niche in ("sport", "humour"):
            rec_duration = "30"
        elif niche in ("podcasts", "storytelling"):
            rec_duration = "60"

        suggestions.append(
            ViralSuggestionModel(
                id=f"yt-{vid}",
                title=title,
                channel=channel,
                youtube_url=f"https://www.youtube.com/watch?v={vid}",
                thumbnail=f"https://img.youtube.com/vi/{vid}/hqdefault.jpg",
                duration_label=_format_duration(duration) if duration else "Long format",
                views_label=_format_views(views) if views else "Tendance",
                niche=niche if niche != "all" else "podcasts",
                viral_potential=viral_potential,
                recommended_duration=rec_duration,
                why_it_works=(
                    "Format long très riche en séquences autonomes : idéal pour extraire 3 à 5 clips "
                    "avec un hook choc dans les 3 premières secondes et sous-titres karaoké."
                ),
                suggested_hooks=[
                    "« Personne ne s'attendait à cette révélation... »",
                    "« Regarde jusqu'à la fin, le twist est fou 🔥 »",
                ],
            )
        )

        if len(suggestions) >= limit:
            break

    return suggestions
