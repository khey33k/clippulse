import json
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from models import TranscriptSegment


YOUTUBE_PATTERNS = [
    r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/|youtube\.com/live/)([a-zA-Z0-9_-]{11})",
    r"^([a-zA-Z0-9_-]{11})$",
]


def extract_video_id(url: str) -> str:
    for pattern in YOUTUBE_PATTERNS:
        m = re.search(pattern, url.strip())
        if m:
            return m.group(1)
    raise ValueError("Lien YouTube invalide.")


def fetch_video_metadata(youtube_url: str) -> Dict:
    cmd = [
        "yt-dlp",
        "--dump-single-json",
        "--no-playlist",
        "--no-warnings",
        youtube_url,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Impossible de lire la vidéo YouTube : {result.stderr.strip()[:250]}")
    data = json.loads(result.stdout)
    return {
        "id": data.get("id") or extract_video_id(youtube_url),
        "title": data.get("title") or "Vidéo YouTube",
        "channel": data.get("uploader") or data.get("channel") or "YouTube",
        "duration": float(data.get("duration") or 0),
        "thumbnail": data.get("thumbnail")
        or f"https://img.youtube.com/vi/{extract_video_id(youtube_url)}/hqdefault.jpg",
    }


def download_video(youtube_url: str, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(output_dir / "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f",
        "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "--merge-output-format",
        "mp4",
        "--no-playlist",
        "--no-warnings",
        "-o",
        out_template,
        youtube_url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Échec du téléchargement YouTube : {res.stderr.strip()[:300]}")

    video_id = extract_video_id(youtube_url)
    mp4_path = output_dir / f"{video_id}.mp4"
    if mp4_path.exists():
        return mp4_path

    candidates = sorted(output_dir.glob(f"{video_id}.*"), key=lambda p: p.stat().st_size, reverse=True)
    if not candidates:
        raise RuntimeError("Fichier vidéo téléchargé introuvable.")
    return candidates[0]


def _parse_vtt_timestamp(ts: str) -> float:
    parts = ts.replace(",", ".").split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def _parse_vtt(vtt_path: Path) -> List[TranscriptSegment]:
    segments: List[TranscriptSegment] = []
    raw = vtt_path.read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"\n\s*\n", raw)

    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        time_line = next((l for l in lines if "-->" in l), None)
        if not time_line:
            continue
        m = re.search(r"([\d:.]+)\s*-->\s*([\d:.]+)", time_line)
        if not m:
            continue
        start = _parse_vtt_timestamp(m.group(1))
        end = _parse_vtt_timestamp(m.group(2))
        idx = lines.index(time_line)
        text_lines = lines[idx + 1 :]
        clean = re.sub(r"<[^>]+>", "", " ".join(text_lines))
        clean = re.sub(r"\s+", " ", clean).strip()
        if not clean:
            continue
        if segments and segments[-1].text == clean:
            segments[-1].end = max(segments[-1].end, end)
            continue
        segments.append(TranscriptSegment(start=start, end=end, text=clean))

    return segments


def fetch_transcript(youtube_url: str, work_dir: Path, video_duration: float) -> Tuple[List[TranscriptSegment], str]:
    """
    Attempts:
    1) youtube-transcript-api (fast, clean FR/EN captions)
    2) yt-dlp auto/manual VTT subtitle extraction
    3) Evenly spaced fallback markers if the video has no captions at all
    """
    video_id = extract_video_id(youtube_url)

    # 1. Try youtube-transcript-api
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore

        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id, languages=["fr", "fr-FR", "en", "en-US"])
        segs = [
            TranscriptSegment(
                start=float(item.start),
                end=float(item.start + item.duration),
                text=re.sub(r"\s+", " ", item.text).strip(),
            )
            for item in fetched
            if item.text and item.text.strip()
        ]
        if segs:
            return segs, "youtube-transcript-api"
    except Exception:
        pass

    # 2. Try yt-dlp subtitles (manual or auto-generated)
    sub_dir = work_dir / "subs"
    sub_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "yt-dlp",
        "--skip-download",
        "--write-subs",
        "--write-auto-subs",
        "--sub-langs",
        "fr.*,fr,en.*,en",
        "--sub-format",
        "vtt",
        "-o",
        str(sub_dir / "%(id)s.%(ext)s"),
        youtube_url,
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=False)
    vtts = sorted(sub_dir.glob("*.vtt"))
    for vtt in vtts:
        segs = _parse_vtt(vtt)
        if segs:
            return segs, "yt-dlp-vtt"

    # 3. Fallback timeline chunks if video has no speech captions
    total = max(video_duration, 60.0)
    step = 10.0
    fallback: List[TranscriptSegment] = []
    t = 0.0
    while t < total:
        fallback.append(
            TranscriptSegment(
                start=t,
                end=min(total, t + step),
                text="",
            )
        )
        t += step
    return fallback, "timeline-fallback"
