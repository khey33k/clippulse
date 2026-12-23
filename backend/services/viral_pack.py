import io
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import qrcode
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageStat

from services.editor import _find_bold_font_path, _wrap_text_lines, resolve_ffmpeg_bin


def detect_lan_ip() -> str:
    """Returns the Mac's local Wi-Fi IPv4 address (e.g. 192.168.1.30) for iPhone QR transfer."""
    sock: Optional[socket.socket] = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(1.0)
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def generate_qr_png_bytes(url: str) -> bytes:
    """Generates a razor-sharp scannable PNG QR code for instant iPhone 18 Pro MP4 download."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#090910", back_color="#FFFFFF").convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _score_cover_candidate(img: Image.Image) -> float:
    """Scores a candidate video frame for thumbnail appeal (brightness, sharpness, color)."""
    small = img.convert("RGB").resize((216, 384), Image.Resampling.BILINEAR)
    gray = small.convert("L")
    luma_stat = ImageStat.Stat(gray)
    mean_luma = float(luma_stat.mean[0])
    std_luma = float(luma_stat.stddev[0])

    # Reject near-black / blown-out fade frames strongly
    if mean_luma < 18 or mean_luma > 242:
        return -100.0
    brightness_score = max(0.0, 1.0 - abs(mean_luma - 118.0) / 118.0) * 35.0
    contrast_score = min(40.0, std_luma * 0.72)

    edges = gray.filter(ImageFilter.FIND_EDGES)
    sharpness_score = min(35.0, float(ImageStat.Stat(edges).mean[0]) * 1.45)

    hsv = small.convert("HSV")
    sat_mean = float(ImageStat.Stat(hsv).mean[1])
    color_score = min(20.0, sat_mean * 0.16)
    return brightness_score + contrast_score + sharpness_score + color_score


def _probe_video_duration(video_path: Path) -> float:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return 0.0
    try:
        pr = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=8,
        )
        return max(0.0, float((pr.stdout or "0").strip()))
    except Exception:
        return 0.0


def extract_cover_frame_at_pct(
    video_path: Optional[Path],
    frame_pct: float,
) -> Optional[Image.Image]:
    """Extracts a single clean hero frame at `frame_pct` (0.0..1.0) of the video."""
    if not video_path or not video_path.exists() or video_path.stat().st_size < 20000:
        return None
    duration = _probe_video_duration(video_path)
    if duration <= 1.0:
        return None
    pct = max(0.03, min(0.96, float(frame_pct)))
    ts = max(0.2, duration * pct)
    ffmpeg_bin = resolve_ffmpeg_bin()
    tmp_dir = Path(tempfile.mkdtemp(prefix="cp_cov_pct_"))
    try:
        out_f = tmp_dir / "frame.jpg"
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(out_f),
            ],
            capture_output=True,
            check=False,
            timeout=12,
        )
        if res.returncode == 0 and out_f.exists() and out_f.stat().st_size > 2000:
            with Image.open(out_f) as raw:
                return raw.convert("RGB")
    except Exception:
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return None


def extract_cover_candidate_frames(
    video_path: Optional[Path],
    fallback_thumb: Optional[Path],
    out_dir: Path,
    count: int = 6,
) -> List[Dict[str, Any]]:
    """
    Extracts `count` (default 6) evenly-spaced vertical 9:16 preview frames along
    the clip timeline so the user can visually pick the exact hero frame for their miniature.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pcts = [0.08, 0.24, 0.40, 0.56, 0.72, 0.88][: max(1, min(8, count))]
    duration = _probe_video_duration(video_path) if (video_path and video_path.exists()) else 0.0
    ffmpeg_bin = resolve_ffmpeg_bin()
    candidates: List[Dict[str, Any]] = []

    if video_path and video_path.exists() and duration > 1.2:
        tmp_dir = Path(tempfile.mkdtemp(prefix="cp_cands_"))
        try:
            for idx, pct in enumerate(pcts):
                ts = max(0.2, min(duration - 0.2, duration * pct))
                raw_jpg = tmp_dir / f"raw_{idx}.jpg"
                res = subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-ss",
                        f"{ts:.2f}",
                        "-i",
                        str(video_path),
                        "-frames:v",
                        "1",
                        "-q:v",
                        "3",
                        str(raw_jpg),
                    ],
                    capture_output=True,
                    check=False,
                    timeout=12,
                )
                if res.returncode != 0 or not raw_jpg.exists() or raw_jpg.stat().st_size < 1500:
                    continue
                try:
                    with Image.open(raw_jpg) as raw_im:
                        rgb = raw_im.convert("RGB")
                        sc = _score_cover_candidate(rgb)
                        # Crop/resize clean 9:16 preview tile (320x568)
                        pw, ph = 320, 568
                        scale = max(pw / rgb.width, ph / rgb.height)
                        nw, nh = int(rgb.width * scale), int(rgb.height * scale)
                        tile = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
                        x0, y0 = (nw - pw) // 2, (nh - ph) // 2
                        tile = tile.crop((x0, y0, x0 + pw, y0 + ph))
                        fname = f"f{idx}.jpg"
                        tile.save(out_dir / fname, format="JPEG", quality=86, optimize=True)
                        candidates.append(
                            {
                                "index": idx,
                                "pct": round(pct, 3),
                                "time_sec": round(ts, 1),
                                "filename": fname,
                                "score": round(max(0.0, sc), 1),
                                "is_best": False,
                            }
                        )
                except Exception:
                    continue
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    if not candidates and fallback_thumb and fallback_thumb.exists():
        try:
            with Image.open(fallback_thumb) as raw_im:
                rgb = raw_im.convert("RGB")
                pw, ph = 320, 568
                scale = max(pw / rgb.width, ph / rgb.height)
                nw, nh = int(rgb.width * scale), int(rgb.height * scale)
                tile = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
                x0, y0 = (nw - pw) // 2, (nh - ph) // 2
                tile = tile.crop((x0, y0, x0 + pw, y0 + ph))
                fname = "f0.jpg"
                tile.save(out_dir / fname, format="JPEG", quality=86, optimize=True)
                candidates.append(
                    {
                        "index": 0,
                        "pct": 0.44,
                        "time_sec": 0.0,
                        "filename": fname,
                        "score": 80.0,
                        "is_best": True,
                    }
                )
        except Exception:
            pass

    if candidates:
        best_i = max(range(len(candidates)), key=lambda i: candidates[i]["score"])
        candidates[best_i]["is_best"] = True
    return candidates


