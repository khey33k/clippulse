import json
import os
import re
import shutil
import subprocess
import threading
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from models import (
    CaptionStyle,
    CoreAudioMix,
    CoreColorGrade,
    CoreMusicStyle,
    CoreVibe,
    MusicPreset,
    TranscriptSegment,
)
from services.editor import (
    _build_concat_caption_stream,
    _escape_ffmpeg_path,
    _find_bold_font_path,
    _wrap_text_lines,
    ffmpeg_supports_ass,
    generate_tiktok_ass_file,
    resolve_ffmpeg_bin,
)
from services.music import ASSETS_MUSIC_DIR, SR, prepare_background_music
from services.sfx import mix_sfx_events_into_wav
from services.transitions import stitch_clips_with_transitions
from services.youtube import download_youtube_audio

CUSTOM_CORE_STEM = "custom_core"

_YUNET_LOCK = threading.Lock()
_YUNET_DETECTOR: Any = None
_YUNET_INIT_TRIED = False


def _get_yunet_detector():
    """Lazily loads & caches the OpenCV YuNet face detector singleton (15x faster scanning)."""
    global _YUNET_DETECTOR, _YUNET_INIT_TRIED
    with _YUNET_LOCK:
        if _YUNET_INIT_TRIED:
            return _YUNET_DETECTOR
        _YUNET_INIT_TRIED = True
        try:
            import cv2  # type: ignore

            model_path = (
                Path(__file__).resolve().parent.parent
                / "assets"
                / "models"
                / "face_detection_yunet_2023mar.onnx"
            )
            if model_path.exists() and hasattr(cv2, "FaceDetectorYN"):
                _YUNET_DETECTOR = cv2.FaceDetectorYN.create(
                    str(model_path), "", (320, 180), 0.58, 0.3, 5
                )
        except Exception:
            _YUNET_DETECTOR = None
        return _YUNET_DETECTOR


