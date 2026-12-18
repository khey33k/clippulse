"""Tests unitaires pour le mode Série Reportage (Partie 1 → N)."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import CreateReportageSeriesRequest, TranscriptSegment  # noqa: E402
from services.editor import _build_series_overlays_png, render_tiktok_clip, resolve_ffmpeg_bin  # noqa: E402
from services.reportage_series import (  # noqa: E402
    parse_timecode_to_seconds,
    plan_reportage_series,
)


def _make_long_documentary_segments(total_sec: int = 2700) -> list[TranscriptSegment]:
    """Builds a 45-minute documentary transcript with a high-tension chapter at 28:00 and a topic at 36:00."""
    segs: list[TranscriptSegment] = []
    t = 0.0
    while t < total_sec:
        end = min(float(total_sec), t + 5.0)
        if 1680.0 <= t <= 2020.0:
            text = (
                "Soudain la police lance la perquisition en flagrant délit ! "
                "En caméra cachée, le secret du trafic et les millions disparaissent, mais ce qu'ils découvrent choque tout le monde ?"
            )
        elif 2160.0 <= t <= 2480.0:
            text = (
                "Le dossier secret sur la contrefaçon de montres de luxe à Genève révèle une arnaque géante."
            )
        else:
            text = "Les rues de la ville restent calmes ce matin pendant que les habitants se promènent tranquillement."
        segs.append(TranscriptSegment(start=round(t, 2), end=round(end, 2), text=text))
        t = end
    return segs


def test_reportage_series_request_defaults_and_validation():
    req = CreateReportageSeriesRequest(
        youtube_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    )
    assert req.part_count == 5
    assert req.part_duration == 60
    assert req.framing_mode == "blur_cinema"
    assert req.show_part_badge is True
    assert req.show_next_part_cta is True
    assert req.music_preset == "none"

    with pytest.raises(ValueError):
        CreateReportageSeriesRequest(youtube_url="https://example.com/not-youtube")

    with pytest.raises(ValueError):
        CreateReportageSeriesRequest(
            youtube_url="https://youtu.be/dQw4w9WgXcQ",
            part_count=1,
        )


def test_parse_timecode_to_seconds():
    assert parse_timecode_to_seconds("14:30") == 870.0
    assert parse_timecode_to_seconds("1:02:15") == 3735.0
    assert parse_timecode_to_seconds("95") == 95.0
    assert parse_timecode_to_seconds("invalid") == 0.0


def test_plan_reportage_series_auto_finds_late_climax_and_is_strictly_contiguous(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    segs = _make_long_documentary_segments(2700)
    plan = plan_reportage_series(
        segments=segs,
        video_duration=2700.0,
        part_count=5,
        part_duration=60,
        source_title="Enquête Exclusive : La face cachée du trafic [Docu Complet]",
        arc_mode="auto_ai",
    )

    parts = plan["parts"]
    assert len(parts) == 5
    # Must locate the high-tension arc planted around 1680s-2020s (minute 28!), NOT minute 1
    assert 1560.0 <= parts[0]["start_time"] <= 1800.0

    # Strict chronological continuity: zero gaps, zero overlaps!
    for i in range(len(parts) - 1):
        assert parts[i]["end_time"] == pytest.approx(parts[i + 1]["start_time"], abs=0.05)
        assert parts[i]["part_number"] == i + 1
        assert parts[i]["part_badge"] == f"PARTIE {i + 1} / 5"
        assert f"PARTIE {i + 2}" in parts[i]["outro_cta"]
        assert f"#partie{i + 1}" in parts[i]["hashtags"]

    assert parts[-1]["part_badge"] == "PARTIE 5 / 5"
    assert "FIN DE LA SÉRIE" in parts[-1]["outro_cta"]


def test_plan_reportage_series_topic_focus_and_manual_start(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    segs = _make_long_documentary_segments(2700)

    focused = plan_reportage_series(
        segments=segs,
        video_duration=2700.0,
        part_count=4,
        part_duration=60,
        source_title="Enquête sur le luxe",
        arc_mode="topic_focus",
        focus_topic="contrefaçon montres Genève",
    )
    assert len(focused["parts"]) == 4
    assert 2080.0 <= focused["parts"][0]["start_time"] <= 2320.0

    manual = plan_reportage_series(
        segments=segs,
        video_duration=2700.0,
        part_count=3,
        part_duration=45,
        source_title="Reportage",
        arc_mode="manual_start",
        start_time_sec=870.0,
        custom_series_title="LA COURSE POURSUITE",
    )
    assert len(manual["parts"]) == 3
    assert manual["series_title"] == "LA COURSE POURSUITE"
    assert abs(manual["parts"][0]["start_time"] - 870.0) <= 6.0


def test_plan_reportage_series_handles_short_video_gracefully(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    segs = [
        TranscriptSegment(start=float(i * 5), end=float(i * 5 + 5), text=f"Phrase numéro {i}.")
        for i in range(18)
    ]
    plan = plan_reportage_series(
        segments=segs,
        video_duration=90.0,
        part_count=5,
        part_duration=60,
        source_title="Court reportage",
    )
    assert len(plan["parts"]) == 5
    assert plan["parts"][-1]["end_time"] <= 90.0
    for p in plan["parts"]:
        assert p["end_time"] > p["start_time"] + 4.0


def test_series_overlays_and_ffmpeg_render(tmp_path):
    badge_png, outro_png = _build_series_overlays_png(
        "PARTIE 1 / 5", "SUITE EN PARTIE 2  ›", tmp_path / "ov"
    )
    assert badge_png is not None and badge_png.exists() and badge_png.stat().st_size > 1000
    assert outro_png is not None and outro_png.exists() and outro_png.stat().st_size > 1000

    ffmpeg_bin = resolve_ffmpeg_bin()
    if shutil.which("ffmpeg") is None and not Path(ffmpeg_bin).exists():
        pytest.skip("ffmpeg indisponible")

    # Create tiny 6s 16:9 synthetic reportage clip with audio
    src_mp4 = tmp_path / "doc_src.mp4"
    r = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=30:duration=6",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=6",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            str(src_mp4),
        ],
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert r.returncode == 0 and src_mp4.exists()

    out_mp4 = tmp_path / "rep_p1.mp4"
    out_jpg = tmp_path / "rep_p1.jpg"
    segs = [
        TranscriptSegment(start=0.2, end=2.8, text="Soudain la police ouvre la porte."),
        TranscriptSegment(start=3.0, end=5.6, text="Ce qu'ils trouvent est choquant."),
    ]
    mp4, jpg, dur = render_tiktok_clip(
        source_video=src_mp4,
        segments=segs,
        start_time=0.0,
        end_time=6.0,
        output_mp4=out_mp4,
        output_thumb=out_jpg,
        caption_style="hormozi",
        framing_mode="blur_cinema",
        pacing_speed=1.0,
        hook_text="INFILTRATION EN PRISON",
        add_hook_banner=True,
        title_overlay_mode="full_video",
        watermark_text="@clip.rd",
        auto_zoom=False,
        enhance_audio=True,
        work_dir=tmp_path / "work",
        music_preset="none",
        add_sfx_hook=False,
        face_tracking=False,
        remove_silences=False,
        use_whisper=False,
        series_badge_text="PARTIE 1 / 5",
        outro_cta_text="SUITE EN PARTIE 2  ›",
    )
    assert mp4.exists() and mp4.stat().st_size > 20_000
    assert jpg.exists() and jpg.stat().st_size > 2_000
    assert 5.0 <= dur <= 6.5
