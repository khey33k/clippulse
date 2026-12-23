"""Mode 'Usine Auto -> Google Drive': persistent sequential queue, auto-Drive export, and Mac disk guard."""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from core.state import (
    CACHE_DIR,
    CLIPS_DIR,
    INDEX_LOCK,
    SCHEDULER,
    STORAGE_DIR,
    WORK_DIR,
    dir_size_bytes,
    ensure_clip_cover,
    get_job_by_id,
    load_saved_clips,
    register_job,
    save_clips_index,
)
from models import (
    CreateEditCoreRequest,
    CreateJobRequest,
    CreateReportageSeriesRequest,
    CreateSatisfyingJobRequest,
    JobResponse,
)
from pipelines.story_pipelines import run_satisfying_pipeline
from pipelines.video_pipelines import (
    run_best_moments_pipeline,
    run_edit_core_pipeline,
    run_reportage_series_pipeline,
)
from services.drive_export import (
    export_clips_to_drive,
    load_drive_config,
    slugify_folder_name,
)

FR_DAYS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")


def _ascii_header(text: str, max_len: int = 80) -> str:
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[\r\n]+", " ", s).strip()
    return s[:max_len] or "ClipPulse"


def notify_phone(title: str, message: str, click: str = "") -> bool:
    """Sends an iPhone push through the user's ntfy topic (if configured). Never raises."""
    try:
        cfg = SCHEDULER.load_config()
        topic = (cfg.ntfy_topic or "").strip().lstrip("/")
        if not topic:
            return False
        headers = {
            "Title": _ascii_header(title),
            "Priority": "default",
            "Tags": "clapper,white_check_mark",
        }
        if click.startswith("https://"):
            headers["Click"] = click
        with httpx.Client(timeout=10.0) as client:
            res = client.post(
                f"https://ntfy.sh/{topic}",
                headers=headers,
                content=message.encode("utf-8"),
            )
            return res.status_code < 400
    except Exception:
        return False


