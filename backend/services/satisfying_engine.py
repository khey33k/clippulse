"""
ClipPulse V4 — Hypnotic Satisfying Ring-Breaker / Ball Escape Engine (@lecomparo style).
100% local, 0 €, vectorized NumPy polar mesh + OpenCV glow VFX + real audio-reactive bass pulses!
"""

import math
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2  # type: ignore
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from services.core_editor import (
    _find_editorial_font_path,
    analyze_music_beats,
    get_custom_core_audio_path,
    synthesize_hard_edit_beat,
    synthesize_slowed_reverb_core_music,
)
from services.editor import resolve_ffmpeg_bin
from services.music import SR, prepare_background_music
from services.youtube import download_youtube_audio, fetch_video_metadata

SATISFYING_PALETTES: Dict[str, List[Tuple[int, int, int]]] = {
    # BGR tuples for OpenCV / RGB converted carefully (stored here as RGB!)
    "lecomparo": [
        (236, 162, 46),   # Warm Gold / Amber
        (46, 206, 224),   # Electric Cyan
        (214, 64, 146),   # Neon Magenta
        (210, 218, 228),  # Crisp Silver White
    ],
    "cyber_pnl": [
        (37, 244, 238),   # TikTok Cyan
        (168, 85, 247),   # Neon Violet
        (254, 44, 85),    # TikTok Pink
        (224, 236, 255),  # Ice White
    ],
    "gold_ember": [
        (255, 196, 54),   # Bright Gold
        (255, 102, 42),   # Ember Orange
        (235, 45, 78),    # Crimson Flame
        (255, 242, 205),  # Warm Ivory
    ],
    "neon_emerald": [
        (36, 235, 152),   # Neon Emerald
        (38, 214, 242),   # Aqua Cyan
        (246, 196, 56),   # Warm Gold
        (216, 255, 238),  # Mint White
    ],
    "rainbow_prism": [
        (255, 72, 118),   # Pink-Red
        (255, 168, 42),   # Amber
        (74, 235, 134),   # Emerald
        (42, 212, 248),   # Cyan
        (158, 96, 255),   # Violet
        (238, 242, 250),  # White
    ],
    "obsidian_violet": [
        (192, 132, 252),  # Electric Lavender
        (244, 114, 182),  # Hot Rose
        (56, 189, 248),   # Sky Cyan
        (248, 250, 252),  # Pure Diamond
    ],
    "ice_crimson": [
        (254, 44, 85),    # TikTok Crimson
        (37, 244, 238),   # Ice Cyan
        (255, 255, 255),  # Pure White
        (255, 130, 67),   # Molten Coral
    ],
}


