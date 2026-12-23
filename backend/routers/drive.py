"""Folder pack (.zip) and Google Drive export endpoints + Drive OAuth/sync config."""

from __future__ import annotations

import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from core.state import (
    CLIPS_DIR,
    STORAGE_DIR,
    ensure_clip_cover,
    load_saved_clips,
    validate_clip_id,
    write_env_key,
)
from services.drive_export import (
    build_batch_pack_zip_file,
    export_clips_to_drive,
    load_drive_config,
    resolve_rclone_bin,
    save_drive_config,
)
from services.security import sanitize_env_value

router = APIRouter(tags=["drive"])

_OAUTH_STATES: Dict[str, Tuple[float, str]] = {}  # state -> (expires_at, redirect_uri)
_RCLONE_AUTH_LOCK = threading.Lock()
_RCLONE_AUTH_PROC: Optional[subprocess.Popen] = None


class DriveConfigUpdateRequest(BaseModel):
    folder_name: Optional[str] = None
    drive_folder_id: Optional[str] = None
    local_sync_dir: Optional[str] = None
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_access_token: Optional[str] = None
    clear_google_tokens: bool = False


class ExportPackRequest(BaseModel):
    clip_ids: List[str] = Field(default_factory=list, min_length=1, max_length=30)
    pack_name: str = ""


class ExportDriveRequest(BaseModel):
    clip_ids: List[str] = Field(default_factory=list, min_length=1, max_length=30)
    folder_label: str = ""


def _resolve_clip_entries(clip_ids: List[str]):
    for cid in clip_ids:
        validate_clip_id(cid)
    all_clips = {c.id: c for c in load_saved_clips()}
    entries = []
    for cid in clip_ids:
        clip = all_clips.get(cid)
        if clip is None:
            continue
        mp4_path = CLIPS_DIR / f"{cid}.mp4"
        if not mp4_path.exists():
            continue
        cover_path = ensure_clip_cover(clip, force=False)
        entries.append((clip, mp4_path, cover_path))
    if not entries:
        raise HTTPException(
            status_code=404,
            detail="Aucun fichier vidéo trouvé pour les clips sélectionnés.",
        )
    return entries


def _unlink_silent(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


@router.get("/api/config/drive")
def get_drive_config():
    return load_drive_config(STORAGE_DIR)


@router.post("/api/config/drive")
def update_drive_config(payload: DriveConfigUpdateRequest):
    if payload.clear_google_tokens:
        for key in ("GOOGLE_DRIVE_REFRESH_TOKEN", "GOOGLE_DRIVE_ACCESS_TOKEN"):
            os.environ.pop(key, None)
            write_env_key(key, "")

    secret_fields = (
        ("GOOGLE_DRIVE_CLIENT_ID", payload.google_client_id),
        ("GOOGLE_DRIVE_CLIENT_SECRET", payload.google_client_secret),
        ("GOOGLE_DRIVE_ACCESS_TOKEN", payload.google_access_token),
    )
    for env_name, raw_val in secret_fields:
        if raw_val is not None:
            try:
                clean = sanitize_env_value(raw_val.strip(), max_len=2048)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Valeur invalide pour {env_name}.")
            write_env_key(env_name, clean)
            if clean:
                os.environ[env_name] = clean
            else:
                os.environ.pop(env_name, None)

    try:
        return save_drive_config(
            STORAGE_DIR,
            folder_name=payload.folder_name,
            drive_folder_id_or_url=payload.drive_folder_id,
            local_sync_dir=payload.local_sync_dir,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/drive/oauth/start")
def start_drive_oauth(request: Request):
    client_id = os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=400,
            detail="Enregistre d'abord ton Client ID et Client Secret Google OAuth dans Moteur & App.",
        )
    base = str(request.base_url).rstrip("/")
    redirect_uri = f"{base}/api/drive/oauth/callback"
    state = secrets.token_urlsafe(24)
    now = time.time()
    for old_k in [k for k, (exp, _) in _OAUTH_STATES.items() if exp < now]:
        _OAUTH_STATES.pop(old_k, None)
    _OAUTH_STATES[state] = (now + 600.0, redirect_uri)

    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/drive.file",
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
    )
    return {
        "auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{params}",
        "redirect_uri": redirect_uri,
    }


