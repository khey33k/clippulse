import re
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

from models import CaptionStyle, FramingMode, MusicPreset, TranscriptSegment
from services.music import prepare_background_music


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
        relevant = [
            s
            for s in segments
            if s.text.strip() and s.end > clip_start and s.start < clip_end
        ]

        for seg in relevant:
            rel_start = max(0.0, (seg.start - clip_start) / pacing_speed)
            rel_end = min(
                (clip_end - clip_start) / pacing_speed,
                (seg.end - clip_start) / pacing_speed,
            )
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
    including attention-grabbing background music + Auto-Ducking sidechain compression.
    """
    raw_duration = max(4.0, end_time - start_time)
    effective_speed = max(1.0, min(1.25, pacing_speed))
    final_duration = round(raw_duration / effective_speed, 2)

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

    music_file: Optional[Path] = prepare_background_music(
        preset=music_preset,
        duration_sec=final_duration,
        add_sfx_hook=add_sfx_hook,
        output_wav=work_dir / f"{output_mp4.stem}_bgm.wav",
        title=clip_title,
        emotion_score=emotion_score,
        pacing_score=pacing_score,
    )

    escaped_ass = _escape_ffmpeg_path(ass_path)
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
    if caption_style != "none" or (add_hook_banner and hook_text.strip()):
        post_steps.append(f"ass='{escaped_ass}'")
    post_steps.append("format=yuv420p")

    video_chain = f"{base_filter};[vbase]{','.join(post_steps)}[vout]"

    # Voice audio prep
    voice_steps: List[str] = []
    if effective_speed > 1.001:
        voice_steps.append(f"atempo={effective_speed:.3f}")
    if enhance_audio:
        voice_steps.append("highpass=f=80")
        voice_steps.append("loudnorm=I=-14:TP=-1.5:LRA=9")
    voice_filter = ",".join(voice_steps) if voice_steps else "anull"

    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_time:.3f}",
        "-t",
        f"{raw_duration:.3f}",
        "-i",
        str(source_video),
    ]

    if music_file is not None and music_file.exists():
        vol = max(0.05, min(0.6, music_volume))
        fade_out_start = max(0.5, final_duration - 0.8)
        cmd.extend(["-stream_loop", "-1", "-t", f"{final_duration:.3f}", "-i", str(music_file)])

        if music_auto_duck:
            # Sidechain ducking: lowers background beat automatically whenever voice speaks
            audio_chain = (
                f"[0:a]{voice_filter},asplit=2[voice_main][voice_sc];"
                f"[1:a]volume={vol:.3f},afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_start:.2f}:d=0.8[bgm_raw];"
                f"[bgm_raw][voice_sc]sidechaincompress=threshold=0.025:ratio=6:attack=18:release=260[bgm_ducked];"
                f"[voice_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        else:
            audio_chain = (
                f"[0:a]{voice_filter}[voice_main];"
                f"[1:a]volume={vol:.3f},afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_start:.2f}:d=0.8[bgm];"
                f"[voice_main][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )

        full_filter = f"{video_chain};{audio_chain}"
        cmd.extend(["-filter_complex", full_filter, "-map", "[vout]", "-map", "[aout]"])
    else:
        cmd.extend(["-filter_complex", video_chain, "-map", "[vout]", "-map", "0:a?"])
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
        raise RuntimeError(f"Erreur FFmpeg pendant le montage : {res.stderr[-400:]}")

    thumb_cmd = [
        "ffmpeg",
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