def _extract_audio_multiband(
    audio_path: Optional[Path],
    total_dur: float,
    fps: int,
    start_offset: float,
    work_dir: Path,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Extracts 4 synchronized per-frame [0..1.2] multi-band audio envelopes via windowed FFT
    so the ball, spiral rings, audio gate, sparks, and finale visually & physically play
    directly on the song's BASS, VOCALS (VOICE), HIGHS, and BEAT DROPS:
      - bass_env  (25–175 Hz)   : 808s, kicks, arena pump, bounce kicks
      - vocal_env (300–3200 Hz) : singer's voice & lead melody, glow/shred energy, wave modulation
      - high_env  (3200–9500 Hz): hi-hats, claps, vocal air, spark intensity & outer finale ring
      - beats     (0 or 1)      : punchy kick/drop onset frames
    """
    n_frames = max(1, int(round(total_dur * fps)))
    t_ax = np.linspace(0.0, total_dur, n_frames, dtype=np.float32)
    default_bass = (0.35 + 0.35 * np.abs(np.sin(t_ax * 3.8))).astype(np.float32)
    default_vocal = (0.30 + 0.35 * np.abs(np.sin(t_ax * 2.3 + 0.7))).astype(np.float32)
    default_high = (0.25 + 0.30 * np.abs(np.sin(t_ax * 6.2 + 1.4))).astype(np.float32)
    default_beats = np.zeros(n_frames, dtype=np.float32)
    default_beats[:: max(1, int(fps * 0.52))] = 1.0

    if audio_path is None or not audio_path.exists():
        return default_bass, default_vocal, default_high, default_beats

    ffmpeg_bin = resolve_ffmpeg_bin()
    env_wav = work_dir / "sat_env.wav"
    try:
        cmd = [ffmpeg_bin, "-y", "-stream_loop", "-1"]
        if start_offset > 0.05:
            cmd.extend(["-ss", f"{start_offset:.2f}"])
        cmd.extend(
            [
                "-i",
                str(audio_path),
                "-t",
                f"{total_dur + 0.5:.2f}",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "22050",
                "-f",
                "wav",
                str(env_wav),
            ]
        )
        res = subprocess.run(cmd, capture_output=True, check=False, timeout=25)
        if res.returncode != 0 or not env_wav.exists():
            return default_bass, default_vocal, default_high, default_beats

        with wave.open(str(env_wav), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if len(samples) < sr:
            return default_bass, default_vocal, default_high, default_beats

        # Windowed STFT aligned to every video frame (2048-sample Hann window -> ~10.7 Hz resolution!)
        win_len = 2048
        hann = np.hanning(win_len).astype(np.float32)
        freqs = np.fft.rfftfreq(win_len, d=1.0 / float(sr))
        m_bass = (freqs >= 25.0) & (freqs < 175.0)
        m_vocal = (freqs >= 300.0) & (freqs < 3200.0)
        m_high = (freqs >= 3200.0) & (freqs < 9500.0)

        spf = sr / float(fps)
        b_raw = np.zeros(n_frames, dtype=np.float32)
        v_raw = np.zeros(n_frames, dtype=np.float32)
        h_raw = np.zeros(n_frames, dtype=np.float32)
        n_s = len(samples)

        for fi in range(n_frames):
            center = int((fi + 0.5) * spf)
            i0 = center - win_len // 2
            i1 = i0 + win_len
            if i0 >= n_s:
                break
            buf = np.zeros(win_len, dtype=np.float32)
            s_a = max(0, i0)
            s_b = min(n_s, i1)
            if s_b > s_a:
                buf[s_a - i0 : s_b - i0] = samples[s_a:s_b]
            mag2 = np.abs(np.fft.rfft(buf * hann)) ** 2
            b_raw[fi] = float(np.sqrt(np.mean(mag2[m_bass]) + 1e-10))
            v_raw[fi] = float(np.sqrt(np.mean(mag2[m_vocal]) + 1e-10))
            h_raw[fi] = float(np.sqrt(np.mean(mag2[m_high]) + 1e-10))

        def _norm_smooth(arr: np.ndarray, decay: float) -> np.ndarray:
            p95 = float(np.percentile(arr, 95)) + 1e-6
            normed = np.clip(arr / p95, 0.0, 1.25).astype(np.float32)
            sm = np.copy(normed)
            for idx in range(1, len(sm)):
                if sm[idx] < sm[idx - 1]:
                    sm[idx] = sm[idx - 1] * decay + sm[idx] * (1.0 - decay)
                else:
                    sm[idx] = sm[idx - 1] * 0.25 + sm[idx] * 0.75
            return sm

        bass_env = _norm_smooth(b_raw, decay=0.78)
        vocal_env = _norm_smooth(v_raw, decay=0.72)
        high_env = _norm_smooth(h_raw, decay=0.65)

        # Detect strong local bass/kick + vocal transient beat hits
        combo_flux = np.maximum(0.0, np.diff(b_raw / (float(np.percentile(b_raw, 95)) + 1e-6), prepend=0.0))
        thr = float(np.mean(combo_flux) + 0.85 * np.std(combo_flux))
        beats = np.zeros(n_frames, dtype=np.float32)
        last_b = -999
        min_gap = max(5, int(fps * 0.30))
        for fi in range(1, n_frames - 1):
            if fi - last_b >= min_gap and combo_flux[fi] >= thr and combo_flux[fi] >= combo_flux[fi - 1]:
                beats[fi] = 1.0
                last_b = fi

        return bass_env, vocal_env, high_env, beats
    except Exception:
        return default_bass, default_vocal, default_high, default_beats
    finally:
        env_wav.unlink(missing_ok=True)


def _extract_audio_bass_envelope(
    audio_path: Optional[Path],
    total_dur: float,
    fps: int,
    start_offset: float,
    work_dir: Path,
) -> Tuple[np.ndarray, np.ndarray]:
    b, _, _, beats = _extract_audio_multiband(audio_path, total_dur, fps, start_offset, work_dir)
    return b, beats


def _synthesize_bounce_ticks_wav(
    duration_sec: float,
    tick_events: List[Tuple[float, float, int]],
    out_wav: Path,
) -> Path:
    """
    Synthesizes delicate, hypnotic ASMR crystal/marimba pentatonic bounce notes
    for ring breaks [(time_sec, intensity, note_idx), ...].
    """
    n_samples = int((duration_sec + 0.6) * SR)
    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)
    # Lush C-minor pentatonic scale across 2 octaves (always musical, never dissonant!)
    scale = [261.63, 311.13, 349.23, 392.00, 466.16, 523.25, 622.25, 698.46, 783.99, 932.33, 1046.50]

    # Limit density so it stays crisp and soothing (max ~14 ticks/sec)
    last_t = -1.0
    for ts, amp, n_idx in tick_events:
        if ts - last_t < 0.068 or ts < 0.0 or ts >= duration_sec:
            continue
        last_t = ts
        freq = scale[n_idx % len(scale)]
        dur = 0.14
        nt = np.linspace(0.0, dur, int(SR * dur), dtype=np.float32)
        tone = (
            np.sin(2.0 * np.pi * freq * nt) * 0.65
            + np.sin(2.0 * np.pi * (freq * 2.0) * nt) * 0.20 * np.exp(-nt * 22.0)
        ) * np.exp(-nt * 24.0) * np.minimum(1.0, nt / 0.004) * min(0.55, amp * 0.42)
        pos = int(ts * SR)
        end_p = min(n_samples, pos + len(tone))
        pan = 0.78 if (n_idx % 2 == 0) else 1.12
        left[pos:end_p] += tone[: end_p - pos] * pan
        right[pos:end_p] += tone[: end_p - pos] * (1.9 - pan)

    stereo = np.stack([np.clip(np.tanh(left), -0.95, 0.95), np.clip(np.tanh(right), -0.95, 0.95)], axis=1)
    pcm = (stereo * 32767.0).astype("<i2")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return out_wav


def _prerender_finale_overlay(
    width: int,
    height: int,
    reveal_symbol: str,
    reveal_text: str,
    accent_rgb: Tuple[int, int, int],
) -> np.ndarray:
    """
    Pre-renders a crisp, multi-layer glowing neon center symbol (e.g. '?' outline glow!)
    + wide-tracked glowing reveal text (e.g. "J'COMPRENDS PAS") as an RGBA numpy array!
    """
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scale = width / 720.0
    cx, cy = width // 2, height // 2

    sym = (reveal_symbol or "?").strip()[:10]
    sym_font_path = _find_editorial_font_path("rounded_bold")
    txt_font_path = _find_editorial_font_path("rounded_bold")

    # 1. Center Glowing Neon Symbol (Hollow neon outline style for single char like '?', crisp glow for words!)
    sym_size = int((178 if len(sym) <= 2 else (112 if len(sym) <= 5 else 78)) * scale)
    sym_font = ImageFont.truetype(sym_font_path, sym_size) if sym_font_path else ImageFont.load_default()

    # Render symbol alpha mask, compute neon outline + wide ambient glow!
    tmp = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    bb = td.textbbox((0, 0), sym, font=sym_font)
    sw, sh = bb[2] - bb[0], bb[3] - bb[1]
    sx = cx - sw // 2 - bb[0]
    sy = cy - sh // 2 - bb[1]

    # Outer warm halo bloom
    halo = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.text(
        (sx, sy),
        sym,
        font=sym_font,
        fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 235),
        stroke_width=max(4, int(10 * scale)),
        stroke_fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 235),
    )
    halo_wide = halo.filter(ImageFilter.GaussianBlur(radius=int(24 * scale)))
    halo_tight = halo.filter(ImageFilter.GaussianBlur(radius=int(8 * scale)))
    img = Image.alpha_composite(img, halo_wide)
    img = Image.alpha_composite(img, halo_tight)

    # Hollow glowing neon tube look for iconic '?' / single-char symbol!
    draw = ImageDraw.Draw(img)
    if len(sym) <= 2:
        draw.text(
            (sx, sy),
            sym,
            font=sym_font,
            fill=(int(accent_rgb[0] * 0.28), int(accent_rgb[1] * 0.22), int(accent_rgb[2] * 0.14), 215),
            stroke_width=max(3, int(6 * scale)),
            stroke_fill=(255, 224, 175, 255),
        )
    else:
        draw.text(
            (sx, sy),
            sym,
            font=sym_font,
            fill=(255, 245, 230, 255),
            stroke_width=max(2, int(4 * scale)),
            stroke_fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 255),
        )

    # 2. Wide-tracked glowing reveal text underneath the rings (e.g. "J'COMPRENDS PAS")
    clean_txt = re.sub(r"[\U00010000-\U0010ffff]", "", (reveal_text or "").strip()).upper()
    if clean_txt:
        txt_sz = int((26 if len(clean_txt) <= 22 else 21) * scale)
        txt_font = ImageFont.truetype(txt_font_path, txt_sz) if txt_font_path else ImageFont.load_default()
        letter_sp = int(5 * scale)
        word_sp = int(16 * scale)

        def measure_t(s: str) -> int:
            tot = 0
            for ch in s:
                if ch == " ":
                    tot += word_sp
                else:
                    b = draw.textbbox((0, 0), ch, font=txt_font)
                    tot += (b[2] - b[0]) + letter_sp
            return max(0, tot - letter_sp)

        y_txt = cy + int(228 * scale)
        tw = measure_t(clean_txt)
        tx0 = (width - tw) // 2

        txt_glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        tgd = ImageDraw.Draw(txt_glow)
        cx_p = tx0
        for ch in clean_txt:
            if ch == " ":
                cx_p += word_sp
                continue
            tgd.text((cx_p, y_txt), ch, font=txt_font, fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 230))
            b = draw.textbbox((0, 0), ch, font=txt_font)
            cx_p += (b[2] - b[0]) + letter_sp
        txt_glow = txt_glow.filter(ImageFilter.GaussianBlur(radius=int(8 * scale)))
        img = Image.alpha_composite(img, txt_glow)
        draw = ImageDraw.Draw(img)

        cx_p = tx0
        for ch in clean_txt:
            if ch == " ":
                cx_p += word_sp
                continue
            draw.text((cx_p, y_txt), ch, font=txt_font, fill=(255, 240, 222, 248))
            b = draw.textbbox((0, 0), ch, font=txt_font)
            cx_p += (b[2] - b[0]) + letter_sp

    return np.array(img, dtype=np.uint8)


def _prerender_counter_digits(scale: float) -> Tuple[Any, int]:
    from services.editor import _find_bold_font_path

    fp = _find_bold_font_path() or _find_editorial_font_path("rounded_bold")
    sz = max(28, int(round(68 * scale)))
    font = ImageFont.truetype(fp, sz) if fp else ImageFont.load_default()
    return font, sz


def _prerender_static_hud(
    width: int,
    height: int,
    hook_text: str,
    watermark_text: str,
) -> Optional[np.ndarray]:
    """Pre-renders optional subtle top hook & @clip.rd bottom watermark as RGBA."""
    if not hook_text.strip() and not watermark_text.strip():
        return None
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    scale = width / 720.0
    fp = _find_editorial_font_path("rounded_bold")

    if hook_text.strip():
        clean_h = re.sub(r"[\U00010000-\U0010ffff]", "", hook_text.strip()).upper()
        h_font = ImageFont.truetype(fp, max(18, int(30 * scale))) if fp else ImageFont.load_default()
        bb = draw.textbbox((0, 0), clean_h, font=h_font)
        tw = bb[2] - bb[0]
        hx = (width - tw) // 2
        hy = int(height * 0.115)
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.text((hx, hy), clean_h, font=h_font, fill=(255, 220, 160, 200))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=int(8 * scale)))
        img = Image.alpha_composite(img, glow)
        draw = ImageDraw.Draw(img)
        draw.text((hx, hy), clean_h, font=h_font, fill=(255, 255, 255, 240))

    if watermark_text.strip():
        wm_font = ImageFont.truetype(fp, max(14, int(21 * scale))) if fp else ImageFont.load_default()
        wm = watermark_text.strip()
        bb = draw.textbbox((0, 0), wm, font=wm_font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        wx = (width - tw) // 2
        wy = int(height * 0.928) - th // 2
        draw.text(
            (wx, wy),
            wm,
            font=wm_font,
            fill=(255, 255, 255, 195),
            stroke_width=2,
            stroke_fill=(0, 0, 0, 180),
        )

    return np.array(img, dtype=np.uint8)


def _alpha_blit_rgb(dst_rgb: np.ndarray, src_rgba: np.ndarray, alpha_mul: float = 1.0) -> None:
    """Fast in-place alpha composite of src_rgba onto uint8 dst_rgb."""
    if alpha_mul <= 0.01:
        return
    a = (src_rgba[:, :, 3:4].astype(np.float32) * (alpha_mul / 255.0))
    inv = 1.0 - a
    dst_rgb[:] = np.clip(dst_rgb.astype(np.float32) * inv + src_rgba[:, :, :3].astype(np.float32) * a, 0, 255).astype(np.uint8)


def _draw_zigzag_circle_rgb(
    frame: np.ndarray,
    cx: int,
    cy: int,
    radius: float,
    amp: float,
    freq: int,
    phase: float,
    color_rgb: Tuple[int, int, int],
    thickness: int = 2,
    alpha: float = 1.0,
) -> None:
    """Draws a crisp glowing zigzag neon wave ring (used in the audio-reactive finale!)."""
    if radius < 8 or alpha <= 0.02:
        return
    n_pts = max(180, freq * 6)
    angles = np.linspace(0.0, 2.0 * np.pi, n_pts, endpoint=False)
    # Sharp triangular zigzag wave matching @lecomparo's finale rings!
    tri = (2.0 / np.pi) * np.arcsin(np.sin(freq * angles + phase))
    rs = radius + amp * tri
    xs = np.round(cx + rs * np.cos(angles)).astype(np.int32)
    ys = np.round(cy + rs * np.sin(angles)).astype(np.int32)
    pts = np.stack([xs, ys], axis=1).reshape((-1, 1, 2))
    col = (
        int(min(255, color_rgb[0] * alpha)),
        int(min(255, color_rgb[1] * alpha)),
        int(min(255, color_rgb[2] * alpha)),
    )
    cv2.polylines(frame, [pts], isClosed=True, color=col, thickness=thickness, lineType=cv2.LINE_AA)


def _draw_open_ring_arc_rgb(
    frame: np.ndarray,
    cx: int,
    cy: int,
    radius: float,
    start_rad: float,
    end_rad: float,
    color_rgb: Tuple[int, int, int],
    thickness: int,
    zigzag_amp: float = 0.0,
    zigzag_freq: int = 72,
    zigzag_phase: float = 0.0,
    glow_halo: bool = False,
    draw_caps: bool = False,
    polygon_sides: int = 0,
    core_highlight: bool = False,
) -> None:
    """
    Draws a razor-sharp anti-aliased multi-layer neon tube arc (circular, zigzag, or polygon/hexagon!)
    from `start_rad` to `end_rad`, leaving the open gap crisp and clean:
    - 3-pass neon tube glow on active/inner arcs (wide ambient bloom + vivid body + hot specular core)
    - Supports `polygon_sides=6` for the Neon Hexagon variant!
    """
    span = end_rad - start_rad
    if radius < 8.0 or span <= 0.04:
        return
    r_int = int(round(radius))

    hot_core_col = (
        min(255, int(color_rgb[0] * 0.45 + 140)),
        min(255, int(color_rgb[1] * 0.45 + 140)),
        min(255, int(color_rgb[2] * 0.45 + 140)),
    )

    if polygon_sides >= 3:
        # Geometric Neon Polygon (e.g. Hexagon) sampled smoothly along the open arc
        n_pts = max(48, int(span * 42.0))
        angles = np.linspace(start_rad, end_rad, n_pts, dtype=np.float32)
        sector = (2.0 * np.pi) / float(polygon_sides)
        local_a = ((angles - zigzag_phase) % sector) - (sector * 0.5)
        poly_r = radius * math.cos(sector * 0.5) / np.maximum(0.35, np.cos(local_a))
        xs = np.round(cx + poly_r * np.cos(angles)).astype(np.int32)
        ys = np.round(cy + poly_r * np.sin(angles)).astype(np.int32)
        pts = np.stack([xs, ys], axis=1).reshape((-1, 1, 2))
        if glow_halo:
            wide_col = (int(color_rgb[0] * 0.22), int(color_rgb[1] * 0.22), int(color_rgb[2] * 0.22))
            mid_col = (int(color_rgb[0] * 0.44), int(color_rgb[1] * 0.44), int(color_rgb[2] * 0.44))
            cv2.polylines(frame, [pts], False, wide_col, max(thickness + 7, int(thickness * 3.4)), cv2.LINE_AA)
            cv2.polylines(frame, [pts], False, mid_col, max(thickness + 3, int(thickness * 2.0)), cv2.LINE_AA)
        cv2.polylines(frame, [pts], False, color_rgb, thickness, cv2.LINE_AA)
        if core_highlight:
            cv2.polylines(frame, [pts], False, hot_core_col, max(1, thickness // 2), cv2.LINE_AA)
        end_r0 = float(poly_r[0])
        end_r1 = float(poly_r[-1])
    elif zigzag_amp <= 0.12:
        deg0 = math.degrees(start_rad)
        deg1 = math.degrees(end_rad)
        if glow_halo:
            wide_col = (int(color_rgb[0] * 0.22), int(color_rgb[1] * 0.22), int(color_rgb[2] * 0.22))
            mid_col = (int(color_rgb[0] * 0.44), int(color_rgb[1] * 0.44), int(color_rgb[2] * 0.44))
            cv2.ellipse(frame, (cx, cy), (r_int, r_int), 0.0, deg0, deg1, wide_col, max(thickness + 8, int(thickness * 3.5)), cv2.LINE_AA)
            cv2.ellipse(frame, (cx, cy), (r_int, r_int), 0.0, deg0, deg1, mid_col, max(thickness + 3, int(thickness * 2.1)), cv2.LINE_AA)
        cv2.ellipse(frame, (cx, cy), (r_int, r_int), 0.0, deg0, deg1, color_rgb, thickness, cv2.LINE_AA)
        if core_highlight:
            cv2.ellipse(frame, (cx, cy), (r_int, r_int), 0.0, deg0, deg1, hot_core_col, max(1, thickness // 2), cv2.LINE_AA)
        end_r0 = radius
        end_r1 = radius
    else:
        n_pts = max(48, int(span * max(36.0, zigzag_freq * 0.72)))
        angles = np.linspace(start_rad, end_rad, n_pts, dtype=np.float32)
        tri = (2.0 / np.pi) * np.arcsin(np.sin(zigzag_freq * angles + zigzag_phase))
        rs = radius + zigzag_amp * tri
        xs = np.round(cx + rs * np.cos(angles)).astype(np.int32)
        ys = np.round(cy + rs * np.sin(angles)).astype(np.int32)
        pts = np.stack([xs, ys], axis=1).reshape((-1, 1, 2))
        if glow_halo:
            wide_col = (int(color_rgb[0] * 0.22), int(color_rgb[1] * 0.22), int(color_rgb[2] * 0.22))
            mid_col = (int(color_rgb[0] * 0.44), int(color_rgb[1] * 0.44), int(color_rgb[2] * 0.44))
            cv2.polylines(frame, [pts], False, wide_col, max(thickness + 6, int(thickness * 3.0)), cv2.LINE_AA)
            cv2.polylines(frame, [pts], False, mid_col, max(thickness + 2, int(thickness * 1.9)), cv2.LINE_AA)
        cv2.polylines(frame, [pts], False, color_rgb, thickness, cv2.LINE_AA)
        if core_highlight:
            cv2.polylines(frame, [pts], False, hot_core_col, max(1, thickness // 2), cv2.LINE_AA)
        end_r0 = float(rs[0])
        end_r1 = float(rs[-1])

    if draw_caps:
        cap_r = max(2, int(round(thickness * 0.82)))
        halo_cap_r = max(4, int(round(thickness * 1.8)))
        halo_cap_col = (int(color_rgb[0] * 0.35), int(color_rgb[1] * 0.35), int(color_rgb[2] * 0.35))
        cap_col = (
            min(255, int(color_rgb[0] * 0.55 + 115)),
            min(255, int(color_rgb[1] * 0.55 + 115)),
            min(255, int(color_rgb[2] * 0.55 + 115)),
        )
        for ang, er in ((start_rad, end_r0), (end_rad, end_r1)):
            px = int(round(cx + er * math.cos(ang)))
            py = int(round(cy + er * math.sin(ang)))
            cv2.circle(frame, (px, py), halo_cap_r, halo_cap_col, -1, cv2.LINE_AA)
            cv2.circle(frame, (px, py), cap_r, cap_col, -1, cv2.LINE_AA)


def _prepare_satisfying_audio(
    music_style: str,
    music_youtube_url: str,
    audio_start_sec: float,
    total_dur: float,
    work_dir: Path,
) -> Tuple[Optional[Path], float, str]:
    """
    Prepares the soundtrack for Satisfying Ring-Breaker and returns (audio_path, start_offset, detected_title).
    """
    detected_title = ""
    if music_style == "youtube_sound" and music_youtube_url.strip():
        try:
            meta = fetch_video_metadata(music_youtube_url.strip())
            detected_title = str(meta.get("title") or "").strip()
        except Exception:
            detected_title = ""
        try:
            yt_wav = work_dir / "sat_yt_music.wav"
            download_youtube_audio(music_youtube_url.strip(), yt_wav, max_seconds=180)
            if audio_start_sec >= 0.0:
                return yt_wav, float(audio_start_sec), detected_title
            # Auto-find the catchiest / drop section of the song!
            _, drop_peak, _ = analyze_music_beats(yt_wav, work_dir, vibe="nostalgie_core")
            auto_off = max(0.0, round(drop_peak - 3.5, 2)) if drop_peak > 5.0 else 0.0
            return yt_wav, auto_off, detected_title
        except Exception:
            music_style = "slowed_reverb"

    if music_style == "custom_core":
        custom = get_custom_core_audio_path()
        if custom is not None:
            off = max(0.0, float(audio_start_sec)) if audio_start_sec >= 0 else 0.0
            return custom, off, ""
        music_style = "slowed_reverb"

    if music_style == "none":
        return None, 0.0, ""

    out_wav = work_dir / "sat_bgm.wav"
    if music_style == "slowed_reverb":
        wav, _ = synthesize_slowed_reverb_core_music(total_dur + 0.8, out_wav, drop_time=3.0)
        return wav, 0.0, ""
    if music_style in ("phonk_drive", "luxury_trap"):
        wav, _ = synthesize_hard_edit_beat(total_dur + 0.8, out_wav, drop_time=3.0, style=music_style)
        return wav, 0.0, ""

    bgm = prepare_background_music(
        preset=music_style if music_style in ("suspense_story", "lofi_podcast") else "suspense_story",
        duration_sec=total_dur + 0.8,
        add_sfx_hook=False,
        output_wav=out_wav,
    )
    return bgm, 0.0, ""


def _clean_song_reveal_title(raw_title: str) -> str:
    """Extracts a clean short reveal title from a YouTube song title (e.g. 'PNL - J'comprends pas [Clip Officiel]' -> 'J'COMPRENDS PAS')."""
    if not raw_title.strip():
        return "DEVINE LE SON ?"
    clean = re.sub(r"[\(\[][^\)\]]*[\)\]]", "", raw_title).strip()
    if " - " in clean:
        parts = [p.strip() for p in clean.split(" - ") if p.strip()]
        if len(parts) >= 2:
            clean = parts[1]
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:28].upper() if clean else "DEVINE LE SON ?"


def _build_gated_satisfying_audio(
    bgm_path: Path,
    bgm_offset: float,
    total_dur: float,
    clarity_env: np.ndarray,
    fps: int,
    out_wav: Path,
    work_dir: Path,
    bounce_env: Optional[np.ndarray] = None,
    suspense_env: Optional[np.ndarray] = None,
) -> Path:
    """
    True Multi-Band Audio Gate Engine (@lecomparo 'Devine le son' — plays dynamically on
    BASS, VOICE, REVERB, SATURATION & BOUNCE IMPACTS!):
    - Splits the mastered song into 3 phase-aligned 44.1 kHz stereo stems:
        1. `clean_st`     : Full-spectrum HD crystal-clear voice + tight bass + highs
        2. `bass_sat_st`  : Boosted saturated sub/kick bass (25–220 Hz, warm analog overdrive)
        3. `vocal_muf_st` : Submerged/muffled cave-reverb voice (210–1150 Hz + airy echo)
    - Trapped on solid rings (`clarity == 0`): heavy saturated bass thumping + distant
      muffled/reverbed voice, with EVERY solid bounce punching a dynamic bass & vocal flare!
    - Inside an open hole (`clarity == 1`): snaps WIDE OPEN (25 ms) into 100% crystal-clear
      dry HD voice + clean bass + sparkling hi-hats!
    - Pre-finale suspense (`suspense == 1`, last ~30 rings): ducks bass into ethereal
      underwater echoing voice right before smashing 0 into full HD drop!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    clean_wav = work_dir / "sat_clean.wav"
    bass_wav = work_dir / "sat_bass.wav"
    vocal_wav = work_dir / "sat_vocal_muf.wav"

    in_args: List[str] = ["-stream_loop", "-1"]
    if bgm_offset > 0.05:
        in_args.extend(["-ss", f"{bgm_offset:.2f}"])
    in_args.extend(["-i", str(bgm_path)])

    # 1. Crystal-clear mastered stereo stem (aresample=44100 AFTER loudnorm!)
    r_clean = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            *in_args,
            "-t",
            f"{total_dur + 0.15:.3f}",
            "-vn",
            "-af",
            f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo,atrim=0:{total_dur:.3f}",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            "-f",
            "wav",
            str(clean_wav),
        ],
        capture_output=True,
        check=False,
        timeout=45,
    )
    if r_clean.returncode != 0 or not clean_wav.exists():
        return bgm_path

    # 2. Heavy punchy bass stem (for warm saturated 808/kick thump while bouncing on solid walls!)
    r_bass = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-i",
            str(clean_wav),
            "-af",
            "highpass=f=32,lowpass=f=220,lowpass=f=240,aresample=44100,aformat=channel_layouts=stereo",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            "-f",
            "wav",
            str(bass_wav),
        ],
        capture_output=True,
        check=False,
        timeout=30,
    )

    # 3. Submerged / muffled cave-reverb voice stem (keeps voice dimly recognizable & atmospheric!)
    r_vocal = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-i",
            str(clean_wav),
            "-af",
            "highpass=f=200,lowpass=f=1120,lowpass=f=1220,aecho=0.82:0.76:46|92:0.32|0.20,aresample=44100,aformat=channel_layouts=stereo",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            "-f",
            "wav",
            str(vocal_wav),
        ],
        capture_output=True,
        check=False,
        timeout=30,
    )
    if r_bass.returncode != 0 or not bass_wav.exists() or r_vocal.returncode != 0 or not vocal_wav.exists():
        return clean_wav

    try:
        with wave.open(str(clean_wav), "rb") as wf:
            n_ch = wf.getnchannels()
            sr = wf.getframerate()
            raw_c = wf.readframes(wf.getnframes())
        with wave.open(str(bass_wav), "rb") as wf:
            raw_b = wf.readframes(wf.getnframes())
        with wave.open(str(vocal_wav), "rb") as wf:
            raw_v = wf.readframes(wf.getnframes())

        c_arr = np.frombuffer(raw_c, dtype="<i2").astype(np.float32) / 32768.0
        b_arr = np.frombuffer(raw_b, dtype="<i2").astype(np.float32) / 32768.0
        v_arr = np.frombuffer(raw_v, dtype="<i2").astype(np.float32) / 32768.0
        n_samp = min(len(c_arr), len(b_arr), len(v_arr)) // max(1, n_ch)
        if n_samp < sr:
            return clean_wav

        c_st = c_arr[: n_samp * n_ch].reshape(n_samp, n_ch)
        b_st = b_arr[: n_samp * n_ch].reshape(n_samp, n_ch)
        v_st = v_arr[: n_samp * n_ch].reshape(n_samp, n_ch)

        # Warm analog saturated bass + softly saturated submerged voice!
        bass_sat = np.tanh(b_st * 3.8) * 0.36
        vocal_muf = np.tanh(v_st * 2.1) * 0.44

        n_f = len(clarity_env)
        # FPS-independent silky audio crossfade: 55ms crisp open on hole entry, 150ms smooth close on solid wall
        dt_f = 1.0 / float(max(1, fps))
        alpha_open = 1.0 - math.exp(-dt_f / 0.055)
        alpha_close = 1.0 - math.exp(-dt_f / 0.150)
        smooth_c = np.zeros(n_f, dtype=np.float32)
        cur_c = float(clarity_env[0]) if n_f > 0 else 0.0
        for fi in range(n_f):
            tgt = float(clarity_env[fi])
            cur_c += (tgt - cur_c) * (alpha_open if tgt > cur_c else alpha_close)
            smooth_c[fi] = cur_c

        # Smooth bounce punch envelope (FPS-independent ~110ms decay)
        b_decay = math.exp(-dt_f / 0.110)
        smooth_b = np.zeros(n_f, dtype=np.float32)
        if bounce_env is not None and len(bounce_env) >= n_f:
            cur_b = 0.0
            for fi in range(n_f):
                val = float(bounce_env[fi])
                cur_b = val if val > cur_b else cur_b * b_decay
                smooth_b[fi] = min(1.0, cur_b)

        # Smooth pre-finale suspense veil
        s_alpha = 1.0 - math.exp(-dt_f / 0.180)
        smooth_s = np.zeros(n_f, dtype=np.float32)
        if suspense_env is not None and len(suspense_env) >= n_f:
            cur_s = 0.0
            for fi in range(n_f):
                tgt_s = float(suspense_env[fi])
                cur_s += (tgt_s - cur_s) * s_alpha
                smooth_s[fi] = cur_s

        frame_times = np.arange(n_f, dtype=np.float32) / float(fps)
        samp_times = np.arange(n_samp, dtype=np.float32) / float(sr)
        gate = np.interp(samp_times, frame_times, smooth_c).astype(np.float32)[:, None]
        bpunch = np.interp(samp_times, frame_times, smooth_b).astype(np.float32)[:, None]
        susp = np.interp(samp_times, frame_times, smooth_s).astype(np.float32)[:, None]

        # Trapped mix: booming saturated bass + echoing muffled voice; bounces flare BOTH dynamically!
        # Suspense pre-finale: pulls bass down into hypnotic underwater vocal echo right before 0!
        trapped_mix = (
            bass_sat * (0.76 + 0.34 * bpunch) * (1.0 - 0.58 * susp)
            + vocal_muf * (0.68 + 0.42 * bpunch + 0.20 * susp)
        )

        # Clear hole & Finale: 100% dry HD full-spectrum song (crisp vocals + punchy clean bass + highs!)
        mixed = trapped_mix * (1.0 - gate) + (c_st * 1.02) * gate

        # Clean fade-in & fade-out
        fade_in = np.minimum(1.0, samp_times / 0.10)
        fade_out = np.where(
            samp_times > (total_dur - 0.85),
            np.maximum(0.0, (total_dur - samp_times) / 0.85),
            1.0,
        )
        env = (fade_in * fade_out).astype(np.float32)[:, None]
        final = np.clip(np.tanh(mixed * 1.06) * env, -0.97, 0.97)
        pcm = (final * 32767.0).astype("<i2")

        out_wav.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(n_ch)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        return out_wav
    finally:
        clean_wav.unlink(missing_ok=True)
        bass_wav.unlink(missing_ok=True)
        vocal_wav.unlink(missing_ok=True)