def extract_best_cover_frame(
    video_path: Optional[Path],
    fallback_thumb: Optional[Path],
) -> Optional[Image.Image]:
    """
    Samples 3 candidate frames (18%, 44%, 68%) from the rendered MP4 to pick the
    sharpest, best-lit hero frame for the 9:16 miniature (avoiding dark intro fades).
    Falls back cleanly to `fallback_thumb` when video probing isn't available.
    """
    best_img: Optional[Image.Image] = None
    best_score = -1e9

    if fallback_thumb and fallback_thumb.exists():
        try:
            with Image.open(fallback_thumb) as raw:
                cand = raw.convert("RGB")
                best_img = cand
                best_score = _score_cover_candidate(cand)
        except Exception:
            pass

    if not video_path or not video_path.exists() or video_path.stat().st_size < 20000:
        return best_img

    ffmpeg_bin = resolve_ffmpeg_bin()
    duration = _probe_video_duration(video_path)

    if duration <= 2.0:
        return best_img

    sample_times = [
        max(0.8, duration * 0.18),
        max(1.5, duration * 0.44),
        max(2.2, duration * 0.68),
    ]
    tmp_dir = Path(tempfile.mkdtemp(prefix="cp_cover_"))
    try:
        for idx, ts in enumerate(sample_times):
            out_f = tmp_dir / f"f{idx}.jpg"
            res = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss",
                    f"{ts:.2f}",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "3",
                    str(out_f),
                ],
                capture_output=True,
                check=False,
                timeout=12,
            )
            if res.returncode == 0 and out_f.exists() and out_f.stat().st_size > 2000:
                try:
                    with Image.open(out_f) as raw:
                        cand = raw.convert("RGB")
                        sc = _score_cover_candidate(cand)
                        if sc > best_score:
                            best_score = sc
                            best_img = cand
                except Exception:
                    pass
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return best_img


