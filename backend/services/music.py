import wave
from pathlib import Path
from typing import Dict, Optional

import numpy as np

from models import MusicPreset

ASSETS_MUSIC_DIR = Path(__file__).resolve().parent.parent / "assets" / "music"
SR = 44100


def resolve_auto_music_preset(title: str, emotion_score: int, pacing_score: int) -> MusicPreset:
    lower = title.lower()
    if any(k in lower for k in ("mystère", "histoire", "secret", "braquage", "vérité", "choc", "peur", "morale")):
        return "suspense_story"
    if any(k in lower for k in ("sport", "muscu", "combat", "discipline", "mental", "victoire", "voiture", "gta")):
        return "phonk_drive"
    if any(k in lower for k in ("argent", "business", "million", "finance", "entrepreneur", "succès", "pnl", "rap")):
        return "luxury_trap"
    if any(k in lower for k in ("ia", "tech", "gaming", "jeu", "outil", "incroyable")):
        return "hype_electro"
    if emotion_score >= 92 and pacing_score >= 92:
        return "phonk_drive"
    return "luxury_trap"


def _add_at(buf: np.ndarray, sig: np.ndarray, pos: int) -> None:
    if pos >= len(buf):
        return
    end = min(len(buf), pos + len(sig))
    buf[pos:end] += sig[: end - pos]


def _make_kick(sr: int = SR, punch: float = 1.0) -> np.ndarray:
    dur = 0.22
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    phase = 2 * np.pi * (46.0 * t + (125.0 / 26.0) * (1.0 - np.exp(-26.0 * t)))
    env = np.exp(-t * 14.0)
    click = np.sin(2 * np.pi * 1600.0 * t) * np.exp(-t * 190.0) * 0.22
    return np.tanh((np.sin(phase) * env * 1.35 + click) * punch) * 0.68


def _make_snare(rng: np.random.Generator, sr: int = SR, tight: float = 1.0) -> np.ndarray:
    dur = 0.18
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    noise = rng.normal(0.0, 1.0, len(t)).astype(np.float32)
    # Crisp high-pass snare snap via first-order diff
    hp = np.diff(noise, prepend=noise[0])
    body = np.sin(2 * np.pi * 195.0 * t) * np.exp(-t * 28.0) * 0.35
    snap = hp * np.exp(-t * (24.0 * tight)) * 0.32
    return np.tanh((body + snap) * 1.15) * 0.55


def _make_hihat(rng: np.random.Generator, sr: int = SR, open_hat: bool = False) -> np.ndarray:
    dur = 0.14 if open_hat else 0.055
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    noise = rng.normal(0.0, 1.0, len(t)).astype(np.float32)
    hp = np.diff(np.diff(noise, prepend=noise[0]), prepend=0.0)
    decay = 22.0 if open_hat else 78.0
    return np.clip(hp, -1.0, 1.0) * np.exp(-t * decay) * 0.18


def _make_cowbell(freq: float, dur: float, sr: int = SR) -> np.ndarray:
    """Iconic 808 Phonk metallic cowbell tone (dual detuned square-like partials)."""
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    s1 = np.tanh(np.sin(2 * np.pi * freq * t) * 2.4)
    s2 = np.tanh(np.sin(2 * np.pi * (freq * 1.498) * t) * 2.0)
    env = np.exp(-t * 9.5) * np.minimum(1.0, t / 0.004)
    return (s1 * 0.55 + s2 * 0.35) * env * 0.24


def _make_bell_pluck(freq: float, dur: float, sr: int = SR) -> np.ndarray:
    """Dreamy Cloud-Rap / PNL melancholic glassy bell pluck."""
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    tone = (
        np.sin(2 * np.pi * freq * t) * 0.58
        + np.sin(2 * np.pi * (freq * 2.0) * t) * 0.22 * np.exp(-t * 6.0)
        + np.sin(2 * np.pi * (freq * 3.0) * t) * 0.08 * np.exp(-t * 12.0)
    )
    env = np.exp(-t * 3.6) * np.minimum(1.0, t / 0.012)
    return tone * env * 0.28


