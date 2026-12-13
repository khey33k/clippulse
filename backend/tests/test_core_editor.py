"""Tests unitaires pour le moteur Edit / Core V4 (backend/services/core_editor.py)."""
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import CreateEditCoreRequest  # noqa: E402
from services.core_editor import (  # noqa: E402
    _is_end_credits_frame,
    _safe_content_bounds,
    plan_beat_timeline,
    synthesize_hard_edit_beat,
    synthesize_slowed_reverb_core_music,
)


def test_end_credits_detector_rejects_credits_and_black_but_keeps_real_scene():
    # Simulated scrolling white credits on pure black background
    credits = np.full((180, 320), 6, dtype=np.uint8)
    credits[40:140, 100:220:4] = 240
    assert _is_end_credits_frame(credits) is True

    # Pure black fade
    black = np.full((180, 320), 5, dtype=np.uint8)
    assert _is_end_credits_frame(black) is True

    # Normal cinematic frame with natural midtones
    rng = np.random.default_rng(42)
    scene = rng.integers(45, 185, size=(180, 320), dtype=np.uint8)
    assert _is_end_credits_frame(scene) is False


def test_safe_content_bounds_skips_series_end_credits():
    # 12-minute series episode (e.g., La Réelle Vie de Maes = 720s)
    u0, u1 = _safe_content_bounds(720.0, 2.0)
    assert u0 >= 40.0
    assert u1 <= 720.0 * 0.83


def test_plan_beat_timeline_hard_edit_is_snappy_and_snaps_to_onsets():
    moments = [{"start_time": i * 5.0, "end_time": i * 5.0 + 2.5} for i in range(12)]
    durs, drop_t = plan_beat_timeline(moments, vibe="hard_edit", target_duration=22, bpm=132.0)
    assert len(durs) == 12
    assert 2.5 <= drop_t <= 3.7
    # Post-drop velocity cuts are fast & punchy (not sluggish 3.6s!)
    assert all(0.55 <= d <= 1.85 for d in durs[1:])

    # Verify onset snapping pulls cut boundary onto nearby beat peak
    target_cut = drop_t + durs[1]
    snapped_durs, _ = plan_beat_timeline(
        moments,
        vibe="hard_edit",
        target_duration=22,
        bpm=132.0,
        onset_times=[
            drop_t,
            target_cut + 0.08,
            target_cut + 1.1,
            target_cut + 2.2,
        ],
        bgm_offset=0.0,
    )
    assert abs((drop_t + snapped_durs[1]) - (target_cut + 0.08)) < 0.01


def test_synthesizers_produce_valid_stereo_wavs(tmp_path):
    p_wav, p_bpm = synthesize_hard_edit_beat(8.0, tmp_path / "phonk.wav", drop_time=3.0, style="phonk_drive")
    assert p_wav.exists() and p_bpm == 132.0
    with wave.open(str(p_wav), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 44100
        assert wf.getnframes() > 44100 * 7

    s_wav, s_bpm = synthesize_slowed_reverb_core_music(8.0, tmp_path / "slow.wav", drop_time=3.0)
    assert s_wav.exists() and s_bpm == 78.0


def test_edit_core_request_validates_music_youtube_url():
    ok = CreateEditCoreRequest(
        youtube_urls=["https://youtu.be/dQw4w9WgXcQ"],
        music_style="youtube_sound",
        music_youtube_url="https://youtu.be/dQw4w9WgXcQ",
        clip_count=18,
        velocity_effects=True,
        cinema_bars=True,
        show_title=False,
    )
    assert ok.music_youtube_url == "https://youtu.be/dQw4w9WgXcQ"
    assert ok.clip_count == 18
    assert ok.show_title is False
    assert ok.transition_sfx is False

    with pytest.raises(ValueError):
        CreateEditCoreRequest(
            youtube_urls=["https://youtu.be/dQw4w9WgXcQ"],
            music_style="youtube_sound",
            music_youtube_url="--exec=id https://youtu.be/dQw4w9WgXcQ",
        )
