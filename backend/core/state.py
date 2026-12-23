"""Shared runtime state, storage paths, clip index persistence, and YouTube source caching."""

import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from fastapi import HTTPException

from models import ClipModel, JobResponse, TranscriptSegment
from services.editor import resolve_ffmpeg_bin
from services.music import ASSETS_MUSIC_DIR
from services.retention_bg import ASSETS_RETENTION_DIR
from services.scheduler import AutoPublishScheduler
from services.security import sanitize_env_value
from services.viral_pack import generate_clip_cover_jpg
from services.youtube import (
    download_video,
    extract_video_id,
    fetch_transcript,
    fetch_video_metadata,
)

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

STORAGE_DIR = BASE_DIR / "storage"
CLIPS_DIR = STORAGE_DIR / "clips"
CLIP_SOURCES_DIR = STORAGE_DIR / "clip_sources"
COVERS_DIR = STORAGE_DIR / "covers"
THUMBS_DIR = STORAGE_DIR / "thumbs"
WORK_DIR = STORAGE_DIR / "work"
CACHE_DIR = STORAGE_DIR / "cache"
CLIPS_INDEX = STORAGE_DIR / "clips_index.json"

for _dir in (
    STORAGE_DIR,
    CLIPS_DIR,
    CLIP_SOURCES_DIR,
    COVERS_DIR,
    THUMBS_DIR,
    WORK_DIR,
    CACHE_DIR,
    ASSETS_MUSIC_DIR,
    ASSETS_RETENTION_DIR,
):
    _dir.mkdir(parents=True, exist_ok=True)

# Clean up orphaned temp work folders left over from previous crashed/restarted runs
for _orphan in list(WORK_DIR.iterdir()):
    try:
        if _orphan.is_dir():
            shutil.rmtree(_orphan, ignore_errors=True)
        else:
            _orphan.unlink(missing_ok=True)
    except Exception:
        pass

JOBS: Dict[str, JobResponse] = {}
JOBS_LOCK = threading.Lock()
INDEX_LOCK = threading.RLock()
ENV_LOCK = threading.Lock()

ALLOWED_MUSIC_PRESETS = (
    "phonk_drive",
    "suspense_story",
    "luxury_trap",
    "hype_electro",
    "lofi_podcast",
)