def _find_editorial_font_path(style: str) -> Optional[str]:
    """Selects authentic cinema/editorial macOS fonts with safe cross-platform fallbacks."""
    candidates: Dict[str, List[str]] = {
        "serif_italic": [
            "/System/Library/Fonts/NewYorkItalic.ttf",
            "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
            "/System/Library/Fonts/Supplemental/Baskerville.ttc",
            "/System/Library/Fonts/Palatino.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        ],
        "serif_bold": [
            "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
            "/System/Library/Fonts/NewYork.ttf",
            "/System/Library/Fonts/Supplemental/Baskerville.ttc",
            "/System/Library/Fonts/Palatino.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        ],
        "condensed_bold": [
            "/System/Library/Fonts/Avenir Next Condensed.ttc",
            "/System/Library/Fonts/Supplemental/Impact.ttf",
            "/System/Library/Fonts/Supplemental/Futura.ttc",
            "/System/Library/Fonts/Avenir Next.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
        "rounded_bold": [
            "/System/Library/Fonts/SFNSRounded.ttf",
            "/System/Library/Fonts/Avenir Next.ttc",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
    }
    for p in candidates.get(style, []):
        if Path(p).exists():
            return p
    return _find_bold_font_path()


def get_custom_core_audio_path() -> Optional[Path]:
    ASSETS_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    for ext in ("mp3", "wav", "m4a"):
        p = ASSETS_MUSIC_DIR / f"{CUSTOM_CORE_STEM}.{ext}"
        if p.exists() and p.stat().st_size > 2000:
            return p
    return None


def _probe_duration(media_path: Path) -> float:
    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin:
        try:
            res = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(media_path),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            val = float(res.stdout.strip() or 0.0)
            if val > 0.0:
                return val
        except Exception:
            pass
    ffmpeg_bin = resolve_ffmpeg_bin()
    res = subprocess.run(
        [ffmpeg_bin, "-i", str(media_path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr)
    if not m:
        return 0.0
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def _has_audio_stream(video_path: Path) -> bool:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return True
    try:
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        return bool(res.stdout.strip())
    except Exception:
        return True


def analyze_music_beats(
    audio_path: Path,
    work_dir: Path,
    vibe: CoreVibe = "hard_edit",
) -> Tuple[float, float, List[float]]:
    """
    Pure-NumPy spectral-weighted BPM, real musical drop, and onset-peak analyzer (~0.25s).
    Returns:
      - bpm: detected tempo disambiguated for the target vibe
      - drop_peak_sec: exact timestamp (sec from start of track) of the strongest bass/energy drop
      - onset_times: sorted list of strong rhythmic transient timestamps (sec from start of track)
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    probe_wav = work_dir / "bpm_probe.wav"
    default_bpm = 132.0 if vibe == "hard_edit" else (78.0 if vibe == "nostalgie_core" else 120.0)
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-t",
                "90",
                "-i",
                str(audio_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "11025",
                "-f",
                "wav",
                str(probe_wav),
            ],
            capture_output=True,
            check=False,
            timeout=25,
        )
        if res.returncode != 0 or not probe_wav.exists() or probe_wav.stat().st_size < 4000:
            return default_bpm, 0.0, []

        with wave.open(str(probe_wav), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        total_sec = len(samples) / float(sr)
        if total_sec < 3.5:
            return default_bpm, 0.0, []

        # Low-pass approx (~280 Hz) to isolate kick/808 sub-energy from vocals & hi-hats
        lp_win = max(3, int(sr / 360.0))
        low_band = np.convolve(samples, np.ones(lp_win, dtype=np.float32) / float(lp_win), mode="same")

        hop = 256
        n_frames = len(samples) // hop
        frame_rate = sr / float(hop)  # ~43.07 fps
        full_f = samples[: n_frames * hop].reshape(n_frames, hop)
        low_f = low_band[: n_frames * hop].reshape(n_frames, hop)

        rms_full = np.sqrt(np.mean(full_f * full_f, axis=1) + 1e-8)
        rms_low = np.sqrt(np.mean(low_f * low_f, axis=1) + 1e-8)

        # Bass-weighted onset flux (locks tightly onto kicks & beat drops!)
        flux_full = np.maximum(0.0, np.diff(rms_full, prepend=rms_full[0]))
        flux_low = np.maximum(0.0, np.diff(rms_low, prepend=rms_low[0]))
        onset_env = flux_full * 0.45 + flux_low * 1.15
        onset_centered = onset_env - np.mean(onset_env)

        # Autocorrelation over BPM range [72, 156]
        min_lag = max(4, int(frame_rate * 60.0 / 156.0))
        max_lag = min(len(onset_centered) // 2, int(frame_rate * 60.0 / 72.0))
        if max_lag <= min_lag + 2:
            return default_bpm, 0.0, []

        corrs = np.array(
            [float(np.dot(onset_centered[:-lag], onset_centered[lag:])) for lag in range(min_lag, max_lag + 1)],
            dtype=np.float32,
        )
        # Mild vibe-aware octave preference (avoids half-time 68 BPM on a 136 BPM Phonk track!)
        lags = np.arange(min_lag, max_lag + 1, dtype=np.float32)
        bpms = frame_rate * 60.0 / lags
        if vibe == "hard_edit":
            pref = np.exp(-0.5 * ((bpms - 130.0) / 26.0) ** 2)
        elif vibe == "nostalgie_core":
            pref = np.exp(-0.5 * ((bpms - 86.0) / 24.0) ** 2)
        else:
            pref = np.exp(-0.5 * ((bpms - 114.0) / 30.0) ** 2)
        weighted = np.maximum(0.0, corrs) * (0.65 + 0.35 * pref)
        best_idx = int(np.argmax(weighted))
        bpm = round(float(bpms[best_idx]), 1)
        bpm = max(72.0, min(156.0, bpm))

        # Detect the REAL musical drop point in [3.2s .. min(48s, total_sec - 12s)]
        # A genuine drop has a sharp sustained rise in bass + total energy right after a calmer build-up!
        win = max(1, int(frame_rate * 1.35))
        energy_combo = rms_full * 0.5 + rms_low * 1.1
        smooth = np.convolve(energy_combo, np.ones(win, dtype=np.float32) / float(win), mode="same")
        lo = int(frame_rate * 3.2)
        hi = min(len(smooth) - win, int(frame_rate * min(48.0, max(12.0, total_sec - 10.0))))
        drop_peak_sec = 0.0
        if hi > lo + win:
            # Compare energy AFTER t vs energy BEFORE t
            after = smooth[lo + win // 2 : hi + win // 2]
            before = smooth[max(0, lo - win) : hi - win]
            m_len = min(len(after), len(before))
            if m_len > 4:
                rise = after[:m_len] - before[:m_len]
                # Require a genuine drop jump (>22% of average track energy)
                if float(np.max(rise)) > float(np.mean(smooth)) * 0.22:
                    raw_peak = lo + int(np.argmax(rise))
                    # Refine to the sharpest immediate bass transient within ±0.45s of raw_peak
                    r0 = max(0, raw_peak - int(frame_rate * 0.45))
                    r1 = min(len(onset_env) - 1, raw_peak + int(frame_rate * 0.45))
                    if r1 > r0:
                        refined_peak = r0 + int(np.argmax(onset_env[r0:r1]))
                        drop_peak_sec = round(refined_peak / frame_rate, 3)

        # Extract strong local rhythmic onset peak timestamps across the track
        min_gap_frames = max(3, int(frame_rate * 0.24))
        thr = float(np.mean(onset_env) + 0.75 * np.std(onset_env))
        onset_times: List[float] = []
        last_f = -min_gap_frames
        for fi in range(1, len(onset_env) - 1):
            if (
                fi - last_f >= min_gap_frames
                and onset_env[fi] >= thr
                and onset_env[fi] >= onset_env[fi - 1]
                and onset_env[fi] >= onset_env[fi + 1]
            ):
                onset_times.append(round(fi / frame_rate, 3))
                last_f = fi

        return bpm, drop_peak_sec, onset_times
    except Exception:
        return default_bpm, 0.0, []
    finally:
        probe_wav.unlink(missing_ok=True)


def detect_bpm_and_drop(audio_path: Path, work_dir: Path) -> Tuple[float, float]:
    """Backwards-compatible wrapper returning (bpm, suggested_audio_offset_sec)."""
    bpm, drop_peak_sec, _ = analyze_music_beats(audio_path, work_dir)
    drop_offset = max(0.0, round(drop_peak_sec - 3.4, 2)) if drop_peak_sec > 3.5 else 0.0
    return bpm, drop_offset


def synthesize_slowed_reverb_core_music(
    duration_sec: float,
    output_wav: Path,
    drop_time: float = 3.2,
) -> Tuple[Path, float]:
    """
    Synthesizes an authentic, hypnotic 44.1kHz stereo TikTok 'Core / Nostalgie'
    Slowed + Reverb soundtrack (78 BPM) with genuine muffled build-up -> 0.14s breath ->
    full warm bass + shimmer reverb drop locked to `drop_time`!
    """
    bpm = 78.0
    beat_sec = 60.0 / bpm
    total_dur = max(6.0, duration_sec + 1.2)
    n_samples = int(total_dur * SR)
    t = np.linspace(0.0, total_dur, n_samples, dtype=np.float32)

    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)
    rng = np.random.default_rng(777)

    # 4-bar melancholic viral minor progression (Cm9 -> Abmaj7 -> Fm9 -> G7sus4)
    chord_dur = beat_sec * 4.0
    chords = [
        [130.81, 155.56, 196.00, 233.08, 293.66],  # Cm9
        [103.83, 130.81, 155.56, 196.00, 261.63],  # Abmaj7
        [87.31, 130.81, 155.56, 174.61, 233.08],   # Fm9
        [98.00, 130.81, 146.83, 196.00, 233.08],   # G7sus4
    ]
    roots = [65.41, 51.91, 43.65, 49.00]
    arp_notes = [
        [392.00, 466.16, 587.33, 523.25],
        [392.00, 523.25, 466.16, 311.13],
        [349.23, 466.16, 523.25, 392.00],
        [349.23, 392.00, 466.16, 293.66],
    ]

    n_chords = int(np.ceil(total_dur / chord_dur))
    for ci in range(n_chords):
        s_pos = int(ci * chord_dur * SR)
        e_pos = min(n_samples, int((ci + 1) * chord_dur * SR))
        seg_len = e_pos - s_pos
        if seg_len <= 100:
            continue
        lt = np.linspace(0.0, seg_len / float(SR), seg_len, dtype=np.float32)
        env = np.minimum(1.0, lt / 0.40) * np.minimum(1.0, (lt[-1] - lt + 0.01) / 0.35)
        chord = chords[ci % len(chords)]
        pad_l = np.zeros(seg_len, dtype=np.float32)
        pad_r = np.zeros(seg_len, dtype=np.float32)
        for idx_f, freq in enumerate(chord):
            wob = 0.0026 * np.sin(2 * np.pi * (0.31 + idx_f * 0.08) * lt)
            f_l = freq * (1.0 - 0.003 + wob)
            f_r = freq * (1.0 + 0.0032 - wob)
            ph_l = 2 * np.pi * np.cumsum(f_l) / SR
            ph_r = 2 * np.pi * np.cumsum(f_r) / SR
            weight = 0.145 if idx_f < 3 else 0.085
            pad_l += (np.sin(ph_l) + 0.22 * np.sin(ph_l * 2.0) + 0.06 * np.sin(ph_l * 3.0)) * weight
            pad_r += (np.sin(ph_r) + 0.22 * np.sin(ph_r * 2.0) + 0.06 * np.sin(ph_r * 3.0)) * weight

        left[s_pos:e_pos] += pad_l * env
        right[s_pos:e_pos] += pad_r * env

        # Warm deep gliding 808 sub-bass enters cleanly on drop_time
        seg_abs_t = ci * chord_dur
        if seg_abs_t + chord_dur > drop_time - 0.05:
            root_f = roots[ci % len(roots)]
            sub_gate = np.clip((seg_abs_t + lt - drop_time) / 0.08, 0.0, 1.0)
            sub = (
                np.sin(2 * np.pi * root_f * lt) * 0.34
                + np.sin(2 * np.pi * root_f * 2.0 * lt) * 0.09
            ) * env * sub_gate
            left[s_pos:e_pos] += sub
            right[s_pos:e_pos] += sub

        # Dripping nostalgic piano/bell arpeggio notes
        notes = arp_notes[ci % len(arp_notes)]
        for bi, nf in enumerate(notes):
            npos = s_pos + int(bi * beat_sec * SR)
            ndur = min(beat_sec * 2.6, (n_samples - npos) / float(SR))
            if ndur <= 0.05:
                continue
            nt = np.linspace(0.0, ndur, int(ndur * SR), dtype=np.float32)
            bell = (
                np.sin(2 * np.pi * nf * nt) * 0.58
                + np.sin(2 * np.pi * (nf * 2.001) * nt) * 0.18 * np.exp(-nt * 4.2)
                + np.sin(2 * np.pi * (nf * 0.5) * nt) * 0.14 * np.exp(-nt * 2.5)
            ) * np.exp(-nt * 1.75) * np.minimum(1.0, nt / 0.022) * 0.22
            end_n = min(n_samples, npos + len(bell))
            pan_l = 0.68 if bi % 2 == 0 else 1.12
            pan_r = 1.12 if bi % 2 == 0 else 0.68
            left[npos:end_n] += bell[: end_n - npos] * pan_l
            right[npos:end_n] += bell[: end_n - npos] * pan_r

    # Deep velvet heartbeat kick + subtle rim pulse locked from drop_time
    k_dur = 0.28
    kt = np.linspace(0.0, k_dur, int(SR * k_dur), dtype=np.float32)
    k_phase = 2 * np.pi * (40.0 * kt + (78.0 / 16.0) * (1.0 - np.exp(-16.0 * kt)))
    soft_kick = np.tanh(np.sin(k_phase) * 1.35) * np.exp(-kt * 10.0) * 0.46

    n_post_beats = int(max(0.0, total_dur - drop_time) / beat_sec) + 1
    for b in range(n_post_beats):
        bt = drop_time + b * beat_sec
        if bt >= total_dur - 0.1:
            break
        if b % 4 in (0, 2):
            pos = int(bt * SR)
            end_k = min(n_samples, pos + len(soft_kick))
            gain = 1.05 if b % 4 == 0 else 0.68
            left[pos:end_k] += soft_kick[: end_k - pos] * gain
            right[pos:end_k] += soft_kick[: end_k - pos] * gain

    # Lush multi-tap stereo shimmer reverb tail
    wet_l = np.copy(left)
    wet_r = np.copy(right)
    taps = [(0.047, 0.36, True), (0.109, 0.30, False), (0.197, 0.24, True), (0.313, 0.18, False), (0.431, 0.12, True)]
    for d_sec, decay, cross in taps:
        d_samp = int(d_sec * SR)
        if d_samp < n_samples:
            if cross:
                wet_l[d_samp:] += right[:-d_samp] * decay
                wet_r[d_samp:] += left[:-d_samp] * decay
            else:
                wet_l[d_samp:] += left[:-d_samp] * decay
                wet_r[d_samp:] += right[:-d_samp] * decay

    # Subtle pre-drop breath (0.14s duck right before drop_time for goosebumps!)
    breath_gate = np.where(
        (t >= max(0.2, drop_time - 0.14)) & (t < drop_time),
        0.35,
        np.where(t < drop_time, 0.72, 1.0),
    ).astype(np.float32)

    vinyl = rng.normal(0.0, 0.0042, n_samples).astype(np.float32)
    left = wet_l * 0.72 * breath_gate + vinyl
    right = wet_r * 0.72 * breath_gate + vinyl

    fade_in = np.minimum(1.0, t / 0.25)
    fade_out = np.where(t > duration_sec - 1.1, np.maximum(0.0, (duration_sec - t) / 1.1), 1.0)
    env_m = (fade_in * fade_out).astype(np.float32)
    left = np.tanh(left * 1.15) * env_m * 0.90
    right = np.tanh(right * 1.15) * env_m * 0.90

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    stereo = np.stack([np.clip(left, -0.96, 0.96), np.clip(right, -0.96, 0.96)], axis=1)
    pcm = (stereo * 32767.0).astype("<i2")
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    return output_wav, bpm


def synthesize_hard_edit_beat(
    duration_sec: float,
    output_wav: Path,
    drop_time: float = 3.2,
    style: str = "phonk_drive",
) -> Tuple[Path, float]:
    """
    Synthesizes an authentic TikTok Hard Edit / Dark Street beat (Phonk 132 BPM or
    Dark Cloud Trap 122 BPM) LOCKED TO THE EXACT `drop_time`:
    - Intro (0 .. drop_time - 0.16s): eerie dark minor synth + muffled melody + rising snare roll
    - Breath (drop_time - 0.16s .. drop_time): dramatic tension drop-out
    - DROP (drop_time .. end): distorted gliding 808 + slamming kick + crisp clap + 16th hi-hat rolls
      + Phonk cowbell / dark rap lead locked to exact beats!
    """
    is_phonk = style == "phonk_drive"
    bpm = 132.0 if is_phonk else 122.0
    beat_sec = 60.0 / bpm
    total_dur = max(6.0, duration_sec + 1.2)
    n_samples = int(total_dur * SR)
    t = np.linspace(0.0, total_dur, n_samples, dtype=np.float32)

    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)
    rng = np.random.default_rng(1337 if is_phonk else 2026)

    # 1. Dark atmospheric pad bed (Phrygian / Minor tension)
    pad_roots = [65.41, 69.30, 58.27, 61.74] if is_phonk else [61.74, 55.00, 49.00, 55.00]
    bar_dur = beat_sec * 4.0
    n_bars = int(np.ceil(total_dur / bar_dur))
    for bi in range(n_bars):
        s_pos = int(bi * bar_dur * SR)
        e_pos = min(n_samples, int((bi + 1) * bar_dur * SR))
        seg_len = e_pos - s_pos
        if seg_len <= 100:
            continue
        lt = np.linspace(0.0, seg_len / float(SR), seg_len, dtype=np.float32)
        rf = pad_roots[bi % len(pad_roots)]
        chord = [rf * 2.0, rf * 2.4, rf * 3.0, rf * 4.0]
        env = np.minimum(1.0, lt / 0.12) * np.minimum(1.0, (lt[-1] - lt + 0.01) / 0.18)
        p_l = np.zeros(seg_len, dtype=np.float32)
        p_r = np.zeros(seg_len, dtype=np.float32)
        for fi, freq in enumerate(chord):
            p_l += np.sin(2 * np.pi * (freq * 0.997) * lt) * (0.09 if fi < 2 else 0.05)
            p_r += np.sin(2 * np.pi * (freq * 1.003) * lt) * (0.09 if fi < 2 else 0.05)
        left[s_pos:e_pos] += p_l * env
        right[s_pos:e_pos] += p_r * env

    # 2. Pre-drop accelerating snare build-up roll (last 1.4s before breath)
    roll_start = max(0.4, drop_time - 1.45)
    roll_end = max(roll_start + 0.2, drop_time - 0.16)
    rt = roll_start
    step_idx = 0
    while rt < roll_end:
        prog = (rt - roll_start) / max(0.1, roll_end - roll_start)
        sdur = 0.085
        st = np.linspace(0.0, sdur, int(SR * sdur), dtype=np.float32)
        sn = (
            rng.normal(0.0, 1.0, len(st)).astype(np.float32) * np.exp(-st * 38.0) * 0.45
            + np.sin(2 * np.pi * (190.0 + 90.0 * prog) * st) * np.exp(-st * 45.0) * 0.35
        ) * (0.25 + 0.55 * (prog ** 1.5))
        pos = int(rt * SR)
        end_p = min(n_samples, pos + len(sn))
        left[pos:end_p] += sn[: end_p - pos]
        right[pos:end_p] += sn[: end_p - pos]
        rt += beat_sec * (0.5 if prog < 0.55 else (0.25 if prog < 0.85 else 0.125))
        step_idx += 1

    # 3. Percussion & Bass Templates (Post-Drop locked EXACTLY to drop_time!)
    # Punchy hard kick (160Hz -> 44Hz)
    kd = 0.22
    kt = np.linspace(0.0, kd, int(SR * kd), dtype=np.float32)
    k_ph = 2 * np.pi * (44.0 * kt + (125.0 / 26.0) * (1.0 - np.exp(-26.0 * kt)))
    kick = np.tanh(np.sin(k_ph) * 2.1) * np.exp(-kt * 13.0) * 0.72

    # Crisp trap clap/snare
    cd = 0.18
    ct = np.linspace(0.0, cd, int(SR * cd), dtype=np.float32)
    c_noise = rng.normal(0.0, 1.0, len(ct)).astype(np.float32)
    clap = (
        c_noise * np.exp(-ct * 26.0) * 0.52
        + np.sin(2 * np.pi * 215.0 * ct) * np.exp(-ct * 35.0) * 0.34
    )

    # Sharp hi-hat tick
    hd = 0.055
    ht = np.linspace(0.0, hd, int(SR * hd), dtype=np.float32)
    hat_raw = rng.normal(0.0, 1.0, len(ht)).astype(np.float32)
    # High-pass via 1st difference
    hat = np.diff(hat_raw, prepend=0.0) * np.exp(-ht * 68.0) * 0.24

    # Phonk 808 Cowbell / Dark Trap Bell Lead motif
    melody_notes = (
        [523.25, 0.0, 622.25, 523.25, 493.88, 0.0, 415.30, 493.88]
        if is_phonk
        else [493.88, 0.0, 587.33, 0.0, 440.00, 493.88, 392.00, 0.0]
    )

    n_post_beats = int(max(0.0, total_dur - drop_time) / beat_sec) + 2
    for b in range(n_post_beats):
        bt = drop_time + b * beat_sec
        if bt >= total_dur - 0.05:
            break
        bar_b = b % 4
        bar_idx = b // 4
        pos = int(bt * SR)

        # Heavy Kick + Distorted 808 on beats 0 and 2.5 (and beat 2 on Phonk!)
        kick_hits = [0.0] if bar_b == 0 else ([0.0] if (is_phonk and bar_b == 2) else ([0.5] if bar_b == 2 else []))
        for kh in kick_hits:
            kp = int((bt + kh * beat_sec) * SR)
            ek = min(n_samples, kp + len(kick))
            if kp < n_samples:
                left[kp:ek] += kick[: ek - kp]
                right[kp:ek] += kick[: ek - kp]

            # Saturated 808 Sub-Bass tail locked to kick!
            b8_dur = min(beat_sec * 1.45, (n_samples - kp) / float(SR))
            if b8_dur > 0.1:
                b8t = np.linspace(0.0, b8_dur, int(b8_dur * SR), dtype=np.float32)
                f808 = pad_roots[bar_idx % len(pad_roots)] * (1.0 if kh == 0.0 else 1.122)
                sub808 = np.tanh(
                    (np.sin(2 * np.pi * f808 * b8t) * 1.65 + np.sin(2 * np.pi * f808 * 2.0 * b8t) * 0.45)
                    * (1.65 if is_phonk else 1.25)
                ) * np.exp(-b8t * 2.2) * np.minimum(1.0, b8t / 0.015) * 0.52
                e8 = min(n_samples, kp + len(sub808))
                left[kp:e8] += sub808[: e8 - kp]
                right[kp:e8] += sub808[: e8 - kp]

        # Clap/Snare on beat 2 (half-time trap) or beats 1 & 3 (Phonk driving)
        if (is_phonk and bar_b in (1, 3)) or (not is_phonk and bar_b == 2):
            ec = min(n_samples, pos + len(clap))
            left[pos:ec] += clap[: ec - pos] * 0.85
            right[pos:ec] += clap[: ec - pos] * 0.90

        # Hi-hats (8th notes + occasional 16th triplet roll!)
        sub_divs = 4 if (bar_b == 3 and bar_idx % 2 == 1) else 2
        for sd in range(sub_divs):
            hp = int((bt + (sd / float(sub_divs)) * beat_sec) * SR)
            eh = min(n_samples, hp + len(hat))
            if hp < n_samples:
                pan = 0.75 if sd % 2 == 0 else 1.15
                left[hp:eh] += hat[: eh - hp] * pan
                right[hp:eh] += hat[: eh - hp] * (1.9 - pan)

        # Signature Phonk Cowbell / Dark Cloud Lead (8th notes)
        for half in (0, 1):
            m_idx = (bar_b * 2 + half) % len(melody_notes)
            mf = melody_notes[m_idx]
            if mf <= 0.0:
                continue
            mp = int((bt + half * 0.5 * beat_sec) * SR)
            md = min(beat_sec * 0.65, (n_samples - mp) / float(SR))
            if md <= 0.04:
                continue
            mt = np.linspace(0.0, md, int(md * SR), dtype=np.float32)
            if is_phonk:
                # Iconic 808 Memphis cowbell dual-square/sine metallic tone
                sig = (
                    np.tanh((np.sin(2 * np.pi * mf * mt) + 0.8 * np.sin(2 * np.pi * (mf * 1.48) * mt)) * 1.7)
                    * np.exp(-mt * 9.5)
                    * 0.24
                )
            else:
                # Haunting Cloud-Trap bell
                sig = (
                    (np.sin(2 * np.pi * mf * mt) * 0.65 + np.sin(2 * np.pi * (mf * 2.0) * mt) * 0.22 * np.exp(-mt * 6.0))
                    * np.exp(-mt * 4.0)
                    * 0.22
                )
            em = min(n_samples, mp + len(sig))
            left[mp:em] += sig[: em - mp] * (0.85 if half == 0 else 1.10)
            right[mp:em] += sig[: em - mp] * (1.10 if half == 0 else 0.85)

    # Stereo slap reverb & breath gate right before drop_time
    d_s = int(0.085 * SR)
    if d_s < n_samples:
        left[d_s:] += right[:-d_s] * 0.22
        right[d_s:] += left[:-d_s] * 0.22

    # Crisp 0.16s dead-air tension breath right before the drop!
    breath = np.where(
        (t >= max(0.2, drop_time - 0.16)) & (t < drop_time),
        0.08,
        np.where(t < drop_time, 0.58, 1.0),
    ).astype(np.float32)

    fade_in = np.minimum(1.0, t / 0.18)
    fade_out = np.where(t > duration_sec - 0.9, np.maximum(0.0, (duration_sec - t) / 0.9), 1.0)
    env_m = (fade_in * fade_out * breath).astype(np.float32)

    left = np.tanh(left * 1.25) * env_m * 0.92
    right = np.tanh(right * 1.25) * env_m * 0.92

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    stereo = np.stack([np.clip(left, -0.96, 0.96), np.clip(right, -0.96, 0.96)], axis=1)
    pcm = (stereo * 32767.0).astype("<i2")
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    return output_wav, bpm


def _prepare_core_music_track(
    music_style: CoreMusicStyle,
    vibe: CoreVibe,
    duration_sec: float,
    drop_time: float,
    work_dir: Path,
    music_youtube_url: str = "",
) -> Tuple[Optional[Path], float, float, List[float], bool]:
    """
    Prepares the Edit/Core audio soundtrack.
    Returns (music_path, bpm, drop_peak_sec, onset_times, is_synthesized_locked).
    - If `is_synthesized_locked` is True, the beat can be re-synthesized locked to the exact planned drop_time!
    - If False (custom MP3 or YouTube sound), we compute `bgm_offset = max(0, drop_peak_sec - drop_time)`
      so the song's REAL musical drop lands ON the exact frame of Shot 1!
    """
    if music_style == "none":
        default_bpm = 132.0 if vibe == "hard_edit" else (78.0 if vibe == "nostalgie_core" else 118.0)
        return None, default_bpm, 0.0, [], False

    if music_style == "youtube_sound" and music_youtube_url.strip():
        try:
            yt_wav = work_dir / "yt_soundtrack.wav"
            download_youtube_audio(music_youtube_url.strip(), yt_wav, max_seconds=150)
            bpm, drop_peak, onsets = analyze_music_beats(yt_wav, work_dir, vibe=vibe)
            return yt_wav, bpm, drop_peak, onsets, False
        except Exception:
            # Graceful fallback if YouTube audio fails
            music_style = "slowed_reverb" if vibe == "nostalgie_core" else "phonk_drive"

    if music_style == "custom_core":
        custom = get_custom_core_audio_path()
        if custom is not None:
            bpm, drop_peak, onsets = analyze_music_beats(custom, work_dir, vibe=vibe)
            return custom, bpm, drop_peak, onsets, False
        music_style = "slowed_reverb" if vibe == "nostalgie_core" else "phonk_drive"

    out_wav = work_dir / "core_bgm.wav"
    if music_style == "slowed_reverb":
        wav, bpm = synthesize_slowed_reverb_core_music(
            duration_sec=duration_sec,
            output_wav=out_wav,
            drop_time=drop_time,
        )
        return wav, bpm, drop_time, [], True

    if music_style in ("phonk_drive", "luxury_trap"):
        # Check if user uploaded a custom MP3 override for this preset in assets/music/
        for ext in ("mp3", "wav", "m4a"):
            override = ASSETS_MUSIC_DIR / f"{music_style}.{ext}"
            if override.exists() and override.stat().st_size > 4000:
                bpm, drop_peak, onsets = analyze_music_beats(override, work_dir, vibe=vibe)
                return override, bpm, drop_peak, onsets, False
        wav, bpm = synthesize_hard_edit_beat(
            duration_sec=duration_sec,
            output_wav=out_wav,
            drop_time=drop_time,
            style=music_style,
        )
        return wav, bpm, drop_time, [], True

    preset: MusicPreset = music_style  # suspense_story | lofi_podcast
    bpm_map = {"suspense_story": 92.0, "lofi_podcast": 84.0}
    bgm = prepare_background_music(
        preset=preset,
        duration_sec=duration_sec,
        add_sfx_hook=False,
        output_wav=out_wav,
    )
    if bgm and bgm.exists():
        if bgm.suffix.lower() in (".mp3", ".m4a"):
            bpm, drop_peak, onsets = analyze_music_beats(bgm, work_dir, vibe=vibe)
            return bgm, bpm, drop_peak, onsets, False
        return bgm, bpm_map.get(preset, 90.0), 0.0, [], False
    return None, bpm_map.get(preset, 90.0), 0.0, [], False


def _extract_json_obj(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError("Réponse JSON introuvable")
    return json.loads(match.group(0))


def _default_core_title(source_titles: List[str], vibe: CoreVibe) -> str:
    raw = source_titles[0] if source_titles else "Edit Core"
    clean = re.sub(r"[\(\[][^\)\]]*[\)\]]", "", raw).strip()
    clean = re.sub(r"\s*[-|•].*$", "", clean).strip() or raw[:32]
    clean = clean[:34].strip()
    if vibe == "nostalgie_core":
        return f"{clean.lower()} core"
    if vibe == "funny_core":
        return f"{clean.lower()} moments cultes"
    if vibe == "dark_street":
        return f"{clean.upper()}"
    return f"{clean.upper()}"


def _safe_content_bounds(video_dur: float, shot_len: float) -> Tuple[float, float]:
    """
    Returns [u0, u1] avoiding intros/logos AND end credits!
    Series episodes & music videos (<= 20 min, e.g. La Réelle Vie de Maes ~12 min)
    often have end credits in the final 15-18%, so we strictly cap at 83%!
    """
    if video_dur <= 18.0:
        return 0.0, max(1.0, video_dur - shot_len - 0.4)
    if video_dur <= 1200.0:
        u0 = max(7.0, video_dur * 0.06)
        u1 = min(video_dur - shot_len - 2.0, video_dur * 0.83 - shot_len)
    else:
        u0 = max(12.0, video_dur * 0.04)
        u1 = min(video_dur - shot_len - 5.0, video_dur * 0.91 - shot_len)
    if u1 <= u0 + 2.0:
        u0 = max(0.0, video_dur * 0.05)
        u1 = max(u0 + 1.5, video_dur * 0.85 - shot_len)
    return round(u0, 2), round(u1, 2)


def _is_end_credits_frame(gray: np.ndarray) -> bool:
    """
    Detects rolling white/grey credits on a black background (e.g., casting/maquillage/SFX).
    """
    dark_ratio = float(np.mean(gray < 28))
    if dark_ratio < 0.62:
        return False
    # Check for crisp bright text pixels concentrated in the middle band
    h, w = gray.shape
    center = gray[:, int(w * 0.14) : int(w * 0.86)]
    bright_ratio = float(np.mean(center > 175))
    mid_ratio = float(np.mean((gray >= 35) & (gray <= 155)))
    # Credits have mostly pure black + sharp bright text, very few natural midtones!
    if bright_ratio > 0.004 and mid_ratio < 0.16:
        return True
    # Pure black title card / black fade
    if dark_ratio > 0.86:
        return True
    return False


def _score_shot_cinematic_quality(
    video_path: Path,
    timestamp_sec: float,
    shot_dur: float = 1.6,
    cap: Any = None,
) -> Tuple[float, Dict[str, Any]]:
    """
    Multi-frame cinematic quality & action scorer (~15ms with cached VideoCapture & YuNet!):
    - Hard-rejects end credits, black frames, pitch-dark silhouettes, and empty sky/roofs.
    - Strongly rewards well-lit expressive human faces, lively visual motion, and crisp framing.
    """
    meta: Dict[str, Any] = {"has_face": False, "face_ratio": 0.0, "motion": 0.0, "hist": None}
    own_cap = False
    try:
        import cv2  # type: ignore

        if cap is None:
            cap = cv2.VideoCapture(str(video_path))
            own_cap = True
        if not cap.isOpened():
            return 0.0, meta

        sample_ts = [
            max(0.0, timestamp_sec + 0.15),
            max(0.0, timestamp_sec + max(0.45, shot_dur * 0.50)),
            max(0.0, timestamp_sec + max(0.85, shot_dur * 0.85)),
        ]
        frames_bgr: List[np.ndarray] = []
        frames_gray: List[np.ndarray] = []

        for ts in sample_ts:
            cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
            ok, frm = cap.read()
            if not ok or frm is None:
                continue
            small = cv2.resize(frm, (320, 180))
            frames_bgr.append(small)
            frames_gray.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))

        if not frames_gray:
            return -50.0, meta

        # Hard reject if ANY sampled frame is end credits or pitch-black fade!
        for g in frames_gray:
            if _is_end_credits_frame(g):
                return -100.0, meta
            mean_l = float(np.mean(g))
            p95_l = float(np.percentile(g, 95))
            if mean_l < 20.0 or p95_l < 52.0:
                return -75.0, meta

        mid_bgr = frames_bgr[len(frames_bgr) // 2]
        mid_gray = frames_gray[len(frames_gray) // 2]
        mean_lum = float(np.mean(mid_gray))
        std_contrast = float(np.std(mid_gray))
        if std_contrast < 15.5:
            return -45.0, meta

        # Sharpness (Laplacian focus) & Upper-frame texture (rejects empty blue sky + building corner!)
        lap = cv2.Laplacian(mid_gray, cv2.CV_64F)
        sharpness = float(lap.var())
        top_edges = float(cv2.Laplacian(mid_gray[:108, :], cv2.CV_64F).var())

        # Color richness (HSV saturation)
        hsv = cv2.cvtColor(mid_bgr, cv2.COLOR_BGR2HSV)
        mean_sat = float(np.mean(hsv[:, :, 1]))

        # Compact normalized color histogram for visual anti-repetition
        hist = cv2.calcHist([hsv], [0, 1], None, [12, 8], [0, 180, 0, 256]).flatten()
        norm = float(np.linalg.norm(hist)) + 1e-6
        meta["hist"] = hist / norm

        # Real visual motion across the shot (expressions, talking, walking, camera movement)
        motion = 0.0
        if len(frames_gray) >= 2:
            diffs = [
                float(np.mean(cv2.absdiff(frames_gray[i], frames_gray[i + 1])))
                for i in range(len(frames_gray) - 1)
            ]
            motion = float(np.mean(diffs))
        meta["motion"] = motion

        score = (
            min(32.0, std_contrast * 0.55)
            + (14.0 if 36.0 <= mean_lum <= 205.0 else -8.0)
            + min(18.0, sharpness * 0.06)
            + min(12.0, mean_sat * 0.14)
        )

        # Motion bonus: sweet spot is lively human/action motion (3..26), penalize dead static frames
        if 3.2 <= motion <= 28.0:
            score += min(28.0, motion * 1.4)
        elif motion < 1.8:
            score -= 16.0  # Frozen/empty scenery or lifeless static shot
        elif motion > 48.0:
            score -= 10.0  # Violent unusable whip/scene cut chaos

        # Detect clear, WELL-LIT human faces across sampled frames using cached YuNet!
        det = _get_yunet_detector()
        best_face_score = 0.0
        best_face_ratio = 0.0
        faces_hits = 0
        if det is not None:
            for fb, fg in zip(frames_bgr, frames_gray):
                try:
                    _, faces = det.detect(fb)
                except Exception:
                    faces = None
                if faces is not None and len(faces) > 0:
                    for f in faces:
                        fx, fy, fw, fh = int(f[0]), int(f[1]), int(f[2]), int(f[3])
                        conf = float(f[14]) if len(f) > 14 else 0.7
                        if fw < 18 or fh < 18 or conf < 0.60:
                            continue
                        x0, y0 = max(0, fx), max(0, fy)
                        x1, y1 = min(320, fx + fw), min(180, fy + fh)
                        if x1 <= x0 + 6 or y1 <= y0 + 6:
                            continue
                        face_lum = float(np.mean(fg[y0:y1, x0:x1]))
                        if face_lum < 36.0:
                            continue  # Skip pitch-dark silhouettes / shadows
                        ratio = (fw * fh) / (320.0 * 180.0)
                        f_bonus = 62.0 + min(34.0, ratio * 380.0) + (conf - 0.6) * 28.0
                        if f_bonus > best_face_score:
                            best_face_score = f_bonus
                            best_face_ratio = ratio
                    if best_face_score > 0.0:
                        faces_hits += 1

        if best_face_score > 0.0:
            meta["has_face"] = True
            meta["face_ratio"] = best_face_ratio
            score += best_face_score + (10.0 if faces_hits >= 2 else 0.0)
        else:
            # No human face detected: strictly penalize empty sky / blank building corners!
            if top_edges < 48.0:
                score -= 38.0
            if mean_lum < 34.0:
                score -= 30.0  # Dark blurry jacket / back of head

        return round(score, 2), meta
    except Exception:
        return 0.0, meta
    finally:
        if own_cap and cap is not None:
            try:
                cap.release()
            except Exception:
                pass


def _scan_audio_energy_peaks(
    video_path: Path,
    video_dur: float,
    count: int,
    shot_len: float,
    work_dir: Path,
) -> List[float]:
    """
    Fast local audio-energy peak finder on already-cached videos across safe content bounds.
    """
    usable_start, usable_end = _safe_content_bounds(video_dur, shot_len)
    if usable_end <= usable_start + 2.0 or count <= 0:
        return [usable_start]

    zone_span = (usable_end - usable_start) / float(count)
    fallback_starts = [
        round(usable_start + (i + 0.35) * zone_span, 2) for i in range(count)
    ]

    if not video_path.exists() or video_dur > 5400.0:
        return fallback_starts

    ffmpeg_bin = resolve_ffmpeg_bin()
    env_wav = work_dir / f"energy_{video_path.stem[:8]}.wav"
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "2000",
                "-f",
                "wav",
                str(env_wav),
            ],
            capture_output=True,
            check=False,
            timeout=25,
        )
        if res.returncode != 0 or not env_wav.exists():
            return fallback_starts

        with wave.open(str(env_wav), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        sec_len = len(samples) // sr
        if sec_len < 15:
            return fallback_starts

        rms_1s = np.sqrt(np.mean(samples[: sec_len * sr].reshape(sec_len, sr) ** 2, axis=1) + 1e-8)
        picks: List[float] = []
        for i in range(count):
            z0 = int(max(0, usable_start + i * zone_span))
            z1 = int(min(sec_len - max(3, int(shot_len) + 1), usable_start + (i + 1) * zone_span))
            if z1 <= z0 + 2:
                picks.append(fallback_starts[i])
                continue
            local = rms_1s[z0:z1]
            best_rel = int(np.argmax(local))
            picks.append(round(max(float(z0), float(z0 + best_rel - 0.5)), 2))
        return picks
    except Exception:
        return fallback_starts
    finally:
        env_wav.unlink(missing_ok=True)


def _pick_visual_hero_starts(
    video_path: Optional[Path],
    video_dur: float,
    count: int,
    shot_len: float,
    work_dir: Path,
    exclude_starts: Optional[List[float]] = None,
) -> List[Tuple[float, float, Dict[str, Any]]]:
    """
    Picks `count` distinct, visually verified hero shots spread across safe content bounds
    (ZERO end credits, ZERO black frames, ZERO empty sky!), returning [(start_sec, score, meta)].
    """
    if count <= 0:
        return []
    excl = list(exclude_starts or [])
    u0, u1 = _safe_content_bounds(video_dur, shot_len)
    if u1 <= u0 + 1.0:
        return [(round(max(0.0, u0), 2), 10.0, {})] * count

    if video_path is not None and video_path.exists():
        base_picks = _scan_audio_energy_peaks(video_path, video_dur, count, shot_len, work_dir)
    else:
        zone = (u1 - u0) / float(count)
        base_picks = [round(u0 + (i + 0.45) * zone, 2) for i in range(count)]

    zone = (u1 - u0) / float(count)
    refined: List[Tuple[float, float, Dict[str, Any]]] = []
    chosen_hists: List[np.ndarray] = []

    cap = None
    if video_path is not None and video_path.exists():
        try:
            import cv2  # type: ignore

            cap = cv2.VideoCapture(str(video_path))
        except Exception:
            cap = None

    try:
        for i in range(count):
            z_lo = u0 + i * zone
            z_hi = min(u1, u0 + (i + 1) * zone)
            span = max(1.0, z_hi - z_lo)
            # Sample 6 well-spaced candidates per chapter (audio peak + 5 visual probes)
            raw_cands = [
                base_picks[i] if i < len(base_picks) else (z_lo + span * 0.5),
                z_lo + span * 0.14,
                z_lo + span * 0.32,
                z_lo + span * 0.52,
                z_lo + span * 0.72,
                z_lo + span * 0.88,
            ]
            clamped = [
                max(u0, min(u1, c))
                for c in raw_cands
                if all(abs(c - ex) >= 3.2 for ex in excl + [r[0] for r in refined])
            ]
            if not clamped:
                clamped = [max(u0, min(u1, z_lo + span * 0.5))]

            if cap is not None and video_path is not None:
                best_ts = clamped[0]
                best_sc = -999.0
                best_meta: Dict[str, Any] = {}
                for ts in clamped:
                    sc, meta = _score_shot_cinematic_quality(video_path, ts, shot_dur=shot_len, cap=cap)
                    # Mild penalty if visually near-identical to an already picked shot
                    h = meta.get("hist")
                    if h is not None and chosen_hists:
                        max_sim = max(float(np.dot(h, prev)) for prev in chosen_hists)
                        if max_sim > 0.93:
                            sc -= 22.0
                    if sc > best_sc:
                        best_sc = sc
                        best_ts = ts
                        best_meta = meta
                if best_meta.get("hist") is not None:
                    chosen_hists.append(best_meta["hist"])
                refined.append((round(best_ts, 2), best_sc, best_meta))
            else:
                refined.append((round(clamped[0], 2), 20.0, {}))
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass

    return refined


def _verify_or_rescue_moment(
    moment: Dict[str, Any],
    video_path: Optional[Path],
    video_dur: float,
    shot_len: float,
    existing_starts: List[float],
) -> Dict[str, Any]:
    """
    Visually verifies a Gemini-chosen timestamp against real video frames!
    If it lands on end credits, a dark fade, or empty sky (score < 16), scans nearby
    safe offsets (±12s) and swaps to the best visually verified hero shot.
    """
    u0, u1 = _safe_content_bounds(video_dur, shot_len)
    st = max(u0, min(u1, float(moment["start_time"])))
    dur = max(1.4, min(4.2, float(moment["end_time"]) - float(moment["start_time"])))

    if video_path is None or not video_path.exists():
        return {**moment, "start_time": round(st, 2), "end_time": round(min(video_dur - 0.3, st + dur), 2), "visual_score": 25.0}

    cap = None
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(str(video_path))
        sc, meta = _score_shot_cinematic_quality(video_path, st, shot_dur=min(2.0, dur), cap=cap)
        if sc >= 20.0:
            return {
                **moment,
                "start_time": round(st, 2),
                "end_time": round(min(video_dur - 0.3, st + dur), 2),
                "visual_score": sc,
                "has_face": bool(meta.get("has_face")),
            }

        # Rescue bad shot! Probe surrounding offsets inside safe content bounds
        probes = [st + d for d in (-4.0, 4.0, -8.0, 8.0, -14.0, 14.0, -22.0, 22.0)]
        valid_probes = [
            max(u0, min(u1, p))
            for p in probes
            if all(abs(p - ex) >= 3.0 for ex in existing_starts)
        ]
        best_st, best_sc, best_meta = st, sc, meta
        for p in valid_probes:
            psc, pmeta = _score_shot_cinematic_quality(video_path, p, shot_dur=min(2.0, dur), cap=cap)
            if psc > best_sc:
                best_sc = psc
                best_st = p
                best_meta = pmeta

        return {
            **moment,
            "start_time": round(best_st, 2),
            "end_time": round(min(video_dur - 0.3, best_st + dur), 2),
            "visual_score": best_sc,
            "has_face": bool(best_meta.get("has_face")),
        }
    except Exception:
        return {**moment, "start_time": round(st, 2), "end_time": round(min(video_dur - 0.3, st + dur), 2), "visual_score": 20.0}
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass


def select_core_moments(
    sources: List[Dict[str, Any]],
    vibe: CoreVibe,
    clip_count: int,
    target_duration: int,
    custom_title: str,
    work_dir: Path,
) -> Dict[str, Any]:
    """
    Selects `clip_count` iconic, VISUALLY VERIFIED micro-moments strictly balanced
    across ALL 1..4 YouTube episodes/videos (interleaved S0 -> S1 -> S2 -> S0...),
    with ZERO end credits, ZERO black frames, and hero shots placed on Intro & Beat Drop!
    """
    vibe_briefs = {
        "nostalgie_core": (
            "Style TIKTOK CORE / NOSTALGIE (ex: 'Maes Core', 'La Réelle Vie Core', 'Hopecore'). "
            "Choisis des moments VRAIS, authentiques, touchants, cinématographiques ou iconiques (rires sincères, phrases vraies sur la vie/la rue/les proches, regards intenses). "
            "Le moment #0 (intro_quote) doit être LA phrase ou scène culte la plus forte (3 à 4s) pour accrocher dès 0:00."
        ),
        "hard_edit": (
            "Style HARD EDIT TIKTOK / BEAT-DROP / VELOCITY (ex: 'MAES EDIT', 'RAP CINÉMA EDIT'). "
            "Le moment #0 (intro_quote, 2.8 à 3.5s) doit être une punchline froide, intense ou culte avant le BEAT DROP. "
            "Les moments suivants doivent être des plans visuels ULTRA CHARISMATIQUES : gros plans de visage intenses, regards, gestes, scènes de rue/nuit stylées, zéro plan mort."
        ),
        "funny_core": (
            "Style FUNNY CORE / MOMENTS CULTES (ex: 'Maes Funny Core', 'Best-Of Drôle'). "
            "Choisis les passages les PLUS DRÔLES, spontanés, taquins, fous rires, vannes et réactions cultes !"
        ),
        "dark_street": (
            "Style STREET / DARK RAP CINÉMA (ex: 'Sevran / Réelle Vie / PNL Mood'). "
            "Choisis les moments les plus intenses, sombres, bruts, cinématographiques, regards forts et récits de vécu."
        ),
    }

    n_src = max(1, len(sources))
    quotas = [clip_count // n_src + (1 if i < clip_count % n_src else 0) for i in range(n_src)]

    gemini_key = os.getenv("GEMINI_API_KEY")
    source_titles = [str(s["meta"].get("title") or f"Vidéo {i+1}") for i, s in enumerate(sources)]

    source_blocks: List[str] = []
    source_has_transcript: List[bool] = []
    has_any_transcript = False
    max_per_src = max(4500, 22000 // n_src)
    for s_idx, src in enumerate(sources):
        segs: List[TranscriptSegment] = src["segments"]
        dur = float(src["meta"].get("duration") or 600.0)
        u0, u1 = _safe_content_bounds(dur, 2.5)
        lines: List[str] = []
        chars = 0
        non_empty = [sg for sg in segs if sg.text.strip() and u0 <= sg.start <= u1]
        source_has_transcript.append(bool(non_empty))
        if non_empty:
            has_any_transcript = True
            step = max(1, len(non_empty) // max(80, 240 // n_src))
            sampled = non_empty[::step]
            for sg in sampled:
                ln = f"[S{s_idx} {sg.start:.1f}s-{sg.end:.1f}s] {sg.text}"
                if chars + len(ln) > max_per_src:
                    break
                lines.append(ln)
                chars += len(ln) + 1
        if lines:
            source_blocks.append(
                f"=== SOURCE S{s_idx} (QUOTA EXACT : {quotas[s_idx]} plans, zone sûre {u0:.0f}s..{u1:.0f}s) : \"{source_titles[s_idx]}\" ===\n"
                + "\n".join(lines)
            )
        else:
            source_blocks.append(
                f"=== SOURCE S{s_idx} (QUOTA EXACT : {quotas[s_idx]} plans, zone sûre {u0:.0f}s..{u1:.0f}s) : \"{source_titles[s_idx]}\" ===\n"
                f"[Pas de sous-titres YouTube : les plans visuels seront détectés automatiquement par vision IA — concentre-toi sur un titre Core, une légende et des hashtags parfaits !]"
            )

    ai_result: Optional[Dict[str, Any]] = None
    if gemini_key:
        avg_shot = max(1.2, min(3.4, target_duration / float(max(5, clip_count))))
        quota_summary = ", ".join(f"source_idx={i}: {q} plans" for i, q in enumerate(quotas))
        prompt = f"""Tu es un monteur TikTok d'élite spécialisé dans les montages "Edit / Core" viraux en France (Maes Core, La Réelle Vie, PNL, Hard Edit Cinéma).

OBJECTIF : Créer UN SEUL montage compilation ultra-addictif de {clip_count} micro-scènes (~{target_duration}s) en mélangeant TOUTES LES {n_src} SOURCES ci-dessous !

DIRECTION ARTISTIQUE :
{vibe_briefs[vibe]}

RÈGLES OBLIGATOIRES :
1. RÉPARTITION STRICTE PAR SOURCE : {quota_summary}. Pioche dans CHAQUE source S0..S{n_src - 1}.
2. Respecte STRICTEMENT la zone sûre de chaque vidéo (JAMAIS les 6 premières secondes ni les 20 % finaux de générique !).
3. Chaque moment doit avoir `end_time - start_time` entre {max(1.4, avg_shot - 0.5):.1f}s et {min(4.2, avg_shot + 1.2):.1f}s.
4. Le moment #0 est l'INTRO QUOTE (la phrase / scène la plus culte qui accroche dès 0:00).
5. Propose un titre Core court et esthétique (2 à 4 mots max, sans émojis), une légende TikTok virale et 6 hashtags ciblés.

Retourne UNIQUEMENT un objet JSON valide :
{{
  "core_title": "titre court esthétique (2-4 mots)",
  "title": "Titre complet pour la galerie",
  "caption_text": "Légende TikTok virale courte avec question",
  "hashtags": ["#maes", "#maescore", "#edit", "#core", "#pourtoi", "#fyp"],
  "viral_score": 96,
  "reason": "Pourquoi cet edit/core va exploser les Pour Toi",
  "moments": [
    {{"source_idx": 0, "start_time": 34.5, "end_time": 38.0, "quote": "extrait court", "role": "intro_quote"}},
    {{"source_idx": 1, "start_time": 52.0, "end_time": 54.5, "quote": "extrait court", "role": "highlight"}}
  ]
}}

SOURCES DISPONIBLES ({n_src} vidéos) :
{chr(10).join(source_blocks)}
"""
        try:
            model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.55,
                    "responseMimeType": "application/json",
                },
            }
            with httpx.Client(timeout=45.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                ai_result = _extract_json_obj(text)
        except Exception:
            ai_result = None

    shot_est = max(1.4, min(3.2, target_duration / float(max(6, clip_count))))

    # HARD PER-SOURCE BUCKET ENFORCEMENT + VISUAL VERIFICATION OF EVERY MOMENT!
    # For sources WITHOUT transcripts where we have the real local video, skip blind Gemini
    # timestamp guesses and let our Multi-Frame Face + Motion + Audio-Peak Hero Scanner pick EVERY shot!
    buckets: List[List[Dict[str, Any]]] = [[] for _ in range(n_src)]
    if ai_result and isinstance(ai_result.get("moments"), list):
        for idx, item in enumerate(ai_result["moments"]):
            try:
                s_idx = max(0, min(n_src - 1, int(item.get("source_idx", 0))))
                if len(buckets[s_idx]) >= quotas[s_idx]:
                    continue
                src = sources[s_idx]
                if not source_has_transcript[s_idx] and src.get("cached_video") is not None:
                    continue  # Never trust blind Gemini timestamp guesses when we can inspect the real video!
                src_dur = float(src["meta"].get("duration") or 600.0)
                u0, u1 = _safe_content_bounds(src_dur, shot_est)
                st = max(u0, float(item.get("start_time", u0)))
                en = float(item.get("end_time", st + 2.6))
                if st > u1:
                    continue
                en = min(src_dur - 0.3, max(st + 1.4, en))
                if en - st > 4.6:
                    en = st + 3.8
                if en - st < 1.2:
                    continue
                existing_starts = [m["start_time"] for m in buckets[s_idx]]
                if any(abs(ex - st) < 3.5 for ex in existing_starts):
                    continue

                raw_m = {
                    "source_idx": s_idx,
                    "start_time": round(st, 2),
                    "end_time": round(en, 2),
                    "quote": str(item.get("quote") or "")[:90],
                    "role": "intro_quote" if (idx == 0 and s_idx == 0) else str(item.get("role") or "highlight"),
                }
                # Visually verify EVERY Gemini moment if video is cached locally!
                verified = _verify_or_rescue_moment(
                    moment=raw_m,
                    video_path=src.get("cached_video"),
                    video_dur=src_dur,
                    shot_len=shot_est,
                    existing_starts=existing_starts,
                )
                # Drop completely irredeemable dark/credit shots so visual hero scanner replaces them!
                if float(verified.get("visual_score", 20.0)) < 0.0:
                    continue
                if any(abs(ex - verified["start_time"]) < 3.0 for ex in existing_starts):
                    continue
                buckets[s_idx].append(verified)
            except Exception:
                continue

    # Fill ANY missing slots per source with our multi-frame Face + Motion + Anti-Credits Hero Scanner!
    for s_idx in range(n_src):
        missing = quotas[s_idx] - len(buckets[s_idx])
        if missing <= 0:
            continue
        src = sources[s_idx]
        src_dur = float(src["meta"].get("duration") or 600.0)
        cached_vid: Optional[Path] = src.get("cached_video")
        existing_starts = [m["start_time"] for m in buckets[s_idx]]
        picks = _pick_visual_hero_starts(
            video_path=cached_vid,
            video_dur=src_dur,
            count=missing,
            shot_len=shot_est,
            work_dir=work_dir,
            exclude_starts=existing_starts,
        )
        for st, v_score, v_meta in picks:
            st_c = max(0.0, min(max(0.0, src_dur - shot_est - 0.4), st))
            en_c = min(src_dur - 0.2, st_c + max(shot_est, 2.2))
            if en_c - st_c < 1.2:
                continue
            buckets[s_idx].append(
                {
                    "source_idx": s_idx,
                    "start_time": round(st_c, 2),
                    "end_time": round(en_c, 2),
                    "quote": "",
                    "role": "highlight",
                    "visual_score": v_score,
                    "has_face": bool(v_meta.get("has_face")),
                }
            )

    # Order each source bucket: highest visual/intro hero first so Intro & Beat Drop get the best faces!
    for s_idx in range(n_src):
        buckets[s_idx].sort(
            key=lambda x: (
                1 if x.get("role") == "intro_quote" else 0,
                1 if x.get("has_face") else 0,
                float(x.get("visual_score", 0.0)),
            ),
            reverse=True,
        )

    # ROUND-ROBIN INTERLEAVING (S0 -> S1 -> S2 -> S0 -> S1 -> S2...) so EVERY cut switches episode!
    valid_moments: List[Dict[str, Any]] = []
    max_rounds = max((len(b) for b in buckets), default=0)
    for r in range(max_rounds):
        for s_idx in range(n_src):
            if r < len(buckets[s_idx]):
                valid_moments.append(buckets[s_idx][r])

    valid_moments = valid_moments[:clip_count]
    if valid_moments:
        valid_moments[0]["role"] = "intro_quote"
    if not valid_moments:
        raise RuntimeError("Impossible de sélectionner des scènes valides pour cet Edit / Core.")

    source_counts = {s_idx: sum(1 for m in valid_moments if m["source_idx"] == s_idx) for s_idx in range(n_src)}

    core_title = (
        custom_title.strip()
        or str((ai_result or {}).get("core_title") or "").strip()
        or _default_core_title(source_titles, vibe)
    )
    gallery_title = (
        custom_title.strip()
        or str((ai_result or {}).get("title") or "").strip()
        or core_title
    )

    vibe_tags = {
        "nostalgie_core": ["#core", "#nostalgie", "#edit", "#pourtoi", "#fyp", "#tiktokfrance"],
        "hard_edit": ["#edit", "#tiktokedit", "#phonk", "#velocity", "#pourtoi", "#fyp"],
        "funny_core": ["#funnycore", "#drole", "#bestof", "#momentscultes", "#pourtoi", "#fyp"],
        "dark_street": ["#rapfrancais", "#edit", "#cinema", "#core", "#pourtoi", "#fyp"],
    }

    counts_str = " + ".join(f"Vidéo {i + 1}: {c}" for i, c in source_counts.items() if c > 0)
    base_reason = str(
        (ai_result or {}).get("reason")
        or f"Edit / Core Velocity {len(valid_moments)} plans beat-sync ({vibe})."
    )
    if n_src > 1:
        base_reason = f"Mix multi-vidéos ({counts_str} plans vérifiés & alternés) — {base_reason}"

    return {
        "core_title": core_title[:48],
        "title": gallery_title[:90],
        "caption_text": str(
            (ai_result or {}).get("caption_text")
            or f"{core_title} — quel moment te marque le plus ? 👇"
        ),
        "hashtags": list((ai_result or {}).get("hashtags") or vibe_tags[vibe])[:6],
        "viral_score": max(88, min(99, int((ai_result or {}).get("viral_score") or 96))),
        "reason": base_reason[:260],
        "moments": valid_moments,
        "source_counts": source_counts,
    }


def plan_beat_timeline(
    moments: List[Dict[str, Any]],
    vibe: CoreVibe,
    target_duration: int,
    bpm: float,
    onset_times: Optional[List[float]] = None,
    bgm_offset: float = 0.0,
) -> Tuple[List[float], float]:
    """
    Plans a high-retention, beat-locked viral TikTok Edit timeline:
    - Shot 0 = Intro Hook leading directly into the BEAT DROP (`intro_dur`)
    - Post-Drop shots follow vibe-tailored viral velocity patterns (snappy 0.65s-1.45s
      rapid beat cuts for Hard Edit, moody 1.1s-1.85s for Dark Street, dreamy 1.65s-2.55s
      for Nostalgie Core), optionally snapped to real detected musical transients!
    """
    n = len(moments)
    if n == 0:
        return [], 0.0

    beat_sec = 60.0 / max(68.0, min(160.0, bpm))
    # Intro Hook snapped to clean bar/half-bar multiple (~2.7s .. 3.9s)
    if vibe == "hard_edit":
        intro_beats = 6 if bpm < 126 else 8
        intro_dur = max(2.55, min(3.70, round(intro_beats * beat_sec, 3)))
    elif vibe == "dark_street":
        intro_beats = 6 if bpm < 120 else 8
        intro_dur = max(2.80, min(3.85, round(intro_beats * beat_sec, 3)))
    else:
        intro_beats = 4 if bpm < 96 else 6
        intro_dur = max(2.85, min(4.10, round(intro_beats * beat_sec, 3)))

    if n == 1:
        return [intro_dur], intro_dur

    rem_dur = max(6.0, float(target_duration) - intro_dur)
    avg_rem = rem_dur / float(n - 1)

    durs: List[float] = [intro_dur]

    if vibe == "hard_edit":
        # Authentic TikTok Velocity Hard Edit rhythm:
        # Beat Drop hits hard (2 beats), then rapid-fire alternating 1-beat & 2-beat adrenaline bursts!
        pattern = [2, 2, 1, 1, 2, 1, 2, 2, 1, 1, 2, 2]
        for i in range(1, n):
            b_mult = pattern[(i - 1) % len(pattern)]
            # Scale smoothly if user requested very long duration with few clips
            if avg_rem > beat_sec * 3.0:
                b_mult = max(2, b_mult * 2)
            raw_d = b_mult * beat_sec
            d = max(0.55, min(1.85, round(raw_d, 3)))
            durs.append(d)
    elif vibe == "dark_street":
        # Heavy cinema rap rhythm: strong 2-beat & 3-beat impacts with occasional 1-beat snap
        pattern = [2, 2, 2, 1, 2, 3, 2, 2, 1, 2]
        for i in range(1, n):
            b_mult = pattern[(i - 1) % len(pattern)]
            if avg_rem > beat_sec * 3.2:
                b_mult = min(4, b_mult + 1)
            d = max(0.80, min(2.20, round(b_mult * beat_sec, 3)))
            durs.append(d)
    elif vibe == "funny_core":
        for i in range(1, n):
            b_cnt = max(2, int(round(avg_rem / beat_sec)))
            d = max(1.45, min(2.90, round(b_cnt * beat_sec, 3)))
            durs.append(d)
    else:  # nostalgie_core: expressive dreamy breathing cuts (2-4 beats)
        pattern = [3, 2, 3, 2, 4, 2, 3, 3]
        for i in range(1, n):
            base_b = pattern[(i - 1) % len(pattern)] if bpm >= 92 else (2 if i % 2 == 1 else 3)
            blended_b = max(2, int(round((base_b * 0.55) + (avg_rem / beat_sec) * 0.45)))
            d = max(1.50, min(2.85, round(blended_b * beat_sec, 3)))
            durs.append(d)

    # Optional micro-snapping to real detected audio onsets (for custom MP3 / YouTube sounds!)
    if onset_times and len(onset_times) >= 4:
        rel_onsets = [round(o - bgm_offset, 3) for o in onset_times if o >= bgm_offset + intro_dur - 0.1]
        if rel_onsets:
            cum = durs[0]
            for i in range(1, len(durs) - 1):
                target_cut = cum + durs[i]
                nearest = min(rel_onsets, key=lambda o: abs(o - target_cut))
                if abs(nearest - target_cut) <= 0.14:
                    new_d = round(nearest - cum, 3)
                    if new_d >= 0.50:
                        durs[i] = new_d
                cum += durs[i]

    return durs, intro_dur


def _color_grade_filter(
    color_grade: CoreColorGrade,
    vibe: CoreVibe,
    shot_idx: int = 0,
) -> str:
    """
    Cinema-grade FFmpeg color LUTs trained on 7 trending Edit/Core benchmarks:
    - hdr_gloss (@tnss.zzz / @maes.47omerta / @sogvisual): Topaz-style ultra-sharp glossy 4K HDR
    - bw_impact (@maesdiscordofficiel / @sogvisual): alternating high-contrast B&W on beat-drop
      & odd post-drop shots with glossy HDR color on intro & even shots!
    - nostalgie_35mm, dark_cinema, vhs_retro, clean_vibrant
    """
    effective = color_grade
    if effective == "auto":
        effective = {
            "nostalgie_core": "nostalgie_35mm",
            "hard_edit": "bw_impact",
            "funny_core": "clean_vibrant",
            "dark_street": "hdr_gloss",
        }[vibe]

    if effective == "bw_impact":
        # Shot 1 (main BEAT DROP!) and odd post-drop impact cuts slam into ultra-crisp B&W!
        if shot_idx >= 1 and shot_idx % 2 == 1:
            return (
                "hue=s=0,"
                "eq=contrast=1.34:brightness=-0.04,"
                "unsharp=5:5:0.95:5:5:0.0,vignette=PI/4.2"
            )
        # Intro quote (shot 0) and even post-drop cuts pop in ultra-glossy HDR color!
        return (
            "curves=all='0/0 0.16/0.12 0.5/0.52 0.86/0.92 1/1',"
            "eq=contrast=1.18:saturation=1.30:brightness=-0.02,"
            "unsharp=5:5:1.10:5:5:0.35,vignette=PI/4.6"
        )
    if effective == "hdr_gloss":
        # Topaz 4K glossy luxury TikTok edit look (@tnss.zzz / @maes.47omerta / @sogvisual)
        return (
            "curves=all='0/0 0.16/0.12 0.5/0.52 0.86/0.92 1/1',"
            "eq=contrast=1.18:saturation=1.32:brightness=-0.02,"
            "unsharp=5:5:1.15:5:5:0.35,vignette=PI/4.6"
        )
    if effective == "nostalgie_35mm":
        # Authentic Kodak 2383 / Portra 35mm cinema S-curve: neutral-warm lifted charcoal shadows,
        # golden sunlit skin highlights (zero magenta/purple cast!), organic subtle grain
        return (
            "curves=r='0/0.025 0.25/0.265 0.5/0.535 0.85/0.89 1/0.98':"
            "g='0/0.022 0.25/0.255 0.5/0.515 0.85/0.875 1/0.965':"
            "b='0/0.018 0.25/0.225 0.5/0.465 0.85/0.81 1/0.90',"
            "eq=contrast=1.08:saturation=0.95,"
            "vignette=PI/4.6,noise=alls=5:allf=t+u"
        )
    if effective == "dark_cinema":
        # Gritty Paris/Sevran Netflix Rap Cinema LUT: crushed blacks, cool steel shadows, crisp skin highlights
        return (
            "curves=r='0/0 0.18/0.12 0.5/0.49 0.82/0.86 1/0.98':"
            "g='0/0 0.18/0.13 0.5/0.50 0.82/0.85 1/0.97':"
            "b='0/0.03 0.18/0.17 0.5/0.52 0.82/0.84 1/0.95',"
            "eq=contrast=1.14:saturation=0.80:brightness=-0.02,"
            "unsharp=5:5:0.75:5:5:0.0,vignette=PI/3.9"
        )
    if effective == "vhs_retro":
        # Authentic 90s VHS / Camcorder aesthetic: soft chroma bleed, lifted faded blacks, warm tint
        return (
            "rgbashift=rh=3:bh=-3,"
            "curves=r='0/0.06 0.5/0.53 1/0.95':g='0/0.04 0.5/0.49 1/0.92':b='0/0.08 0.5/0.50 1/0.90',"
            "eq=contrast=1.05:saturation=0.82,"
            "vignette=PI/3.7,noise=alls=9:allf=t+u"
        )
    # clean_vibrant: sharp 4K glossy TikTok look
    return (
        "curves=all='0/0 0.2/0.18 0.5/0.52 0.85/0.89 1/1',"
        "eq=contrast=1.06:saturation=1.14,"
        "unsharp=5:5:0.70:5:5:0.0"
    )


def _render_core_title_png(
    core_title: str,
    vibe: CoreVibe,
    out_w: int,
    out_h: int,
    out_png: Path,
) -> Path:
    """
    Renders a studio-grade, glowing TikTok Core / Cinema Edit title overlay PNG:
    - nostalgie_core: Editorial Italic Serif lowercase + diffused warm halo bloom + subtle vignette scrim
    - hard_edit / dark_street: Bold Condensed ALL-CAPS wide-tracked + diffused cyan/white glow bloom + cinema rule
    - funny_core: Crisp rounded TikTok viral pill with soft shadow
    """
    img = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    glow_layer = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    glow_draw = ImageDraw.Draw(glow_layer)
    scale = out_w / 1080.0

    def load_font(style_key: str, sz: int):
        s = max(18, int(round(sz * scale)))
        fp = _find_editorial_font_path(style_key)
        if fp:
            try:
                return ImageFont.truetype(fp, s)
            except Exception:
                pass
        return ImageFont.load_default()

    clean_text = re.sub(r"[\U00010000-\U0010ffff]", "", core_title).strip()
    if not clean_text:
        clean_text = core_title.strip()

    if vibe == "nostalgie_core":
        font_main = load_font("serif_italic", 86)
        font_sub = load_font("rounded_bold", 26)
        display = clean_text.lower()
        lines = _wrap_text_lines(display, draw, font_main, int(out_w * 0.84), max_lines=2)
        y_center = int(out_h * 0.44)
        line_h = int(98 * scale)
        y = y_center - (len(lines) * line_h) // 2

        # Soft dreamy radial dark scrim behind centered editorial title for instant legibility
        scrim = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(scrim)
        sdraw.ellipse(
            (int(out_w * 0.05), y - int(90 * scale), int(out_w * 0.95), y + len(lines) * line_h + int(110 * scale)),
            fill=(0, 0, 0, 125),
        )
        scrim = scrim.filter(ImageFilter.GaussianBlur(radius=int(48 * scale)))
        img = Image.alpha_composite(img, scrim)
        draw = ImageDraw.Draw(img)

        cur_y = y
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=font_main)
            tw = bb[2] - bb[0]
            x = (out_w - tw) // 2
            glow_draw.text((x, cur_y), ln, font=font_main, fill=(255, 240, 215, 220))
            cur_y += line_h

        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=int(18 * scale)))
        img = Image.alpha_composite(img, glow_layer)
        draw = ImageDraw.Draw(img)

        cur_y = y
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=font_main)
            tw = bb[2] - bb[0]
            x = (out_w - tw) // 2
            draw.text((x, cur_y + int(4 * scale)), ln, font=font_main, fill=(0, 0, 0, 180))
            draw.text((x, cur_y), ln, font=font_main, fill=(255, 250, 242, 250))
            cur_y += line_h

        sub = "M O M E N T S   V R A I S"
        sbb = draw.textbbox((0, 0), sub, font=font_sub)
        sx = (out_w - (sbb[2] - sbb[0])) // 2
        draw.text((sx, cur_y + int(16 * scale) + 2), sub, font=font_sub, fill=(0, 0, 0, 190))
        draw.text((sx, cur_y + int(16 * scale)), sub, font=font_sub, fill=(242, 232, 218, 215))

    elif vibe in ("hard_edit", "dark_street"):
        # Iconic @maesdiscordofficiel (ec_03) GIANT CORAL-RED EDITORIAL BEAT-DROP TITLE!
        raw_upper = " ".join(clean_text.upper().split())
        is_short_name = len(raw_upper) <= 12
        base_sz = 176 if is_short_name else 112
        font_style = "serif_bold" if vibe == "hard_edit" else "condensed_bold"
        font_main = load_font(font_style, base_sz)
        max_w = int(out_w * 0.86)

        if is_short_name:
            # Auto-fit single bold hero word across ~84% width (exact movie-poster MAES drop!)
            while base_sz > 76:
                bb_try = draw.textbbox((0, 0), raw_upper, font=font_main)
                if (bb_try[2] - bb_try[0]) <= max_w:
                    break
                base_sz -= 8
                font_main = load_font(font_style, base_sz)
            lines = [raw_upper]
        else:
            lines = _wrap_text_lines(raw_upper, draw, font_main, max_w, max_lines=2)
            while base_sz > 64:
                widest = max((draw.textbbox((0, 0), ln, font=font_main)[2] - draw.textbbox((0, 0), ln, font=font_main)[0]) for ln in lines)
                if widest <= max_w:
                    break
                base_sz -= 8
                font_main = load_font(font_style, base_sz)
                lines = _wrap_text_lines(raw_upper, draw, font_main, max_w, max_lines=2)

        line_h = int((base_sz + 18) * scale)
        y_center = int(out_h * 0.48)
        y = y_center - (len(lines) * line_h) // 2

        # Soft dark cinematic scrim behind the coral-red drop title
        scrim = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(scrim)
        sdraw.rectangle(
            (0, y - int(95 * scale), out_w, y + len(lines) * line_h + int(95 * scale)),
            fill=(0, 0, 0, 115),
        )
        scrim = scrim.filter(ImageFilter.GaussianBlur(radius=int(46 * scale)))
        img = Image.alpha_composite(img, scrim)
        draw = ImageDraw.Draw(img)

        letter_sp = int(10 * scale) if len(raw_upper) <= 8 else int(4 * scale)
        word_sp = int(32 * scale)

        def measure_tracked(text: str) -> int:
            total = 0
            for ch in text:
                if ch == " ":
                    total += word_sp
                else:
                    bb = draw.textbbox((0, 0), ch, font=font_main)
                    total += (bb[2] - bb[0]) + letter_sp
            return max(0, total - letter_sp)

        def draw_tracked(target_draw, text: str, y_pos: int, fill, stroke_w: int = 0, stroke_fill=None):
            tw = measure_tracked(text)
            cx = (out_w - tw) // 2
            for ch in text:
                if ch == " ":
                    cx += word_sp
                    continue
                if stroke_w > 0 and stroke_fill is not None:
                    target_draw.text(
                        (cx, y_pos),
                        ch,
                        font=font_main,
                        fill=fill,
                        stroke_width=stroke_w,
                        stroke_fill=stroke_fill,
                    )
                else:
                    target_draw.text((cx, y_pos), ch, font=font_main, fill=fill)
                bb = draw.textbbox((0, 0), ch, font=font_main)
                cx += (bb[2] - bb[0]) + letter_sp

        # Warm coral-crimson glow (#F45B5B) — authentic @maesdiscordofficiel look!
        glow_col = (244, 68, 68, 225)
        main_fill = (244, 91, 91, 252) if vibe == "hard_edit" else (248, 245, 240, 252)
        cur_y = y
        for ln in lines:
            draw_tracked(glow_draw, ln, cur_y, fill=glow_col)
            cur_y += line_h

        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=int(20 * scale)))
        img = Image.alpha_composite(img, glow_layer)
        draw = ImageDraw.Draw(img)

        cur_y = y
        for ln in lines:
            # Deep offset drop shadow for razor-sharp readability over B&W / HDR footage
            draw_tracked(
                draw,
                ln,
                cur_y + int(7 * scale),
                fill=(0, 0, 0, 195),
            )
            draw_tracked(
                draw,
                ln,
                cur_y,
                fill=main_fill,
                stroke_w=max(2, int(3 * scale)),
                stroke_fill=(20, 6, 8, 220),
            )
            cur_y += line_h

    else:  # funny_core
        font_main = load_font("rounded_bold", 60)
        lines = _wrap_text_lines(clean_text, draw, font_main, int(out_w * 0.78), max_lines=2)
        line_h = int(74 * scale)
        max_w = max((draw.textbbox((0, 0), ln, font=font_main)[2] for ln in lines), default=220)
        pad_x = int(38 * scale)
        pad_y = int(20 * scale)
        box_w = min(int(out_w * 0.88), max_w + pad_x * 2)
        box_h = len(lines) * line_h + pad_y * 2
        x0 = (out_w - box_w) // 2
        y0 = int(out_h * 0.16)
        glow_draw.rounded_rectangle((x0, y0 + 6, x0 + box_w, y0 + box_h + 6), radius=int(26 * scale), fill=(0, 0, 0, 175))
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=int(14 * scale)))
        img = Image.alpha_composite(img, glow_layer)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            (x0, y0, x0 + box_w, y0 + box_h),
            radius=int(26 * scale),
            fill=(255, 255, 255, 246),
            outline=(255, 255, 255, 255),
            width=2,
        )
        cy = y0 + pad_y
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=font_main)
            tx = (out_w - (bb[2] - bb[0])) // 2
            draw.text((tx, cy), ln, font=font_main, fill=(14, 14, 18, 255))
            cy += line_h

    img.save(str(out_png), "PNG")
    return out_png


def _render_core_watermark_png(
    watermark_text: str,
    out_w: int,
    out_h: int,
    out_png: Path,
    cinema_bars: bool = False,
) -> Path:
    """Clean editorial tracked serif bottom-center signature (@CLIP.RD54 like SOGVISUAL / MAES47OMERTA)."""
    img = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    scale = out_w / 1080.0
    font_path = _find_editorial_font_path("serif_bold")
    sz = max(16, int(round(26 * scale)))
    font = ImageFont.truetype(font_path, sz) if font_path else ImageFont.load_default()
    txt = " ".join(list(watermark_text.strip().upper()))
    bb = draw.textbbox((0, 0), txt, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x = (out_w - tw) // 2 - bb[0]
    y = int(out_h * (0.955 if cinema_bars else 0.925)) - th // 2 - bb[1]
    draw.text(
        (x, y + 2),
        txt,
        font=font,
        fill=(0, 0, 0, 175),
        stroke_width=3,
        stroke_fill=(0, 0, 0, 175),
    )
    draw.text(
        (x, y),
        txt,
        font=font,
        fill=(248, 248, 252, 222),
        stroke_width=2,
        stroke_fill=(0, 0, 0, 185),
    )
    img.save(str(out_png), "PNG")
    return out_png


def _render_single_core_shot(
    src_video: Path,
    clip_start: float,
    shot_dur: float,
    shot_idx: int,
    vibe: CoreVibe,
    color_grade: CoreColorGrade,
    audio_mix: CoreAudioMix,
    face_tracking: bool,
    beat_flash: bool,
    velocity_effects: bool,
    out_w: int,
    out_h: int,
    out_v_mp4: Path,
    out_a_wav: Path,
) -> Tuple[Path, Path]:
    """
    Renders one 9:16 30fps pro-graded Edit/Core micro-shot with:
    - OpenCV YuNet smart face centering
    - Authentic Velocity Speed Ramps (2.2x snap-in -> 0.58x silky slow-mo) on beat-drop/music-only cuts!
    - Beat-Hit Impact Stack: Zoom-Out Recoil + Damped Camera Shake + Exposure Flash Bloom +
      RGB Chromatic Aberration Split + Entry Motion Blur!
    - Dramatic 0.11s Pre-Drop dip-to-black at the end of Shot 0 (Intro Quote)!
    - Cinema RGB S-curves + 35mm Film Halation Glow (on nostalgie_35mm)!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"

    real_dur = _probe_duration(src_video)
    safe_dur = max(0.55, shot_dur)

    # Determine whether this shot uses Velocity Speed Ramp / Dreamy Slow-Mo
    # Only apply speed-warping on post-drop cuts when original dialogue is NOT front-and-center!
    can_warp_speed = (
        velocity_effects
        and not low_mem
        and shot_idx >= 1
        and audio_mix in ("edit_drop", "music_only")
    )
    use_velocity_ramp = can_warp_speed and vibe in ("hard_edit", "dark_street") and safe_dur >= 0.65
    use_dreamy_slowmo = can_warp_speed and vibe == "nostalgie_core"

    if use_velocity_ramp:
        # 0.20s fast 2.2x whip-in (=0.44s source) + remaining output at 0.58x silky slow-mo
        fast_out = min(0.20, safe_dur * 0.28)
        fast_src = fast_out * 2.2
        slow_out = max(0.25, safe_dur - fast_out)
        slow_src = slow_out * 0.58
        needed_src = max(safe_dur, fast_src + slow_src + 0.35)
    elif use_dreamy_slowmo:
        needed_src = max(safe_dur, safe_dur * 0.68 + 0.35)
    else:
        needed_src = safe_dur + 0.25

    safe_start = max(0.0, clip_start)
    if real_dur > 2.5 and safe_start + needed_src > real_dur - 0.15:
        safe_start = max(0.0, real_dur - needed_src - 0.15)

    # Smart OpenCV YuNet face center framing (keeps Maes / subject dead-center on every cut!)
    face_crop_expr = None
    if face_tracking:
        try:
            from services.face_tracker import analyze_faces_for_clip

            ft = analyze_faces_for_clip(
                source_video=src_video,
                clip_start=safe_start,
                clip_end=safe_start + min(needed_src, 4.5),
                allow_auto_split=False,
            )
            if ft and ft.mode == "single_track":
                face_crop_expr = ft.crop_x_expr
        except Exception:
            face_crop_expr = None

    if face_crop_expr:
        base_crop = (
            f"crop='min(iw,trunc(ih*9/16/2)*2)':ih:'{face_crop_expr}':0,"
            f"scale={out_w}:{out_h}:flags=lanczos,setsar=1"
        )
    else:
        base_crop = (
            f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},setsar=1"
        )

    is_main_drop = shot_idx == 1 and (beat_flash or vibe in ("hard_edit", "dark_street"))
    is_hard_hit = shot_idx >= 1 and vibe in ("hard_edit", "dark_street")

    # Build Impact Motion + Camera Shake + RGB Split + Entry Blur + Exposure Flash chain
    post_fx: List[str] = []
    if not low_mem:
        if is_main_drop and velocity_effects:
            # MASSIVE Beat Drop impact: 1.26x -> 1.03x recoil + damped subwoofer camera shake!
            shake_x = int(24 * (out_w / 1080.0))
            shake_y = int(16 * (out_w / 1080.0))
            post_fx.append(
                f"scale='trunc({out_w}*(1.03+0.23*exp(-t*10.5))/2)*2':"
                f"'trunc({out_h}*(1.03+0.23*exp(-t*10.5))/2)*2':eval=frame,"
                f"crop={out_w}:{out_h}:'(iw-{out_w})/2+sin(t*76)*exp(-t*12.5)*{shake_x}':"
                f"'(ih-{out_h})/2+cos(t*62)*exp(-t*12.5)*{shake_y}',setsar=1"
            )
            post_fx.append("rgbashift=rh=16:bh=-16:rv=4:bv=-4:enable='lt(t,0.18)'")
            post_fx.append("gblur=sigma=3.2:enable='lt(t,0.08)'")
        elif is_hard_hit and velocity_effects:
            # Snappy Beat-Sync Velocity Hit: 1.18x -> 1.02x zoom recoil + tight camera kick!
            shake_x = int(14 * (out_w / 1080.0))
            shake_y = int(10 * (out_w / 1080.0))
            post_fx.append(
                f"scale='trunc({out_w}*(1.02+0.16*exp(-t*12.0))/2)*2':"
                f"'trunc({out_h}*(1.02+0.16*exp(-t*12.0))/2)*2':eval=frame,"
                f"crop={out_w}:{out_h}:'(iw-{out_w})/2+sin(t*70)*exp(-t*15.0)*{shake_x}':"
                f"'(ih-{out_h})/2+cos(t*56)*exp(-t*15.0)*{shake_y}',setsar=1"
            )
            if shot_idx % 2 == 1:
                post_fx.append("rgbashift=rh=9:bh=-9:rv=2:bv=-2:enable='lt(t,0.12)'")
            post_fx.append("gblur=sigma=2.4:enable='lt(t,0.06)'")
        elif vibe == "nostalgie_core":
            # Smooth dreamy continuous cinema push-in (1.00x -> 1.07x)
            post_fx.append(
                f"scale='trunc({out_w}*(1.00+0.07*min(1,t/{safe_dur:.2f}))/2)*2':"
                f"'trunc({out_h}*(1.00+0.07*min(1,t/{safe_dur:.2f}))/2)*2':eval=frame,"
                f"crop={out_w}:{out_h},setsar=1"
            )
        elif vibe == "funny_core" and shot_idx % 2 == 1:
            post_fx.append(
                f"scale={int(out_w * 1.09)}:{int(out_h * 1.09)}:flags=lanczos,"
                f"crop={out_w}:{out_h},setsar=1"
            )
        elif shot_idx == 0:
            # Subtle cinematic build-up zoom-in on the Intro Quote leading into the drop!
            post_fx.append(
                f"scale='trunc({out_w}*(1.00+0.08*min(1,t/{safe_dur:.2f}))/2)*2':"
                f"'trunc({out_h}*(1.00+0.08*min(1,t/{safe_dur:.2f}))/2)*2':eval=frame,"
                f"crop={out_w}:{out_h},setsar=1"
            )

    # Color LUT (shot-aware so bw_impact alternates crisp B&W drop/odd cuts with glossy HDR even cuts!)
    effective_grade = color_grade
    if effective_grade == "auto":
        effective_grade = {
            "nostalgie_core": "nostalgie_35mm",
            "hard_edit": "bw_impact",
            "funny_core": "clean_vibrant",
            "dark_street": "hdr_gloss",
        }[vibe]
    post_fx.append(_color_grade_filter(color_grade, vibe, shot_idx=shot_idx))

    # Exposure Flash Bloom on Beat Cuts!
    if beat_flash and shot_idx >= 1:
        if is_main_drop:
            post_fx.append("eq=brightness='0.58*exp(-t*11.5)':contrast='1.0+0.18*exp(-t*11.5)':eval=frame")
        elif is_hard_hit:
            post_fx.append("eq=brightness='0.28*exp(-t*15.0)':eval=frame")
        elif vibe == "nostalgie_core" and shot_idx == 1:
            post_fx.append("eq=brightness='0.22*exp(-t*10.0)':eval=frame")

    # Dramatic Pre-Drop Dip-to-Black breath at the very end of Shot 0!
    if shot_idx == 0 and (audio_mix == "edit_drop" or vibe in ("hard_edit", "dark_street")) and safe_dur > 0.6:
        dip_d = 0.12
        post_fx.append(f"fade=t=out:st={max(0.1, safe_dur - dip_d):.3f}:d={dip_d:.3f}")

    # Authentic 35mm Highlight Halation Bloom for nostalgie_35mm (cinematic film glow!)
    use_halation = (effective_grade == "nostalgie_35mm") and not low_mem

    # Assemble complete filter_complex graph (supporting Velocity 2-segment speed ramp + halation!)
    post_chain = ",".join(post_fx)
    fg_parts: List[str] = [f"[0:v]{base_crop}[base]"]

    if use_velocity_ramp:
        fast_out = min(0.20, safe_dur * 0.28)
        fast_src = fast_out * 2.2
        slow_src_end = fast_src + max(0.25, (safe_dur - fast_out) * 0.58) + 0.15
        fg_parts.append("[base]split=2[s_fast][s_slow]")
        fg_parts.append(f"[s_fast]trim=0:{fast_src:.3f},setpts=PTS/2.2,fps=30[vf]")
        fg_parts.append(
            f"[s_slow]trim={fast_src:.3f}:{slow_src_end:.3f},setpts=(PTS-STARTPTS)/0.58,"
            f"fps=30,tmix=frames=2:weights='0.72 0.28'[vs]"
        )
        fg_parts.append(
            f"[vf][vs]concat=n=2:v=1:a=0,trim=0:{safe_dur:.3f},setpts=PTS-STARTPTS,{post_chain}[graded]"
        )
    elif use_dreamy_slowmo:
        fg_parts.append(
            f"[base]setpts=PTS/0.68,fps=30,tmix=frames=2:weights='0.75 0.25',"
            f"trim=0:{safe_dur:.3f},setpts=PTS-STARTPTS,{post_chain}[graded]"
        )
    else:
        fg_parts.append(
            f"[base]fps=30,trim=0:{safe_dur:.3f},setpts=PTS-STARTPTS,{post_chain}[graded]"
        )

    if use_halation:
        # Luma-only highlight screen bloom (c0_mode=screen, chroma untouched -> ZERO magenta YUV shift!)
        fg_parts.append("[graded]split=2[g_base][g_hi]")
        fg_parts.append("[g_hi]eq=brightness=-0.32:contrast=1.65,gblur=sigma=18[g_glow]")
        fg_parts.append(
            f"[g_base][g_glow]blend=c0_mode=screen:c0_opacity=0.30:c1_mode=normal:c2_mode=normal,"
            f"tpad=stop_mode=clone:stop_duration=0.15,trim=0:{safe_dur:.3f},fps=30,setsar=1,format=yuv420p[vout]"
        )
    else:
        fg_parts.append(
            f"[graded]tpad=stop_mode=clone:stop_duration=0.15,trim=0:{safe_dur:.3f},fps=30,setsar=1,format=yuv420p[vout]"
        )

    v_res = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{safe_start:.3f}",
            "-t",
            f"{needed_src:.3f}",
            "-i",
            str(src_video),
            "-filter_complex",
            ";".join(fg_parts),
            "-map",
            "[vout]",
            "-an",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(out_v_mp4),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=90,
    )
    if v_res.returncode != 0 or not out_v_mp4.exists() or out_v_mp4.stat().st_size < 5000:
        raise RuntimeError(f"Échec rendu plan #{shot_idx + 1} : {v_res.stderr[-300:]}")

    # Extract exact-length normalized stereo dialogue track
    has_a = _has_audio_stream(src_video)
    if has_a:
        a_cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{safe_start:.3f}",
            "-t",
            f"{safe_dur:.3f}",
            "-i",
            str(src_video),
            "-vn",
            "-af",
            (
                f"highpass=f=85,aresample=44100,aformat=channel_layouts=stereo,"
                f"apad=whole_dur={safe_dur:.3f},atrim=0:{safe_dur:.3f},"
                f"afade=t=in:st=0:d=0.025,afade=t=out:st={max(0.04, safe_dur - 0.03):.3f}:d=0.03"
            ),
            "-f",
            "wav",
            str(out_a_wav),
        ]
    else:
        a_cmd = [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r=44100:cl=stereo:d={safe_dur:.3f}",
            "-f",
            "wav",
            str(out_a_wav),
        ]
    a_res = subprocess.run(a_cmd, capture_output=True, text=True, check=False, timeout=45)
    if a_res.returncode != 0 or not out_a_wav.exists():
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"anullsrc=r=44100:cl=stereo:d={safe_dur:.3f}",
                "-f",
                "wav",
                str(out_a_wav),
            ],
            capture_output=True,
            check=False,
            timeout=20,
        )

    return out_v_mp4, out_a_wav


def _stitch_core_shots(
    shot_videos: List[Path],
    shot_durations: List[float],
    vibe: CoreVibe,
    beat_flash: bool,
    out_mp4: Path,
) -> Tuple[Path, List[float]]:
    """
    Stitches all Edit/Core micro-shots with millisecond beat-locked precision:
    - hard_edit / dark_street / funny_core: RAZOR-SHARP frame-accurate hard cuts (`concat`)
      so every frame-0 exposure flash, zoom recoil, camera shake & RGB split SLAMS directly
      on the beat with zero smeared PowerPoint crossfade!
    - nostalgie_core: ultra-silky 0.10s cinema film dissolve (`xfade=fade`) locking exact timeline!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"

    if len(shot_videos) == 1:
        shutil.copy2(shot_videos[0], out_mp4)
        return out_mp4, []

    cut_times: List[float] = []
    cum = 0.0
    for d in shot_durations[:-1]:
        cum += d
        cut_times.append(round(cum, 3))

    # Razor-sharp beat cuts for Hard Edit, Dark Street & Funny Core!
    if vibe in ("hard_edit", "dark_street", "funny_core"):
        cmd = [ffmpeg_bin, "-y"]
        for p in shot_videos:
            cmd.extend(["-i", str(p)])
        f_parts: List[str] = []
        concat_in: List[str] = []
        for i, dur in enumerate(shot_durations):
            f_parts.append(
                f"[{i}:v]fps=30,setsar=1,format=yuv420p,trim=0:{dur:.3f},setpts=PTS-STARTPTS[v{i}]"
            )
            concat_in.append(f"[v{i}]")
        f_parts.append(f"{''.join(concat_in)}concat=n={len(shot_videos)}:v=1:a=0[vout]")
        cmd.extend(
            [
                "-filter_complex",
                ";".join(f_parts),
                "-map",
                "[vout]",
                "-an",
                "-threads",
                "2" if low_mem else "0",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast" if low_mem else "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                str(out_mp4),
            ]
        )
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
        if res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 10000:
            return out_mp4, cut_times

    # Nostalgie Core: silky 0.10s film cross-dissolve (with crisp flash on Beat Drop if enabled!)
    td = 0.10
    cmd = [ffmpeg_bin, "-y"]
    for p in shot_videos:
        cmd.extend(["-i", str(p)])

    filter_parts: List[str] = []
    for i, dur in enumerate(shot_durations):
        pad_extra = (td + 0.04) if i < len(shot_videos) - 1 else 0.0
        target_len = dur + pad_extra
        filter_parts.append(
            f"[{i}:v]fps=30,setsar=1,format=yuv420p,settb=AVTB,tpad=stop_mode=clone:stop_duration={pad_extra + 0.20:.3f},"
            f"trim=duration={target_len:.3f},setpts=PTS-STARTPTS[v{i}]"
        )

    cum_x = 0.0
    prev = "v0"
    for i in range(1, len(shot_videos)):
        cum_x += shot_durations[i - 1]
        tr_name = "fadewhite" if (i == 1 and beat_flash) else "fade"
        cur_td = 0.14 if (i == 1 and beat_flash) else td
        out_lbl = f"xf{i}" if i < len(shot_videos) - 1 else "vout"
        filter_parts.append(
            f"[{prev}][v{i}]xfade=transition={tr_name}:duration={cur_td:.3f}:offset={cum_x:.3f}[{out_lbl}]"
        )
        prev = out_lbl

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-an",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ]
    )
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
    if res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 10000:
        return out_mp4, cut_times

    return stitch_clips_with_transitions(
        clip_paths=shot_videos,
        clip_durations=shot_durations,
        out_mp4=out_mp4,
        transition_dur=td,
        style="dynamic",
    )


def render_edit_core_video(
    shot_specs: List[Dict[str, Any]],
    vibe: CoreVibe,
    core_title: str,
    target_duration: int,
    color_grade: CoreColorGrade,
    music_style: CoreMusicStyle,
    audio_mix: CoreAudioMix,
    music_volume: float,
    caption_style: CaptionStyle,
    face_tracking: bool,
    beat_flash: bool,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
    music_youtube_url: str = "",
    velocity_effects: bool = True,
    cinema_bars: bool = False,
    show_title: bool = True,
    transition_sfx: bool = False,
    clean_master_mp4: Optional[Path] = None,
) -> Tuple[Path, Path, float]:
    """
    ClipPulse V4 Cinema & Viral Beat-Drop Edit/Core Renderer:
    - Supports built-in drop-locked beats, uploaded MP3s, AND direct YouTube Sound URLs!
    - Locks the song's REAL musical drop (`bgm_offset = drop_peak - drop_time`) to Shot 1 (±20ms)!
    - Renders every shot with YuNet Face Centering + Velocity Speed Ramps (2.2x -> 0.58x slow-mo)
      + Camera Impact Shake + RGB Chromatic Split + Exposure Flash Bloom + Cinema S-curves + 35mm Halation!
    - Masters audio with muffled low-pass intro build-up -> 0.14s breath -> bass-boosted full-spectrum drop!
    - Adds glowing editorial typography, optional 2.35:1 Cinema Scope Bars, subtitles & @clip.rd watermark!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    work_dir.mkdir(parents=True, exist_ok=True)
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)

    # 1. Analyze / prepare soundtrack (real BPM, real musical drop second & beat onsets!)
    est_drop = 3.2
    bgm_path, bpm, drop_peak_sec, onset_times, is_synth_locked = _prepare_core_music_track(
        music_style=music_style,
        vibe=vibe,
        duration_sec=float(target_duration) + 4.0,
        drop_time=est_drop,
        work_dir=work_dir,
        music_youtube_url=music_youtube_url,
    )

    # 2. Plan exact beat-synced viral shot durations & compute EXACT drop-locked audio offset!
    # First get intro_dur so we align real musical drop (drop_peak_sec) directly onto intro_dur!
    prelim_durs, drop_time = plan_beat_timeline(
        moments=shot_specs,
        vibe=vibe,
        target_duration=target_duration,
        bpm=bpm,
    )
    if not is_synth_locked and drop_peak_sec > drop_time + 0.15:
        bgm_offset = round(max(0.0, drop_peak_sec - drop_time), 3)
    else:
        bgm_offset = 0.0

    # Refine post-drop cuts to snap onto actual detected beat onsets of external audio!
    shot_durations, drop_time = plan_beat_timeline(
        moments=shot_specs,
        vibe=vibe,
        target_duration=target_duration,
        bpm=bpm,
        onset_times=onset_times if not is_synth_locked else None,
        bgm_offset=bgm_offset,
    )
    total_dur = round(sum(shot_durations), 3)

    # Re-synthesize locked built-in beats to exact planned `drop_time` & `total_dur`!
    if is_synth_locked and bgm_path is not None:
        if music_style == "slowed_reverb":
            bgm_path, bpm = synthesize_slowed_reverb_core_music(
                duration_sec=total_dur + 0.5,
                output_wav=work_dir / "core_bgm.wav",
                drop_time=drop_time,
            )
        elif music_style in ("phonk_drive", "luxury_trap"):
            bgm_path, bpm = synthesize_hard_edit_beat(
                duration_sec=total_dur + 0.5,
                output_wav=work_dir / "core_bgm.wav",
                drop_time=drop_time,
                style=music_style,
            )

    # 3. Render each 9:16 cinema-graded + velocity VFX micro-shot
    shot_videos: List[Path] = []
    shot_audios: List[Path] = []
    stitched_subs: List[TranscriptSegment] = []
    cursor_t = 0.0

    for idx, (spec, dur) in enumerate(zip(shot_specs, shot_durations)):
        v_out = work_dir / f"core_shot_{idx:02d}.mp4"
        a_out = work_dir / f"core_shot_{idx:02d}.wav"
        src_vid: Path = spec["video_path"]
        rel_start = float(spec["rel_start"])

        _render_single_core_shot(
            src_video=src_vid,
            clip_start=rel_start,
            shot_dur=dur,
            shot_idx=idx,
            vibe=vibe,
            color_grade=color_grade,
            audio_mix=audio_mix,
            face_tracking=face_tracking,
            beat_flash=beat_flash,
            velocity_effects=velocity_effects,
            out_w=out_w,
            out_h=out_h,
            out_v_mp4=v_out,
            out_a_wav=a_out,
        )
        shot_videos.append(v_out)
        shot_audios.append(a_out)

        # Remap subtitles into compiled Core timeline (only for shots with audible speech)
        if audio_mix == "core_blend" or (audio_mix == "edit_drop" and idx == 0):
            seg_offset = float(spec.get("seg_offset", rel_start))
            for sg in spec.get("segments", []):
                if not sg.text.strip():
                    continue
                if sg.end <= seg_offset + 0.05 or sg.start >= seg_offset + dur - 0.05:
                    continue
                ns = cursor_t + max(0.0, sg.start - seg_offset)
                ne = cursor_t + min(dur, sg.end - seg_offset)
                if ne - ns >= 0.12:
                    stitched_subs.append(
                        TranscriptSegment(start=round(ns, 3), end=round(ne, 3), text=sg.text)
                    )
        cursor_t += dur

    # 4. Stitch video shots (razor-sharp hard beat cuts or silky film dissolves!)
    stitched_vid = work_dir / "core_stitched.mp4"
    stitched_vid, cut_times = _stitch_core_shots(
        shot_videos=shot_videos,
        shot_durations=shot_durations,
        vibe=vibe,
        beat_flash=beat_flash,
        out_mp4=stitched_vid,
    )

    # 5. Concatenate per-shot dialogue WAVs in exact lockstep with video timeline
    voice_track = work_dir / "core_voices.wav"
    if len(shot_audios) == 1:
        shutil.copy2(shot_audios[0], voice_track)
    else:
        a_list = work_dir / "core_audio_concat.txt"
        a_list.write_text(
            "\n".join(
                f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'"
                for p in shot_audios
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(a_list),
                "-af",
                f"aresample=44100,aformat=channel_layouts=stereo,loudnorm=I=-15:TP=-1.5:LRA=10,atrim=0:{total_dur:.3f}",
                "-f",
                "wav",
                str(voice_track),
            ],
            capture_output=True,
            check=True,
            timeout=60,
        )

    # 6. Optional local Whisper captions if YouTube captions were empty & user wants subtitles
    if caption_style != "none" and audio_mix != "music_only" and len(stitched_subs) < 2:
        try:
            from services.transcriber import transcribe_clip_with_whisper

            w_dur = drop_time if audio_mix == "edit_drop" else min(120.0, total_dur)
            w_segs = transcribe_clip_with_whisper(
                video_path=voice_track,
                work_dir=work_dir,
                time_offset=0.0,
                start_sec=0.0,
                duration_sec=w_dur,
                clip_tag="core_edit",
            )
            if w_segs:
                stitched_subs = w_segs
        except Exception:
            pass

    # 7. Cinema Audio Mastering: Underwater Muffled Low-Pass Build-Up -> Breath -> Bass Drop!
    mixed_audio = work_dir / "core_master_audio.wav"
    m_vol = max(0.08, min(0.92, float(music_volume)))
    fade_out_st = max(0.5, total_dur - 1.0)

    if bgm_path is not None and bgm_path.exists():
        bgm_in_args: List[str] = []
        if bgm_offset > 0.08:
            bgm_in_args.extend(["-ss", f"{bgm_offset:.3f}"])
        bgm_in_args.extend(["-stream_loop", "-1", "-t", f"{total_dur + 0.5:.3f}", "-i", str(bgm_path)])

        if audio_mix == "music_only":
            af_graph = (
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"bass=g=3.0:f=85,volume={max(m_vol, 0.78):.3f},afade=t=in:st=0:d=0.18,"
                f"afade=t=out:st={fade_out_st:.2f}:d=1.0,alimiter=limit=0.95[aout]"
            )
        elif audio_mix == "edit_drop":
            # Authentic TikTok Edit Audio Arc:
            # - Pre-drop (0..dt-0.14s): Crisp Intro Quote voice + muffled low-pass music underneath
            # - Breath (dt-0.14s..dt): Music ducks dramatically while riser peaks
            # - Post-drop (dt..end): WIDE-OPEN FULL SPECTRUM + bass boost + voice drops to atmospheric 12%!
            dt = max(1.0, drop_time)
            breath_st = max(0.4, dt - 0.14)
            post_v = 0.10 if vibe in ("hard_edit", "dark_street") else 0.22
            pre_m = max(0.20, m_vol * 0.52)
            post_m = min(0.96, max(0.75, m_vol * 1.55))
            af_graph = (
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"volume='if(lt(t,{dt:.3f}),1.12,{post_v:.2f})':eval=frame[v_shaped];"
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[m_pre_src][m_post_src];"
                f"[m_pre_src]lowpass=f=680,atrim=0:{dt:.3f},asetpts=PTS-STARTPTS,"
                f"volume='if(lt(t,{breath_st:.3f}),{pre_m:.3f},{pre_m * 0.22:.3f})':eval=frame[m_pre];"
                f"[m_post_src]atrim={dt:.3f}:{total_dur + 0.2:.3f},asetpts=PTS-STARTPTS,"
                f"bass=g=4.5:f=85,volume={post_m:.3f}[m_post];"
                f"[m_pre][m_post]concat=n=2:v=0:a=1,"
                f"afade=t=in:st=0:d=0.16,afade=t=out:st={fade_out_st:.2f}:d=1.0[bgm_shaped];"
                f"[v_shaped][bgm_shaped]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
            )
        else:
            # core_blend: crisp voices clearly heard + lush auto-ducked Core music underneath!
            af_graph = (
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[v_main][v_sc];"
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"volume={m_vol:.3f},afade=t=in:st=0:d=0.20,afade=t=out:st={fade_out_st:.2f}:d=1.0[bgm_raw];"
                f"[bgm_raw][v_sc]sidechaincompress=threshold=0.03:ratio=4.5:attack=20:release=280[bgm_duck];"
                f"[v_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
            )

        mix_cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(voice_track),
            *bgm_in_args,
            "-filter_complex",
            af_graph,
            "-map",
            "[aout]",
            "-t",
            f"{total_dur:.3f}",
            "-f",
            "wav",
            str(mixed_audio),
        ]
        mres = subprocess.run(mix_cmd, capture_output=True, text=True, check=False, timeout=90)
        if mres.returncode != 0 or not mixed_audio.exists():
            shutil.copy2(voice_track, mixed_audio)
    else:
        shutil.copy2(voice_track, mixed_audio)

    # Layer synced studio SFX ONLY when transition_sfx is explicitly enabled!
    sfx_events: List[Tuple[float, str, float]] = []
    if transition_sfx and cut_times:
        first_drop = cut_times[0]
        if vibe in ("hard_edit", "dark_street") or audio_mix == "edit_drop":
            if first_drop > 0.85:
                sfx_events.append((max(0.0, first_drop - 0.84), "riser", 0.56))
            sfx_events.append((max(0.0, first_drop - 0.02), "boom", 0.78))
            for ct in cut_times[1::2][:8]:
                sfx_events.append((max(0.0, ct - 0.10), "whoosh", 0.30))
        elif vibe == "funny_core":
            for ct in cut_times[:8]:
                sfx_events.append((max(0.0, ct - 0.04), "pop", 0.36))
        else:  # nostalgie_core
            sfx_events.append((max(0.0, first_drop - 0.12), "whoosh", 0.26))

    final_audio = work_dir / "core_audio_sfx.wav"
    if sfx_events:
        final_audio = mix_sfx_events_into_wav(mixed_audio, sfx_events, final_audio)
    else:
        final_audio = mixed_audio

    # 8. Build Glowing Editorial Core Title PNG (only when show_title=True!) + Subtitles + @clip.rd Watermark
    title_png: Optional[Path] = None
    if show_title and core_title.strip():
        title_png = _render_core_title_png(
            core_title=core_title.strip(),
            vibe=vibe,
            out_w=out_w,
            out_h=out_h,
            out_png=work_dir / "core_title.png",
        )

    watermark_png: Optional[Path] = None
    if watermark_text.strip():
        watermark_png = _render_core_watermark_png(
            watermark_text=watermark_text.strip(),
            out_w=out_w,
            out_h=out_h,
            out_png=work_dir / "core_watermark.png",
            cinema_bars=cinema_bars,
        )

    use_ass = ffmpeg_supports_ass()
    ass_path: Optional[Path] = None
    caption_concat: Optional[Path] = None
    if caption_style != "none" and audio_mix != "music_only" and stitched_subs:
        if use_ass:
            ass_path = generate_tiktok_ass_file(
                segments=stitched_subs,
                clip_start=0.0,
                clip_end=total_dur,
                pacing_speed=1.0,
                caption_style=caption_style,
                hook_text="",
                title_overlay_mode="none",
                watermark_text="",
                output_ass=work_dir / "core_subs.ass",
            )
        else:
            caption_concat, _, _ = _build_concat_caption_stream(
                segments=stitched_subs,
                clip_start=0.0,
                clip_end=total_dur,
                pacing_speed=1.0,
                final_duration=total_dur,
                caption_style=caption_style,
                hook_text="",
                title_overlay_mode="none",
                watermark_text="",
                overlay_dir=work_dir / "core_sub_overlays",
                use_serif_luxury=(caption_style == "luxury_white"),
            )

    # Save clean pre-overlay master (stitched graded video + mastered audio, zero title/watermark/subs)
    # so the user can later re-edit title, watermark, trim, subtitles & music cleanly in ClipEditorModal!
    if clean_master_mp4 is not None:
        try:
            clean_master_mp4.parent.mkdir(parents=True, exist_ok=True)
            cm_cmd = [ffmpeg_bin, "-y", "-i", str(stitched_vid), "-i", str(final_audio)]
            if cinema_bars:
                bar_h = int(round(out_h * 0.085))
                cm_cmd.extend(
                    [
                        "-vf",
                        (
                            f"drawbox=x=0:y=0:w={out_w}:h={bar_h}:color=black:t=fill,"
                            f"drawbox=x=0:y={out_h - bar_h}:w={out_w}:h={bar_h}:color=black:t=fill,"
                            f"format=yuv420p"
                        ),
                        "-c:v",
                        "libx264",
                        "-preset",
                        "ultrafast",
                        "-crf",
                        "20",
                    ]
                )
            else:
                cm_cmd.extend(["-c:v", "copy"])
            cm_cmd.extend(
                [
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-t",
                    f"{total_dur:.3f}",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    str(clean_master_mp4),
                ]
            )
            subprocess.run(cm_cmd, capture_output=True, check=False, timeout=90)
        except Exception:
            clean_master_mp4.unlink(missing_ok=True)

    # 9. Final Master Composite (Video + Optional 2.35:1 Cinema Scope Bars + Title + Subs + @clip.rd + Audio)
    cmd = [ffmpeg_bin, "-y", "-i", str(stitched_vid), "-i", str(final_audio)]
    next_idx = 2

    cap_idx: Optional[int] = None
    if caption_concat is not None and caption_concat.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(caption_concat)])
        cap_idx = next_idx
        next_idx += 1

    title_idx: Optional[int] = None
    if title_png is not None and title_png.exists():
        cmd.extend(["-loop", "1", "-i", str(title_png)])
        title_idx = next_idx
        next_idx += 1

    wm_idx: Optional[int] = None
    if watermark_png is not None and watermark_png.exists():
        cmd.extend(["-loop", "1", "-i", str(watermark_png)])
        wm_idx = next_idx
        next_idx += 1

    f_parts: List[str] = []
    last = "0:v"

    # Optional authentic 2.35:1 Cinema Scope Letterbox Bars (8.5% top + 8.5% bottom)
    if cinema_bars:
        bar_h = int(round(out_h * 0.085))
        f_parts.append(
            f"[{last}]drawbox=x=0:y=0:w={out_w}:h={bar_h}:color=black:t=fill,"
            f"drawbox=x=0:y={out_h - bar_h}:w={out_w}:h={bar_h}:color=black:t=fill[v_scope]"
        )
        last = "v_scope"

    if ass_path is not None:
        f_parts.append(f"[{last}]ass='{_escape_ffmpeg_path(ass_path)}'[v_ass]")
        last = "v_ass"

    if cap_idx is not None:
        f_parts.append(f"[{cap_idx}:v]scale={out_w}:{out_h},fps=30[cap_v]")
        f_parts.append(f"[{last}][cap_v]overlay=0:0:shortest=1[v_cap]")
        last = "v_cap"

    if title_idx is not None:
        # For Hard Edit Beat-Drop (Maes Omerta / ec_03 style!), slam the GIANT CORAL-RED TITLE
        # right ON THE BEAT DROP frame over the B&W impact cut! Otherwise show during intro build-up!
        is_drop_slam_title = (
            vibe == "hard_edit"
            and audio_mix == "edit_drop"
            and drop_time + 1.1 <= total_dur
        )
        if is_drop_slam_title:
            t_start = max(0.05, drop_time - 0.04)
            t_end = min(total_dur - 0.2, drop_time + 1.65)
            f_parts.append(
                f"[{title_idx}:v]format=rgba,fade=t=in:st={t_start:.3f}:d=0.08:alpha=1,"
                f"fade=t=out:st={max(t_start + 0.3, t_end - 0.18):.3f}:d=0.18:alpha=1[t_ov]"
            )
            f_parts.append(
                f"[{last}][t_ov]overlay=0:0:shortest=1:enable='between(t,{t_start:.3f},{t_end + 0.04:.3f})'[v_title]"
            )
        else:
            title_end = max(1.8, min(drop_time, 4.1))
            fade_out_d = 0.14 if vibe in ("hard_edit", "dark_street") else 0.35
            f_parts.append(
                f"[{title_idx}:v]format=rgba,fade=t=in:st=0.08:d=0.28:alpha=1,"
                f"fade=t=out:st={max(0.5, title_end - fade_out_d):.3f}:d={fade_out_d:.3f}:alpha=1[t_ov]"
            )
            f_parts.append(
                f"[{last}][t_ov]overlay=0:0:shortest=1:enable='between(t,0.06,{title_end + 0.04:.3f})'[v_title]"
            )
        last = "v_title"

    if wm_idx is not None:
        f_parts.append(f"[{last}][{wm_idx}:v]overlay=0:0:shortest=1[v_wm]")
        last = "v_wm"

    # Subtle fade-out at the very end for smooth TikTok auto-loop!
    f_parts.append(
        f"[{last}]fade=t=out:st={max(0.5, total_dur - 0.35):.3f}:d=0.35,format=yuv420p[vout]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(f_parts),
            "-map",
            "[vout]",
            "-map",
            "1:a",
            "-t",
            f"{total_dur:.3f}",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "21" if low_mem else "19",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_mp4),
        ]
    )

    try:
        fin_res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=240)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Le montage Edit / Core a dépassé le délai maximum (4 min).")
    if fin_res.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"Erreur FFmpeg pendant le montage Edit / Core : {fin_res.stderr[-400:]}")

    # Extract crisp thumbnail right after the Beat Drop flash settles (Shot 1 hero frame!)
    thumb_t = min(total_dur - 0.3, (drop_time + 0.38) if drop_time + 0.5 < total_dur else min(1.2, total_dur / 3.0))
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{max(0.2, thumb_t):.2f}",
            "-i",
            str(output_mp4),
            "-vframes",
            "1",
            "-q:v",
            "2",
            str(output_thumb),
        ],
        capture_output=True,
        check=False,
        timeout=20,
    )

    return output_mp4, output_thumb, round(total_dur, 2)


