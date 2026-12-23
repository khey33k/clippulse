"""Autopilot: watches YouTube channels and auto-enqueues each new video in the Usine Auto.

Safe by design: disabled by default, baseline-only on first check (no surprise heavy job),
daily cap on enqueued videos, strict channel URL validation (youtube.com only).
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

from services.security import parse_youtube_video_id
from services.youtube import _ytdlp_cookie_args, _ytdlp_js_args

_HANDLE_RE = re.compile(r"^@[A-Za-z0-9._\-]{1,60}$")
_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_\-]{22}$")
_NAME_RE = re.compile(r"^[A-Za-z0-9._\-]{1,60}$")
_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}


def parse_channel_url(raw: str) -> Optional[str]:
    """Returns the canonical `/videos` tab URL of a YouTube channel, or None if invalid/unsafe."""
    text = (raw or "").strip()
    if not text or len(text) > 300 or any(c in text for c in "\r\n\t\x00 "):
        return None
    if _HANDLE_RE.match(text):
        text = f"https://www.youtube.com/{text}"
    elif "://" not in text:
        text = "https://" + text
    try:
        parsed = urlparse(text)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() not in _YT_HOSTS:
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        return None
    first = parts[0]
    if _HANDLE_RE.match(first):
        base = f"https://www.youtube.com/{first}"
    elif first == "channel" and len(parts) >= 2 and _CHANNEL_ID_RE.match(parts[1]):
        base = f"https://www.youtube.com/channel/{parts[1]}"
    elif first in ("c", "user") and len(parts) >= 2 and _NAME_RE.match(parts[1]):
        base = f"https://www.youtube.com/{first}/{parts[1]}"
    else:
        return None
    return base + "/videos"


class AutopilotManager:
    def __init__(
        self,
        storage_dir: Path,
        enqueue_fn: Optional[Callable[[Dict[str, Any]], Any]] = None,
    ) -> None:
        self.file = storage_dir / "autopilot.json"
        self.enqueue_fn = enqueue_fn
        self._lock = threading.RLock()
        self._worker_started = False
        self.enabled = False
        self.interval_hours = 3.0
        self.max_per_day = 2
        self.channels: List[Dict[str, Any]] = []
        self.log: List[Dict[str, Any]] = []
        self._load()

    # ---------- persistence ----------
    def _load(self) -> None:
        if not self.file.exists():
            return
        try:
            raw = json.loads(self.file.read_text(encoding="utf-8"))
            self.enabled = bool(raw.get("enabled", False))
            self.interval_hours = float(raw.get("interval_hours", 3.0))
            self.max_per_day = int(raw.get("max_per_day", 2))
            self.channels = list(raw.get("channels") or [])[:12]
            self.log = list(raw.get("log") or [])[-60:]
        except Exception:
            pass

    def _save(self) -> None:
        with self._lock:
            tmp = self.file.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(
                    {
                        "enabled": self.enabled,
                        "interval_hours": self.interval_hours,
                        "max_per_day": self.max_per_day,
                        "channels": self.channels,
                        "log": self.log[-60:],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            tmp.replace(self.file)

    def _log(self, kind: str, text: str) -> None:
        self.log.append(
            {"ts": datetime.now().isoformat(timespec="seconds"), "kind": kind, "text": text[:200]}
        )

    # ---------- public API ----------
    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "enabled": self.enabled,
                "interval_hours": self.interval_hours,
                "max_per_day": self.max_per_day,
                "enqueued_last_24h": self._enqueued_last_24h(),
                "channels": [dict(c) for c in self.channels],
                "log": list(reversed(self.log[-15:])),
            }

    def update_settings(
        self,
        enabled: Optional[bool] = None,
        interval_hours: Optional[float] = None,
        max_per_day: Optional[int] = None,
    ) -> None:
        with self._lock:
            if enabled is not None:
                self.enabled = bool(enabled)
                self._log("info", "Autopilot activé" if self.enabled else "Autopilot en pause")
            if interval_hours is not None:
                self.interval_hours = max(1.0, min(24.0, float(interval_hours)))
            if max_per_day is not None:
                self.max_per_day = max(1, min(10, int(max_per_day)))
            self._save()
        if self.enabled:
            self.ensure_worker()

    def add_channel(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        canonical = parse_channel_url(spec.get("url", ""))
        if not canonical:
            raise ValueError(
                "Lien de chaîne invalide (attendu : https://www.youtube.com/@nom, /channel/UC… ou @nom)."
            )
        with self._lock:
            if len(self.channels) >= 12:
                raise ValueError("Maximum 12 chaînes surveillées.")
            if any(c["channel_url"] == canonical for c in self.channels):
                raise ValueError("Cette chaîne est déjà surveillée.")
            label = (spec.get("label") or "").strip() or canonical.split("/")[3].lstrip("@")
            ch = {
                "id": f"ch-{uuid.uuid4().hex[:8]}",
                "channel_url": canonical,
                "label": label[:60],
                "mode": spec.get("mode") or "best_moments",
                "clip_count": int(spec.get("clip_count") or 3),
                "target_duration": int(spec.get("target_duration") or 40),
                "cover_style": spec.get("cover_style") or "mindset",
                "auto_schedule": bool(spec.get("auto_schedule", False)),
                "auto_export_drive": bool(spec.get("auto_export_drive", True)),
                "min_duration_sec": int(spec.get("min_duration_sec") or 240),
                "process_latest_now": bool(spec.get("process_latest_now", False)),
                "last_video_id": "",
                "last_video_title": "",
                "last_checked": None,
                "last_enqueued_at": None,
                "last_error": None,
            }
            self.channels.append(ch)
            self._log("info", f"Chaîne ajoutée : {ch['label']}")
            self._save()
        threading.Thread(target=self._check_channel_safe, args=(ch["id"],), daemon=True).start()
        return dict(ch)

    def remove_channel(self, channel_id: str) -> bool:
        with self._lock:
            before = len(self.channels)
            self.channels = [c for c in self.channels if c["id"] != channel_id]
            if len(self.channels) != before:
                self._save()
                return True
        return False

    def check_now(self) -> None:
        threading.Thread(target=self.check_all, kwargs={"force": True}, daemon=True).start()

    # ---------- core logic ----------
    def _enqueued_last_24h(self) -> int:
        limit = datetime.now() - timedelta(hours=24)
        n = 0
        for e in self.log:
            if e.get("kind") != "enqueued":
                continue
            try:
                if datetime.fromisoformat(e["ts"]) >= limit:
                    n += 1
            except Exception:
                continue
        return n

    def fetch_latest(self, channel_url: str, min_duration: int) -> Optional[Dict[str, Any]]:
        """Newest regular upload of the channel (skips shorts/live). Override-friendly for tests."""
        cmd = [
            "yt-dlp",
            *_ytdlp_js_args(),
            *_ytdlp_cookie_args(),
            "--extractor-args",
            "youtube:player_client=default,-visionos",
            "--flat-playlist",
            "--playlist-items",
            "1:6",
            "--dump-json",
            "--no-warnings",
            "--",
            channel_url,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=45)
        if res.returncode != 0 and not res.stdout.strip():
            raise RuntimeError((res.stderr or "yt-dlp a échoué").strip()[:160])
        for line in res.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue
            vid = str(item.get("id") or "")
            if not parse_youtube_video_id(vid):
                continue
            if "/shorts/" in str(item.get("url") or ""):
                continue
            if str(item.get("live_status") or "") in ("is_live", "is_upcoming"):
                continue
            dur = item.get("duration")
            if dur is not None and float(dur) < float(min_duration):
                continue
            return {"id": vid, "title": str(item.get("title") or "Nouvelle vidéo"), "duration": dur}
        return None

    def _check_channel_safe(self, channel_id: str) -> None:
        try:
            self.check_channel(channel_id)
        except Exception:
            pass

    def check_channel(self, channel_id: str) -> str:
        with self._lock:
            ch = next((c for c in self.channels if c["id"] == channel_id), None)
            if ch is None:
                return "unknown"
            url, min_dur = ch["channel_url"], ch["min_duration_sec"]

        try:
            latest = self.fetch_latest(url, min_dur)
            err: Optional[str] = None
        except Exception as exc:
            latest, err = None, str(exc)[:160]

        with self._lock:
            ch = next((c for c in self.channels if c["id"] == channel_id), None)
            if ch is None:
                return "unknown"
            ch["last_checked"] = datetime.now().isoformat(timespec="seconds")
            ch["last_error"] = err
            status = "none"
            if latest is not None:
                should_enqueue = False
                if not ch["last_video_id"]:
                    should_enqueue = bool(ch.get("process_latest_now"))
                    status = "baseline"
                elif latest["id"] != ch["last_video_id"]:
                    should_enqueue = True
                    status = "new"
                if should_enqueue:
                    if self._enqueued_last_24h() >= self.max_per_day:
                        self._log("info", f"Plafond {self.max_per_day}/jour atteint — {ch['label']} reporté")
                        self._save()
                        return "capped"
                    if self.enqueue_fn is None:
                        status = "no_queue"
                    else:
                        self.enqueue_fn(
                            {
                                "mode": ch["mode"],
                                "youtube_url": f"https://www.youtube.com/watch?v={latest['id']}",
                                "label": latest["title"][:60],
                                "clip_count": ch["clip_count"],
                                "target_duration": ch["target_duration"],
                                "cover_style": ch["cover_style"],
                                "auto_schedule": ch["auto_schedule"],
                                "auto_export_drive": ch["auto_export_drive"],
                                "source": "autopilot",
                            }
                        )
                        ch["last_enqueued_at"] = ch["last_checked"]
                        self._log("enqueued", f"{ch['label']} → {latest['title'][:70]}")
                        status = "enqueued"
                ch["last_video_id"] = latest["id"]
                ch["last_video_title"] = latest["title"][:90]
                ch["process_latest_now"] = False
            elif err:
                self._log("error", f"{ch['label']} : {err[:90]}")
            self._save()
            return status

    def check_all(self, force: bool = False) -> None:
        with self._lock:
            ids = [c["id"] for c in self.channels]
        for cid in ids:
            with self._lock:
                ch = next((c for c in self.channels if c["id"] == cid), None)
                if ch is None:
                    continue
                last = ch.get("last_checked")
            if not force and last:
                try:
                    if datetime.now() - datetime.fromisoformat(last) < timedelta(hours=self.interval_hours):
                        continue
                except Exception:
                    pass
            self._check_channel_safe(cid)

    def ensure_worker(self) -> None:
        with self._lock:
            if self._worker_started:
                return
            self._worker_started = True
        threading.Thread(target=self._loop, daemon=True, name="ClipPulseAutopilot").start()

    def _loop(self) -> None:
        time.sleep(20)
        while True:
            try:
                if self.enabled:
                    self.check_all(force=False)
            except Exception:
                pass
            time.sleep(120)
