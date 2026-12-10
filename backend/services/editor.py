import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from models import CaptionStyle, FramingMode, MusicPreset, TranscriptSegment
from services.music import prepare_background_music


def resolve_ffmpeg_bin() -> str:
    full_brew = Path("/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg")
    if full_brew.exists():
        return str(full_brew)
    return shutil.which("ffmpeg") or "ffmpeg"


@lru_cache(maxsize=1)
def ffmpeg_supports_ass() -> bool:
    try:
        res = subprocess.run(
            [resolve_ffmpeg_bin(), "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            check=False,
        )
        return bool(re.search(r"\bass\b", res.stdout))
    except Exception:
        return False


def _ass_time(seconds: float) -> str:
    sec = max(0.0, seconds)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return (
        text.replace("\\", "")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\n", " ")
        .strip()
    )


def _escape_ffmpeg_path(path: Path) -> str:
    raw = str(path.resolve())
    return raw.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _find_bold_font_path() -> Optional[str]:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def _build_caption_chunks(
    segments: List[TranscriptSegment],
    clip_start: float,
    clip_end: float,
    pacing_speed: float,
) -> List[Tuple[float, float, List[str], int]]:
    """
    Returns a list of (start_sec, end_sec, chunk_words, active_word_index).
    """
    items: List[Tuple[float, float, List[str], int]] = []
    relevant = [
        s
        for s in segments
        if s.text.strip() and s.end > clip_start and s.start < clip_end
    ]
    max_rel = (clip_end - clip_start) / pacing_speed

    for seg in relevant:
        rel_start = max(0.0, (seg.start - clip_start) / pacing_speed)
        rel_end = min(max_rel, (seg.end - clip_start) / pacing_speed)
        if rel_end <= rel_start + 0.08:
            continue

        words = re.findall(r"\S+", _escape_ass_text(seg.text))
        if not words:
            continue

        chunk_size = 3
        chunks = [words[i : i + chunk_size] for i in range(0, len(words), chunk_size)]
        chunk_dur = (rel_end - rel_start) / len(chunks)

        for c_idx, chunk_words in enumerate(chunks):
            c_start = rel_start + c_idx * chunk_dur
            c_end = rel_start + (c_idx + 1) * chunk_dur
            word_dur = (c_end - c_start) / len(chunk_words)
            for active_i in range(len(chunk_words)):
                w_start = c_start + active_i * word_dur
                w_end = c_start + (active_i + 1) * word_dur
                items.append((w_start, w_end, chunk_words, active_i))

    return items


def generate_tiktok_ass_file(
    segments: List[TranscriptSegment],
    clip_start: float,
    clip_end: float,
    pacing_speed: float,
    caption_style: CaptionStyle,
    hook_text: str,
    add_hook_banner: bool,
    output_ass: Path,
) -> Path:
    style_configs = {
        "hormozi": {
            "font": "DejaVu Sans",
            "size": 76,
            "primary": "&H00FFFFFF",
            "highlight": "&H0026E9FF",
            "outline": "&H00000000",
            "back": "&H90000000",
            "border_style": 1,
            "outline_w": 7,
            "shadow": 3,
            "upper": True,
        },
        "mrbeast": {
            "font": "DejaVu Sans",
            "size": 80,
            "primary": "&H00FFFFFF",
            "highlight": "&H0035E6A3",
            "outline": "&H00000000",
            "back": "&HA0000000",
            "border_style": 1,
            "outline_w": 8,
            "shadow": 4,
            "upper": True,
        },
        "neon": {
            "font": "DejaVu Sans",
            "size": 74,
            "primary": "&H00FFFFFF",
            "highlight": "&H00EEF425",
            "outline": "&H00552CFE",
            "back": "&H80000000",
            "border_style": 1,
            "outline_w": 6,
            "shadow": 2,
            "upper": True,
        },
        "minimal": {
            "font": "DejaVu Sans",
            "size": 60,
            "primary": "&H00F4F4F5",
            "highlight": "&H00FFFFFF",
            "outline": "&H0012121B",
            "back": "&HA809090E",
            "border_style": 3,
            "outline_w": 10,
            "shadow": 0,
            "upper": False,
        },
    }

    cfg = style_configs.get(caption_style, style_configs["hormozi"])

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{cfg['font']},{cfg['size']},{cfg['primary']},{cfg['highlight']},{cfg['outline']},{cfg['back']},-1,0,0,0,100,100,0,0,{cfg['border_style']},{cfg['outline_w']},{cfg['shadow']},2,75,75,410,1
Style: HookBanner,{cfg['font']},54,&H00FFFFFF,&H00FFFFFF,&H00552CFE,&HD8552CFE,-1,0,0,0,100,100,0,0,3,16,0,8,90,90,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: List[str] = []

    if add_hook_banner and hook_text.strip():
        clean_hook = _escape_ass_text(hook_text.upper())
        hook_end = min(3.5, max(1.5, (clip_end - clip_start) / pacing_speed))
        events.append(
            f"Dialogue: 1,{_ass_time(0.05)},{_ass_time(hook_end)},HookBanner,,0,0,0,,"
            f"{{\\fad(120,250)}}{clean_hook}"
        )

    if caption_style != "none":
        for w_start, w_end, chunk_words, active_i in _build_caption_chunks(
            segments, clip_start, clip_end, pacing_speed
        ):
            rendered_tokens: List[str] = []
            for w_idx, token in enumerate(chunk_words):
                display = token.upper() if cfg["upper"] else token
                if w_idx == active_i:
                    rendered_tokens.append(
                        f"{{\\c{cfg['highlight']}\\fscx112\\fscy112}}{display}{{\\r}}"
                    )
                else:
                    rendered_tokens.append(display)
            line = " ".join(rendered_tokens)
            events.append(
                f"Dialogue: 0,{_ass_time(w_start)},{_ass_time(w_end)},Caption,,0,0,0,,{line}"
            )

    output_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return output_ass


def _render_png_overlays_for_ffmpeg(
    segments: List[TranscriptSegment],
    clip_start: float,
    clip_end: float,
    pacing_speed: float,
    caption_style: CaptionStyle,
    hook_text: str,
    add_hook_banner: bool,
    overlay_dir: Path,
) -> List[Tuple[Path, float, float]]:
    """
    Universal fallback when FFmpeg is built without libass (e.g. minimal macOS brew ffmpeg).
    Renders crisp 1080x1920 transparent PNG overlays using Pillow for the Hook Banner and
    TikTok-style highlighted captions, composited via FFmpeg's universal `overlay` filter.
    """
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except ImportError:
        return []

    overlay_dir.mkdir(parents=True, exist_ok=True)
    font_path = _find_bold_font_path()
    hook_font = ImageFont.truetype(font_path, 48) if font_path else ImageFont.load_default()
    cap_font = ImageFont.truetype(font_path, 66) if font_path else ImageFont.load_default()

    palette = {
        "hormozi": {"hi_fill": (253, 224, 71, 255), "pill": None, "upper": True},
        "mrbeast": {"hi_fill": (10, 10, 14, 255), "pill": (163, 230, 53, 255), "upper": True},
        "neon": {"hi_fill": (37, 244, 238, 255), "pill": None, "upper": True},
        "minimal": {"hi_fill": (255, 255, 255, 255), "pill": (14, 14, 22, 210), "upper": False},
    }
    style_cfg = palette.get(caption_style, palette["hormozi"])
    overlays: List[Tuple[Path, float, float]] = []

    # 1. Hook Banner PNG (0.05s - 3.5s)
    if add_hook_banner and hook_text.strip():
        clean_hook = re.sub(r"[^\w\s!?.,:'’\-€$%#/+]", "", hook_text.upper()).strip() or "REGARDE ÇA !"
        img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        bbox = draw.textbbox((0, 0), clean_hook, font=hook_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = 42, 22
        x0 = max(60, (1080 - tw) // 2 - pad_x)
        x1 = min(1020, (1080 + tw) // 2 + pad_x)
        y0 = 210
        y1 = y0 + th + pad_y * 2
        draw.rounded_rectangle([x0, y0, x1, y1], radius=28, fill=(254, 44, 85, 242))
        draw.text(((x0 + x1 - tw) // 2, y0 + pad_y - 4), clean_hook, font=hook_font, fill=(255, 255, 255, 255))
        hook_png = overlay_dir / "hook_banner.png"
        img.save(hook_png)
        hook_end = min(3.5, max(1.5, (clip_end - clip_start) / pacing_speed))
        overlays.append((hook_png, 0.05, hook_end))

    # 2. Chunk-level karaoke caption PNGs (capped at 42 crisp overlays for fast FFmpeg graph)
    if caption_style != "none":
        raw_chunks = _build_caption_chunks(segments, clip_start, clip_end, pacing_speed)
        # Merge per 3-word burst if too many frames so FFmpeg stays super fast
        grouped: List[Tuple[float, float, List[str], int]] = []
        if len(raw_chunks) > 36:
            idx = 0
            while idx < len(raw_chunks):
                s_t, e_t, words, active_i = raw_chunks[idx]
                end_t = e_t
                j = idx + 1
                while j < len(raw_chunks) and raw_chunks[j][2] == words:
                    end_t = raw_chunks[j][1]
                    j += 1
                grouped.append((s_t, end_t, words, len(words) // 2))
                idx = j
        else:
            grouped = raw_chunks

        for k, (w_start, w_end, chunk_words, active_i) in enumerate(grouped[:40]):
            img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)

            display_words = [
                (w.upper() if style_cfg["upper"] else w) for w in chunk_words
            ]
            widths = []
            for w in display_words:
                bb = draw.textbbox((0, 0), w, font=cap_font)
                widths.append(bb[2] - bb[0])
            space_w = 24
            total_w = sum(widths) + space_w * max(0, len(display_words) - 1)
            cursor_x = max(70, (1080 - total_w) // 2)
            base_y = 1410

            for w_idx, word in enumerate(display_words):
                is_hi = w_idx == active_i
                w_w = widths[w_idx]
                if is_hi and style_cfg["pill"]:
                    draw.rounded_rectangle(
                        [cursor_x - 14, base_y - 10, cursor_x + w_w + 14, base_y + 78],
                        radius=18,
                        fill=style_cfg["pill"],
                    )
                fill = style_cfg["hi_fill"] if is_hi else (255, 255, 255, 255)
                stroke_fill = (254, 44, 85, 255) if (caption_style == "neon" and is_hi) else (0, 0, 0, 255)
                draw.text(
                    (cursor_x, base_y),
                    word,
                    font=cap_font,
                    fill=fill,
                    stroke_width=6 if not (is_hi and style_cfg["pill"]) else 0,
                    stroke_fill=stroke_fill,
                )
                cursor_x += w_w + space_w

            cap_png = overlay_dir / f"cap_{k:03d}.png"
            img.save(cap_png)
            overlays.append((cap_png, w_start, w_end))

    return overlays


def render_tiktok_clip(
    source_video: Path,
    segments: List[TranscriptSegment],
    start_time: float,
    end_time: float,
    output_mp4: Path,
    output_thumb: Path,
    caption_style: CaptionStyle,
    framing_mode: FramingMode,
    pacing_speed: float,
    hook_text: str,
    add_hook_banner: bool,
    auto_zoom: bool,
    enhance_audio: bool,
    work_dir: Path,
    music_preset: MusicPreset = "auto_ai",
    music_volume: float = 0.22,
    music_auto_duck: bool = True,
    add_sfx_hook: bool = True,
    clip_title: str = "",
    emotion_score: int = 85,
    pacing_score: int = 85,
) -> Tuple[Path, Path, float]:
    """
    Renders a 1080x1920 (9:16) H.264/AAC TikTok-ready MP4 clip with FFmpeg,
    including attention-grabbing background music + Auto-Ducking sidechain compression,
    and automatic libass / Pillow PNG karaoke captions.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    raw_duration = max(4.0, end_time - start_time)
    effective_speed = max(1.0, min(1.25, pacing_speed))
    final_duration = round(raw_duration / effective_speed, 2)

    use_ass = ffmpeg_supports_ass()
    ass_path: Optional[Path] = None
    png_overlays: List[Tuple[Path, float, float]] = []

    if caption_style != "none" or (add_hook_banner and hook_text.strip()):
        if use_ass:
            ass_path = generate_tiktok_ass_file(
                segments=segments,
                clip_start=start_time,
                clip_end=end_time,
                pacing_speed=effective_speed,
                caption_style=caption_style,
                hook_text=hook_text,
                add_hook_banner=add_hook_banner,
                output_ass=work_dir / f"{output_mp4.stem}.ass",
            )
        else:
            png_overlays = _render_png_overlays_for_ffmpeg(
                segments=segments,
                clip_start=start_time,
                clip_end=end_time,
                pacing_speed=effective_speed,
                caption_style=caption_style,
                hook_text=hook_text,
                add_hook_banner=add_hook_banner,
                overlay_dir=work_dir / f"{output_mp4.stem}_overlays",
            )

    music_file: Optional[Path] = prepare_background_music(
        preset=music_preset,
        duration_sec=final_duration,
        add_sfx_hook=add_sfx_hook,
        output_wav=work_dir / f"{output_mp4.stem}_bgm.wav",
        title=clip_title,
        emotion_score=emotion_score,
        pacing_score=pacing_score,
    )

    pts_factor = f"{1.0 / effective_speed:.5f}"

    if framing_mode == "blur_cinema":
        base_filter = (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=22:8[bgb];"
            "[fg]scale=1080:-2:force_original_aspect_ratio=decrease[fgscaled];"
            "[bgb][fgscaled]overlay=(W-w)/2:(H-h)/2[vbase]"
        )
    elif framing_mode == "split_screen":
        base_filter = (
            "[0:v]split=2[top][bot];"
            "[top]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[topc];"
            "[bot]scale=1620:1440:force_original_aspect_ratio=increase,crop=1080:960[botc];"
            "[topc][botc]vstack=inputs=2[vbase]"
        )
    else:
        if auto_zoom:
            base_filter = (
                "[0:v]scale=1160:2062:force_original_aspect_ratio=increase,"
                "crop=1080:1920:(iw-1080)/2:(ih-1920)/2,"
                "scale='trunc(1080*(1+0.03*abs(sin(t*0.55)))/2)*2':'trunc(1920*(1+0.03*abs(sin(t*0.55)))/2)*2':eval=frame,"
                "crop=1080:1920[vbase]"
            )
        else:
            base_filter = (
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920[vbase]"
            )

    post_steps = [f"setpts={pts_factor}*PTS", "fps=30"]
    if ass_path is not None:
        post_steps.append(f"ass='{_escape_ffmpeg_path(ass_path)}'")

    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{start_time:.3f}",
        "-t",
        f"{raw_duration:.3f}",
        "-i",
        str(source_video),
    ]

    next_input_idx = 1
    music_input_idx: Optional[int] = None
    if music_file is not None and music_file.exists():
        cmd.extend(["-stream_loop", "-1", "-t", f"{final_duration:.3f}", "-i", str(music_file)])
        music_input_idx = next_input_idx
        next_input_idx += 1

    overlay_inputs: List[Tuple[int, float, float]] = []
    for png_path, ov_start, ov_end in png_overlays:
        cmd.extend(["-i", str(png_path)])
        overlay_inputs.append((next_input_idx, ov_start, ov_end))
        next_input_idx += 1

    # Chain video filters + optional PNG overlays
    filter_parts = [base_filter]
    if overlay_inputs:
        filter_parts.append(f"[vbase]{','.join(post_steps)}[v0]")
        last_label = "v0"
        for step_i, (inp_idx, ov_start, ov_end) in enumerate(overlay_inputs):
            out_label = f"vov{step_i}"
            filter_parts.append(
                f"[{last_label}][{inp_idx}:v]overlay=0:0:enable='between(t,{ov_start:.2f},{ov_end:.2f})'[{out_label}]"
            )
            last_label = out_label
        filter_parts.append(f"[{last_label}]format=yuv420p[vout]")
    else:
        post_steps.append("format=yuv420p")
        filter_parts.append(f"[vbase]{','.join(post_steps)}[vout]")

    # Voice audio prep + music mixing
    voice_steps: List[str] = []
    if effective_speed > 1.001:
        voice_steps.append(f"atempo={effective_speed:.3f}")
    if enhance_audio:
        voice_steps.append("highpass=f=80")
        voice_steps.append("loudnorm=I=-14:TP=-1.5:LRA=9")
    voice_filter = ",".join(voice_steps) if voice_steps else "anull"

    if music_input_idx is not None:
        vol = max(0.05, min(0.6, music_volume))
        fade_out_start = max(0.5, final_duration - 0.8)
        if music_auto_duck:
            filter_parts.append(
                f"[0:a]{voice_filter},asplit=2[voice_main][voice_sc];"
                f"[{music_input_idx}:a]volume={vol:.3f},afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_start:.2f}:d=0.8[bgm_raw];"
                f"[bgm_raw][voice_sc]sidechaincompress=threshold=0.025:ratio=6:attack=18:release=260[bgm_ducked];"
                f"[voice_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        else:
            filter_parts.append(
                f"[0:a]{voice_filter}[voice_main];"
                f"[{music_input_idx}:a]volume={vol:.3f},afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_start:.2f}:d=0.8[bgm];"
                f"[voice_main][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[vout]", "-map", "[aout]"])
    else:
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[vout]", "-map", "0:a?"])
        if voice_steps:
            cmd.extend(["-af", voice_filter])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(output_mp4),
        ]
    )

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur FFmpeg pendant le montage : {res.stderr[-500:]}")

    thumb_cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{min(1.5, final_duration / 3):.2f}",
        "-i",
        str(output_mp4),
        "-vframes",
        "1",
        "-q:v",
        "3",
        str(output_thumb),
    ]
    subprocess.run(thumb_cmd, capture_output=True, text=True, check=False)

    return output_mp4, output_thumb, final_duration