def _mode_badge_and_accent(
    montage_mode: str,
    title: str,
    viral_score: int,
) -> Tuple[str, Tuple[int, int, int], Tuple[int, int, int]]:
    """Returns (badge_label, primary_rgb, highlight_rgb) tailored to the clip's mode."""
    pm = re.search(r"partie\s+(\d+)\s*/\s*(\d+)", title or "", re.I)
    if pm:
        return (
            f"PARTIE {pm.group(1)} / {pm.group(2)}",
            (254, 44, 85),
            (250, 204, 21),
        )
    mode_map = {
        "reportage_series": ("SÉRIE REPORTAGE", (254, 44, 85), (250, 204, 21)),
        "edit_core": ("EDIT • CORE", (37, 244, 238), (254, 44, 85)),
        "satisfying_ball": ("SATISFAISANT 100%", (37, 244, 238), (250, 204, 21)),
        "story_voiceover": ("HISTOIRE VRAIE", (245, 158, 11), (250, 204, 21)),
        "music_breakdown": ("DÉCRYPTAGE CLIP", (168, 85, 247), (37, 244, 238)),
        "motion_2d": ("MORALE CACHÉE", (245, 158, 11), (37, 244, 238)),
    }
    if montage_mode in mode_map:
        return mode_map[montage_mode]
    score_val = max(70, min(99, int(viral_score or 92)))
    return (f"TOP MOMENT • {score_val}/100", (254, 44, 85), (250, 204, 21))


COVER_THEME_PRESETS: Dict[str, Dict[str, Any]] = {
    "cinema": {
        "contrast": 1.13,
        "color": 1.18,
        "sharpness": 1.15,
        "base_floor": 16.0,
        "top_peak": 160.0,
        "bot_peak": 224.0,
        "glow_alpha": 58,
        "font_size": 86,
        "stroke_w": 8,
    },
    "impact": {
        "contrast": 1.20,
        "color": 1.26,
        "sharpness": 1.22,
        "base_floor": 24.0,
        "top_peak": 182.0,
        "bot_peak": 236.0,
        "glow_alpha": 78,
        "font_size": 94,
        "stroke_w": 10,
    },
    "clean": {
        "contrast": 1.08,
        "color": 1.10,
        "sharpness": 1.12,
        "base_floor": 12.0,
        "top_peak": 135.0,
        "bot_peak": 205.0,
        "glow_alpha": 28,
        "font_size": 78,
        "stroke_w": 6,
    },
    "reportage": {
        "contrast": 1.16,
        "color": 1.12,
        "sharpness": 1.18,
        "base_floor": 20.0,
        "top_peak": 175.0,
        "bot_peak": 235.0,
        "glow_alpha": 72,
        "font_size": 88,
        "stroke_w": 9,
        "accent": (220, 38, 38),
        "highlight": (250, 204, 21),
        "badge_fallback": "REPORTAGE CHOC",
    },
    "mindset": {
        "contrast": 1.18,
        "color": 0.92,
        "sharpness": 1.16,
        "base_floor": 28.0,
        "top_peak": 185.0,
        "bot_peak": 240.0,
        "glow_alpha": 54,
        "font_size": 82,
        "stroke_w": 7,
        "accent": (234, 179, 8),
        "highlight": (253, 224, 71),
        "badge_fallback": "MINDSET • ELITE",
    },
    "foot_neon": {
        "contrast": 1.20,
        "color": 1.28,
        "sharpness": 1.24,
        "base_floor": 16.0,
        "top_peak": 165.0,
        "bot_peak": 230.0,
        "glow_alpha": 82,
        "font_size": 90,
        "stroke_w": 9,
        "accent": (16, 185, 129),
        "highlight": (37, 244, 238),
        "badge_fallback": "EDIT FOOT • PRO",
    },
    "balle_neon": {
        "contrast": 1.18,
        "color": 1.32,
        "sharpness": 1.20,
        "base_floor": 14.0,
        "top_peak": 150.0,
        "bot_peak": 226.0,
        "glow_alpha": 88,
        "font_size": 88,
        "stroke_w": 8,
        "accent": (168, 85, 247),
        "highlight": (37, 244, 238),
        "badge_fallback": "SATISFAISANT 100%",
    },
}


