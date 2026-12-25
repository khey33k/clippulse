import html
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple

from models import TranscriptSegment
from services.security import canonical_youtube_url, parse_youtube_video_id


def extract_video_id(url: str) -> str:
    vid = parse_youtube_video_id(url)
    if not vid:
        raise ValueError("Lien YouTube invalide.")
    return vid


def _ytdlp_js_args() -> List[str]:
    args: List[str] = []
    for runtime, paths in (
        ("deno", ("/opt/homebrew/bin/deno", "/usr/local/bin/deno")),
        ("node", ("/opt/homebrew/bin/node", "/usr/local/bin/node")),
    ):
        for p in paths:
            if Path(p).exists():
                args.extend(["--js-runtimes", f"{runtime}:{p}"])
                break
    if args:
        args.extend(["--remote-components", "ejs:github"])
    return args


def _ytdlp_client_profiles() -> List[Tuple[List[str], List[str]]]:
    """
    Ordered (cookie_args, extractor_args) fallback profiles for yt-dlp.
    Excludes `visionos` by default because yt-dlp's authenticated `c=VISIONOS`
    streams routinely return HTTP 403 Forbidden on ffmpeg/range fetches.
    Falls back to cookieless and web_safari clients automatically on 403.
    """
    cookie_args = _ytdlp_cookie_args()
    profiles: List[Tuple[List[str], List[str]]] = []
    if cookie_args:
        profiles.append(
            (cookie_args, ["--extractor-args", "youtube:player_client=default,-visionos"])
        )
    profiles.append(
        ([], ["--extractor-args", "youtube:player_client=default,-visionos"])
    )
    if cookie_args:
        profiles.append(
            (cookie_args, ["--extractor-args", "youtube:player_client=web_safari,web"])
        )
    profiles.append(
        ([], ["--extractor-args", "youtube:player_client=web_safari,web"])
    )
    return profiles


def _is_retryable_ytdlp_error(stderr: str) -> bool:
    low = (stderr or "").lower()
    return any(
        needle in low
        for needle in (
            "403",
            "forbidden",
            "ffmpeg exited",
            "unable to download",
            "requested format is not available",
            "sign in to confirm",
            "not a bot",
            "fragment",
            "http error",
        )
    )


def _ytdlp_cookie_args() -> List[str]:
    """
    Official opt-in yt-dlp authentication:
    1. User-uploaded cookies.txt (works with ANY browser & zero macOS permission issues!)
    2. Or user-selected local browser session (Safari/Chrome/Brave/Firefox)
    """
    cookies_txt = Path(__file__).resolve().parent.parent / "storage" / "youtube_cookies.txt"
    if cookies_txt.exists() and cookies_txt.stat().st_size > 100:
        return ["--cookies", str(cookies_txt)]
    browser = os.getenv("YTDLP_COOKIES_BROWSER", "").strip().lower()
    if browser in ("safari", "chrome", "brave", "firefox", "edge", "chromium"):
        return ["--cookies-from-browser", browser]
    return []


def _friendly_ytdlp_error(stderr: str, prefix: str) -> str:
    low = stderr.lower()
    if "could not find" in low and "cookies database" in low:
        return (
            f"{prefix} : ce navigateur n'est pas installé sur ton Mac. "
            "Va dans « Moteur & App → Session YouTube » et choisis « Safari » ou clique sur « Importer cookies.txt »."
        )
    if "operation not permitted" in low and "safari" in low:
        return (
            f"{prefix} : macOS protège les cookies Safari. "
            "Dans « Moteur & App → Session YouTube », clique sur « Importer cookies.txt » (méthode la plus simple, 0 blocage)."
        )
    if "sign in to confirm" in low or "not a bot" in low:
        return (
            f"{prefix} : YouTube demande une confirmation de compte sur cette vidéo. "
            "Va dans « Moteur & App → Session YouTube » pour importer ton fichier cookies.txt ou choisir ton navigateur connecté."
        )
    if "403" in low or "forbidden" in low:
        return (
            f"{prefix} : YouTube a refusé le flux vidéo (HTTP 403) malgré les tentatives de secours. "
            "Réessaie dans quelques secondes ou actualise ton fichier cookies.txt dans « Moteur & App → Session YouTube »."
        )
    return f"{prefix} : {stderr.strip()[:280]}"


