import json
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFont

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

CUSTOM_CORE_STEM = "custom_core"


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


def detect_bpm_and_drop(audio_path: Path, work_dir: Path) -> Tuple[float, float]:
    """
    Pure-NumPy real BPM & musical drop detector on any MP3/WAV track (fast ~0.35s!).
    Returns (bpm, suggested_audio_offset_sec) so beat-drop edits lock onto real beats.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    probe_wav = work_dir / "bpm_probe.wav"
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-t",
                "75",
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
            return 118.0, 0.0

        with wave.open(str(probe_wav), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if len(samples) < sr * 3:
            return 118.0, 0.0

        # Frame-level energy & positive onset flux
        hop = 256
        n_frames = len(samples) // hop
        framed = samples[: n_frames * hop].reshape(n_frames, hop)
        rms = np.sqrt(np.mean(framed * framed, axis=1) + 1e-8)
        flux = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
        flux = flux - np.mean(flux)

        # Autocorrelation over BPM range [72, 152]
        frame_rate = sr / float(hop)
        min_lag = max(4, int(frame_rate * 60.0 / 152.0))
        max_lag = min(len(flux) // 2, int(frame_rate * 60.0 / 72.0))
        if max_lag <= min_lag + 2:
            return 118.0, 0.0

        best_lag = min_lag
        best_corr = -1.0
        for lag in range(min_lag, max_lag + 1):
            c = float(np.dot(flux[:-lag], flux[lag:]))
            if c > best_corr:
                best_corr = c
                best_lag = lag

        bpm = round(float(frame_rate * 60.0 / best_lag), 1)
        bpm = max(72.0, min(152.0, bpm))

        # Detect strong energy drop point in first 3..18s so we can optionally start near the hook
        win = max(1, int(frame_rate * 1.2))
        smooth = np.convolve(rms, np.ones(win) / win, mode="same")
        lo = int(frame_rate * 2.5)
        hi = min(len(smooth) - 1, int(frame_rate * 18.0))
        drop_offset = 0.0
        if hi > lo + win:
            # Find sharpest energy rise (musical drop)
            rise = smooth[lo:hi] - smooth[max(0, lo - win) : hi - win]
            if len(rise) > 0 and float(np.max(rise)) > float(np.mean(smooth)) * 0.35:
                peak_idx = lo + int(np.argmax(rise))
                peak_t = peak_idx / frame_rate
                # Keep ~3.2s of build-up before the drop so Intro Quote lands right on the beat drop!
                drop_offset = max(0.0, round(peak_t - 3.4, 2))

        return bpm, drop_offset
    except Exception:
        return 118.0, 0.0
    finally:
        probe_wav.unlink(missing_ok=True)


def synthesize_slowed_reverb_core_music(
    duration_sec: float,
    output_wav: Path,
    drop_time: float = 3.2,
) -> Tuple[Path, float]:
    """
    Synthesizes an authentic, hypnotic 44.1kHz stereo TikTok 'Core / Nostalgie'
    Slowed + Reverb soundtrack (78 BPM):
    - Lush detuned Juno-like minor-9th synth pad progression (Cm9 -> Abmaj7 -> Fm9 -> G7sus4)
    - Dripping felt-piano / bell nostalgia motif
    - Multi-tap stereo reverb tail (genuine dreamy slowed+reverb haze!)
    - Warm sub-bass & soft muffled pulse entering smoothly on drop_time
    """
    bpm = 78.0
    beat_sec = 60.0 / bpm
    total_dur = max(6.0, duration_sec + 1.2)
    n_samples = int(total_dur * SR)
    t = np.linspace(0.0, total_dur, n_samples, dtype=np.float32)

    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)
    rng = np.random.default_rng(777)

    # 4-bar nostalgic minor progression (1 chord = 4 beats = ~3.08s)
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
        # Smooth velvety pad swell envelope
        env = np.minimum(1.0, lt / 0.45) * np.minimum(1.0, (lt[-1] - lt + 0.01) / 0.40)
        chord = chords[ci % len(chords)]
        pad_l = np.zeros(seg_len, dtype=np.float32)
        pad_r = np.zeros(seg_len, dtype=np.float32)
        for idx_f, freq in enumerate(chord):
            # Subtle slow chorus wobble (slowed tape feel!)
            wob = 0.0022 * np.sin(2 * np.pi * (0.28 + idx_f * 0.07) * lt)
            f_l = freq * (1.0 - 0.0025 + wob)
            f_r = freq * (1.0 + 0.0028 - wob)
            ph_l = 2 * np.pi * np.cumsum(f_l) / SR
            ph_r = 2 * np.pi * np.cumsum(f_r) / SR
            weight = 0.14 if idx_f < 3 else 0.085
            pad_l += (np.sin(ph_l) + 0.18 * np.sin(ph_l * 2.0)) * weight
            pad_r += (np.sin(ph_r) + 0.18 * np.sin(ph_r * 2.0)) * weight

        left[s_pos:e_pos] += pad_l * env
        right[s_pos:e_pos] += pad_r * env

        # Warm sub-bass enters smoothly after drop_time
        seg_abs_t = ci * chord_dur
        if seg_abs_t + chord_dur > drop_time - 0.1:
            root_f = roots[ci % len(roots)]
            sub_gate = np.clip((seg_abs_t + lt - drop_time) / 0.25, 0.0, 1.0)
            sub = np.sin(2 * np.pi * root_f * lt) * 0.28 * env * sub_gate
            left[s_pos:e_pos] += sub
            right[s_pos:e_pos] += sub

        # Ethereal dripping piano/bell arpeggio notes (1 per beat)
        notes = arp_notes[ci % len(arp_notes)]
        for bi, nf in enumerate(notes):
            npos = s_pos + int(bi * beat_sec * SR)
            ndur = min(beat_sec * 2.4, (n_samples - npos) / float(SR))
            if ndur <= 0.05:
                continue
            nt = np.linspace(0.0, ndur, int(ndur * SR), dtype=np.float32)
            # Slowed+reverb mellow bell tone
            bell = (
                np.sin(2 * np.pi * nf * nt) * 0.56
                + np.sin(2 * np.pi * (nf * 2.001) * nt) * 0.16 * np.exp(-nt * 4.5)
            ) * np.exp(-nt * 1.9) * np.minimum(1.0, nt / 0.025) * 0.20
            end_n = min(n_samples, npos + len(bell))
            pan_l = 0.72 if bi % 2 == 0 else 1.08
            pan_r = 1.08 if bi % 2 == 0 else 0.72
            left[npos:end_n] += bell[: end_n - npos] * pan_l
            right[npos:end_n] += bell[: end_n - npos] * pan_r

    # Soft muffled deep heartbeat kick after drop_time (beats 1 & 2.5)
    k_dur = 0.26
    kt = np.linspace(0.0, k_dur, int(SR * k_dur), dtype=np.float32)
    k_phase = 2 * np.pi * (42.0 * kt + (68.0 / 18.0) * (1.0 - np.exp(-18.0 * kt)))
    soft_kick = np.sin(k_phase) * np.exp(-kt * 11.0) * 0.42
    n_beats = int(total_dur / beat_sec)
    for b in range(n_beats):
        bt = b * beat_sec
        if bt < drop_time - 0.05:
            continue
        if b % 4 in (0, 2):
            pos = int(bt * SR)
            end_k = min(n_samples, pos + len(soft_kick))
            gain = 1.0 if b % 4 == 0 else 0.65
            left[pos:end_k] += soft_kick[: end_k - pos] * gain
            right[pos:end_k] += soft_kick[: end_k - pos] * gain

    # Lush multi-tap stereo reverb haze (key signature of TikTok slowed+reverb Core!)
    wet_l = np.copy(left)
    wet_r = np.copy(right)
    taps = [(0.053, 0.34, True), (0.117, 0.28, False), (0.203, 0.22, True), (0.319, 0.16, False)]
    for d_sec, decay, cross in taps:
        d_samp = int(d_sec * SR)
        if d_samp < n_samples:
            if cross:
                wet_l[d_samp:] += right[:-d_samp] * decay
                wet_r[d_samp:] += left[:-d_samp] * decay
            else:
                wet_l[d_samp:] += left[:-d_samp] * decay
                wet_r[d_samp:] += right[:-d_samp] * decay

    # Subtle warm vinyl air noise
    vinyl = rng.normal(0.0, 0.0045, n_samples).astype(np.float32)
    left = wet_l * 0.72 + vinyl
    right = wet_r * 0.72 + vinyl

    fade_in = np.minimum(1.0, t / 0.25)
    fade_out = np.where(t > duration_sec - 1.1, np.maximum(0.0, (duration_sec - t) / 1.1), 1.0)
    env_m = (fade_in * fade_out).astype(np.float32)
    left = np.tanh(left * 1.1) * env_m * 0.88
    right = np.tanh(right * 1.1) * env_m * 0.88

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
) -> Tuple[Optional[Path], float, float]:
    """
    Returns (music_path, bpm, audio_start_offset_sec).
    """
    if music_style == "none":
        default_bpm = 128.0 if vibe == "hard_edit" else (78.0 if vibe == "nostalgie_core" else 118.0)
        return None, default_bpm, 0.0

    if music_style == "custom_core":
        custom = get_custom_core_audio_path()
        if custom is not None:
            bpm, drop_off = detect_bpm_and_drop(custom, work_dir)
            return custom, bpm, drop_off
        # Fallback to slowed_reverb if user selected custom without uploading yet
        music_style = "slowed_reverb" if vibe == "nostalgie_core" else "phonk_drive"

    out_wav = work_dir / "core_bgm.wav"
    if music_style == "slowed_reverb":
        wav, bpm = synthesize_slowed_reverb_core_music(
            duration_sec=duration_sec,
            output_wav=out_wav,
            drop_time=drop_time,
        )
        return wav, bpm, 0.0

    preset: MusicPreset = music_style  # phonk_drive | luxury_trap | suspense_story | lofi_podcast
    bpm_map = {
        "phonk_drive": 134.0,
        "luxury_trap": 122.0,
        "suspense_story": 92.0,
        "lofi_podcast": 84.0,
    }
    bgm = prepare_background_music(
        preset=preset,
        duration_sec=duration_sec,
        add_sfx_hook=False,
        output_wav=out_wav,
    )
    if bgm and bgm.suffix.lower() in (".mp3", ".m4a"):
        bpm, drop_off = detect_bpm_and_drop(bgm, work_dir)
        return bgm, bpm, drop_off
    return bgm, bpm_map.get(preset, 120.0), 0.0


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
    # Clean common YouTube noise like "(OFFICIEL)", "[HD]", "| LEGEND"
    clean = re.sub(r"[\(\[][^\)\]]*[\)\]]", "", raw).strip()
    clean = re.sub(r"\s*[-|•].*$", "", clean).strip() or raw[:32]
    clean = clean[:34].strip()
    if vibe == "nostalgie_core":
        return f"{clean.lower()} core 🥀"
    if vibe == "funny_core":
        return f"{clean.lower()} moments cultes 💀"
    if vibe == "dark_street":
        return f"{clean.upper()} • ÉDIT"
    return f"{clean.upper()} 🔥"


def _scan_audio_energy_peaks(
    video_path: Path,
    video_dur: float,
    count: int,
    shot_len: float,
    work_dir: Path,
) -> List[float]:
    """
    Fast local audio-energy peak finder on already-cached videos when captions are missing,
    picking lively speech/laugh/hype moments evenly spread across [6%..94%] of the video!
    """
    usable_start = min(max(8.0, video_dur * 0.06), max(0.0, video_dur - shot_len - 2.0))
    usable_end = max(usable_start + shot_len + 1.0, video_dur * 0.94 - shot_len)
    if usable_end <= usable_start + 2.0 or count <= 0:
        return [0.0]

    # Divide video into `count` distinct chapters so shots NEVER cluster in one place!
    zone_span = (usable_end - usable_start) / float(count)
    fallback_starts = [
        round(usable_start + (i + 0.35) * zone_span, 2) for i in range(count)
    ]

    if not video_path.exists() or video_dur > 5400.0:
        return fallback_starts

    ffmpeg_bin = resolve_ffmpeg_bin()
    env_wav = work_dir / f"energy_{video_path.stem[:8]}.wav"
    try:
        # Ultra-lightweight 2000Hz mono extraction (~4 KB/sec -> 1-hour podcast = only 14 MB, <1.5s!)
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

        # 1-second RMS energy curve
        rms_1s = np.sqrt(np.mean(samples[: sec_len * sr].reshape(sec_len, sr) ** 2, axis=1) + 1e-8)
        picks: List[float] = []
        for i in range(count):
            z0 = int(max(0, usable_start + i * zone_span))
            z1 = int(min(sec_len - max(3, int(shot_len) + 1), usable_start + (i + 1) * zone_span))
            if z1 <= z0 + 2:
                picks.append(fallback_starts[i])
                continue
            # Pick highest-energy talking/laughing peak inside this chapter!
            local = rms_1s[z0:z1]
            best_rel = int(np.argmax(local))
            # Start 0.8s before the peak so the lead-in to the laugh/punchline is captured!
            picks.append(round(max(float(z0), float(z0 + best_rel - 0.8)), 2))
        return picks
    except Exception:
        return fallback_starts
    finally:
        env_wav.unlink(missing_ok=True)


def _score_frame_visual_interest(video_path: Path, timestamp_sec: float) -> float:
    """
    Fast OpenCV visual-interest scorer (~35ms): skips dark/black intro frames and
    strongly rewards frames where a real person/face (e.g. Maes!) is clearly visible.
    """
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return 0.0
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, timestamp_sec * 1000.0))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return -10.0

        small = cv2.resize(frame, (320, 180))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        mean_lum = float(np.mean(gray))
        std_contrast = float(np.std(gray))
        if mean_lum < 16.0 or std_contrast < 12.0:
            return -5.0  # Black fade / title card

        score = min(35.0, std_contrast * 0.55) + (12.0 if 35.0 <= mean_lum <= 210.0 else 0.0)

        # Bonus if YuNet detects a prominent human face on screen (avoids empty mountain B-roll!)
        model_path = Path(__file__).resolve().parent.parent / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
        if model_path.exists() and hasattr(cv2, "FaceDetectorYN"):
            det = cv2.FaceDetectorYN.create(str(model_path), "", (320, 180), 0.55, 0.3, 5)
            _, faces = det.detect(small)
            if faces is not None and len(faces) > 0:
                best_area = max(float(f[2] * f[3]) for f in faces)
                score += 60.0 + min(30.0, (best_area / (320.0 * 180.0)) * 400.0)
        return score
    except Exception:
        return 0.0


def _pick_visual_hero_starts(
    video_path: Optional[Path],
    video_dur: float,
    count: int,
    shot_len: float,
    work_dir: Path,
    exclude_starts: Optional[List[float]] = None,
) -> List[float]:
    """
    Picks `count` distinct lively moments spread across [10%..90%] of a video.
    Combines audio energy peaks + fast OpenCV face/contrast visual scoring so shots
    prefer Maes/the subject on screen over black fades or empty scenery!
    """
    if count <= 0:
        return []
    excl = exclude_starts or []
    u0 = min(max(8.0, video_dur * 0.10), max(0.0, video_dur - shot_len - 2.0))
    u1 = max(u0 + shot_len + 1.0, video_dur * 0.90 - shot_len)
    if u1 <= u0 + 1.0:
        return [round(max(0.0, u0), 2)] * count

    # Start with audio energy candidates if cached locally
    if video_path is not None and video_path.exists():
        base_picks = _scan_audio_energy_peaks(video_path, video_dur, count, shot_len, work_dir)
    else:
        zone = (u1 - u0) / float(count)
        base_picks = [round(u0 + (i + 0.45) * zone, 2) for i in range(count)]

    # Refine each zone with visual face/contrast scoring if local file is available
    zone = (u1 - u0) / float(count)
    refined: List[float] = []
    for i in range(count):
        z_lo = u0 + i * zone
        z_hi = min(u1, u0 + (i + 1) * zone)
        candidates = [
            base_picks[i] if i < len(base_picks) else (z_lo + z_hi) * 0.5,
            z_lo + (z_hi - z_lo) * 0.28,
            z_lo + (z_hi - z_lo) * 0.72,
        ]
        # Filter out candidates too close to already chosen timestamps
        valid_cands = [
            max(0.0, min(max(0.0, video_dur - shot_len - 0.5), c))
            for c in candidates
            if all(abs(c - ex) >= 4.5 for ex in excl + refined)
        ] or [max(0.0, min(max(0.0, video_dur - shot_len - 0.5), candidates[0]))]

        if video_path is not None and video_path.exists():
            best_c = max(valid_cands, key=lambda ts: _score_frame_visual_interest(video_path, ts + 0.5))
        else:
            best_c = valid_cands[0]
        refined.append(round(best_c, 2))
    return refined


def select_core_moments(
    sources: List[Dict[str, Any]],
    vibe: CoreVibe,
    clip_count: int,
    target_duration: int,
    custom_title: str,
    work_dir: Path,
) -> Dict[str, Any]:
    """
    Selects `clip_count` iconic micro-moments STRICTLY BALANCED across ALL 1..4 YouTube
    episodes/videos (e.g., 3 videos × 3 clips = 9 cuts interleaved S0->S1->S2->S0->S1->S2!).
    """
    vibe_briefs = {
        "nostalgie_core": (
            "Style TIKTOK CORE / NOSTALGIE (ex: 'Maes Core 🥀', 'La Réelle Vie Core', 'Hopecore'). "
            "Choisis des moments VRAIS, authentiques, touchants, drôles ou iconiques (rires sincères, phrases vraies sur la vie/la rue/les proches, confidences, moments spontanés). "
            "Le moment #1 (intro_quote) doit être LA phrase ou le moment culte le plus fort (3 à 4s) pour accrocher immédiatement."
        ),
        "hard_edit": (
            "Style HARD EDIT TIKTOK / BEAT-DROP / VELOCITY (ex: 'MAES EDIT 🔥', 'SIGMA / RAP EDIT'). "
            "Le moment #1 (intro_quote, 2.8 à 3.5s) doit être une punchline froide, intense ou culte avant le BEAT DROP. "
            "Les moments suivants (1.3 à 2.4s chacun) doivent être des moments de pur charisme, punchlines sèches, réactions fortes, regards ou énergie maximale."
        ),
        "funny_core": (
            "Style FUNNY CORE / MOMENTS CULTES (ex: 'Maes Funny Core 💀', 'Best-Of Drôle'). "
            "Choisis les passages les PLUS DRÔLES, spontanés, absurdes, taquins, fous rires, vannes et réactions cultes ! "
            "Chaque extrait (2.2 à 3.8s) doit contenir une blague, une réaction drôle ou une réplique mémorable."
        ),
        "dark_street": (
            "Style STREET / DARK RAP CINÉMA (ex: 'Sevran / Réelle Vie / PNL Mood'). "
            "Choisis les moments les plus intenses, sérieux, bruts, cinématographiques, récits de vécu ou phrases lourdes de sens."
        ),
    }

    n_src = max(1, len(sources))
    # Strict guaranteed per-source quota (e.g. 3 links + 9 clips -> [3, 3, 3]; 3 links + 11 clips -> [4, 4, 3])
    quotas = [clip_count // n_src + (1 if i < clip_count % n_src else 0) for i in range(n_src)]

    gemini_key = os.getenv("GEMINI_API_KEY")
    source_titles = [str(s["meta"].get("title") or f"Vidéo {i+1}") for i, s in enumerate(sources)]

    # Build combined multi-source context — ALWAYS include EVERY source S0..Sk even if one has 0 captions!
    source_blocks: List[str] = []
    has_any_transcript = False
    max_per_src = max(4500, 22000 // n_src)
    for s_idx, src in enumerate(sources):
        segs: List[TranscriptSegment] = src["segments"]
        dur = float(src["meta"].get("duration") or 600.0)
        lines: List[str] = []
        chars = 0
        non_empty = [sg for sg in segs if sg.text.strip()]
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
                f"=== SOURCE S{s_idx} (QUOTA EXACT : {quotas[s_idx]} plans) : \"{source_titles[s_idx]}\" (durée {dur:.0f}s) ===\n"
                + "\n".join(lines)
            )
        else:
            source_blocks.append(
                f"=== SOURCE S{s_idx} (QUOTA EXACT : {quotas[s_idx]} plans) : \"{source_titles[s_idx]}\" (durée {dur:.0f}s) ===\n"
                f"[Pas de sous-titres YouTube : sélectionne EXACTEMENT {quotas[s_idx]} timestamps visuels répartis entre {min(15.0, dur * 0.12):.0f}s et {max(20.0, dur * 0.88):.0f}s avec source_idx={s_idx}]"
            )

    ai_result: Optional[Dict[str, Any]] = None
    if gemini_key and (has_any_transcript or n_src >= 1):
        avg_shot = max(1.6, min(3.8, target_duration / float(max(5, clip_count))))
        quota_summary = ", ".join(f"source_idx={i}: {q} plans" for i, q in enumerate(quotas))
        prompt = f"""Tu es un monteur TikTok d'élite spécialisé dans les montages "Edit / Core" viraux en France (ex: Maes Core, La Réelle Vie de Maes Core, Kaaris Core, Hard Edit Rap).

