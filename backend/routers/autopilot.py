"""REST API for the Autopilot (watched YouTube channels -> Usine Auto)."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from core.state import STORAGE_DIR
from services.autopilot import AutopilotManager
from services.batch_factory import FACTORY_QUEUE

router = APIRouter(tags=["autopilot"])

AUTOPILOT = AutopilotManager(
    STORAGE_DIR,
    enqueue_fn=lambda spec: FACTORY_QUEUE.enqueue_batch([spec]),
)
AUTOPILOT.ensure_worker()


class AutopilotSettingsRequest(BaseModel):
    enabled: Optional[bool] = None
    interval_hours: Optional[float] = Field(default=None, ge=1, le=24)
    max_per_day: Optional[int] = Field(default=None, ge=1, le=10)


class AutopilotChannelRequest(BaseModel):
    url: str = Field(min_length=3, max_length=300)
    label: str = Field(default="", max_length=60)
    mode: Literal["best_moments", "reportage_series", "edit_core"] = "best_moments"
    clip_count: int = Field(default=3, ge=1, le=10)
    target_duration: int = Field(default=40, ge=12, le=120)
    cover_style: Literal[
        "cinema", "impact", "clean", "reportage", "mindset", "foot_neon", "balle_neon"
    ] = "mindset"
    auto_schedule: bool = False
    auto_export_drive: bool = True
    min_duration_sec: int = Field(default=240, ge=60, le=7200)
    process_latest_now: bool = False


@router.get("/api/autopilot")
def get_autopilot():
    return AUTOPILOT.snapshot()


@router.post("/api/autopilot/settings")
def update_autopilot_settings(req: AutopilotSettingsRequest):
    AUTOPILOT.update_settings(
        enabled=req.enabled,
        interval_hours=req.interval_hours,
        max_per_day=req.max_per_day,
    )
    return AUTOPILOT.snapshot()


@router.post("/api/autopilot/channels")
def add_autopilot_channel(req: AutopilotChannelRequest):
    try:
        AUTOPILOT.add_channel(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return AUTOPILOT.snapshot()


@router.delete("/api/autopilot/channels/{channel_id}")
def remove_autopilot_channel(channel_id: str):
    if not AUTOPILOT.remove_channel(channel_id):
        raise HTTPException(status_code=404, detail="Chaîne introuvable.")
    return AUTOPILOT.snapshot()


@router.post("/api/autopilot/check-now")
def autopilot_check_now():
    AUTOPILOT.check_now()
    return AUTOPILOT.snapshot()
