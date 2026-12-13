"""Tests unitaires pour le moteur Balle Satisfaisante / Ring Breaker (backend/services/satisfying_engine.py)."""
import sys
import wave
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import CreateSatisfyingJobRequest  # noqa: E402
from services.satisfying_engine import (  # noqa: E402
    _clean_song_reveal_title,
    _prerender_finale_overlay,
    _synthesize_bounce_ticks_wav,
)


def test_clean_song_reveal_title():
    assert _clean_song_reveal_title("PNL - J'comprends pas [Clip Officiel]") == "J'COMPRENDS PAS"
    assert _clean_song_reveal_title("Maes - Akatsuki (Official Video)") == "AKATSUKI"
    assert _clean_song_reveal_title("") == "DEVINE LE SON ?"


def test_prerender_finale_overlay_produces_rgba_with_content():
    rgba = _prerender_finale_overlay(540, 960, "?", "J'COMPRENDS PAS", (236, 162, 46))
    assert rgba.shape == (960, 540, 4)
    assert int(rgba[:, :, 3].max()) == 255


def test_synthesize_bounce_ticks_wav(tmp_path):
    events = [(0.2, 0.8, 0), (0.5, 0.7, 1), (0.9, 0.9, 2)]
    out = _synthesize_bounce_ticks_wav(2.0, events, tmp_path / "ticks.wav")
    assert out.exists()
    with wave.open(str(out), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getframerate() == 44100


def test_satisfying_job_request_validates_youtube_sound_url():
    ok = CreateSatisfyingJobRequest(
        ring_count=1500,
        target_duration=30,
        palette="lecomparo",
        spiral_style="zigzag_vortex",
        music_style="youtube_sound",
        music_youtube_url="https://youtu.be/dQw4w9WgXcQ",
    )
    assert ok.ring_count == 1500
    assert ok.music_youtube_url == "https://youtu.be/dQw4w9WgXcQ"

    with pytest.raises(ValueError):
        CreateSatisfyingJobRequest(
            music_style="youtube_sound",
            music_youtube_url="--exec=id https://youtu.be/dQw4w9WgXcQ",
        )