def _draw_sparkle_star(
    frame: np.ndarray,
    cx: int,
    cy: int,
    radius: int,
    color_rgb: Tuple[int, int, int],
) -> None:
    """Draws a razor-sharp 4-point glowing sparkle star (✦ — @m0tionmusic signature!)."""
    if radius < 3:
        return
    r = radius
    ri = max(1, int(r * 0.24))
    pts = np.array(
        [
            [cx, cy - r],
            [cx + ri, cy - ri],
            [cx + r, cy],
            [cx + ri, cy + ri],
            [cx, cy + r],
            [cx - ri, cy + ri],
            [cx - r, cy],
            [cx - ri, cy - ri],
        ],
        dtype=np.int32,
    )
    cv2.fillPoly(frame, [pts], color_rgb, cv2.LINE_AA)
    cv2.circle(frame, (cx, cy), max(1, ri), (255, 255, 255), -1, cv2.LINE_AA)


def _draw_circular_equalizer(
    frame: np.ndarray,
    cx: int,
    cy: int,
    base_r: float,
    bar_count: int,
    bass: float,
    vocal: float,
    high: float,
    t: float,
    palette: List[Tuple[int, int, int]],
    alpha: float,
    scale: float,
    mono_white: bool = False,
) -> None:
    """Draws 72-96 radiating audio-reactive equalizer bars around the center circle (@ftuy151 / @takprofi!)."""
    if alpha <= 0.02:
        return
    thk = max(2, int(round((3.0 if not mono_white else 2.2) * scale)))
    for i in range(bar_count):
        ang = (2.0 * math.pi * i) / float(bar_count)
        # Symmetric left-right + multi-harmonic wave driven by real bass, vocal & high envelopes!
        sym = abs(math.cos(ang))
        w1 = 0.5 + 0.5 * math.sin(ang * 4.0 + t * 5.2)
        w2 = 0.5 + 0.5 * math.cos(ang * 9.0 - t * 7.8)
        w3 = 0.5 + 0.5 * math.sin(ang * 15.0 + t * 11.0)
        energy = (
            bass * (0.55 + 0.45 * sym) * (0.5 + 0.5 * w1)
            + vocal * (0.45 + 0.55 * w2)
            + high * (0.30 + 0.70 * w3)
        )
        bar_len = (16.0 + min(1.8, energy) * (88.0 if mono_white else 64.0)) * scale
        ca, sa = math.cos(ang), math.sin(ang)
        x0, y0 = int(cx + ca * base_r), int(cy + sa * base_r)
        x1, y1 = int(cx + ca * (base_r + bar_len)), int(cy + sa * (base_r + bar_len))
        if mono_white:
            v = min(255, int((228 + 27 * w2) * alpha))
            col = (v, v, min(255, int(v * 1.02)))
        else:
            p_pos = (i / float(bar_count) * len(palette) + t * 0.4) % len(palette)
            c0 = palette[int(p_pos) % len(palette)]
            c1 = palette[(int(p_pos) + 1) % len(palette)]
            fr = p_pos - math.floor(p_pos)
            col = (
                min(255, int((c0[0] * (1 - fr) + c1[0] * fr) * alpha)),
                min(255, int((c0[1] * (1 - fr) + c1[1] * fr) * alpha)),
                min(255, int((c0[2] * (1 - fr) + c1[2] * fr) * alpha)),
            )
        cv2.line(frame, (x0, y0), (x1, y1), col, thk, cv2.LINE_AA)


