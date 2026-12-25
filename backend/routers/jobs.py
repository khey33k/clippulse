"""Job creation, status polling, AI idea generators, and YouTube viral trends discovery."""

import shutil
import threading
import uuid

from fastapi import APIRouter, HTTPException, Query

from core.state import get_job_by_id, register_job
from models import (
    CreateEditCoreRequest,
    CreateJobRequest,
    CreateMemeJobRequest,
    CreateMoraleJobRequest,
    CreateMusicBreakdownRequest,
    CreateReportageSeriesRequest,
    CreateSatisfyingJobRequest,
    CreateSeriesJobRequest,
    CreateSportHighlightsRequest,
    CreateStoryJobRequest,
    JobResponse,
    SportCategory,
)
from pipelines.story_pipelines import (
    run_meme_pov_pipeline,
    run_morale_pipeline,
    run_satisfying_pipeline,
    run_series_pipeline,
    run_story_pipeline,
)
from pipelines.video_pipelines import (
    run_best_moments_pipeline,
    run_edit_core_pipeline,
    run_music_breakdown_pipeline,
    run_reportage_series_pipeline,
    run_sport_highlights_pipeline,
)
from services.meme_renderer import auto_find_meme_media, generate_meme_ideas
from services.motion_explainer import generate_morale_ideas
from services.sport_highlights import search_yesterday_sport_highlights
from services.story_engine import generate_story_ideas
from services.trends import discover_viral_videos

router = APIRouter(tags=["jobs"])


@router.get("/api/morale/ideas")
def get_morale_ideas(category: str = Query(default="all")):
    return {"ideas": generate_morale_ideas(category=category)}


@router.get("/api/story/ideas")
def get_story_ideas(category: str = Query(default="all")):
    return {"ideas": generate_story_ideas(category=category)}


@router.get("/api/meme/ideas")
def get_meme_ideas(category: str = Query(default="all")):
    return {"ideas": generate_meme_ideas(category=category)}


@router.get("/api/highlights/yesterday")
def get_yesterday_sport_highlights(
    sport: SportCategory = Query(default="all"),
    query: str = Query(default=""),
    limit: int = Query(default=8, ge=2, le=12),
):
    return search_yesterday_sport_highlights(sport=sport, query=query, limit=limit)


@router.post("/api/meme/auto-media")
def find_meme_auto_media(payload: dict):
    from core.state import STORAGE_DIR

    caption = str(payload.get("caption_text") or "").strip()
    if len(caption) < 2:
        raise HTTPException(
            status_code=400, detail="Écris d'abord une phrase drôle pour chercher les médias."
        )
    prefer_kind = "video" if payload.get("prefer_kind") == "video" else "image"
    effect_style = str(payload.get("effect_style") or "split_reaction")
    need_second = bool(payload.get("need_second", effect_style != "classic"))
    result = auto_find_meme_media(
        caption_text=caption,
        media_dir=STORAGE_DIR / "meme_media",
        prefer_kind=prefer_kind,
        need_second=need_second,
        effect_style=effect_style,
    )
    if not result.get("media_1"):
        raise HTTPException(
            status_code=502,
            detail="Impossible de trouver un visuel en ligne pour le moment. Réessaie ou importe ta propre photo/vidéo.",
        )
    return result


@router.get("/api/trends")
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


@router.post("/api/jobs/edit-core")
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
    register_job(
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
        target=run_edit_core_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/morale")
def create_morale_job(req: CreateMoraleJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.topic.strip() and not req.youtube_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Choisis une parabole suggérée, écris ton idée ou colle un lien YouTube.",
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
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
        target=run_morale_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/story")
def create_story_job(req: CreateStoryJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.topic.strip() and not req.youtube_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Indique une idée d'histoire, choisis une suggestion ou colle un lien YouTube.",
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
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
        target=run_story_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/music-breakdown")
def create_music_breakdown_job(req: CreateMusicBreakdownRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503, detail="ffmpeg ou yt-dlp non installé."
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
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
        target=run_music_breakdown_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs")
def create_job(req: CreateJobRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503,
            detail="ffmpeg ou yt-dlp n'est pas installé sur le serveur backend.",
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label="Initialisation du pipeline...",
            clips=[],
        ),
    )
    threading.Thread(
        target=run_best_moments_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/series")
def create_series_job(req: CreateSeriesJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.theme.strip():
        raise HTTPException(status_code=400, detail="Indique le thème de ta série.")

    job_id = uuid.uuid4().hex[:12]
    register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label=f"Lancement de la série ({req.episode_count} épisodes)...",
            clips=[],
        ),
    )
    threading.Thread(
        target=run_series_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/satisfying")
def create_satisfying_job(req: CreateSatisfyingJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if req.music_style == "youtube_sound" and not req.music_youtube_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Colle un lien YouTube de son/musique ou choisis une ambiance intégrée.",
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label=f"Initialisation Spirale Néon ({req.ring_count} anneaux)...",
            clips=[],
        ),
    )
    threading.Thread(
        target=run_satisfying_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/reportage-series")
def create_reportage_series_job(req: CreateReportageSeriesRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503,
            detail="ffmpeg ou yt-dlp n'est pas installé sur le serveur backend.",
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label=f"Initialisation Série Reportage ({req.part_count} parties)...",
            clips=[],
        ),
    )
    threading.Thread(
        target=run_reportage_series_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/sport-highlights")
def create_sport_highlights_job(req: CreateSportHighlightsRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503,
            detail="ffmpeg ou yt-dlp n'est pas installé sur le serveur backend.",
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label=f"Initialisation Highlights Sport ({req.part_count} clips)...",
            clips=[],
        ),
    )
    threading.Thread(
        target=run_sport_highlights_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.post("/api/jobs/meme")
def create_meme_job(req: CreateMemeJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.caption_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Écris une phrase drôle ou clique une idée IA.",
        )

    job_id = uuid.uuid4().hex[:12]
    register_job(
        job_id,
        JobResponse(
            job_id=job_id,
            status="queued",
            progress=5,
            step_label="Initialisation du Studio Mème POV / Drôle...",
            clips=[],
        ),
    )
    threading.Thread(
        target=run_meme_pov_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@router.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str):
    job = get_job_by_id(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job introuvable")
    return job
