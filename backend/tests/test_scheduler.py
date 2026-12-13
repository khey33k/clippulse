"""Tests unitaires pour le planificateur TikTok 1 clip/jour (backend/services/scheduler.py)."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import ClipModel, ScoreBreakdown, UpdatePublishConfigRequest  # noqa: E402
from services.scheduler import (  # noqa: E402
    PARIS_TZ,
    AutoPublishScheduler,
    parse_paris_dt,
)


def _make_clip(clip_id: str, viral_score: int = 92) -> ClipModel:
    return ClipModel(
        id=clip_id,
        title=f"Clip {clip_id}",
        hook_text="HOOK TEST",
        start_time=0.0,
        end_time=35.0,
        duration=35.0,
        viral_score=viral_score,
        score_breakdown=ScoreBreakdown(hook=92, retention=91, emotion=90, pacing=93),
        caption_text="Légende test",
        hashtags=["#pourtoi", "#fyp"],
        reason="Moment fort",
        transcript_excerpt="Texte test",
        video_url=f"/media/clips/{clip_id}.mp4",
        thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
        music_preset="auto_ai",
        caption_style="hormozi",
        framing_mode="auto_9_16",
        source_title="Source test",
        source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        created_at=datetime.now(PARIS_TZ).isoformat(),
    )


def _make_scheduler(tmp_path: Path, clips: list[ClipModel] | None = None):
    storage_dir = tmp_path / "storage"
    clips_dir = storage_dir / "clips"
    storage_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)
    env_writes: list[tuple[str, str]] = []
    clip_list = clips if clips is not None else [_make_clip("clip-a", 95), _make_clip("clip-b", 88)]
    sched = AutoPublishScheduler(
        storage_dir=storage_dir,
        clips_dir=clips_dir,
        get_clips_fn=lambda: clip_list,
        write_env_fn=lambda k, v: env_writes.append((k, v)),
    )
    return sched, env_writes


def test_parse_paris_dt_handles_naive_offset_and_z():
    dt_z = parse_paris_dt("2026-06-15T17:00:00Z")
    assert dt_z.tzinfo == PARIS_TZ
    assert dt_z.hour == 19  # CEST UTC+2

    dt_naive = parse_paris_dt("2026-06-15T19:00:00")
    assert dt_naive.tzinfo == PARIS_TZ
    assert dt_naive.hour == 19

    dt_off = parse_paris_dt("2026-06-15T19:00:00+02:00")
    assert dt_off == dt_z == dt_naive


def test_schedule_clip_assigns_unique_daily_peak_slots(tmp_path):
    sched, _ = _make_scheduler(tmp_path)
    p1 = sched.schedule_clip(_make_clip("clip-1"))
    p2 = sched.schedule_clip(_make_clip("clip-2"))
    p3 = sched.schedule_clip(_make_clip("clip-3"))

    dates = [parse_paris_dt(p.scheduled_at).date().isoformat() for p in (p1, p2, p3)]
    assert len(set(dates)) == 3
    assert dates == sorted(dates)


def test_auto_queue_clips_sorts_by_viral_score_and_skips_duplicates(tmp_path):
    clips = [
        _make_clip("clip-low", viral_score=80),
        _make_clip("clip-high", viral_score=98),
        _make_clip("clip-mid", viral_score=90),
    ]
    sched, _ = _make_scheduler(tmp_path, clips=clips)

    created = sched.auto_queue_clips([])
    assert [c.clip_id for c in created] == ["clip-high", "clip-mid", "clip-low"]

    # Calling again does not duplicate already queued clips
    assert sched.auto_queue_clips([]) == []


def test_update_config_validates_ssrf_and_ntfy_topic(tmp_path):
    sched, _ = _make_scheduler(tmp_path)

    with pytest.raises(ValueError):
        sched.update_config(UpdatePublishConfigRequest(webhook_url="http://127.0.0.1:8000/hook"))

    with pytest.raises(ValueError):
        sched.update_config(UpdatePublishConfigRequest(ntfy_topic="bad/topic with spaces"))

    cfg = sched.update_config(
        UpdatePublishConfigRequest(
            ntfy_topic="clippulse_test_42",
            webhook_url="https://8.8.8.8/hook",
            public_base_url="http://192.168.1.20:8000/",
        )
    )
    assert cfg.ntfy_topic == "clippulse_test_42"
    assert cfg.webhook_url == "https://8.8.8.8/hook"
    assert cfg.public_base_url == "http://192.168.1.20:8000"


def test_publish_post_now_local_fallback_marks_published(tmp_path):
    sched, _ = _make_scheduler(tmp_path)
    post = sched.schedule_clip(_make_clip("clip-local"))
    published = sched.publish_post_now(post.id)

    assert published.status == "published"
    assert published.published_at is not None
    assert published.delivery_log and "Prêt dans ClipPulse" in published.delivery_log


def test_startup_recovers_stale_publishing_items(tmp_path):
    sched, _ = _make_scheduler(tmp_path)
    future_iso = (datetime.now(PARIS_TZ) + timedelta(days=5)).isoformat()
    post = sched.schedule_clip(_make_clip("clip-stuck"), scheduled_at=future_iso)

    items = sched.load_schedule()
    items[0] = items[0].model_copy(update={"status": "publishing"})
    sched.save_schedule(items)

    sched.start_background_loop()
    recovered = sched.load_schedule()
    assert len(recovered) == 1
    assert recovered[0].id == post.id
    assert recovered[0].status == "scheduled"