def fetch_video_metadata(youtube_url: str) -> Dict:
    canonical = canonical_youtube_url(youtube_url)
    last_stderr = ""
    data = None
    for cookie_args, client_args in _ytdlp_client_profiles()[:2]:
        cmd = [
            "yt-dlp",
            *_ytdlp_js_args(),
            *cookie_args,
            *client_args,
            "--dump-single-json",
            "--no-playlist",
            "--no-warnings",
            "--",
            canonical,
        ]
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, check=False, timeout=35
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(
                "Délai dépassé lors de la lecture YouTube (vérifie ta connexion ou la session YouTube)."
            )
        if result.returncode == 0:
            try:
                data = json.loads(result.stdout)
                break
            except json.JSONDecodeError:
                last_stderr = "Réponse YouTube invalide ou tronquée."
                continue
        last_stderr = result.stderr
        if not _is_retryable_ytdlp_error(last_stderr):
            break

    if data is None:
        raise RuntimeError(
            _friendly_ytdlp_error(last_stderr, "Impossible de lire la vidéo YouTube")
        )
    raw_chapters = data.get("chapters") or []
    chapters = [
        {
            "title": str(ch.get("title") or "").strip(),
            "start_time": float(ch.get("start_time") or 0.0),
            "end_time": float(ch.get("end_time") or 0.0),
        }
        for ch in raw_chapters
        if isinstance(ch, dict) and ch.get("end_time") is not None
    ]
    return {
        "id": data.get("id") or extract_video_id(youtube_url),
        "title": data.get("title") or "Vidéo YouTube",
        "channel": data.get("uploader") or data.get("channel") or "YouTube",
        "duration": float(data.get("duration") or 0),
        "thumbnail": data.get("thumbnail")
        or f"https://img.youtube.com/vi/{extract_video_id(youtube_url)}/hqdefault.jpg",
        "chapters": chapters,
        "upload_date": str(data.get("upload_date") or ""),
    }