def generate_clip_cover_jpg(
    thumb_path: Optional[Path],
    title: str,
    hook_text: str,
    watermark_text: str,
    out_jpg: Path,
    *,
    video_path: Optional[Path] = None,
    montage_mode: str = "best_moments",
    viral_score: int = 92,
    style: str = "cinema",
    custom_text: Optional[str] = None,
    frame_pct: Optional[float] = None,
) -> Path:
    """
    Renders a scroll-stopping 1080x1920 vertical miniature (TikTok / Reels / Shorts cover)
    framed strictly inside TikTok's 3:4 profile grid safe zone so faces remain clear and
    headlines pop even on tiny mobile thumbnails.
    Supports 7 niche themes (`cinema`, `impact`, `clean`, `reportage`, `mindset`,
    `foot_neon`, `balle_neon`) and explicit timeline frame selection (`frame_pct`).
    """
    w, h = 1080, 1920
    cover_style = (style or "cinema").strip().lower()
    if cover_style not in COVER_THEME_PRESETS:
        cover_style = "cinema"
    theme = COVER_THEME_PRESETS[cover_style]

    hero = None
    if frame_pct is not None and video_path is not None:
        hero = extract_cover_frame_at_pct(video_path=video_path, frame_pct=frame_pct)
    if hero is None:
        hero = extract_best_cover_frame(video_path=video_path, fallback_thumb=thumb_path)

    if hero is not None:
        scale = max(w / hero.width, h / hero.height)
        nw, nh = int(hero.width * scale), int(hero.height * scale)
        im = hero.resize((nw, nh), Image.Resampling.LANCZOS)
        x0 = (nw - w) // 2
        y0 = (nh - h) // 2
        im = im.crop((x0, y0, x0 + w, y0 + h))
        im = ImageEnhance.Contrast(im).enhance(theme["contrast"])
        im = ImageEnhance.Color(im).enhance(theme["color"])
        im = ImageEnhance.Sharpness(im).enhance(theme["sharpness"])
        base = im.convert("RGBA")
    else:
        base = Image.new("RGBA", (w, h), (10, 12, 22, 255))

    badge_label, accent_rgb, highlight_rgb = _mode_badge_and_accent(
        montage_mode=montage_mode, title=title, viral_score=viral_score
    )
    if "accent" in theme:
        accent_rgb = theme["accent"]
    if "highlight" in theme:
        highlight_rgb = theme["highlight"]
    if "badge_fallback" in theme and not re.search(r"partie\s+\d+\s*/\s*\d+", badge_label, re.I):
        badge_label = theme["badge_fallback"]

    # Silky-smooth continuous top & bottom gradient vignette (zero horizontal seam lines!)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    def _smoothstep(edge0: float, edge1: float, x: float) -> float:
        t = max(0.0, min(1.0, (x - edge0) / max(1e-6, edge1 - edge0)))
        return t * t * (3.0 - 2.0 * t)

    base_floor = float(theme["base_floor"])
    top_peak = float(theme["top_peak"])
    bot_peak = float(theme["bot_peak"])
    for y in range(h):
        u = y / float(h)
        top_w = 1.0 - _smoothstep(0.0, 0.30, u)
        bot_w = _smoothstep(0.44, 0.96, u)
        a = int(base_floor + top_peak * top_w + bot_peak * bot_w)
        od.line([(0, y), (w, y)], fill=(5, 6, 12, min(238, max(0, a))))
    base = Image.alpha_composite(base, ov)

    # Subtle colored ambient rim glow behind the headline zone
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        [w // 2 - 460, 960, w // 2 + 460, 1480],
        fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], int(theme["glow_alpha"])),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=95))
    base = Image.alpha_composite(base, glow)

    draw = ImageDraw.Draw(base)
    fp = _find_bold_font_path()
    load_f = lambda sz: ImageFont.truetype(fp, sz) if fp else ImageFont.load_default()

    # Clean up raw headline text (strip "Partie X/Y —" prefix if already shown in top badge)
    raw_headline = (custom_text or hook_text or title or "CLIP VIRAL").strip()
    if re.search(r"partie\s+\d+\s*/\s*\d+", badge_label, re.I):
        stripped = re.sub(r"^partie\s+\d+\s*/\s*\d+\s*[—\-:|•]*\s*", "", raw_headline, flags=re.I).strip()
        if len(stripped) >= 4:
            raw_headline = stripped
    display_txt = (
        re.sub(r"[^\w\s!?.,:'’\-€$%#/+@°À-ÖØ-öø-ÿŒœ]", "", raw_headline.upper()).strip()
        or "CLIP VIRAL"
    )

    # Top badge pill inside TikTok 3:4 profile grid safe zone (y ≈ 380)
    badge_font = load_f(34)
    bbb = draw.textbbox((0, 0), badge_label, font=badge_font)
    btw = bbb[2] - bbb[0]
    bth = bbb[3] - bbb[1]
    bx0 = (w - btw) // 2 - 34
    bx1 = (w + btw) // 2 + 34
    by0 = 370
    by1 = by0 + bth + 30
    if cover_style in ("clean", "mindset"):
        draw.rounded_rectangle(
            [bx0, by0, bx1, by1],
            radius=28,
            fill=(10, 12, 22, 200),
            outline=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 235) if cover_style == "mindset" else (255, 255, 255, 190),
            width=3,
        )
        badge_txt_col = (highlight_rgb[0], highlight_rgb[1], highlight_rgb[2], 255) if cover_style == "mindset" else (255, 255, 255, 255)
    else:
        draw.rounded_rectangle(
            [bx0, by0, bx1, by1],
            radius=28,
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 242),
            outline=(255, 255, 255, 210),
            width=3,
        )
        badge_txt_col = (10, 10, 16, 255) if sum(accent_rgb) > 420 else (255, 255, 255, 255)
    draw.text(
        ((w - btw) // 2 - bbb[0], by0 + 15 - bbb[1]),
        badge_label,
        font=badge_font,
        fill=badge_txt_col,
    )

    # Auto-sized bold headline in lower-middle 3:4 safe zone (y ≈ 1040..1360)
    f_size = int(theme["font_size"])
    font = load_f(f_size)
    max_text_w = 900
    lines = _wrap_text_lines(display_txt, draw, font, max_width=max_text_w, max_lines=3) or ["CLIP VIRAL"]
    while f_size > 48:
        max_w = max(
            (draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0])
            for ln in lines
        )
        if max_w <= max_text_w:
            break
        f_size -= 6
        font = load_f(f_size)
        lines = _wrap_text_lines(display_txt, draw, font, max_width=max_text_w, max_lines=3) or ["CLIP VIRAL"]

    metrics = [draw.textbbox((0, 0), ln, font=font) for ln in lines]
    line_hs = [bb[3] - bb[1] for bb in metrics]
    gap = 22
    total_h = sum(line_hs) + gap * max(0, len(lines) - 1)
    y_cur = max(920, 1190 - total_h // 2)

    if cover_style == "clean":
        max_tw = max((bb[2] - bb[0]) for bb in metrics)
        draw.rounded_rectangle(
            [(w - max_tw) // 2 - 44, y_cur - 34, (w + max_tw) // 2 + 44, y_cur + total_h + 34],
            radius=32,
            fill=(8, 10, 18, 178),
            outline=(255, 255, 255, 110),
            width=3,
        )

    stroke_w = int(theme["stroke_w"])
    for idx, ln in enumerate(lines):
        bb = metrics[idx]
        lw = bb[2] - bb[0]
        tx = (w - lw) // 2 - bb[0]
        ty = y_cur - bb[1]
        is_highlight = (idx == len(lines) - 1 and len(lines) > 1) or (
            cover_style in ("impact", "mindset") and idx == 0 and len(lines) == 1
        )
        col = (highlight_rgb[0], highlight_rgb[1], highlight_rgb[2], 255) if is_highlight else (255, 255, 255, 255)
        draw.text((tx, ty + 8), ln, font=font, fill=(0, 0, 0, 210), stroke_width=stroke_w + 3, stroke_fill=(0, 0, 0, 210))
        draw.text((tx, ty), ln, font=font, fill=col, stroke_width=stroke_w, stroke_fill=(6, 6, 12, 255))
        y_cur += line_hs[idx] + gap

    # Subtle accent divider bar under headline
    bar_y = min(1455, y_cur + 14)
    draw.rounded_rectangle(
        [w // 2 - 80, bar_y, w // 2 + 80, bar_y + 8],
        radius=4,
        fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 235),
    )

    # Clean bottom watermark signature pill (safe above TikTok bottom UI)
    wm = (watermark_text or "").strip() or "@clip.rd54"
    wm_font = load_f(36)
    wbb = draw.textbbox((0, 0), wm, font=wm_font)
    wtw = wbb[2] - wbb[0]
    wth = wbb[3] - wbb[1]
    wy0 = 1545
    draw.rounded_rectangle(
        [(w - wtw) // 2 - 30, wy0, (w + wtw) // 2 + 30, wy0 + wth + 26],
        radius=26,
        fill=(10, 12, 22, 200),
        outline=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 195),
        width=3,
    )
    draw.text(
        ((w - wtw) // 2 - wbb[0], wy0 + 13 - wbb[1]),
        wm,
        font=wm_font,
        fill=(255, 255, 255, 255),
    )

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_jpg, format="JPEG", quality=94, optimize=True)
    return out_jpg


def _call_gemini_json(prompt: str) -> Optional[Dict[str, Any]]:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
    try:
        with httpx.Client(timeout=35.0) as client:
            r = client.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.75, "responseMimeType": "application/json"},
                },
            )
            r.raise_for_status()
            raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
            m = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if m:
                return json.loads(m.group(0))
    except Exception:
        return None
    return None


