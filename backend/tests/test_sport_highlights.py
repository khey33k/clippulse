"""Tests unitaires pour le mode Highlights Sport / Combat (Boxe, Foot, MMA, NBA)."""

import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from models import CreateSportHighlightsRequest, TranscriptSegment  # noqa: E402
from services.editor import render_tiktok_clip, resolve_ffmpeg_bin  # noqa: E402
from services.sport_highlights import (  # noqa: E402
    detect_audio_crowd_peaks,
    detect_sport_from_title,
    plan_sport_highlights,
)


def _make_fight_segments() -> list[TranscriptSegment]:
    segs: list[TranscriptSegment] = []
    t = 0.0
    for i in range(60):
        if i == 10:
            txt = "Round 3 : quel crochet gauche énorme qui fait vaciller le champion !"
        elif i == 25:
            txt = "Round 6 : échange brutal au centre du ring, l'arbitre surveille de près !"
        elif i == 42:
            txt = "Round 9 : KNOCKDOWN ! Il va au tapis sur un uppercut foudroyant, le public explose !"
        elif i == 54:
            txt = "Round 11 : KO technique ! L'arbitre arrête le combat, victoire historique !"
        else:
            txt = f"Le combat continue au centre du ring avec un travail au jab sur la séquence {i}."
        segs.append(TranscriptSegment(start=t, end=t + 10.0, text=txt))
        t += 10.0
    return segs


def test_sport_highlights_request_validation():
    req = CreateSportHighlightsRequest(
        youtube_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        sport="boxing",
        part_count=5,
        part_duration=35,
    )
    assert req.sport == "boxing"
    assert req.selection_mode == "action_peaks"
    assert req.framing_mode == "blur_cinema"

    with pytest.raises(ValidationError):
        CreateSportHighlightsRequest(youtube_url="https://not-youtube.example/video")
    with pytest.raises(ValidationError):
        CreateSportHighlightsRequest(
            youtube_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            part_count=1,
        )


def test_detect_sport_from_title():
    assert detect_sport_from_title("Usyk vs Fury 2 Full Fight Highlights Heavyweight") == "boxing"
    assert detect_sport_from_title("PSG vs Real Madrid 3-2 Résumé et Buts Champions League") == "football"
    assert detect_sport_from_title("UFC 312 Topuria vs Volkanovski KO Finish") == "mma"
    assert detect_sport_from_title("Lakers vs Celtics Full Game Highlights NBA") == "basketball"
    assert detect_sport_from_title("Résumé match", "boxing") == "boxing"


def test_plan_sport_highlights_action_peaks_chronological_and_non_overlapping(monkeypatch):
    monkeypatch.setattr("services.sport_highlights._plan_action_peaks_with_ai", lambda **kw: None)
    segs = _make_fight_segments()
    chapters = [
        {"title": "Intro", "start_time": 0.0, "end_time": 30.0},
        {"title": "Round 3 Huge Left Hook", "start_time": 100.0, "end_time": 140.0},
        {"title": "Round 9 Knockdown", "start_time": 420.0, "end_time": 470.0},
        {"title": "Round 11 KO Finish", "start_time": 535.0, "end_time": 585.0},
    ]
    plan = plan_sport_highlights(
        segments=segs,
        video_duration=600.0,
        part_count=4,
        part_duration=35,
        source_title="Usyk vs Fury — Combat Complet Boxe",
        sport="all",
        selection_mode="action_peaks",
        chapters=chapters,
        audio_peaks=[(106.0, 0.85), (425.0, 0.98), (542.0, 1.0)],
    )
    assert plan["sport"] == "boxing"
    parts = plan["parts"]
    assert len(parts) == 4
    for i, p in enumerate(parts):
        assert p["part_number"] == i + 1
        assert p["part_badge"] == f"BOXE • {i + 1} / 4"
        assert p["end_time"] > p["start_time"] + 9.0
        if i > 0:
            assert p["start_time"] >= parts[i - 1]["end_time"] - 0.1
    assert any("#boxe" in tag for tag in parts[0]["hashtags"])


def test_plan_sport_highlights_continuous_sequence_like_reportage(monkeypatch):
    monkeypatch.setattr("services.reportage_series._call_llm_json_object", lambda prompt: None)
    segs = _make_fight_segments()
    plan = plan_sport_highlights(
        segments=segs,
        video_duration=600.0,
        part_count=3,
        part_duration=40,
        source_title="PSG vs Barça — Les 10 dernières minutes folles",
        sport="football",
        selection_mode="continuous_sequence",
    )
    assert plan["sport"] == "football"
    parts = plan["parts"]
    assert len(parts) == 3
    assert parts[0]["part_badge"] == "FOOT • PARTIE 1 / 3"
    assert "SUITE EN PARTIE 2" in parts[0]["outro_cta"]
    assert abs(parts[1]["start_time"] - parts[0]["end_time"]) <= 0.1
    assert abs(parts[2]["start_time"] - parts[1]["end_time"]) <= 0.1


def test_audio_crowd_peak_detection_and_render_with_sport_badge(tmp_path: Path):
    ffmpeg = resolve_ffmpeg_bin()
    src_mp4 = tmp_path / "fight.mp4"
    # Synthetic 14s video with a loud crowd burst around t=8..10s
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x101828:s=640x360:d=14:r=24",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc='(0.05 + 0.75*between(t,8,10))*sin(2*PI*330*t)':s=44100:d=14",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(src_mp4),
        ],
        check=True,
        capture_output=True,
    )

    peaks = detect_audio_crowd_peaks(src_mp4, top_k=2, min_gap_sec=5.0)
    assert len(peaks) >= 1
    assert any(7.0 <= t <= 11.0 for t, _ in peaks)

    out_mp4 = tmp_path / "hl_out.mp4"
    out_thumb = tmp_path / "hl_thumb.jpg"
    mp4, thumb, dur = render_tiktok_clip(
        source_video=src_mp4,
        segments=[TranscriptSegment(start=1.0, end=5.5, text="Quel KO incroyable au 9e round !")],
        start_time=0.0,
        end_time=6.0,
        output_mp4=out_mp4,
        output_thumb=out_thumb,
        caption_style="hormozi",
        framing_mode="blur_cinema",
        pacing_speed=1.0,
        hook_text="LE KO DU ROUND 9",
        add_hook_banner=True,
        title_overlay_mode="full_video",
        watermark_text="@clip.rd54",
        auto_zoom=False,
        enhance_audio=True,
        work_dir=tmp_path / "work",
        music_preset="none",
        add_sfx_hook=False,
        series_badge_text="BOXE • 1 / 5",
        outro_cta_text="ACTION 2 / 5 SUR LE PROFIL  ›",
    )
    assert mp4.exists() and mp4.stat().st_size > 10000
    assert thumb.exists() and thumb.stat().st_size > 1000
    assert dur >= 4.0