def download_video_section(
    youtube_url: str,
    start_sec: float,
    end_sec: float,
    out_mp4: Path,
    max_height: int = 720,
) -> Path:
    """
    Surgical fast download for long podcasts (e.g. 2h LEGEND interview):
    Downloads ONLY [start_sec, end_sec] (~5-12 MB in ~5-8s) instead of a 500 MB full video!
    Automatically retries across yt-dlp client profiles if YouTube returns HTTP 403.
    """
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    s0 = max(0.0, float(start_sec))
    e0 = max(s0 + 5.0, float(end_sec))
    fmt = lambda sec: f"{int(sec // 3600):02d}:{int((sec % 3600) // 60):02d}:{sec % 60:05.2f}"
    ffmpeg_loc = "/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").exists() else "ffmpeg"
    canonical = canonical_youtube_url(youtube_url)

    last_stderr = ""
    for cookie_args, client_args in _ytdlp_client_profiles():
        out_mp4.unlink(missing_ok=True)
        for stale in list(out_mp4.parent.glob(f"{out_mp4.stem}.*")):
            if stale != out_mp4 and (".part" in stale.name or ".ytdl" in stale.name or re.search(r"\.f\d+\.", stale.name)):
                stale.unlink(missing_ok=True)

        cmd = [
            "yt-dlp",
            *_ytdlp_js_args(),
            *cookie_args,
            *client_args,
            "--ffmpeg-location",
            ffmpeg_loc,
            "--download-sections",
            f"*{fmt(s0)}-{fmt(e0)}",
            "--force-keyframes-at-cuts",
            "-f",
            (
                f"bestvideo[height<={max_height}][vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/"
                f"best[height<={max_height}][ext=mp4]/b"
            ),
            "--merge-output-format",
            "mp4",
            "--no-playlist",
            "--no-warnings",
            "-o",
            str(out_mp4),
            "--",
            canonical,
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
        except subprocess.TimeoutExpired:
            out_mp4.unlink(missing_ok=True)
            raise RuntimeError("Délai dépassé pendant la découpe chirurgicale YouTube.")
        if res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size >= 25000:
            return out_mp4
        last_stderr = res.stderr
        out_mp4.unlink(missing_ok=True)
        if not _is_retryable_ytdlp_error(last_stderr):
            break

    raise RuntimeError(
        _friendly_ytdlp_error(last_stderr, "Échec de la découpe chirurgicale YouTube")
    )


def download_video(
    youtube_url: str, output_dir: Path, duration_hint: float = 0.0
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    video_id = extract_video_id(youtube_url)
    canonical = canonical_youtube_url(youtube_url)

    def _cleanup_partials() -> None:
        for stale in list(output_dir.glob(f"{video_id}.*")):
            if re.search(r"\.f\d+\.", stale.name) or ".part" in stale.name or ".ytdl" in stale.name:
                stale.unlink(missing_ok=True)

    _cleanup_partials()

    out_template = str(output_dir / "%(id)s.%(ext)s")
    max_h = 720 if (os.getenv("LOW_MEMORY_MODE") == "1" or duration_hint > 1200) else 1080
    ffmpeg_loc = "/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").exists() else "ffmpeg"

    last_stderr = ""
    succeeded = False
    for cookie_args, client_args in _ytdlp_client_profiles():
        _cleanup_partials()
        cmd = [
            "yt-dlp",
            *_ytdlp_js_args(),
            *cookie_args,
            *client_args,
            "--ffmpeg-location",
            ffmpeg_loc,
            "-f",
            (
                f"bestvideo[height<={max_h}][vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={max_h}][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={max_h}]+bestaudio/"
                f"best[height<={max_h}][ext=mp4]/b"
            ),
            "--merge-output-format",
            "mp4",
            "--no-playlist",
            "--no-warnings",
            "-o",
            out_template,
            "--",
            canonical,
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=360)
        except subprocess.TimeoutExpired:
            _cleanup_partials()
            raise RuntimeError("Téléchargement YouTube trop long (timeout 6 min). Essaie une vidéo plus courte.")
        if res.returncode == 0:
            succeeded = True
            break
        last_stderr = res.stderr
        _cleanup_partials()
        if not _is_retryable_ytdlp_error(last_stderr):
            break

    if not succeeded:
        raise RuntimeError(
            _friendly_ytdlp_error(last_stderr, "Échec du téléchargement YouTube")
        )

    mp4_path = output_dir / f"{video_id}.mp4"
    if mp4_path.exists():
        return mp4_path

    candidates = sorted(
        [
            p
            for p in output_dir.glob(f"{video_id}.*")
            if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
            and not re.search(r"\.f\d+\.", p.name)
            and ".part" not in p.name
        ],
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if not candidates:
        raise RuntimeError("Fichier vidéo téléchargé introuvable.")
    return candidates[0]


def _clean_caption_text(raw: str) -> str:
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    # Remove YouTube non-speech cues like [Musique], [Applaudissements], (Rires)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_transcript_segments(
    segments: List[TranscriptSegment],
) -> List[TranscriptSegment]:
    """
    Cleans text, removes VTT rolling duplicates, and strictly clamps timestamps so
    NO two transcript segments can ever overlap in time.
    """
    cleaned: List[TranscriptSegment] = []
    for seg in sorted(segments, key=lambda s: (s.start, s.end)):
        text = _clean_caption_text(seg.text)
        if not text:
            continue
        start = max(0.0, float(seg.start))
        end = max(start + 0.15, float(seg.end))

        # Deduplicate rolling VTT lines where current text repeats the previous cue
        if cleaned:
            prev_text = cleaned[-1].text
            if text == prev_text:
                cleaned[-1].end = max(cleaned[-1].end, end)
                continue
            if text.startswith(prev_text + " "):
                text = text[len(prev_text) :].strip()
                if not text:
                    continue

        cleaned.append(TranscriptSegment(start=start, end=end, text=text))

    # Strictly clamp each segment's end so it NEVER overlaps the next segment's start
    for i in range(len(cleaned) - 1):
        next_start = cleaned[i + 1].start
        if cleaned[i].end > next_start:
            cleaned[i].end = max(cleaned[i].start + 0.08, next_start - 0.01)

    return [s for s in cleaned if s.end > s.start + 0.05]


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
        clean = _clean_caption_text(" ".join(text_lines))
        if not clean:
            continue
        segments.append(TranscriptSegment(start=start, end=end, text=clean))

    return normalize_transcript_segments(segments)


def fetch_transcript(
    youtube_url: str, work_dir: Path, video_duration: float
) -> Tuple[List[TranscriptSegment], str]:
    video_id = extract_video_id(youtube_url)

    # 1. Try youtube-transcript-api (normalized so timestamps NEVER overlap)
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore

        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id, languages=["fr", "fr-FR", "en", "en-US"])
        segs = [
            TranscriptSegment(
                start=float(item.start),
                end=float(item.start + item.duration),
                text=str(item.text),
            )
            for item in fetched
            if item.text and str(item.text).strip()
        ]
        normalized = normalize_transcript_segments(segs)
        if normalized:
            return normalized, "youtube-transcript-api"
    except Exception:
        pass

    # 2. Try yt-dlp subtitles (isolated per video_id to prevent multi-video cross-contamination)
    sub_dir = work_dir / f"subs_{video_id}"
    sub_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "yt-dlp",
        *_ytdlp_js_args(),
        *_ytdlp_cookie_args(),
        "--extractor-args",
        "youtube:player_client=default,-visionos",
        "--skip-download",
        "--no-playlist",
        "--no-warnings",
        "--write-subs",
        "--write-auto-subs",
        "--sub-langs",
        "fr.*,fr,en.*,en",
        "--sub-format",
        "vtt",
        "-o",
        str(sub_dir / "%(id)s.%(ext)s"),
        "--",
        canonical_youtube_url(youtube_url),
    ]
    try:
        subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=45)
    except subprocess.TimeoutExpired:
        pass
    vtts = sorted(sub_dir.glob(f"{video_id}*.vtt"))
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


