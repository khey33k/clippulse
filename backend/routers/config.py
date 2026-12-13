"""Health, AI keys, YouTube session cookies, LAN network info, and Mac storage endpoints."""

import os
import shutil

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from core.state import (
    CACHE_DIR,
    CLIPS_DIR,
    CLIP_SOURCES_DIR,
    COVERS_DIR,
    INDEX_LOCK,
    STORAGE_DIR,
    THUMBS_DIR,
    WORK_DIR,
    dir_size_bytes,
    has_active_jobs,
    load_saved_clips,
    save_clips_index,
    write_env_key,
)
from services.analyzer import get_active_ai_provider
from services.security import read_upload_limited, sanitize_env_value
from services.viral_pack import detect_lan_ip

router = APIRouter(tags=["config"])


class AiKeyRequest(BaseModel):
    provider: str = "gemini"
    api_key: str = ""


class StorageCleanupRequest(BaseModel):
    target: str = "cache"  # "cache" | "old_clips"


class YoutubeCookiesRequest(BaseModel):
    browser: str = ""  # "" | "safari" | "chrome" | "brave" | "firefox"


@router.get("/api/health")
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


@router.post("/api/config/youtube-cookies")
def save_youtube_cookies_browser(payload: YoutubeCookiesRequest):
    b = payload.browser.strip().lower()
    if b not in ("", "safari", "chrome", "brave", "firefox", "edge", "chromium"):
        raise HTTPException(status_code=400, detail="Navigateur non supporté.")
    if b:
        os.environ["YTDLP_COOKIES_BROWSER"] = b
    else:
        os.environ.pop("YTDLP_COOKIES_BROWSER", None)
    write_env_key("YTDLP_COOKIES_BROWSER", b)
    return health()


@router.post("/api/config/youtube-cookies-file")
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
    write_env_key("YTDLP_COOKIES_BROWSER", "")
    return health()


@router.delete("/api/config/youtube-cookies-file")
def delete_youtube_cookies_file():
    (STORAGE_DIR / "youtube_cookies.txt").unlink(missing_ok=True)
    return health()


@router.post("/api/config/ai-key")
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
        write_env_key(env_name, key)
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Clé API invalide (caractères interdits)."
        )
    if key:
        os.environ[env_name] = key
    else:
        os.environ.pop(env_name, None)
    return health()


@router.get("/api/network/info")
def get_network_info():
    ip = detect_lan_ip()
    return {
        "lan_ip": ip,
        "api_lan_url": f"http://{ip}:8000",
        "app_lan_url": f"http://{ip}:8080",
    }


@router.get("/api/storage/stats")
def get_storage_stats():
    usage = shutil.disk_usage(STORAGE_DIR)
    cache_bytes = dir_size_bytes(CACHE_DIR)
    work_bytes = dir_size_bytes(WORK_DIR)
    clips_bytes = (
        dir_size_bytes(CLIPS_DIR)
        + dir_size_bytes(THUMBS_DIR)
        + dir_size_bytes(CLIP_SOURCES_DIR)
        + dir_size_bytes(COVERS_DIR)
    )
    clip_count = (
        len([p for p in CLIPS_DIR.glob("*.mp4") if p.is_file()])
        if CLIPS_DIR.exists()
        else 0
    )
    return {
        "disk_free_gb": round(usage.free / (1024**3), 2),
        "disk_total_gb": round(usage.total / (1024**3), 1),
        "cache_mb": round(cache_bytes / (1024**2), 1),
        "work_mb": round(work_bytes / (1024**2), 1),
        "clips_mb": round(clips_bytes / (1024**2), 1),
        "clip_files_count": clip_count,
        "total_app_mb": round(
            (cache_bytes + work_bytes + clips_bytes) / (1024**2), 1
        ),
    }


@router.post("/api/storage/cleanup")
def cleanup_storage(payload: StorageCleanupRequest):
    before_bytes = (
        dir_size_bytes(CACHE_DIR)
        + dir_size_bytes(WORK_DIR)
        + dir_size_bytes(CLIPS_DIR)
        + dir_size_bytes(CLIP_SOURCES_DIR)
    )

    active = has_active_jobs()
    if CACHE_DIR.exists() and not active:
        for child in CACHE_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
    if WORK_DIR.exists() and not active:
        for child in WORK_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)

    removed_clips = 0
    if payload.target == "old_clips":
        with INDEX_LOCK:
            existing = load_saved_clips()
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
            save_clips_index(existing[:5])

    after_bytes = (
        dir_size_bytes(CACHE_DIR)
        + dir_size_bytes(WORK_DIR)
        + dir_size_bytes(CLIPS_DIR)
        + dir_size_bytes(CLIP_SOURCES_DIR)
    )
    freed_mb = max(0.0, round((before_bytes - after_bytes) / (1024**2), 1))
    stats = get_storage_stats()
    return {
        "freed_mb": freed_mb,
        "removed_clips": removed_clips,
        **stats,
    }