def _build_stem_unlocker_audio(
    bgm_path: Path,
    bgm_offset: float,
    total_dur: float,
    stage_env: np.ndarray,
    fps: int,
    out_wav: Path,
    work_dir: Path,
) -> Path:
    """
    Pack-07 @takprofi 5-Stage Progressive EQ Stem Unlocker Audio Pipeline:
      Stage 0 (VOIX ÉTOUFFÉE): muffled < 560 Hz
      Stage 1 (VOIX)         : crisp vocal band 260–3400 Hz
      Stage 2 (+ MÉLODIE)    : opens melodic mids/highs 190–6000 Hz
      Stage 3 (+ BASSE)      : adds warm sub-bass 32–6000 Hz
      Stage 4 (+ BATTERIE)   : opens crisp hi-hats & transients 32–12500 Hz
      Stage 5 (SON COMPLET)  : 100% dry full-spectrum mastered track!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    clean_wav = work_dir / "su_clean.wav"
    in_args: List[str] = ["-stream_loop", "-1"]
    if bgm_offset > 0.05:
        in_args.extend(["-ss", f"{bgm_offset:.2f}"])
    in_args.extend(["-i", str(bgm_path)])

    r0 = subprocess.run(
        [
            ffmpeg_bin, "-y", *in_args, "-t", f"{total_dur + 0.15:.3f}", "-vn",
            "-af", f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo,atrim=0:{total_dur:.3f}",
            "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", "-f", "wav", str(clean_wav),
        ],
        capture_output=True, check=False, timeout=45,
    )
    if r0.returncode != 0 or not clean_wav.exists():
        return bgm_path

    stage_filters = [
        "lowpass=f=560,lowpass=f=640,volume=0.82",
        "highpass=f=260,lowpass=f=3300,volume=0.92",
        "highpass=f=185,lowpass=f=6200,volume=0.96",
        "highpass=f=32,lowpass=f=6200,bass=g=2.5:f=80,volume=1.0",
        "highpass=f=32,lowpass=f=12500,bass=g=2.0:f=80,volume=1.02",
    ]
    stage_wavs: List[Path] = []
    try:
        for si, af in enumerate(stage_filters):
            sw = work_dir / f"su_s{si}.wav"
            subprocess.run(
                [ffmpeg_bin, "-y", "-i", str(clean_wav), "-af", f"{af},aresample=44100,aformat=channel_layouts=stereo",
                 "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", "-f", "wav", str(sw)],
                capture_output=True, check=True, timeout=25,
            )
            stage_wavs.append(sw)
        stage_wavs.append(clean_wav)

        arrays: List[np.ndarray] = []
        sr = 44100
        n_ch = 2
        for sw in stage_wavs:
            with wave.open(str(sw), "rb") as wf:
                sr = wf.getframerate()
                n_ch = wf.getnchannels()
                raw = wf.readframes(wf.getnframes())
            arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            arrays.append(arr)

        n_samp = min(len(a) for a in arrays) // max(1, n_ch)
        if n_samp < sr:
            return clean_wav
        stems = [a[: n_samp * n_ch].reshape(n_samp, n_ch) for a in arrays]

        # Smooth stage progression (~140ms crossfade on every ring unlock!)
        n_f = len(stage_env)
        dt_f = 1.0 / float(max(1, fps))
        alpha = 1.0 - math.exp(-dt_f / 0.140)
        sm_st = np.zeros(n_f, dtype=np.float32)
        cur = float(stage_env[0]) if n_f > 0 else 0.0
        for fi in range(n_f):
            cur += (float(stage_env[fi]) - cur) * alpha
            sm_st[fi] = cur

        f_times = np.arange(n_f, dtype=np.float32) / float(fps)
        s_times = np.arange(n_samp, dtype=np.float32) / float(sr)
        s_pos = np.clip(np.interp(s_times, f_times, sm_st), 0.0, 5.0).astype(np.float32)

        mixed = np.zeros((n_samp, n_ch), dtype=np.float32)
        for k in range(5):
            lo = np.floor(s_pos).astype(np.int32)
            frac = (s_pos - lo).astype(np.float32)[:, None]
            m = lo == k
            if np.any(m):
                mixed[m] = stems[k][m] * (1.0 - frac[m]) + stems[k + 1][m] * frac[m]
        m5 = s_pos >= 4.999
        if np.any(m5):
            mixed[m5] = stems[5][m5] * 1.06

        fade_in = np.minimum(1.0, s_times / 0.10)
        fade_out = np.where(s_times > (total_dur - 0.85), np.maximum(0.0, (total_dur - s_times) / 0.85), 1.0)
        final = np.clip(np.tanh(mixed * 1.04) * (fade_in * fade_out).astype(np.float32)[:, None], -0.97, 0.97)
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(n_ch)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes((final * 32767.0).astype("<i2").tobytes())
        return out_wav
    except Exception:
        return clean_wav
    finally:
        for sw in stage_wavs:
            sw.unlink(missing_ok=True)
        clean_wav.unlink(missing_ok=True)


def _render_stem_unlocker_video(
    *,
    target_duration: int,
    palette_name: str,
    hook_text: str,
    music_style: str,
    music_youtube_url: str,
    audio_start_sec: float,
    bounce_sfx: bool,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
) -> Tuple[Path, Path, float, str]:
    """
    Pack-07 @takprofi Viral 5-Ring Stem Unlocker (VOIX ÉTOUFFÉE 0/5 -> VOIX -> + MÉLODIE -> + BASSE -> + BATTERIE -> SON COMPLET 5/5)!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    work_dir.mkdir(parents=True, exist_ok=True)
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    fps = 30 if low_mem else 60
    total_dur = float(max(14, min(60, target_duration)))
    n_frames = int(round(total_dur * fps))
    W, H = (540, 960) if low_mem else (720, 1280)
    scale = W / 720.0
    cx, cy = W // 2, int(H * 0.54)

    bgm_path, bgm_offset, yt_title = _prepare_satisfying_audio(
        music_style=music_style,
        music_youtube_url=music_youtube_url,
        audio_start_sec=audio_start_sec,
        total_dur=total_dur,
        work_dir=work_dir,
    )
    eff_reveal = _clean_song_reveal_title(yt_title) if yt_title else "SON COMPLET 5/5"
    bass_env, vocal_env, high_env, _ = _extract_audio_multiband(bgm_path, total_dur, fps, bgm_offset, work_dir)

    ring_labels = ["VOIX", "MÉLODIE", "BASSE", "BATTERIE", "DROP"]
    stage_titles = [
        ("VOIX ÉTOUFFÉE", "0 / 5"),
        ("VOIX", "1 / 5"),
        ("+ MÉLODIE", "2 / 5"),
        ("+ BASSE", "3 / 5"),
        ("+ BATTERIE", "4 / 5"),
        ("SON COMPLET", "5 / 5"),
    ]
    unlock_fracs = [0.16, 0.33, 0.50, 0.67, 0.82]
    unlock_times = [f * total_dur for f in unlock_fracs]

    palette = SATISFYING_PALETTES.get(palette_name, SATISFYING_PALETTES["obsidian_violet"])
    accent_rgb = (240, 195, 228) if palette_name in ("lecomparo", "obsidian_violet") else palette[0]

    font_path = _find_editorial_font_path("rounded_bold")
    f_title = ImageFont.truetype(font_path, int(52 * scale)) if font_path else ImageFont.load_default()
    f_sub = ImageFont.truetype(font_path, int(26 * scale)) if font_path else ImageFont.load_default()
    f_pill = ImageFont.truetype(font_path, int(15 * scale)) if font_path else ImageFont.load_default()
    hud_rgba = _prerender_static_hud(W, H, "", watermark_text)

    # Pre-render the 6 crisp stage header RGBA banners!
    header_cache: List[np.ndarray] = []
    for title_s, count_s in stage_titles:
        im = Image.new("RGBA", (W, int(240 * scale)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        bb1 = d.textbbox((0, 0), title_s, font=f_title)
        tw1, th1 = bb1[2] - bb1[0], bb1[3] - bb1[1]
        d.text(((W - tw1) // 2 - bb1[0], int(98 * scale) - bb1[1]), title_s, font=f_title, fill=(252, 252, 255, 252))
        bb2 = d.textbbox((0, 0), count_s, font=f_sub)
        tw2 = bb2[2] - bb2[0]
        d.text(((W - tw2) // 2 - bb2[0], int(166 * scale) - bb2[1]), count_s, font=f_sub, fill=(175, 180, 192, 225))
        header_cache.append(np.array(im, dtype=np.uint8))

    # Pre-render small pill badges for each ring ('VOIX', 'MÉLODIE', 'BASSE', 'BATTERIE', 'DROP')
    pill_cache: List[np.ndarray] = []
    for lbl in ring_labels:
        pw, ph = int(96 * scale), int(26 * scale)
        pim = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pim)
        pd.rounded_rectangle([1, 1, pw - 2, ph - 2], radius=int(5 * scale), fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 230))
        bb = pd.textbbox((0, 0), lbl, font=f_pill)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pd.text(((pw - tw) // 2 - bb[0], (ph - th) // 2 - bb[1]), lbl, font=f_pill, fill=(14, 14, 18, 255))
        pill_cache.append(np.array(pim, dtype=np.uint8))

    # Pre-build crisp white comet glow sprite
    glow_r = int(34 * scale)
    gy, gx = np.mgrid[-glow_r : glow_r + 1, -glow_r : glow_r + 1].astype(np.float32)
    gd = np.sqrt(gx * gx + gy * gy) / float(glow_r)
    comet_glow = np.zeros((2 * glow_r + 1, 2 * glow_r + 1, 3), dtype=np.float32)
    g_core = np.exp(-gd * gd * 32.0) * 255.0 + np.exp(-gd * gd * 4.5) * 165.0
    comet_glow[:, :, 0] = np.clip(g_core, 0, 255)
    comet_glow[:, :, 1] = np.clip(g_core * 0.94, 0, 255)
    comet_glow[:, :, 2] = np.clip(g_core * 0.98, 0, 255)

    base_radii = [112.0 * scale, 166.0 * scale, 220.0 * scale, 274.0 * scale, 326.0 * scale]
    ring_speeds = [0.65, -0.52, 0.44, -0.38, 0.32]
    ring_angles = [-math.pi / 2.0 + i * 0.85 for i in range(5)]
    gap_arc = 0.62

    bx, by = float(cx), float(cy) + 25.0 * scale
    vx, vy = 210.0 * scale, -240.0 * scale
    gravity = 480.0 * scale
    trail: List[Tuple[float, float]] = []
    dust: List[List[float]] = []  # [x, y, vx, vy, life, max_life]
    stage_env = np.zeros(n_frames, dtype=np.float32)
    rng = np.random.default_rng(777)

    raw_vid = work_dir / "su_video.mp4"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    proc = subprocess.Popen(
        [
            ffmpeg_bin, "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
            "-vf", f"scale={out_w}:{out_h}:flags=lanczos,format=yuv420p",
            "-an", "-threads", "2" if low_mem else "0",
            "-c:v", "libx264", "-preset", "ultrafast" if low_mem else "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", str(raw_vid),
        ],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None
    dt = 1.0 / float(fps)
    unlocked = 0

    try:
        for fi in range(n_frames):
            t = fi * dt
            bass = float(bass_env[fi])
            vocal = float(vocal_env[fi])
            high = float(high_env[fi])
            frame = np.full((H, W, 3), (9, 9, 13), dtype=np.uint8)

            # Determine active unlocked stage (0..5)
            while unlocked < 5 and t >= unlock_times[unlocked]:
                # Shatter ring `unlocked` into crisp white dust particles!
                r_sh = base_radii[unlocked]
                for k in range(72):
                    a = (2.0 * math.pi * k) / 72.0 + float(rng.uniform(-0.04, 0.04))
                    spd = float(rng.uniform(45.0, 185.0)) * scale
                    dust.append([
                        cx + math.cos(a) * r_sh,
                        cy + math.sin(a) * r_sh,
                        math.cos(a) * spd,
                        math.sin(a) * spd,
                        0.0,
                        float(rng.uniform(0.45, 0.95)),
                    ])
                unlocked += 1

            stage_env[fi] = float(unlocked)

            if unlocked < 5:
                active_r = base_radii[unlocked]
                # Rotate remaining rings gently; guide ball smoothly through gap right before unlock milestone!
                for ri in range(unlocked, 5):
                    ring_angles[ri] = (ring_angles[ri] + ring_speeds[ri] * dt) % (2.0 * math.pi)
                time_to_unlock = unlock_times[unlocked] - t
                guiding_out = 0.0 <= time_to_unlock <= 0.42

                sub_dt = dt / 3.0
                for _ in range(3):
                    if guiding_out:
                        gap_mid = (ring_angles[unlocked] + gap_arc * 0.5) % (2.0 * math.pi)
                        tx = cx + math.cos(gap_mid) * (active_r + 14.0 * scale)
                        ty = cy + math.sin(gap_mid) * (active_r + 14.0 * scale)
                        vx += ((tx - bx) * 7.5 - vx) * min(1.0, 10.0 * sub_dt)
                        vy += ((ty - by) * 7.5 - vy) * min(1.0, 10.0 * sub_dt)
                    else:
                        vy += gravity * sub_dt
                    bx += vx * sub_dt
                    by += vy * sub_dt
                    rx, ry = bx - cx, by - cy
                    dist = math.hypot(rx, ry)
                    if not guiding_out and dist >= active_r - 9.0 * scale and dist > 1e-4:
                        nx, ny = rx / dist, ry / dist
                        bx = cx + nx * (active_r - 9.0 * scale)
                        by = cy + ny * (active_r - 9.0 * scale)
                        vn = vx * nx + vy * ny
                        if vn > 0.0:
                            vx -= 1.96 * vn * nx
                            vy -= 1.96 * vn * ny
                            tang = float(rng.uniform(-42.0, 42.0)) * scale
                            vx += -ny * tang
                            vy += nx * tang
                        spd = math.hypot(vx, vy)
                        tgt_min = (275.0 + 70.0 * bass) * scale
                        tgt_max = 460.0 * scale
                        if spd < tgt_min and spd > 1e-3:
                            vx *= tgt_min / spd
                            vy *= tgt_min / spd
                        elif spd > tgt_max:
                            vx *= tgt_max / spd
                            vy *= tgt_max / spd

                # Draw remaining rings (inner active ring blazing white, outer rings crisp muted slate!)
                for ri in range(4, unlocked - 1, -1):
                    is_act = ri == unlocked
                    r_cur = base_radii[ri] + (bass * 3.5 * scale if is_act else 0.0)
                    col = (248, 245, 252) if is_act else (88, 86, 98)
                    thk = max(2, int(round((3.4 if is_act else 1.7) * scale)))
                    a_st = ring_angles[ri] + gap_arc
                    a_en = ring_angles[ri] + 2.0 * math.pi
                    _draw_open_ring_arc_rgb(
                        frame=frame, cx=cx, cy=cy, radius=r_cur,
                        start_rad=a_st, end_rad=a_en, color_rgb=col, thickness=thk,
                        glow_halo=is_act, draw_caps=is_act, core_highlight=is_act,
                    )
                    # Draw clean stacked top pill labels ('VOIX', 'MÉLODIE', 'BASSE', 'BATTERIE', 'DROP')
                    p_rgba = pill_cache[ri]
                    ph, pw = p_rgba.shape[:2]
                    px0 = cx - pw // 2
                    py0 = int(cy - r_cur) - ph // 2
                    if 0 <= py0 and py0 + ph < H:
                        _alpha_blit_rgb(frame[py0 : py0 + ph, px0 : px0 + pw], p_rgba, 1.0 if is_act else 0.55)

                # Draw silky white comet tail + glowing head!
                trail.append((bx, by))
                if len(trail) > 14:
                    del trail[:-14]
                for ti in range(1, len(trail)):
                    if math.hypot(trail[ti][0] - trail[ti - 1][0], trail[ti][1] - trail[ti - 1][1]) > 60 * scale:
                        continue
                    fr = (ti / float(len(trail))) ** 1.5
                    tc = int(245 * fr)
                    cv2.line(
                        frame,
                        (int(trail[ti - 1][0]), int(trail[ti - 1][1])),
                        (int(trail[ti][0]), int(trail[ti][1])),
                        (tc, tc, min(255, int(tc * 1.03))),
                        max(1, int(7.5 * scale * fr)),
                        cv2.LINE_AA,
                    )
                ibx, iby = int(round(bx)), int(round(by))
                xs, ys = max(0, ibx - glow_r), max(0, iby - glow_r)
                xe, ye = min(W, ibx + glow_r + 1), min(H, iby + glow_r + 1)
                if xe > xs and ye > ys:
                    gxs, gys = xs - (ibx - glow_r), ys - (iby - glow_r)
                    frame[ys:ye, xs:xe] = np.clip(
                        frame[ys:ye, xs:xe].astype(np.float32)
                        + comet_glow[gys : gys + (ye - ys), gxs : gxs + (xe - xs)] * (0.95 + 0.3 * vocal),
                        0, 255,
                    ).astype(np.uint8)
                cv2.circle(frame, (ibx, iby), max(4, int(7.5 * scale)), (255, 255, 255), -1, cv2.LINE_AA)
            else:
                # 5/5 FINALE: Iconic @takprofi 96-bar radiating crisp white circular audio equalizer!
                rem_end = max(0.0, total_dur - t)
                fade_m = min(1.0, rem_end / 0.55) if rem_end < 0.55 else 1.0
                _draw_circular_equalizer(
                    frame=frame, cx=cx, cy=cy, base_r=102.0 * scale + bass * 8.0 * scale,
                    bar_count=96, bass=bass, vocal=vocal, high=high, t=t,
                    palette=palette, alpha=0.96 * fade_m, scale=scale, mono_white=True,
                )
                cv2.circle(frame, (cx, cy), int((100.0 + bass * 8.0) * scale), (9, 9, 13), -1, cv2.LINE_AA)

            # Update & draw white ring shatter dust
            alive_dust: List[List[float]] = []
            for d in dust:
                d[4] += dt
                if d[4] >= d[5]:
                    continue
                d[0] += d[2] * dt
                d[1] += d[3] * dt
                d[2] *= 0.94
                d[3] *= 0.94
                da = max(0.0, 1.0 - d[4] / d[5])
                ix, iy = int(d[0]), int(d[1])
                if 0 <= ix < W and 0 <= iy < H:
                    v = int(245 * da)
                    cv2.circle(frame, (ix, iy), max(1, int(2.2 * scale)), (v, v, v), -1, cv2.LINE_AA)
                alive_dust.append(d)
            dust = alive_dust

            # Top stage header ('VOIX ÉTOUFFÉE 0/5' .. 'SON COMPLET 5/5') + watermark
            hdr = header_cache[min(5, unlocked)]
            _alpha_blit_rgb(frame[0 : hdr.shape[0], 0:W], hdr, 1.0)
            if hud_rgba is not None:
                _alpha_blit_rgb(frame, hud_rgba, 1.0)
            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        if proc.wait(timeout=120) != 0 or not raw_vid.exists():
            raise RuntimeError(f"Échec encodage Stem Unlocker : {stderr_out[-300:]}")
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        raise

    # Mux progressive 5-stage EQ audio!
    mux_cmd = [ffmpeg_bin, "-y", "-i", str(raw_vid)]
    if bgm_path is not None and bgm_path.exists():
        su_wav = _build_stem_unlocker_audio(bgm_path, bgm_offset, total_dur, stage_env, fps, work_dir / "su_audio.wav", work_dir)
        mux_cmd.extend(["-i", str(su_wav), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"])
    else:
        mux_cmd.extend(["-map", "0:v:0", "-c:v", "copy", "-an"])
    mux_cmd.extend(["-t", f"{total_dur:.3f}", "-movflags", "+faststart", str(output_mp4)])
    subprocess.run(mux_cmd, capture_output=True, check=True, timeout=90)
    subprocess.run(
        [ffmpeg_bin, "-y", "-ss", f"{min(2.0, total_dur * 0.2):.2f}", "-i", str(output_mp4), "-vframes", "1", "-q:v", "2", str(output_thumb)],
        capture_output=True, check=False, timeout=20,
    )
    return output_mp4, output_thumb, round(total_dur, 2), eff_reveal


def _render_rainbow_evolve_video(
    *,
    target_duration: int,
    hook_text: str,
    reveal_text: str,
    music_style: str,
    music_youtube_url: str,
    audio_start_sec: float,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
) -> Tuple[Path, Path, float, str]:
    """
    Pack-07 @music.bouncing.ba Viral 'With every bounce, the ball evolves!' Renderer:
    Pure #000000 black + glowing crimson boundary ring + glossy growing sphere painting a
    permanent cycling rainbow ribbon trail on every bounce!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    work_dir.mkdir(parents=True, exist_ok=True)
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    fps = 30 if low_mem else 60
    total_dur = float(max(12, min(60, target_duration)))
    n_frames = int(round(total_dur * fps))
    W, H = (540, 960) if low_mem else (720, 1280)
    scale = W / 720.0
    cx, cy = W // 2, int(H * 0.50)
    arena_r = float(W) * 0.445

    bgm_path, bgm_offset, yt_title = _prepare_satisfying_audio(
        music_style=music_style, music_youtube_url=music_youtube_url,
        audio_start_sec=audio_start_sec, total_dur=total_dur, work_dir=work_dir,
    )
    eff_reveal = reveal_text.strip() or (_clean_song_reveal_title(yt_title) if yt_title else "Tu as reconnu le son ?")
    bass_env, _, _, _ = _extract_audio_multiband(bgm_path, total_dur, fps, bgm_offset, work_dir)

    top_txt = hook_text.strip() or "À chaque rebond, la balle grossit !..."
    hud_rgba = _prerender_static_hud(W, H, top_txt, watermark_text)
    # Add bottom engagement prompt ('Tu as reconnu le son ?')
    font_path = _find_editorial_font_path("rounded_bold")
    q_font = ImageFont.truetype(font_path, int(24 * scale)) if font_path else ImageFont.load_default()
    q_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    qd = ImageDraw.Draw(q_img)
    q_txt = "Tu as reconnu le son ?"
    qbb = qd.textbbox((0, 0), q_txt, font=q_font)
    qd.text(((W - (qbb[2] - qbb[0])) // 2 - qbb[0], int(H * 0.835)), q_txt, font=q_font, fill=(242, 244, 248, 225))
    q_rgba = np.array(q_img, dtype=np.uint8)

    trail_canvas = np.zeros((H, W, 3), dtype=np.uint8)
    bx, by = float(cx) + 12.0 * scale, float(cy) - arena_r * 0.42
    vx, vy = 195.0 * scale, 45.0 * scale
    gravity = 880.0 * scale
    ball_r = 12.0 * scale
    max_ball_r = arena_r * 0.48
    bounces = 0
    hue_deg = 0.0
    rng = np.random.default_rng(2026)

    raw_vid = work_dir / "re_video.mp4"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    proc = subprocess.Popen(
        [
            ffmpeg_bin, "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
            "-vf", f"scale={out_w}:{out_h}:flags=lanczos,format=yuv420p",
            "-an", "-threads", "2" if low_mem else "0",
            "-c:v", "libx264", "-preset", "ultrafast" if low_mem else "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", str(raw_vid),
        ],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None
    dt = 1.0 / float(fps)

    def _hsv_to_rgb(h_deg: float) -> Tuple[int, int, int]:
        hsv = np.uint8([[[int(h_deg % 180.0), 240, 255]]])
        rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)[0, 0]
        return int(rgb[0]), int(rgb[1]), int(rgb[2])

    try:
        for fi in range(n_frames):
            t = fi * dt
            bass = float(bass_env[fi])
            sub_dt = dt / 3.0
            for _ in range(3):
                vy += gravity * sub_dt
                bx += vx * sub_dt
                by += vy * sub_dt
                rx, ry = bx - cx, by - cy
                dist = math.hypot(rx, ry)
                if dist >= arena_r - ball_r and dist > 1e-4:
                    nx, ny = rx / dist, ry / dist
                    bx = cx + nx * (arena_r - ball_r)
                    by = cy + ny * (arena_r - ball_r)
                    vn = vx * nx + vy * ny
                    if vn > 0.0:
                        vx -= 1.99 * vn * nx
                        vy -= 1.99 * vn * ny
                        tang = float(rng.uniform(-24.0, 24.0)) * scale
                        vx += -ny * tang
                        vy += nx * tang
                    spd = math.hypot(vx, vy)
                    tgt = (460.0 + 95.0 * bass) * scale
                    if spd > 1e-3:
                        vx *= tgt / spd
                        vy *= tgt / spd
                    bounces += 1
                    prog_b = min(1.0, t / max(1.0, total_dur * 0.92))
                    ball_r = min(max_ball_r, (12.0 + (max_ball_r / scale - 12.0) * (prog_b ** 1.35)) * scale)

                hue_deg = (hue_deg + 1.15) % 180.0
                r_col = _hsv_to_rgb(hue_deg)
                ibx, iby, ibr = int(round(bx)), int(round(by)), max(4, int(round(ball_r)))
                cv2.circle(trail_canvas, (ibx, iby), ibr, r_col, -1, cv2.LINE_AA)
                cv2.circle(trail_canvas, (ibx, iby), ibr, (255, 255, 255), max(1, int(1.3 * scale)), cv2.LINE_AA)

            frame = trail_canvas.copy()
            # Glowing crimson neon boundary ring
            cv2.circle(frame, (cx, cy), int(arena_r), (120, 14, 22), max(4, int(9 * scale)), cv2.LINE_AA)
            cv2.circle(frame, (cx, cy), int(arena_r), (235, 34, 46), max(2, int(3.2 * scale)), cv2.LINE_AA)
            # Glossy 3D red/white radial orb on top!
            ibx, iby, ibr = int(round(bx)), int(round(by)), max(5, int(round(ball_r)))
            cv2.circle(frame, (ibx, iby), ibr, (220, 26, 36), -1, cv2.LINE_AA)
            cv2.circle(frame, (ibx - ibr // 5, iby - ibr // 5), max(2, int(ibr * 0.55)), (255, 110, 88), -1, cv2.LINE_AA)
            cv2.circle(frame, (ibx - ibr // 4, iby - ibr // 4), max(2, int(ibr * 0.24)), (255, 245, 235), -1, cv2.LINE_AA)
            cv2.circle(frame, (ibx, iby), ibr, (255, 255, 255), max(1, int(1.8 * scale)), cv2.LINE_AA)

            _alpha_blit_rgb(frame, q_rgba, 1.0)
            if hud_rgba is not None:
                _alpha_blit_rgb(frame, hud_rgba, 1.0)
            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        if proc.wait(timeout=120) != 0 or not raw_vid.exists():
            raise RuntimeError(f"Échec encodage Rainbow Evolve : {stderr_out[-300:]}")
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        raise

    mux_cmd = [ffmpeg_bin, "-y", "-i", str(raw_vid)]
    fade_out_st = max(0.5, total_dur - 0.85)
    if bgm_path is not None and bgm_path.exists():
        if bgm_offset > 0.05:
            mux_cmd.extend(["-ss", f"{bgm_offset:.2f}"])
        mux_cmd.extend([
            "-stream_loop", "-1", "-t", f"{total_dur + 0.4:.3f}", "-i", str(bgm_path),
            "-filter_complex", f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.92,afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_st:.2f}:d=0.85[aout]",
            "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        ])
    else:
        mux_cmd.extend(["-map", "0:v:0", "-c:v", "copy", "-an"])
    mux_cmd.extend(["-t", f"{total_dur:.3f}", "-movflags", "+faststart", str(output_mp4)])
    subprocess.run(mux_cmd, capture_output=True, check=True, timeout=90)
    subprocess.run(
        [ffmpeg_bin, "-y", "-ss", f"{min(6.0, total_dur * 0.5):.2f}", "-i", str(output_mp4), "-vframes", "1", "-q:v", "2", str(output_thumb)],
        capture_output=True, check=False, timeout=20,
    )
    return output_mp4, output_thumb, round(total_dur, 2), eff_reveal


def render_satisfying_ring_video(
    ring_count: int,
    target_duration: int,
    palette_name: str,
    spiral_style: str,
    reveal_symbol: str,
    reveal_text: str,
    hook_text: str,
    music_style: str,
    music_youtube_url: str,
    audio_start_sec: float,
    bounce_sfx: bool,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
    audio_gate_effect: bool = True,
) -> Tuple[Path, Path, float, str]:
    """
    Renders a hypnotic 1080x1920 30/60fps Satisfying Ball Escape / Ring Breaker TikTok video
    supporting all Pack-07 viral variants (stem_unlocker, rainbow_evolve, zigzag_vortex, etc.)!
    Returns (output_mp4, output_thumb, final_duration, effective_reveal_text).
    """
    if spiral_style == "stem_unlocker":
        return _render_stem_unlocker_video(
            target_duration=target_duration,
            palette_name=palette_name,
            hook_text=hook_text,
            music_style=music_style,
            music_youtube_url=music_youtube_url,
            audio_start_sec=audio_start_sec,
            bounce_sfx=bounce_sfx,
            watermark_text=watermark_text,
            output_mp4=output_mp4,
            output_thumb=output_thumb,
            work_dir=work_dir,
        )
    if spiral_style == "rainbow_evolve":
        return _render_rainbow_evolve_video(
            target_duration=target_duration,
            hook_text=hook_text,
            reveal_text=reveal_text,
            music_style=music_style,
            music_youtube_url=music_youtube_url,
            audio_start_sec=audio_start_sec,
            watermark_text=watermark_text,
            output_mp4=output_mp4,
            output_thumb=output_thumb,
            work_dir=work_dir,
        )

    ffmpeg_bin = resolve_ffmpeg_bin()
    work_dir.mkdir(parents=True, exist_ok=True)
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"

    fps = 30 if low_mem else 60
    total_dur = float(max(12, min(60, target_duration)))
    finale_dur = min(5.0, max(3.4, total_dur * 0.17))
    action_dur = max(7.5, total_dur - finale_dur)
    n_frames = int(round(total_dur * fps))
    action_frames = int(round(action_dur * fps))

    # Internal canvas 720x1280 (crisper than TikTok's 576x1024) -> Lanczos 1080x1920 in FFmpeg!
    W, H = (540, 960) if low_mem else (720, 1280)
    scale = W / 720.0
    cx, cy = W // 2, H // 2

    # 1. Prepare soundtrack & extract real multi-band audio envelopes (BASS + VOICE + HIGHS + BEATS)!
    bgm_path, bgm_offset, yt_song_title = _prepare_satisfying_audio(
        music_style=music_style,
        music_youtube_url=music_youtube_url,
        audio_start_sec=audio_start_sec,
        total_dur=total_dur,
        work_dir=work_dir,
    )
    eff_reveal = reveal_text.strip() or (
        _clean_song_reveal_title(yt_song_title) if yt_song_title else "DEVINE LE SON ?"
    )
    bass_env, vocal_env, high_env, bass_beats = _extract_audio_multiband(
        bgm_path, total_dur, fps, bgm_offset, work_dir
    )

    # 2. Individual Concentric Ring Geometry & Color Palette LUT (REAL discrete rings, ZERO carpet moiré!)
    total_rings = max(100, min(2500, int(ring_count)))
    r_arena = float(W) * 0.215
    max_screen_r = math.hypot(float(W) * 0.52, float(H) * 0.52)

    polygon_sides = 0
    if spiral_style == "pulse_rings":
        # Classic ultra-clean circular neon rings — calm, hypnotic rotation!
        ring_step = 14.5 * scale
        zig_amp_base = 0.0
        zig_freq = 0
        ring_base_thick = max(2, int(round(3.4 * scale)))
        n_arms = 1
        base_gap_arc = 1.25
        twist_base = 0.055
        base_omega = 0.55
    elif spiral_style == "double_helix":
        # Crisp circular neon rings spinning gently in alternating directions!
        ring_step = 11.5 * scale
        zig_amp_base = 0.0
        zig_freq = 0
        ring_base_thick = max(2, int(round(2.7 * scale)))
        n_arms = 2
        base_gap_arc = 1.05
        twist_base = 0.048
        base_omega = 0.52
    elif spiral_style == "neon_hexagon":
        # Geometric glowing neon hexagons rotating smoothly with 1 open side!
        ring_step = 15.0 * scale
        zig_amp_base = 0.0
        zig_freq = 0
        polygon_sides = 6
        ring_base_thick = max(2, int(round(3.2 * scale)))
        n_arms = 1
        base_gap_arc = 1.18
        twist_base = 0.060
        base_omega = 0.50
    elif spiral_style == "twin_balls":
        # 2 glowing comet balls (Cyan vs Gold) racing smoothly through crisp neon rings!
        ring_step = 13.0 * scale
        zig_amp_base = 0.0
        zig_freq = 0
        ring_base_thick = max(2, int(round(3.0 * scale)))
        n_arms = 2
        base_gap_arc = 1.12
        twist_base = 0.050
        base_omega = 0.54
    elif spiral_style == "gravity_grow":
        # Ball grows larger on every bounce inside thick crisp neon rings!
        ring_step = 14.5 * scale
        zig_amp_base = 0.0
        zig_freq = 0
        ring_base_thick = max(2, int(round(3.4 * scale)))
        n_arms = 1
        base_gap_arc = 1.32
        twist_base = 0.052
        base_omega = 0.52
    else:
        # @lecomparo crisp individual concentric zigzag rings — calm hypnotic speed!
        ring_step = 9.5 * scale
        zig_amp_base = 1.65 * scale
        zig_freq = 72
        ring_base_thick = max(2, int(round(1.9 * scale)))
        n_arms = 2
        base_gap_arc = 1.08
        twist_base = 0.042
        base_omega = 0.50

    arm_span = (2.0 * np.pi) / float(n_arms)
    max_visible_rings = int((max_screen_r - r_arena) / max(3.0, ring_step)) + 4

    palette = SATISFYING_PALETTES.get(palette_name, SATISFYING_PALETTES["lecomparo"])
    # Smooth multi-color gradient across every ~10 rings so 3-4 vivid neon colors are ALWAYS visible on screen!
    grad_span = max(8, min(14, max_visible_rings // 3))
    ring_colors = np.zeros((total_rings + 4, 3), dtype=np.uint8)
    n_pal = len(palette)
    for ri in range(total_rings + 4):
        pos_f = (ri / float(grad_span)) % float(n_pal)
        idx0 = int(pos_f) % n_pal
        idx1 = (idx0 + 1) % n_pal
        frac = 0.5 - 0.5 * math.cos((pos_f - math.floor(pos_f)) * math.pi)
        c0, c1 = palette[idx0], palette[idx1]
        ring_colors[ri] = (
            int(min(255, c0[0] * (1.0 - frac) + c1[0] * frac)),
            int(min(255, c0[1] * (1.0 - frac) + c1[1] * frac)),
            int(min(255, c0[2] * (1.0 - frac) + c1[2] * frac)),
        )

    # Pre-render static HUD (optional top hook + @clip.rd) & glowing Finale Overlay
    hud_rgba = _prerender_static_hud(W, H, hook_text, watermark_text)
    finale_accent = palette[0]
    finale_rgba = _prerender_finale_overlay(W, H, reveal_symbol or "?", eff_reveal, finale_accent)
    counter_font, _ = _prerender_counter_digits(scale)

    # Precompute small reusable radial glow sprites for the comet ball(s) (fast additive blend!)
    glow_r = int(46 * scale)
    gy, gx = np.mgrid[-glow_r : glow_r + 1, -glow_r : glow_r + 1].astype(np.float32)
    gd = np.sqrt(gx * gx + gy * gy) / float(glow_r)
    outer_g = np.exp(-gd * gd * 4.8)
    core_g = np.exp(-gd * gd * 36.0)

    def _make_glow_sprite(tint: Tuple[int, int, int]) -> np.ndarray:
        sp = np.zeros((2 * glow_r + 1, 2 * glow_r + 1, 3), dtype=np.float32)
        sp[:, :, 0] = np.clip(outer_g * tint[0] + core_g * 255.0, 0, 255)
        sp[:, :, 1] = np.clip(outer_g * tint[1] + core_g * 255.0, 0, 255)
        sp[:, :, 2] = np.clip(outer_g * tint[2] + core_g * 255.0, 0, 255)
        return sp

    ball_glow_rgb = _make_glow_sprite((255, 170, 58))
    ball2_glow_rgb = _make_glow_sprite((42, 232, 255))

    # Subtle radial studio vignette background mask (computed once -> zero per-frame cost!)
    bg_y, bg_x = np.mgrid[0:H, 0:W].astype(np.float32)
    bg_dist = np.sqrt(((bg_x - cx) / (W * 0.65)) ** 2 + ((bg_y - cy) / (H * 0.42)) ** 2)
    bg_radial_mask = np.exp(-bg_dist * bg_dist * 1.9).astype(np.float32)[:, :, None]

    # 3. 100% Honest Individual-Ring Physics + Multi-Band Audio Clarity Gate!
    rng = np.random.default_rng(2026)
    ring_jitter = (
        rng.uniform(-0.075, 0.075, size=total_rings + 4).astype(np.float32)
        if spiral_style == "zigzag_vortex"
        else np.zeros(total_rings + 4, dtype=np.float32)
    )

    def _ring_base_angle(ri: int, rot_a: float, tw: float) -> float:
        idx_c = max(0, min(total_rings + 2, ri))
        if spiral_style == "double_helix":
            direction = 1.0 if (idx_c % 2 == 0) else -1.0
            return (direction * rot_a + idx_c * tw) % (2.0 * np.pi)
        return (rot_a + idx_c * tw + float(ring_jitter[idx_c])) % (2.0 * np.pi)

    ball_r = 10.5 * scale
    bx, by = float(cx) + 18.0 * scale, float(cy) - 42.0 * scale
    vx, vy = 220.0 * scale, -135.0 * scale
    gravity = 520.0 * scale
    trail: List[Tuple[float, float]] = []

    # Second comet ball state for the `twin_balls` Duel variant!
    is_twin = spiral_style == "twin_balls"
    bx2, by2 = float(cx) - 24.0 * scale, float(cy) + 34.0 * scale
    vx2, vy2 = -215.0 * scale, -145.0 * scale
    trail2: List[Tuple[float, float]] = []

    # Growing ball state for the `gravity_grow` variant!
    is_grow = spiral_style == "gravity_grow"
    grow_bounces = 0
    impact_ripples: List[List[float]] = []  # [x, y, radius, alpha, r, g, b]

    broken_rings = 0
    clear_streak = 0
    streak_font_fp = _find_editorial_font_path("rounded_bold")
    streak_font = ImageFont.truetype(streak_font_fp, int(22 * scale)) if streak_font_fp else ImageFont.load_default()
    visual_ring_pos = 0.0  # Decoupled silky visual ring scroll (<= 5 rings/sec -> ZERO strobe/headache!)
    broken_frac = 0.0
    rot_angle = 0.0
    hit_flash = 0.0  # gentle inner ring glow pulse on solid bounce!
    clarity_env = np.zeros(n_frames, dtype=np.float32)
    bounce_env = np.zeros(n_frames, dtype=np.float32)
    suspense_env = np.zeros(n_frames, dtype=np.float32)

    # Sparks & Shattering Ring Arc Shards:
    # shatter_arcs: [radius, radial_vel, start_rad, end_rad, ang_vel, life, max_life, r, g, b]
    sparks: List[List[float]] = []
    shatter_arcs: List[List[float]] = []
    confetti: List[List[float]] = []
    shockwaves: List[List[float]] = []  # [radius, speed, r, g, b, alpha]
    tick_events: List[Tuple[float, float, int]] = []
    tick_counter = 0

    # Counter render cache (only re-render Pillow text when integer value changes!)
    cached_cnt_val = -1
    cached_cnt_rgba: Optional[np.ndarray] = None

    def get_counter_rgba(val: int, tint_rgb: Tuple[int, int, int]) -> np.ndarray:
        nonlocal cached_cnt_val, cached_cnt_rgba
        if val == cached_cnt_val and cached_cnt_rgba is not None:
            return cached_cnt_rgba
        txt = str(max(0, val))
        box_w, box_h = int(260 * scale), int(110 * scale)
        c_img = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
        cd = ImageDraw.Draw(c_img)
        bb = cd.textbbox((0, 0), txt, font=counter_font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (box_w - tw) // 2 - bb[0]
        ty = (box_h - th) // 2 - bb[1]
        g_img = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g_img)
        gd.text((tx, ty), txt, font=counter_font, fill=(tint_rgb[0], tint_rgb[1], tint_rgb[2], 190))
        g_img = g_img.filter(ImageFilter.GaussianBlur(radius=int(9 * scale)))
        c_img = Image.alpha_composite(c_img, g_img)
        cd = ImageDraw.Draw(c_img)
        cd.text((tx, ty), txt, font=counter_font, fill=(255, 255, 255, 252))
        cached_cnt_val = val
        cached_cnt_rgba = np.array(c_img, dtype=np.uint8)
        return cached_cnt_rgba

    # 4. Launch FFmpeg Raw-Pipe Encoder directly to intermediate video (ZERO PNG disk I/O!)
    raw_vid = work_dir / "sat_video.mp4"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    enc_cmd = [
        ffmpeg_bin,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-vf",
        f"scale={out_w}:{out_h}:flags=lanczos,format=yuv420p",
        "-an",
        "-threads",
        "2" if low_mem else "0",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast" if low_mem else "veryfast",
        "-crf",
        "23" if low_mem else "22",
        "-maxrate",
        "8M",
        "-bufsize",
        "16M",
        "-pix_fmt",
        "yuv420p",
        str(raw_vid),
    ]
    proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    dt = 1.0 / float(fps)
    finale_triggered = False

    try:
        for fi in range(n_frames):
            t = fi * dt
            bass = float(bass_env[fi])
            vocal = float(vocal_env[fi])
            high = float(high_env[fi])
            is_beat = float(bass_beats[fi]) > 0.5
            hit_flash = max(0.0, hit_flash - dt * 6.5)
            # Subtle deep obsidian radial studio glow tinted by active ring color & bass!
            amb_c = ring_colors[min(total_rings - 1, broken_rings)]
            amb_strength = 0.07 + 0.06 * bass
            frame = np.clip(
                bg_radial_mask * np.array([amb_c[0], amb_c[1], amb_c[2]], dtype=np.float32) * amb_strength,
                0,
                38,
            ).astype(np.uint8)

            if not finale_triggered and fi < action_frames and broken_rings < total_rings:
                # --- 60FPS HONEST HOLE-ONLY RING-BREAKER WITH BALANCED ~50/50 CLEAR/MUFFLED PHASES ---
                sub_dt = dt / 4.0
                prog = fi / float(max(1, action_frames - 1))

                # Alternating musical phases (~2.2s trapped/muffled <-> ~2.2s clear hole-shredding = ~50/50!)
                n_cycles = max(3, int(round(action_dur / 4.2)))
                cycle_pos = (prog * n_cycles) % 1.0
                in_pre_finale_suspense = 0.88 <= prog < 0.94
                in_final_smash = prog >= 0.94
                want_clear_phase = in_final_smash or (not in_pre_finale_suspense and cycle_pos >= 0.48)
                suspense_env[fi] = 1.0 if in_pre_finale_suspense else 0.0

                # Inner arena, zigzag ribs, rotation & gap react gently (calm & hypnotic, ZERO dizziness!)
                cur_r_arena = r_arena + (bass * 3.5 + vocal * 1.2) * scale
                cur_zig_amp = zig_amp_base * (0.90 + 0.18 * bass + 0.12 * vocal)
                cur_twist = twist_base * (1.0 + 0.06 * math.sin(t * 0.45))
                omega_mul = (0.88 + 0.18 * vocal + 0.12 * bass) * (0.65 if in_pre_finale_suspense else 1.0)
                rot_angle = (rot_angle + dt * base_omega * omega_mul) % (2.0 * np.pi)

                if in_pre_finale_suspense:
                    cur_gap_arc = 0.42 if n_arms == 2 else 0.56
                elif in_final_smash:
                    cur_gap_arc = 1.55 if n_arms == 2 else 2.05
                else:
                    cur_gap_arc = min(arm_span * 0.54, base_gap_arc * (0.94 + 0.14 * vocal))

                # Compute exact per-second clear rate so every clear phase slices smoothly -> 0 with ZERO jump!
                clear_time_left = max(0.25, (action_dur - t) * (0.72 if in_final_smash else 0.36))
                rings_left = max(0.0, float(total_rings) - broken_frac)
                steady_hole_rate = rings_left / clear_time_left

                # Bass/beat gentle micro-impulse inside the arena
                if is_beat and not want_clear_phase and not in_pre_finale_suspense:
                    vx *= 1.02
                    vy -= (22.0 + 18.0 * bass) * scale

                frame_in_hole = False
                max_hole_reach = cur_r_arena + 42.0 * scale
                prev_broken_frame = broken_rings
                omega_cur = base_omega * omega_mul
                target_r = cur_r_arena + 12.0 * scale

                for _ in range(4):
                    vis_inner_idx = int(visual_ring_pos)
                    if want_clear_phase:
                        # Gently glide into the calm rotating opening (using visual ring angle -> ZERO whipping!)
                        inner_wall_rot = _ring_base_angle(vis_inner_idx, rot_angle, cur_twist)
                        gap_center_ang = (inner_wall_rot + cur_gap_arc * 0.5) % (2.0 * np.pi)
                        hole_tx = cx + math.cos(gap_center_ang) * target_r
                        hole_ty = cy + math.sin(gap_center_ang) * target_r
                        v_hole_x = -math.sin(gap_center_ang) * omega_cur * target_r
                        v_hole_y = math.cos(gap_center_ang) * omega_cur * target_r
                        des_vx = (hole_tx - bx) * 6.5 + v_hole_x
                        des_vy = (hole_ty - by) * 6.5 + v_hole_y
                        blend = min(1.0, 9.0 * sub_dt)
                        vx += (des_vx - vx) * blend
                        vy += (des_vy - vy) * blend
                    else:
                        vy += gravity * sub_dt

                    bx += vx * sub_dt
                    by += vy * sub_dt
                    rx = bx - cx
                    ry = by - cy
                    dist = math.hypot(rx, ry)

                    if dist >= cur_r_arena - ball_r and dist > 1e-4:
                        nx, ny = rx / dist, ry / dist
                        hit_theta = math.atan2(ry, rx) % (2.0 * np.pi)
                        wall_rot = _ring_base_angle(vis_inner_idx, rot_angle, cur_twist)
                        rel_a = (hit_theta - wall_rot) % arm_span
                        physically_in_gap = rel_a < cur_gap_arc

                        if physically_in_gap and want_clear_phase:
                            # BALL IS PHYSICALLY INSIDE THE RING'S OPEN HOLE -> BREAK RINGS + CRYSTAL CLEAR AUDIO!
                            frame_in_hole = True
                            # Smooth visual ring glide capped at 4.8 rings/sec (ZERO strobe, silky ASMR!)
                            visual_ring_pos += 4.8 * sub_dt
                            audio_boost = 0.94 + 0.12 * vocal + 0.10 * bass
                            shred_step = steady_hole_rate * audio_boost * sub_dt
                            max_cap = float(total_rings - 4) if not in_final_smash else float(total_rings)
                            broken_frac = min(max_cap, broken_frac + shred_step)
                            new_broken = int(broken_frac)
                            if new_broken > broken_rings:
                                broken_rings = new_broken
                                active_col = ring_colors[min(total_rings - 1, int(visual_ring_pos))]
                                if rng.random() < 0.22:
                                    tick_events.append((t, 0.55 + 0.25 * max(bass, vocal), tick_counter))
                                    tick_counter += 1
                                    for _sp in range(2 + int(high * 2)):
                                        ang = hit_theta + float(rng.uniform(-0.65, 0.65))
                                        sp_v = float(rng.uniform(90.0, 240.0)) * scale
                                        sparks.append([
                                            bx, by,
                                            math.cos(ang) * sp_v, math.sin(ang) * sp_v,
                                            0.0, float(rng.uniform(0.24, 0.45)),
                                            float(active_col[0]), float(active_col[1]), float(active_col[2]),
                                        ])

                            if dist >= max_hole_reach:
                                bx = cx + nx * max_hole_reach
                                by = cy + ny * max_hole_reach
                                vn = vx * nx + vy * ny
                                if vn > 0.0:
                                    vx -= 1.35 * vn * nx
                                    vy -= 1.35 * vn * ny
                        else:
                            # REAL SOLID RING ARC IMPACT! ZERO rings break here — calm satisfying bounce!
                            hit_flash = 0.45
                            bx = cx + nx * (cur_r_arena - ball_r)
                            by = cy + ny * (cur_r_arena - ball_r)
                            vn = vx * nx + vy * ny
                            if vn > 0.0:
                                bounce_mul = 1.92 + 0.06 * bass
                                vx -= bounce_mul * vn * nx
                                vy -= bounce_mul * vn * ny
                                tang = float(rng.uniform(-35.0, 35.0)) * scale
                                vx += -ny * tang
                                vy += nx * tang
                                if len(trail) > 4:
                                    trail[:] = trail[-4:]
                            elif not want_clear_phase:
                                # Transitioning from hole back to trapped: gentle inward bounce
                                vx = -nx * 290.0 * scale + (-ny) * float(rng.uniform(-90.0, 90.0)) * scale
                                vy = -ny * 290.0 * scale + nx * float(rng.uniform(-90.0, 90.0)) * scale

                            spd = math.hypot(vx, vy)
                            min_spd = (255.0 + 55.0 * bass) * scale
                            max_spd = (430.0 + 60.0 * prog) * scale
                            if spd < min_spd and spd > 1e-3:
                                vx *= min_spd / spd
                                vy *= min_spd / spd
                            elif spd > max_spd:
                                vx *= max_spd / spd
                                vy *= max_spd / spd

                            bounce_env[fi] = max(bounce_env[fi], 0.55 + 0.40 * max(bass, vocal))

                            active_col = ring_colors[min(total_rings - 1, broken_rings)]
                            if is_grow:
                                grow_bounces += 1
                                ball_r = min(cur_r_arena * 0.42, (10.5 + grow_bounces * 0.32) * scale)
                            if len(impact_ripples) < 10:
                                impact_ripples.append([
                                    bx, by, ball_r * 1.1, 0.85,
                                    float(active_col[0]), float(active_col[1]), float(active_col[2]),
                                ])
                            tick_events.append((t, 0.40 + 0.25 * bass, tick_counter))
                            tick_counter += 1
                            n_sp = 4 + int(high * 3 + bass * 3)
                            for _sp in range(n_sp):
                                ang = hit_theta + math.pi + float(rng.uniform(-0.75, 0.75))
                                sp_v = float(rng.uniform(90.0, 290.0)) * scale
                                sparks.append([
                                    bx, by,
                                    math.cos(ang) * sp_v, math.sin(ang) * sp_v,
                                    0.0, float(rng.uniform(0.18, 0.36)),
                                    float(active_col[0] * 0.65 + 90),
                                    float(active_col[1] * 0.65 + 75),
                                    float(active_col[2] * 0.65 + 45),
                                ])

                    if is_twin:
                        vy2 += gravity * sub_dt
                        bx2 += vx2 * sub_dt
                        by2 += vy2 * sub_dt
                        rx2, ry2 = bx2 - cx, by2 - cy
                        dist2 = math.hypot(rx2, ry2)
                        if dist2 >= cur_r_arena - ball_r and dist2 > 1e-4:
                            nx2, ny2 = rx2 / dist2, ry2 / dist2
                            hit_t2 = math.atan2(ry2, rx2) % (2.0 * np.pi)
                            w_rot2 = _ring_base_angle(broken_rings, rot_angle, cur_twist)
                            in_gap2 = ((hit_t2 - w_rot2) % arm_span) < cur_gap_arc
                            if in_gap2:
                                frame_in_hole = True
                                if dist2 >= max_hole_reach:
                                    bx2 = cx + nx2 * max_hole_reach
                                    by2 = cy + ny2 * max_hole_reach
                                    vn2 = vx2 * nx2 + vy2 * ny2
                                    if vn2 > 0.0:
                                        vx2 -= 1.85 * vn2 * nx2
                                        vy2 -= 1.85 * vn2 * ny2
                            else:
                                bx2 = cx + nx2 * (cur_r_arena - ball_r)
                                by2 = cy + ny2 * (cur_r_arena - ball_r)
                                vn2 = vx2 * nx2 + vy2 * ny2
                                if vn2 > 0.0:
                                    vx2 -= (1.98 + 0.12 * bass) * vn2 * nx2
                                    vy2 -= (1.98 + 0.12 * bass) * vn2 * ny2
                                    tang2 = float(rng.uniform(-60.0, 60.0)) * scale
                                    vx2 += -ny2 * tang2
                                    vy2 += nx2 * tang2
                                spd2 = math.hypot(vx2, vy2)
                                min_s2 = (410.0 + 130.0 * bass) * scale
                                max_s2 = (780.0 + 180.0 * prog) * scale
                                if spd2 < min_s2 and spd2 > 1e-3:
                                    vx2 *= min_s2 / spd2
                                    vy2 *= min_s2 / spd2
                                elif spd2 > max_s2:
                                    vx2 *= max_s2 / spd2
                                    vy2 *= max_s2 / spd2

                # Spawn real shattering glowing ring-arc shards whenever rings break!
                if broken_rings > prev_broken_frame and len(shatter_arcs) < 28:
                    sh_col = ring_colors[min(total_rings - 1, prev_broken_frame)]
                    base_a = _ring_base_angle(prev_broken_frame, rot_angle, cur_twist)
                    for seg_i in range(3):
                        s_a = base_a + cur_gap_arc + seg_i * ((arm_span - cur_gap_arc) / 3.0)
                        e_a = s_a + (arm_span - cur_gap_arc) * 0.26
                        shatter_arcs.append([
                            cur_r_arena,
                            float(rng.uniform(170.0, 360.0)) * scale,
                            s_a,
                            e_a,
                            float(rng.uniform(-2.6, 2.6)),
                            0.0,
                            float(rng.uniform(0.24, 0.42)),
                            float(sh_col[0]),
                            float(sh_col[1]),
                            float(sh_col[2]),
                        ])

                # Final smooth finish to 0 only once ball is in final smash hole
                if fi >= action_frames - 1:
                    broken_rings = total_rings
                    broken_frac = float(total_rings)
                    frame_in_hole = True

                # Sustained clean 50/50 audio clarity + Pack-07 live STREAK counter (@ball_escape07)!
                clarity_env[fi] = 1.0 if (frame_in_hole or (want_clear_phase and math.hypot(bx - cx, by - cy) > cur_r_arena * 0.72)) else 0.0
                if frame_in_hole and broken_rings > prev_broken_frame:
                    clear_streak += (broken_rings - prev_broken_frame)
                elif not frame_in_hole and not want_clear_phase:
                    clear_streak = 0
                remaining = max(0, total_rings - broken_rings)

                # --- REAL DISCRETE CONCENTRIC RING RENDERER (SILKY CALM SCROLL, ZERO STROBE!) ---
                vis_start = int(visual_ring_pos)
                vis_end = min(total_rings, vis_start + max_visible_rings)
                for ri in range(vis_end - 1, vis_start - 1, -1):
                    depth = float(ri) - visual_ring_pos
                    if depth < -0.4:
                        continue
                    rad = cur_r_arena + max(0.0, depth) * ring_step
                    if rad > max_screen_r:
                        continue

                    is_inner_active = ri == vis_start
                    is_near_inner = depth < 4.5
                    base_c = ring_colors[ri]

                    # Subtle radial depth dimming + audio-reactive neon glow!
                    fade_r = max(0.32, 1.0 - (depth / float(max(12, max_visible_rings))) * 0.62)
                    audio_glow = 0.90 + 0.22 * bass + 0.22 * vocal + (0.14 if frame_in_hole else 0.0)

                    if is_inner_active:
                        # Blazing white-tinted active inner ring (flashes bright white/magenta on clear break or bounce!)
                        mix_w = 0.68 if frame_in_hole else (0.55 + 0.45 * hit_flash)
                        col_rgb = (
                            min(255, int(base_c[0] * (1.0 - mix_w) + 255 * mix_w)),
                            min(255, int(base_c[1] * (1.0 - mix_w) + 255 * mix_w)),
                            min(255, int(base_c[2] * (1.0 - mix_w) + 255 * mix_w)),
                        )
                        thk = ring_base_thick + max(1, int(round((1.8 if frame_in_hole else 1.2) * scale)))
                    else:
                        mul = fade_r * audio_glow
                        if frame_in_hole:
                            # @m0tionmusic (sb_04) radiant rainbow-prism ring shimmer when audio opens crystal-clear!
                            pr_h = int((depth * 7.5 + t * 55.0) % 180.0)
                            pr_rgb = cv2.cvtColor(np.uint8([[[pr_h, 225, 255]]]), cv2.COLOR_HSV2RGB)[0, 0]
                            col_rgb = (
                                min(255, int((base_c[0] * 0.35 + int(pr_rgb[0]) * 0.65) * mul)),
                                min(255, int((base_c[1] * 0.35 + int(pr_rgb[1]) * 0.65) * mul)),
                                min(255, int((base_c[2] * 0.35 + int(pr_rgb[2]) * 0.65) * mul)),
                            )
                        else:
                            col_rgb = (
                                min(255, int(base_c[0] * mul)),
                                min(255, int(base_c[1] * mul)),
                                min(255, int(base_c[2] * mul)),
                            )
                        thk = ring_base_thick

                    r_base_ang = _ring_base_angle(ri, rot_angle, cur_twist)
                    # Alternating zigzag phase on consecutive rings while keeping crisp dark spacing!
                    z_phase = (math.pi if (ri & 1) else 0.0) + (rot_angle * 0.5)
                    z_amp = cur_zig_amp if zig_freq > 0 else 0.0

                    for arm_i in range(n_arms):
                        a_start = r_base_ang + arm_i * arm_span + cur_gap_arc
                        a_end = r_base_ang + (arm_i + 1) * arm_span
                        _draw_open_ring_arc_rgb(
                            frame=frame,
                            cx=cx,
                            cy=cy,
                            radius=rad,
                            start_rad=a_start,
                            end_rad=a_end,
                            color_rgb=col_rgb,
                            thickness=thk,
                            zigzag_amp=z_amp,
                            zigzag_freq=zig_freq,
                            zigzag_phase=r_base_ang if polygon_sides >= 3 else z_phase,
                            glow_halo=is_inner_active or (spiral_style != "zigzag_vortex" and is_near_inner),
                            draw_caps=is_inner_active or (spiral_style != "zigzag_vortex" and depth < 6.0),
                            polygon_sides=polygon_sides,
                            core_highlight=is_inner_active or depth < 2.2,
                        )

                # Update & draw flying shattered ring-arc shards!
                alive_shards: List[List[float]] = []
                for sh in shatter_arcs:
                    sh[5] += dt
                    if sh[5] >= sh[6]:
                        continue
                    sh[0] += sh[1] * dt
                    sh[1] *= 0.92
                    sh[2] += sh[4] * dt
                    sh[3] += sh[4] * dt
                    sa = max(0.0, 1.0 - sh[5] / sh[6])
                    s_col = (
                        min(255, int(sh[7] * sa * 1.15)),
                        min(255, int(sh[8] * sa * 1.15)),
                        min(255, int(sh[9] * sa * 1.15)),
                    )
                    _draw_open_ring_arc_rgb(
                        frame=frame,
                        cx=cx,
                        cy=cy,
                        radius=sh[0],
                        start_rad=sh[2],
                        end_rad=sh[3],
                        color_rgb=s_col,
                        thickness=max(1, ring_base_thick),
                        zigzag_amp=0.0,
                        glow_halo=False,
                        draw_caps=False,
                    )
                    alive_shards.append(sh)
                shatter_arcs = alive_shards

                # Active inner ring color for central counter glow
                inner_col = tuple(int(c) for c in ring_colors[min(total_rings - 1, broken_rings)])

                # Update & draw flying sparks
                alive_sparks: List[List[float]] = []
                for sp in sparks:
                    sp[4] += dt
                    if sp[4] >= sp[5]:
                        continue
                    sp[0] += sp[2] * dt
                    sp[1] += sp[3] * dt
                    sp[2] *= 0.94
                    sp[3] = sp[3] * 0.94 + 280.0 * scale * dt
                    a = max(0.0, 1.0 - sp[4] / sp[5])
                    ix, iy = int(sp[0]), int(sp[1])
                    if 0 <= ix < W and 0 <= iy < H:
                        col = (int(sp[6] * a), int(sp[7] * a), int(sp[8] * a))
                        cv2.circle(frame, (ix, iy), max(1, int((2.8 * a + 1.0) * scale)), col, -1, cv2.LINE_AA)
                    alive_sparks.append(sp)
                sparks = alive_sparks

                # Update & draw impact shockwave ripples on solid hits
                alive_ripples: List[List[float]] = []
                for rp in impact_ripples:
                    rp[2] += 135.0 * scale * dt
                    rp[3] -= dt * 3.1
                    if rp[3] > 0.03:
                        r_col = (int(rp[4] * rp[3]), int(rp[5] * rp[3]), int(rp[6] * rp[3]))
                        cv2.circle(frame, (int(rp[0]), int(rp[1])), max(2, int(rp[2])), r_col, max(1, int(1.6 * scale)), cv2.LINE_AA)
                        alive_ripples.append(rp)
                impact_ripples = alive_ripples

                # Draw Central Glowing Countdown Number + Pack-07 Sparkle Stars (✦) & STREAK badge!
                cnt_rgba = get_counter_rgba(remaining, inner_col)
                ch, cw = cnt_rgba.shape[:2]
                y0, x0 = cy - ch // 2, cx - cw // 2
                _alpha_blit_rgb(frame[y0 : y0 + ch, x0 : x0 + cw], cnt_rgba, 1.0)

                if frame_in_hole:
                    # @m0tionmusic (sb_04) 4-point sparkle stars shimmering around the clear audio breakthrough!
                    for si in range(6):
                        s_ang = (t * 2.4 + si * 1.05) % (2.0 * math.pi)
                        s_rad = cur_r_arena * (0.52 + 0.36 * abs(math.sin(t * 4.5 + si * 1.7)))
                        sx, sy = int(cx + math.cos(s_ang) * s_rad), int(cy + math.sin(s_ang) * s_rad)
                        sr = max(4, int((7.0 + 4.5 * abs(math.sin(t * 6.0 + si))) * scale))
                        _draw_sparkle_star(frame, sx, sy, sr, (255, 228, 252))

                if clear_streak >= 8:
                    # @ball_escape07 (sb_06) live glowing STREAK xN counter under main number!
                    st_txt = f"STREAK x{clear_streak}"
                    st_w, st_h = int(210 * scale), int(38 * scale)
                    st_im = Image.new("RGBA", (st_w, st_h), (0, 0, 0, 0))
                    sd = ImageDraw.Draw(st_im)
                    sbb = sd.textbbox((0, 0), st_txt, font=streak_font)
                    sd.text(((st_w - (sbb[2] - sbb[0])) // 2 - sbb[0], (st_h - (sbb[3] - sbb[1])) // 2 - sbb[1]), st_txt, font=streak_font, fill=(130, 255, 195, 240))
                    sy0 = cy + int(56 * scale)
                    sx0 = cx - st_w // 2
                    _alpha_blit_rgb(frame[sy0 : sy0 + st_h, sx0 : sx0 + st_w], np.array(st_im, dtype=np.uint8), 1.0)

                # Helper to draw a silky anti-spike glowing comet ball + tapered ribbon trail
                def _draw_comet(
                    px: float,
                    py: float,
                    tr: List[Tuple[float, float]],
                    glow_spr: np.ndarray,
                    trail_rgb: Tuple[int, int, int],
                    radius_px: float,
                ) -> None:
                    tr.append((px, py))
                    max_tr = 12 if fps >= 50 else 8
                    if len(tr) > max_tr:
                        del tr[:-max_tr]
                    tail_mul = 0.85 + 0.25 * vocal + (0.20 if frame_in_hole else 0.0)
                    for ti in range(1, len(tr)):
                        if math.hypot(tr[ti][0] - tr[ti - 1][0], tr[ti][1] - tr[ti - 1][1]) > 55.0 * scale:
                            continue
                        frac = (ti / float(len(tr))) ** 1.35
                        p0 = (int(tr[ti - 1][0]), int(tr[ti - 1][1]))
                        p1 = (int(tr[ti][0]), int(tr[ti][1]))
                        # Soft outer halo + crisp bright filament
                        h_col = (
                            min(255, int(trail_rgb[0] * frac * 0.45)),
                            min(255, int(trail_rgb[1] * frac * 0.45)),
                            min(255, int(trail_rgb[2] * frac * 0.45)),
                        )
                        cv2.line(frame, p0, p1, h_col, max(2, int(radius_px * 1.45 * frac)), cv2.LINE_AA)
                        t_col = (
                            min(255, int((trail_rgb[0] * 0.7 + 75) * frac * tail_mul)),
                            min(255, int((trail_rgb[1] * 0.7 + 75) * frac * tail_mul)),
                            min(255, int((trail_rgb[2] * 0.7 + 75) * frac * tail_mul)),
                        )
                        cv2.line(frame, p0, p1, t_col, max(1, int(radius_px * 0.65 * frac)), cv2.LINE_AA)
                    ibx, iby = int(round(px)), int(round(py))
                    x_s, y_s = max(0, ibx - glow_r), max(0, iby - glow_r)
                    x_e, y_e = min(W, ibx + glow_r + 1), min(H, iby + glow_r + 1)
                    gx_s, gy_s = x_s - (ibx - glow_r), y_s - (iby - glow_r)
                    gx_e, gy_e = gx_s + (x_e - x_s), gy_s + (y_e - y_s)
                    if x_e > x_s and y_e > y_s:
                        flare = (1.38 if frame_in_hole else 0.92) + 0.28 * bass + 0.24 * vocal
                        patch = frame[y_s:y_e, x_s:x_e].astype(np.float32) + glow_spr[gy_s:gy_e, gx_s:gx_e] * flare
                        frame[y_s:y_e, x_s:x_e] = np.clip(patch, 0, 255).astype(np.uint8)
                    # Razor-sharp glowing orb core (scales smoothly in gravity_grow mode!)
                    cv2.circle(frame, (ibx, iby), max(4, int(round(radius_px))), (255, 252, 245), -1, cv2.LINE_AA)
                    cv2.circle(frame, (ibx, iby), max(4, int(round(radius_px))), trail_rgb, max(1, int(1.6 * scale)), cv2.LINE_AA)

                _draw_comet(bx, by, trail, ball_glow_rgb, (255, 192, 105), ball_r)
                if is_twin:
                    _draw_comet(bx2, by2, trail2, ball2_glow_rgb, (42, 238, 255), ball_r)

                # Trigger Finale the instant remaining hits 0!
                if remaining <= 0 or fi >= action_frames - 1:
                    finale_triggered = True
                    finale_start_t = t
                    for _cf in range(95):
                        ang = float(rng.uniform(0.0, 2.0 * np.pi))
                        spd = float(rng.uniform(130.0, 520.0)) * scale
                        col = palette[int(rng.integers(0, len(palette)))]
                        confetti.append([
                            float(cx) + math.cos(ang) * (r_arena * 0.65),
                            float(cy) + math.sin(ang) * (r_arena * 0.65),
                            math.cos(ang) * spd,
                            math.sin(ang) * spd,
                            float(rng.uniform(0.0, 6.28)),
                            float(rng.uniform(-7.0, 7.0)),
                            float(col[0]), float(col[1]), float(col[2]),
                        ])
                    shockwaves.append([r_arena, 390.0 * scale, float(palette[0][0]), float(palette[0][1]), float(palette[0][2]), 0.95])
            else:
                # --- EXPLOSIVE 3-BAND AUDIO-REACTIVE FINALE PHASE (100% CRYSTAL CLEAR MUSIC!) ---
                clarity_env[fi] = 1.0
                if not finale_triggered:
                    finale_triggered = True
                    finale_start_t = t
                ft = max(0.0, t - finale_start_t)
                rem_end = max(0.0, total_dur - t)
                fade_out_m = min(1.0, rem_end / 0.55) if rem_end < 0.55 else 1.0

                # Spawn expanding beat-synced neon zigzag shockwave rings!
                if is_beat or (fi % max(12, int(fps * 0.65)) == 0 and ft < finale_dur - 0.8):
                    sw_col = palette[(fi // 10) % len(palette)]
                    shockwaves.append([
                        r_arena * 1.15,
                        (290.0 + bass * 150.0 + vocal * 70.0) * scale,
                        float(sw_col[0]), float(sw_col[1]), float(sw_col[2]),
                        0.76,
                    ])

                # Draw expanding neon shockwaves
                alive_sw: List[List[float]] = []
                for sw in shockwaves:
                    sw[0] += sw[1] * dt
                    sw[5] *= 0.965
                    if sw[0] < H * 0.85 and sw[5] > 0.04:
                        _draw_zigzag_circle_rgb(
                            frame, cx, cy,
                            radius=sw[0], amp=(3.2 + 2.2 * vocal) * scale, freq=90,
                            phase=ft * 1.6,
                            color_rgb=(int(sw[2]), int(sw[3]), int(sw[4])),
                            thickness=max(1, int(1.6 * scale)),
                            alpha=sw[5] * fade_out_m,
                        )
                        alive_sw.append(sw)
                shockwaves = alive_sw

                # Draw bursting confetti squiggle ribbons!
                for cf in confetti:
                    cf[0] += cf[2] * dt
                    cf[1] += cf[3] * dt
                    cf[2] *= 0.945
                    cf[3] = cf[3] * 0.945 + 32.0 * scale * dt
                    cf[4] += cf[5] * dt
                    cf_a = max(0.0, min(1.0, 1.0 - ft / 2.6)) * fade_out_m
                    if cf_a > 0.03:
                        x0, y0 = cf[0], cf[1]
                        ang = cf[4]
                        L = 12.0 * scale
                        pts = np.array([
                            [int(x0 - math.cos(ang) * L), int(y0 - math.sin(ang) * L)],
                            [int(x0 + math.sin(ang) * (L * 0.4)), int(y0 - math.cos(ang) * (L * 0.4))],
                            [int(x0 + math.cos(ang) * L), int(y0 + math.sin(ang) * L)],
                        ], dtype=np.int32).reshape((-1, 1, 2))
                        c_col = (int(cf[6] * cf_a), int(cf[7] * cf_a), int(cf[8] * cf_a))
                        cv2.polylines(frame, [pts], False, c_col, max(1, int(2.0 * scale)), cv2.LINE_AA)

                # 72-Bar Radiating Neon Circular Audio Equalizer (@ftuy151 sb_05 finale!)
                _draw_circular_equalizer(
                    frame=frame,
                    cx=cx,
                    cy=cy,
                    base_r=r_arena * 1.16 + bass * 14.0 * scale,
                    bar_count=72,
                    bass=bass,
                    vocal=vocal,
                    high=high,
                    t=ft,
                    palette=palette,
                    alpha=0.92 * fade_out_m,
                    scale=scale,
                    mono_white=False,
                )

                # 3 Concentric 3-Band Audio-Reactive Zigzag Rings around '?' (BASS / VOICE / HIGHS!)
                ring_specs = [
                    (r_arena * 0.90 + bass * 22.0 * scale, (4.2 + 3.5 * bass) * scale, 72, ft * 1.1, palette[0], 2),
                    (r_arena * 1.04 + vocal * 24.0 * scale, (4.5 + 3.8 * vocal) * scale, 84, -ft * 1.4, palette[1 % len(palette)], 2),
                    (r_arena * 1.24 + high * 26.0 * scale, (3.8 + 3.2 * high) * scale, 96, ft * 0.85, palette[2 % len(palette)], 2),
                ]
                for rad, amp, frq, ph, col, thk in ring_specs:
                    _draw_zigzag_circle_rgb(
                        frame, cx, cy,
                        radius=rad, amp=amp, freq=frq, phase=ph,
                        color_rgb=col, thickness=max(1, int(thk * scale)),
                        alpha=0.92 * fade_out_m,
                    )

                # Composite Pre-Rendered Glowing Neon '?' + Reveal Text (smooth scale-in + bass/voice pulse!)
                in_alpha = min(1.0, ft / 0.30) * fade_out_m
                _alpha_blit_rgb(frame, finale_rgba, in_alpha)

            # Always overlay subtle HUD (@clip.rd watermark + optional top hook)
            if hud_rgba is not None:
                _alpha_blit_rgb(frame, hud_rgba, 1.0)

            proc.stdin.write(frame.tobytes())

        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        ret = proc.wait(timeout=120)
        if ret != 0 or not raw_vid.exists() or raw_vid.stat().st_size < 10000:
            raise RuntimeError(f"Échec encodage Balle Satisfaisante : {stderr_out[-300:]}")
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        raise

    # 5. Master Final Audio: Real Physics-Gated Muffled/Saturated <-> Crystal-Clear Morph + Optional Ticks!
    ticks_wav: Optional[Path] = None
    if bounce_sfx and tick_events:
        ticks_wav = _synthesize_bounce_ticks_wav(total_dur, tick_events, work_dir / "sat_ticks.wav")

    mux_cmd = [ffmpeg_bin, "-y", "-i", str(raw_vid)]
    fade_out_st = max(0.5, total_dur - 0.85)

    if bgm_path is not None and bgm_path.exists():
        if audio_gate_effect:
            gated_wav = _build_gated_satisfying_audio(
                bgm_path=bgm_path,
                bgm_offset=bgm_offset,
                total_dur=total_dur,
                clarity_env=clarity_env,
                fps=fps,
                out_wav=work_dir / "sat_gated_music.wav",
                work_dir=work_dir,
                bounce_env=bounce_env,
                suspense_env=suspense_env,
            )
            mux_cmd.extend(["-i", str(gated_wav)])
            bgm_already_trimmed = True
        else:
            if bgm_offset > 0.05:
                mux_cmd.extend(["-ss", f"{bgm_offset:.2f}"])
            mux_cmd.extend(["-stream_loop", "-1", "-t", f"{total_dur + 0.5:.3f}", "-i", str(bgm_path)])
            bgm_already_trimmed = False

        if ticks_wav is not None and ticks_wav.exists():
            mux_cmd.extend(["-i", str(ticks_wav)])
            bgm_filter = (
                "[1:a]aresample=44100,aformat=channel_layouts=stereo[bgm];"
                if bgm_already_trimmed
                else (
                    f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.88,"
                    f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_st:.2f}:d=0.85[bgm];"
                )
            )
            af = (
                f"{bgm_filter}"
                f"[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.30[tk];"
                f"[bgm][tk]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
            )
            mux_cmd.extend(["-filter_complex", af, "-map", "0:v:0", "-map", "[aout]"])
        elif bgm_already_trimmed:
            mux_cmd.extend(["-map", "0:v:0", "-map", "1:a:0"])
        else:
            af = (
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.92,"
                f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_st:.2f}:d=0.85[aout]"
            )
            mux_cmd.extend(["-filter_complex", af, "-map", "0:v:0", "-map", "[aout]"])
        mux_cmd.extend(["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"])
    elif ticks_wav is not None and ticks_wav.exists():
        mux_cmd.extend(["-i", str(ticks_wav), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k"])
    else:
        mux_cmd.extend(["-map", "0:v:0", "-c:v", "copy", "-an"])

    mux_cmd.extend(["-t", f"{total_dur:.3f}", "-movflags", "+faststart", str(output_mp4)])
    mres = subprocess.run(mux_cmd, capture_output=True, text=True, check=False, timeout=90)
    if mres.returncode != 0 or not output_mp4.exists() or output_mp4.stat().st_size < 10000:
        raise RuntimeError(f"Erreur mux audio Balle Satisfaisante : {mres.stderr[-300:]}")

    # Extract crisp vibrant thumbnail from ~28% into the vortex spiral
    thumb_t = max(1.0, min(action_dur * 0.35, total_dur - 1.0))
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

    return output_mp4, output_thumb, round(total_dur, 2), eff_reveal