def _make_piano_note(freq: float, dur: float, sr: int = SR) -> np.ndarray:
    """Warm cinematic felt piano / Rhodes note for Suspense & Lo-Fi."""
    t = np.linspace(0.0, dur, int(sr * dur), dtype=np.float32)
    tone = (
        np.sin(2 * np.pi * freq * t) * 0.62
        + np.sin(2 * np.pi * (freq * 2.002) * t) * 0.22 * np.exp(-t * 3.2)
        + np.sin(2 * np.pi * (freq * 3.0) * t) * 0.07 * np.exp(-t * 7.5)
    )
    env = np.exp(-t * 2.1) * np.minimum(1.0, t / 0.015)
    return tone * env * 0.25


def prepare_background_music(
    preset: MusicPreset,
    duration_sec: float,
    add_sfx_hook: bool,
    output_wav: Path,
    title: str = "",
    emotion_score: int = 85,
    pacing_score: int = 85,
) -> Optional[Path]:
    """
    Returns either a user-supplied custom MP3/WAV from backend/assets/music/<preset>.*
    or synthesizes a studio-mastered 44.1kHz stereo NumPy beat tailored for viral TikToks:
    - phonk_drive: 134 BPM 808 Phonk cowbell + punchy 808s + rolling trap hats
    - luxury_trap: 122 BPM Cloud-Rap / PNL atmospheric pad + glassy bell melody + gliding 808
    - suspense_story: 92 BPM dark Hans Zimmer cello drone + felt minor piano + heartbeat sub
    - hype_electro: 128 BPM four-on-the-floor sidechained synth stabs + bright arp
    - lofi_podcast: 84 BPM warm Rhodes 7th chords + soft groove + gentle vinyl warmth
    """
    if preset == "none":
        return None

    effective: MusicPreset = (
        resolve_auto_music_preset(title, emotion_score, pacing_score)
        if preset == "auto_ai"
        else preset
    )

    # 1. User-provided royalty-free MP3/WAV takes priority if placed in backend/assets/music/
    for ext in ("mp3", "wav", "m4a"):
        custom = ASSETS_MUSIC_DIR / f"{effective}.{ext}"
        if custom.exists():
            return custom

    total_dur = max(4.0, duration_sec + 1.0)
    n_samples = int(total_dur * SR)
    t = np.linspace(0.0, total_dur, n_samples, dtype=np.float32)

    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)
    rng = np.random.default_rng(42 + abs(hash(effective)) % 997)

    bpm_map: Dict[str, float] = {
        "phonk_drive": 134.0,
        "suspense_story": 92.0,
        "luxury_trap": 122.0,
        "hype_electro": 128.0,
        "lofi_podcast": 84.0,
    }
    bpm = bpm_map.get(effective, 122.0)
    beat_sec = 60.0 / bpm
    step_sec = beat_sec / 4.0  # 16th-note grid
    total_steps = int(total_dur / step_sec)

    kick = _make_kick(SR, punch=1.25 if effective == "phonk_drive" else 0.95)
    snare = _make_snare(rng, SR, tight=1.2 if effective in ("phonk_drive", "luxury_trap") else 0.85)
    hat_c = _make_hihat(rng, SR, open_hat=False)
    hat_o = _make_hihat(rng, SR, open_hat=True)

    # Wide atmospheric stereo pad bed (detuned L/R oscillators -> genuine cinema stereo!)
    if effective == "suspense_story":
        # Dark D-minor cinema drone + breathing sub-swell
        swell = 0.55 + 0.45 * np.sin(2 * np.pi * 0.18 * t)
        pad_l = (np.sin(2 * np.pi * 73.42 * t) * 0.24 + np.sin(2 * np.pi * 110.0 * t) * 0.14 + np.sin(2 * np.pi * 146.83 * t) * 0.10) * swell
        pad_r = (np.sin(2 * np.pi * 73.65 * t) * 0.24 + np.sin(2 * np.pi * 110.3 * t) * 0.14 + np.sin(2 * np.pi * 174.61 * t) * 0.09) * swell
    elif effective == "luxury_trap":
        # Dreamy PNL / Cloud-Rap G-minor lush pad
        swell = 0.65 + 0.35 * np.sin(2 * np.pi * 0.22 * t)
        pad_l = (np.sin(2 * np.pi * 98.0 * t) * 0.20 + np.sin(2 * np.pi * 196.0 * t) * 0.11 + np.sin(2 * np.pi * 233.08 * t) * 0.09) * swell
        pad_r = (np.sin(2 * np.pi * 98.3 * t) * 0.20 + np.sin(2 * np.pi * 196.5 * t) * 0.11 + np.sin(2 * np.pi * 293.66 * t) * 0.09) * swell
    elif effective == "lofi_podcast":
        # Warm F-major7 Rhodes bed + super soft vinyl crackle
        pad_l = (np.sin(2 * np.pi * 174.61 * t) * 0.14 + np.sin(2 * np.pi * 220.0 * t) * 0.10 + np.sin(2 * np.pi * 261.63 * t) * 0.08)
        pad_r = (np.sin(2 * np.pi * 174.9 * t) * 0.14 + np.sin(2 * np.pi * 220.4 * t) * 0.10 + np.sin(2 * np.pi * 329.63 * t) * 0.08)
    elif effective == "hype_electro":
        # Pumping sidechained EDM pad
        pump = 1.0 - 0.62 * np.exp(-((t % beat_sec) * 9.0))
        pad_l = (np.sin(2 * np.pi * 130.81 * t) * 0.18 + np.sin(2 * np.pi * 196.0 * t) * 0.12) * pump
        pad_r = (np.sin(2 * np.pi * 131.2 * t) * 0.18 + np.sin(2 * np.pi * 261.63 * t) * 0.11) * pump
    else:  # phonk_drive
        pad_l = np.sin(2 * np.pi * 46.25 * t) * 0.16
        pad_r = np.sin(2 * np.pi * 46.45 * t) * 0.16

    left += pad_l
    right += pad_r

    # Step-sequenced drums + iconic melodies
    phonk_mel = [587.33, 0, 698.46, 0, 659.25, 0, 587.33, 523.25, 587.33, 0, 698.46, 783.99, 659.25, 0, 523.25, 0]
    trap_mel = [392.0, 0, 0, 466.16, 0, 0, 587.33, 0, 523.25, 0, 0, 466.16, 0, 392.0, 349.23, 0]
    susp_mel = [293.66, 0, 349.23, 0, 440.0, 0, 349.23, 0, 311.13, 0, 349.23, 0, 440.0, 0, 293.66, 0]
    electro_mel = [261.63, 329.63, 392.0, 523.25, 392.0, 329.63, 293.66, 392.0]
    lofi_chords = [
        [174.61, 220.0, 261.63, 329.63],
        [146.83, 174.61, 220.0, 261.63],
        [196.0, 246.94, 293.66, 349.23],
        [130.81, 164.81, 196.0, 246.94],
    ]

    for st in range(total_steps):
        pos = int(st * step_sec * SR)
        bar_step = st % 16

        if effective == "phonk_drive":
            if bar_step in (0, 6, 10):
                _add_at(left, kick, pos)
                _add_at(right, kick, pos)
            if bar_step in (4, 12):
                _add_at(left, snare * 0.95, pos)
                _add_at(right, snare * 0.95, pos)
            if bar_step % 2 == 0 or bar_step in (13, 14, 15):
                vel = 0.7 if bar_step % 2 == 0 else 0.45
                _add_at(left, hat_c * vel, pos)
                _add_at(right, hat_c * (vel * 0.85), pos)
            nf = phonk_mel[bar_step]
            if nf > 0:
                cb = _make_cowbell(nf, step_sec * 1.9, SR)
                _add_at(left, cb * 0.92, pos)
                _add_at(right, cb * 1.05, pos)

        elif effective == "luxury_trap":
            if bar_step in (0, 7, 10):
                _add_at(left, kick * 0.88, pos)
                _add_at(right, kick * 0.88, pos)
            if bar_step == 8:
                _add_at(left, snare * 0.80, pos)
                _add_at(right, snare * 0.80, pos)
            if bar_step % 2 == 0 or bar_step in (11, 14, 15):
                h = hat_o if bar_step == 14 else hat_c
                _add_at(left, h * 0.75, pos)
                _add_at(right, h * 0.90, pos)
            nf = trap_mel[bar_step]
            if nf > 0:
                pl = _make_bell_pluck(nf, step_sec * 3.8, SR)
                pan_l = 0.82 if (st % 2 == 0) else 1.08
                pan_r = 1.08 if (st % 2 == 0) else 0.82
                _add_at(left, pl * pan_l, pos)
                _add_at(right, pl * pan_r, pos)

        elif effective == "suspense_story":
            # Deep cinematic heartbeat kick on beat 1 & 1.5
            if bar_step in (0, 3):
                _add_at(left, kick * (0.72 if bar_step == 0 else 0.44), pos)
                _add_at(right, kick * (0.72 if bar_step == 0 else 0.44), pos)
            nf = susp_mel[bar_step]
            if nf > 0:
                pn = _make_piano_note(nf, step_sec * 4.2, SR)
                _add_at(left, pn * 0.95, pos)
                _add_at(right, pn * 1.04, pos)

        elif effective == "hype_electro":
            if bar_step % 4 == 0:
                _add_at(left, kick * 0.95, pos)
                _add_at(right, kick * 0.95, pos)
            if bar_step in (4, 12):
                _add_at(left, snare * 0.72, pos)
                _add_at(right, snare * 0.72, pos)
            if bar_step % 2 == 1:
                _add_at(left, hat_o * 0.6, pos)
                _add_at(right, hat_o * 0.7, pos)
            nf = electro_mel[st % len(electro_mel)]
            pl = _make_bell_pluck(nf, step_sec * 1.6, SR) * 0.8
            _add_at(left, pl * 0.9, pos)
            _add_at(right, pl * 1.05, pos)

        else:  # lofi_podcast
            if bar_step in (0, 10):
                _add_at(left, kick * 0.52, pos)
                _add_at(right, kick * 0.52, pos)
            if bar_step in (4, 12):
                _add_at(left, snare * 0.35, pos)
                _add_at(right, snare * 0.35, pos)
            if bar_step == 0:
                chord = lofi_chords[(st // 16) % len(lofi_chords)]
                for ci, cf in enumerate(chord):
                    pn = _make_piano_note(cf, step_sec * 14.0, SR) * 0.38
                    _add_at(left, pn * (0.85 + 0.1 * (ci % 2)), pos)
                    _add_at(right, pn * (1.05 - 0.1 * (ci % 2)), pos)

    # Optional Intro Hook Sub-Drop at 0:00 to instantly catch attention
    if add_sfx_hook:
        hook_dur = 0.50
        ht = np.linspace(0.0, hook_dur, int(SR * hook_dur), dtype=np.float32)
        h_phase = 2 * np.pi * (38.0 * ht + (145.0 / 9.0) * (1.0 - np.exp(-9.0 * ht)))
        h_sig = np.sin(h_phase) * np.exp(-ht * 5.2) * 0.58
        _add_at(left, h_sig, 0)
        _add_at(right, h_sig, 0)

    # Master fade in/out + warm soft-clip limiter
    fade_in = np.minimum(1.0, t / 0.12)
    fade_out = np.where(t > duration_sec - 0.75, np.maximum(0.0, (duration_sec - t) / 0.75), 1.0)
    env = (fade_in * fade_out).astype(np.float32)

    left = np.tanh(left * 1.15) * env * 0.88
    right = np.tanh(right * 1.15) * env * 0.88

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    stereo = np.stack([np.clip(left, -0.96, 0.96), np.clip(right, -0.96, 0.96)], axis=1)
    pcm = (stereo * 32767.0).astype("<i2")
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    return output_wav
