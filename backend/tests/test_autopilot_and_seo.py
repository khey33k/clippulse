"""Unit tests for SEO TikTok Pack, Retention Overlays, Factory Pause/Retry, and Autopilot."""
from pathlib import Path
from unittest.mock import patch

from models import ClipModel, ScoreBreakdown
from services.autopilot import AutopilotManager, parse_channel_url
from services.batch_factory import FactoryQueueManager
from services.drive_export import build_clip_description_txt
from services.editor import _build_series_overlays_png
from services.seo_pack import get_seo_pack, heuristic_seo_pack


def test_seo_pack_fallback_and_description(tmp_path: Path):
    clip = ClipModel(
        id="clip-seo-test",
        title="Mike Horn face au mur de glace",
        hook_text="70 DEGRÉS DE PENTE",
        start_time=0.0,
        end_time=58.0,
        duration=58.0,
        viral_score=96,
        score_breakdown=ScoreBreakdown(hook=96, retention=95, emotion=97, pacing=94),
        video_url="/media/clip-seo-test.mp4",
        thumbnail_url="/media/clip-seo-test.jpg",
        source_title="Traversée du glacier",
        source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        reason="Moment de tension maximale",
        transcript_excerpt="Il regarde la mort en face.",
        caption_style="hormozi",
        framing_mode="auto_9_16",
        created_at="2026-12-23T22:00:00",
        caption_text="Il regarde la mort en face.",
        hashtags=["#mindset", "#mikehorn", "#pourtoi"],
        montage_mode="reportage_series",
    )
    pack = heuristic_seo_pack(clip)
    assert len(pack["title_variants"]) == 2
    assert len(pack["search_keywords"]) >= 4
    assert len(pack["pinned_comments"]) == 3

    res = get_seo_pack(clip, cache_dir=tmp_path, allow_ai=False)
    assert res["source"] == "heuristic"
    assert (tmp_path / "seo_cache.json").exists()

    desc = build_clip_description_txt(clip, seo=res)
    assert "VARIANTES DE TITRE À TESTER (A/B)" in desc
    assert "MOTS-CLÉS" in desc.upper()
    assert "1ER COMMENTAIRE VIRAL À ÉPINGLER" in desc


def test_follow_cta_overlay_png(tmp_path: Path):
    badge_png, outro_png = _build_series_overlays_png(
        series_badge_text="",
        outro_cta_text="ABONNE-TOI @clip.rd54 ›",
        overlay_dir=tmp_path,
    )
    assert badge_png is None
    assert outro_png is not None and outro_png.exists() and outro_png.stat().st_size > 1000


def test_autopilot_channel_normalization_and_baseline(tmp_path: Path):
    assert parse_channel_url("@LEGEND") == "https://www.youtube.com/@LEGEND/videos"
    assert (
        parse_channel_url("https://www.youtube.com/@LEGEND")
        == "https://www.youtube.com/@LEGEND/videos"
    )
    assert parse_channel_url("https://evil.example.com/@foo") is None

    enqueued_payloads = []
    ap = AutopilotManager(
        storage_dir=tmp_path,
        enqueue_fn=lambda p: enqueued_payloads.append(p),
    )
    with patch.object(ap, "_check_channel_safe"):
        ap.add_channel({"url": "@LEGEND", "label": "LEGEND", "mode": "best_moments"})
    assert len(ap.snapshot()["channels"]) == 1

    # First check records baseline without enqueueing
    fake_vid_1 = {
        "id": "dQw4w9WgXcQ",
        "title": "Interview 1",
        "duration": 600,
    }
    with patch.object(ap, "fetch_latest", return_value=fake_vid_1):
        ap.check_all(force=True)
        assert len(enqueued_payloads) == 0

    # Second check sees a brand new video -> enqueues it once
    fake_vid_2 = {
        "id": "9bZkp7q19f0",
        "title": "Interview 2",
        "duration": 720,
    }
    with patch.object(ap, "fetch_latest", return_value=fake_vid_2):
        ap.check_all(force=True)
        assert len(enqueued_payloads) == 1
        assert ap.snapshot()["enqueued_last_24h"] == 1


def test_factory_pause_and_retry(tmp_path: Path):
    fq = FactoryQueueManager(storage_dir=tmp_path)
    fq.set_paused(True)
    assert fq.get_snapshot()["paused"] is True

    fq.items.append(
        {
            "id": "fac-test1",
            "status": "failed",
            "error": "Network timeout",
            "progress": 33,
            "step_label": "Échec",
            "day_label": "Jour 1",
            "label": "Test Video",
        }
    )
    assert fq.retry_item("fac-test1") is True
    snap2 = fq.get_snapshot()
    item = snap2["items"][0]
    assert item["status"] == "queued"
    assert item["error"] is None
    assert item["progress"] == 0.0


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        test_seo_pack_fallback_and_description(p)
        test_follow_cta_overlay_png(p)
        test_autopilot_channel_normalization_and_baseline(p)
        test_factory_pause_and_retry(p)
    print("ALL AUTOPILOT, SEO, RETENTION & FACTORY TESTS PASSED!")
