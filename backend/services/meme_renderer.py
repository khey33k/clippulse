"""Meme POV / Funny Reaction Video Renderer (9:16 TikTok & Reels).

Supports:
- 1 or 2 user-uploaded photos/videos OR YouTube clip URLs
- Centered/Top/Bottom TikTok Classic meme caption (bold white + thick black stroke),
  White Pill Box, or Impact Meme style
- 4 viral montage styles:
  * drop_rage: Calm setup -> flash + shake + red deep-fried rage drop
  * split_reaction: Calm setup -> top/bottom 2-reaction split screen (+ optional red rage)
  * flash_shake: Calm setup -> white flash + camera shake + punch zoom
  * classic: Single full-screen 9:16 photo/video with slow dramatic zoom
- Built-in Vine Boom / Sub-Bass drop SFX + YouTube sound or royalty-free preset audio
"""

from __future__ import annotations

import json
import math
import os
import random
import re
import struct
import subprocess
import textwrap
import uuid
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

import httpx
from PIL import Image, ImageDraw, ImageFont

from models import MemeEffectStyle, MemeTextPosition, MemeTextStyle, MusicPreset
from services.editor import _find_bold_font_path
from services.music import prepare_background_music

_SAFE_MEDIA_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,48}$")
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}

MEME_IDEAS_BANK: List[Dict[str, str]] = [
    {
        "category": "travail",
        "caption": "Moi tous les jours à 8h05 après 5 min de travail intensif",
        "hook": "8H05 AU BUREAU 💀",
        "style": "greenscreen_pov",
    },
    {
        "category": "potes",
        "caption": "POV : Quand je me tape un fou rire sans aucune raison et que j'arrive pas à le contrôler",
        "hook": "FOU RIRE INCONTRÔLABLE 😭",
        "style": "letterbox_pov",
    },
    {
        "category": "travail",
        "caption": "Pov : Ta vieille imprimante t'imprime 3 fois la même feuille",
        "hook": "L'IMPRIMANTE MAUDITE 💀",
        "style": "greenscreen_pov",
    },
    {
        "category": "nuit",
        "caption": "Pov : t'es à la guerre en 2035, tranquillement caché et t'entends ce bruit",
        "hook": "GUERRE 2035 💀",
        "style": "greenscreen_pov",
    },
    {
        "category": "parents",
        "caption": "ta eu le malheur de reveiller ta mere en plein milieu de la nuit",
        "hook": "POV : TU RÉVEILLES TA MÈRE À 3H",
        "style": "split_reaction",
    },
    {
        "category": "parents",
        "caption": "quand ta mere rentre et que tas oublie de sortir le poulet du congelateur",
        "hook": "LE POULET DU CONGÉLATEUR 💀",
        "style": "drop_rage",
    },
    {
        "category": "ecole",
        "caption": "quand le prof dit rangez vos affaires on fait un petit controle surprise",
        "hook": "CONTRÔLE SURPRISE 💀",
        "style": "drop_rage",
    },
    {
        "category": "ecole",
        "caption": "moi et mon pote quand le prof nous separe alors quon a rien fait",
        "hook": "QUAND LE PROF NOUS SÉPARE",
        "style": "split_reaction",
    },
    {
        "category": "potes",
        "caption": "quand ton pote jure quil va pas rire pendant un moment serieux",
        "hook": "NE RIGOLE SURTOUT PAS 😭",
        "style": "split_reaction",
    },
    {
        "category": "nuit",
        "caption": "moi a 3h du mat en train de repenser a un truc genant que jai dit en 2019",
        "hook": "3H DU MATIN BE LIKE",
        "style": "classic",
    },
    {
        "category": "foot",
        "caption": "quand ton equipe prend un but a la 94e minute sur un contre",
        "hook": "BUT À LA 94E MINUTE 💀",
        "style": "drop_rage",
    },
    {
        "category": "travail",
        "caption": "quand ton collegue pose une question a 17h59 en reunion",
        "hook": "LA QUESTION DE 17H59",
        "style": "flash_shake",
    },
    {
        "category": "parents",
        "caption": "quand tu fais tomber un verre a 2h du mat et que tu pries pour que personne se reveille",
        "hook": "MISSION SILENCE À 2H",
        "style": "drop_rage",
    },
    {
        "category": "potes",
        "caption": "quand tu dis a ton pote regarde discretement derriere toi et quil se retourne a 180 degres",
        "hook": "REGARDE DISCRÈTEMENT 💀",
        "style": "split_reaction",
    },
]


def resolve_meme_media_path(media_dir: Path, media_id: str) -> Optional[Path]:
    """Safely resolves an uploaded meme photo/video by its validated ID."""
    mid = (media_id or "").strip()
    if not mid or not _SAFE_MEDIA_ID_RE.match(mid):
        return None
    if not media_dir.exists():
        return None
    for ext in (*_IMAGE_EXTS, *_VIDEO_EXTS):
        cand = media_dir / f"{mid}{ext}"
        if cand.exists() and cand.is_file():
            return cand
    return None


def is_image_path(path: Path) -> bool:
    return path.suffix.lower() in _IMAGE_EXTS


