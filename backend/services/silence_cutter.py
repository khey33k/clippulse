import os
import re
import subprocess
from pathlib import Path
from typing import List, Tuple

from models import TranscriptSegment
from services.editor import resolve_ffmpeg_bin


def _detect_silences(
    video_path: Path,
    noise_db: str = "-32dB",
    min_silence_sec: float = 0.48,
) -> List[Tuple[float, float]]:
    ffmpeg_bin = resolve_ffmpeg_bin()
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-i",
                str(video_path),
                "-af",
                f"silencedetect=noise={noise_db}:d={min_silence_sec:.2f}",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=45,
        )
    except subprocess.TimeoutExpired:
        return []
    silences: List[Tuple[float, float]] = []
    cur_start: float = -1.0
    for line in res.stderr.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        me = re.search(r"silence_end:\s*([0-9.]+)", line)
        if me and cur_start >= 0.0:
            end_val = float(me.group(1))
            if end_val > cur_start:
                silences.append((cur_start, end_val))
            cur_start = -1.0
    return silences


def _probe_duration(video_path: Path) -> float:
    ffmpeg_bin = resolve_ffmpeg_bin()
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-i", str(video_path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except subprocess.TimeoutExpired:
        return 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr)
    if not m:
        return 0.0
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def remap_segments_after_jumpcuts(
    segments: List[TranscriptSegment],
    keep_ranges: List[Tuple[float, float]],
    clip_start: float,
) -> List[TranscriptSegment]:
    """
    Remaps original source transcript timestamps into the new jump-cut timeline
    so karaoke subtitles stay 100% locked to the spoken words after dead air is cut!
    """
    if not keep_ranges:
        return segments

    # Pre-compute cumulative new start offset for each kept interval
    offsets: List[Tuple[float, float, float]] = []  # (orig_rel_s, orig_rel_e, new_s)
    cursor = 0.0
    for ks, ke in keep_ranges:
        offsets.append((ks, ke, cursor))
        cursor += max(0.0, ke - ks)

    def map_time(orig_rel: float) -> float:
        for ks, ke, new_s in offsets:
            if orig_rel < ks:
                return new_s
            if ks <= orig_rel <= ke:
                return new_s + (orig_rel - ks)
        return cursor

    remapped: List[TranscriptSegment] = []
    for seg in segments:
        rel_s = seg.start - clip_start
        rel_e = seg.end - clip_start
        if rel_e <= 0.0:
            continue
        ns = map_time(max(0.0, rel_s))
        ne = map_time(max(0.0, rel_e))
        if ne - ns >= 0.08:
            remapped.append(
                TranscriptSegment(
                    start=round(clip_start + ns, 3),
                    end=round(clip_start + ne, 3),
                    text=seg.text,
                )
            )
    return remapped


def apply_jump_cuts_to_clip(
    source_video: Path,
    clip_start: float,
    clip_end: float,
    segments: List[TranscriptSegment],
    work_dir: Path,
    out_mp4: Path,
) -> Tuple[Path, float, List[TranscriptSegment], List[float]]:
    """
    Extracts [clip_start, clip_end], detects dead silence pauses (>0.48s), trims them
    with a natural 0.11s breath buffer, adds subtle alternating punch-in zooms on jump
    cuts (OpusClip/CapCut Pro retention style), and remaps subtitle timestamps!

    Returns (result_video_path, new_duration, remapped_segments, cut_timestamps).
    If too little silence exists (<1.2s total), returns the clean extracted clip untouched.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    raw_seg = work_dir / f"{out_mp4.stem}_raw.mp4"
    dur = max(1.0, clip_end - clip_start)

    extract_res = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{clip_start:.3f}",
            "-t",
            f"{dur:.3f}",
            "-i",
            str(source_video),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(raw_seg),
        ],
        check=False,
        capture_output=True,
        timeout=120,
    )
    if extract_res.returncode != 0 or not raw_seg.exists() or raw_seg.stat().st_size < 10000:
        raw_seg.unlink(missing_ok=True)
        return source_video, 0.0, segments, []

    real_dur = _probe_duration(raw_seg)
    if real_dur < 2.0:
        raw_seg.unlink(missing_ok=True)
        return source_video, 0.0, segments, []
    silences = _detect_silences(raw_seg, noise_db="-32dB", min_silence_sec=0.48)
    if not silences:
        return raw_seg, real_dur, segments, []

    # Build kept speech intervals with natural 0.11s breath margin on both sides
    breath = 0.11
    keep_ranges: List[Tuple[float, float]] = []
    cur = 0.0
    for s_start, s_end in silences:
        cut_s = s_start + breath
        cut_e = s_end - breath
        if cut_e - cut_s >= 0.28 and cut_s > cur + 0.15:
            keep_ranges.append((round(cur, 3), round(cut_s, 3)))
            cur = cut_e
    if real_dur - cur > 0.15:
        keep_ranges.append((round(cur, 3), round(real_dur, 3)))

    kept_total = sum(e - s for s, e in keep_ranges)
    removed_total = real_dur - kept_total

    # Only apply jump-cuts if meaningful dead air is saved (>= 1.2s) and speech isn't over-cut
    if len(keep_ranges) < 2 or removed_total < 1.2 or kept_total < real_dur * 0.58:
        return raw_seg, real_dur, segments, []

    # Cap at 14 speech chunks by merging smallest gaps if needed
    if len(keep_ranges) > 14:
        keep_ranges = keep_ranges[:13] + [(keep_ranges[13][0], keep_ranges[-1][1])]
        kept_total = sum(e - s for s, e in keep_ranges)

    # Render trimmed segments with subtle alternating punch-in zoom (1.00 vs 1.07) for viral pacing!
    filter_parts: List[str] = []
    concat_inputs: List[str] = []
    cut_timestamps: List[float] = []
    acc_t = 0.0

    for i, (ks, ke) in enumerate(keep_ranges):
        if i > 0:
            cut_timestamps.append(round(acc_t, 3))
        acc_t += ke - ks
        # Every odd jump-cut punches in subtly 6.5% -> classic CapCut retention reset!
        zoom_f = (
            "scale=iw*1.065:ih*1.065,crop=iw/1.065:ih/1.065,"
            if (i % 2 == 1)
            else ""
        )
        filter_parts.append(
            f"[0:v]trim=start={ks:.3f}:end={ke:.3f},setpts=PTS-STARTPTS,{zoom_f}fps=30[v{i}]"
        )
        filter_parts.append(
            f"[0:a]atrim=start={ks:.3f}:end={ke:.3f},asetpts=PTS-STARTPTS[a{i}]"
        )
        concat_inputs.append(f"[v{i}][a{i}]")

    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={len(keep_ranges)}:v=1:a=1[vout][aout]"
    )

    res = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-i",
            str(raw_seg),
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )

    if res.returncode != 0 or not out_mp4.exists() or out_mp4.stat().st_size < 10000:
        out_mp4.unlink(missing_ok=True)
        return raw_seg, real_dur, segments, []

    raw_seg.unlink(missing_ok=True)
    remapped = remap_segments_after_jumpcuts(segments, keep_ranges, clip_start)
    return out_mp4, round(kept_total, 3), remapped, cut_timestamps
