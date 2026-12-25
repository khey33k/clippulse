"""Folder pack builder (MP4 + 9:16 miniature + description.txt) and Google Drive exporter."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from models import ClipModel


def resolve_rclone_bin() -> Optional[str]:
    for cand in ("/opt/homebrew/bin/rclone", "/usr/local/bin/rclone"):
        if Path(cand).exists():
            return cand
    return shutil.which("rclone")


def detect_rclone_drive_remote() -> str:
    """Returns the name of the first configured rclone Google Drive remote (e.g. 'clippulse_gdrive')."""
    rclone = resolve_rclone_bin()
    if not rclone:
        return ""
    try:
        res = subprocess.run(
            [rclone, "listremotes", "--long"],
            capture_output=True,
            text=True,
            check=False,
            timeout=6,
        )
    except Exception:
        return ""
    if res.returncode != 0:
        return ""
    fallback = ""
    for line in (res.stdout or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1].strip().lower() == "drive":
            name = parts[0].rstrip(":")
            if name == "clippulse_gdrive":
                return name
            if not fallback:
                fallback = name
    return fallback

DRIVE_FOLDER_URL_RE = re.compile(r"/folders/([A-Za-z0-9_-]{10,120})")
DRIVE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,120}$")

MODE_LABELS_FR: Dict[str, str] = {
    "best_moments": "Meilleurs Moments",
    "reportage_series": "Série Reportage",
    "sport_highlights": "Highlights Sport",
    "edit_core": "Edit / Core",
    "satisfying_ball": "Balle Satisfaisante",
    "story_voiceover": "Histoire Voix-Off",
    "music_breakdown": "Décryptage Clip",
    "motion_2d": "Morale 2D",
    "meme_pov": "Mème POV / Drôle",
}


def slugify_folder_name(text: str, max_len: int = 56) -> str:
    """Builds a clean, cross-platform folder/file name (no path traversal or invalid chars)."""
    raw = (text or "").strip()
    norm = unicodedata.normalize("NFKD", raw)
    ascii_only = norm.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9 _-]+", " ", ascii_only)
    cleaned = re.sub(r"[\s_-]+", "_", cleaned).strip("._-")
    if not cleaned:
        return "clip_viral"
    return cleaned[:max_len].rstrip("._-") or "clip_viral"


def extract_drive_folder_id(raw: str) -> str:
    """Accepts either a Google Drive folder URL or a bare folder ID."""
    s = (raw or "").strip()
    if not s:
        return ""
    m = DRIVE_FOLDER_URL_RE.search(s)
    if m:
        return m.group(1)
    if DRIVE_ID_RE.match(s):
        return s
    return ""


def _default_first_comment(clip: ClipModel) -> str:
    if clip.montage_mode == "reportage_series":
        return "Tu veux la suite tout de suite ? Commente « SUITE » et abonne-toi pour ne pas rater la partie suivante 👇"
    if clip.montage_mode == "sport_highlights":
        return "Note cette action sur 10 ! Qui méritait vraiment de gagner selon toi ? 👇🔥"
    if clip.montage_mode == "satisfying_ball":
        return "T'as reconnu le son avant le dernier anneau ? Écris le titre en commentaire 👇"
    if clip.montage_mode == "edit_core":
        return "Quel moment t'a donné le plus de frissons ? Dis-le en commentaire 👇"
    if clip.montage_mode == "music_breakdown":
        return "Tu avais remarqué ce détail caché dans le clip ? Dis-le en commentaire 👇"
    if clip.montage_mode == "motion_2d":
        return "Cette morale t'a parlé ? Note-la sur 10 en commentaire 👇"
    return "Honnêtement, tu aurais réagi comment à sa place ? Dis-le en commentaire 👇"


def build_clip_description_txt(
    clip: ClipModel,
    seo: Optional[Dict[str, Any]] = None,
    storage_dir: Optional[Path] = None,
) -> str:
    """Formats a ready-to-paste TikTok / Reels / Shorts publication sheet (with SEO pack when available)."""
    if seo is None and storage_dir is not None:
        try:
            from services.seo_pack import get_seo_pack

            seo = get_seo_pack(clip, storage_dir)
        except Exception:
            seo = None
    mode_label = MODE_LABELS_FR.get(clip.montage_mode, clip.montage_mode)
    hashtags_line = " ".join(tag.strip() for tag in (clip.hashtags or []) if tag.strip())
    caption_body = (clip.caption_text or clip.title or "").strip()
    full_caption = f"{caption_body}\n\n{hashtags_line}".strip() if hashtags_line else caption_body
    pinned = list((seo or {}).get("pinned_comments") or [])
    first_comment = pinned[0] if pinned else _default_first_comment(clip)
    sb = clip.score_breakdown
    dur_s = max(1, int(round(clip.duration or 0)))

    lines = [
        "====================================================================",
        "CLIPPULSE — FICHE DE PUBLICATION TIKTOK / REELS / SHORTS",
        "====================================================================",
        f"TITRE        : {clip.title}",
        f"ACCROCHE 3S  : {clip.hook_text or clip.title}",
        f"MODE         : {mode_label}",
        f"SCORE FYP    : {clip.viral_score}/100 (Hook {sb.hook} · Rétention {sb.retention} · Émotion {sb.emotion} · Rythme {sb.pacing})",
        f"DURÉE        : {dur_s}s",
        f"SIGNATURE    : {clip.watermark_text or '@clip.rd54'}",
    ]
    if clip.source_title:
        lines.append(f"SOURCE       : {clip.source_title}")
    if clip.source_url:
        lines.append(f"LIEN SOURCE  : {clip.source_url}")

    lines.extend(
        [
            "",
            "--------------------------------------------------------------------",
            "DESCRIPTION PRÊTE À COPIER-COLLER (LÉGENDE + HASHTAGS)",
            "--------------------------------------------------------------------",
            full_caption,
            "",
            "--------------------------------------------------------------------",
            "1ER COMMENTAIRE VIRAL À ÉPINGLER",
            "--------------------------------------------------------------------",
            first_comment,
            "",
        ]
    )

    if seo:
        titles = list(seo.get("title_variants") or [])
        kws = list(seo.get("search_keywords") or [])
        lines.extend(
            [
                "--------------------------------------------------------------------",
                "VARIANTES DE TITRE À TESTER (A/B)",
                "--------------------------------------------------------------------",
            ]
        )
        for i, t in enumerate(titles[:2], start=1):
            lines.append(f"{'AB'[i - 1]}. {t}")
        if kws:
            lines.extend(
                [
                    "",
                    "--------------------------------------------------------------------",
                    "MOTS-CLÉS SEO (barre de recherche TikTok — à glisser dans la légende)",
                    "--------------------------------------------------------------------",
                    ", ".join(kws),
                ]
            )
        if len(pinned) > 1:
            lines.extend(
                [
                    "",
                    "--------------------------------------------------------------------",
                    "AUTRES COMMENTAIRES À ÉPINGLER (alterne d'un jour à l'autre)",
                    "--------------------------------------------------------------------",
                ]
            )
            for c in pinned[1:3]:
                lines.append(f"• {c}")
        lines.append("")

    lines.extend(
        [
            "--------------------------------------------------------------------",
            "FICHIERS INCLUS DANS CE DOSSIER",
            "--------------------------------------------------------------------",
            "• video.mp4       — Vidéo verticale 9:16 prête à publier",
            "• miniature.jpg   — Miniature / Cover 9:16 (1080x1920)",
            "• description.txt — Cette fiche complète",
            "",
        ]
    )
    return "\n".join(lines)


def build_clip_pack_zip_file(
    clip: ClipModel,
    mp4_path: Path,
    cover_path: Path,
    storage_dir: Optional[Path] = None,
) -> Tuple[str, Path]:
    """
    Creates a temporary ZIP archive containing one folder `<slug>/` with:
    - video.mp4
    - miniature.jpg
    - description.txt
    Uses ZIP_STORED for MP4/JPG (already compressed) so packing takes < 0.1s.
    """
    folder_slug = slugify_folder_name(clip.title or clip.id)
    zip_filename = f"{folder_slug}.zip"
    tmp = tempfile.NamedTemporaryFile(prefix="cp_pack_", suffix=".zip", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()

    try:
        with zipfile.ZipFile(tmp_path, mode="w") as zf:
            if mp4_path.exists():
                zf.write(mp4_path, arcname=f"{folder_slug}/video.mp4", compress_type=zipfile.ZIP_STORED)
            if cover_path.exists():
                zf.write(cover_path, arcname=f"{folder_slug}/miniature.jpg", compress_type=zipfile.ZIP_STORED)
            desc_bytes = build_clip_description_txt(clip, storage_dir=storage_dir).encode("utf-8")
            zf.writestr(
                f"{folder_slug}/description.txt",
                desc_bytes,
                compress_type=zipfile.ZIP_DEFLATED,
            )
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return zip_filename, tmp_path


def build_batch_pack_zip_file(
    entries: List[Tuple[ClipModel, Path, Path]],
    pack_name: str = "ClipPulse_Dossier_Drive",
    storage_dir: Optional[Path] = None,
) -> Tuple[str, Path]:
    """
    Creates a temporary ZIP archive containing a root folder with:
    - 00_TOUTES_LES_DESCRIPTIONS.txt
    - 01_<slug>/video.mp4, miniature.jpg, description.txt
    - 02_<slug>/video.mp4, miniature.jpg, description.txt
    """
    root_slug = slugify_folder_name(pack_name, max_len=48)
    zip_filename = f"{root_slug}.zip"
    tmp = tempfile.NamedTemporaryFile(prefix="cp_batch_", suffix=".zip", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()

    master_blocks: List[str] = [
        "====================================================================",
        f"CLIPPULSE — PACK COMPLET ({len(entries)} VIDÉO{'S' if len(entries) > 1 else ''})",
        f"Généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')}",
        "====================================================================",
        "",
    ]

    try:
        with zipfile.ZipFile(tmp_path, mode="w") as zf:
            for idx, (clip, mp4_path, cover_path) in enumerate(entries, start=1):
                sub_slug = f"{idx:02d}_{slugify_folder_name(clip.title or clip.id, max_len=46)}"
                desc_txt = build_clip_description_txt(clip, storage_dir=storage_dir)
                if mp4_path.exists():
                    zf.write(
                        mp4_path,
                        arcname=f"{root_slug}/{sub_slug}/video.mp4",
                        compress_type=zipfile.ZIP_STORED,
                    )
                if cover_path.exists():
                    zf.write(
                        cover_path,
                        arcname=f"{root_slug}/{sub_slug}/miniature.jpg",
                        compress_type=zipfile.ZIP_STORED,
                    )
                zf.writestr(
                    f"{root_slug}/{sub_slug}/description.txt",
                    desc_txt.encode("utf-8"),
                    compress_type=zipfile.ZIP_DEFLATED,
                )
                master_blocks.append(f"### DOSSIER {sub_slug}")
                master_blocks.append(desc_txt)
                master_blocks.append("")

            zf.writestr(
                f"{root_slug}/00_TOUTES_LES_DESCRIPTIONS.txt",
                "\n".join(master_blocks).encode("utf-8"),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return zip_filename, tmp_path


def detect_local_cloud_dirs() -> List[Dict[str, str]]:
    """Detects official cloud-synced Drive folders on macOS (Google Drive, iCloud, OneDrive)."""
    found: List[Dict[str, str]] = []
    home = Path.home()

    cloud_storage = home / "Library" / "CloudStorage"
    if cloud_storage.exists():
        for entry in sorted(cloud_storage.iterdir()):
            if not entry.is_dir():
                continue
            name = entry.name
            if name.startswith("GoogleDrive-"):
                target = entry
                for sub in ("Mon Drive", "My Drive"):
                    if (entry / sub).is_dir():
                        target = entry / sub
                        break
                found.append(
                    {
                        "provider": "google_drive_desktop",
                        "label": f"Google Drive ({name.replace('GoogleDrive-', '')})",
                        "path": str(target),
                    }
                )
            elif name.startswith("OneDrive"):
                found.append(
                    {
                        "provider": "onedrive",
                        "label": name,
                        "path": str(entry),
                    }
                )

    icloud = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
    if icloud.is_dir():
        found.append(
            {
                "provider": "icloud_drive",
                "label": "iCloud Drive",
                "path": str(icloud),
            }
        )
    return found


def load_drive_config(storage_dir: Path) -> Dict[str, Any]:
    cfg_file = storage_dir / "drive_config.json"
    defaults: Dict[str, Any] = {
        "folder_name": "clip.rd54",
        "drive_folder_id": "",
        "local_sync_dir": "",
    }
    if cfg_file.exists():
        try:
            loaded = json.loads(cfg_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                defaults.update({k: v for k, v in loaded.items() if k in defaults})
        except Exception:
            pass

    detected = detect_local_cloud_dirs()
    auto_gdrive = next((d["path"] for d in detected if d["provider"] == "google_drive_desktop"), "")
    effective_local = (defaults.get("local_sync_dir") or "").strip() or auto_gdrive

    has_refresh = bool(
        os.getenv("GOOGLE_DRIVE_REFRESH_TOKEN", "").strip()
        and os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
        and os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
    )
    has_access = bool(os.getenv("GOOGLE_DRIVE_ACCESS_TOKEN", "").strip())
    has_oauth_client = bool(
        os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
        and os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
    )
    rclone_bin = resolve_rclone_bin()
    rclone_remote = detect_rclone_drive_remote() if rclone_bin else ""

    active_mode = "none"
    if has_refresh or has_access:
        active_mode = "google_api"
    elif rclone_remote:
        active_mode = "rclone"
    elif effective_local and Path(effective_local).is_dir():
        active_mode = "local_sync"

    return {
        "folder_name": (defaults.get("folder_name") or "clip.rd54").strip() or "clip.rd54",
        "drive_folder_id": (defaults.get("drive_folder_id") or "").strip(),
        "local_sync_dir": (defaults.get("local_sync_dir") or "").strip(),
        "effective_local_dir": effective_local,
        "detected_cloud_dirs": detected,
        "google_api_connected": has_refresh or has_access,
        "google_oauth_client_configured": has_oauth_client,
        "rclone_installed": bool(rclone_bin),
        "rclone_remote": rclone_remote,
        "active_mode": active_mode,
        "ready": active_mode != "none",
    }


def save_drive_config(
    storage_dir: Path,
    *,
    folder_name: Optional[str] = None,
    drive_folder_id_or_url: Optional[str] = None,
    local_sync_dir: Optional[str] = None,
) -> Dict[str, Any]:
    cfg_file = storage_dir / "drive_config.json"
    current = load_drive_config(storage_dir)
    next_cfg = {
        "folder_name": current["folder_name"],
        "drive_folder_id": current["drive_folder_id"],
        "local_sync_dir": current["local_sync_dir"],
    }
    if folder_name is not None:
        clean_name = re.sub(r"[/\\:*?\"<>|\r\n]+", "", folder_name).strip()
        next_cfg["folder_name"] = clean_name[:80] or "clip.rd54"
    if drive_folder_id_or_url is not None:
        raw_fid = drive_folder_id_or_url.strip()
        if raw_fid:
            parsed = extract_drive_folder_id(raw_fid)
            if not parsed:
                raise ValueError("Lien ou ID de dossier Google Drive invalide.")
            next_cfg["drive_folder_id"] = parsed
        else:
            next_cfg["drive_folder_id"] = ""
    if local_sync_dir is not None:
        raw_dir = local_sync_dir.strip()
        if raw_dir:
            resolved = Path(raw_dir).expanduser().resolve()
            home_resolved = Path.home().resolve()
            if not str(resolved).startswith(str(home_resolved)):
                raise ValueError("Le dossier de synchronisation doit se trouver dans ton dossier utilisateur.")
            if not resolved.exists() or not resolved.is_dir():
                raise ValueError(f"Dossier introuvable : {resolved}")
            next_cfg["local_sync_dir"] = str(resolved)
        else:
            next_cfg["local_sync_dir"] = ""

    tmp = cfg_file.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(next_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(cfg_file)
    return load_drive_config(storage_dir)


def _get_google_drive_access_token() -> str:
    """Obtains a valid OAuth access token via refresh_token or configured access_token."""
    refresh_token = os.getenv("GOOGLE_DRIVE_REFRESH_TOKEN", "").strip()
    client_id = os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
    if refresh_token and client_id and client_secret:
        with httpx.Client(timeout=20.0) as client:
            r = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            if r.status_code != 200:
                raise RuntimeError(
                    f"Impossible de rafraîchir le jeton Google Drive ({r.status_code}). Reconnecte Google Drive dans Moteur & App."
                )
            token = str(r.json().get("access_token") or "").strip()
            if token:
                return token

    direct = os.getenv("GOOGLE_DRIVE_ACCESS_TOKEN", "").strip()
    if direct:
        return direct
    raise RuntimeError("Compte Google Drive API non connecté.")


def _gdrive_create_folder(
    client: httpx.Client,
    headers: Dict[str, str],
    name: str,
    parent_id: Optional[str] = None,
) -> str:
    body: Dict[str, Any] = {
        "name": name,
        "mimeType": "application/vnd.google-apps.folder",
    }
    if parent_id:
        body["parents"] = [parent_id]
    r = client.post(
        "https://www.googleapis.com/drive/v3/files",
        headers={**headers, "Content-Type": "application/json"},
        json=body,
    )
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Erreur création dossier Drive ({r.status_code}) : {r.text[:200]}")
    return str(r.json()["id"])


def _gdrive_find_or_create_root_folder(
    client: httpx.Client,
    headers: Dict[str, str],
    folder_name: str,
    configured_id: str,
) -> str:
    if configured_id:
        check = client.get(
            f"https://www.googleapis.com/drive/v3/files/{configured_id}",
            headers=headers,
            params={"fields": "id,name,trashed"},
        )
        if check.status_code == 200 and not check.json().get("trashed"):
            return configured_id

    safe_q = folder_name.replace("'", "\\'")
    r = client.get(
        "https://www.googleapis.com/drive/v3/files",
        headers=headers,
        params={
            "q": f"name = '{safe_q}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false",
            "fields": "files(id,name)",
            "pageSize": 5,
        },
    )
    if r.status_code == 200:
        files = r.json().get("files") or []
        if files:
            return str(files[0]["id"])
    return _gdrive_create_folder(client, headers, folder_name)


def _gdrive_upload_file_resumable(
    client: httpx.Client,
    headers: Dict[str, str],
    *,
    filename: str,
    mime_type: str,
    parent_id: str,
    data: bytes,
) -> str:
    init_res = client.post(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable",
        headers={
            **headers,
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": mime_type,
            "X-Upload-Content-Length": str(len(data)),
        },
        json={"name": filename, "parents": [parent_id]},
    )
    if init_res.status_code not in (200, 201):
        raise RuntimeError(f"Erreur init upload Drive ({init_res.status_code}) : {init_res.text[:180]}")
    upload_url = init_res.headers.get("location")
    if not upload_url:
        raise RuntimeError("URL d'upload resumable Google Drive absente.")
    put_res = client.put(
        upload_url,
        headers={"Content-Type": mime_type, "Content-Length": str(len(data))},
        content=data,
        timeout=180.0,
    )
    if put_res.status_code not in (200, 201):
        raise RuntimeError(f"Erreur upload fichier Drive ({put_res.status_code}) : {put_res.text[:180]}")
    return str(put_res.json().get("id") or "")


def export_clips_to_drive(
    storage_dir: Path,
    entries: List[Tuple[ClipModel, Path, Path]],
    *,
    folder_label: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Exports one or multiple clips (each with video.mp4 + miniature.jpg + description.txt)
    into the user's configured Google Drive destination (API v3 or local synced Drive folder).
    """
    if not entries:
        raise ValueError("Aucun clip à exporter.")

    cfg = load_drive_config(storage_dir)
    if not cfg["ready"]:
        raise RuntimeError(
            "Google Drive n'est pas encore relié au moteur. Configure Google Drive (ou un dossier Drive synchronisé) dans « Moteur & App → Export Google Drive », ou utilise « Dossier (.zip) »."
        )

    root_folder_name = cfg["folder_name"] or "clip.rd54"
    single = len(entries) == 1
    default_sub = (
        slugify_folder_name(entries[0][0].title or entries[0][0].id, max_len=52)
        if single
        else slugify_folder_name(
            folder_label or f"Pack_{len(entries)}_clips_{datetime.now().strftime('%Y%m%d_%H%M')}",
            max_len=52,
        )
    )

    if cfg["active_mode"] == "google_api":
        token = _get_google_drive_access_token()
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(timeout=60.0) as client:
            parent_root_id = _gdrive_find_or_create_root_folder(
                client, headers, root_folder_name, cfg["drive_folder_id"]
            )
            batch_folder_id = _gdrive_create_folder(
                client, headers, default_sub, parent_id=parent_root_id
            )
            uploaded_files = 0
            master_blocks: List[str] = []

            for idx, (clip, mp4_path, cover_path) in enumerate(entries, start=1):
                target_folder_id = batch_folder_id
                sub_name = default_sub
                if not single:
                    sub_name = f"{idx:02d}_{slugify_folder_name(clip.title or clip.id, max_len=46)}"
                    target_folder_id = _gdrive_create_folder(
                        client, headers, sub_name, parent_id=batch_folder_id
                    )

                desc_txt = build_clip_description_txt(clip, storage_dir=storage_dir)
                if mp4_path.exists():
                    _gdrive_upload_file_resumable(
                        client,
                        headers,
                        filename="video.mp4",
                        mime_type="video/mp4",
                        parent_id=target_folder_id,
                        data=mp4_path.read_bytes(),
                    )
                    uploaded_files += 1
                if cover_path.exists():
                    _gdrive_upload_file_resumable(
                        client,
                        headers,
                        filename="miniature.jpg",
                        mime_type="image/jpeg",
                        parent_id=target_folder_id,
                        data=cover_path.read_bytes(),
                    )
                    uploaded_files += 1
                _gdrive_upload_file_resumable(
                    client,
                    headers,
                    filename="description.txt",
                    mime_type="text/plain; charset=utf-8",
                    parent_id=target_folder_id,
                    data=desc_txt.encode("utf-8"),
                )
                uploaded_files += 1
                master_blocks.append(f"### {sub_name}\n{desc_txt}\n")

            if not single and master_blocks:
                _gdrive_upload_file_resumable(
                    client,
                    headers,
                    filename="00_TOUTES_LES_DESCRIPTIONS.txt",
                    mime_type="text/plain; charset=utf-8",
                    parent_id=batch_folder_id,
                    data="\n".join(master_blocks).encode("utf-8"),
                )
                uploaded_files += 1

        return {
            "status": "ok",
            "method": "google_api",
            "folder_name": f"{root_folder_name}/{default_sub}",
            "folder_id": batch_folder_id,
            "folder_url": f"https://drive.google.com/drive/folders/{batch_folder_id}",
            "uploaded_clips": len(entries),
            "files_count": uploaded_files,
        }

    if cfg["active_mode"] == "rclone":
        rclone = resolve_rclone_bin()
        remote = cfg.get("rclone_remote", "")
        if not rclone or not remote:
            raise RuntimeError("Compte Google Drive (rclone) introuvable.")
        stage_root = Path(tempfile.mkdtemp(prefix="cp_rclone_"))
        files_written = 0
        master_blocks = []
        try:
            for idx, (clip, mp4_path, cover_path) in enumerate(entries, start=1):
                clip_dir = (
                    stage_root
                    if single
                    else stage_root
                    / f"{idx:02d}_{slugify_folder_name(clip.title or clip.id, max_len=46)}"
                )
                clip_dir.mkdir(parents=True, exist_ok=True)
                desc_txt = build_clip_description_txt(clip, storage_dir=storage_dir)
                if mp4_path.exists():
                    shutil.copy2(mp4_path, clip_dir / "video.mp4")
                    files_written += 1
                if cover_path.exists():
                    shutil.copy2(cover_path, clip_dir / "miniature.jpg")
                    files_written += 1
                (clip_dir / "description.txt").write_text(desc_txt, encoding="utf-8")
                files_written += 1
                master_blocks.append(f"### {clip_dir.name}\n{desc_txt}\n")

            if not single and master_blocks:
                (stage_root / "00_TOUTES_LES_DESCRIPTIONS.txt").write_text(
                    "\n".join(master_blocks), encoding="utf-8"
                )
                files_written += 1

            drive_fid = (cfg.get("drive_folder_id") or "").strip()
            if drive_fid:
                dest = f"{remote}:{default_sub}"
                cmd = [
                    rclone,
                    "copy",
                    str(stage_root),
                    dest,
                    "--drive-root-folder-id",
                    drive_fid,
                    "--transfers",
                    "2",
                    "--checkers",
                    "2",
                    "--retries",
                    "4",
                ]
            else:
                dest = f"{remote}:{root_folder_name}/{default_sub}"
                cmd = [
                    rclone,
                    "copy",
                    str(stage_root),
                    dest,
                    "--transfers",
                    "2",
                    "--checkers",
                    "2",
                    "--retries",
                    "4",
                ]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=600)
            if res.returncode != 0:
                err_txt = (res.stderr or res.stdout or "").strip()[:260]
                raise RuntimeError(f"Échec de l'envoi Google Drive : {err_txt}")

            # Resolve direct Drive subfolder ID if possible
            sub_url = f"https://drive.google.com/drive/folders/{drive_fid}" if drive_fid else ""
            try:
                id_cmd = [rclone, "lsjson", "--dirs-only", f"{remote}:"]
                if drive_fid:
                    id_cmd.extend(["--drive-root-folder-id", drive_fid])
                else:
                    id_cmd = [rclone, "lsjson", "--dirs-only", f"{remote}:{root_folder_name}"]
                id_res = subprocess.run(id_cmd, capture_output=True, text=True, check=False, timeout=15)
                if id_res.returncode == 0:
                    for item in json.loads(id_res.stdout or "[]"):
                        if item.get("Name") == default_sub and item.get("ID"):
                            sub_url = f"https://drive.google.com/drive/folders/{item['ID']}"
                            break
            except Exception:
                pass

            return {
                "status": "ok",
                "method": "rclone",
                "folder_name": f"{root_folder_name}/{default_sub}",
                "folder_url": sub_url,
                "uploaded_clips": len(entries),
                "files_count": files_written,
            }
        finally:
            shutil.rmtree(stage_root, ignore_errors=True)

    # Local cloud-synced folder export (Google Drive Desktop / iCloud Drive / OneDrive)
    base_sync = Path(cfg["effective_local_dir"]).expanduser().resolve()
    home_resolved = Path.home().resolve()
    if not str(base_sync).startswith(str(home_resolved)) or not base_sync.is_dir():
        raise RuntimeError("Dossier Drive local inaccessible ou invalide.")

    target_root = base_sync / root_folder_name / default_sub
    target_root.mkdir(parents=True, exist_ok=True)
    files_written = 0
    master_blocks = []

    for idx, (clip, mp4_path, cover_path) in enumerate(entries, start=1):
        clip_dir = (
            target_root
            if single
            else target_root / f"{idx:02d}_{slugify_folder_name(clip.title or clip.id, max_len=46)}"
        )
        clip_dir.mkdir(parents=True, exist_ok=True)
        desc_txt = build_clip_description_txt(clip, storage_dir=storage_dir)
        if mp4_path.exists():
            shutil.copy2(mp4_path, clip_dir / "video.mp4")
            files_written += 1
        if cover_path.exists():
            shutil.copy2(cover_path, clip_dir / "miniature.jpg")
            files_written += 1
        (clip_dir / "description.txt").write_text(desc_txt, encoding="utf-8")
        files_written += 1
        master_blocks.append(f"### {clip_dir.name}\n{desc_txt}\n")

    if not single and master_blocks:
        (target_root / "00_TOUTES_LES_DESCRIPTIONS.txt").write_text(
            "\n".join(master_blocks), encoding="utf-8"
        )
        files_written += 1

    drive_url = (
        f"https://drive.google.com/drive/folders/{cfg['drive_folder_id']}"
        if cfg.get("drive_folder_id")
        else ""
    )
    return {
        "status": "ok",
        "method": "local_sync",
        "folder_name": f"{root_folder_name}/{default_sub}",
        "folder_path": str(target_root),
        "folder_url": drive_url,
        "uploaded_clips": len(entries),
        "files_count": files_written,
    }