def generate_meme_ideas(category: str = "all") -> List[Dict[str, str]]:
    """Returns funny FR TikTok POV situations (optional Gemini boost + curated bank)."""
    cat = (category or "all").strip().lower()
    base = [
        item for item in MEME_IDEAS_BANK if cat == "all" or item["category"] == cat
    ] or list(MEME_IDEAS_BANK)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            topic_hint = (
                f"catégorie '{cat}'"
                if cat != "all"
                else "vie quotidienne (parents, école, potes, foot, nuit, travail)"
            )
            prompt = (
                f"Génère 6 phrases courtes et ULTRA DRÔLES pour des mèmes TikTok FR ({topic_hint}), "
                "style exactement comme : 'ta eu le malheur de reveiller ta mere en plein milieu de la nuit'. "
                "Minuscules naturelles, familier/relatable, pas de guillemets, max 85 caractères par phrase. "
                'Réponds UNIQUEMENT en JSON : {"ideas":[{"caption":"...","hook":"...","category":"...","style":"drop_rage|split_reaction|flash_shake|classic"}]}'
            )
            with httpx.Client(timeout=10.0) as client:
                r = client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}",
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 0.95,
                            "responseMimeType": "application/json",
                        },
                    },
                )
            if r.status_code == 200:
                raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                m = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    parsed = json.loads(m.group(0)).get("ideas") or []
                    cleaned = []
                    for item in parsed[:6]:
                        cap = str(item.get("caption") or "").strip()[:110]
                        if not cap:
                            continue
                        st = str(item.get("style") or "greenscreen_pov")
                        if st not in ("greenscreen_pov", "letterbox_pov", "drop_rage", "split_reaction", "flash_shake", "classic"):
                            st = "greenscreen_pov"
                        cleaned.append(
                            {
                                "category": str(item.get("category") or cat)[:24],
                                "caption": cap,
                                "hook": str(item.get("hook") or cap[:32]).upper()[:44],
                                "style": st,
                            }
                        )
                    if len(cleaned) >= 3:
                        return cleaned
        except Exception:
            pass

    return base[:8]


