import json
import os
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel

from models import ClipModel, CreateJobRequest, JobResponse, ScoreBreakdown
from services.analyzer import detect_viral_scenes, get_active_ai_provider
from services.editor import render_tiktok_clip
from services.trends import discover_viral_videos
from services.youtube import download_video, fetch_transcript, fetch_video_metadata

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
CLIPS_DIR = STORAGE_DIR / "clips"
THUMBS_DIR = STORAGE_DIR / "thumbs"
WORK_DIR = STORAGE_DIR / "work"
CLIPS_INDEX = STORAGE_DIR / "clips_index.json"

for d in (STORAGE_DIR, CLIPS_DIR, THUMBS_DIR, WORK_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="ClipPulse Video Engine API", version="1.1.0")

allowed_origins = os.getenv("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory=str(STORAGE_DIR)), name="media")

JOBS: Dict[str, JobResponse] = {}
INDEX_LOCK = threading.Lock()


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
        CLIPS_INDEX.write_text(
            json.dumps([c.model_dump() for c in clips], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def _append_clips(new_clips: List[ClipModel]) -> None:
    existing = _load_saved_clips()
    _save_clips_index(new_clips + existing)


def _update_job(job_id: str, **kwargs) -> None:
    current = JOBS[job_id]
    updated = current.model_copy(update=kwargs)
    JOBS[job_id] = updated


def _run_pipeline(job_id: str, req: CreateJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        _update_job(
            job_id,
            status="downloading",
            progress=10,
            step_label="Analyse des métadonnées YouTube...",
        )
        meta = fetch_video_metadata(req.youtube_url)
        _update_job(
            job_id,
            source_title=meta["title"],
            source_thumbnail=meta["thumbnail"],
            source_channel=meta["channel"],
            progress=18,
            step_label="Téléchargement de la vidéo HD...",
        )

        source_video = download_video(req.youtube_url, job_work_dir)

        _update_job(
            job_id,
            status="transcribing",
            progress=40,
            step_label="Extraction des sous-titres & timestamps...",
        )
        segments, _transcript_source = fetch_transcript(
            req.youtube_url, job_work_dir, meta["duration"]
        )

        _update_job(
            job_id,
            status="analyzing",
            progress=58,
            step_label=f"Détection IA des {req.clip_count} meilleures scènes virales...",
        )
        scenes = detect_viral_scenes(
            segments=segments,
            video_duration=meta["duration"],
            min_duration=req.min_duration,
            max_duration=req.max_duration,
            clip_count=req.clip_count,
            source_title=meta["title"],
            target_platform=req.target_platform,
        )

        rendered_clips: List[ClipModel] = []
        total_scenes = max(1, len(scenes))

        for idx, scene in enumerate(scenes):
            pct = 62 + ((idx) / total_scenes) * 34
            _update_job(
                job_id,
                status="rendering",
                progress=round(pct, 1),
                step_label=f"Montage 9:16 + mixage musique — Clip {idx + 1}/{total_scenes}...",
            )
            clip_id = f"clip-{uuid.uuid4().hex[:10]}"
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            sb = scene.get("score_breakdown") or {}

            _, _, final_dur = render_tiktok_clip(
                source_video=source_video,
                segments=segments,
                start_time=scene["start_time"],
                end_time=scene["end_time"],
                output_mp4=out_mp4,
                output_thumb=out_thumb,
                caption_style=req.caption_style,
                framing_mode=req.framing_mode,
                pacing_speed=req.pacing_speed,
                hook_text=scene["hook_text"],
                add_hook_banner=req.add_hook_banner,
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
                    start_time=scene["start_time"],
                    end_time=scene["end_time"],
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


class AiKeyRequest(BaseModel):
    provider: str = "gemini"
    api_key: str = ""


def _write_env_key(env_name: str, value: str) -> None:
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


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "yt_dlp": shutil.which("yt-dlp") is not None,
        "ai_provider": get_active_ai_provider(),
        "has_gemini_key": bool(os.getenv("GEMINI_API_KEY")),
        "has_openai_key": bool(os.getenv("OPENAI_API_KEY")),
        "music_engine": True,
        "version": "1.1.0",
    }


@app.post("/api/config/ai-key")
def save_ai_key(payload: AiKeyRequest):
    provider = payload.provider.strip().lower()
    key = payload.api_key.strip()
    if provider not in ("gemini", "openai"):
        raise HTTPException(status_code=400, detail="Provider invalide (gemini ou openai).")

    env_name = "GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY"
    if key:
        os.environ[env_name] = key
    else:
        os.environ.pop(env_name, None)

    _write_env_key(env_name, key)
    return health()


@app.post("/api/jobs")
def create_job(req: CreateJobRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503,
            detail="ffmpeg ou yt-dlp n'est pas installé sur le serveur backend.",
        )

    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = JobResponse(
        job_id=job_id,
        status="queued",
        progress=5,
        step_label="Initialisation du pipeline...",
        clips=[],
    )

    worker = threading.Thread(target=_run_pipeline, args=(job_id, req), daemon=True)
    worker.start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job introuvable")
    return JOBS[job_id]


@app.get("/api/clips")
def list_clips():
    return {"clips": [c.model_dump() for c in _load_saved_clips()]}


@app.delete("/api/clips/{clip_id}")
def delete_clip(clip_id: str):
    clips = _load_saved_clips()
    remaining = [c for c in clips if c.id != clip_id]
    _save_clips_index(remaining)
    for p in (CLIPS_DIR / f"{clip_id}.mp4", THUMBS_DIR / f"{clip_id}.jpg"):
        if p.exists():
            p.unlink(missing_ok=True)
    return {"deleted": clip_id}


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
