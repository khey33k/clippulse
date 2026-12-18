"""Helpers de sécurité partagés (validation d'URL, .env, uploads).

Objectifs :
- ne jamais passer une chaîne fournie par l'utilisateur telle quelle à yt-dlp
  (injection d'options type ``--exec=...``) ;
- empêcher les webhooks de viser le réseau interne (SSRF) ;
- empêcher l'injection de variables dans le fichier ``.env`` ;
- borner la mémoire utilisée par les uploads.
"""

from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import socket
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
_YOUTUBE_HOSTS = {"youtu.be", "youtube.com", "youtube-nocookie.com"}
_PATH_PREFIXES = ("shorts", "live", "embed", "v")


def _is_youtube_host(host: str) -> bool:
    host = (host or "").lower().rstrip(".")
    return any(host == h or host.endswith("." + h) for h in _YOUTUBE_HOSTS)


def parse_youtube_video_id(raw: str) -> Optional[str]:
    """Retourne l'ID vidéo (11 car.) ou None si l'entrée n'est pas un lien YouTube strict."""
    text = (raw or "").strip()
    if not text or len(text) > 2048 or any(c in text for c in "\r\n\t\x00 "):
        return None
    if _VIDEO_ID_RE.fullmatch(text):
        return text
    if "://" not in text:
        text = "https://" + text
    try:
        parsed = urlparse(text)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not _is_youtube_host(parsed.hostname or ""):
        return None
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    candidate: Optional[str] = None
    if host in ("youtu.be", "www.youtu.be"):
        candidate = parts[0] if parts else None
    elif parts and parts[0] == "watch":
        candidate = (parse_qs(parsed.query).get("v") or [None])[0]
    elif len(parts) >= 2 and parts[0] in _PATH_PREFIXES:
        candidate = parts[1]
    if candidate and _VIDEO_ID_RE.fullmatch(candidate):
        return candidate
    return None


def canonical_youtube_url(raw: str) -> str:
    """URL canonique reconstruite à partir de l'ID : seule valeur transmise à yt-dlp."""
    vid = parse_youtube_video_id(raw)
    if not vid:
        raise ValueError("Lien YouTube invalide.")
    return f"https://www.youtube.com/watch?v={vid}"


def sanitize_env_value(value: str, max_len: int = 4096) -> str:
    """Refuse retours à la ligne / caractères de contrôle (injection dans .env)."""
    v = (value or "").strip()
    if len(v) > max_len or any(ord(c) < 32 or ord(c) == 127 for c in v):
        raise ValueError("Valeur invalide (caractères de contrôle ou trop longue).")
    return v


def _is_public_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_global and not addr.is_multicast


def validate_public_http_url(
    url: str, *, resolve_dns: bool = True, allow_private: bool = False
) -> str:
    """Valide une URL : http(s) uniquement. Par défaut (webhooks appelés par le serveur),
    refuse aussi les réseaux privés/locaux (SSRF). ``allow_private=True`` pour les URL
    simplement affichées/insérées dans des liens (ex. public_base_url en LAN)."""
    u = (url or "").strip()
    if not u:
        return ""
    try:
        parsed = urlparse(u)
    except ValueError:
        raise ValueError("URL invalide.")
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("L'URL doit commencer par http:// ou https://.")
    if parsed.username or parsed.password:
        raise ValueError("Les identifiants dans l'URL ne sont pas autorisés.")
    if allow_private:
        return u
    host = parsed.hostname
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if not _is_public_ip(str(literal)):
            raise ValueError("Cette adresse (réseau privé/local) n'est pas autorisée.")
        return u
    if host.lower() in ("localhost",) or host.lower().endswith((".local", ".internal", ".localhost")):
        raise ValueError("Cette adresse (réseau privé/local) n'est pas autorisée.")
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror:
            raise ValueError("Nom de domaine introuvable.")
        for info in infos:
            if not _is_public_ip(info[4][0]):
                raise ValueError("Cette adresse (réseau privé/local) n'est pas autorisée.")
    return u


async def save_upload_atomically(
    file, path: Path, max_bytes: int, min_bytes: int = 0,
    chunk_size: int = 1024 * 1024,
) -> int:
    """Stream an upload to a temporary file and replace the destination on success."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    total = 0
    try:
        with os.fdopen(fd, "wb") as stream:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("Fichier trop volumineux.")
                await asyncio.to_thread(stream.write, chunk)
            if total < min_bytes:
                raise ValueError("Fichier trop petit.")
            await asyncio.to_thread(stream.flush)
            await asyncio.to_thread(os.fsync, stream.fileno())
        os.replace(temp_name, path)
        return total
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass


async def read_upload_limited(file, max_bytes: int, chunk_size: int = 1024 * 1024) -> bytes:
    """Lit un UploadFile par blocs et s'arrête dès que la taille max est dépassée."""
    buf = bytearray()
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise ValueError("Fichier trop volumineux.")
    return bytes(buf)
