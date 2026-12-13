import subprocess
from pathlib import Path
from typing import Dict, Optional

from services.youtube import _ytdlp_cookie_args, _ytdlp_js_args, download_video_section

ASSETS_RETENTION_DIR = Path(__file__).resolve().parent.parent / "assets" / "retention"

PRESET_QUERIES: Dict[str, str] = {
    "gta_drive": "gta 5 mega ramp satisfying gameplay no copyright 4k",
    "minecraft_parkour": "minecraft parkour gameplay no copyright vertical",
    "drift_night": "night car drift neon tokyo cinematic 4k no copyright",
}


def get_custom_retention_path() -> Path:
    ASSETS_RETENTION_DIR.mkdir(parents=True, exist_ok=True)
    return ASSETS_RETENTION_DIR / "custom_file.mp4"


def resolve_retention_bg_video(
    preset: str,
    custom_url: str = "",
    work_dir: Optional[Path] = None,
) -> Optional[Path]:
    """
    Resolves and caches a clean 60s silent 720p satisfying background clip
    (GTA mega ramp, Minecraft parkour, Night Drift, custom uploaded MP4, or custom YT URL)
    for Split-Screen Retention mode.
    """
    if not preset or preset == "none":
        return None

    ASSETS_RETENTION_DIR.mkdir(parents=True, exist_ok=True)

    if preset == "custom_file":
        p = get_custom_retention_path()
        return p if p.exists() and p.stat().st_size > 20000 else None

    if preset == "custom_url" and custom_url.strip():
        target = (work_dir or ASSETS_RETENTION_DIR) / "custom_url_bg.mp4"
        try:
            return download_video_section(
                youtube_url=custom_url.strip(),
                start_sec=2.0,
                end_sec=65.0,
                out_mp4=target,
                max_height=720,
            )
        except Exception:
            return None

    cached = ASSETS_RETENTION_DIR / f"{preset}.mp4"
    if cached.exists() and cached.stat().st_size > 50000:
        return cached

    query = PRESET_QUERIES.get(preset)
    if not query:
        return None

    # Auto-fetch a clean 65s silent gameplay clip once and cache forever (~12 MB)
    try:
        from services.story_engine import _resolve_ytdlp_bin

        ytdlp = _resolve_ytdlp_bin()
        meta = subprocess.run(
            [
                ytdlp,
                *_ytdlp_js_args(),
                *_ytdlp_cookie_args(),
                "--no-playlist",
                "--flat-playlist",
                "--get-id",
                f"ytsearch3:{query}",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        ids = [ln.strip() for ln in meta.stdout.splitlines() if ln.strip()]
        for vid in ids[:3]:
            try:
                dl = download_video_section(
                    youtube_url=f"https://www.youtube.com/watch?v={vid}",
                    start_sec=25.0,
                    end_sec=90.0,
                    out_mp4=cached,
                    max_height=720,
                )
                if dl.exists() and dl.stat().st_size > 50000:
                    return dl
            except Exception:
                continue
    except Exception:
        pass
    return None
