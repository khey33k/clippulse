"""REST API endpoints for Mode 'Usine Auto -> Google Drive' (sequential batch queue + disk guard)."""

from __future__ import annotations

from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from models import CaptionStyle
from services.batch_factory import FACTORY_QUEUE
from services.security import parse_youtube_video_id

router = APIRouter(tags=["factory"])

FactoryMode = Literal["best_moments", "reportage_series", "edit_core", "satisfying_ball"]
CoverTheme = Literal[
    "cinema",
    "impact",
    "clean",
    "reportage",
    "mindset",
    "foot_neon",
    "balle_neon",
]


class FactoryQueueItemInput(BaseModel):
    mode: FactoryMode = "best_moments"
    youtube_url: str = ""
    label: str = ""
    clip_count: int = Field(default=3, ge=1, le=10)
    target_duration: int = Field(default=40, ge=12, le=120)
    cover_style: CoverTheme = "cinema"
    watermark_text: str = "@clip.rd54"
    caption_style: CaptionStyle = "hormozi"
    subtitle_emojis: bool = True
    active_speaker: bool = True
    auto_broll: bool = False
    seamless_loop: bool = False
    progress_bar: bool = False
    follow_cta: bool = False
    auto_schedule: bool = False
    auto_export_drive: bool = True
    organize_by_day: bool = True

    @field_validator("youtube_url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            return ""
        if parse_youtube_video_id(s) is None:
            raise ValueError(f"Lien YouTube invalide : {s[:60]}")
        return s


class EnqueueFactoryRequest(BaseModel):
    items: List[FactoryQueueItemInput] = Field(default_factory=list, min_length=1, max_length=10)
    auto_cleanup_cache_gb: Optional[float] = Field(default=None, ge=0.3, le=20.0)


@router.get("/api/factory/queue")
def get_factory_queue():
    return FACTORY_QUEUE.get_snapshot()


@router.post("/api/factory/queue")
def enqueue_factory_items(req: EnqueueFactoryRequest):
    specs = []
    for item in req.items:
        if item.mode != "satisfying_ball" and not item.youtube_url:
            raise HTTPException(
                status_code=400,
                detail=f"Un lien YouTube est requis pour le mode « {item.mode} ».",
            )
        specs.append(item.model_dump())
    added = FACTORY_QUEUE.enqueue_batch(
        specs,
        auto_cleanup_cache_gb=req.auto_cleanup_cache_gb,
    )
    return {
        "added_count": len(added),
        "added": added,
        "queue": FACTORY_QUEUE.get_snapshot(),
    }


@router.delete("/api/factory/queue/{item_id}")
def remove_factory_item(item_id: str):
    if not FACTORY_QUEUE.cancel_or_remove(item_id):
        raise HTTPException(
            status_code=400,
            detail="Élément introuvable ou en cours d'exécution.",
        )
    return FACTORY_QUEUE.get_snapshot()


class PauseRequest(BaseModel):
    paused: bool = True


@router.post("/api/factory/pause")
def pause_factory(req: PauseRequest):
    FACTORY_QUEUE.set_paused(req.paused)
    return FACTORY_QUEUE.get_snapshot()


@router.post("/api/factory/queue/{item_id}/retry")
def retry_factory_item(item_id: str):
    if not FACTORY_QUEUE.retry_item(item_id):
        raise HTTPException(
            status_code=400,
            detail="Seules les tâches échouées peuvent être relancées.",
        )
    return FACTORY_QUEUE.get_snapshot()


@router.post("/api/factory/queue/clear")
def clear_factory_queue():
    removed = FACTORY_QUEUE.clear_finished()
    return {"removed": removed, "queue": FACTORY_QUEUE.get_snapshot()}


@router.post("/api/factory/cleanup-now")
def trigger_disk_guard_now():
    res = FACTORY_QUEUE.run_disk_guard(force=True)
    return {**res, "queue": FACTORY_QUEUE.get_snapshot()}
