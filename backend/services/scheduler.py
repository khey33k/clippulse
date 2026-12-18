import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx

from services.security import sanitize_env_value, validate_public_http_url

from models import (
    ClipModel,
    PublishConfigModel,
    ScheduledPostModel,
    UpdatePublishConfigRequest,
)

PARIS_TZ = ZoneInfo("Europe/Paris")


def parse_paris_dt(iso_str: str) -> datetime:
    """Safely parses ISO-8601 strings (naive, offset, or trailing Z) into Europe/Paris tz."""
    dt = datetime.fromisoformat(iso_str.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=PARIS_TZ)
    return dt.astimezone(PARIS_TZ)

# Optimal TikTok France peak view slots per weekday (0=Monday .. 6=Sunday)
TIKTOK_FR_PEAK_SLOTS: Dict[int, Tuple[int, int, str, int]] = {
    0: (18, 30, "Lun 18h30 • Sortie travail/cours", 94),
    1: (19, 0, "Mar 19h00 • Pic soirée TikTok", 97),
    2: (18, 0, "Mer 18h00 • Pic mercredi", 96),
    3: (19, 15, "Jeu 19h15 • Pic pré-week-end", 98),
    4: (17, 45, "Ven 17h45 • Départ week-end", 95),
    5: (11, 30, "Sam 11h30 • Matinée scroll", 93),
    6: (19, 0, "Dim 19h00 • Pic max dimanche soir", 99),
}


