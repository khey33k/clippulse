"""ClipPulse Video Engine API — FastAPI application entrypoint."""

import os
import re
import secrets

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from core.state import (
    CLIPS_DIR,
    COVERS_DIR,
    JOBS,
    SCHEDULER,
    STORAGE_DIR,
    THUMBS_DIR,
    load_saved_clips as _load_saved_clips,
    update_job as _update_job,
    validate_clip_id as _validate_clip_id,
)
from routers.assets import delete_custom_music, router as assets_router
from routers.autopilot import router as autopilot_router
from routers.clips import router as clips_router
from routers.config import router as config_router
from routers.drive import router as drive_router
from routers.factory import router as factory_router
from routers.jobs import router as jobs_router
from routers.schedule import router as schedule_router

app = FastAPI(title="ClipPulse Video Engine API", version="3.0.0")

# Jeton d'API optionnel : si CLIPPULSE_API_TOKEN est défini (recommandé dès que le
# backend est exposé sur Internet), toute route /api/* (sauf /api/health) exige
# l'en-tête « X-API-Key ». Sans variable, comportement local inchangé.
# IMPORTANT : enregistré AVANT CORSMiddleware afin que CORSMiddleware soit la
# couche externe (LIFO Starlette) et ajoute bien Access-Control-Allow-Origin sur
# les réponses 401 (indispensable pour Safari / Lovable).
_PUBLIC_API_PATHS = {"/api/health", "/api/drive/oauth/callback"}
# Lecture seule, chargées via <img>/<a> (impossible d'envoyer un en-tête) et déjà
# protégées par un identifiant de clip aléatoire, comme /media.
_PUBLIC_MEDIA_API = re.compile(r"^/api/clips/[A-Za-z0-9_-]{3,64}/(download|qr|cover|pack)$")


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


allowed_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Seuls les clips, miniatures, covers et médias mèmes sont servis publiquement. Le reste de STORAGE_DIR
# (youtube_cookies.txt, publish_config.json, drive_config.json, index, cache…) n'est JAMAIS exposé.
MEME_MEDIA_DIR = STORAGE_DIR / "meme_media"
MEME_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/media/clips", StaticFiles(directory=str(CLIPS_DIR)), name="media_clips")
app.mount("/media/thumbs", StaticFiles(directory=str(THUMBS_DIR)), name="media_thumbs")
app.mount("/media/covers", StaticFiles(directory=str(COVERS_DIR)), name="media_covers")
app.mount("/media/meme-media", StaticFiles(directory=str(MEME_MEDIA_DIR)), name="media_meme_media")

app.include_router(config_router)
app.include_router(assets_router)
app.include_router(jobs_router)
app.include_router(clips_router)
app.include_router(drive_router)
app.include_router(factory_router)
app.include_router(autopilot_router)
app.include_router(schedule_router)

__all__ = [
    "app",
    "STORAGE_DIR",
    "CLIPS_DIR",
    "JOBS",
    "SCHEDULER",
    "_load_saved_clips",
    "_update_job",
    "_validate_clip_id",
    "delete_custom_music",
]
