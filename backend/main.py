import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from models import (
    AutoQueueRequest,
    ClipModel,
    CreateEditCoreRequest,
    CreateJobRequest,
    CreateMoraleJobRequest,
    CreateMusicBreakdownRequest,
    CreateSeriesJobRequest,
    CreateStoryJobRequest,
    EditClipRequest,
    JobResponse,
    ScheduleClipRequest,
    ScoreBreakdown,
    TranscriptSegment,
    UpdatePublishConfigRequest,
    UpdateScheduleRequest,
)
from services.analyzer import detect_viral_scenes, get_active_ai_provider
from services.core_editor import (
    CUSTOM_CORE_STEM,
    get_custom_core_audio_path,
    render_edit_core_video,
    select_core_moments,
)
from services.editor import render_tiktok_clip, resolve_ffmpeg_bin
from services.motion_explainer import (
    generate_morale_ideas,
    generate_morale_script,
    render_motion_explainer_video,
)
from services.music import ASSETS_MUSIC_DIR
from services.music_breakdown import (
    analyze_music_video_with_vision,
    extract_music_video_keyframes,
    render_music_breakdown_video,
)
from services.security import read_upload_limited, sanitize_env_value
from services.retention_bg import (
    ASSETS_RETENTION_DIR,
    get_custom_retention_path,
    resolve_retention_bg_video,
)
from services.scheduler import AutoPublishScheduler, parse_paris_dt
from services.story_engine import (
    generate_story_ideas,
    generate_story_script,
    render_animated_story_video,
)
from services.trends import discover_viral_videos
from services.viral_pack import (
    detect_lan_ip,
    generate_ab_hooks,
    generate_clip_cover_jpg,
    generate_qr_png_bytes,
    generate_series_episodes,
)
from services.youtube import (
    download_video,
    download_video_section,
    extract_video_id,
    fetch_transcript,
    fetch_video_metadata,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
CLIPS_DIR = STORAGE_DIR / "clips"
CLIP_SOURCES_DIR = STORAGE_DIR / "clip_sources"
COVERS_DIR = STORAGE_DIR / "covers"
THUMBS_DIR = STORAGE_DIR / "thumbs"
WORK_DIR = STORAGE_DIR / "work"
CACHE_DIR = STORAGE_DIR / "cache"
CLIPS_INDEX = STORAGE_DIR / "clips_index.json"

for d in (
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
    d.mkdir(parents=True, exist_ok=True)

# Clean up orphaned temp work folders left over from previous crashed/restarted runs
for _orphan in list(WORK_DIR.iterdir()):
    try:
        if _orphan.is_dir():
            shutil.rmtree(_orphan, ignore_errors=True)
        else:
            _orphan.unlink(missing_ok=True)
    except Exception:
        pass

app = FastAPI(title="ClipPulse Video Engine API", version="3.0.0")

allowed_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Jeton d'API optionnel : si CLIPPULSE_API_TOKEN est défini (recommandé dès que le
# backend est exposé sur Internet), toute route /api/* (sauf /api/health) exige
# l'en-tête « X-API-Key ». Sans variable, comportement local inchangé.
_PUBLIC_API_PATHS = {"/api/health"}
# Lecture seule, chargées via <img>/<a> (impossible d'envoyer un en-tête) et déjà
# protégées par un identifiant de clip aléatoire, comme /media.
_PUBLIC_MEDIA_API = re.compile(r"^/api/clips/[A-Za-z0-9_-]{3,64}/(download|qr|cover)$")


@app.middleware("http")
async def require_api_token(request: Request, call_next):
    token = os.getenv("CLIPPULSE_API_TOKEN", "").strip()
    path = request.url.path
    if (
        token
        and request.method != "OPTIONS"
        and path.startswith("/api/")
        and path not in _PUBLIC_API_PATHS
        and not (request.method == "GET" and _PUBLIC_MEDIA_API.match(path))
    ):
        provided = request.headers.get("x-api-key", "")
        if not secrets.compare_digest(provided.encode("utf-8"), token.encode("utf-8")):
            return JSONResponse(
                status_code=401,
                content={"detail": "Jeton d'API manquant ou invalide."},
            )
    return await call_next(request)


# Seuls les clips et miniatures sont servis publiquement. Le reste de STORAGE_DIR
# (youtube_cookies.txt, publish_config.json, index, cache…) n'est JAMAIS exposé.
app.mount("/media/clips", StaticFiles(directory=str(CLIPS_DIR)), name="media_clips")
app.mount("/media/thumbs", StaticFiles(directory=str(THUMBS_DIR)), name="media_thumbs")

JOBS: Dict[str, JobResponse] = {}
JOBS_LOCK = threading.Lock()
INDEX_LOCK = threading.RLock()
ALLOWED_MUSIC_PRESETS = (
    "phonk_drive",
    "suspense_story",
    "luxury_trap",
    "hype_electro",
    "lofi_podcast",
)


def _validate_clip_id(clip_id: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{3,64}", clip_id or ""):
        raise HTTPException(status_code=400, detail="Identifiant de clip invalide.")
    return clip_id


def _prune_old_jobs_locked(max_jobs: int = 80) -> None:
    if len(JOBS) <= max_jobs:
        return
    removable = [
        jid
        for jid, job in JOBS.items()
        if job.status in ("completed", "failed")
    ]
    to_drop = len(JOBS) - max_jobs
    for jid in removable[:to_drop]:
        JOBS.pop(jid, None)


def _load_saved_clips() -> List[ClipModel]:
    if not CLIPS_INDEX.exists():
        return []
    try:
        raw = json.loads(CLIPS_INDEX.read_text(encoding="utf-8"))
        return [ClipModel(**item) for item in raw]
    except Exception:
        return []


def _save_clips_index(clips: List[ClipModel]) -> None:
    with INDEX_LOCK:
        tmp = CLIPS_INDEX.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps([c.model_dump() for c in clips], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(CLIPS_INDEX)  # écriture atomique : jamais d'index tronqué


def _append_clips(new_clips: List[ClipModel]) -> None:
    with INDEX_LOCK:  # lecture + écriture atomiques (jobs concurrents)
        existing = _load_saved_clips()
        _save_clips_index(new_clips + existing)


def _register_job(job_id: str, job: JobResponse) -> None:
    with JOBS_LOCK:
        JOBS[job_id] = job
        _prune_old_jobs_locked()


def _update_job(job_id: str, **kwargs) -> None:
    with JOBS_LOCK:
        current = JOBS.get(job_id)
        if current is None:
            return
        updated = current.model_copy(update=kwargs)
        JOBS[job_id] = updated
        _prune_old_jobs_locked()


def _write_env_key(env_name: str, value: str) -> None:
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", env_name or ""):
        raise ValueError("Nom de variable invalide.")
    value = sanitize_env_value(value)  # refuse \n / \r : pas d'injection de variables
    env_path = BASE_DIR / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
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
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


SCHEDULER = AutoPublishScheduler(
    storage_dir=STORAGE_DIR,
    clips_dir=CLIPS_DIR,
    get_clips_fn=_load_saved_clips,
    write_env_fn=_write_env_key,
)
SCHEDULER.start_background_loop()


def _is_complete_av_file(video_path: Path) -> bool:
    """Verifies a cached video file is not a partial DASH stream and has both video + audio."""
    if not video_path.exists() or video_path.stat().st_size < 50000:
        return False
    # Reject yt-dlp unmerged format fragments like videoId.f399.mp4 or .part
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


def _ensure_cached_source(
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
        and _is_complete_av_file(p)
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
    for stale in all_caches[max(4, len(keep_set)):]:
        if stale.name not in keep_set:
            shutil.rmtree(stale, ignore_errors=True)

    return source_video, segments, meta


def _save_clip_source_assets(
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
    YouTube cache — never hitting YouTube bot-confirmation errors!
    """
    try:
        CLIP_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
        out_slice = CLIP_SOURCES_DIR / f"{clip_id}.mp4"
        out_subs = CLIP_SOURCES_DIR / f"{clip_id}.json"

        # Save clip-local 0-based subtitles for instant inline subtitle editing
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


def _ensure_meta_and_transcript(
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


def _run_pipeline(job_id: str, req: CreateJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        _update_job(
            job_id,
            status="transcribing",
            progress=12,
            step_label="Lecture rapide des métadonnées & transcription YouTube...",
        )
        vid, vcache, segments, meta = _ensure_meta_and_transcript(
            req.youtube_url, job_work_dir
        )
        video_dur = float(meta.get("duration") or 0)

        _update_job(
            job_id,
            source_title=meta["title"],
            source_thumbnail=meta["thumbnail"],
            source_channel=meta["channel"],
            status="analyzing",
            progress=32,
            step_label=f"Détection IA des {req.clip_count} meilleures scènes virales...",
        )

        scenes = detect_viral_scenes(
            segments=segments,
            video_duration=video_dur,
            min_duration=req.min_duration,
            max_duration=req.max_duration,
            clip_count=req.clip_count,
            source_title=meta["title"],
            target_platform=req.target_platform,
        )

        # Optional Split-Screen Retention gameplay background
        retention_bg_path = None
        if req.retention_bg != "none":
            _update_job(
                job_id,
                status="downloading",
                progress=42,
                step_label="Préparation du fond Split-Screen Rétention...",
            )
            retention_bg_path = resolve_retention_bg_video(
                preset=req.retention_bg,
                custom_url=req.retention_bg_url,
                work_dir=job_work_dir,
            )

        # Check if full video is ALREADY cleanly cached
        cached_full = next(
            (
                p
                for p in sorted(vcache.glob(f"{vid}.*"), key=lambda x: x.stat().st_size, reverse=True)
                if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov") and _is_complete_av_file(p)
            ),
            None,
        )

        # SURGICAL FAST MODE for long podcasts (>10min): download ONLY the chosen ~45s slices (15 MB vs 500 MB!)
        use_surgical = cached_full is None and video_dur > 600.0
        full_source_video = cached_full

        if not use_surgical and full_source_video is None:
            _update_job(
                job_id,
                status="downloading",
                progress=48,
                step_label="Téléchargement YouTube HD...",
            )
            full_source_video, segments, meta = _ensure_cached_source(
                req.youtube_url, job_work_dir
            )

        rendered_clips: List[ClipModel] = []
        total_scenes = max(1, len(scenes))
        effective_title_mode = req.title_overlay_mode if req.add_hook_banner else "none"

        for idx, scene in enumerate(scenes):
            pct = 55 + (idx / total_scenes) * 40
            clip_id = f"clip-{uuid.uuid4().hex[:10]}"
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            sb = scene.get("score_breakdown") or {}
            sc_start = float(scene["start_time"])
            sc_end = float(scene["end_time"])

            src_for_render = full_source_video
            r_start = sc_start
            r_end = sc_end
            r_segments = segments
            used_surgical_slice = False

            if use_surgical:
                _update_job(
                    job_id,
                    status="downloading",
                    progress=round(pct, 1),
                    step_label=f"Découpe chirurgicale rapide (Clip {idx + 1}/{total_scenes})...",
                )
                slice_pad = 1.5
                dl_s = max(0.0, sc_start - slice_pad)
                dl_e = min(video_dur, sc_end + slice_pad) if video_dur > 0 else sc_end + slice_pad
                slice_mp4 = job_work_dir / f"surgical_{idx:02d}.mp4"
                try:
                    download_video_section(req.youtube_url, dl_s, dl_e, slice_mp4, max_height=720)
                    if _is_complete_av_file(slice_mp4):
                        src_for_render = slice_mp4
                        r_start = max(0.0, sc_start - dl_s)
                        r_end = max(r_start + 4.0, sc_end - dl_s)
                        r_segments = [
                            TranscriptSegment(
                                start=round(max(0.0, s.start - dl_s), 3),
                                end=round(max(0.1, s.end - dl_s), 3),
                                text=s.text,
                            )
                            for s in segments
                            if s.end > dl_s - 0.5 and s.start < dl_e + 0.5
                        ]
                        used_surgical_slice = True
                except Exception:
                    # Graceful fallback to full video download if a stream refuses section cutting
                    if full_source_video is None:
                        full_source_video, segments, meta = _ensure_cached_source(
                            req.youtube_url, job_work_dir
                        )
                    src_for_render = full_source_video
                    use_surgical = False

            assert src_for_render is not None

            # Persist compact raw slice + subtitles for 100% offline instant re-editing!
            _save_clip_source_assets(
                clip_id=clip_id,
                src_video=src_for_render,
                slice_start=r_start,
                slice_end=r_end,
                segments=r_segments,
                is_already_sliced=False,
            )

            _update_job(
                job_id,
                status="rendering",
                progress=round(pct + 4, 1),
                step_label=f"Montage 9:16 + {req.watermark_text} — Clip {idx + 1}/{total_scenes}...",
            )

            _, _, final_dur = render_tiktok_clip(
                source_video=src_for_render,
                segments=r_segments,
                start_time=r_start,
                end_time=r_end,
                output_mp4=out_mp4,
                output_thumb=out_thumb,
                caption_style=req.caption_style,
                framing_mode=req.framing_mode,
                pacing_speed=req.pacing_speed,
                hook_text=scene["hook_text"],
                add_hook_banner=req.add_hook_banner,
                title_overlay_mode=effective_title_mode,
                watermark_text=req.watermark_text,
                auto_zoom=req.auto_zoom,
                enhance_audio=req.enhance_audio,
                work_dir=job_work_dir,
                music_preset=req.music_preset,
                music_volume=req.music_volume,
                music_auto_duck=req.music_auto_duck,
                add_sfx_hook=req.add_sfx_hook,
                clip_title=scene["title"],
                emotion_score=int(sb.get("emotion", 85)),
                pacing_score=int(sb.get("pacing", 85)),
                face_tracking=req.face_tracking,
                remove_silences=req.remove_silences,
                use_whisper=req.use_whisper,
                retention_bg_video=retention_bg_path,
            )

            thumb_url = (
                f"/media/thumbs/{clip_id}.jpg"
                if out_thumb.exists()
                else meta["thumbnail"]
            )

            rendered_clips.append(
                ClipModel(
                    id=clip_id,
                    title=scene["title"],
                    hook_text=scene["hook_text"],
                    viral_score=scene["viral_score"],
                    score_breakdown=ScoreBreakdown(**scene["score_breakdown"]),
                    start_time=sc_start,
                    end_time=sc_end,
                    duration=final_dur,
                    video_url=f"/media/clips/{clip_id}.mp4",
                    thumbnail_url=thumb_url,
                    source_title=meta["title"],
                    source_url=req.youtube_url,
                    caption_text=scene["caption_text"],
                    hashtags=scene["hashtags"],
                    reason=scene["reason"],
                    transcript_excerpt=scene["transcript_excerpt"],
                    caption_style=req.caption_style,
                    framing_mode=req.framing_mode,
                    music_preset=req.music_preset,
                    watermark_text=req.watermark_text,
                    title_overlay_mode=effective_title_mode,
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            )

        _append_clips(rendered_clips)
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Tous tes clips TikTok sont prêts !",
            clips=rendered_clips,
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du traitement",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def _run_story_pipeline(job_id: str, req: CreateStoryJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        source_video = None
        source_duration = 0.0
        source_context = ""
        source_title = req.topic.strip() or "Histoire Virale"
        source_url = req.youtube_url.strip()

        if source_url:
            _update_job(
                job_id,
                status="downloading",
                progress=14,
                step_label="Analyse de la vidéo source YouTube...",
            )
            source_video, segs, meta = _ensure_cached_source(source_url, job_work_dir)
            source_duration = float(meta.get("duration") or 0)
            source_title = req.topic.strip() or meta.get("title") or source_title
            source_context = " ".join(s.text for s in segs if s.text)[:6500]
            _update_job(
                job_id,
                source_title=source_title,
                source_thumbnail=meta.get("thumbnail"),
                source_channel=meta.get("channel"),
            )

        _update_job(
            job_id,
            status="analyzing",
            progress=34,
            step_label="Écriture IA du script viral scène par scène...",
        )
        script = generate_story_script(
            topic=source_title,
            target_duration=req.target_duration,
            source_context=source_context,
            animation_style=req.animation_style,
        )

        _update_job(
            job_id,
            status="rendering",
            progress=58,
            source_title=script.get("title") or source_title,
            step_label="Voix off neurale FR + animations cinéma 9:16 + mixage...",
        )

        clip_id = f"story-{uuid.uuid4().hex[:10]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_animated_story_video(
            script=script,
            voice_key=req.voice_key,
            animation_style=req.animation_style,
            caption_style=req.caption_style,
            music_preset=req.music_preset,
            music_volume=req.music_volume,
            music_auto_duck=req.music_auto_duck,
            add_sfx_hook=req.add_sfx_hook,
            pacing_speed=req.pacing_speed,
            title_overlay_mode=req.title_overlay_mode,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
            source_video=source_video,
            source_duration=source_duration,
        )

        sb = script.get("score_breakdown") or {}
        excerpt = " ".join(
            str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2]
        )[:160]

        clip_item = ClipModel(
            id=clip_id,
            title=str(script.get("title") or source_title),
            hook_text=str(script.get("hook_text") or source_title[:45]),
            viral_score=int(script.get("viral_score") or 94),
            score_breakdown=ScoreBreakdown(
                hook=int(sb.get("hook", 96)),
                retention=int(sb.get("retention", 94)),
                emotion=int(sb.get("emotion", 93)),
                pacing=int(sb.get("pacing", 95)),
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
            source_title=source_title,
            source_url=source_url,
            caption_text=str(script.get("caption_text") or ""),
            hashtags=list(script.get("hashtags") or ["#pourtoi", "#fyp", "#storytime"]),
            reason=str(script.get("reason") or "Histoire animée avec voix off neurale et sous-titres synchronisés."),
            transcript_excerpt=excerpt,
            caption_style=req.caption_style,
            framing_mode="auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode=req.title_overlay_mode,
            montage_mode="story_voiceover",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        _append_clips([clip_item])
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton histoire animée avec voix off est prête !",
            clips=[clip_item],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la création d'histoire",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def _run_music_breakdown_pipeline(
    job_id: str, req: CreateMusicBreakdownRequest
) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        _update_job(
            job_id,
            status="downloading",
            progress=14,
            step_label="Téléchargement du clip de musique HD...",
        )
        source_video, segs, meta = _ensure_cached_source(req.youtube_url, job_work_dir)
        video_dur = float(meta.get("duration") or 180.0)
        _update_job(
            job_id,
            source_title=meta.get("title"),
            source_thumbnail=meta.get("thumbnail"),
            source_channel=meta.get("channel"),
            status="transcribing",
            progress=32,
            step_label="Extraction des images clés du clip pour analyse visuelle...",
        )

        keyframes = extract_music_video_keyframes(
            source_video=source_video,
            video_duration=video_dur,
            work_dir=job_work_dir,
            count=8,
        )

        _update_job(
            job_id,
            status="analyzing",
            progress=52,
            step_label="Analyse visuelle IA (Gemini Vision) des symboles & détails cachés...",
        )
        lyrics_excerpt = " ".join(s.text for s in segs if s.text)[:2500]
        script = analyze_music_video_with_vision(
            source_title=str(meta.get("title") or "Clip Musical"),
            channel=str(meta.get("channel") or "Artiste"),
            video_duration=video_dur,
            keyframes=keyframes,
            lyrics_excerpt=lyrics_excerpt,
            angle=req.angle,
            target_duration=req.target_duration,
            custom_focus=req.custom_focus,
        )

        _update_job(
            job_id,
            status="rendering",
            progress=74,
            step_label="Voix off FR + zooms synchronisés sur les plans du clip + mixage...",
        )

        clip_id = f"clip-bd-{uuid.uuid4().hex[:8]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_music_breakdown_video(
            source_video=source_video,
            video_duration=video_dur,
            script=script,
            voice_key=req.voice_key,
            audio_mode=req.audio_mode,
            music_preset=req.music_preset,
            music_volume=req.music_volume,
            caption_style=req.caption_style,
            pacing_speed=req.pacing_speed,
            title_overlay_mode=req.title_overlay_mode,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
        )

        sb = script.get("score_breakdown") or {}
        excerpt = " ".join(
            str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2]
        )[:160]

        clip_item = ClipModel(
            id=clip_id,
            title=str(script.get("title") or f"Décryptage : {meta.get('title')}"),
            hook_text=str(script.get("hook_text") or "DÉTAILS CACHÉS DU CLIP"),
            viral_score=int(script.get("viral_score") or 95),
            score_breakdown=ScoreBreakdown(
                hook=int(sb.get("hook", 97)),
                retention=int(sb.get("retention", 95)),
                emotion=int(sb.get("emotion", 93)),
                pacing=int(sb.get("pacing", 95)),
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
            source_title=str(meta.get("title") or "Clip Musical"),
            source_url=req.youtube_url,
            caption_text=str(script.get("caption_text") or ""),
            hashtags=list(
                script.get("hashtags")
                or ["#pourtoi", "#fyp", "#decryptage", "#clip", "#rapfrancais"]
            ),
            reason=str(
                script.get("reason")
                or "Décryptage visuel plan par plan synchronisé sur les scènes clés du clip."
            ),
            transcript_excerpt=excerpt,
            caption_style=req.caption_style,
            framing_mode="auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode=req.title_overlay_mode,
            montage_mode="music_breakdown",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        _append_clips([clip_item])
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton décryptage de clip est prêt !",
            clips=[clip_item],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du décryptage de clip",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def _run_morale_pipeline(job_id: str, req: CreateMoraleJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        source_context = ""
        source_title = req.topic.strip() or "Parabole Morale Cachée"
        source_url = req.youtube_url.strip()

        if source_url:
            _update_job(
                job_id,
                status="downloading",
                progress=14,
                step_label="Lecture de la vidéo source pour extraire la morale...",
            )
            _, segs, meta = _ensure_cached_source(source_url, job_work_dir)
            source_title = req.topic.strip() or meta.get("title") or source_title
            source_context = " ".join(s.text for s in segs if s.text)[:4500]

        _update_job(
            job_id,
            status="analyzing",
            progress=34,
            source_title=source_title,
            step_label="Écriture IA de la parabole & choix des animations 2D...",
        )
        script = generate_morale_script(
            topic=source_title,
            target_duration=req.target_duration,
            source_context=source_context,
        )

        _update_job(
            job_id,
            status="rendering",
            progress=60,
            source_title=str(script.get("title") or source_title),
            step_label="Rendu Animation 2D 30fps (grille, jauges, personnage) + Voix FR...",
        )

        clip_id = f"morale-{uuid.uuid4().hex[:9]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_motion_explainer_video(
            script=script,
            voice_key=req.voice_key,
            music_preset=req.music_preset,
            music_volume=req.music_volume,
            music_auto_duck=req.music_auto_duck,
            pacing_speed=req.pacing_speed,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
        )

        sb = script.get("score_breakdown") or {}
        excerpt = " ".join(
            str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2]
        )[:160]

        clip_item = ClipModel(
            id=clip_id,
            title=str(script.get("title") or source_title),
            hook_text=str(script.get("hook_text") or source_title[:48]),
            viral_score=int(script.get("viral_score") or 96),
            score_breakdown=ScoreBreakdown(
                hook=int(sb.get("hook", 97)),
                retention=int(sb.get("retention", 96)),
                emotion=int(sb.get("emotion", 96)),
                pacing=int(sb.get("pacing", 94)),
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
            source_title=source_title,
            source_url=source_url,
            caption_text=str(script.get("caption_text") or ""),
            hashtags=list(
                script.get("hashtags")
                or ["#pourtoi", "#fyp", "#psychologie", "#morale", "#cliprd"]
            ),
            reason=str(
                script.get("reason")
                or "Animation 2D minimaliste style MoraleCachée à très fort taux d'enregistrement."
            ),
            transcript_excerpt=excerpt,
            caption_style="hormozi",
            framing_mode="auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode="none",
            montage_mode="motion_2d",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        _append_clips([clip_item])
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton animation 2D Morale Cachée est prête !",
            clips=[clip_item],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de l'animation 2D",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


class AiKeyRequest(BaseModel):
    provider: str = "gemini"
    api_key: str = ""


def _dir_size_bytes(path: Path) -> int:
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


class StorageCleanupRequest(BaseModel):
    target: str = "cache"  # "cache" | "old_clips"


class YoutubeCookiesRequest(BaseModel):
    browser: str = ""  # "" | "safari" | "chrome" | "brave" | "firefox"


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "yt_dlp": shutil.which("yt-dlp") is not None,
        "ai_provider": get_active_ai_provider(),
        "has_gemini_key": bool(os.getenv("GEMINI_API_KEY")),
        "has_openai_key": bool(os.getenv("OPENAI_API_KEY")),
        "has_hf_token": bool(os.getenv("HF_TOKEN")),
        "youtube_cookies_browser": os.getenv("YTDLP_COOKIES_BROWSER", ""),
        "has_youtube_cookies_file": (STORAGE_DIR / "youtube_cookies.txt").exists(),
        "music_engine": True,
        "sfx_engine": True,
        "face_tracking": True,
        "whisper_ready": True,
        "scheduler_active": True,
        "version": "3.0.0",
    }


@app.post("/api/config/youtube-cookies")
def save_youtube_cookies_browser(payload: YoutubeCookiesRequest):
    b = payload.browser.strip().lower()
    if b not in ("", "safari", "chrome", "brave", "firefox", "edge", "chromium"):
        raise HTTPException(status_code=400, detail="Navigateur non supporté.")
    if b:
        os.environ["YTDLP_COOKIES_BROWSER"] = b
    else:
        os.environ.pop("YTDLP_COOKIES_BROWSER", None)
    _write_env_key("YTDLP_COOKIES_BROWSER", b)
    return health()


@app.post("/api/config/youtube-cookies-file")
async def upload_youtube_cookies_file(file: UploadFile = File(...)):
    try:
        data = await read_upload_limited(file, 5 * 1024 * 1024)
    except ValueError:
        raise HTTPException(status_code=400, detail="Fichier cookies.txt invalide.")
    if len(data) < 50:
        raise HTTPException(status_code=400, detail="Fichier cookies.txt invalide.")
    dest = STORAGE_DIR / "youtube_cookies.txt"
    dest.write_bytes(data)
    try:
        dest.chmod(0o600)
    except OSError:
        pass
    os.environ.pop("YTDLP_COOKIES_BROWSER", None)
    _write_env_key("YTDLP_COOKIES_BROWSER", "")
    return health()


@app.delete("/api/config/youtube-cookies-file")
def delete_youtube_cookies_file():
    (STORAGE_DIR / "youtube_cookies.txt").unlink(missing_ok=True)
    return health()


@app.get("/api/network/info")
def get_network_info():
    ip = detect_lan_ip()
    return {
        "lan_ip": ip,
        "api_lan_url": f"http://{ip}:8000",
        "app_lan_url": f"http://{ip}:8080",
    }


@app.get("/api/music/custom")
def list_custom_music():
    ASSETS_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    presets = ["phonk_drive", "suspense_story", "luxury_trap", "hype_electro", "lofi_podcast"]
    items = []
    for p in presets:
        found = None
        for ext in ("mp3", "wav", "m4a"):
            cand = ASSETS_MUSIC_DIR / f"{p}.{ext}"
            if cand.exists():
                found = cand
                break
        items.append(
            {
                "preset": p,
                "has_custom": found is not None,
                "filename": found.name if found else None,
                "size_mb": round(found.stat().st_size / (1024 ** 2), 2) if found else 0.0,
            }
        )
    return {"tracks": items}


@app.post("/api/music/upload")
async def upload_custom_music(
    preset: str = Form(...),
    file: UploadFile = File(...),
):
    allowed_presets = ("phonk_drive", "suspense_story", "luxury_trap", "hype_electro", "lofi_podcast")
    if preset not in allowed_presets:
        raise HTTPException(status_code=400, detail="Preset musique invalide.")
    ext = Path(file.filename or "track.mp3").suffix.lower().lstrip(".")
    if ext not in ("mp3", "wav", "m4a"):
        raise HTTPException(status_code=400, detail="Format accepté : MP3, WAV ou M4A.")
    try:
        data = await read_upload_limited(file, 30 * 1024 * 1024)
    except ValueError:
        raise HTTPException(status_code=400, detail="Fichier audio invalide (max 30 Mo).")
    if len(data) < 2000:
        raise HTTPException(status_code=400, detail="Fichier audio invalide (max 30 Mo).")
    ASSETS_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    for old_ext in ("mp3", "wav", "m4a"):
        (ASSETS_MUSIC_DIR / f"{preset}.{old_ext}").unlink(missing_ok=True)
    dest = ASSETS_MUSIC_DIR / f"{preset}.{ext}"
    dest.write_bytes(data)
    return list_custom_music()


@app.delete("/api/music/custom/{preset}")
def delete_custom_music(preset: str):
    if preset not in ALLOWED_MUSIC_PRESETS:
        raise HTTPException(status_code=400, detail="Preset musique invalide.")
    for ext in ("mp3", "wav", "m4a"):
        (ASSETS_MUSIC_DIR / f"{preset}.{ext}").unlink(missing_ok=True)
    return list_custom_music()


@app.get("/api/retention/status")
def get_retention_status():
    custom = get_custom_retention_path()
    return {
        "has_custom_file": custom.exists() and custom.stat().st_size > 20000,
        "custom_size_mb": round(custom.stat().st_size / (1024 ** 2), 1) if custom.exists() else 0.0,
    }


@app.post("/api/retention/upload")
async def upload_retention_video(file: UploadFile = File(...)):
    ext = Path(file.filename or "gameplay.mp4").suffix.lower()
    if ext not in (".mp4", ".mov", ".mkv", ".webm"):
        raise HTTPException(status_code=400, detail="Format accepté : MP4, MOV, MKV ou WEBM.")
    try:
        data = await read_upload_limited(file, 150 * 1024 * 1024)
    except ValueError:
        raise HTTPException(status_code=400, detail="Vidéo invalide (max 150 Mo).")
    if len(data) < 10000:
        raise HTTPException(status_code=400, detail="Vidéo invalide (max 150 Mo).")
    dest = get_custom_retention_path()
    dest.write_bytes(data)
    return get_retention_status()


@app.get("/api/assets/core-audio")
def get_core_audio_status():
    p = get_custom_core_audio_path()
    return {
        "has_custom_audio": p is not None,
        "filename": p.name if p else None,
        "size_mb": round(p.stat().st_size / (1024 ** 2), 2) if p else 0.0,
    }


@app.post("/api/assets/core-audio/upload")
async def upload_core_audio(file: UploadFile = File(...)):
    ext = Path(file.filename or "sound.mp3").suffix.lower()
    if ext not in (".mp3", ".wav", ".m4a"):
        raise HTTPException(status_code=400, detail="Format audio accepté : MP3, WAV ou M4A.")
    try:
        data = await read_upload_limited(file, 35 * 1024 * 1024)
    except ValueError:
        raise HTTPException(status_code=400, detail="Fichier audio invalide (max 35 Mo).")
    if len(data) < 2000:
        raise HTTPException(status_code=400, detail="Fichier audio invalide (max 35 Mo).")
    ASSETS_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    for old_ext in ("mp3", "wav", "m4a"):
        (ASSETS_MUSIC_DIR / f"{CUSTOM_CORE_STEM}.{old_ext}").unlink(missing_ok=True)
    dest = ASSETS_MUSIC_DIR / f"{CUSTOM_CORE_STEM}{ext}"
    dest.write_bytes(data)
    return get_core_audio_status()


@app.delete("/api/assets/core-audio")
def delete_core_audio():
    for ext in ("mp3", "wav", "m4a"):
        (ASSETS_MUSIC_DIR / f"{CUSTOM_CORE_STEM}.{ext}").unlink(missing_ok=True)
    return get_core_audio_status()


@app.get("/api/storage/stats")
def get_storage_stats():
    usage = shutil.disk_usage(STORAGE_DIR)
    cache_bytes = _dir_size_bytes(CACHE_DIR)
    work_bytes = _dir_size_bytes(WORK_DIR)
    clips_bytes = (
        _dir_size_bytes(CLIPS_DIR)
        + _dir_size_bytes(THUMBS_DIR)
        + _dir_size_bytes(CLIP_SOURCES_DIR)
        + _dir_size_bytes(COVERS_DIR)
    )
    clip_count = len([p for p in CLIPS_DIR.glob("*.mp4") if p.is_file()]) if CLIPS_DIR.exists() else 0
    return {
        "disk_free_gb": round(usage.free / (1024 ** 3), 2),
        "disk_total_gb": round(usage.total / (1024 ** 3), 1),
        "cache_mb": round(cache_bytes / (1024 ** 2), 1),
        "work_mb": round(work_bytes / (1024 ** 2), 1),
        "clips_mb": round(clips_bytes / (1024 ** 2), 1),
        "clip_files_count": clip_count,
        "total_app_mb": round((cache_bytes + work_bytes + clips_bytes) / (1024 ** 2), 1),
    }


@app.post("/api/storage/cleanup")
def cleanup_storage(payload: StorageCleanupRequest):
    before_bytes = (
        _dir_size_bytes(CACHE_DIR)
        + _dir_size_bytes(WORK_DIR)
        + _dir_size_bytes(CLIPS_DIR)
        + _dir_size_bytes(CLIP_SOURCES_DIR)
    )

    with JOBS_LOCK:
        has_active_job = any(
            j.status in ("queued", "processing") for j in JOBS.values()
        )
    if CACHE_DIR.exists() and not has_active_job:
        for child in CACHE_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
    if WORK_DIR.exists() and not has_active_job:
        for child in WORK_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)

    removed_clips = 0
    if payload.target == "old_clips":
        existing = _load_saved_clips()
        keep_ids = {c.id for c in existing[:5]}
        if CLIPS_DIR.exists():
            for mp4 in CLIPS_DIR.glob("*.mp4"):
                if mp4.stem not in keep_ids:
                    mp4.unlink(missing_ok=True)
                    removed_clips += 1
        if THUMBS_DIR.exists():
            for jpg in THUMBS_DIR.glob("*.jpg"):
                if jpg.stem not in keep_ids:
                    jpg.unlink(missing_ok=True)
        if CLIP_SOURCES_DIR.exists():
            for f in CLIP_SOURCES_DIR.iterdir():
                if f.stem not in keep_ids:
                    f.unlink(missing_ok=True)
        if COVERS_DIR.exists():
            for f in COVERS_DIR.glob("*_cover.jpg"):
                cid = f.stem[: -len("_cover")]
                if cid not in keep_ids:
                    f.unlink(missing_ok=True)
        _save_clips_index(existing[:5])

    after_bytes = (
        _dir_size_bytes(CACHE_DIR)
        + _dir_size_bytes(WORK_DIR)
        + _dir_size_bytes(CLIPS_DIR)
        + _dir_size_bytes(CLIP_SOURCES_DIR)
    )
    freed_mb = max(0.0, round((before_bytes - after_bytes) / (1024 ** 2), 1))
    stats = get_storage_stats()
    return {
        "freed_mb": freed_mb,
        "removed_clips": removed_clips,
        **stats,
    }


@app.post("/api/config/ai-key")
def save_ai_key(payload: AiKeyRequest):
    provider = payload.provider.strip().lower()
    key = payload.api_key.strip()
    if provider not in ("gemini", "openai", "huggingface"):
        raise HTTPException(
            status_code=400,
            detail="Provider invalide (gemini, openai ou huggingface).",
        )

    env_map = {
        "gemini": "GEMINI_API_KEY",
        "openai": "OPENAI_API_KEY",
        "huggingface": "HF_TOKEN",
    }
    env_name = env_map[provider]
    try:
        key = sanitize_env_value(key, max_len=512)
        _write_env_key(env_name, key)
    except ValueError:
        raise HTTPException(status_code=400, detail="Clé API invalide (caractères interdits).")
    if key:
        os.environ[env_name] = key
    else:
        os.environ.pop(env_name, None)
    return health()


@app.get("/api/morale/ideas")
def get_morale_ideas(category: str = Query(default="all")):
    return {"ideas": generate_morale_ideas(category=category)}


def _run_edit_core_pipeline(job_id: str, req: CreateEditCoreRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        clean_urls = [u.strip() for u in req.youtube_urls if u and u.strip()][:4]
        if not clean_urls:
            raise RuntimeError("Ajoute au moins un lien YouTube pour créer ton Edit / Core.")

        # 1. Fetch metadata & transcripts for all 1..4 distinct YouTube episodes/videos
        sources: List[Dict] = []
        seen_vids: set = set()
        for s_idx, url in enumerate(clean_urls):
            _update_job(
                job_id,
                status="transcribing",
                progress=round(10 + (s_idx / len(clean_urls)) * 18, 1),
                step_label=f"Analyse vidéo {s_idx + 1}/{len(clean_urls)} (métadonnées & sous-titres)...",
            )
            vid, vcache, segs, meta = _ensure_meta_and_transcript(url, job_work_dir)
            if vid in seen_vids:
                continue
            seen_vids.add(vid)
            cached_full = next(
                (
                    p
                    for p in sorted(vcache.glob(f"{vid}.*"), key=lambda x: x.stat().st_size, reverse=True)
                    if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov") and _is_complete_av_file(p)
                ),
                None,
            )
            sources.append(
                {
                    "url": url,
                    "vid": vid,
                    "vcache": vcache,
                    "segments": segs,
                    "meta": meta,
                    "cached_video": cached_full,
                }
            )

        protected_vids = {s["vid"] for s in sources}

        primary_meta = sources[0]["meta"]
        _update_job(
            job_id,
            source_title=primary_meta.get("title"),
            source_thumbnail=primary_meta.get("thumbnail"),
            source_channel=primary_meta.get("channel"),
            status="analyzing",
            progress=32,
            step_label=f"Sélection IA équilibrée de {req.clip_count} plans sur {len(sources)} vidéo(s)...",
        )

        # Pre-download short videos (<= 7 min, e.g. music clips) BEFORE moment picking so visual face scorer runs on ALL sources!
        for s_idx, src in enumerate(sources):
            src_dur = float(src["meta"].get("duration") or 0.0)
            if src["cached_video"] is None and 0 < src_dur <= 420.0:
                _update_job(
                    job_id,
                    status="downloading",
                    progress=round(33 + (s_idx / max(1, len(sources))) * 10, 1),
                    step_label=f"Téléchargement rapide vidéo {s_idx + 1}/{len(sources)}...",
                )
                full_v, full_segs, _ = _ensure_cached_source(
                    src["url"], job_work_dir, protected_vids=protected_vids
                )
                src["cached_video"] = full_v
                src["segments"] = full_segs

        plan = select_core_moments(
            sources=sources,
            vibe=req.vibe,
            clip_count=req.clip_count,
            target_duration=req.target_duration,
            custom_title=req.core_title,
            work_dir=job_work_dir,
        )
        moments = plan["moments"]

        # 2. Acquire each micro-clip surgically (instant from cache, or fast 6s section download!)
        shot_specs: List[Dict] = []
        total_m = max(1, len(moments))
        for m_idx, m in enumerate(moments):
            src = sources[m["source_idx"]]
            src_dur = float(src["meta"].get("duration") or 600.0)
            st = float(m["start_time"])
            en = float(m["end_time"])

            _update_job(
                job_id,
                status="downloading",
                progress=round(44 + (m_idx / total_m) * 24, 1),
                step_label=f"Extraction plan {m_idx + 1}/{total_m} (Vidéo {m['source_idx'] + 1}/{len(sources)})...",
            )

            cached_vid: Optional[Path] = src.get("cached_video")
            if cached_vid is not None and cached_vid.exists():
                shot_specs.append(
                    {
                        "video_path": cached_vid,
                        "rel_start": st,
                        "start_time": st,
                        "end_time": en,
                        "seg_offset": st,
                        "segments": src["segments"],
                    }
                )
            elif src_dur > 420.0:
                slice_pad = 1.2
                dl_s = max(0.0, st - slice_pad)
                dl_e = min(src_dur, en + 2.2)
                slice_mp4 = job_work_dir / f"core_dl_{m_idx:02d}.mp4"
                try:
                    download_video_section(src["url"], dl_s, dl_e, slice_mp4, max_height=720)
                    if _is_complete_av_file(slice_mp4):
                        rel_segs = [
                            TranscriptSegment(
                                start=round(max(0.0, sg.start - dl_s), 3),
                                end=round(max(0.1, sg.end - dl_s), 3),
                                text=sg.text,
                            )
                            for sg in src["segments"]
                            if sg.end > dl_s - 0.5 and sg.start < dl_e + 0.5
                        ]
                        shot_specs.append(
                            {
                                "video_path": slice_mp4,
                                "rel_start": max(0.0, st - dl_s),
                                "start_time": st,
                                "end_time": en,
                                "seg_offset": max(0.0, st - dl_s),
                                "segments": rel_segs,
                            }
                        )
                        continue
                except Exception:
                    pass
                full_v, full_segs, _ = _ensure_cached_source(
                    src["url"], job_work_dir, protected_vids=protected_vids
                )
                src["cached_video"] = full_v
                src["segments"] = full_segs
                shot_specs.append(
                    {
                        "video_path": full_v,
                        "rel_start": st,
                        "start_time": st,
                        "end_time": en,
                        "seg_offset": st,
                        "segments": full_segs,
                    }
                )
            else:
                full_v, full_segs, _ = _ensure_cached_source(
                    src["url"], job_work_dir, protected_vids=protected_vids
                )
                src["cached_video"] = full_v
                src["segments"] = full_segs
                shot_specs.append(
                    {
                        "video_path": full_v,
                        "rel_start": st,
                        "start_time": st,
                        "end_time": en,
                        "seg_offset": st,
                        "segments": full_segs,
                    }
                )

        _update_job(
            job_id,
            status="rendering",
            progress=72,
            source_title=plan["core_title"],
            step_label=f"Montage Edit / Core beat-sync ({len(shot_specs)} plans + étalonnage + musique)...",
        )

        clip_id = f"core-{uuid.uuid4().hex[:9]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_edit_core_video(
            shot_specs=shot_specs,
            vibe=req.vibe,
            core_title=plan["core_title"],
            target_duration=req.target_duration,
            color_grade=req.color_grade,
            music_style=req.music_style,
            audio_mix=req.audio_mix,
            music_volume=req.music_volume,
            caption_style=req.caption_style,
            face_tracking=req.face_tracking,
            beat_flash=req.beat_flash,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
        )

        mapped_music: str = (
            req.music_style
            if req.music_style in ("phonk_drive", "luxury_trap", "suspense_story", "lofi_podcast", "none")
            else "auto_ai"
        )
        excerpt = " • ".join(m["quote"] for m in moments[:3] if m.get("quote"))[:160]
        if not excerpt:
            excerpt = f"Edit / Core {len(shot_specs)} moments cultes — {plan['core_title']}"

        clip_item = ClipModel(
            id=clip_id,
            title=plan["title"],
            hook_text=plan["core_title"],
            viral_score=int(plan["viral_score"]),
            score_breakdown=ScoreBreakdown(
                hook=96,
                retention=97,
                emotion=95 if req.vibe == "nostalgie_core" else 93,
                pacing=98 if req.vibe == "hard_edit" else 94,
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg" if out_thumb.exists() else primary_meta.get("thumbnail", ""),
            source_title=primary_meta.get("title") or plan["title"],
            source_url=clean_urls[0],
            caption_text=plan["caption_text"],
            hashtags=plan["hashtags"],
            reason=plan["reason"],
            transcript_excerpt=excerpt,
            caption_style=req.caption_style,
            framing_mode="auto_9_16",
            music_preset=mapped_music,  # type: ignore[arg-type]
            watermark_text=req.watermark_text,
            title_overlay_mode="hook_3s",
            montage_mode="edit_core",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        _append_clips([clip_item])
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton Edit / Core viral est prêt !",
            clips=[clip_item],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la création Edit / Core",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


@app.post("/api/jobs/edit-core")
def create_edit_core_job(req: CreateEditCoreRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(status_code=503, detail="ffmpeg ou yt-dlp non installé.")
    clean_urls = [u.strip() for u in req.youtube_urls if u and u.strip()]
    if not clean_urls:
        raise HTTPException(
            status_code=400,
            detail="Colle au moins un lien YouTube (ou plusieurs épisodes d'une série).",
        )

    job_id = uuid.uuid4().hex[:12]
    _register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label="Initialisation du studio Edit / Core Beat-Sync...",
            clips=[],
        ),
    )
    threading.Thread(
        target=_run_edit_core_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@app.post("/api/jobs/morale")
def create_morale_job(req: CreateMoraleJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.topic.strip() and not req.youtube_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Choisis une parabole suggérée, écris ton idée ou colle un lien YouTube.",
        )

    job_id = uuid.uuid4().hex[:12]
    _register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label="Initialisation du moteur Animation 2D Morale Cachée...",
            clips=[],
        ),
    )
    threading.Thread(
        target=_run_morale_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@app.get("/api/story/ideas")
def get_story_ideas(category: str = Query(default="all")):
    return {"ideas": generate_story_ideas(category=category)}


@app.post("/api/jobs/story")
def create_story_job(req: CreateStoryJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.topic.strip() and not req.youtube_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Indique une idée d'histoire, choisis une suggestion ou colle un lien YouTube.",
        )

    job_id = uuid.uuid4().hex[:12]
    _register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label="Préparation du studio Histoire Animée + Voix Off...",
            clips=[],
        ),
    )
    threading.Thread(
        target=_run_story_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@app.post("/api/jobs/music-breakdown")
def create_music_breakdown_job(req: CreateMusicBreakdownRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503, detail="ffmpeg ou yt-dlp non installé."
        )

    job_id = uuid.uuid4().hex[:12]
    _register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label="Initialisation du décryptage visuel de clip...",
            clips=[],
        ),
    )
    threading.Thread(
        target=_run_music_breakdown_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@app.post("/api/jobs")
def create_job(req: CreateJobRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503,
            detail="ffmpeg ou yt-dlp n'est pas installé sur le serveur backend.",
        )

    job_id = uuid.uuid4().hex[:12]
    _register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label="Initialisation du pipeline...",
            clips=[],
        ),
    )

    worker = threading.Thread(target=_run_pipeline, args=(job_id, req), daemon=True)
    worker.start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job introuvable")
    return job


def _run_series_pipeline(job_id: str, req: CreateSeriesJobRequest) -> None:
    """Batch-generates N cohesive TikTok episodes (Story or Morale 2D) & optionally auto-schedules 1/day!"""
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        _update_job(
            job_id,
            status="analyzing",
            progress=10,
            step_label=f"Planification IA de la série ({req.episode_count} épisodes)...",
            source_title=f"Série : {req.theme[:55]}",
        )
        episodes = generate_series_episodes(
            theme=req.theme,
            mode=req.mode,
            episode_count=req.episode_count,
        )
        created_clips: List[ClipModel] = []
        total_ep = max(1, len(episodes))

        for i, ep in enumerate(episodes):
            ep_topic = str(ep.get("topic") or f"PARTIE {i + 1}/{total_ep} : {req.theme}")
            ep_work = job_work_dir / f"ep_{i + 1:02d}"
            ep_work.mkdir(parents=True, exist_ok=True)
            pct = 15 + (i / total_ep) * 78
            _update_job(
                job_id,
                status="rendering",
                progress=round(pct, 1),
                step_label=f"Production Épisode {i + 1}/{total_ep} : {ep_topic[:44]}...",
            )

            if req.mode == "motion_2d":
                script = generate_morale_script(topic=ep_topic, target_duration=req.target_duration)
                clip_id = f"morale-{uuid.uuid4().hex[:9]}"
                out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
                out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
                _, _, final_dur = render_motion_explainer_video(
                    script=script,
                    voice_key=req.voice_key,
                    music_preset=req.music_preset,
                    music_volume=req.music_volume,
                    music_auto_duck=True,
                    pacing_speed=1.0,
                    watermark_text=req.watermark_text,
                    output_mp4=out_mp4,
                    output_thumb=out_thumb,
                    work_dir=ep_work,
                )
                montage_mode = "motion_2d"
            else:
                script = generate_story_script(
                    topic=ep_topic,
                    target_duration=req.target_duration,
                    animation_style=req.animation_style,
                )
                clip_id = f"story-{uuid.uuid4().hex[:10]}"
                out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
                out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
                _, _, final_dur = render_animated_story_video(
                    script=script,
                    voice_key=req.voice_key,
                    animation_style=req.animation_style,
                    caption_style="hormozi",
                    music_preset=req.music_preset,
                    music_volume=req.music_volume,
                    music_auto_duck=True,
                    add_sfx_hook=True,
                    pacing_speed=1.05,
                    title_overlay_mode="hook_3s",
                    watermark_text=req.watermark_text,
                    output_mp4=out_mp4,
                    output_thumb=out_thumb,
                    work_dir=ep_work,
                )
                montage_mode = "story_voiceover"

            sb = script.get("score_breakdown") or {}
            excerpt = " ".join(str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2])[:160]
            created_clips.append(
                ClipModel(
                    id=clip_id,
                    title=ep_topic[:78],
                    hook_text=str(ep.get("hook") or script.get("hook_text") or ep_topic[:45]),
                    viral_score=int(script.get("viral_score") or 95),
                    score_breakdown=ScoreBreakdown(
                        hook=int(sb.get("hook", 96)),
                        retention=int(sb.get("retention", 95)),
                        emotion=int(sb.get("emotion", 94)),
                        pacing=int(sb.get("pacing", 95)),
                    ),
                    start_time=0.0,
                    end_time=final_dur,
                    duration=final_dur,
                    video_url=f"/media/clips/{clip_id}.mp4",
                    thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
                    source_title=f"Série : {req.theme[:55]}",
                    source_url="",
                    caption_text=str(script.get("caption_text") or f"{ep_topic} — Abonne-toi pour la suite !"),
                    hashtags=list(script.get("hashtags") or ["#pourtoi", "#fyp", "#serie", "#cliprd"]),
                    reason=str(script.get("reason") or "Format série multi-épisodes conçu pour maximiser les abonnements."),
                    transcript_excerpt=excerpt,
                    caption_style="hormozi",
                    framing_mode="auto_9_16",
                    music_preset=req.music_preset,
                    watermark_text=req.watermark_text,
                    title_overlay_mode="hook_3s" if montage_mode == "story_voiceover" else "none",
                    montage_mode=montage_mode,
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            )

        _append_clips(created_clips)
        if req.auto_schedule and created_clips:
            SCHEDULER.auto_queue_clips([c.id for c in created_clips])

        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label=(
                f"Série de {len(created_clips)} épisodes prête & planifiée (1/jour) !"
                if req.auto_schedule
                else f"Série de {len(created_clips)} épisodes prête !"
            ),
            clips=created_clips,
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la génération de série",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


@app.post("/api/jobs/series")
def create_series_job(req: CreateSeriesJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.theme.strip():
        raise HTTPException(status_code=400, detail="Indique le thème de ta série.")
    job_id = uuid.uuid4().hex[:12]
    _register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label=f"Lancement de la série ({req.episode_count} épisodes)...",
            clips=[],
        ),
    )
    threading.Thread(target=_run_series_pipeline, args=(job_id, req), daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/clips")
def list_clips():
    return {"clips": [c.model_dump() for c in _load_saved_clips()]}


@app.get("/api/clips/{clip_id}/subtitles")
def get_clip_subtitles(clip_id: str):
    """Returns clip-local 0-based subtitle lines for instant inline editing."""
    _validate_clip_id(clip_id)
    sub_file = CLIP_SOURCES_DIR / f"{clip_id}.json"
    if sub_file.exists():
        try:
            return {"subtitles": json.loads(sub_file.read_text(encoding="utf-8"))}
        except Exception:
            pass
    # Fallback: try source transcript sliced to clip start/end
    clips = _load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip and clip.source_url:
        try:
            vid = extract_video_id(clip.source_url)
            tf = CACHE_DIR / vid / "transcript.json"
            if tf.exists():
                raw = json.loads(tf.read_text(encoding="utf-8"))
                sliced = [
                    {
                        "start": round(max(0.0, float(s["start"]) - clip.start_time), 3),
                        "end": round(max(0.1, float(s["end"]) - clip.start_time), 3),
                        "text": s["text"],
                    }
                    for s in raw
                    if float(s["end"]) > clip.start_time - 0.3 and float(s["start"]) < clip.end_time + 0.3
                ]
                return {"subtitles": sliced}
        except Exception:
            pass
    return {"subtitles": []}


@app.post("/api/clips/{clip_id}/hooks")
def create_clip_ab_hooks(clip_id: str):
    _validate_clip_id(clip_id)
    clips = _load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    return generate_ab_hooks(
        title=clip.title,
        transcript_excerpt=clip.transcript_excerpt,
        current_hook=clip.hook_text,
    )


@app.get("/api/clips/{clip_id}/cover")
def get_clip_cover(clip_id: str):
    _validate_clip_id(clip_id)
    clips = _load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    thumb_path = THUMBS_DIR / f"{clip_id}.jpg"
    cover_path = COVERS_DIR / f"{clip_id}_cover.jpg"
    generate_clip_cover_jpg(
        thumb_path=thumb_path if thumb_path.exists() else None,
        title=clip.title,
        hook_text=clip.hook_text,
        watermark_text=clip.watermark_text,
        out_jpg=cover_path,
    )
    return FileResponse(
        path=str(cover_path),
        media_type="image/jpeg",
        filename=f"cover-{clip_id}.jpg",
    )


@app.get("/api/clips/{clip_id}/download")
def download_clip_file(clip_id: str):
    _validate_clip_id(clip_id)
    mp4_path = CLIPS_DIR / f"{clip_id}.mp4"
    if not mp4_path.exists():
        raise HTTPException(status_code=404, detail="Fichier MP4 introuvable")
    return FileResponse(
        path=str(mp4_path),
        media_type="video/mp4",
        filename=f"clippulse-{clip_id}.mp4",
    )


@app.get("/api/clips/{clip_id}/qr")
def get_clip_qr(clip_id: str):
    _validate_clip_id(clip_id)
    mp4_path = CLIPS_DIR / f"{clip_id}.mp4"
    if not mp4_path.exists():
        raise HTTPException(status_code=404, detail="Clip introuvable")
    lan_ip = detect_lan_ip()
    public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    api_port = os.getenv("PORT", "8000")
    base = public_base or f"http://{lan_ip}:{api_port}"
    dl_url = f"{base}/api/clips/{clip_id}/download"
    png_bytes = generate_qr_png_bytes(dl_url)
    return Response(content=png_bytes, media_type="image/png")


@app.post("/api/clips/{clip_id}/edit")
def edit_clip(clip_id: str, req: EditClipRequest):
    _validate_clip_id(clip_id)
    clips = _load_saved_clips()
    idx = next((i for i, c in enumerate(clips) if c.id == clip_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")

    clip = clips[idx]
    new_start = req.start_time if req.start_time is not None else clip.start_time
    new_end = req.end_time if req.end_time is not None else clip.end_time
    if new_end <= new_start + 3:
        raise HTTPException(
            status_code=400,
            detail="La fin du clip doit être au moins 3s après le début.",
        )

    # Always persist corrected subtitles (even when saving metadata without video re-render)
    saved_subs = CLIP_SOURCES_DIR / f"{clip_id}.json"
    if req.custom_subtitles is not None:
        CLIP_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
        saved_subs.write_text(
            json.dumps([s.model_dump() for s in req.custom_subtitles], ensure_ascii=False),
            encoding="utf-8",
        )

    new_duration = clip.duration
    video_url = clip.video_url
    thumb_url = clip.thumbnail_url

    if req.rerender_video:
        if clip.montage_mode != "best_moments":
            raise HTTPException(
                status_code=400,
                detail=(
                    "Le re-montage vidéo complet est réservé aux clips « Meilleurs Moments » "
                    "pour ne pas écraser ton montage spécial (Edit/Core, Morale 2D, Histoire ou Décryptage). "
                    "Utilise « Sauvegarder texte seul » pour modifier le titre, la légende et les hashtags."
                ),
            )

        edit_work_dir = WORK_DIR / f"edit-{uuid.uuid4().hex[:8]}"
        edit_work_dir.mkdir(parents=True, exist_ok=True)
        try:
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            tmp_mp4 = edit_work_dir / f"{clip_id}.mp4"
            tmp_thumb = edit_work_dir / f"{clip_id}.jpg"
            saved_slice = CLIP_SOURCES_DIR / f"{clip_id}.mp4"

            retention_bg_path = (
                resolve_retention_bg_video(req.retention_bg, req.retention_bg_url, edit_work_dir)
                if req.retention_bg != "none"
                else None
            )

            trim_unchanged = (
                abs(new_start - clip.start_time) < 0.25 and abs(new_end - clip.end_time) < 0.25
            )

            source_video: Path
            segments: List[TranscriptSegment]
            render_start: float
            render_end: float

            # Priority 1: Local saved raw clip slice -> 100% OFFLINE instant re-render (ZERO YouTube calls!)
            if saved_slice.exists() and _is_complete_av_file(saved_slice) and trim_unchanged:
                source_video = saved_slice
                render_start = 0.0
                render_end = max(4.0, clip.end_time - clip.start_time)
                if req.custom_subtitles is not None:
                    segments = req.custom_subtitles
                elif saved_subs.exists():
                    try:
                        segments = [TranscriptSegment(**s) for s in json.loads(saved_subs.read_text(encoding="utf-8"))]
                    except Exception:
                        segments = []
                else:
                    segments = []
            else:
                # Priority 2: Local YouTube cache (offline!) or re-download if needed
                try:
                    if not clip.source_url:
                        raise RuntimeError("NO_SOURCE_URL")
                    source_video, segments, _meta = _ensure_cached_source(
                        clip.source_url, edit_work_dir
                    )
                    render_start = new_start
                    render_end = new_end
                    if req.custom_subtitles is not None:
                        segments = [
                            TranscriptSegment(
                                start=round(new_start + s.start, 3),
                                end=round(new_start + s.end, 3),
                                text=s.text,
                            )
                            for s in req.custom_subtitles
                        ]
                except Exception:
                    # Priority 3: Graceful offline re-render from existing rendered MP4 (never fail with YouTube bot error!)
                    if not out_mp4.exists():
                        raise
                    local_copy = edit_work_dir / "existing_clip.mp4"
                    shutil.copy2(out_mp4, local_copy)
                    source_video = local_copy
                    render_start = 0.0
                    render_end = max(4.0, clip.duration)
                    segments = req.custom_subtitles if req.custom_subtitles is not None else []

            _, _, new_duration = render_tiktok_clip(
                source_video=source_video,
                segments=segments,
                start_time=render_start,
                end_time=render_end,
                output_mp4=tmp_mp4,
                output_thumb=tmp_thumb,
                caption_style=req.caption_style,
                framing_mode=req.framing_mode,
                pacing_speed=req.pacing_speed,
                hook_text=req.hook_text,
                add_hook_banner=req.title_overlay_mode != "none",
                title_overlay_mode=req.title_overlay_mode,
                watermark_text=req.watermark_text,
                auto_zoom=True,
                enhance_audio=True,
                work_dir=edit_work_dir,
                music_preset=req.music_preset,
                music_volume=req.music_volume,
                music_auto_duck=req.music_auto_duck,
                add_sfx_hook=True,
                clip_title=req.title,
                emotion_score=clip.score_breakdown.emotion,
                pacing_score=clip.score_breakdown.pacing,
                retention_bg_video=retention_bg_path,
            )
            if not tmp_mp4.exists() or tmp_mp4.stat().st_size < 10000:
                raise RuntimeError("Le fichier MP4 re-rendu est vide ou incomplet.")
            shutil.move(str(tmp_mp4), str(out_mp4))
            if tmp_thumb.exists() and tmp_thumb.stat().st_size > 500:
                shutil.move(str(tmp_thumb), str(out_thumb))

            bust = int(time.time())
            video_url = f"/media/clips/{clip_id}.mp4?v={bust}"
            if out_thumb.exists():
                thumb_url = f"/media/thumbs/{clip_id}.jpg?v={bust}"
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Erreur lors du re-montage : {exc}"
            )
        finally:
            shutil.rmtree(edit_work_dir, ignore_errors=True)

    updated = clip.model_copy(
        update={
            "title": req.title.strip() or clip.title,
            "hook_text": req.hook_text.strip(),
            "title_overlay_mode": req.title_overlay_mode,
            "watermark_text": req.watermark_text.strip(),
            "caption_text": req.caption_text,
            "hashtags": req.hashtags,
            "caption_style": req.caption_style,
            "framing_mode": req.framing_mode,
            "music_preset": req.music_preset,
            "start_time": round(new_start, 2),
            "end_time": round(new_end, 2),
            "duration": new_duration,
            "video_url": video_url,
            "thumbnail_url": thumb_url,
        }
    )
    clips[idx] = updated
    _save_clips_index(clips)
    return {"clip": updated.model_dump()}


@app.delete("/api/clips/{clip_id}")
def delete_clip(clip_id: str):
    _validate_clip_id(clip_id)
    with INDEX_LOCK:
        clips = _load_saved_clips()
        remaining = [c for c in clips if c.id != clip_id]
        _save_clips_index(remaining)
    for p in (
        CLIPS_DIR / f"{clip_id}.mp4",
        THUMBS_DIR / f"{clip_id}.jpg",
        CLIP_SOURCES_DIR / f"{clip_id}.mp4",
        CLIP_SOURCES_DIR / f"{clip_id}.json",
        COVERS_DIR / f"{clip_id}_cover.jpg",
    ):
        if p.exists():
            p.unlink(missing_ok=True)
    return {"deleted": clip_id}


# --- Auto-Publish Scheduler Endpoints (1 clip/day at TikTok FR Peak Times) ---


@app.get("/api/schedule")
def get_schedule():
    return {
        "items": [i.model_dump() for i in SCHEDULER.load_schedule()],
        "upcoming_peaks": SCHEDULER.get_upcoming_peak_slots(7),
        "config": SCHEDULER.load_config().model_dump(),
    }


@app.post("/api/schedule")
def schedule_clip(req: ScheduleClipRequest):
    clips = _load_saved_clips()
    clip = next((c for c in clips if c.id == req.clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    try:
        post = SCHEDULER.schedule_clip(clip, scheduled_at=req.scheduled_at)
    except ValueError:
        raise HTTPException(status_code=400, detail="Date de planification invalide.")
    return {"item": post.model_dump()}


@app.post("/api/schedule/auto-queue")
def auto_queue_schedule(req: AutoQueueRequest):
    created = SCHEDULER.auto_queue_clips(req.clip_ids)
    return {
        "created": [c.model_dump() for c in created],
        "items": [i.model_dump() for i in SCHEDULER.load_schedule()],
    }


@app.patch("/api/schedule/{item_id}")
def update_scheduled_post(item_id: str, req: UpdateScheduleRequest):
    items = SCHEDULER.load_schedule()
    idx = next((i for i, p in enumerate(items) if p.id == item_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Créneau introuvable")
    cur = items[idx]
    patch: Dict = {}
    if req.scheduled_at:
        try:
            norm_dt = parse_paris_dt(req.scheduled_at)
            norm_iso = norm_dt.isoformat()
        except ValueError:
            raise HTTPException(status_code=400, detail="Date de planification invalide.")
        if norm_iso != cur.scheduled_at:
            patch["scheduled_at"] = norm_iso
            patch["status"] = "scheduled"
            patch["last_error"] = None
    if req.caption_text is not None:
        patch["caption_text"] = req.caption_text
    if req.hashtags is not None:
        patch["hashtags"] = req.hashtags
    updated = cur.model_copy(update=patch) if patch else cur
    items[idx] = updated
    SCHEDULER.save_schedule(items)
    return {"item": updated.model_dump()}


@app.post("/api/schedule/{item_id}/publish-now")
def publish_scheduled_now(item_id: str):
    try:
        updated = SCHEDULER.publish_post_now(item_id)
        return {"item": updated.model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.delete("/api/schedule/{item_id}")
def delete_scheduled_post(item_id: str):
    items = SCHEDULER.load_schedule()
    remaining = [i for i in items if i.id != item_id]
    SCHEDULER.save_schedule(remaining)
    return {"deleted": item_id}


@app.get("/api/publish/config")
def get_publish_config():
    return SCHEDULER.load_config().model_dump()


@app.post("/api/publish/config")
def update_publish_config(req: UpdatePublishConfigRequest):
    try:
        return SCHEDULER.update_config(req).model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/publish/test")
def test_publish_channels():
    return SCHEDULER.send_test_ping()


@app.get("/api/trends")
def get_trends(
    niche: str = Query(default="all"),
    query: str = Query(default=""),
):
    if shutil.which("yt-dlp") is None:
        return {"suggestions": []}
    try:
        items = discover_viral_videos(niche=niche, query=query, limit=8)
        return {"suggestions": [i.model_dump() for i in items]}
    except Exception:
        return {"suggestions": []}
