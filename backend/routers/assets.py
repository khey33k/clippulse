"""Custom user audio (music presets & Edit/Core MP3) and split-screen retention video uploads."""

from pathlib import Path
import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from core.state import ALLOWED_MUSIC_PRESETS, STORAGE_DIR
from services.core_editor import CUSTOM_CORE_STEM, get_custom_core_audio_path
from services.music import ASSETS_MUSIC_DIR
from services.retention_bg import get_custom_retention_path
from services.security import read_upload_limited

MEME_MEDIA_DIR = STORAGE_DIR / "meme_media"

router = APIRouter(tags=["assets"])


@router.get("/api/music/custom")
def list_custom_music():
    ASSETS_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for p in ALLOWED_MUSIC_PRESETS:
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
                "size_mb": round(found.stat().st_size / (1024**2), 2) if found else 0.0,
            }
        )
    return {"tracks": items}


@router.post("/api/music/upload")
async def upload_custom_music(
    preset: str = Form(...),
    file: UploadFile = File(...),
):
    if preset not in ALLOWED_MUSIC_PRESETS:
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


@router.delete("/api/music/custom/{preset}")
def delete_custom_music(preset: str):
    if preset not in ALLOWED_MUSIC_PRESETS:
        raise HTTPException(status_code=400, detail="Preset musique invalide.")
    for ext in ("mp3", "wav", "m4a"):
        (ASSETS_MUSIC_DIR / f"{preset}.{ext}").unlink(missing_ok=True)
    return list_custom_music()


@router.get("/api/retention/status")
def get_retention_status():
    custom = get_custom_retention_path()
    return {
        "has_custom_file": custom.exists() and custom.stat().st_size > 20000,
        "custom_size_mb": round(custom.stat().st_size / (1024**2), 1)
        if custom.exists()
        else 0.0,
    }


@router.post("/api/retention/upload")
async def upload_retention_video(file: UploadFile = File(...)):
    ext = Path(file.filename or "gameplay.mp4").suffix.lower()
    if ext not in (".mp4", ".mov", ".mkv", ".webm"):
        raise HTTPException(
            status_code=400, detail="Format accepté : MP4, MOV, MKV ou WEBM."
        )
    try:
        data = await read_upload_limited(file, 150 * 1024 * 1024)
    except ValueError:
        raise HTTPException(status_code=400, detail="Vidéo invalide (max 150 Mo).")
    if len(data) < 10000:
        raise HTTPException(status_code=400, detail="Vidéo invalide (max 150 Mo).")
    dest = get_custom_retention_path()
    dest.write_bytes(data)
    return get_retention_status()


@router.get("/api/assets/core-audio")
def get_core_audio_status():
    p = get_custom_core_audio_path()
    return {
        "has_custom_audio": p is not None,
        "filename": p.name if p else None,
        "size_mb": round(p.stat().st_size / (1024**2), 2) if p else 0.0,
    }


@router.post("/api/assets/core-audio/upload")
async def upload_core_audio(file: UploadFile = File(...)):
    ext = Path(file.filename or "sound.mp3").suffix.lower()
    if ext not in (".mp3", ".wav", ".m4a"):
        raise HTTPException(
            status_code=400, detail="Format audio accepté : MP3, WAV ou M4A."
        )
    try:
        data = await read_upload_limited(file, 35 * 1024 * 1024)
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Fichier audio invalide (max 35 Mo)."
        )
    if len(data) < 2000:
        raise HTTPException(
            status_code=400, detail="Fichier audio invalide (max 35 Mo)."
        )
    ASSETS_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    for old_ext in ("mp3", "wav", "m4a"):
        (ASSETS_MUSIC_DIR / f"{CUSTOM_CORE_STEM}.{old_ext}").unlink(missing_ok=True)
    dest = ASSETS_MUSIC_DIR / f"{CUSTOM_CORE_STEM}{ext}"
    dest.write_bytes(data)
    return get_core_audio_status()


@router.post("/api/assets/meme-media")
async def upload_meme_media(file: UploadFile = File(...)):
    ext = Path(file.filename or "media.jpg").suffix.lower()
    image_exts = {".jpg", ".jpeg", ".png", ".webp"}
    video_exts = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
    if ext not in image_exts and ext not in video_exts:
        raise HTTPException(
            status_code=400,
            detail="Format accepté : JPG, PNG, WEBP, MP4, MOV ou WEBM.",
        )
    try:
        data = await read_upload_limited(file, 80 * 1024 * 1024)
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Fichier trop lourd (max 80 Mo)."
        )
    if len(data) < 512:
        raise HTTPException(status_code=400, detail="Fichier invalide ou vide.")

    MEME_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    # Keep storage tidy: prune oldest files beyond 60 uploads
    existing = sorted(
        (p for p in MEME_MEDIA_DIR.iterdir() if p.is_file()),
        key=lambda p: p.stat().st_mtime,
    )
    for old in existing[:-60]:
        old.unlink(missing_ok=True)

    media_id = f"mm-{uuid.uuid4().hex[:12]}"
    dest = MEME_MEDIA_DIR / f"{media_id}{ext}"
    dest.write_bytes(data)
    return {
        "id": media_id,
        "filename": Path(file.filename or dest.name).name,
        "kind": "image" if ext in image_exts else "video",
        "size_mb": round(len(data) / (1024**2), 2),
    }


@router.delete("/api/assets/core-audio")
def delete_core_audio():
    for ext in ("mp3", "wav", "m4a"):
        (ASSETS_MUSIC_DIR / f"{CUSTOM_CORE_STEM}.{ext}").unlink(missing_ok=True)
    return get_core_audio_status()