def validate_clip_id(clip_id: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{3,64}", clip_id or ""):
        raise HTTPException(status_code=400, detail="Identifiant de clip invalide.")
    return clip_id


def _prune_old_jobs_locked(max_jobs: int = 80) -> None:
    if len(JOBS) <= max_jobs:
        return
    removable = [
        jid for jid, job in JOBS.items() if job.status in ("completed", "failed")
    ]
    to_drop = len(JOBS) - max_jobs
    for jid in removable[:to_drop]:
        JOBS.pop(jid, None)


def resolve_clean_cover_source(clip_id: str) -> Optional[Path]:
    """Prefers clean raw source (no baked-in subtitles/banners) for hero cover frames."""
    clean_candidates = [
        CLIP_SOURCES_DIR / f"{clip_id}_clean.mp4",
        CLIP_SOURCES_DIR / f"{clip_id}.mp4",
        CLIPS_DIR / f"{clip_id}.mp4",
    ]
    return next(
        (p for p in clean_candidates if p.exists() and p.stat().st_size > 20000),
        None,
    )


def ensure_clip_cover(
    clip: ClipModel,
    *,
    force: bool = False,
    style: str = "cinema",
    custom_text: Optional[str] = None,
    frame_pct: Optional[float] = None,
) -> Path:
    """Ensures a 1080x1920 vertical miniature JPG exists for the clip."""
    cover_path = COVERS_DIR / f"{clip.id}_cover.jpg"
    if not force and frame_pct is None and cover_path.exists() and cover_path.stat().st_size > 5000:
        return cover_path
    thumb_path = THUMBS_DIR / f"{clip.id}.jpg"
    video_path = resolve_clean_cover_source(clip.id)
    use_fallback_thumb = thumb_path if (video_path is None and thumb_path.exists()) else None
    generate_clip_cover_jpg(
        thumb_path=use_fallback_thumb,
        video_path=video_path,
        title=clip.title,
        hook_text=clip.hook_text,
        watermark_text=clip.watermark_text,
        out_jpg=cover_path,
        montage_mode=clip.montage_mode,
        viral_score=clip.viral_score,
        style=style,
        custom_text=custom_text,
        frame_pct=frame_pct,
    )
    return cover_path


def load_saved_clips() -> List[ClipModel]:
    with INDEX_LOCK:
        if not CLIPS_INDEX.exists():
            return []
        try:
            raw = json.loads(CLIPS_INDEX.read_text(encoding="utf-8"))
            clips: List[ClipModel] = []
            for item in raw:
                c = ClipModel(**item)
                cov = COVERS_DIR / f"{c.id}_cover.jpg"
                if cov.exists() and cov.stat().st_size > 5000:
                    mtime = int(cov.stat().st_mtime)
                    c = c.model_copy(
                        update={"cover_url": f"/media/covers/{c.id}_cover.jpg?v={mtime}"}
                    )
                elif not c.cover_url:
                    c = c.model_copy(
                        update={"cover_url": f"/api/clips/{c.id}/cover"}
                    )
                clips.append(c)
            return clips
        except Exception:
            return []


def save_clips_index(clips: List[ClipModel]) -> None:
    with INDEX_LOCK:
        tmp = CLIPS_INDEX.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps([c.model_dump() for c in clips], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(CLIPS_INDEX)


def append_clips(new_clips: List[ClipModel]) -> None:
    enriched: List[ClipModel] = []
    bust = int(time.time())
    for c in new_clips:
        cov_url = c.cover_url
        try:
            cov_path = ensure_clip_cover(c, force=True)
            if cov_path.exists() and cov_path.stat().st_size > 2000:
                cov_url = f"/media/covers/{c.id}_cover.jpg?v={bust}"
        except Exception:
            cov_url = cov_url or f"/api/clips/{c.id}/cover"
        enriched.append(c.model_copy(update={"cover_url": cov_url}))
    with INDEX_LOCK:
        existing = load_saved_clips()
        save_clips_index(enriched + existing)


def register_job(job_id: str, job: JobResponse) -> None:
    with JOBS_LOCK:
        JOBS[job_id] = job
        _prune_old_jobs_locked()


def update_job(job_id: str, **kwargs) -> None:
    with JOBS_LOCK:
        current = JOBS.get(job_id)
        if current is None:
            return
        JOBS[job_id] = current.model_copy(update=kwargs)
        _prune_old_jobs_locked()


def get_job_by_id(job_id: str) -> Optional[JobResponse]:
    with JOBS_LOCK:
        return JOBS.get(job_id)


def has_active_jobs() -> bool:
    with JOBS_LOCK:
        return any(
            j.status not in ("completed", "failed") for j in JOBS.values()
        )


def write_env_key(env_name: str, value: str) -> None:
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", env_name or ""):
        raise ValueError("Nom de variable invalide.")
    value = sanitize_env_value(value)
    with ENV_LOCK:
        env_path = BASE_DIR / ".env"
        lines = (
            env_path.read_text(encoding="utf-8").splitlines()
            if env_path.exists()
            else []
        )
        updated = False
        new_lines: List[str] = []
        for line in lines:
            if line.strip().startswith(f"{env_name}="):
                new_lines.append(f"{env_name}={value}")
                updated = True
            else:
                new_lines.append(line)
        if not updated:
            new_lines.append(f"{env_name}={value}")
        tmp_env = env_path.with_suffix(".env.tmp")
        tmp_env.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        try:
            tmp_env.chmod(0o600)
        except OSError:
            pass
        tmp_env.replace(env_path)


SCHEDULER = AutoPublishScheduler(
    storage_dir=STORAGE_DIR,
    clips_dir=CLIPS_DIR,
    get_clips_fn=load_saved_clips,
    write_env_fn=write_env_key,
)
SCHEDULER.start_background_loop()


def dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def is_complete_av_file(video_path: Path) -> bool:
    """Verifies a cached video file is not a partial DASH stream and has both video + audio."""
    if not video_path.exists() or video_path.stat().st_size < 50000:
        return False
    if re.search(r"\.f\d+\.", video_path.name) or ".part" in video_path.name:
        return False
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return True
    try:
        res = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except subprocess.TimeoutExpired:
        return False
    types = {ln.strip() for ln in res.stdout.splitlines() if ln.strip()}
    return "video" in types and "audio" in types


def ensure_cached_source(
    youtube_url: str,
    fallback_work_dir: Path,
    protected_vids: Optional[set] = None,
) -> Tuple[Path, List[TranscriptSegment], Dict]:
    vid = extract_video_id(youtube_url)
    vcache = CACHE_DIR / vid
    vcache.mkdir(parents=True, exist_ok=True)

    meta_file = vcache / "meta.json"
    transcript_file = vcache / "transcript.json"

    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    else:
        meta = fetch_video_metadata(youtube_url)
        meta_file.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    # Purge any broken/partial DASH fragments (.f399.mp4, .part, etc.) from interrupted runs
    for f in list(vcache.glob(f"{vid}.*")):
        if re.search(r"\.f\d+\.", f.name) or ".part" in f.name or ".ytdl" in f.name:
            f.unlink(missing_ok=True)

    cached_videos = sorted(
        vcache.glob(f"{vid}.*"), key=lambda p: p.stat().st_size, reverse=True
    )
    cached_videos = [
        p
        for p in cached_videos
        if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
        and is_complete_av_file(p)
    ]
    if cached_videos:
        source_video = cached_videos[0]
    else:
        source_video = download_video(
            youtube_url, vcache, duration_hint=float(meta.get("duration") or 0)
        )

    segments: List[TranscriptSegment] = []
    if transcript_file.exists():
        raw_segs = json.loads(transcript_file.read_text(encoding="utf-8"))
        segments = [TranscriptSegment(**s) for s in raw_segs]
    if not any(s.text.strip() for s in segments):
        fresh_segs, _ = fetch_transcript(
            youtube_url, fallback_work_dir, meta.get("duration", 0)
        )
        if any(s.text.strip() for s in fresh_segs) or not segments:
            segments = fresh_segs
            transcript_file.write_text(
                json.dumps([s.model_dump() for s in segments], ensure_ascii=False),
                encoding="utf-8",
            )

    keep_set = set(protected_vids or set())
    keep_set.add(vid)
    all_caches = sorted(
        [p for p in CACHE_DIR.iterdir() if p.is_dir()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for stale in all_caches[max(4, len(keep_set)) :]:
        if stale.name not in keep_set:
            shutil.rmtree(stale, ignore_errors=True)

    return source_video, segments, meta


def save_clip_source_assets(
    clip_id: str,
    src_video: Path,
    slice_start: float,
    slice_end: float,
    segments: List[TranscriptSegment],
    is_already_sliced: bool = False,
) -> None:
    """
    Saves a compact raw source slice (storage/clip_sources/<clip_id>.mp4) + clip subtitles
    (.json) so Re-monter / Éditer works 100% OFFLINE in 3 seconds even after wiping the
    YouTube cache.
    """
    try:
        CLIP_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
        out_slice = CLIP_SOURCES_DIR / f"{clip_id}.mp4"
        out_subs = CLIP_SOURCES_DIR / f"{clip_id}.json"

        clip_segs: List[Dict] = []
        for s in segments:
            if s.end <= slice_start - 0.5 or s.start >= slice_end + 0.5:
                continue
            clip_segs.append(
                {
                    "start": round(max(0.0, s.start - slice_start), 3),
                    "end": round(max(0.1, s.end - slice_start), 3),
                    "text": s.text,
                }
            )
        out_subs.write_text(json.dumps(clip_segs, ensure_ascii=False), encoding="utf-8")

        if is_already_sliced and src_video.exists():
            shutil.copy2(src_video, out_slice)
        elif src_video.exists():
            ffmpeg_bin = resolve_ffmpeg_bin()
            pad_s = max(0.0, slice_start)
            dur = max(4.0, slice_end - pad_s)
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{pad_s:.3f}",
                    "-t",
                    f"{dur:.3f}",
                    "-i",
                    str(src_video),
                    "-c",
                    "copy",
                    str(out_slice),
                ],
                capture_output=True,
                check=False,
                timeout=60,
            )
    except Exception:
        pass


def ensure_meta_and_transcript(
    youtube_url: str, fallback_work_dir: Path
) -> Tuple[str, Path, List[TranscriptSegment], Dict]:
    vid = extract_video_id(youtube_url)
    vcache = CACHE_DIR / vid
    vcache.mkdir(parents=True, exist_ok=True)

    meta_file = vcache / "meta.json"
    transcript_file = vcache / "transcript.json"

    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    else:
        meta = fetch_video_metadata(youtube_url)
        meta_file.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    segments: List[TranscriptSegment] = []
    if transcript_file.exists():
        raw_segs = json.loads(transcript_file.read_text(encoding="utf-8"))
        segments = [TranscriptSegment(**s) for s in raw_segs]
    if not any(s.text.strip() for s in segments):
        fresh_segs, _ = fetch_transcript(
            youtube_url, fallback_work_dir, meta.get("duration", 0)
        )
        if any(s.text.strip() for s in fresh_segs) or not segments:
            segments = fresh_segs
            transcript_file.write_text(
                json.dumps([s.model_dump() for s in segments], ensure_ascii=False),
                encoding="utf-8",
            )
    return vid, vcache, segments, meta