def generate_ab_hooks(
    title: str,
    transcript_excerpt: str,
    current_hook: str,
) -> Dict[str, Any]:
    """
    Generates 3 scored TikTok 3-second Hook variants (Curiosité / Fait Choc / Controverse)
    plus an engagement-boosting First Comment ready to paste on TikTok!
    """
    prompt = f"""
Tu es un expert viral TikTok France (millions de vues).
Pour ce clip :
- Titre : "{title}"
- Accroche actuelle : "{current_hook}"
- Extrait : "{transcript_excerpt[:600]}"

Génère exactement 3 variantes de HOOKS A/B ultra-percutants (5 à 8 mots max, parfaits à afficher en haut de la vidéo pendant les 3 premières secondes) + 1 premier commentaire piège qui déclenche les débats dans les commentaires TikTok.

Réponds en JSON strict :
{{
  "hooks": [
    {{
      "angle": "Curiosité",
      "hook_text": "Hook court et intrigant",
      "score": 96,
      "why": "Explication courte (1 phrase) de pourquoi ça stoppe le scroll"
    }},
    {{
      "angle": "Fait Choc",
      "hook_text": "Hook choc avec chiffre ou contraste",
      "score": 98,
      "why": "Explication courte"
    }},
    {{
      "angle": "Controverse",
      "hook_text": "Hook qui divise et fait réagir",
      "score": 94,
      "why": "Explication courte"
    }}
  ],
  "first_comment": "Question courte et polarisante à épingler en 1er commentaire 👇"
}}
"""
    res = _call_gemini_json(prompt)
    if res and isinstance(res.get("hooks"), list) and len(res["hooks"]) >= 3:
        normalized_hooks: List[Dict[str, Any]] = []
        default_angles = ("Curiosité", "Fait Choc", "Controverse")
        for idx, h in enumerate(res["hooks"][:3]):
            if not isinstance(h, dict):
                continue
            htxt = str(h.get("hook_text") or "").strip()
            if not htxt:
                continue
            try:
                sc = max(70, min(99, int(h.get("score", 94))))
            except (TypeError, ValueError):
                sc = 94
            normalized_hooks.append(
                {
                    "angle": str(h.get("angle") or default_angles[idx]).strip(),
                    "hook_text": htxt,
                    "score": sc,
                    "why": str(h.get("why") or "Hook optimisé pour stopper le scroll.").strip(),
                }
            )
        if len(normalized_hooks) >= 3:
            first_comment = str(
                res.get("first_comment")
                or "Honnêtement, tu aurais réagi comment à sa place ? Dis-le en commentaire 👇"
            ).strip()
            return {"hooks": normalized_hooks, "first_comment": first_comment}

    base = title[:42].strip() or "ce moment fou"
    return {
        "hooks": [
            {
                "angle": "Curiosité",
                "hook_text": f"Personne n'a remarqué ça sur {base}",
                "score": 95,
                "why": "Crée un effet de manque d'information dès la 1re seconde.",
            },
            {
                "angle": "Fait Choc",
                "hook_text": f"La vérité cachée derrière {base}",
                "score": 97,
                "why": "Promet une révélation directe qui maintient la rétention jusqu'à la fin.",
            },
            {
                "angle": "Controverse",
                "hook_text": f"Il a 100% raison ou il abuse ?",
                "score": 93,
                "why": "Force le spectateur à choisir un camp et commenter.",
            },
        ],
        "first_comment": "Honnêtement, tu aurais réagi comment à sa place ? Dis-le en commentaire 👇",
    }