OBJECTIF : Créer UN SEUL montage compilation ultra-addictif de {clip_count} micro-scènes (durée totale cible ~{target_duration}s, soit ~{avg_shot:.1f}s par plan) en mélangeant TOUTES LES {n_src} SOURCES ci-dessous !

DIRECTION ARTISTIQUE :
{vibe_briefs[vibe]}

RÈGLES OBLIGATOIRES (NE JAMAIS ENFREINDRE) :
1. RÉPARTITION STRICTE PAR SOURCE : {quota_summary}. Tu DOIS absolument piocher dans CHAQUE source S0..S{n_src - 1} ! Il est STRICTEMENT INTERDIT de tout prendre dans la première vidéo.
2. Chaque moment doit avoir `end_time - start_time` entre {max(1.5, avg_shot - 0.8):.1f}s et {min(4.6, avg_shot + 1.0):.1f}s, et `end_time` strictement inférieur à la durée de sa source.
3. Répartis les timestamps du début à la fin de chaque vidéo (évite les 8 premières et 8 dernières secondes d'intro/outro).
4. Le moment #0 est l'INTRO QUOTE (la phrase ou scène la plus culte qui accroche dès 0:00).
5. Propose un titre Core ultra-authentique, une légende TikTok virale et 6 hashtags ciblés.

Retourne UNIQUEMENT un objet JSON valide :
{{
  "core_title": "titre esthétique court (3-6 mots)",
  "title": "Titre complet pour la galerie",
  "caption_text": "Légende TikTok virale courte avec question",
  "hashtags": ["#maes", "#maescore", "#edit", "#core", "#pourtoi", "#fyp"],
  "viral_score": 96,
  "reason": "Pourquoi cet edit/core multi-vidéos va exploser les Pour Toi",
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

    # HARD PER-SOURCE BUCKET ENFORCEMENT (Guarantees EVERY pasted YouTube link gets its exact quota!)
    buckets: List[List[Dict[str, Any]]] = [[] for _ in range(n_src)]
    if ai_result and isinstance(ai_result.get("moments"), list):
        for idx, item in enumerate(ai_result["moments"]):
            try:
                s_idx = max(0, min(n_src - 1, int(item.get("source_idx", 0))))
                if len(buckets[s_idx]) >= quotas[s_idx]:
                    continue  # Never let S0 steal slots from S1, S2, S3!
                src_dur = float(sources[s_idx]["meta"].get("duration") or 600.0)
                st = max(0.0, float(item.get("start_time", 0.0)))
                en = float(item.get("end_time", st + 2.8))
                if st >= src_dur - 3.5:
                    continue
                en = min(src_dur - 0.3, max(st + 1.4, en))
                if en - st > 5.0:
                    en = st + 4.2
                if en - st < 1.2:
                    continue
                # Prevent near-duplicate timestamps in the same source
                if any(abs(m["start_time"] - st) < 5.0 for m in buckets[s_idx]):
                    continue
                buckets[s_idx].append(
                    {
                        "source_idx": s_idx,
                        "start_time": round(st, 2),
                        "end_time": round(en, 2),
                        "quote": str(item.get("quote") or "")[:90],
                        "role": "intro_quote" if (idx == 0 and s_idx == 0) else str(item.get("role") or "highlight"),
                    }
                )
            except Exception:
                continue

    # Fill ANY under-filled source bucket using visual face/contrast + audio peak scanning!
    shot_est = max(1.8, min(3.6, target_duration / float(max(5, clip_count))))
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
        for st in picks:
            st_c = max(0.0, min(max(0.0, src_dur - shot_est - 0.4), st))
            en_c = min(src_dur - 0.2, st_c + shot_est)
            if en_c - st_c < 1.2:
                continue
            buckets[s_idx].append(
                {
                    "source_idx": s_idx,
                    "start_time": round(st_c, 2),
                    "end_time": round(en_c, 2),
                    "quote": "",
                    "role": "highlight",
                }
            )

    # Sort each source's moments chronologically, keeping any intro_quote first in S0
    for s_idx in range(n_src):
        intro = [m for m in buckets[s_idx] if m.get("role") == "intro_quote"]
        rest = sorted([m for m in buckets[s_idx] if m.get("role") != "intro_quote"], key=lambda x: x["start_time"])
        buckets[s_idx] = intro + rest

    # ROUND-ROBIN INTERLEAVING (S0 -> S1 -> S2 -> S0 -> S1 -> S2...) so EVERY cut switches video!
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
        or f"Compilation dynamique {len(valid_moments)} plans synchronisés au rythme ({vibe})."
    )
    if n_src > 1:
        base_reason = f"Mix multi-vidéos ({counts_str} plans alternés) — {base_reason}"

    return {
        "core_title": core_title[:48],
        "title": gallery_title[:90],
        "caption_text": str(
            (ai_result or {}).get("caption_text")
            or f"{core_title} — quel moment te fume le plus ? 👇"
        ),
        "hashtags": list((ai_result or {}).get("hashtags") or vibe_tags[vibe])[:6],
        "viral_score": max(86, min(99, int((ai_result or {}).get("viral_score") or 95))),
        "reason": base_reason[:260],
        "moments": valid_moments,
        "source_counts": source_counts,
    }


def plan_beat_timeline(
    moments: List[Dict[str, Any]],
    vibe: CoreVibe,
    target_duration: int,
    bpm: float,
) -> Tuple[List[float], float]:
    """
    Snaps every micro-clip duration to exact musical beats of `bpm` so transitions
    land directly ON THE BEAT!
    Returns (shot_durations, beat_drop_time_sec).
    """
    n = len(moments)
    if n == 0:
        return [], 0.0

    beat_sec = 60.0 / max(65.0, min(160.0, bpm))
    # Shot 0 = Intro Quote leading directly into the BEAT DROP
    intro_beats = 4 if bpm < 95 else (6 if bpm < 120 else 8)
    intro_dur = max(2.6, min(4.4, round(intro_beats * beat_sec, 3)))

    if n == 1:
        return [intro_dur], intro_dur

    rem_dur = max(8.0, float(target_duration) - intro_dur)
    avg_rem = rem_dur / float(n - 1)

    if vibe in ("hard_edit", "dark_street"):
        # Snappy beat-synced edit rhythm (2 or 4 beats = ~1.1s-2.2s per cut!)
        base_beats = max(2, min(4, int(round(avg_rem / beat_sec))))
        if base_beats > 2 and base_beats % 2 == 1:
            base_beats -= 1
        durs = [min(3.5, intro_dur)]
        for i in range(1, n):
            b_cnt = base_beats if (i % 3 != 2 or base_beats <= 2) else max(2, base_beats - 2)
            d = max(1.15, min(2.45, round(b_cnt * beat_sec, 3)))
            durs.append(d)
        return durs, durs[0]

    # nostalgie_core / funny_core: expressive 1.9s-3.6s shots snapped to beats
    durs = [intro_dur]
    for i in range(1, n):
        m_want = float(moments[i]["end_time"]) - float(moments[i]["start_time"])
        blended = (m_want * 0.4 + avg_rem * 0.6)
        b_cnt = max(2, int(round(blended / beat_sec)))
        d = max(1.8, min(3.8, round(b_cnt * beat_sec, 3)))
        durs.append(d)
    return durs, intro_dur


def _color_grade_filter(color_grade: CoreColorGrade, vibe: CoreVibe) -> str:
    effective = color_grade
    if effective == "auto":
        effective = {
            "nostalgie_core": "nostalgie_35mm",
            "hard_edit": "dark_cinema",
            "funny_core": "clean_vibrant",
            "dark_street": "dark_cinema",
        }[vibe]

    if effective == "nostalgie_35mm":
        return (
            "eq=contrast=1.08:brightness=-0.02:saturation=0.90:gamma=1.04,"
            "colorbalance=rs=0.05:gs=0.01:bs=-0.05:rm=0.03:bm=-0.03,"
            "vignette=PI/4.6,noise=alls=6:allf=t+u"
        )
    if effective == "dark_cinema":
        return (
            "eq=contrast=1.18:brightness=-0.05:saturation=0.76:gamma=0.95,"
            "colorbalance=rs=-0.04:gs=0.01:bs=0.06:rh=0.02:bh=-0.03,"
            "unsharp=5:5:0.55,vignette=PI/4.0"
        )
    if effective == "vhs_retro":
        return (
            "eq=contrast=1.06:brightness=0.01:saturation=0.80:gamma=1.08,"
            "colorbalance=rs=0.07:gs=-0.02:bs=0.04,"
            "vignette=PI/3.8,noise=alls=10:allf=t+u"
        )
    return "eq=contrast=1.07:saturation=1.12,unsharp=5:5:0.35"


def _render_core_title_png(
    core_title: str,
    vibe: CoreVibe,
    out_w: int,
    out_h: int,
    out_png: Path,
) -> Path:
    """
    Renders a crisp, aesthetic TikTok Core / Edit title overlay PNG with transparent bg:
    - nostalgie_core: clean lowercase aesthetic white centered title + subtle cinema subline
    - hard_edit / dark_street: bold wide-tracked cinema title with subtle neon/silver accent rule
    - funny_core: punchy clean TikTok header pill
    """
    img = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font_path = _find_bold_font_path()
    scale = out_w / 1080.0

    def load_font(sz: int):
        s = max(16, int(round(sz * scale)))
        if font_path:
            try:
                return ImageFont.truetype(font_path, s)
            except Exception:
                pass
        return ImageFont.load_default()

    # Strip emojis that standard macOS Arial Bold cannot glyph-render cleanly (keep French accents!)
    clean_text = re.sub(r"[\U00010000-\U0010ffff]", "", core_title).strip()
    if not clean_text:
        clean_text = core_title.strip()

    if vibe == "nostalgie_core":
        font_main = load_font(62)
        font_sub = load_font(26)
        display = clean_text.lower()
        lines = _wrap_text_lines(display, draw, font_main, int(out_w * 0.82), max_lines=2)
        y_center = int(out_h * 0.15)
        line_h = int(76 * scale)
        y = y_center - (len(lines) * line_h) // 2
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=font_main)
            tw = bb[2] - bb[0]
            x = (out_w - tw) // 2
            # Soft cinema drop shadow (multiple passes for smooth glow)
            for dx, dy, a in ((0, 5, 160), (0, 2, 210), (2, 3, 120), (-2, 3, 120)):
                draw.text((x + dx, y + dy), ln, font=font_main, fill=(0, 0, 0, a))
            draw.text((x, y), ln, font=font_main, fill=(255, 250, 244, 245))
            y += line_h
        # Delicate cinema tagline underneath
        sub = "•  m o m e n t s   v r a i s  •"
        sbb = draw.textbbox((0, 0), sub, font=font_sub)
        sx = (out_w - (sbb[2] - sbb[0])) // 2
        draw.text((sx, y + int(10 * scale) + 2), sub, font=font_sub, fill=(0, 0, 0, 175))
        draw.text((sx, y + int(10 * scale)), sub, font=font_sub, fill=(235, 226, 214, 205))

    elif vibe in ("hard_edit", "dark_street"):
        font_main = load_font(66)
        display = clean_text.upper()
        lines = _wrap_text_lines(display, draw, font_main, int(out_w * 0.84), max_lines=2)
        y_center = int(out_h * 0.15)
        line_h = int(80 * scale)
        y = y_center - (len(lines) * line_h) // 2
        for ln in lines:
            bb = draw.textbbox((0, 0), ln, font=font_main)
            tw = bb[2] - bb[0]
            x = (out_w - tw) // 2
            draw.text(
                (x, y),
                ln,
                font=font_main,
                fill=(255, 255, 255, 250),
                stroke_width=max(2, int(4 * scale)),
                stroke_fill=(0, 0, 0, 220),
            )
            y += line_h
        # Thin glowing cinema accent bar
        bar_w = int(220 * scale)
        bx0 = (out_w - bar_w) // 2
        by = y + int(12 * scale)
        accent = (37, 244, 238, 225) if vibe == "hard_edit" else (255, 255, 255, 190)
        draw.rounded_rectangle(
            (bx0, by, bx0 + bar_w, by + max(3, int(5 * scale))),
            radius=4,
            fill=accent,
        )

    else:  # funny_core
        font_main = load_font(54)
        lines = _wrap_text_lines(clean_text, draw, font_main, int(out_w * 0.78), max_lines=2)
        line_h = int(68 * scale)
        max_w = max((draw.textbbox((0, 0), ln, font=font_main)[2] for ln in lines), default=200)
        pad_x = int(34 * scale)
        pad_y = int(18 * scale)
        box_w = min(int(out_w * 0.88), max_w + pad_x * 2)
        box_h = len(lines) * line_h + pad_y * 2
        x0 = (out_w - box_w) // 2
        y0 = int(out_h * 0.16)
        draw.rounded_rectangle(
            (x0, y0, x0 + box_w, y0 + box_h),
            radius=int(24 * scale),
            fill=(255, 255, 255, 242),
            outline=(0, 0, 0, 45),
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
) -> Path:
    img = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font_path = _find_bold_font_path()
    sz = max(16, int(round(30 * (out_w / 1080.0))))
    font = ImageFont.truetype(font_path, sz) if font_path else ImageFont.load_default()
    txt = watermark_text.strip()
    bb = draw.textbbox((0, 0), txt, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x = (out_w - tw) // 2
    y = int(out_h * 0.925) - th // 2
    draw.text(
        (x, y),
        txt,
        font=font,
        fill=(255, 255, 255, 200),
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
    face_tracking: bool,
    out_w: int,
    out_h: int,
    out_v_mp4: Path,
    out_a_wav: Path,
) -> Tuple[Path, Path]:
    """
    Extracts & grades one 9:16 30fps micro-shot with YuNet face tracking + velocity/push-in
    motion + cinema LUT, and its exact-duration normalized stereo WAV dialogue track.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"

    real_dur = _probe_duration(src_video)
    safe_start = max(0.0, clip_start)
    if real_dur > 2.5 and safe_start + shot_dur > real_dur - 0.15:
        safe_start = max(0.0, real_dur - shot_dur - 0.15)
    safe_dur = max(1.0, shot_dur)

    # Smart OpenCV YuNet face center framing (keeps Maes / speaker dead-center on every cut!)
    face_crop_expr = None
    if face_tracking:
        try:
            from services.face_tracker import analyze_faces_for_clip

            ft = analyze_faces_for_clip(
                source_video=src_video,
                clip_start=safe_start,
                clip_end=safe_start + safe_dur,
                allow_auto_split=False,
            )
            if ft and ft.mode == "single_track":
                face_crop_expr = ft.crop_x_expr
        except Exception:
            face_crop_expr = None

    if face_crop_expr:
        base_crop = (
            f"crop='min(iw,trunc(ih*9/16/2)*2)':ih:'{face_crop_expr}':0,"
            f"scale={out_w}:{out_h}:flags=lanczos"
        )
    else:
        base_crop = f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}"

    # Signature motion per vibe
    if not low_mem:
        if vibe in ("hard_edit", "dark_street") and shot_idx > 0:
            # CapCut Velocity Beat-Snap Zoom Punch (1.13x -> 1.01x in first 0.25s on EVERY drop cut!)
            motion = (
                f",scale='trunc({out_w}*(1.01+0.12*exp(-t*10.5))/2)*2':"
                f"'trunc({out_h}*(1.01+0.12*exp(-t*10.5))/2)*2':eval=frame,"
                f"crop={out_w}:{out_h}"
            )
        elif vibe == "nostalgie_core":
            # Smooth dreamy continuous cinema push-in (1.00x -> 1.055x)
            motion = (
                f",scale='trunc({out_w}*(1.00+0.055*min(1,t/{safe_dur:.2f}))/2)*2':"
                f"'trunc({out_h}*(1.00+0.055*min(1,t/{safe_dur:.2f}))/2)*2':eval=frame,"
                f"crop={out_w}:{out_h}"
            )
        elif vibe == "funny_core" and shot_idx % 2 == 1:
            # Classic alternating CapCut 1.08x punch-in cut on funny beats
            motion = (
                f",scale={int(out_w * 1.08)}:{int(out_h * 1.08)}:flags=lanczos,"
                f"crop={out_w}:{out_h}"
            )
        else:
            motion = ""
    else:
        motion = ""

    grade = _color_grade_filter(color_grade, vibe)
    vf = f"{base_crop}{motion},{grade},fps=30,format=yuv420p"

    v_res = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{safe_start:.3f}",
            "-t",
            f"{safe_dur:.3f}",
            "-i",
            str(src_video),
            "-vf",
            vf,
            "-an",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "21",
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

    # Extract exact-length normalized stereo dialogue track (pad silence if shorter, silent track if no audio)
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
                f"afade=t=in:st=0:d=0.03,afade=t=out:st={max(0.05, safe_dur - 0.04):.3f}:d=0.04"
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
        # Guaranteed silent fallback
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
    Stitches all Edit/Core micro-shots with vibe-specific beat transitions while keeping
    100% locked timeline duration equal to sum(shot_durations):
    - Beat Drop (Shot 0 -> Shot 1): blinding white flash (`fadewhite`) on hard_edit/dark_street!
    - Subsequent beat cuts: crisp flash/zoom/smooth transitions (or snappy hard cuts on funny_core).
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"

    if len(shot_videos) == 1:
        shutil.copy2(shot_videos[0], out_mp4)
        return out_mp4, []

    if vibe == "hard_edit":
        palette = ["fadewhite", "zoomin", "fadewhite", "smoothleft", "fadewhite", "smoothright"] if beat_flash else ["zoomin", "smoothleft", "smoothright", "wipeleft"]
        td = 0.13
    elif vibe == "dark_street":
        palette = ["fadewhite", "fadeblack", "zoomin", "fadeblack"] if beat_flash else ["fadeblack", "zoomin", "fade"]
        td = 0.16
    elif vibe == "funny_core":
        palette = ["fade", "smoothleft", "fade", "smoothright"]
        td = 0.08
    else:  # nostalgie_core
        palette = ["fade", "dissolve", "fadeblack", "fade"]
        td = 0.18

    cmd = [ffmpeg_bin, "-y"]
    for p in shot_videos:
        cmd.extend(["-i", str(p)])

    filter_parts: List[str] = []
    for i, dur in enumerate(shot_durations):
        pad_extra = (td + 0.05) if i < len(shot_videos) - 1 else 0.0
        target_len = dur + pad_extra
        filter_parts.append(
            f"[{i}:v]fps=30,format=yuv420p,settb=AVTB,tpad=stop_mode=clone:stop_duration={pad_extra + 0.25:.3f},"
            f"trim=duration={target_len:.3f},setpts=PTS-STARTPTS[v{i}]"
        )

    cut_times: List[float] = []
    cum = 0.0
    prev = "v0"
    for i in range(1, len(shot_videos)):
        cum += shot_durations[i - 1]
        cut_times.append(round(cum, 3))
        if i == 1 and beat_flash and vibe in ("hard_edit", "dark_street"):
            tr_name = "fadewhite"
            cur_td = 0.20
        else:
            tr_name = palette[(i - 1) % len(palette)]
            cur_td = td
        out_lbl = f"xf{i}" if i < len(shot_videos) - 1 else "vout"
        filter_parts.append(
            f"[{prev}][v{i}]xfade=transition={tr_name}:duration={cur_td:.3f}:offset={cum:.3f}[{out_lbl}]"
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
            "21",
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ]
    )
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
    if res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 10000:
        return out_mp4, cut_times

    # Fallback via shared transitions utility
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
) -> Tuple[Path, Path, float]:
    """
    Full TikTok Edit / Core Renderer:
    - Prepares Beat-Synced Soundtrack (Slowed+Reverb Core / Phonk / Cloud Trap / Custom MP3 with real BPM detection!)
    - Snaps every micro-shot onto the musical beat grid
    - Renders each shot in 1080x1920 30fps with YuNet Face Tracking + Velocity Punch / Push-In + Cinema LUT
    - Stitches shots with Beat-Drop White Flash & xfade transitions
    - Mixes original voices + mastered music (core_blend / edit_drop / music_only) + riser/boom/whoosh SFX
    - Overlays Aesthetic Core Title Card + optional subtitles (remapped YT or local Whisper) + @clip.rd watermark
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    work_dir.mkdir(parents=True, exist_ok=True)
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)

    # 1. Estimate BPM first (or detect real BPM from user's uploaded MP3!)
    est_drop = 3.2
    bgm_path, bpm, bgm_offset = _prepare_core_music_track(
        music_style=music_style,
        vibe=vibe,
        duration_sec=float(target_duration) + 4.0,
        drop_time=est_drop,
        work_dir=work_dir,
    )

    # 2. Plan exact beat-synced shot durations!
    shot_durations, drop_time = plan_beat_timeline(
        moments=shot_specs,
        vibe=vibe,
        target_duration=target_duration,
        bpm=bpm,
    )
    total_dur = round(sum(shot_durations), 3)

    # Re-synthesize slowed_reverb locked to the exact planned drop_time & total_dur
    if music_style == "slowed_reverb" and bgm_path is not None:
        bgm_path, bpm = synthesize_slowed_reverb_core_music(
            duration_sec=total_dur + 0.5,
            output_wav=work_dir / "core_bgm.wav",
            drop_time=drop_time,
        )

    # 3. Render each 9:16 graded micro-shot + collect remapped subtitles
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
            face_tracking=face_tracking,
            out_w=out_w,
            out_h=out_h,
            out_v_mp4=v_out,
            out_a_wav=a_out,
        )
        shot_videos.append(v_out)
        shot_audios.append(a_out)

        # Remap subtitles for this shot into the compiled Core timeline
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

    # 4. Stitch video shots with Beat-Drop Flash + xfade transitions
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

    # 6. Optional local Whisper captions if YouTube captions were empty & user wants subtitles!
    if caption_style != "none" and audio_mix != "music_only" and len(stitched_subs) < 2:
        try:
            from services.transcriber import transcribe_clip_with_whisper

            w_segs = transcribe_clip_with_whisper(
                video_path=voice_track,
                work_dir=work_dir,
                time_offset=0.0,
                start_sec=0.0,
                duration_sec=min(120.0, total_dur),
                clip_tag="core_edit",
            )
            if w_segs:
                stitched_subs = w_segs
        except Exception:
            pass

    # 7. Master Audio Mix: Original Voices + Beat-Synced Music + Riser/Boom/Whoosh SFX!
    mixed_audio = work_dir / "core_master_audio.wav"
    m_vol = max(0.08, min(0.92, float(music_volume)))
    fade_out_st = max(0.5, total_dur - 1.0)

    if bgm_path is not None and bgm_path.exists():
        bgm_in_args: List[str] = []
        if bgm_offset > 0.1:
            bgm_in_args.extend(["-ss", f"{bgm_offset:.2f}"])
        bgm_in_args.extend(["-stream_loop", "-1", "-t", f"{total_dur + 0.5:.3f}", "-i", str(bgm_path)])

        if audio_mix == "music_only":
            af_graph = (
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"volume={max(m_vol, 0.72):.3f},afade=t=in:st=0:d=0.20,"
                f"afade=t=out:st={fade_out_st:.2f}:d=1.0,alimiter=limit=0.95[aout]"
            )
        elif audio_mix == "edit_drop":
            # Full clear voice during Intro Quote (0..drop_time), then drop original clip audio low so beat hits CLEAN & HARD!
            dt = max(1.0, drop_time)
            post_v = 0.14 if vibe in ("hard_edit", "dark_street") else 0.24
            af_graph = (
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"volume='if(lt(t,{dt:.3f}),1.08,{post_v:.2f})':eval=frame[v_shaped];"
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"volume='if(lt(t,{dt:.3f}),{max(0.18, m_vol * 0.50):.3f},{min(0.95, max(0.68, m_vol * 1.50)):.3f})':eval=frame,"
                f"afade=t=in:st=0:d=0.20,afade=t=out:st={fade_out_st:.2f}:d=1.0[bgm_shaped];"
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

    # Layer synced studio SFX (riser -> boom on BEAT DROP + crisp whoosh/pop on cuts!)
    sfx_events: List[Tuple[float, str, float]] = []
    if cut_times:
        first_drop = cut_times[0]
        if vibe in ("hard_edit", "dark_street"):
            if first_drop > 0.85:
                sfx_events.append((max(0.0, first_drop - 0.82), "riser", 0.50))
            sfx_events.append((max(0.0, first_drop - 0.04), "boom", 0.72))
            for ct in cut_times[1::2][:6]:
                sfx_events.append((max(0.0, ct - 0.12), "whoosh", 0.34))
        elif vibe == "funny_core":
            for ct in cut_times[:6]:
                sfx_events.append((max(0.0, ct - 0.05), "pop", 0.38))
        else:  # nostalgie_core
            sfx_events.append((max(0.0, first_drop - 0.14), "whoosh", 0.28))

    final_audio = work_dir / "core_audio_sfx.wav"
    if sfx_events:
        final_audio = mix_sfx_events_into_wav(mixed_audio, sfx_events, final_audio)
    else:
        final_audio = mixed_audio

    # 8. Build Aesthetic Core Title PNG + Subtitles + @clip.rd Watermark
    title_png: Optional[Path] = None
    if core_title.strip():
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
            )

    # 9. Final Master Composite (Video + Aesthetic Title + Subtitles + @clip.rd + Mastered Audio)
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
    if ass_path is not None:
        f_parts.append(f"[0:v]ass='{_escape_ffmpeg_path(ass_path)}'[v0]")
        last = "v0"
    else:
        last = "0:v"

    if cap_idx is not None:
        f_parts.append(f"[{cap_idx}:v]scale={out_w}:{out_h},fps=30[cap_v]")
        f_parts.append(f"[{last}][cap_v]overlay=0:0:shortest=1[v_cap]")
        last = "v_cap"

    if title_idx is not None:
        title_end = min(max(2.6, drop_time), 4.0)
        f_parts.append(
            f"[{title_idx}:v]format=rgba,fade=t=in:st=0.12:d=0.35:alpha=1,"
            f"fade=t=out:st={max(0.8, title_end - 0.45):.2f}:d=0.45:alpha=1[t_ov]"
        )
        f_parts.append(
            f"[{last}][t_ov]overlay=0:0:shortest=1:enable='between(t,0.10,{title_end + 0.15:.2f})'[v_title]"
        )
        last = "v_title"

    if wm_idx is not None:
        f_parts.append(f"[{last}][{wm_idx}:v]overlay=0:0:shortest=1[v_wm]")
        last = "v_wm"

    f_parts.append(f"[{last}]format=yuv420p[vout]")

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
            "22" if low_mem else "21",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(output_mp4),
        ]
    )

    try:
        fin_res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=240)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Le montage Edit / Core a dépassé le délai maximum (4 min).")
    if fin_res.returncode != 0 or not output_mp4.exists():
        raise RuntimeError(f"Erreur FFmpeg pendant le montage Edit / Core : {fin_res.stderr[-400:]}")

    # Extract crisp thumbnail right after the Beat Drop (Shot 1) or at 1.5s
    thumb_t = min(total_dur - 0.3, (drop_time + 0.55) if drop_time + 0.6 < total_dur else min(1.5, total_dur / 3.0))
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
            "3",
            str(output_thumb),
        ],
        capture_output=True,
        check=False,
        timeout=20,
    )

    return output_mp4, output_thumb, round(total_dur, 2)