def _render_meme_overlay_png(
    caption_text: str,
    text_position: MemeTextPosition,
    text_style: MemeTextStyle,
    watermark_text: str,
    out_png: Path,
) -> Path:
    """Renders a 1080x1920 RGBA transparent PNG with crisp TikTok meme text + subtle watermark."""
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font_path = _find_bold_font_path()
    base_size = 56 if len(caption_text) <= 75 else 48
    if text_style == "impact":
        caption_display = caption_text.strip().upper()
        base_size = 58 if len(caption_display) <= 65 else 48
    else:
        caption_display = caption_text.strip()

    font = (
        ImageFont.truetype(font_path, base_size)
        if font_path
        else ImageFont.load_default()
    )

    # Smart pixel-accurate line wrapping (max 880px width)
    max_width = 880
    words = caption_display.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        bb = draw.textbbox((0, 0), trial, font=font)
        if bb[2] - bb[0] <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if not lines:
        lines = textwrap.wrap(caption_display, width=26) or ["POV"]

    line_heights = []
    line_widths = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        line_widths.append(bb[2] - bb[0])
        line_heights.append(max(base_size, bb[3] - bb[1]))

    line_gap = 12 if text_style not in ("white_box", "red_pill") else 10
    total_h = sum(line_heights) + line_gap * max(0, len(lines) - 1)

    if text_position == "top":
        start_y = 215
    elif text_position == "bottom":
        start_y = H - 440 - total_h
    else:
        start_y = (H - total_h) // 2

    # Native unified rounded sticker card for white_box (@chictik58) & red_pill (@detective_lawliet_)!
    if text_style in ("white_box", "red_pill"):
        max_lw = max(line_widths) if line_widths else 300
        pad_x, pad_y = 36, 22
        bx0 = (W - max_lw) // 2 - pad_x
        bx1 = (W + max_lw) // 2 + pad_x
        by0 = start_y - pad_y
        by1 = start_y + total_h + pad_y
        bg_rgba = (252, 252, 255, 250) if text_style == "white_box" else (224, 58, 58, 246)
        txt_rgba = (16, 17, 22, 255) if text_style == "white_box" else (255, 255, 255, 255)
        draw.rounded_rectangle([bx0, by0 + 6, bx1, by1 + 6], radius=24, fill=(0, 0, 0, 115))
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=24, fill=bg_rgba)
        y = start_y
        for idx, ln in enumerate(lines):
            tw = line_widths[idx]
            th = line_heights[idx]
            x = (W - tw) // 2
            draw.text((x, y - 4), ln, font=font, fill=txt_rgba)
            y += th + line_gap
    else:
        y = start_y
        for idx, ln in enumerate(lines):
            tw = line_widths[idx]
            th = line_heights[idx]
            x = (W - tw) // 2
            # Exact TikTok Classic / Impact look: crisp thick black outline + pure white fill
            stroke_w = 7 if text_style == "tiktok_classic" else 10
            draw.text(
                (x, y),
                ln,
                font=font,
                fill=(255, 255, 255, 255),
                stroke_width=stroke_w,
                stroke_fill=(0, 0, 0, 255),
            )
            y += th + line_gap

    # Bottom-center small watermark (@clip.rd54)
    wm = (watermark_text or "").strip()
    if wm:
        wm_font = (
            ImageFont.truetype(font_path, 30)
            if font_path
            else ImageFont.load_default()
        )
        bb = draw.textbbox((0, 0), wm, font=wm_font)
        wtw = bb[2] - bb[0]
        draw.text(
            ((W - wtw) // 2, H - 155),
            wm,
            font=wm_font,
            fill=(255, 255, 255, 210),
            stroke_width=3,
            stroke_fill=(0, 0, 0, 220),
        )

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return out_png


def _build_vine_boom_wav(out_wav: Path, duration: float, drop_sec: float) -> Path:
    """Synthesizes a punchy low-end Vine Boom / sub-bass drop exactly at drop_sec."""
    sr = 44100
    n_samples = max(sr, int(duration * sr))
    drop_idx = max(0, min(n_samples - 1, int(drop_sec * sr)))
    boom_len = int(1.35 * sr)

    samples = [0.0] * n_samples
    for i in range(min(boom_len, n_samples - drop_idx)):
        t = i / sr
        # Pitch-dropping sub-bass (135 Hz -> 36 Hz) + crisp transient thump
        freq = 36.0 + 99.0 * math.exp(-t * 9.5)
        env = math.exp(-t * 3.1) * (1.0 - math.exp(-t * 240.0))
        sub = math.sin(2.0 * math.pi * freq * t)
        harm = 0.32 * math.sin(2.0 * math.pi * (freq * 2.0) * t) * math.exp(-t * 8.0)
        val = max(-0.98, min(0.98, (sub + harm) * env * 0.92))
        samples[drop_idx + i] = val

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        pcm = struct.pack(
            f"<{len(samples)}h",
            *[int(max(-32767, min(32767, s * 32767))) for s in samples],
        )
        wf.writeframes(pcm)
    return out_wav


def _prepare_segment(
    media_path: Path,
    duration: float,
    out_mp4: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    start_sec: float = 0.0,
    zoom_punch: bool = False,
    red_rage: bool = False,
    shake: bool = False,
    white_flash_in: bool = False,
) -> Path:
    """Normalizes any photo or video into a crisp 30fps segment with optional rage/shake/flash."""
    fps = 30
    frames = max(15, int(round(duration * fps)))
    is_img = is_image_path(media_path)

    filters: List[str] = []
    if is_img:
        if zoom_punch:
            # Instant punch-in zoom + subtle shake/drift for the drop
            zoom_expr = "min(1.22,1.10+0.004*on)"
        else:
            # Smooth cinematic slow zoom-in on setup photo
            zoom_expr = "min(1.12,1.0+0.0012*on)"

        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
        if shake:
            x_expr = "iw/2-(iw/zoom/2)+sin(on*1.9)*14"
            y_expr = "ih/2-(ih/zoom/2)+cos(on*2.3)*14"

        filters.append(
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={width}x{height}:fps={fps}"
        )
    else:
        if shake:
            overscan_w = int(width * 1.08)
            overscan_h = int(height * 1.08)
            filters.append(
                f"scale={overscan_w}:{overscan_h}:force_original_aspect_ratio=increase,"
                f"crop={overscan_w}:{overscan_h},"
                f"crop={width}:{height}:(iw-ow)/2+sin(n*1.9)*18:(ih-oh)/2+cos(n*2.3)*18"
            )
        else:
            filters.append(
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height}"
            )
        filters.append(f"fps={fps}")

    if red_rage:
        # Iconic TikTok red deep-fried rage aesthetic (matches screenshot #2!)
        filters.append(
            "eq=contrast=2.15:saturation=3.4:brightness=0.05,"
            "colorchannelmixer=rr=1.85:rg=0.15:rb=0.0:gr=0.18:gg=0.22:gb=0.0:br=0.08:bg=0.0:bb=0.15"
        )

    if white_flash_in:
        filters.append("fade=t=in:st=0:d=0.14:color=white")

    filters.append("format=yuv420p,setsar=1")
    vf = ",".join(filters)

    cmd = ["ffmpeg", "-y"]
    if is_img:
        # zoompan generates exactly `frames` from a single image input (do NOT add -loop 1!)
        cmd += ["-i", str(media_path)]
    else:
        if start_sec > 0:
            cmd += ["-ss", f"{start_sec:.2f}"]
        cmd += ["-stream_loop", "-1", "-t", f"{duration:.3f}", "-i", str(media_path)]

    cmd += [
        "-vf",
        vf,
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-r",
        str(fps),
        "-t",
        f"{duration:.3f}",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if res.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Erreur FFmpeg segment mème : {(res.stderr or '')[-300:]}")
    return out_mp4


def _prepare_split_segment(
    top_media: Path,
    bottom_media: Path,
    duration: float,
    out_mp4: Path,
    work_dir: Path,
    *,
    start_1: float = 0.0,
    start_2: float = 0.0,
    red_rage: bool = True,
    shake: bool = True,
    white_flash_in: bool = True,
) -> Path:
    """Builds a 1080x1920 2-reaction split-screen segment (top + bottom), like screenshot #2."""
    top_mp4 = _prepare_segment(
        top_media,
        duration,
        work_dir / "split_top.mp4",
        width=1080,
        height=960,
        start_sec=start_1,
        zoom_punch=True,
        red_rage=red_rage,
        shake=shake,
        white_flash_in=False,
    )
    bot_mp4 = _prepare_segment(
        bottom_media,
        duration,
        work_dir / "split_bot.mp4",
        width=1080,
        height=960,
        start_sec=start_2,
        zoom_punch=True,
        red_rage=red_rage,
        shake=shake,
        white_flash_in=False,
    )

    flash_chain = ",fade=t=in:st=0:d=0.14:color=white" if white_flash_in else ""
    fc = f"[0:v][1:v]vstack=inputs=2{flash_chain},format=yuv420p[v]"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(top_mp4),
        "-i",
        str(bot_mp4),
        "-filter_complex",
        fc,
        "-map",
        "[v]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-r",
        "30",
        "-t",
        f"{duration:.3f}",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if res.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Erreur FFmpeg split-screen mème : {(res.stderr or '')[-300:]}")
    return out_mp4


def _make_foreground_cutout_png(src_img: Path, out_png: Path, target_w: int = 760) -> Path:
    """
    Creates a clean transparent foreground character cutout from a reaction photo
    using OpenCV GrabCut + feathered alpha edges (exact @_le.fab_ / @bmw_legacy7 GreenScreen POV look!).
    Falls back to a soft rounded portrait mask if GrabCut finds <12% foreground.
    """
    import cv2  # type: ignore
    import numpy as np

    im = Image.open(src_img).convert("RGBA")
    scale = target_w / float(max(1, im.width))
    nh = max(240, int(round(im.height * scale)))
    im = im.resize((target_w, nh), Image.Resampling.LANCZOS)
    bgr = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)

    h, w = bgr.shape[:2]
    alpha = np.zeros((h, w), dtype=np.uint8)
    try:
        mask = np.zeros((h, w), np.uint8)
        bgd = np.zeros((1, 65), np.float64)
        fgd = np.zeros((1, 65), np.float64)
        rect = (int(w * 0.08), int(h * 0.05), max(10, int(w * 0.84)), max(10, int(h * 0.92)))
        cv2.grabCut(bgr, mask, rect, bgd, fgd, 3, cv2.GC_INIT_WITH_RECT)
        fg_bin = np.where((mask == 2) | (mask == 0), 0, 255).astype(np.uint8)
        fg_ratio = float(np.count_nonzero(fg_bin)) / float(max(1, w * h))
        if 0.14 <= fg_ratio <= 0.90:
            # Keep only the largest connected foreground component (the person!) to strip stray islands!
            num_lbl, lbl_map, stats, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)
            if num_lbl > 1:
                best_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                fg_bin = np.where(lbl_map == best_lbl, 255, 0).astype(np.uint8)
            # Smooth feather edges so cutout sits organically over the décor!
            alpha = cv2.GaussianBlur(fg_bin, (9, 9), 2.5)
        else:
            raise ValueError("fallback")
    except Exception:
        # Soft oval-bottom studio cutout fallback
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        dx = (xx - w * 0.5) / (w * 0.45)
        dy = (yy - h * 0.58) / (h * 0.50)
        d = np.sqrt(dx * dx + dy * dy)
        alpha = np.clip((1.05 - d) * 4.5, 0.0, 1.0)
        alpha = (alpha * 255.0).astype(np.uint8)

    rgba = np.array(im, dtype=np.uint8)
    rgba[:, :, 3] = alpha
    Image.fromarray(rgba, mode="RGBA").save(out_png)
    return out_png