def generate_series_episodes(
    theme: str,
    mode: str,
    episode_count: int = 5,
) -> List[Dict[str, str]]:
    """
    Plans a cohesive multi-episode TikTok series (PARTIE 1/N .. PARTIE N/N)
    ready to be batch-rendered and auto-scheduled 1/day!
    """
    n = max(2, min(7, episode_count))
    style_hint = (
        "paraboles psychologiques style MoraleCachée"
        if mode == "motion_2d"
        else "histoires vraies/fascinantes racontées en voix off"
    )
    prompt = f"""
Planifie une SÉRIE TIKTOK VIRALE de exactement {n} épisodes ({style_hint}) autour du thème :
"{theme}"

Chaque épisode doit être différent, ultra-captivant, numéroté "ÉPISODE 1/{n}", "ÉPISODE 2/{n}", etc., avec une accroche qui donne envie de s'abonner pour le lendemain.
Réponds UNIQUEMENT en JSON :
{{
  "episodes": [
    {{
      "episode_num": 1,
      "topic": "PARTIE 1/{n} : Titre précis et unique de l'épisode 1",
      "hook": "PARTIE 1/{n} — HOOK COURT"
    }}
  ]
}}
"""
    res = _call_gemini_json(prompt)
    if res and isinstance(res.get("episodes"), list) and len(res["episodes"]) >= 2:
        return res["episodes"][:n]

    return [
        {
            "episode_num": i + 1,
            "topic": f"PARTIE {i + 1}/{n} : {theme} — Secret #{i + 1}",
            "hook": f"PARTIE {i + 1}/{n} — {theme[:32].upper()}",
        }
        for i in range(n)
    ]