def _probe_video_dims(media_path: Path) -> Tuple[int, int]:
    ffprobe_bin = shutil.which("ffprobe")
    if ffprobe_bin:
        try:
            res = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "csv=s=x:p=0",
                    str(media_path),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            txt = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
            if "x" in txt:
                w, h = txt.split("x", 1)
                wi, hi = int(w), int(h)
                if wi >= 200 and hi >= 200:
                    return wi, hi
        except Exception:
            pass
    return 1080, 1920


def recomposite_special_clip(
    source_mp4: Path,
    has_clean_master: bool,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
    trim_start: float,
    trim_end: float,
    hook_text: str,
    title_overlay_mode: str,
    watermark_text: str,
    prev_watermark_text: str,
    caption_style: CaptionStyle,
    segments: List[TranscriptSegment],
    music_preset: MusicPreset,
    prev_music_preset: MusicPreset,
    music_volume: float,
    montage_mode: str = "edit_core",
) -> Tuple[Path, Path, float]:
    """
    Fast non-destructive re-compositor for compiled Edit/Core, Story, Morale 2D, and
    Music Breakdown MP4s: trims [trim_start..trim_end], updates title overlay,
    watermark, subtitles, and optional background music WITHOUT destroying the montage!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    work_dir.mkdir(parents=True, exist_ok=True)
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"

    real_dur = _probe_duration(source_mp4)
    if real_dur <= 1.0:
        raise RuntimeError("Fichier vidéo source introuvable ou corrompu.")

    safe_start = max(0.0, min(real_dur - 2.0, float(trim_start)))
    safe_end = max(safe_start + 2.0, min(real_dur, float(trim_end)))
    out_dur = round(safe_end - safe_start, 3)
    out_w, out_h = _probe_video_dims(source_mp4)

    # 1. Title overlay PNG (when enabled)
    title_png: Optional[Path] = None
    if title_overlay_mode != "none" and hook_text.strip():
        vibe_guess: CoreVibe = "hard_edit" if hook_text.strip().isupper() else "nostalgie_core"
        title_png = _render_core_title_png(
            core_title=hook_text.strip(),
            vibe=vibe_guess,
            out_w=out_w,
            out_h=out_h,
            out_png=work_dir / "edit_title.png",
        )

    # 2. Watermark PNG (always draw on clean master; on already-burned legacy MP4s, draw sleek pill only if changed!)
    watermark_png: Optional[Path] = None
    wm_clean = watermark_text.strip()
    wm_changed = wm_clean != (prev_watermark_text or "").strip()
    if has_clean_master:
        if wm_clean:
            watermark_png = _render_core_watermark_png(
                watermark_text=wm_clean,
                out_w=out_w,
                out_h=out_h,
                out_png=work_dir / "edit_wm.png",
                cinema_bars=False,
            )
    elif wm_changed and wm_clean:
        img = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        font_path = _find_editorial_font_path("rounded_bold")
        sz = max(16, int(round(30 * (out_w / 1080.0))))
        font = ImageFont.truetype(font_path, sz) if font_path else ImageFont.load_default()
        bb = draw.textbbox((0, 0), wm_clean, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pad_x, pad_y = int(28 * (out_w / 1080.0)), int(10 * (out_w / 1080.0))
        cx, cy = out_w // 2, int(out_h * 0.945)
        draw.rounded_rectangle(
            (cx - tw // 2 - pad_x, cy - th // 2 - pad_y, cx + tw // 2 + pad_x, cy + th // 2 + pad_y),
            radius=int(18 * (out_w / 1080.0)),
            fill=(0, 0, 0, 230),
        )
        draw.text((cx - tw // 2, cy - th // 2), wm_clean, font=font, fill=(255, 255, 255, 235))
        wm_out = work_dir / "edit_wm_pill.png"
        img.save(str(wm_out), "PNG")
        watermark_png = wm_out

    # 3. Optional subtitles shifted to trimmed range
    shifted_subs: List[TranscriptSegment] = []
    if caption_style != "none" and segments:
        for sg in segments:
            if not sg.text.strip():
                continue
            if sg.end <= safe_start + 0.05 or sg.start >= safe_end - 0.05:
                continue
            ns = max(0.0, sg.start - safe_start)
            ne = min(out_dur, sg.end - safe_start)
            if ne - ns >= 0.12:
                shifted_subs.append(TranscriptSegment(start=round(ns, 3), end=round(ne, 3), text=sg.text))

    use_ass = ffmpeg_supports_ass()
    ass_path: Optional[Path] = None
    caption_concat: Optional[Path] = None
    if shifted_subs:
        if use_ass:
            ass_path = generate_tiktok_ass_file(
                segments=shifted_subs,
                clip_start=0.0,
                clip_end=out_dur,
                pacing_speed=1.0,
                caption_style=caption_style,
                hook_text="",
                title_overlay_mode="none",
                watermark_text="",
                output_ass=work_dir / "edit_subs.ass",
            )
        else:
            caption_concat, _, _ = _build_concat_caption_stream(
                segments=shifted_subs,
                clip_start=0.0,
                clip_end=out_dur,
                pacing_speed=1.0,
                final_duration=out_dur,
                caption_style=caption_style,
                hook_text="",
                title_overlay_mode="none",
                watermark_text="",
                overlay_dir=work_dir / "edit_sub_overlays",
            )

    # 4. Optional replacement music track ONLY if user explicitly picked a different music preset
    new_bgm: Optional[Path] = None
    if (
        music_preset not in ("auto_ai", "none")
        and music_preset != prev_music_preset
    ):
        bgm_out = work_dir / "edit_new_bgm.wav"
        if music_preset in ("phonk_drive", "luxury_trap") and montage_mode == "edit_core":
            new_bgm, _ = synthesize_hard_edit_beat(
                duration_sec=out_dur + 0.5,
                output_wav=bgm_out,
                drop_time=min(3.0, out_dur * 0.2),
                style=music_preset,
            )
        else:
            new_bgm = prepare_background_music(
                preset=music_preset,
                duration_sec=out_dur + 0.5,
                add_sfx_hook=False,
                output_wav=bgm_out,
            )

    # 5. Build single-pass FFmpeg re-composite graph
    cmd = [ffmpeg_bin, "-y", "-ss", f"{safe_start:.3f}", "-t", f"{out_dur:.3f}", "-i", str(source_mp4)]
    next_idx = 1

    bgm_idx: Optional[int] = None
    if new_bgm is not None and new_bgm.exists():
        cmd.extend(["-stream_loop", "-1", "-t", f"{out_dur + 0.5:.3f}", "-i", str(new_bgm)])
        bgm_idx = next_idx
        next_idx += 1

    cap_idx: Optional[int] = None
    if caption_concat is not None and caption_concat.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(caption_concat)])
        cap_idx = next_idx
        next_idx += 1

    title_idx: Optional[int] = None
    if title_png is not None and title_png.exists():
        cmd.extend(["-loop", "1", "-i", str(title_png)])
        title_idx = next_idx
        next_idx += 1

    wm_idx: Optional[int] = None
    if watermark_png is not None and watermark_png.exists():
        cmd.extend(["-loop", "1", "-i", str(watermark_png)])
        wm_idx = next_idx
        next_idx += 1

    f_parts: List[str] = ["[0:v]fps=30,setsar=1[v_base]"]
    last = "v_base"

    if ass_path is not None:
        f_parts.append(f"[{last}]ass='{_escape_ffmpeg_path(ass_path)}'[v_ass]")
        last = "v_ass"

    if cap_idx is not None:
        f_parts.append(f"[{cap_idx}:v]scale={out_w}:{out_h},fps=30[cap_v]")
        f_parts.append(f"[{last}][cap_v]overlay=0:0:shortest=1[v_cap]")
        last = "v_cap"

    if title_idx is not None:
        if title_overlay_mode == "full_video":
            f_parts.append(
                f"[{title_idx}:v]format=rgba,fade=t=in:st=0.08:d=0.25:alpha=1[t_ov]"
            )
            f_parts.append(f"[{last}][t_ov]overlay=0:0:shortest=1[v_title]")
        else:
            title_end = min(3.5, max(1.5, out_dur * 0.45))
            f_parts.append(
                f"[{title_idx}:v]format=rgba,fade=t=in:st=0.08:d=0.25:alpha=1,"
                f"fade=t=out:st={max(0.4, title_end - 0.30):.3f}:d=0.30:alpha=1[t_ov]"
            )
            f_parts.append(
                f"[{last}][t_ov]overlay=0:0:shortest=1:enable='between(t,0.06,{title_end + 0.05:.3f})'[v_title]"
            )
        last = "v_title"

    if wm_idx is not None:
        f_parts.append(f"[{last}][{wm_idx}:v]overlay=0:0:shortest=1[v_wm]")
        last = "v_wm"

    f_parts.append(f"[{last}]format=yuv420p[vout]")

    # Audio mapping: keep original soundtrack cleanly, or mix/replace if a new music track was chosen
    has_a = _has_audio_stream(source_mp4)
    if bgm_idx is not None:
        m_vol = max(0.15, min(0.85, float(music_volume) * 1.8 if montage_mode == "edit_core" else float(music_volume)))
        fade_st = max(0.4, out_dur - 0.8)
        if has_a:
            # Blend original clip audio gently with new music track (or clean replacement for edit_core)
            orig_gain = 0.25 if montage_mode == "edit_core" else 0.95
            f_parts.append(
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume={orig_gain:.2f}[a_orig];"
                f"[{bgm_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={m_vol:.2f},"
                f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_st:.2f}:d=0.8[a_new];"
                f"[a_orig][a_new]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
            )
        else:
            f_parts.append(
                f"[{bgm_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={m_vol:.2f},"
                f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_st:.2f}:d=0.8,alimiter=limit=0.95[aout]"
            )
        a_map = "[aout]"
    elif has_a:
        f_parts.append(
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"afade=t=out:st={max(0.3, out_dur - 0.35):.2f}:d=0.35[aout]"
        )
        a_map = "[aout]"
    else:
        a_map = None

    cmd.extend(["-filter_complex", ";".join(f_parts), "-map", "[vout]"])
    if a_map:
        cmd.extend(["-map", a_map, "-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")
    cmd.extend(
        [
            "-t",
            f"{out_dur:.3f}",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "21" if low_mem else "19",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )

    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
    if res.returncode != 0 or not output_mp4.exists() or output_mp4.stat().st_size < 10000:
        raise RuntimeError(f"Échec du re-rendu Edit/Core : {res.stderr[-300:]}")

    thumb_t = min(max(0.2, out_dur * 0.25), max(0.2, out_dur - 0.3))
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{thumb_t:.2f}",
            "-i",
            str(output_mp4),
            "-vframes",
            "1",
            "-q:v",
            "2",
            str(output_thumb),
        ],
        capture_output=True,
        check=False,
        timeout=20,
    )
    return output_mp4, output_thumb, round(out_dur, 2)