def _prepare_greenscreen_pov_segment(
    bg_media: Path,
    fg_media: Optional[Path],
    duration: float,
    out_mp4: Path,
    work_dir: Path,
    *,
    start_1: float = 0.0,
    start_2: float = 0.0,
) -> Path:
    """
    Pack-08 #1 Viral French Meme Format (@_le.fab_, @okay_okay108, @bmw_legacy7, @ur_anus726):
    Full-screen 9:16 Décor/Situation background + bottom-placed Reaction cutout character!
    """
    bg_mp4 = _prepare_segment(
        bg_media,
        duration,
        work_dir / "gs_bg.mp4",
        width=1080,
        height=1920,
        start_sec=start_1,
        zoom_punch=False,
        red_rage=False,
        shake=False,
        white_flash_in=False,
    )
    if fg_media is None or not fg_media.exists():
        return bg_mp4

    if is_image_path(fg_media):
        cut_png = _make_foreground_cutout_png(fg_media, work_dir / "gs_fg_cutout.png", target_w=820)
        # Gentle living bobbing motion on foreground reaction character so it feels alive on TikTok!
        fc = (
            "[0:v]fps=30[bg];"
            "[1:v]format=rgba[fg];"
            "[bg][fg]overlay=x=(W-w)/2:y='H-h-170+sin(t*3.2)*10':shortest=1,format=yuv420p[v]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", str(bg_mp4),
            "-loop", "1", "-t", f"{duration + 0.2:.3f}", "-i", str(cut_png),
            "-filter_complex", fc,
            "-map", "[v]", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30",
            "-t", f"{duration:.3f}", str(out_mp4),
        ]
    else:
        # Reaction video: rounded feathered bottom cutout overlaid directly on the 9:16 décor!
        fg_mp4 = _prepare_segment(
            fg_media,
            duration,
            work_dir / "gs_fg_vid.mp4",
            width=760,
            height=760,
            start_sec=start_2,
            zoom_punch=False,
            red_rage=False,
            shake=False,
            white_flash_in=False,
        )
        fc = (
            "[0:v]fps=30[bg];"
            "[1:v]fps=30,format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
            "a='if(gt(hypot((X-W/2)/(W*0.48),(Y-H*0.58)/(H*0.52)),1.0),0,255)'[fg];"
            "[bg][fg]overlay=x=(W-w)/2:y=H-h-180:shortest=1,format=yuv420p[v]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", str(bg_mp4),
            "-i", str(fg_mp4),
            "-filter_complex", fc,
            "-map", "[v]", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30",
            "-t", f"{duration:.3f}", str(out_mp4),
        ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if res.returncode != 0 or not out_mp4.exists():
        return bg_mp4
    return out_mp4


def _prepare_letterbox_pov_segment(
    media_path: Path,
    duration: float,
    out_mp4: Path,
    *,
    start_sec: float = 0.0,
) -> Path:
    """
    Pack-08 Viral Letterbox POV (@chictik58 mm_02):
    Clean 4:5 / 1:1 clip centered on PURE #000000 black so the native white rounded TikTok caption
    sits cleanly in the top black margin with ZERO overlap on the funny video!
    """
    fps = 30
    is_img = is_image_path(media_path)
    box_h = 1120
    vf = (
        f"scale=1080:{box_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop=1080:{box_h},pad=1080:1920:0:520:color=black,fps={fps},format=yuv420p"
    )
    cmd = ["ffmpeg", "-y"]
    if is_img:
        cmd += ["-loop", "1", "-t", f"{duration:.3f}", "-i", str(media_path)]
    else:
        if start_sec > 0:
            cmd += ["-ss", f"{start_sec:.2f}"]
        cmd += ["-stream_loop", "-1", "-t", f"{duration:.3f}", "-i", str(media_path)]
    cmd += [
        "-vf", vf, "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(fps),
        "-t", f"{duration:.3f}", str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if res.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Erreur FFmpeg letterbox POV : {(res.stderr or '')[-300:]}")
    return out_mp4


def render_meme_pov_video(
    *,
    caption_text: str,
    media_1: Path,
    media_2: Optional[Path],
    output_mp4: Path,
    work_dir: Path,
    effect_style: MemeEffectStyle = "drop_rage",
    text_position: MemeTextPosition = "center",
    text_style: MemeTextStyle = "tiktok_classic",
    target_duration: float = 8.0,
    drop_ratio: float = 0.42,
    red_rage_filter: bool = True,
    bass_boost_drop: bool = True,
    music_preset: MusicPreset = "phonk_drive",
    custom_audio_path: Optional[Path] = None,
    audio_start_sec: float = 0.0,
    music_volume: float = 0.75,
    watermark_text: str = "@clip.rd54",
    start_1: float = 0.0,
    start_2: float = 0.0,
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> Path:
    """Renders a complete 1080x1920 9:16 funny POV meme MP4 ready for TikTok / Reels."""
    work_dir.mkdir(parents=True, exist_ok=True)
    total_dur = max(4.0, min(20.0, float(target_duration)))
    drop_sec = max(1.5, min(total_dur - 1.8, round(total_dur * drop_ratio, 2)))
    part2_dur = max(1.5, round(total_dur - drop_sec, 2))

    if on_progress:
        on_progress(25, "Création de l'habillage texte TikTok Mème...")
    # Keep text cleanly above reaction character in greenscreen_pov & inside top black margin in letterbox_pov!
    eff_text_pos: MemeTextPosition = (
        "top" if effect_style in ("greenscreen_pov", "letterbox_pov") else text_position
    )
    eff_text_style: MemeTextStyle = (
        "white_box" if (effect_style == "letterbox_pov" and text_style == "tiktok_classic") else text_style
    )
    overlay_png = _render_meme_overlay_png(
        caption_text=caption_text,
        text_position=eff_text_pos,
        text_style=eff_text_style,
        watermark_text=watermark_text,
        out_png=work_dir / "meme_text_overlay.png",
    )

    if on_progress:
        on_progress(45, "Montage des scènes & effet Drop...")

    video_segments: List[Path] = []
    if effect_style == "greenscreen_pov":
        seg_gs = _prepare_greenscreen_pov_segment(
            bg_media=media_1,
            fg_media=media_2,
            duration=total_dur,
            out_mp4=work_dir / "seg_greenscreen.mp4",
            work_dir=work_dir,
            start_1=start_1,
            start_2=start_2,
        )
        video_segments = [seg_gs]
    elif effect_style == "letterbox_pov":
        seg_lb = _prepare_letterbox_pov_segment(
            media_1,
            total_dur,
            work_dir / "seg_letterbox.mp4",
            start_sec=start_1,
        )
        video_segments = [seg_lb]
    elif effect_style == "classic":
        seg_only = _prepare_segment(
            media_1,
            total_dur,
            work_dir / "seg_only.mp4",
            start_sec=start_1,
            zoom_punch=False,
            red_rage=False,
            shake=False,
            white_flash_in=False,
        )
        video_segments = [seg_only]
    else:
        seg1 = _prepare_segment(
            media_1,
            drop_sec,
            work_dir / "seg1.mp4",
            start_sec=start_1,
            zoom_punch=False,
            red_rage=False,
            shake=False,
            white_flash_in=False,
        )
        drop_target = media_2 if media_2 is not None else media_1
        drop_start = start_2 if media_2 is not None else (start_1 + drop_sec)
        apply_red = red_rage_filter and effect_style in ("drop_rage", "split_reaction")

        if effect_style == "split_reaction":
            seg2 = _prepare_split_segment(
                top_media=media_1,
                bottom_media=drop_target,
                duration=part2_dur,
                out_mp4=work_dir / "seg2.mp4",
                work_dir=work_dir,
                start_1=start_1 + drop_sec,
                start_2=drop_start,
                red_rage=apply_red,
                shake=True,
                white_flash_in=True,
            )
        else:
            seg2 = _prepare_segment(
                drop_target,
                part2_dur,
                work_dir / "seg2.mp4",
                start_sec=drop_start,
                zoom_punch=True,
                red_rage=apply_red,
                shake=True,
                white_flash_in=True,
            )
        video_segments = [seg1, seg2]

    if on_progress:
        on_progress(72, "Mixage son, bass-boost & incrustation texte...")

    # Audio preparation: custom YouTube audio > original reaction video audio (when music_preset='none') > preset music
    audio_track: Optional[Path] = None
    audio_seek = 0.0
    if custom_audio_path and custom_audio_path.exists():
        audio_track = custom_audio_path
        audio_seek = max(0.0, float(audio_start_sec))
    elif music_preset == "none":
        # Pack-08 viral rule: preserve original funny voice/scream from reaction video clip!
        src_audio_cand = (
            media_2
            if (media_2 is not None and media_2.exists() and not is_image_path(media_2))
            else (media_1 if (media_1.exists() and not is_image_path(media_1)) else None)
        )
        if src_audio_cand is not None:
            ext_wav = work_dir / "meme_src_audio.wav"
            a_st = start_2 if (src_audio_cand == media_2) else start_1
            ext_res = subprocess.run(
                [
                    "ffmpeg", "-y",
                    *(["-ss", f"{a_st:.2f}"] if a_st > 0 else []),
                    "-i", str(src_audio_cand),
                    "-vn", "-t", f"{total_dur:.3f}",
                    "-ar", "44100", "-ac", "2", "-f", "wav", str(ext_wav),
                ],
                capture_output=True,
                check=False,
                timeout=25,
            )
            if ext_res.returncode == 0 and ext_wav.exists() and ext_wav.stat().st_size > 8000:
                audio_track = ext_wav
                audio_seek = 0.0
    elif music_preset != "none":
        try:
            preset_key: MusicPreset = "phonk_drive" if music_preset == "auto_ai" else music_preset
            audio_track = prepare_background_music(
                preset=preset_key,
                duration_sec=total_dur + 2.0,
                add_sfx_hook=False,
                output_wav=work_dir / "meme_music.wav",
                title=caption_text,
            )
        except Exception:
            audio_track = None

    boom_wav: Optional[Path] = None
    if bass_boost_drop and effect_style not in ("classic", "greenscreen_pov", "letterbox_pov"):
        boom_wav = _build_vine_boom_wav(work_dir / "vine_boom.wav", total_dur, drop_sec)

    # Final single-pass composite: concat video segments + overlay_png + audio mix
    cmd = ["ffmpeg", "-y"]
    for seg_p in video_segments:
        cmd += ["-i", str(seg_p)]
    overlay_idx = len(video_segments)
    cmd += ["-i", str(overlay_png)]

    audio_inputs: List[int] = []
    next_idx = overlay_idx + 1

    if audio_track is not None:
        if audio_seek > 0:
            cmd += ["-ss", f"{audio_seek:.2f}"]
        cmd += ["-stream_loop", "-1", "-t", f"{total_dur:.3f}", "-i", str(audio_track)]
        audio_inputs.append(next_idx)
        next_idx += 1

    if boom_wav is not None:
        cmd += ["-i", str(boom_wav)]
        audio_inputs.append(next_idx)
        next_idx += 1

    fc_parts: List[str] = []
    if len(video_segments) == 2:
        fc_parts.append(
            f"[0:v]fps=30,setpts=PTS-STARTPTS[v0];"
            f"[1:v]fps=30,setpts=PTS-STARTPTS[v1];"
            f"[v0][v1]concat=n=2:v=1:a=0[vbase];"
            f"[vbase][{overlay_idx}:v]overlay=0:0:eof_action=repeat[vout]"
        )
    else:
        fc_parts.append(
            f"[0:v]fps=30,setpts=PTS-STARTPTS[vbase];"
            f"[vbase][{overlay_idx}:v]overlay=0:0:eof_action=repeat[vout]"
        )
    map_audio: List[str] = []

    if len(audio_inputs) == 2:
        a_music, a_boom = audio_inputs
        bass_eq = (
            f",bass=g=8:f=95:enable='gte(t,{drop_sec:.2f})'"
            if bass_boost_drop and effect_style != "classic"
            else ""
        )
        fc_parts.append(
            f"[{a_music}:a]volume={music_volume:.2f}{bass_eq},afade=t=out:st={max(0.2, total_dur - 0.35):.2f}:d=0.35[am]"
        )
        fc_parts.append(f"[{a_boom}:a]volume=0.95[ab]")
        fc_parts.append("[am][ab]amix=inputs=2:duration=first:dropout_transition=0[aout]")
        map_audio = ["-map", "[aout]"]
    elif len(audio_inputs) == 1:
        a_only = audio_inputs[0]
        fc_parts.append(
            f"[{a_only}:a]volume={music_volume:.2f},afade=t=out:st={max(0.2, total_dur - 0.35):.2f}:d=0.35[aout]"
        )
        map_audio = ["-map", "[aout]"]
    else:
        # Silent AAC track so TikTok/iPhone Photos always accepts the MP4 cleanly
        cmd += ["-f", "lavfi", "-t", f"{total_dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
        map_audio = ["-map", f"{next_idx}:a"]

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd += [
        "-filter_complex",
        ";".join(fc_parts),
        "-map",
        "[vout]",
        *map_audio,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        "-t",
        f"{total_dur:.3f}",
        str(output_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if res.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"Erreur rendu final mème : {(res.stderr or '')[-300:]}")

    if on_progress:
        on_progress(95, "Finalisation & miniature 9:16...")
    return output_mp4


# ---------------------------------------------------------------------------
# AI Auto-Finder: automatically finds matching reaction photos or short clips
# ---------------------------------------------------------------------------

def _heuristic_meme_queries(caption_text: str) -> Dict[str, str]:
    low = (caption_text or "").lower()
    if any(k in low for k in ("mere", "mère", "maman", "parents", "poulet", "congel")):
        return {
            "setup_photo": "person quiet nervous face portrait",
            "drop_photo": "shocked screaming angry face reaction",
            "setup_video": "calm nervous person reaction meme",
            "drop_video": "shocked screaming face meme reaction",
        }
    if any(k in low for k in ("prof", "ecole", "école", "controle", "contrôle", "cours", "exam")):
        return {
            "setup_photo": "student classroom bored face portrait",
            "drop_photo": "shocked panic face reaction man",
            "setup_video": "student classroom reaction meme",
            "drop_video": "shocked panic reaction meme short",
        }
    if any(k in low for k in ("foot", "but", "match", "equipe", "équipe", "arbitre")):
        return {
            "setup_photo": "football fan watching stadium tense",
            "drop_photo": "shocked screaming fan disbelief reaction",
            "setup_video": "football fan reaction meme",
            "drop_video": "football shocked screaming reaction meme",
        }
    if any(k in low for k in ("nuit", "3h", "mat", "dormir", "reveil", "réveil")):
        return {
            "setup_photo": "person awake night bed tired portrait",
            "drop_photo": "wide eyes shocked horror face",
            "setup_video": "3am staring ceiling meme",
            "drop_video": "shocked wide eyes reaction meme",
        }
    if any(k in low for k in ("pote", "ami", "rire", "rigole", "serieux", "sérieux")):
        return {
            "setup_photo": "holding back laughter serious face portrait",
            "drop_photo": "laughing hysterically shocked face reaction",
            "setup_video": "trying not to laugh reaction meme",
            "drop_video": "funny shocked reaction meme short",
        }
    if any(k in low for k in ("travail", "reunion", "réunion", "boss", "collegue", "collègue")):
        return {
            "setup_photo": "office worker tired laptop portrait",
            "drop_photo": "angry frustrated shocked face reaction",
            "setup_video": "office tired reaction meme",
            "drop_video": "angry shocked face meme reaction",
        }
    return {
        "setup_photo": "serious calm man eyes closed portrait",
        "drop_photo": "shocked screaming surprised face reaction",
        "setup_video": "calm before storm reaction meme",
        "drop_video": "shocked screaming reaction meme short",
    }


def _plan_meme_search_queries(caption_text: str, effect_style: str) -> Dict[str, str]:
    fallback = _heuristic_meme_queries(caption_text)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return fallback
    try:
        prompt = (
            f'Tu es un monteur TikTok expert en mèmes POV. Phrase drôle : "{caption_text}" (style : {effect_style}). '
            "Donne des requêtes de recherche COURTES en ANGLAIS (3 à 5 mots max) pour trouver :\n"
            "1. setup_photo : une photo expressive pour l'AVANT (calme / tension / situation)\n"
            "2. drop_photo : une photo expressive pour le DROP (choc / cri / panique / colère / fou rire)\n"
            "3. setup_video : un court clip réaction YouTube pour l'AVANT\n"
            "4. drop_video : un court clip réaction YouTube pour le DROP\n"
            'Réponds UNIQUEMENT en JSON : {"setup_photo":"...","drop_photo":"...","setup_video":"...","drop_video":"..."}'
        )
        with httpx.Client(timeout=8.0) as client:
            r = client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}",
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.7,
                        "responseMimeType": "application/json",
                    },
                },
            )
        if r.status_code == 200:
            raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if m:
                data = json.loads(m.group(0))
                out = dict(fallback)
                for k in ("setup_photo", "drop_photo", "setup_video", "drop_video"):
                    v = str(data.get(k) or "").strip()[:60]
                    if v:
                        out[k] = v
                return out
    except Exception:
        pass
    return fallback


def _download_valid_image(url: str, dest_dir: Path, tag: str) -> Optional[Path]:
    try:
        with httpx.Client(
            timeout=22.0,
            follow_redirects=True,
            headers={"User-Agent": "ClipPulseStudio/3.0 (TikTok Meme Builder)"},
        ) as client:
            r = client.get(url)
        if r.status_code != 200 or len(r.content) < 6000 or len(r.content) > 15 * 1024 * 1024:
            return None
        dest_dir.mkdir(parents=True, exist_ok=True)
        media_id = f"mm-{tag}-{uuid.uuid4().hex[:8]}"
        tmp = dest_dir / f"{media_id}.tmp"
        tmp.write_bytes(r.content)
        try:
            with Image.open(tmp) as im:
                if im.width < 320 or im.height < 320:
                    tmp.unlink(missing_ok=True)
                    return None
                rgb = im.convert("RGB")
                out_jpg = dest_dir / f"{media_id}.jpg"
                rgb.save(out_jpg, format="JPEG", quality=92)
            tmp.unlink(missing_ok=True)
            return out_jpg
        except Exception:
            tmp.unlink(missing_ok=True)
            return None
    except Exception:
        return None


def _fetch_openverse_photo(
    query: str,
    dest_dir: Path,
    used_urls: Set[str],
    tag: str,
) -> Optional[Path]:
    """Fetches a real expressive CC photo from Openverse (0 €, no API key)."""
    try:
        with httpx.Client(
            timeout=10.0,
            headers={"User-Agent": "ClipPulseStudio/3.0"},
        ) as client:
            r = client.get(
                "https://api.openverse.org/v1/images/",
                params={"q": query, "page_size": 14},
            )
        if r.status_code == 200:
            results = r.json().get("results") or []
            candidates = [
                item
                for item in results
                if item.get("url")
                and item["url"] not in used_urls
                and (item.get("width") or 600) >= 400
                and (item.get("height") or 600) >= 400
            ]
            random.shuffle(candidates)
            for item in candidates[:5]:
                u = str(item["url"])
                saved = _download_valid_image(u, dest_dir, tag)
                if saved is not None:
                    used_urls.add(u)
                    return saved
    except Exception:
        pass

    # Fallback: Wikimedia Commons image search (0 €, no API key)
    try:
        with httpx.Client(
            timeout=10.0,
            headers={"User-Agent": "ClipPulseStudio/3.0"},
        ) as client:
            r = client.get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": 6,
                    "gsrsearch": query,
                    "gsrlimit": 10,
                    "prop": "imageinfo",
                    "iiprop": "url|size",
                    "iiurlwidth": 1080,
                    "format": "json",
                },
            )
        if r.status_code == 200:
            pages = list((r.json().get("query", {}).get("pages") or {}).values())
            random.shuffle(pages)
            for pg in pages[:5]:
                info = (pg.get("imageinfo") or [{}])[0]
                u = str(info.get("thumburl") or info.get("url") or "")
                if not u or u in used_urls:
                    continue
                saved = _download_valid_image(u, dest_dir, tag)
                if saved is not None:
                    used_urls.add(u)
                    return saved
    except Exception:
        pass
    return None


