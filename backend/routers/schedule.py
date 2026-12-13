"""Auto-Publish Scheduler (1 clip/day at TikTok FR peak times) & channel config endpoints."""

from typing import Dict

from fastapi import APIRouter, HTTPException

from core.state import SCHEDULER, load_saved_clips
from models import (
    AutoQueueRequest,
    ScheduleClipRequest,
    UpdatePublishConfigRequest,
    UpdateScheduleRequest,
)
from services.scheduler import parse_paris_dt

router = APIRouter(tags=["schedule"])


@router.get("/api/schedule")
def get_schedule():
    return {
        "items": [i.model_dump() for i in SCHEDULER.load_schedule()],
        "upcoming_peaks": SCHEDULER.get_upcoming_peak_slots(7),
        "config": SCHEDULER.load_config().model_dump(),
    }


@router.post("/api/schedule")
def schedule_clip(req: ScheduleClipRequest):
    clips = load_saved_clips()
    clip = next((c for c in clips if c.id == req.clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    try:
        post = SCHEDULER.schedule_clip(clip, scheduled_at=req.scheduled_at)
    except ValueError:
        raise HTTPException(status_code=400, detail="Date de planification invalide.")
    return {"item": post.model_dump()}


@router.post("/api/schedule/auto-queue")
def auto_queue_schedule(req: AutoQueueRequest):
    created = SCHEDULER.auto_queue_clips(req.clip_ids)
    return {
        "created": [c.model_dump() for c in created],
        "items": [i.model_dump() for i in SCHEDULER.load_schedule()],
    }


@router.patch("/api/schedule/{item_id}")
def update_scheduled_post(item_id: str, req: UpdateScheduleRequest):
    items = SCHEDULER.load_schedule()
    idx = next((i for i, p in enumerate(items) if p.id == item_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Créneau introuvable")
    cur = items[idx]
    patch: Dict = {}
    if req.scheduled_at:
        try:
            norm_dt = parse_paris_dt(req.scheduled_at)
            norm_iso = norm_dt.isoformat()
        except ValueError:
            raise HTTPException(
                status_code=400, detail="Date de planification invalide."
            )
        if norm_iso != cur.scheduled_at:
            patch["scheduled_at"] = norm_iso
            patch["status"] = "scheduled"
            patch["last_error"] = None
    if req.caption_text is not None:
        patch["caption_text"] = req.caption_text
    if req.hashtags is not None:
        patch["hashtags"] = req.hashtags
    updated = cur.model_copy(update=patch) if patch else cur
    items[idx] = updated
    SCHEDULER.save_schedule(items)
    return {"item": updated.model_dump()}


@router.post("/api/schedule/{item_id}/publish-now")
def publish_scheduled_now(item_id: str):
    try:
        updated = SCHEDULER.publish_post_now(item_id)
        return {"item": updated.model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/api/schedule/{item_id}")
def delete_scheduled_post(item_id: str):
    items = SCHEDULER.load_schedule()
    remaining = [i for i in items if i.id != item_id]
    SCHEDULER.save_schedule(remaining)
    return {"deleted": item_id}


@router.get("/api/publish/config")
def get_publish_config():
    return SCHEDULER.load_config().model_dump()


@router.post("/api/publish/config")
def update_publish_config(req: UpdatePublishConfigRequest):
    try:
        return SCHEDULER.update_config(req).model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/publish/test")
def test_publish_channels():
    return SCHEDULER.send_test_ping()