class FactoryQueueManager:
    """
    Single-worker background factory queue:
    - Runs queued video jobs strictly sequentially (zero CPU/RAM thrash)
    - Applies automatic Mac Disk Guard before & after each job
    - Applies chosen niche miniature theme automatically
    - Auto-exports completed clip folders (MP4 + miniature + description) into Google Drive
    """

    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = storage_dir
        self.queue_file = storage_dir / "factory_queue.json"
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._worker_started = False
        self._running_item_id: Optional[str] = None
        self.paused: bool = False
        self.auto_cleanup_cache_gb: float = 1.5
        self.min_free_gb: float = 6.0
        self.last_cleanup: Optional[Dict[str, Any]] = None
        self.items: List[Dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not self.queue_file.exists():
            return
        try:
            raw = json.loads(self.queue_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.auto_cleanup_cache_gb = float(raw.get("auto_cleanup_cache_gb", 1.5))
                self.min_free_gb = float(raw.get("min_free_gb", 6.0))
                self.paused = bool(raw.get("paused", False))
                self.last_cleanup = raw.get("last_cleanup")
                loaded_items = raw.get("items") or []
                for it in loaded_items:
                    if it.get("status") == "running":
                        it["status"] = "failed"
                        it["error"] = "Interrompu par un redémarrage serveur — relance si besoin."
                self.items = loaded_items[-50:]
        except Exception:
            self.items = []

    def _save(self) -> None:
        with self._lock:
            tmp = self.queue_file.with_suffix(".json.tmp")
            payload = {
                "auto_cleanup_cache_gb": self.auto_cleanup_cache_gb,
                "min_free_gb": self.min_free_gb,
                "paused": self.paused,
                "last_cleanup": self.last_cleanup,
                "items": self.items[-50:],
            }
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.queue_file)

    def ensure_worker(self) -> None:
        with self._lock:
            if self._worker_started:
                return
            self._worker_started = True
            t = threading.Thread(target=self._worker_loop, daemon=True, name="ClipPulseFactory")
            t.start()

    def run_disk_guard(self, force: bool = False) -> Dict[str, Any]:
        """Auto-purges YouTube download cache & orphaned temp folders if disk is tight."""
        usage = shutil.disk_usage(self.storage_dir)
        free_gb = round(usage.free / (1024**3), 2)
        cache_mb = round(dir_size_bytes(CACHE_DIR) / (1024**2), 1)
        work_mb = round(dir_size_bytes(WORK_DIR) / (1024**2), 1)

        needs_clean = (
            force
            or cache_mb > self.auto_cleanup_cache_gb * 1024.0
            or free_gb < self.min_free_gb
        )
        freed_mb = 0.0
        if needs_clean:
            before = dir_size_bytes(CACHE_DIR) + dir_size_bytes(WORK_DIR)
            if CACHE_DIR.exists():
                for child in list(CACHE_DIR.iterdir()):
                    try:
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
                    except OSError:
                        pass
            if WORK_DIR.exists():
                for child in list(WORK_DIR.iterdir()):
                    try:
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
                    except OSError:
                        pass
            after = dir_size_bytes(CACHE_DIR) + dir_size_bytes(WORK_DIR)
            freed_mb = max(0.0, round((before - after) / (1024**2), 1))
            usage = shutil.disk_usage(self.storage_dir)
            free_gb = round(usage.free / (1024**3), 2)
            self.last_cleanup = {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "freed_mb": freed_mb,
                "disk_free_gb": free_gb,
            }
            self._save()

        return {
            "cleaned": needs_clean,
            "freed_mb": freed_mb,
            "disk_free_gb": free_gb,
            "cache_mb": round(dir_size_bytes(CACHE_DIR) / (1024**2), 1),
            "work_mb": work_mb,
        }

    def enqueue_batch(
        self,
        raw_items: List[Dict[str, Any]],
        *,
        auto_cleanup_cache_gb: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        self.ensure_worker()
        added: List[Dict[str, Any]] = []
        with self._lock:
            if auto_cleanup_cache_gb is not None:
                self.auto_cleanup_cache_gb = max(0.3, min(20.0, float(auto_cleanup_cache_gb)))
            existing_count = len([i for i in self.items if i.get("status") in ("queued", "running")])
            for offset, spec in enumerate(raw_items):
                item_id = f"fac-{uuid.uuid4().hex[:8]}"
                day_offset = existing_count + offset
                target_dt = datetime.now() + timedelta(days=day_offset)
                day_label = f"Jour_{day_offset + 1:02d}_{FR_DAYS[target_dt.weekday()]}"
                entry: Dict[str, Any] = {
                    "id": item_id,
                    "mode": spec.get("mode") or "best_moments",
                    "youtube_url": (spec.get("youtube_url") or "").strip(),
                    "label": (spec.get("label") or "").strip() or f"Lot {day_label}",
                    "clip_count": int(spec.get("clip_count") or 3),
                    "target_duration": int(spec.get("target_duration") or 40),
                    "cover_style": spec.get("cover_style") or "cinema",
                    "watermark_text": (spec.get("watermark_text") or "@clip.rd54").strip() or "@clip.rd54",
                    "caption_style": spec.get("caption_style") or "hormozi",
                    "subtitle_emojis": bool(spec.get("subtitle_emojis", True)),
                    "active_speaker": bool(spec.get("active_speaker", True)),
                    "auto_broll": bool(spec.get("auto_broll", False)),
                    "seamless_loop": bool(spec.get("seamless_loop", False)),
                    "progress_bar": bool(spec.get("progress_bar", False)),
                    "follow_cta": bool(spec.get("follow_cta", False)),
                    "auto_schedule": bool(spec.get("auto_schedule", False)),
                    "scheduled_count": 0,
                    "source": spec.get("source") or "manual",
                    "auto_export_drive": bool(spec.get("auto_export_drive", True)),
                    "organize_by_day": bool(spec.get("organize_by_day", True)),
                    "day_label": day_label,
                    "status": "queued",
                    "progress": 0.0,
                    "step_label": "En attente dans la file Usine Auto...",
                    "job_id": None,
                    "clip_ids": [],
                    "drive_exported": False,
                    "drive_folder_name": "",
                    "drive_folder_url": "",
                    "error": None,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                    "finished_at": None,
                }
                self.items.append(entry)
                added.append(entry)
            self._save()
        self._wake.set()
        return added

    def cancel_or_remove(self, item_id: str) -> bool:
        with self._lock:
            for idx, it in enumerate(self.items):
                if it["id"] == item_id:
                    if it["status"] == "running":
                        return False
                    self.items.pop(idx)
                    self._save()
                    return True
        return False

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self.paused = bool(paused)
            self._save()
        if not paused:
            self._wake.set()

    def retry_item(self, item_id: str) -> bool:
        with self._lock:
            for it in self.items:
                if it["id"] == item_id and it.get("status") == "failed":
                    it.update(
                        status="queued",
                        progress=0.0,
                        step_label="Nouvelle tentative en file...",
                        error=None,
                        finished_at=None,
                        job_id=None,
                    )
                    self._save()
                    self._wake.set()
                    return True
        return False

    def clear_finished(self) -> int:
        with self._lock:
            before = len(self.items)
            self.items = [i for i in self.items if i.get("status") in ("queued", "running")]
            self._save()
            return before - len(self.items)

    def get_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            # Mirror live progress from active JOBS entry if an item is currently running
            enriched_items: List[Dict[str, Any]] = []
            for it in self.items:
                copy_it = dict(it)
                if copy_it.get("status") == "running" and copy_it.get("job_id"):
                    live_job = get_job_by_id(copy_it["job_id"])
                    if live_job is not None:
                        copy_it["progress"] = live_job.progress
                        copy_it["step_label"] = live_job.step_label
                        if live_job.source_title and copy_it["label"].startswith("Lot "):
                            copy_it["label"] = live_job.source_title[:64]
                enriched_items.append(copy_it)

            usage = shutil.disk_usage(self.storage_dir)
            drive_cfg = load_drive_config(self.storage_dir)
            return {
                "items": list(reversed(enriched_items)),
                "running": self._running_item_id is not None,
                "paused": self.paused,
                "active_item_id": self._running_item_id,
                "auto_cleanup_cache_gb": self.auto_cleanup_cache_gb,
                "min_free_gb": self.min_free_gb,
                "last_cleanup": self.last_cleanup,
                "disk_free_gb": round(usage.free / (1024**3), 2),
                "cache_mb": round(dir_size_bytes(CACHE_DIR) / (1024**2), 1),
                "drive_ready": drive_cfg["ready"],
                "drive_folder_name": drive_cfg["folder_name"],
                "drive_mode": drive_cfg["active_mode"],
            }

    def _update_item(self, item_id: str, **kwargs: Any) -> None:
        with self._lock:
            for it in self.items:
                if it["id"] == item_id:
                    it.update(kwargs)
                    break
            self._save()

    def _worker_loop(self) -> None:
        while True:
            next_item = None
            with self._lock:
                if not self.paused:
                    for it in self.items:
                        if it.get("status") == "queued":
                            next_item = dict(it)
                            it["status"] = "running"
                            it["progress"] = 5.0
                            it["step_label"] = "Vérification disque Mac & démarrage..."
                            self._running_item_id = it["id"]
                            self._save()
                            break

            if next_item is None:
                with self._lock:
                    self._running_item_id = None
                self._wake.wait(timeout=4.0)
                self._wake.clear()
                continue

            item_id = next_item["id"]
            try:
                self.run_disk_guard(force=False)
                self._execute_item(next_item)
                self.run_disk_guard(force=False)
            except Exception as exc:
                self._update_item(
                    item_id,
                    status="failed",
                    progress=100.0,
                    step_label="Échec du traitement",
                    error=str(exc)[:300],
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                )
            finally:
                with self._lock:
                    if self._running_item_id == item_id:
                        self._running_item_id = None

    def _execute_item(self, item: Dict[str, Any]) -> None:
        item_id = item["id"]
        mode = item["mode"]
        job_id = uuid.uuid4().hex[:12]

        register_job(
            job_id,
            JobResponse(
                job_id=job_id,
                status="queued",
                progress=5.0,
                step_label=f"Usine Auto ({mode}) — préparation...",
            ),
        )
        self._update_item(item_id, job_id=job_id)

        if mode == "reportage_series":
            req = CreateReportageSeriesRequest(
                youtube_url=item["youtube_url"],
                part_count=max(2, min(10, int(item.get("clip_count") or 5))),
                part_duration=max(25, min(120, int(item.get("target_duration") or 60))),
                caption_style=item.get("caption_style") or "hormozi",
                watermark_text=item.get("watermark_text") or "@clip.rd54",
                subtitle_emojis=bool(item.get("subtitle_emojis", True)),
                active_speaker=bool(item.get("active_speaker", True)),
                auto_broll=bool(item.get("auto_broll", False)),
                seamless_loop=bool(item.get("seamless_loop", False)),
                progress_bar=bool(item.get("progress_bar", False)),
                follow_cta=bool(item.get("follow_cta", False)),
            )
            run_reportage_series_pipeline(job_id, req)
        elif mode == "edit_core":
            req_ec = CreateEditCoreRequest(
                youtube_urls=[item["youtube_url"]],
                vibe="hard_edit",
                target_duration=max(15, min(75, int(item.get("target_duration") or 28))),
                watermark_text=item.get("watermark_text") or "@clip.rd54",
                show_title=True,
                transition_sfx=False,
            )
            run_edit_core_pipeline(job_id, req_ec)
        elif mode == "satisfying_ball":
            req_sat = CreateSatisfyingJobRequest(
                ring_count=1200,
                target_duration=max(12, min(60, int(item.get("target_duration") or 30))),
                spiral_style="pulse_rings",
                palette="cyber_pnl",
                music_style="youtube_sound" if item.get("youtube_url") else "luxury_trap",
                music_youtube_url=item.get("youtube_url") or "",
                audio_gate_effect=True,
                bounce_sfx=False,
                watermark_text=item.get("watermark_text") or "@clip.rd54",
            )
            run_satisfying_pipeline(job_id, req_sat)
        else:
            dur = max(15, min(120, int(item.get("target_duration") or 40)))
            req_bm = CreateJobRequest(
                youtube_url=item["youtube_url"],
                min_duration=max(12, dur - 10),
                max_duration=min(180, dur + 10),
                clip_count=max(1, min(8, int(item.get("clip_count") or 3))),
                caption_style=item.get("caption_style") or "hormozi",
                watermark_text=item.get("watermark_text") or "@clip.rd54",
                subtitle_emojis=bool(item.get("subtitle_emojis", True)),
                active_speaker=bool(item.get("active_speaker", True)),
                auto_broll=bool(item.get("auto_broll", False)),
                seamless_loop=bool(item.get("seamless_loop", False)),
                progress_bar=bool(item.get("progress_bar", False)),
                follow_cta=bool(item.get("follow_cta", False)),
            )
            run_best_moments_pipeline(job_id, req_bm)

        finished_job = get_job_by_id(job_id)
        if finished_job is None or finished_job.status == "failed":
            raise RuntimeError(
                (finished_job.error if finished_job else None) or "Échec du pipeline vidéo."
            )

        clip_ids = [c.id for c in finished_job.clips]
        label = finished_job.source_title or item["label"]

        # Apply chosen niche miniature theme if customized
        cover_style = (item.get("cover_style") or "cinema").strip().lower()
        if cover_style != "cinema" and clip_ids:
            with INDEX_LOCK:
                all_clips = load_saved_clips()
                changed = False
                bust = int(time.time())
                for idx_c, c in enumerate(all_clips):
                    if c.id in clip_ids:
                        try:
                            ensure_clip_cover(c, force=True, style=cover_style)
                            all_clips[idx_c] = c.model_copy(
                                update={"cover_url": f"/media/covers/{c.id}_cover.jpg?v={bust}"}
                            )
                            changed = True
                        except Exception:
                            pass
                if changed:
                    save_clips_index(all_clips)

        drive_exported = False
        drive_folder_name = ""
        drive_folder_url = ""
        step_msg = f"✓ {len(clip_ids)} clip{'s' if len(clip_ids) > 1 else ''} + miniatures prêts"

        if item.get("auto_export_drive") and clip_ids:
            drv_cfg = load_drive_config(self.storage_dir)
            if drv_cfg["ready"]:
                self._update_item(
                    item_id,
                    progress=94.0,
                    step_label="Envoi automatique du dossier vers Google Drive...",
                    label=label[:64],
                    clip_ids=clip_ids,
                )
                by_id = {c.id: c for c in load_saved_clips()}
                entries = []
                for cid in clip_ids:
                    c = by_id.get(cid)
                    mp4 = CLIPS_DIR / f"{cid}.mp4"
                    if c and mp4.exists():
                        cov = ensure_clip_cover(c, force=False)
                        entries.append((c, mp4, cov))
                if entries:
                    prefix = f"{item.get('day_label', 'Lot')}_" if item.get("organize_by_day") else ""
                    folder_lbl = f"{prefix}{slugify_folder_name(label, max_len=36)}"
                    exp_res = export_clips_to_drive(
                        self.storage_dir,
                        entries,
                        folder_label=folder_lbl,
                    )
                    drive_exported = True
                    drive_folder_name = str(exp_res.get("folder_name") or "")
                    drive_folder_url = str(exp_res.get("folder_url") or "")
                    step_msg = f"✓ {len(entries)} clip(s) envoyé(s) dans Drive ({drive_folder_name})"
            else:
                step_msg = f"✓ {len(clip_ids)} clip(s) prêts (Drive non connecté → télécharge le ZIP)"

        scheduled_count = 0
        if item.get("auto_schedule") and clip_ids:
            try:
                created_posts = SCHEDULER.auto_queue_clips(clip_ids)
                scheduled_count = len(created_posts)
                if scheduled_count:
                    step_msg += f" • {scheduled_count} planifié(s) aux pics TikTok"
            except Exception:
                pass

        self._update_item(
            item_id,
            status="completed",
            progress=100.0,
            label=label[:64],
            step_label=step_msg,
            clip_ids=clip_ids,
            scheduled_count=scheduled_count,
            drive_exported=drive_exported,
            drive_folder_name=drive_folder_name,
            drive_folder_url=drive_folder_url,
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        notify_phone(
            f"ClipPulse : {len(clip_ids)} clip(s) prêts",
            f"{label[:80]}\n{step_msg}",
            click=drive_folder_url,
        )


FACTORY_QUEUE = FactoryQueueManager(STORAGE_DIR)