def _fetch_youtube_reaction_clip(
    query: str,
    dest_dir: Path,
    used_ids: Set[str],
    tag: str,
) -> Optional[Path]:
    """Searches YouTube for a short viral reaction clip (3s-45s) and downloads it."""
    from services.youtube import _ytdlp_cookie_args, _ytdlp_js_args

    try:
        search_cmd = [
            "yt-dlp",
            *_ytdlp_js_args(),
            *_ytdlp_cookie_args(),
            "--extractor-args",
            "youtube:player_client=default,-visionos",
            "--flat-playlist",
            "--dump-json",
            "--no-warnings",
            f"ytsearch6:{query}",
        ]
        res = subprocess.run(
            search_cmd, capture_output=True, text=True, check=False, timeout=22
        )
        candidates = []
        for ln in (res.stdout or "").splitlines():
            ln = ln.strip()
            if not ln.startswith("{"):
                continue
            try:
                it = json.loads(ln)
            except Exception:
                continue
            vid = str(it.get("id") or "").strip()
            dur = float(it.get("duration") or 0)
            if not vid or vid in used_ids:
                continue
            if 2.0 <= dur <= 60.0:
                candidates.append(vid)
        if not candidates:
            return None

        random.shuffle(candidates)
        dest_dir.mkdir(parents=True, exist_ok=True)
        for vid in candidates[:2]:
            media_id = f"mm-{tag}-{uuid.uuid4().hex[:8]}"
            out_mp4 = dest_dir / f"{media_id}.mp4"
            dl_cmd = [
                "yt-dlp",
                *_ytdlp_js_args(),
                *_ytdlp_cookie_args(),
                "--extractor-args",
                "youtube:player_client=default,-visionos",
                "-f",
                "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best[height<=720]",
                "--merge-output-format",
                "mp4",
                "--no-playlist",
                "--no-warnings",
                "-o",
                str(out_mp4),
                f"https://www.youtube.com/watch?v={vid}",
            ]
            dl = subprocess.run(
                dl_cmd, capture_output=True, text=True, check=False, timeout=35
            )
            if dl.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 20000:
                used_ids.add(vid)
                return out_mp4
            out_mp4.unlink(missing_ok=True)
    except Exception:
        pass
    return None


