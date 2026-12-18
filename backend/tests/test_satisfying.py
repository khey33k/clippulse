"""Tests unitaires pour le moteur Balle Satisfaisante / Ring Breaker (backend/services/satisfying_engine.py)."""
import shutil
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import CreateSatisfyingJobRequest  # noqa: E402
from services.satisfying_engine import (  # noqa: E402
    _build_gated_satisfying_audio,
    _clean_song_reveal_title,
    _extract_audio_multiband,
    _prerender_finale_overlay,
    _synthesize_bounce_ticks_wav,
    synthesize_hard_edit_beat,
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
    assert ok.audio_gate_effect is True

    off = CreateSatisfyingJobRequest(audio_gate_effect=False)
    assert off.audio_gate_effect is False

    with pytest.raises(ValueError):
        CreateSatisfyingJobRequest(
            music_style="youtube_sound",
            music_youtube_url="--exec=id https://youtu.be/dQw4w9WgXcQ",
        )


def test_build_gated_satisfying_audio_opens_clarity_in_holes(tmp_path):
    if shutil.which("ffmpeg") is None and not Path("/opt/homebrew/bin/ffmpeg").exists():
        pytest.skip("ffmpeg indisponible")
    bgm = tmp_path / "bgm.wav"
    synthesize_hard_edit_beat(5.5, bgm, drop_time=0.8, style="phonk_drive")
    fps = 30
    dur = 5.0
    n_f = int(dur * fps)

    # Verify multi-band (bass + voice + highs + beats) extraction
    b_env, v_env, h_env, beats = _extract_audio_multiband(bgm, dur, fps, 0.0, tmp_path)
    assert len(b_env) == n_f and len(v_env) == n_f and len(h_env) == n_f
    assert float(b_env.max()) > 0.7 and float(v_env.max()) > 0.7 and int(beats.sum()) >= 1

    env = np.zeros(n_f, dtype=np.float32)
    env[int(1.6 * fps) : int(3.0 * fps)] = 1.0  # ball escapes through a hole!
    bounce = np.zeros(n_f, dtype=np.float32)
    bounce[10:40:10] = 0.9
    susp = np.zeros(n_f, dtype=np.float32)
    susp[int(3.2 * fps) : int(4.4 * fps)] = 1.0
    out = _build_gated_satisfying_audio(
        bgm,
        0.0,
        dur,
        env,
        fps,
        tmp_path / "gated.wav",
        tmp_path,
        bounce_env=bounce,
        suspense_env=susp,
    )
    assert out.exists()
    with wave.open(str(out), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    assert sr == 44100 and ch == 2
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32).reshape(-1, ch).mean(axis=1) / 32768.0
    assert abs(len(x) / sr - dur) < 0.15

    def hi_ratio(t0: float, t1: float) -> float:
        seg = x[int(t0 * sr) : int(t1 * sr)]
        spec = np.abs(np.fft.rfft(seg))
        freqs = np.fft.rfftfreq(len(seg), 1.0 / sr)
        return float(np.sum(spec[freqs > 1800] ** 2) / (np.sum(spec ** 2) + 1e-12))

    trapped_hi = hi_ratio(0.3, 1.3)
    hole_hi = hi_ratio(1.8, 2.8)
    assert hole_hi > trapped_hi * 8.0