@router.get("/api/drive/oauth/callback", response_class=HTMLResponse)
def finish_drive_oauth(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
):
    if error:
        return HTMLResponse(
            f"<html><body style='font-family:system-ui;background:#09090e;color:#fff;padding:40px'>"
            f"<h2>Connexion Google Drive annulée</h2><p>{error}</p></body></html>",
            status_code=400,
        )
    entry = _OAUTH_STATES.pop(state, None)
    if not entry or entry[0] < time.time() or not code:
        return HTMLResponse(
            "<html><body style='font-family:system-ui;background:#09090e;color:#fff;padding:40px'>"
            "<h2>Session OAuth expirée ou invalide</h2><p>Relance la connexion depuis ClipPulse.</p></body></html>",
            status_code=400,
        )
    _, redirect_uri = entry
    client_id = os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
    with httpx.Client(timeout=20.0) as client:
        r = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    if r.status_code != 200:
        return HTMLResponse(
            f"<html><body style='font-family:system-ui;background:#09090e;color:#fff;padding:40px'>"
            f"<h2>Erreur Google OAuth ({r.status_code})</h2><pre>{r.text[:400]}</pre></body></html>",
            status_code=400,
        )
    tok = r.json()
    refresh = str(tok.get("refresh_token") or "").strip()
    access = str(tok.get("access_token") or "").strip()
    if refresh:
        os.environ["GOOGLE_DRIVE_REFRESH_TOKEN"] = refresh
        write_env_key("GOOGLE_DRIVE_REFRESH_TOKEN", refresh)
    if access:
        os.environ["GOOGLE_DRIVE_ACCESS_TOKEN"] = access
        write_env_key("GOOGLE_DRIVE_ACCESS_TOKEN", access)
    return HTMLResponse(
        "<html><body style='font-family:system-ui;background:#09090e;color:#fff;padding:48px;text-align:center'>"
        "<h1 style='color:#25F4EE'>✓ Google Drive connecté à ClipPulse !</h1>"
        "<p style='color:#cbd5e1'>Tu peux fermer cet onglet et envoyer tes dossiers (vidéo + miniature + description) en 1 clic.</p>"
        "</body></html>"
    )


@router.post("/api/drive/rclone/connect")
def connect_drive_via_rclone():
    """
    Starts rclone's built-in official Google Drive OAuth flow (0 Google Cloud Console setup).
    Returns the localhost Google auth URL for the user to approve in their browser.
    """
    global _RCLONE_AUTH_PROC
    rclone = resolve_rclone_bin()
    if not rclone:
        raise HTTPException(
            status_code=503,
            detail="rclone n'est pas installé sur le Mac (lance `brew install rclone`).",
        )

    with _RCLONE_AUTH_LOCK:
        if _RCLONE_AUTH_PROC is not None and _RCLONE_AUTH_PROC.poll() is None:
            try:
                _RCLONE_AUTH_PROC.terminate()
                _RCLONE_AUTH_PROC.wait(timeout=3)
            except Exception:
                try:
                    _RCLONE_AUTH_PROC.kill()
                except Exception:
                    pass
            _RCLONE_AUTH_PROC = None

        proc = subprocess.Popen(
            [
                rclone,
                "config",
                "create",
                "clippulse_gdrive",
                "drive",
                "scope",
                "drive",
                "config_is_local",
                "true",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        _RCLONE_AUTH_PROC = proc

    url_box: Dict[str, str] = {"url": "", "log": ""}
    found_ev = threading.Event()

    def _reader() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                url_box["log"] += line
                m = re.search(r"(http://127\.0\.0\.1:\d+/auth\S*)", line)
                if m and not url_box["url"]:
                    url_box["url"] = m.group(1).strip()
                    found_ev.set()
        except Exception:
            pass
        finally:
            found_ev.set()

    threading.Thread(target=_reader, daemon=True).start()

    def _watchdog() -> None:
        try:
            proc.wait(timeout=240)
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()
            except Exception:
                pass

    threading.Thread(target=_watchdog, daemon=True).start()

    found_ev.wait(timeout=12.0)
    if not url_box["url"]:
        raise HTTPException(
            status_code=500,
            detail=f"Impossible d'initialiser la connexion Google Drive : {url_box['log'][:240]}",
        )
    return {"auth_url": url_box["url"], "status": "waiting_browser"}


@router.delete("/api/drive/rclone/disconnect")
def disconnect_drive_rclone():
    rclone = resolve_rclone_bin()
    if rclone:
        subprocess.run(
            [rclone, "config", "delete", "clippulse_gdrive"],
            capture_output=True,
            check=False,
            timeout=10,
        )
    return load_drive_config(STORAGE_DIR)


@router.post("/api/clips/export-pack")
def export_clips_pack_zip(req: ExportPackRequest):
    entries = _resolve_clip_entries(req.clip_ids)
    default_name = (
        req.pack_name.strip()
        or (entries[0][0].title if len(entries) == 1 else f"ClipPulse_Pack_{len(entries)}_clips")
    )
    zip_name, tmp_zip = build_batch_pack_zip_file(entries, pack_name=default_name, storage_dir=STORAGE_DIR)
    return FileResponse(
        path=str(tmp_zip),
        media_type="application/zip",
        filename=zip_name,
        background=BackgroundTask(_unlink_silent, tmp_zip),
    )


@router.post("/api/clips/export-drive")
def export_clips_drive(req: ExportDriveRequest):
    entries = _resolve_clip_entries(req.clip_ids)
    try:
        return export_clips_to_drive(
            STORAGE_DIR,
            entries,
            folder_label=req.folder_label.strip() or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