def download_youtube_audio(
    youtube_url: str, output_wav: Path, max_seconds: int = 150
) -> Path:
    """
    Fast audio-only YouTube extractor (for TikTok Edit/Core custom soundtracks/instrumentals).
    Safely validates the canonical YouTube URL, downloads bestaudio, and outputs 44.1kHz stereo WAV.
    """
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = output_wav.parent / f"yt_aud_{output_wav.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_loc = "/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").exists() else "ffmpeg"

    try:
        canonical = canonical_youtube_url(youtube_url)
        last_stderr = ""
        candidates: List[Path] = []
        for cookie_args, client_args in _ytdlp_client_profiles():
            for stale in list(tmp_dir.iterdir()):
                if stale.is_file():
                    stale.unlink(missing_ok=True)
            cmd = [
                "yt-dlp",
                *_ytdlp_js_args(),
                *cookie_args,
                *client_args,
                "--ffmpeg-location",
                ffmpeg_loc,
                "-f",
                "bestaudio[ext=m4a]/bestaudio/best",
                "--no-playlist",
                "--no-warnings",
                "-o",
                str(tmp_dir / "track.%(ext)s"),
                "--",
                canonical,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
            if res.returncode == 0:
                candidates = sorted(
                    [p for p in tmp_dir.iterdir() if p.is_file() and p.stat().st_size > 4000 and ".part" not in p.name],
                    key=lambda p: p.stat().st_size,
                    reverse=True,
                )
                if candidates:
                    break
            last_stderr = res.stderr
            if not _is_retryable_ytdlp_error(last_stderr):
                break

        if not candidates:
            if last_stderr:
                raise RuntimeError(
                    _friendly_ytdlp_error(last_stderr, "Impossible de récupérer l'audio YouTube")
                )
            raise RuntimeError("Piste audio YouTube introuvable.")

        conv = subprocess.run(
            [
                ffmpeg_loc,
                "-y",
                "-t",
                str(max(30, int(max_seconds))),
                "-i",
                str(candidates[0]),
                "-vn",
                "-ac",
                "2",
                "-ar",
                "44100",
                "-f",
                "wav",
                str(output_wav),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        if conv.returncode != 0 or not output_wav.exists() or output_wav.stat().st_size < 16000:
            raise RuntimeError("Conversion WAV de la piste audio YouTube échouée.")
        return output_wav
    finally:
        import shutil as _shutil

        _shutil.rmtree(tmp_dir, ignore_errors=True)
