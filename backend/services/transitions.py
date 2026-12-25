import os
import subprocess
from pathlib import Path
from typing import List, Tuple

from services.editor import ffmpeg_supports_videotoolbox, resolve_ffmpeg_bin

DYNAMIC_TRANSITIONS = [
    "zoomin",
    "smoothleft",
    "fadewhite",
    "wipeleft",
    "smoothright",
    "radial",
]

BREAKDOWN_TRANSITIONS = [
    "fadewhite",
    "zoomin",
    "smoothleft",
    "wiperight",
]


def stitch_clips_with_transitions(
    clip_paths: List[Path],
    clip_durations: List[float],
    out_mp4: Path,
    transition_dur: float = 0.22,
    style: str = "dynamic",
) -> Tuple[Path, List[float]]:
    """
    Stitches multiple 30fps video segments using real FFmpeg xfade cinema transitions
    (zoom-in, whip/smooth slide, flash white, wipe, radial) while keeping 100% EXACT
    timeline sync with the voiceover & karaoke subtitles!

    How exact sync is preserved:
    - Each clip i (except the last) is cleanly extended by +transition_dur using tpad clone.
    - xfade starts at offset = sum(clip_durations[:i+1]).
    - Therefore clip i+1 starts transitioning at EXACTLY its voiceover timestamp, and total
      duration remains identical to sum(clip_durations)!

    Returns (out_mp4, transition_timestamps) so caller can fire synced whoosh/boom SFX!
    """
    if not clip_paths:
        raise RuntimeError("Aucun clip à assembler.")

    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"

    if len(clip_paths) == 1:
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(clip_paths[0]), "-c", "copy", str(out_mp4)],
            check=True,
            capture_output=True,
            timeout=45,
        )
        return out_mp4, []

    palette = BREAKDOWN_TRANSITIONS if style == "breakdown" else DYNAMIC_TRANSITIONS
    td = max(0.12, min(0.35, transition_dur))

    cmd = [ffmpeg_bin, "-y"]
    for p in clip_paths:
        cmd.extend(["-i", str(p)])

    filter_parts: List[str] = []
    # Normalize fps/timebase and pad tail by +td on all clips except last so offsets stay locked
    for i, dur in enumerate(clip_durations):
        pad_extra = td + 0.04 if i < len(clip_paths) - 1 else 0.0
        target_len = dur + pad_extra
        filter_parts.append(
            f"[{i}:v]fps=30,format=yuv420p,settb=AVTB,tpad=stop_mode=clone:stop_duration={pad_extra + 0.25:.3f},"
            f"trim=duration={target_len:.3f},setpts=PTS-STARTPTS[v{i}]"
        )

    transition_timestamps: List[float] = []
    cum_offset = 0.0
    prev_label = "v0"

    for i in range(1, len(clip_paths)):
        cum_offset += clip_durations[i - 1]
        transition_timestamps.append(round(cum_offset, 3))
        tr_name = palette[(i - 1) % len(palette)]
        out_label = f"xf{i}" if i < len(clip_paths) - 1 else "vout"
        filter_parts.append(
            f"[{prev_label}][v{i}]xfade=transition={tr_name}:duration={td:.3f}:offset={cum_offset:.3f}[{out_label}]"
        )
        prev_label = out_label

    if not low_mem and ffmpeg_supports_videotoolbox():
        v_enc = ["-c:v", "h264_videotoolbox", "-b:v", "5500k", "-allow_sw", "1"]
    else:
        v_enc = [
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "21",
        ]

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-an",
            *v_enc,
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ]
    )

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=240)
        if res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 10000:
            return out_mp4, transition_timestamps
    except subprocess.TimeoutExpired:
        pass

    # Graceful concat fallback if xfade ever fails on exotic dimensions
    v_list = out_mp4.parent / f"{out_mp4.stem}_concat.txt"
    v_list.write_text(
        "\n".join(
            f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'"
            for p in clip_paths
        )
        + "\n",
        encoding="utf-8",
    )
    subprocess.run(
        [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(v_list), "-c", "copy", str(out_mp4)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return out_mp4, transition_timestamps
