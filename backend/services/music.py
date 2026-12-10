import math
import struct
import wave
from pathlib import Path
from typing import Dict, Optional

from models import MusicPreset

ASSETS_MUSIC_DIR = Path(__file__).resolve().parent.parent / "assets" / "music"


def resolve_auto_music_preset(title: str, emotion_score: int, pacing_score: int) -> MusicPreset:
    lower = title.lower()
    if any(k in lower for k in ("mystère", "histoire", "secret", "braquage", "vérité", "choc", "peur")):
        return "suspense_story"
    if any(k in lower for k in ("sport", "muscu", "combat", "discipline", "mental", "victoire")):
        return "phonk_drive"
    if any(k in lower for k in ("argent", "business", "million", "finance", "entrepreneur", "succès")):
        return "luxury_trap"
    if any(k in lower for k in ("ia", "tech", "gaming", "jeu", "outil", "incroyable")):
        return "hype_electro"
    if emotion_score >= 92 and pacing_score >= 92:
        return "phonk_drive"
    return "luxury_trap"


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
    or synthesizes a clean, punchy, royalty-free attention bed WAV on the fly.
    """
    if preset == "none":
        return None

    effective: MusicPreset = (
        resolve_auto_music_preset(title, emotion_score, pacing_score)
        if preset == "auto_ai"
        else preset
    )

    # 1. Use user-provided royalty-free MP3/WAV if present in backend/assets/music/
    for ext in ("mp3", "wav", "m4a"):
        custom = ASSETS_MUSIC_DIR / f"{effective}.{ext}"
        if custom.exists():
            return custom

    # 2. Synthesize a clean procedural attention-grabbing groove WAV (44.1kHz mono->stereo)
    sample_rate = 22050  # Fast synthesis, rich warmth under spoken voice
    total_samples = int(max(4.0, duration_sec + 1.0) * sample_rate)

    profiles: Dict[str, Dict] = {
        "phonk_drive": {"bpm": 132.0, "bass": 46.25, "notes": [146.83, 174.61, 164.81, 146.83], "punch": 0.9},
        "suspense_story": {"bpm": 96.0, "bass": 55.0, "notes": [110.0, 116.54, 130.81, 116.54], "punch": 0.35},
        "luxury_trap": {"bpm": 118.0, "bass": 49.0, "notes": [196.0, 233.08, 293.66, 261.63], "punch": 0.72},
        "hype_electro": {"bpm": 128.0, "bass": 65.41, "notes": [261.63, 329.63, 392.0, 329.63], "punch": 0.8},
        "lofi_podcast": {"bpm": 88.0, "bass": 65.41, "notes": [174.61, 220.0, 261.63, 196.0], "punch": 0.25},
    }
    p = profiles.get(effective, profiles["luxury_trap"])
    beat_sec = 60.0 / p["bpm"]
    step_sec = beat_sec / 2.0
    two_pi = 2.0 * math.pi

    frames = bytearray()
    for n in range(total_samples):
        t = n / sample_rate
        beat_pos = t % beat_sec
        step_idx = int(t / step_sec)
        step_pos = t % step_sec

        # Warm sub-bass pulse
        sub_env = math.exp(-beat_pos * 4.5)
        sub = math.sin(two_pi * p["bass"] * t) * 0.42 * sub_env

        # Punchy attention kick on every beat
        kick = 0.0
        if beat_pos < 0.14:
            k_freq = 42.0 + 110.0 * math.exp(-beat_pos * 28.0)
            kick = math.sin(two_pi * k_freq * beat_pos) * p["punch"] * 0.5 * math.exp(-beat_pos * 18.0)

        # Melodic hook motif (soft sine + harmonic)
        note_freq = p["notes"][step_idx % len(p["notes"])]
        note_env = math.exp(-step_pos * 5.2) * (1.0 if step_idx % 2 == 0 else 0.45)
        melody = (
            math.sin(two_pi * note_freq * t) * 0.22
            + math.sin(two_pi * note_freq * 2.0 * t) * 0.06
        ) * note_env

        # Subtle atmospheric pad for tension/fullness
        pad = math.sin(two_pi * (p["bass"] * 2.0) * t) * 0.08 * (0.65 + 0.35 * math.sin(two_pi * 0.25 * t))

        # Optional 0.4s Intro Hook Whoosh / Sub-Drop Impact at 0:00 to stop the scroll
        sfx = 0.0
        if add_sfx_hook and t < 0.45:
            drop_freq = 190.0 * math.exp(-t * 5.5) + 45.0
            sfx = math.sin(two_pi * drop_freq * t) * 0.48 * math.exp(-t * 4.8)

        # Fade in & out
        env = 1.0
        if t < 0.12:
            env = t / 0.12
        elif t > duration_sec - 0.7:
            env = max(0.0, (duration_sec - t) / 0.7)

        sample = max(-0.95, min(0.95, (sub + kick + melody + pad + sfx) * env))
        ival = int(sample * 32767)
        frames.extend(struct.pack("<hh", ival, ival))

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))

    return output_wav