class AutoPublishScheduler:
    def __init__(
        self,
        storage_dir: Path,
        clips_dir: Path,
        get_clips_fn: Callable[[], List[ClipModel]],
        write_env_fn: Callable[[str, str], None],
    ):
        self.storage_dir = storage_dir
        self.clips_dir = clips_dir
        self.get_clips_fn = get_clips_fn
        self.write_env_fn = write_env_fn
        self.schedule_file = storage_dir / "schedule_index.json"
        self.config_file = storage_dir / "publish_config.json"
        self._lock = threading.RLock()
        self._started = False

    def load_schedule(self) -> List[ScheduledPostModel]:
        with self._lock:
            if not self.schedule_file.exists():
                return []
            try:
                raw = json.loads(self.schedule_file.read_text(encoding="utf-8"))
                return [ScheduledPostModel(**item) for item in raw]
            except Exception:
                return []

    def save_schedule(self, items: List[ScheduledPostModel]) -> None:
        with self._lock:
            items_sorted = sorted(items, key=lambda x: x.scheduled_at)
            self.schedule_file.write_text(
                json.dumps(
                    [i.model_dump() for i in items_sorted],
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

    def load_config(self) -> PublishConfigModel:
        data: Dict = {}
        if self.config_file.exists():
            try:
                data = json.loads(self.config_file.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        return PublishConfigModel(
            timezone=data.get("timezone", "Europe/Paris"),
            posts_per_day=int(data.get("posts_per_day", 1)),
            public_base_url=data.get("public_base_url", ""),
            ntfy_topic=data.get("ntfy_topic", ""),
            webhook_url=data.get("webhook_url", ""),
            tiktok_enabled=bool(data.get("tiktok_enabled", False)),
            tiktok_post_mode=data.get("tiktok_post_mode", "inbox_draft"),
            tiktok_access_token_set=bool(os.getenv("TIKTOK_ACCESS_TOKEN")),
        )

    def update_config(self, req: UpdatePublishConfigRequest) -> PublishConfigModel:
        current = self.load_config().model_dump()
        if req.public_base_url is not None:
            current["public_base_url"] = validate_public_http_url(
                req.public_base_url, allow_private=True
            ).rstrip("/") if req.public_base_url.strip() else ""
        if req.ntfy_topic is not None:
            topic = req.ntfy_topic.strip().lstrip("/")
            if topic and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", topic):
                raise ValueError("Topic ntfy invalide (lettres, chiffres, - et _ uniquement).")
            current["ntfy_topic"] = topic
        if req.webhook_url is not None:
            current["webhook_url"] = validate_public_http_url(req.webhook_url)
        if req.tiktok_enabled is not None:
            current["tiktok_enabled"] = req.tiktok_enabled
        if req.tiktok_post_mode is not None:
            current["tiktok_post_mode"] = req.tiktok_post_mode

        if req.tiktok_access_token is not None:
            tok = sanitize_env_value(req.tiktok_access_token, max_len=2048)
            if tok:
                os.environ["TIKTOK_ACCESS_TOKEN"] = tok
            else:
                os.environ.pop("TIKTOK_ACCESS_TOKEN", None)
            self.write_env_fn("TIKTOK_ACCESS_TOKEN", tok)

        with self._lock:
            self.config_file.write_text(
                json.dumps(current, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return self.load_config()

    def get_upcoming_peak_slots(self, days: int = 7) -> List[Dict]:
        now = datetime.now(PARIS_TZ)
        items = self.load_schedule()
        taken_dates = set()
        for i in items:
            if i.status in ("scheduled", "publishing", "published"):
                try:
                    taken_dates.add(parse_paris_dt(i.scheduled_at).date().isoformat())
                except ValueError:
                    continue

        slots: List[Dict] = []
        for offset in range(days):
            day_dt = now + timedelta(days=offset)
            h, m, label, score = TIKTOK_FR_PEAK_SLOTS[day_dt.weekday()]
            slot_dt = day_dt.replace(hour=h, minute=m, second=0, microsecond=0)
            if offset == 0 and slot_dt <= now + timedelta(minutes=5):
                continue
            date_iso = slot_dt.date().isoformat()
            slots.append(
                {
                    "date": date_iso,
                    "scheduled_at": slot_dt.isoformat(),
                    "time_label": f"{h:02d}h{m:02d}",
                    "peak_label": label,
                    "peak_score": score,
                    "occupied": date_iso in taken_dates,
                }
            )
        return slots

    def next_available_peak_slot(self, existing: List[ScheduledPostModel]) -> Tuple[str, str, int]:
        now = datetime.now(PARIS_TZ)
        taken_dates = set()
        for i in existing:
            if i.status in ("scheduled", "publishing"):
                try:
                    taken_dates.add(parse_paris_dt(i.scheduled_at).date().isoformat())
                except ValueError:
                    continue

        for offset in range(60):
            day_dt = now + timedelta(days=offset)
            h, m, label, score = TIKTOK_FR_PEAK_SLOTS[day_dt.weekday()]
            slot_dt = day_dt.replace(hour=h, minute=m, second=0, microsecond=0)
            if slot_dt <= now + timedelta(minutes=2):
                continue
            if slot_dt.date().isoformat() not in taken_dates:
                return slot_dt.isoformat(), label, score

        fallback = (now + timedelta(days=1)).replace(hour=19, minute=0, second=0, microsecond=0)
        return fallback.isoformat(), "Pic soirée TikTok", 95

    def schedule_clip(
        self, clip: ClipModel, scheduled_at: Optional[str] = None
    ) -> ScheduledPostModel:
        with self._lock:
            items = self.load_schedule()
            if scheduled_at:
                dt = parse_paris_dt(scheduled_at)
                h, m, label, score = TIKTOK_FR_PEAK_SLOTS[dt.weekday()]
                slot_iso = dt.isoformat()
                peak_label = f"{dt.strftime('%d/%m à %Hh%M')} • Créneau perso"
                peak_score = score if abs(dt.hour - h) <= 1 else 86
            else:
                slot_iso, peak_label, peak_score = self.next_available_peak_slot(items)

            post = ScheduledPostModel(
                id=f"sched-{uuid.uuid4().hex[:10]}",
                clip_id=clip.id,
                clip_title=clip.title,
                clip_thumbnail=clip.thumbnail_url,
                clip_video_url=clip.video_url,
                caption_text=clip.caption_text,
                hashtags=clip.hashtags,
                scheduled_at=slot_iso,
                peak_label=peak_label,
                peak_score=peak_score,
                status="scheduled",
            )
            items.append(post)
            self.save_schedule(items)
            return post

    def auto_queue_clips(self, clip_ids: List[str]) -> List[ScheduledPostModel]:
        all_clips = self.get_clips_fn()
        existing = self.load_schedule()
        already_queued_ids = {
            i.clip_id for i in existing if i.status in ("scheduled", "publishing")
        }

        if clip_ids:
            clip_map = {c.id: c for c in all_clips}
            targets = [clip_map[cid] for cid in clip_ids if cid in clip_map and cid not in already_queued_ids]
        else:
            targets = sorted(
                [c for c in all_clips if c.id not in already_queued_ids],
                key=lambda c: c.viral_score,
                reverse=True,
            )

        created: List[ScheduledPostModel] = []
        for clip in targets:
            created.append(self.schedule_clip(clip))
        return created

    def _post_to_tiktok_api(
        self, post: ScheduledPostModel, cfg: PublishConfigModel
    ) -> str:
        token = os.getenv("TIKTOK_ACCESS_TOKEN", "").strip()
        if not token:
            raise RuntimeError("Token OAuth TikTok manquant.")

        mp4_path = self.clips_dir / f"{post.clip_id}.mp4"
        if not mp4_path.exists():
            raise RuntimeError(f"Fichier MP4 introuvable : {mp4_path.name}")

        file_size = mp4_path.stat().st_size
        if file_size <= 0:
            raise RuntimeError(f"Fichier MP4 vide ou corrompu : {mp4_path.name}")

        max_chunk_size = 64 * 1024 * 1024
        if file_size <= max_chunk_size:
            chunk_size = file_size
            total_chunk_count = 1
        else:
            chunk_size = max_chunk_size
            total_chunk_count = file_size // chunk_size
            if total_chunk_count == 1:
                # A file just over 64 MiB still needs at least two valid chunks.
                chunk_size = file_size // 2
                total_chunk_count = 2

        full_caption = f"{post.caption_text} {' '.join(post.hashtags)}".strip()[:2200]

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
        }

        source_info = {
            "source": "FILE_UPLOAD",
            "video_size": file_size,
            "chunk_size": chunk_size,
            "total_chunk_count": total_chunk_count,
        }
        if cfg.tiktok_post_mode == "direct_post":
            init_url = "https://open.tiktokapis.com/v2/post/publish/video/init/"
            body = {
                "post_info": {
                    "title": full_caption,
                    "privacy_level": "PUBLIC_TO_EVERYONE",
                    "disable_duet": False,
                    "disable_comment": False,
                    "disable_stitch": False,
                },
                "source_info": source_info,
            }
        else:
            init_url = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
            body = {"source_info": source_info}

        with httpx.Client(timeout=60.0) as client:
            init_res = client.post(init_url, headers=headers, json=body)
            if init_res.status_code >= 400:
                raise RuntimeError(f"TikTok API ({init_res.status_code}) : {init_res.text[:200]}")
            init_data = init_res.json()
            upload_url = (init_data.get("data") or {}).get("upload_url")
            if not isinstance(upload_url, str) or not upload_url:
                raise RuntimeError(f"TikTok API upload_url manquant : {init_data}")

            try:
                parsed_upload_url = urlparse(upload_url)
                upload_port = parsed_upload_url.port
            except ValueError as exc:
                raise RuntimeError("TikTok API upload_url invalide.") from exc
            upload_host = (parsed_upload_url.hostname or "").lower()
            if (
                parsed_upload_url.scheme != "https"
                or not (
                    upload_host == "tiktokapis.com"
                    or upload_host.endswith(".tiktokapis.com")
                )
                or upload_port not in (None, 443)
                or parsed_upload_url.username is not None
                or parsed_upload_url.password is not None
                or not parsed_upload_url.path.startswith("/video/")
            ):
                raise RuntimeError("TikTok API upload_url invalide.")

            put_base_headers = {"Content-Type": "video/mp4"}
            with mp4_path.open("rb") as video_file:
                if os.fstat(video_file.fileno()).st_size != file_size:
                    raise RuntimeError("Le fichier MP4 a changé avant son envoi.")
                for chunk_index in range(total_chunk_count):
                    start_byte = chunk_index * chunk_size
                    chunk_length = (
                        file_size - start_byte
                        if chunk_index == total_chunk_count - 1
                        else chunk_size
                    )
                    end_byte = start_byte + chunk_length - 1
                    video_file.seek(start_byte)

                    def iter_chunk():
                        remaining = chunk_length
                        while remaining:
                            data = video_file.read(min(1024 * 1024, remaining))
                            if not data:
                                raise RuntimeError("Lecture MP4 interrompue pendant l’envoi.")
                            remaining -= len(data)
                            yield data

                    put_headers = {
                        **put_base_headers,
                        "Content-Length": str(chunk_length),
                        "Content-Range": f"bytes {start_byte}-{end_byte}/{file_size}",
                    }
                    up_res = client.put(
                        upload_url, headers=put_headers, content=iter_chunk()
                    )
                    expected_status = (
                        201 if chunk_index == total_chunk_count - 1 else 206
                    )
                    if up_res.status_code != expected_status:
                        raise RuntimeError(
                            f"Upload MP4 TikTok HTTP {up_res.status_code} "
                            f"(attendu {expected_status})"
                        )

        return (
            "Publié sur TikTok (Direct Post)"
            if cfg.tiktok_post_mode == "direct_post"
            else "Envoyé dans tes Brouillons TikTok (Inbox)"
        )

    def _send_webhook(self, post: ScheduledPostModel, cfg: PublishConfigModel) -> str:
        url = validate_public_http_url(cfg.webhook_url)
        full_caption = f"{post.caption_text}\n\n{' '.join(post.hashtags)}".strip()
        media_url = (
            f"{cfg.public_base_url}{post.clip_video_url}"
            if cfg.public_base_url and post.clip_video_url.startswith("/")
            else post.clip_video_url
        )

        # Native Discord webhook formatting if user pastes a Discord webhook
        if "discord.com/api/webhooks" in url or "discordapp.com/api/webhooks" in url:
            payload = {
                "content": f"🚀 **Heure de pic TikTok ! Clip prêt à poster :**\n**{post.clip_title}**\n\n{full_caption}\n\n🎬 Vidéo : {media_url}"
            }
        else:
            payload = {
                "event": "clippulse.scheduled_publish",
                "clip_id": post.clip_id,
                "title": post.clip_title,
                "caption": post.caption_text,
                "hashtags": post.hashtags,
                "full_caption": full_caption,
                "video_url": media_url,
                "thumbnail_url": post.clip_thumbnail,
                "scheduled_at": post.scheduled_at,
                "peak_label": post.peak_label,
            }

        with httpx.Client(timeout=20.0) as client:
            res = client.post(url, json=payload)
            if res.status_code >= 400:
                raise RuntimeError(f"Webhook HTTP {res.status_code}")
        return "Webhook envoyé (Make/Zapier/Discord)"

    def _send_ntfy_iphone(self, post: ScheduledPostModel, cfg: PublishConfigModel) -> str:
        topic = cfg.ntfy_topic.strip().lstrip("/")
        url = f"https://ntfy.sh/{topic}"
        full_caption = f"{post.caption_text}\n{' '.join(post.hashtags)}".strip()
        headers = {
            "Title": f"Pic TikTok ! Poste : {post.clip_title[:60]}",
            "Priority": "high",
            "Tags": "clapper,fire",
        }
        if cfg.public_base_url:
            headers["Click"] = f"{cfg.public_base_url}{post.clip_video_url}"

        with httpx.Client(timeout=15.0) as client:
            res = client.post(url, headers=headers, content=full_caption.encode("utf-8"))
            if res.status_code >= 400:
                raise RuntimeError(f"ntfy HTTP {res.status_code}")
        return f"Notification iPhone envoyée (ntfy/{topic})"

    def publish_post_now(self, post_id: str) -> ScheduledPostModel:
        with self._lock:
            items = self.load_schedule()
            idx = next((i for i, p in enumerate(items) if p.id == post_id), None)
            if idx is None:
                raise ValueError("Publication programmée introuvable")

            post = items[idx]
            cfg = self.load_config()
            items[idx] = post.model_copy(update={"status": "publishing", "last_error": None})
            self.save_schedule(items)

        logs: List[str] = []
        errors: List[str] = []

        if cfg.tiktok_enabled and os.getenv("TIKTOK_ACCESS_TOKEN"):
            try:
                logs.append(self._post_to_tiktok_api(post, cfg))
            except Exception as exc:
                errors.append(f"TikTok: {exc}")

        if cfg.webhook_url.strip():
            try:
                logs.append(self._send_webhook(post, cfg))
            except Exception as exc:
                errors.append(f"Webhook: {exc}")

        if cfg.ntfy_topic.strip():
            try:
                logs.append(self._send_ntfy_iphone(post, cfg))
            except Exception as exc:
                errors.append(f"Alerte iPhone: {exc}")

        if not logs and not errors:
            # No external channel configured yet: mark ready in app log cleanly
            logs.append(
                "Prêt dans ClipPulse (connecte TikTok API, Webhook ou Alerte iPhone ntfy pour l'envoi auto)"
            )

        now_iso = datetime.now(PARIS_TZ).isoformat()
        if errors and not logs:
            updated = post.model_copy(
                update={
                    "status": "failed",
                    "last_error": " | ".join(errors),
                    "delivery_log": None,
                }
            )
        else:
            updated = post.model_copy(
                update={
                    "status": "published",
                    "published_at": now_iso,
                    "delivery_log": " • ".join(logs),
                    "last_error": " | ".join(errors) if errors else None,
                }
            )

        with self._lock:
            items = self.load_schedule()
            idx2 = next((i for i, p in enumerate(items) if p.id == post_id), None)
            if idx2 is not None:
                items[idx2] = updated
                self.save_schedule(items)
        return updated

    def send_test_ping(self) -> Dict:
        cfg = self.load_config()
        dummy = ScheduledPostModel(
            id="test-ping",
            clip_id="test",
            clip_title="Test ClipPulse • Heure de pic TikTok",
            clip_thumbnail="",
            clip_video_url="",
            caption_text="Ton système de publication automatique 1 clip/jour est bien connecté !",
            hashtags=["#pourtoi", "#fyp", "#cliprd"],
            scheduled_at=datetime.now(PARIS_TZ).isoformat(),
            peak_label="Test en direct",
            peak_score=99,
        )
        results: List[str] = []
        errors: List[str] = []

        if cfg.ntfy_topic.strip():
            try:
                results.append(self._send_ntfy_iphone(dummy, cfg))
            except Exception as exc:
                errors.append(f"ntfy: {exc}")

        if cfg.webhook_url.strip():
            try:
                results.append(self._send_webhook(dummy, cfg))
            except Exception as exc:
                errors.append(f"Webhook: {exc}")

        if not results and not errors:
            return {
                "ok": False,
                "message": "Configure d'abord un topic ntfy iPhone ou une URL Webhook.",
            }
        return {
            "ok": len(results) > 0 and len(errors) == 0,
            "message": " • ".join(results + errors),
        }

    def start_background_loop(self) -> None:
        if self._started:
            return
        self._started = True

        # Recover any items left stuck in "publishing" after an abrupt server restart
        with self._lock:
            items = self.load_schedule()
            recovered = False
            for idx, item in enumerate(items):
                if item.status == "publishing":
                    items[idx] = item.model_copy(update={"status": "scheduled"})
                    recovered = True
            if recovered:
                self.save_schedule(items)

        def _loop():
            while True:
                try:
                    now = datetime.now(PARIS_TZ)
                    for item in self.load_schedule():
                        if item.status != "scheduled":
                            continue
                        try:
                            sched_dt = parse_paris_dt(item.scheduled_at)
                        except ValueError:
                            continue
                        if sched_dt <= now:
                            try:
                                self.publish_post_now(item.id)
                            except Exception:
                                pass
                except Exception:
                    pass
                time.sleep(20)

        t = threading.Thread(target=_loop, daemon=True, name="clippulse-scheduler")
        t.start()
