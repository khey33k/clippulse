import subprocess
import wave
from pathlib import Path
from typing import List, Tuple

import numpy as np

from services.editor import resolve_ffmpeg_bin

ASSETS_SFX_DIR = Path(__file__).resolve().parent.parent / "assets" / "sfx"
SR = 44100


def _write_stereo_wav(path: Path, left: np.ndarray, right: np.ndarray, sr: int = SR) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    l_clean = np.nan_to_num(left, nan=0.0, posinf=0.0, neginf=0.0)
    r_clean = np.nan_to_num(right, nan=0.0, posinf=0.0, neginf=0.0)
    stereo = np.stack([np.clip(l_clean, -0.96, 0.96), np.clip(r_clean, -0.96, 0.96)], axis=1)
    pcm = (stereo * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def _one_pole_lp(sig: np.ndarray, cutoff_hz: float, sr: int = SR) -> np.ndarray:
    """Fast vectorized-ish smoothing / simple moving-average lowpass for clean SFX air."""
    win = max(1, int(sr / max(200.0, cutoff_hz * 2.2)))
    if win <= 1:
        return sig
    kernel = np.ones(win, dtype=np.float32) / float(win)
    return np.convolve(sig, kernel, mode="same")


def get_sfx_path(kind: str) -> Path:
    """
    Returns a cached studio-grade 44.1kHz stereo SFX WAV (whoosh, boom, riser,
    shutter, pop, ding). Supports user drop-in overrides in backend/assets/sfx/<kind>.wav.
    """
    ASSETS_SFX_DIR.mkdir(parents=True, exist_ok=True)
    for ext in ("wav", "mp3"):
        custom = ASSETS_SFX_DIR / f"{kind}.{ext}"
        if custom.exists() and custom.stat().st_size > 1000:
            return custom

    out = ASSETS_SFX_DIR / f"{kind}.wav"
    rng = np.random.default_rng(abs(hash(kind)) % 100000)

    if kind == "whoosh":
        dur = 0.34
        t = np.linspace(0.0, dur, int(SR * dur), dtype=np.float32)
        env = np.maximum(0.0, np.sin(np.pi * (t / dur))) ** 1.7
        noise = rng.normal(0.0, 1.0, len(t)).astype(np.float32)
        air_low = _one_pole_lp(noise, 1100.0)
        air_hi = _one_pole_lp(noise, 3400.0) - air_low
        # Sweep from warm low air to crisp high air and back + subtle sub swish
        sweep = (air_low * 0.72 + air_hi * (0.55 * env)) * env
        sub = np.sin(2 * np.pi * (95.0 + 75.0 * env) * t) * 0.22 * env
        sig = np.tanh((sweep * 1.6 + sub) * 1.15) * 0.72
        # Stereo left -> right Doppler pan
        pan_l = np.cos(0.5 * np.pi * (t / dur))
        pan_r = np.sin(0.5 * np.pi * (t / dur))
        return _write_stereo_wav(out, sig * (0.45 + 0.55 * pan_l), sig * (0.45 + 0.55 * pan_r))

    if kind == "boom":
        dur = 0.68
        t = np.linspace(0.0, dur, int(SR * dur), dtype=np.float32)
        # Cinematic Vine/Trailer sub-drop (95Hz -> 32Hz) + crisp transient thump
        phase = 2 * np.pi * (32.0 * t + (63.0 / 9.0) * (1.0 - np.exp(-9.0 * t)))
        sub = np.sin(phase) * np.exp(-t * 4.2)
        punch = np.sin(2 * np.pi * 140.0 * t) * np.exp(-t * 36.0) * 0.55
        click = _one_pole_lp(rng.normal(0.0, 1.0, len(t)).astype(np.float32), 1800.0) * np.exp(-t * 45.0) * 0.35
        sig = np.tanh((sub * 1.45 + punch + click) * 1.2) * 0.85
        return _write_stereo_wav(out, sig, sig)

    if kind == "riser":
        dur = 0.85
        t = np.linspace(0.0, dur, int(SR * dur), dtype=np.float32)
        u = t / dur
        env = (u ** 2.2) * np.where(u > 0.94, np.maximum(0.0, (1.0 - u) / 0.06), 1.0)
        freq = 120.0 + 680.0 * (u ** 2.1)
        phase = 2 * np.pi * np.cumsum(freq) / SR
        tone = (np.sin(phase) * 0.45 + np.sin(phase * 1.5) * 0.25) * env
        air = _one_pole_lp(rng.normal(0.0, 1.0, len(t)).astype(np.float32), 2800.0) * env * 0.42
        sig = np.tanh((tone + air) * 1.1) * 0.65
        return _write_stereo_wav(out, sig, sig * 0.96)

    if kind == "shutter":
        dur = 0.32
        t = np.linspace(0.0, dur, int(SR * dur), dtype=np.float32)
        noise = rng.normal(0.0, 1.0, len(t)).astype(np.float32)
        # Dual crisp mechanical shutter clicks (0ms + 48ms) + clean high focus ping
        c1 = noise * np.exp(-t * 140.0) * 0.75
        t2 = np.maximum(0.0, t - 0.048)
        c2 = np.where(t >= 0.048, noise * np.exp(-t2 * 160.0) * 0.55, 0.0)
        ping = (
            np.sin(2 * np.pi * 1318.5 * t) * 0.25 + np.sin(2 * np.pi * 1975.5 * t) * 0.14
        ) * np.exp(-t * 11.0)
        sig = np.tanh((c1 + c2 + ping) * 1.15) * 0.78
        return _write_stereo_wav(out, sig, sig)

    if kind == "pop":
        dur = 0.15
        t = np.linspace(0.0, dur, int(SR * dur), dtype=np.float32)
        # Tactile upward pitch pop (260Hz -> 620Hz) like CapCut / MoraleCachée UI pop!
        freq = 260.0 + 360.0 * (1.0 - np.exp(-t * 42.0))
        phase = 2 * np.pi * np.cumsum(freq) / SR
        sig = np.sin(phase) * np.exp(-t * 28.0) * 0.72
        return _write_stereo_wav(out, sig, sig)

    # Default: "ding" — bright, clean reveal chime
    dur = 0.50
    t = np.linspace(0.0, dur, int(SR * dur), dtype=np.float32)
    bell = (
        np.sin(2 * np.pi * 1046.5 * t) * 0.52
        + np.sin(2 * np.pi * 1567.98 * t) * 0.28
        + np.sin(2 * np.pi * 2093.0 * t) * 0.16
    ) * np.exp(-t * 7.2)
    env_in = np.minimum(1.0, t / 0.008)
    sig = bell * env_in * 0.75
    return _write_stereo_wav(out, sig, sig * 0.94)


def mix_sfx_events_into_wav(
    base_wav: Path,
    sfx_events: List[Tuple[float, str, float]],
    out_wav: Path,
) -> Path:
    """
    Mixes timestamped studio SFX events [(time_sec, sfx_kind, volume), ...]
    onto base_wav cleanly using FFmpeg adelay + amix (zero voice distortion).
    """
    valid_events = [(max(0.0, float(t)), str(k), float(v)) for (t, k, v) in sfx_events if t >= 0.0]
    if not valid_events:
        return base_wav

    # Cap at 16 events to keep FFmpeg graph lean and blazing fast
    valid_events = valid_events[:16]
    ffmpeg_bin = resolve_ffmpeg_bin()

    cmd = [ffmpeg_bin, "-y", "-i", str(base_wav)]
    filter_parts: List[str] = ["[0:a]aresample=44100,aformat=channel_layouts=stereo[base]"]
    mix_labels: List[str] = ["[base]"]

    for idx, (ts, kind, vol) in enumerate(valid_events, start=1):
        sfx_file = get_sfx_path(kind)
        cmd.extend(["-i", str(sfx_file)])
        ms = int(round(ts * 1000.0))
        safe_vol = max(0.08, min(0.95, vol))
        filter_parts.append(
            f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={safe_vol:.3f},adelay={ms}|{ms}[s{idx}]"
        )
        mix_labels.append(f"[s{idx}]")

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[out]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[out]",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(out_wav),
        ]
    )
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
    except subprocess.TimeoutExpired:
        return base_wav
    if res.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000:
        return out_wav
    return base_wav