def _fetch_pollinations_reaction_photo(
    query: str,
    dest_dir: Path,
    tag: str,
) -> Optional[Path]:
    """Generates a custom 9:16 expressive candid reaction photo matching the exact POV joke (0 €)."""
    from urllib.parse import quote

    seed = random.randint(100, 999999)
    prompt = (
        f"candid close-up reaction photo, {query}, expressive face, realistic photography, "
        "viral funny TikTok meme aesthetic, crisp lighting, no text, no watermark"
    )
    url = (
        f"https://image.pollinations.ai/prompt/{quote(prompt)}"
        f"?width=720&height=1280&seed={seed}&nologo=true"
    )
    return _download_valid_image(url, dest_dir, tag)


def _fetch_youtube_reaction_thumb(
    query: str,
    dest_dir: Path,
    used_ids: Set[str],
    tag: str,
) -> Optional[Path]:
    """Fast fallback: grabs a real viral meme reaction thumbnail from YouTube search."""
    from services.youtube import _ytdlp_cookie_args, _ytdlp_js_args

    try:
        res = subprocess.run(
            [
                "yt-dlp",
                *_ytdlp_js_args(),
                *_ytdlp_cookie_args(),
                "--extractor-args",
                "youtube:player_client=default,-visionos",
                "--flat-playlist",
                "--dump-json",
                "--no-warnings",
                f"ytsearch5:{query} meme reaction",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        vids = []
        for ln in (res.stdout or "").splitlines():
            ln = ln.strip()
            if not ln.startswith("{"):
                continue
            try:
                vid = str(json.loads(ln).get("id") or "").strip()
                if vid and vid not in used_ids:
                    vids.append(vid)
            except Exception:
                continue
        random.shuffle(vids)
        for vid in vids[:3]:
            for thumb_name in ("maxresdefault.jpg", "hqdefault.jpg"):
                saved = _download_valid_image(
                    f"https://i.ytimg.com/vi/{vid}/{thumb_name}", dest_dir, tag
                )
                if saved is not None:
                    used_ids.add(vid)
                    return saved
    except Exception:
        pass
    return None


def auto_find_meme_media(
    caption_text: str,
    media_dir: Path,
    *,
    prefer_kind: str = "image",
    need_second: bool = True,
    effect_style: str = "split_reaction",
) -> Dict[str, Any]:
    """Finds 1 or 2 matching reaction photos or short videos automatically for a POV caption."""
    queries = _plan_meme_search_queries(caption_text, effect_style)
    used_urls: Set[str] = set()
    used_yt_ids: Set[str] = set()

    def _pick(slot_tag: str, photo_q: str, video_q: str) -> Optional[Dict[str, Any]]:
        path: Optional[Path] = None
        used_q = photo_q
        if prefer_kind == "video":
            path = _fetch_youtube_reaction_clip(video_q, media_dir, used_yt_ids, slot_tag)
            used_q = video_q
        if path is None:
            path = _fetch_pollinations_reaction_photo(photo_q, media_dir, slot_tag)
            used_q = photo_q
        if path is None:
            path = _fetch_youtube_reaction_thumb(photo_q, media_dir, used_yt_ids, slot_tag)
            used_q = photo_q
        if path is None:
            path = _fetch_openverse_photo(photo_q, media_dir, used_urls, slot_tag)
            used_q = photo_q
        if path is None:
            return None
        kind = "video" if path.suffix.lower() in _VIDEO_EXTS else "image"
        return {
            "id": path.stem,
            "filename": path.name,
            "kind": kind,
            "preview_url": f"/media/meme-media/{path.name}",
            "query": used_q,
        }

    m1 = _pick("s1", queries["setup_photo"], queries["setup_video"])
    m2 = (
        _pick("s2", queries["drop_photo"], queries["drop_video"])
        if need_second
        else None
    )
    return {
        "media_1": m1,
        "media_2": m2,
        "queries": queries,
    }
