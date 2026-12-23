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
import re
import struct
import subprocess
import textwrap
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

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
                        st = str(item.get("style") or "drop_rage")
                        if st not in ("drop_rage", "split_reaction", "flash_shake", "classic"):
                            st = "drop_rage"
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

    line_gap = 14 if text_style != "white_box" else 18
    total_h = sum(line_heights) + line_gap * max(0, len(lines) - 1)

    if text_position == "top":
        start_y = 260
    elif text_position == "bottom":
        start_y = H - 440 - total_h
    else:
        start_y = (H - total_h) // 2

    y = start_y
    for idx, ln in enumerate(lines):
        tw = line_widths[idx]
        th = line_heights[idx]
        x = (W - tw) // 2

        if text_style == "white_box":
            pad_x, pad_y = 28, 12
            draw.rounded_rectangle(
                [x - pad_x, y - pad_y, x + tw + pad_x, y + th + pad_y],
                radius=20,
                fill=(255, 255, 255, 245),
            )
            draw.text((x, y - 4), ln, font=font, fill=(14, 14, 18, 255))
        else:
            # Exact TikTok Classic / Impact look: crisp thick black outline + pure white fill
            stroke_w = 8 if text_style == "tiktok_classic" else 10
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
    overlay_png = _render_meme_overlay_png(
        caption_text=caption_text,
        text_position=text_position,
        text_style=text_style,
        watermark_text=watermark_text,
        out_png=work_dir / "meme_text_overlay.png",
    )

    if on_progress:
        on_progress(45, "Montage des scènes & effet Drop...")

    video_segments: List[Path] = []
    if effect_style == "classic":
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

    # Audio preparation: custom YouTube audio > preset music > silent bed
    audio_track: Optional[Path] = None
    audio_seek = 0.0
    if custom_audio_path and custom_audio_path.exists():
        audio_track = custom_audio_path
        audio_seek = max(0.0, float(audio_start_sec))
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
    if bass_boost_drop and effect_style != "classic":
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
