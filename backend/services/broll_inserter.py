"""Intelligent Auto B-Roll inserter for talking-head clips (0 EUR via Openverse + Ken Burns)."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import List, Tuple

import httpx
from PIL import Image, ImageEnhance

from services.editor import resolve_ffmpeg_bin

# Fast offline French keyword -> cinematic English stock photo query fallback
_FR_VISUAL_HINTS: List[Tuple[Tuple[str, ...], str]] = [
    (("glacier", "montagne", "neige", "alpinis", "sommet", "pente", "froid"), "alpine snowy mountain summit glacier dramatic"),
    (("argent", "million", "euro", "riche", "fortune", "salaire", "business", "banque"), "luxury finance skyscraper night city"),
    (("foot", "football", "ballon", "stade", "but", "match", "ligue", "champion", "mbappe", "ronaldo", "neymar"), "football stadium floodlights night crowd"),
    (("prison", "police", "braquage", "crime", "perquisition", "enquête", "tribunal", "justice"), "police car night city lights dramatic"),
    (("cerveau", "mental", "mindset", "psycholog", "discipline", "travail", "succès", "réussir"), "focused athlete training dark gym dramatic"),
    (("avion", "vol", "pilote", "voyage", "aéroport", "ciel"), "airplane cockpit clouds sunset dramatic"),
    (("voiture", "vitesse", "course", "drift", "route", "autoroute", "ferrari", "porsche"), "sports car night neon street"),
    (("combat", "boxe", "mma", "ring", "guerre", "bataille", "force"), "boxing ring dramatic spotlight athlete"),
    (("famille", "père", "mère", "enfant", "pleur", "émotion", "vie", "mort"), "emotional silhouette sunset horizon dramatic"),
    (("musique", "rap", "studio", "concert", "scène", "album", "micro"), "recording studio microphone neon dark"),
    (("temps", "horloge", "nuit", "matin", "heure", "retard", "futur"), "clock hourglass dark cinematic lighting"),
    (("mer", "océan", "bateau", "tempête", "vague", "plage", "île"), "dramatic ocean storm waves cliff"),
    (("feu", "incendie", "explosion", "danger", "accident", "risque"), "dramatic fire sparks dark background"),
]


def extract_broll_queries(
    title: str,
    transcript_text: str,
    count: int = 2,
) -> List[str]:
    """Extracts 2-3 visual English photo queries matching the spoken topic."""
    n = max(1, min(3, count))
    combined = f"{title} {transcript_text[:600]}".strip()

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key and len(combined) > 12:
        try:
            model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            prompt = (
                f"Extrait exactement {n} requêtes courtes de recherche photo cinématique EN ANGLAIS "
                f"(3 à 5 mots chacune, très visuelles, sans texte dans l'image) pour illustrer en B-roll "
                f"cet extrait vidéo :\nTitre : {title}\nTexte : {transcript_text[:450]}\n"
                f'Réponds uniquement en JSON : {{"queries": ["...", "..."]}}'
            )
            with httpx.Client(timeout=12.0) as client:
                r = client.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.4,
                            "responseMimeType": "application/json",
                        },
                    },
                )
                if r.status_code == 200:
                    raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    m = re.search(r"\{.*\}", raw, re.DOTALL)
                    if m:
                        data = json.loads(m.group(0))
                        qs = [
                            re.sub(r"[^\w\s-]", " ", str(q)).strip()
                            for q in (data.get("queries") or [])
                            if str(q).strip()
                        ]
                        qs = [q for q in qs if len(q) >= 4][:n]
                        if qs:
                            return qs
        except Exception:
            pass

    low = combined.lower()
    picked: List[str] = []
    for stems, query in _FR_VISUAL_HINTS:
        if any(st in low for st in stems):
            picked.append(query)
            if len(picked) >= n:
                break
    fallbacks = [
        "cinematic city night lights aerial",
        "dramatic silhouette spotlight dark studio",
        "epic nature landscape moody clouds",
    ]
    for fb in fallbacks:
        if len(picked) >= n:
            break
        if fb not in picked:
            picked.append(fb)
    return picked[:n]


def _download_openverse_photo(query: str, out_jpg: Path, used_urls: set) -> bool:
    """Downloads a crisp CC photograph from Openverse (0 EUR, no API key)."""
    try:
        with httpx.Client(timeout=8.0, follow_redirects=True) as client:
            r = client.get(
                "https://api.openverse.org/v1/images/",
                params={"q": query[:80], "page_size": 8},
                headers={"User-Agent": "ClipPulse/3.5"},
            )
            if r.status_code != 200:
                return False
            results = r.json().get("results") or []
            for item in results:
                img_url = str(item.get("url") or "").strip()
                if not img_url or img_url in used_urls:
                    continue
                if img_url.lower().endswith((".svg", ".gif")):
                    continue
                w = int(item.get("width") or 0)
                h = int(item.get("height") or 0)
                if w and h and (w < 500 or h < 400):
                    continue
                used_urls.add(img_url)
                try:
                    ir = client.get(img_url, timeout=8.0, headers={"User-Agent": "ClipPulse/3.5"})
                    if ir.status_code == 200 and len(ir.content) > 15000:
                        out_jpg.write_bytes(ir.content)
                        with Image.open(out_jpg) as check_im:
                            rgb = check_im.convert("RGB")
                            if rgb.width >= 400 and rgb.height >= 300:
                                rgb.save(out_jpg, format="JPEG", quality=92)
                                return True
                except Exception:
                    continue
    except Exception:
        return False
    return False


def _render_ken_burns_broll(
    photo_jpg: Path,
    out_mp4: Path,
    out_w: int,
    out_h: int,
    duration_sec: float = 2.2,
    zoom_in: bool = True,
) -> bool:
    """Converts a photo into a smooth 30fps Ken Burns 9:16 cinema B-roll cutaway MP4."""
    try:
        with Image.open(photo_jpg) as raw:
            im = raw.convert("RGB")
            # Oversize slightly (1.16x) for crisp zero-blur Ken Burns zoom
            tw, th = int(out_w * 1.16), int(out_h * 1.16)
            scale = max(tw / im.width, th / im.height)
            nw, nh = int(im.width * scale), int(im.height * scale)
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            x0, y0 = (nw - tw) // 2, (nh - th) // 2
            im = im.crop((x0, y0, x0 + tw, y0 + th))
            # Subtle cinema polish + slight darken so TikTok subtitles pop cleanly
            im = ImageEnhance.Contrast(im).enhance(1.12)
            im = ImageEnhance.Color(im).enhance(1.14)
            im = ImageEnhance.Brightness(im).enhance(0.84)
            prep_jpg = out_mp4.with_suffix(".prep.jpg")
            im.save(prep_jpg, format="JPEG", quality=92)
    except Exception:
        return False

    frames = max(30, int(round(duration_sec * 30)))
    z_expr = (
        f"1.0+0.12*(on/{frames})"
        if zoom_in
        else f"1.12-0.12*(on/{frames})"
    )
    ffmpeg_bin = resolve_ffmpeg_bin()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-loop",
        "1",
        "-i",
        str(prep_jpg),
        "-vf",
        (
            f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={out_w}x{out_h}:fps=30,"
            f"fade=t=in:st=0:d=0.18,fade=t=out:st={max(0.4, duration_sec - 0.22):.2f}:d=0.22,"
            f"format=yuv420p"
        ),
        "-t",
        f"{duration_sec:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "22",
        "-an",
        str(out_mp4),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, check=False, timeout=25)
        return res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 15000
    except Exception:
        return False
    finally:
        prep_jpg.unlink(missing_ok=True)


def prepare_auto_broll_overlays(
    title: str,
    transcript_text: str,
    clip_duration: float,
    work_dir: Path,
    out_w: int,
    out_h: int,
    clip_tag: str = "clip",
) -> List[Tuple[Path, float, float]]:
    """
    Prepares 2-3 short (2.2s) full-bleed B-roll cutaways timed at visual-fatigue points
    (~32%, ~64%, and ~82% on >45s clips), keeping the 3.5s hook and final 3s untouched.
    """
    if clip_duration < 12.0:
        return []

    broll_dir = work_dir / f"{clip_tag}_broll"
    broll_dir.mkdir(parents=True, exist_ok=True)

    count = 3 if clip_duration >= 45.0 else 2
    anchors = [0.30, 0.62, 0.80][:count]
    queries = extract_broll_queries(title=title, transcript_text=transcript_text, count=count)

    used_urls: set = set()
    overlays: List[Tuple[Path, float, float]] = []
    cut_dur = 2.2

    for idx, (pct, q) in enumerate(zip(anchors, queries)):
        start_t = max(4.0, min(clip_duration - 3.5 - cut_dur, clip_duration * pct))
        end_t = start_t + cut_dur
        if overlays and start_t < overlays[-1][2] + 3.0:
            continue
        raw_jpg = broll_dir / f"raw_{idx}.jpg"
        out_mp4 = broll_dir / f"broll_{idx}.mp4"
        if not _download_openverse_photo(q, raw_jpg, used_urls):
            continue
        if _render_ken_burns_broll(
            raw_jpg,
            out_mp4,
            out_w=out_w,
            out_h=out_h,
            duration_sec=cut_dur,
            zoom_in=(idx % 2 == 0),
        ):
            overlays.append((out_mp4, round(start_t, 2), round(end_t, 2)))
        raw_jpg.unlink(missing_ok=True)

    return overlays
