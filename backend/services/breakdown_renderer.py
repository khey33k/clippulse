"""
Editorial Music Breakdown Visual Renderer (30fps @decode.rap Documentary Aesthetic).

Renders 9 distinct, studio-grade 9:16 visual templates alternating seamlessly between
real cinema-graded music video footage and a starry midnight-navy documentary stage:
  1. clip_hook / clip_scene  — Real 9:16 dark-graded clip + subtle ♪ ARTIST • SONG pill
  2. lyric_break             — Real clip at 100% song audio + golden italic serif lyrics
  3. polaroid_photo          — Starry navy stage + gently floating archival Polaroid card
  4. portrait_stat           — Full-bleed B&W editorial portrait + HUGE gold/white impact stat
  5. dual_compare            — Starry navy stage + twin glowing golden circular portraits
  6. quote_card              — Dimmed clip + sleek frosted glass editorial pull-quote box
  7. typography_reveal       — Kinetic giant word transform (A ↓ B), red X stamp, or stacked names
  8. vector_motion           — Starry navy stage + capsule pill + 30fps flat 2D vector / 3-layer SVG
  9. outro_question          — Dimmed artist shot + HUGE stacked gold/white engagement question
"""

from __future__ import annotations

import math
import os
import re
import subprocess
import urllib.parse
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from services.breakdown_themes import (
    build_vinyl_disc_rgba,
    draw_calendar_date_card,
    draw_corner_motif,
    draw_extra_vector_template,
    draw_floating_clip_icons,
    draw_red_stamp_on_rgba,
    draw_subscribe_cta_card,
    fetch_album_cover,
    get_theme_palette,
    make_themed_backdrop_frame,
)
from services.editor import _find_bold_font_path, ffmpeg_supports_videotoolbox, resolve_ffmpeg_bin
from services.morale_renderer import _composite_rgba_layer, clamp01, ease_out_cubic, lerp


# Editorial @decode.rap Palette (RGB)
NAVY_TOP = (8, 15, 34)
NAVY_MID = (16, 30, 60)
NAVY_BOT = (6, 11, 25)
GOLD = (244, 185, 59)
GOLD_SOFT = (246, 214, 134)
CRIMSON = (217, 43, 75)
CREAM = (242, 232, 207)
WHITE = (255, 255, 255)
DIM_SLATE = (92, 102, 122)

_WIKI_HEADERS = {
    "User-Agent": "ClipPulseEditorial/3.0 (https://github.com/khey33k/clippulse) httpx/0.27"
}


def _find_serif_italic_font() -> Optional[str]:
    candidates = [
        "/System/Library/Fonts/Supplemental/Georgia Italic.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf",
        "/System/Library/Fonts/NewYorkItalic.ttf",
        "/System/Library/Fonts/Supplemental/Baskerville.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return p
    return _find_bold_font_path()


def _find_condensed_impact_font() -> Optional[str]:
    candidates = [
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return p
    return _find_bold_font_path()


def load_breakdown_fonts(scale: float) -> Dict[str, Any]:
    bold_p = _find_bold_font_path()
    impact_p = _find_condensed_impact_font() or bold_p
    serif_p = _find_serif_italic_font() or bold_p

    def _f(path: Optional[str], sz: int):
        real_sz = max(12, int(round(sz * scale)))
        if path:
            try:
                return ImageFont.truetype(path, real_sz)
            except Exception:
                pass
        return ImageFont.load_default()

    return {
        "sub": _f(bold_p, 56),
        "pill": _f(bold_p, 26),
        "pill_lg": _f(bold_p, 32),
        "lyric": _f(serif_p, 42),
        "lyric_karaoke": _f(impact_p, 60),
        "quote": _f(serif_p, 44),
        "quote_sub": _f(bold_p, 20),
        "polaroid": _f(serif_p, 30),
        "stat": _f(impact_p, 126),
        "typo_xl": _f(impact_p, 134),
        "typo_lg": _f(impact_p, 108),
        "typo_serif": _f(serif_p, 66),
        "outro": _f(impact_p, 118),
        "wm": _f(bold_p, 26),
    }


@lru_cache(maxsize=4)
def _starry_navy_base(w: int, h: int) -> np.ndarray:
    """Precomputed deep starry midnight-navy radial backdrop (RGB uint8)."""
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    # Subtle soft radial spotlight slightly above center
    dist = np.sqrt(((xx - 0.5) * 1.15) ** 2 + ((yy - 0.42) * 0.95) ** 2)
    glow = np.clip(1.0 - dist * 1.12, 0.0, 1.0) ** 1.6

    bg = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        vert = NAVY_TOP[c] * (1.0 - yy) + NAVY_BOT[c] * yy
        bg[:, :, c] = vert + (NAVY_MID[c] - vert) * glow * 1.35

    # Deterministic starfield baked cleanly into backdrop
    rng = np.random.default_rng(202604)
    n_stars = 155
    sx = rng.integers(8, w - 8, size=n_stars)
    sy = rng.integers(8, h - 8, size=n_stars)
    sr = rng.choice([1, 1, 1, 2, 2], size=n_stars)
    sb = rng.uniform(0.28, 0.85, size=n_stars)
    img = np.clip(bg, 0, 255).astype(np.uint8)
    for x, y, r, b in zip(sx, sy, sr, sb):
        col = (int(195 * b), int(212 * b), int(245 * b))
        cv2.circle(img, (int(x), int(y)), int(r), col, -1, cv2.LINE_AA)
    return img


def make_starry_frame(w: int, h: int, abs_t: float) -> np.ndarray:
    frame = _starry_navy_base(w, h).copy()
    # Add 18 gently twinkling stars on top so background feels alive at 30fps
    for i in range(18):
        x = int(((i * 197 + 83) % 94 + 3) / 100.0 * w)
        y = int(((i * 313 + 47) % 92 + 4) / 100.0 * h)
        tw = 0.35 + 0.65 * abs(math.sin(abs_t * (1.2 + (i % 5) * 0.35) + i * 1.7))
        col = (int(220 * tw), int(232 * tw), int(255 * tw))
        r = 2 if (i % 4 == 0 and w >= 900) else 1
        cv2.circle(frame, (x, y), r, col, -1, cv2.LINE_AA)
    return frame


def fetch_archival_photo(
    query: str,
    out_jpg: Path,
    fallback_frame: Optional[Path] = None,
) -> Optional[Path]:
    """
    Fetches a real, crisp, watermark-free archival photo for any historical figure, movie,
    city, landmark, or artist via Wikipedia REST & PageImages APIs (0€, instant, reliable!).
    """
    clean_q = re.sub(r"\s+", " ", (query or "").strip())
    if not clean_q or len(clean_q) < 2:
        return fallback_frame if (fallback_frame and fallback_frame.exists()) else None

    if out_jpg.exists() and out_jpg.stat().st_size > 4000:
        return out_jpg

    def _download_image_url(img_url: str) -> Optional[Path]:
        if not img_url or ".svg" in img_url.lower():
            return None
        try:
            with httpx.Client(timeout=10.0, follow_redirects=True, headers=_WIKI_HEADERS) as client:
                r = client.get(img_url)
                if r.status_code == 200 and len(r.content) > 4000:
                    with Image.open(BytesIO(r.content)) as im:
                        im.load()
                        if im.width >= 200 and im.height >= 200:
                            out_jpg.parent.mkdir(parents=True, exist_ok=True)
                            im.convert("RGB").save(out_jpg, format="JPEG", quality=92)
                            return out_jpg
        except Exception:
            return None
        return None

    # 1. Exact page summary on FR & EN Wikipedia
    with httpx.Client(timeout=8.0, follow_redirects=True, headers=_WIKI_HEADERS) as client:
        for lang in ("fr", "en"):
            try:
                u = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(clean_q)}"
                r = client.get(u)
                if r.status_code == 200:
                    d = r.json()
                    for key in ("thumbnail", "originalimage"):
                        src = (d.get(key) or {}).get("source") or ""
                        if src and ".svg" not in src.lower():
                            # Request crisp ~800px thumb if wikimedia thumb URL
                            src = re.sub(r"/\d+px-", "/800px-", src)
                            saved = _download_image_url(src)
                            if saved:
                                return saved
            except Exception:
                continue

        # 2. Fuzzy Wikipedia search -> pageimages
        for lang in ("fr", "en"):
            try:
                r = client.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": clean_q,
                        "gsrlimit": 3,
                        "prop": "pageimages",
                        "piprop": "thumbnail",
                        "pithumbsize": 800,
                        "format": "json",
                    },
                )
                if r.status_code == 200:
                    pages = (r.json().get("query") or {}).get("pages") or {}
                    ordered = sorted(pages.values(), key=lambda x: int(x.get("index", 99)))
                    for pg in ordered:
                        src = (pg.get("thumbnail") or {}).get("source") or ""
                        saved = _download_image_url(src)
                        if saved:
                            return saved
            except Exception:
                continue

    return fallback_frame if (fallback_frame and fallback_frame.exists()) else None


def extract_artist_portrait(
    source_video: Path, timestamp: float, out_jpg: Path
) -> Optional[Path]:
    """Extracts a sharp, face-centered square frame of the artist directly from the real music video."""
    ffmpeg_bin = resolve_ffmpeg_bin()
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                f"{max(0.0, timestamp):.2f}",
                "-i",
                str(source_video),
                "-vframes",
                "1",
                "-q:v",
                "2",
                str(out_jpg),
            ],
            capture_output=True,
            check=False,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        return None
    if out_jpg.exists() and out_jpg.stat().st_size > 2000:
        return out_jpg
    return None


def _draw_song_pill(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    song_label: str,
    font: Any,
    scale: float,
    y_ratio: float = 0.145,
) -> None:
    """Draws the iconic @decode.rap subtle top pill:  — [ ♪ NINHO • MALCOLM ] —"""
    clean = re.sub(r"\s+", " ", (song_label or "").strip()).upper()[:36]
    if not clean:
        return
    txt = f"♪  {clean}"
    bb = draw.textbbox((0, 0), txt, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x = int(28 * scale)
    pad_y = int(12 * scale)
    cx = w // 2
    cy = int(h * y_ratio)
    x0 = cx - tw // 2 - pad_x
    x1 = cx + tw // 2 + pad_x
    y0 = cy - th // 2 - pad_y
    y1 = cy + th // 2 + pad_y

    # Subtle decorative hairline bars on left & right of pill
    bar_w = int(38 * scale)
    bar_gap = int(14 * scale)
    draw.line([(x0 - bar_gap - bar_w, cy), (x0 - bar_gap, cy)], fill=(255, 255, 255, 110), width=max(1, int(2 * scale)))
    draw.line([(x1 + bar_gap, cy), (x1 + bar_gap + bar_w, cy)], fill=(255, 255, 255, 110), width=max(1, int(2 * scale)))

    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=int(24 * scale),
        fill=(14, 18, 30, 210),
        outline=(255, 255, 255, 145),
        width=max(1, int(2 * scale)),
    )
    draw.text(
        (cx - tw // 2 - bb[0], cy - th // 2 - bb[1]),
        txt,
        font=font,
        fill=(255, 255, 255, 245),
    )


def _draw_top_capsule_pill(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    text: str,
    font: Any,
    scale: float,
    style: str = "dark",  # "dark" (NEW YORK • 1965) or "crimson" (SON ANCIEN MOUVEMENT)
    y_ratio: float = 0.205,
) -> None:
    clean = re.sub(r"\s+", " ", (text or "").strip()).upper()[:34]
    if not clean:
        return
    bb = draw.textbbox((0, 0), clean, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x = int(32 * scale)
    pad_y = int(14 * scale)
    cx = w // 2
    cy = int(h * y_ratio)
    x0, x1 = cx - tw // 2 - pad_x, cx + tw // 2 + pad_x
    y0, y1 = cy - th // 2 - pad_y, cy + th // 2 + pad_y

    if style == "crimson":
        fill_col = (*CRIMSON, 245)
        outline_col = (255, 110, 130, 210)
    else:
        fill_col = (15, 24, 46, 225)
        outline_col = (255, 255, 255, 175)

    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=int(28 * scale),
        fill=fill_col,
        outline=outline_col,
        width=max(2, int(2.5 * scale)),
    )
    draw.text(
        (cx - tw // 2 - bb[0], cy - th // 2 - bb[1]),
        clean,
        font=font,
        fill=(255, 255, 255, 255),
    )


def _draw_editorial_subtitle(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    text: str,
    highlight_words: List[str],
    font: Any,
    scale: float,
    y_ratio: float = 0.675,
    accent_rgb: Tuple[int, int, int] = GOLD,
) -> None:
    """
    Signature @decode.rap clean editorial subtitles:
    Bold pure white text, 1-2 keywords highlighted in warm gold (#F4B93B), subtle soft shadow.
    """
    clean_t = (text or "").strip()
    if not clean_t:
        return

    hi_set = {
        hw.strip(".,!?;:\"'«»()").lower()
        for hw in (highlight_words or [])
        if len(hw.strip(".,!?;:\"'«»()")) >= 3
    }
    words = clean_t.split()
    max_w = int(w * 0.84)
    lines: List[List[str]] = []
    cur: List[str] = []
    for wd in words:
        cand = " ".join(cur + [wd])
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= max_w or not cur:
            cur.append(wd)
        else:
            lines.append(cur)
            cur = [wd]
    if cur:
        lines.append(cur)
    lines = lines[:2]

    space_w = int(16 * scale)
    line_h = int(72 * scale)
    total_h = line_h * len(lines)
    y = int(h * y_ratio) - total_h // 2
    sh = max(2, int(4 * scale))

    for ln in lines:
        widths = [
            draw.textbbox((0, 0), wd, font=font)[2] - draw.textbbox((0, 0), wd, font=font)[0]
            for wd in ln
        ]
        total_w = sum(widths) + space_w * max(0, len(ln) - 1)
        x = (w - total_w) // 2
        for idx, wd in enumerate(ln):
            w_norm = wd.strip(".,!?;:\"'«»()").lower()
            is_hi = w_norm in hi_set or any(len(hw) >= 4 and hw in w_norm for hw in hi_set)
            fill = (*accent_rgb, 255) if is_hi else (255, 255, 255, 255)
            # Clean soft shadow + subtle crisp stroke (no clunky cartoon outline!)
            draw.text((x, y + sh), wd, font=font, fill=(0, 0, 0, 195), stroke_width=max(2, int(3 * scale)), stroke_fill=(0, 0, 0, 170))
            draw.text((x, y), wd, font=font, fill=fill, stroke_width=max(1, int(2 * scale)), stroke_fill=(0, 0, 0, 165))
            x += widths[idx] + space_w
        y += line_h


def _draw_watermark(draw: ImageDraw.ImageDraw, w: int, h: int, watermark: str, font: Any, scale: float) -> None:
    wm = (watermark or "").strip()
    if not wm:
        return
    bb = draw.textbbox((0, 0), wm, font=font)
    tw = bb[2] - bb[0]
    x = (w - tw) // 2 - bb[0]
    y = int(h * 0.918)
    draw.text((x, y + 2), wm, font=font, fill=(0, 0, 0, 175))
    draw.text((x, y), wm, font=font, fill=(235, 240, 248, 225), stroke_width=max(1, int(2 * scale)), stroke_fill=(0, 0, 0, 150))


def _fit_cover_pil(im: Image.Image, tw: int, th: int, zoom: float = 1.0) -> Image.Image:
    sw, sh = im.size
    sc = max(tw / float(max(1, sw)), th / float(max(1, sh))) * zoom
    nw, nh = max(tw, int(round(sw * sc))), max(th, int(round(sh * sc)))
    resized = im.resize((nw, nh), Image.Resampling.BILINEAR)
    x0 = (nw - tw) // 2
    y0 = max(0, int((nh - th) * 0.32))  # Bias slightly upward for human portraits!
    return resized.crop((x0, y0, x0 + tw, y0 + th))


def _prepare_circular_portrait(im: Image.Image, diam: int, border_px: int, gold_glow: bool = True) -> Image.Image:
    pad = border_px * 3
    canvas = Image.new("RGBA", (diam + pad * 2, diam + pad * 2), (0, 0, 0, 0))
    if gold_glow:
        gl = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl)
        gd.ellipse([pad - border_px, pad - border_px, pad + diam + border_px, pad + diam + border_px], fill=(*GOLD, 165))
        gl = gl.filter(ImageFilter.GaussianBlur(radius=max(6, border_px * 2)))
        canvas = Image.alpha_composite(canvas, gl)

    sq = _fit_cover_pil(im.convert("RGB"), diam, diam, zoom=1.08).convert("RGBA")
    mask = Image.new("L", (diam, diam), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, diam - 1, diam - 1], fill=255)
    circ = Image.new("RGBA", (diam, diam), (0, 0, 0, 0))
    circ.paste(sq, (0, 0), mask)
    canvas.alpha_composite(circ, (pad, pad))

    bd = ImageDraw.Draw(canvas)
    bd.ellipse([pad, pad, pad + diam - 1, pad + diam - 1], outline=(*GOLD_SOFT, 255), width=border_px)
    return canvas


def _build_polaroid_card(photo: Image.Image, caption: str, card_w: int, font: Any, scale: float) -> Image.Image:
    border = int(26 * scale)
    bot_pad = int(86 * scale)
    photo_sz = card_w - border * 2
    card_h = photo_sz + border + bot_pad

    # Classic crisp white archival Polaroid card
    card = Image.new("RGBA", (card_w, card_h), (248, 247, 242, 255))
    bw = ImageEnhance.Contrast(photo.convert("L")).enhance(1.18).convert("RGB")
    fitted = _fit_cover_pil(bw, photo_sz, photo_sz, zoom=1.06)
    card.paste(fitted.convert("RGBA"), (border, border))

    cd = ImageDraw.Draw(card)
    cd.rectangle([border, border, border + photo_sz, border + photo_sz], outline=(215, 212, 204, 255), width=2)
    cap = (caption or "").strip()[:30]
    if cap:
        bb = cd.textbbox((0, 0), cap, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (card_w - tw) // 2 - bb[0]
        ty = border + photo_sz + (bot_pad - th) // 2 - bb[1]
        cd.text((tx, ty), cap, font=font, fill=(44, 46, 54, 255))
    return card


def _draw_vector_template(
    frame_rgb: np.ndarray,
    template: str,
    p: float,
    abs_t: float,
    w: int,
    h: int,
    scale: float,
    svg_layers: Optional[Dict[str, np.ndarray]] = None,
    accent_rgb: Tuple[int, int, int] = GOLD,
    scene: Optional[Dict[str, Any]] = None,
) -> None:
    """Renders minimalist @decode.rap 30fps flat 2D vector scenes onto the themed documentary stage."""
    cx = w // 2
    cy = int(h * 0.435)
    intro = ease_out_cubic(clamp01(p / 0.25))

    # Prefer bespoke 3-layer animated SVG when available!
    if svg_layers:
        base_sz = float(min(w * 0.72, h * 0.38))
        if "bg" in svg_layers:
            _composite_rgba_layer(frame_rgb, svg_layers["bg"], cx, cy, base_sz * lerp(0.92, 1.04, p), alpha_mult=0.88 * intro)
        if "subject" in svg_layers:
            dy = lerp(36.0 * scale, 0.0, intro) + math.sin(abs_t * 2.4) * 6.0 * scale
            _composite_rgba_layer(frame_rgb, svg_layers["subject"], cx, cy, base_sz * lerp(0.94, 1.05, p), dy=dy, alpha_mult=intro)
        if "fx" in svg_layers:
            fdy = -math.sin(p * math.pi) * 14.0 * scale
            fa = clamp01((0.72 + 0.28 * abs(math.sin(abs_t * 3.8))) * intro)
            _composite_rgba_layer(frame_rgb, svg_layers["fx"], cx, cy, base_sz * (0.96 + 0.06 * math.sin(abs_t * 4.2)), dy=fdy, alpha_mult=fa)
        return

    tpl = (template or "spotlight_podium").strip().lower()
    if draw_extra_vector_template(frame_rgb, tpl, p, abs_t, w, h, scale, accent_rgb, scene or {}):
        return

    if tpl == "spotlight_podium":
        # Volumetric golden spotlight cone shining down on minimalist podium + mic (00:12 ref!)
        cone_top_y = int(h * 0.21)
        cone_bot_y = int(h * 0.56)
        beam_alpha = 0.14 * intro * (0.92 + 0.08 * math.sin(abs_t * 3.0))
        overlay = frame_rgb.copy()
        poly = np.array(
            [
                (cx - int(36 * scale), cone_top_y),
                (cx + int(36 * scale), cone_top_y),
                (cx + int(320 * scale), cone_bot_y),
                (cx - int(320 * scale), cone_bot_y),
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(overlay, [poly], (245, 224, 155), cv2.LINE_AA)
        frame_rgb[:] = cv2.addWeighted(overlay, beam_alpha, frame_rgb, 1.0 - beam_alpha, 0)

        # Podium body + golden lectern top + microphone
        py_base = int(h * 0.53 + lerp(28 * scale, 0.0, intro))
        pod_w_top, pod_w_bot, pod_h = int(165 * scale), int(115 * scale), int(155 * scale)
        podium_pts = np.array(
            [
                (cx - pod_w_top // 2, py_base - pod_h),
                (cx + pod_w_top // 2, py_base - pod_h),
                (cx + pod_w_bot // 2, py_base),
                (cx - pod_w_bot // 2, py_base),
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(frame_rgb, [podium_pts], (148, 86, 42), cv2.LINE_AA)
        top_pts = np.array(
            [
                (cx - int(116 * scale), py_base - pod_h - int(28 * scale)),
                (cx + int(116 * scale), py_base - pod_h - int(28 * scale)),
                (cx + int(90 * scale), py_base - pod_h + int(6 * scale)),
                (cx - int(90 * scale), py_base - pod_h + int(6 * scale)),
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(frame_rgb, [top_pts], GOLD, cv2.LINE_AA)
        # Mic stand + capsule
        mic_top = py_base - pod_h - int(105 * scale)
        cv2.line(frame_rgb, (cx, py_base - pod_h - int(26 * scale)), (cx, mic_top + int(18 * scale)), (185, 198, 220), max(4, int(8 * scale)), cv2.LINE_AA)
        cv2.ellipse(frame_rgb, (cx, mic_top), (int(18 * scale), int(30 * scale)), 0, 0, 360, (238, 242, 248), -1, cv2.LINE_AA)

    elif tpl == "group_highlight":
        # 5 minimalist person icons; center icon glows warm cream-white (00:18 / 00:30 ref!)
        n_icons = 5
        span = int(w * 0.76)
        x_start = cx - span // 2
        step = span // (n_icons - 1)
        base_y = int(h * 0.455)
        for i in range(n_icons):
            ix = x_start + i * step
            is_center = i == 2
            ic_intro = ease_out_cubic(clamp01((p - i * 0.04) / 0.25))
            sc_i = (1.16 if is_center else 0.88) * lerp(0.75, 1.0, ic_intro)
            col = CREAM if is_center else (92, 100, 118)
            hr = int(34 * scale * sc_i)
            hy = base_y - int(58 * scale * sc_i)
            cv2.circle(frame_rgb, (ix, hy), hr, col, -1, cv2.LINE_AA)
            bw = int(62 * scale * sc_i)
            bh = int(58 * scale * sc_i)
            cv2.ellipse(frame_rgb, (ix, base_y + int(22 * scale * sc_i)), (bw, bh), 0, 180, 360, col, -1, cv2.LINE_AA)

    elif tpl == "city_skyline":
        # Minimalist night city skyline with glowing golden windows (00:34 / 00:58 ref!)
        floor_y = int(h * 0.59)
        buildings = [
            (0.03, 0.11, 210), (0.15, 0.09, 140), (0.25, 0.12, 290),
            (0.39, 0.10, 185), (0.51, 0.13, 250), (0.66, 0.10, 175),
            (0.78, 0.11, 270), (0.90, 0.09, 165),
        ]
        for bi, (xf, wf, bh_raw) in enumerate(buildings):
            bx0 = int(w * xf)
            bw = int(w * wf)
            bh = int(bh_raw * scale * lerp(0.3, 1.0, ease_out_cubic(clamp01((p - bi * 0.03) / 0.30))))
            by0 = floor_y - bh
            cv2.rectangle(frame_rgb, (bx0, by0), (bx0 + bw, floor_y), (18, 25, 42), -1)
            cv2.rectangle(frame_rgb, (bx0, by0), (bx0 + bw, floor_y), (34, 46, 74), 2)
            # Glowing golden windows
            cols = max(2, bw // int(34 * scale))
            rows = max(2, bh // int(42 * scale))
            for r in range(rows):
                for c in range(cols):
                    if ((bi * 7 + r * 5 + c * 3) % 5) != 0:
                        wx0 = bx0 + int(12 * scale) + c * int((bw - 20 * scale) / cols)
                        wy0 = by0 + int(16 * scale) + r * int((bh - 24 * scale) / rows)
                        ww = max(6, int(14 * scale))
                        wh = max(8, int(20 * scale))
                        lit = 0.85 + 0.15 * math.sin(abs_t * 2.5 + bi + r + c)
                        wcol = (int(GOLD[0] * lit), int(GOLD[1] * lit), int(GOLD[2] * lit))
                        cv2.rectangle(frame_rgb, (wx0, wy0), (wx0 + ww, wy0 + wh), wcol, -1)
        cv2.line(frame_rgb, (0, floor_y), (w, floor_y), (30, 42, 68), max(2, int(4 * scale)))

    elif tpl == "open_book":
        # Animated open cream book with lines writing smoothly (00:38 ref!)
        bw = int(215 * scale * lerp(0.82, 1.0, intro))
        bh = int(265 * scale * lerp(0.82, 1.0, intro))
        by0 = cy - bh // 2
        # Left & right slightly angled cream pages
        l_page = np.array([(cx - bw, by0 - int(12 * scale)), (cx - int(6 * scale), by0 + int(12 * scale)), (cx - int(6 * scale), by0 + bh), (cx - bw, by0 + bh - int(18 * scale))], dtype=np.int32)
        r_page = np.array([(cx + int(6 * scale), by0 + int(12 * scale)), (cx + bw, by0 - int(12 * scale)), (cx + bw, by0 + bh - int(18 * scale)), (cx + int(6 * scale), by0 + bh)], dtype=np.int32)
        cv2.fillPoly(frame_rgb, [l_page], CREAM, cv2.LINE_AA)
        cv2.fillPoly(frame_rgb, [r_page], (232, 222, 196), cv2.LINE_AA)
        cv2.line(frame_rgb, (cx, by0 + int(12 * scale)), (cx, by0 + bh), (110, 98, 82), max(3, int(6 * scale)), cv2.LINE_AA)
        # Animated ink lines appearing across both pages
        line_prog = clamp01((p - 0.1) / 0.75) * 8.0
        for li in range(8):
            lp = clamp01(line_prog - li)
            if lp <= 0.01:
                continue
            is_right = li >= 4
            row = li % 4
            ly = by0 + int((58 + row * 48) * scale)
            lx0 = (cx + int(34 * scale)) if is_right else (cx - bw + int(32 * scale))
            lmax = bw - int(66 * scale)
            lx1 = lx0 + int(lmax * lp)
            cv2.line(frame_rgb, (lx0, ly), (lx1, ly), (44, 42, 48), max(4, int(9 * scale)), cv2.LINE_AA)

    elif tpl == "crown_throne":
        # Golden floating crown above dark regal throne pedestal + soft radial glow + rising sparks!
        for r_mult, alpha_g in ((1.35, 0.035), (1.0, 0.055), (0.68, 0.075)):
            glow_ov = frame_rgb.copy()
            cv2.circle(glow_ov, (cx, cy - int(32 * scale)), int(190 * scale * r_mult * intro), (244, 185, 59), -1, cv2.LINE_AA)
            frame_rgb[:] = cv2.addWeighted(glow_ov, alpha_g * intro, frame_rgb, 1.0 - alpha_g * intro, 0)

        # Minimalist throne base silhouette
        ty_base = int(h * 0.54 + lerp(30 * scale, 0.0, intro))
        ped_pts = np.array(
            [
                (cx - int(155 * scale), ty_base),
                (cx - int(125 * scale), ty_base - int(90 * scale)),
                (cx + int(125 * scale), ty_base - int(90 * scale)),
                (cx + int(155 * scale), ty_base),
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(frame_rgb, [ped_pts], (20, 32, 58), cv2.LINE_AA)
        cv2.polylines(frame_rgb, [ped_pts], True, (70, 92, 138), max(2, int(3 * scale)), cv2.LINE_AA)

        # Floating animated golden 3-point crown
        c_dy = int(lerp(42 * scale, 0.0, intro) + math.sin(abs_t * 2.6) * 10 * scale)
        cy_c = ty_base - int(145 * scale) + c_dy
        cw = int(132 * scale)
        ch = int(95 * scale)
        crown_pts = np.array(
            [
                (cx - cw, cy_c),
                (cx - int(cw * 1.12), cy_c - ch),
                (cx - int(cw * 0.44), cy_c - int(ch * 0.42)),
                (cx, cy_c - int(ch * 1.28)),
                (cx + int(cw * 0.44), cy_c - int(ch * 0.42)),
                (cx + int(cw * 1.12), cy_c - ch),
                (cx + cw, cy_c),
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(frame_rgb, [crown_pts], GOLD, cv2.LINE_AA)
        cv2.rectangle(frame_rgb, (cx - cw, cy_c - int(18 * scale)), (cx + cw, cy_c + int(12 * scale)), GOLD_SOFT, -1)
        for tip_x, tip_y in [
            (cx - int(cw * 1.12), cy_c - ch),
            (cx, cy_c - int(ch * 1.28)),
            (cx + int(cw * 1.12), cy_c - ch),
        ]:
            cv2.circle(frame_rgb, (tip_x, tip_y - int(6 * scale)), max(6, int(11 * scale)), CREAM, -1, cv2.LINE_AA)
        # Rising golden dust motes
        for si in range(8):
            sp_phase = (p * 1.4 + si * 0.17) % 1.0
            sx = cx + int(math.sin(si * 2.1 + abs_t) * 155 * scale)
            sy = int(ty_base - int(60 * scale) - sp_phase * 260 * scale)
            sr = max(2, int((5 - sp_phase * 3) * scale))
            cv2.circle(frame_rgb, (sx, sy), sr, GOLD_SOFT, -1, cv2.LINE_AA)

    elif tpl == "clock_hourglass":
        # Minimalist luxury golden hourglass with flowing sand & subtle pulse
        hw = int(118 * scale * lerp(0.84, 1.0, intro))
        hh = int(172 * scale * lerp(0.84, 1.0, intro))
        top_y, bot_y = cy - hh, cy + hh
        # Top & bottom golden caps
        cap_h = int(18 * scale)
        cv2.rectangle(frame_rgb, (cx - hw - int(14 * scale), top_y - cap_h), (cx + hw + int(14 * scale), top_y), GOLD, -1)
        cv2.rectangle(frame_rgb, (cx - hw - int(14 * scale), bot_y), (cx + hw + int(14 * scale), bot_y + cap_h), GOLD, -1)
        # Glass outline
        top_tri = np.array([(cx - hw, top_y), (cx + hw, top_y), (cx, cy)], dtype=np.int32)
        bot_tri = np.array([(cx - hw, bot_y), (cx + hw, bot_y), (cx, cy)], dtype=np.int32)
        cv2.fillPoly(frame_rgb, [top_tri], (20, 36, 66), cv2.LINE_AA)
        cv2.fillPoly(frame_rgb, [bot_tri], (20, 36, 66), cv2.LINE_AA)
        # Draining upper sand & filling lower sand
        rem = clamp01(1.0 - p * 0.85)
        u_h = int(hh * 0.78 * math.sqrt(rem))
        u_w = int(hw * 0.78 * math.sqrt(rem))
        if u_h > 6:
            sand_top = np.array([(cx - u_w, cy - u_h), (cx + u_w, cy - u_h), (cx, cy - int(6 * scale))], dtype=np.int32)
            cv2.fillPoly(frame_rgb, [sand_top], GOLD, cv2.LINE_AA)
        fill = clamp01(0.18 + p * 0.82)
        b_h = int(hh * 0.72 * fill)
        sand_bot = np.array([(cx - int(hw * 0.86), bot_y - int(4 * scale)), (cx + int(hw * 0.86), bot_y - int(4 * scale)), (cx, bot_y - b_h)], dtype=np.int32)
        cv2.fillPoly(frame_rgb, [sand_bot], GOLD_SOFT, cv2.LINE_AA)
        # Thin falling golden sand stream
        cv2.line(frame_rgb, (cx, cy), (cx, bot_y - b_h + int(6 * scale)), GOLD, max(2, int(4 * scale)), cv2.LINE_AA)
        cv2.polylines(frame_rgb, [top_tri], True, CREAM, max(3, int(5 * scale)), cv2.LINE_AA)
        cv2.polylines(frame_rgb, [bot_tri], True, CREAM, max(3, int(5 * scale)), cv2.LINE_AA)

    else:
        # broken_chain: twin silver metallic chain links breaking in the middle (01:02 ref!)
        snapped = p > 0.42
        gap = int(lerp(0, 56 * scale, ease_out_cubic((p - 0.42) / 0.58))) if snapped else int(math.sin(abs_t * 28.0) * 3 * scale)
        for side in (-1, 1):
            lx = cx + side * (int(56 * scale) + gap)
            cv2.ellipse(frame_rgb, (lx, cy), (int(44 * scale), int(76 * scale)), side * 12, 0, 360, (186, 178, 205), max(10, int(18 * scale)), cv2.LINE_AA)
        if snapped:
            u = (p - 0.42) / 0.58
            for si in range(10):
                ang = si * (2 * math.pi / 10.0)
                dist = lerp(12 * scale, 130 * scale, ease_out_cubic(u))
                cv2.circle(frame_rgb, (int(cx + math.cos(ang) * dist), int(cy + math.sin(ang) * dist)), max(3, int(6 * scale)), GOLD, -1, cv2.LINE_AA)


def _build_smooth_vertical_vignette(
    out_w: int,
    out_h: int,
    top_ratio: float,
    top_alpha: int,
    top_pow: float,
    bot_ratio: float,
    bot_alpha: int,
    bot_pow: float,
    rgb: Tuple[int, int, int] = (5, 9, 20),
) -> Image.Image:
    """Pixel-smooth per-row NumPy vertical gradient vignette (0% stair-step banding!)."""
    arr = np.zeros((out_h, out_w, 4), dtype=np.uint8)
    arr[:, :, 0] = rgb[0]
    arr[:, :, 1] = rgb[1]
    arr[:, :, 2] = rgb[2]

    top_h = max(1, int(out_h * top_ratio))
    t_curve = (np.linspace(1.0, 0.0, top_h, dtype=np.float32) ** top_pow) * float(top_alpha)
    arr[:top_h, :, 3] = np.clip(t_curve, 0, 255).astype(np.uint8)[:, None]

    bot_y0 = max(0, min(out_h - 1, int(out_h * (1.0 - bot_ratio))))
    bot_h = out_h - bot_y0
    b_curve = (np.linspace(0.0, 1.0, bot_h, dtype=np.float32) ** bot_pow) * float(bot_alpha)
    arr[bot_y0:, :, 3] = np.maximum(
        arr[bot_y0:, :, 3],
        np.clip(b_curve, 0, 255).astype(np.uint8)[:, None],
    )
    return Image.fromarray(arr, mode="RGBA")


def _encode_video_args(low_mem: bool) -> List[str]:
    if not low_mem and ffmpeg_supports_videotoolbox():
        return ["-c:v", "h264_videotoolbox", "-b:v", "5200k", "-allow_sw", "1"]
    return ["-c:v", "libx264", "-preset", "ultrafast" if low_mem else "superfast", "-crf", "22"]


def _active_block_for_time(blocks: List[Tuple[float, float, str]], local_t: float) -> str:
    if not blocks:
        return ""
    for bs, be, btxt in blocks:
        if bs <= local_t <= be + 0.14:
            return btxt
    if local_t < blocks[0][0]:
        return blocks[0][2]
    return blocks[-1][2]


def render_motion_graphics_scene_mp4(
    scene: Dict[str, Any],
    scene_dur: float,
    abs_start_t: float,
    blocks: List[Tuple[float, float, str]],
    fonts: Dict[str, Any],
    out_w: int,
    out_h: int,
    song_label: str,
    watermark: str,
    out_mp4: Path,
    photo_path: Optional[Path] = None,
    artist_photo_path: Optional[Path] = None,
    svg_layers: Optional[Dict[str, np.ndarray]] = None,
    theme_name: str = "midnight_navy",
    motif_icon: str = "music",
    album_cover_path: Optional[Path] = None,
) -> Path:
    """
    Renders a single 30fps @decode.rap++ motion-graphics scene MP4 (polaroid_photo,
    portrait_stat, dual_compare, album_vinyl, calendar_date, subscribe_cta,
    typography_reveal, vector_motion) piped directly into FFmpeg.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    scale = out_w / 1080.0
    fps = 30
    n_frames = max(12, int(round(scene_dur * fps)))
    vtype = str(scene.get("scene_type") or "vector_motion").strip().lower()
    hi_words = list(scene.get("highlight_words") or [])
    pal = get_theme_palette(theme_name)
    accent_rgb: Tuple[int, int, int] = tuple(pal["accent"])  # type: ignore[assignment]
    impact_p = _find_condensed_impact_font() or _find_bold_font_path()
    bold_p = _find_bold_font_path()
    ghost_word = song_label.split("•")[-1].strip() if "•" in song_label else song_label

    # Pre-load reusable PIL images ONCE before frame loop!
    photo_pil: Optional[Image.Image] = None
    if photo_path and photo_path.exists():
        try:
            with Image.open(photo_path) as pim:
                photo_pil = pim.convert("RGB").copy()
        except Exception:
            photo_pil = None

    artist_pil: Optional[Image.Image] = None
    if artist_photo_path and artist_photo_path.exists():
        try:
            with Image.open(artist_photo_path) as aim:
                artist_pil = aim.convert("RGB").copy()
        except Exception:
            artist_pil = None

    album_sleeve_rgba: Optional[Image.Image] = None
    vinyl_disc_rgba: Optional[Image.Image] = None
    if vtype == "album_vinyl":
        cov_src = album_cover_path if (album_cover_path and album_cover_path.exists()) else (photo_path or artist_photo_path)
        cov_pil: Optional[Image.Image] = None
        if cov_src and cov_src.exists():
            try:
                with Image.open(cov_src) as cim:
                    cov_pil = cim.convert("RGB").copy()
            except Exception:
                cov_pil = None
        cov_pil = cov_pil or artist_pil or photo_pil
        if cov_pil is not None:
            sl_sz = int(out_w * 0.44)
            sq = _fit_cover_pil(cov_pil, sl_sz, sl_sz, zoom=1.02).convert("RGBA")
            # Rounded corners + sleek border
            mask_r = Image.new("L", (sl_sz, sl_sz), 0)
            ImageDraw.Draw(mask_r).rounded_rectangle([0, 0, sl_sz - 1, sl_sz - 1], radius=int(18 * scale), fill=255)
            album_sleeve_rgba = Image.new("RGBA", (sl_sz, sl_sz), (0, 0, 0, 0))
            album_sleeve_rgba.paste(sq, (0, 0), mask_r)
            ImageDraw.Draw(album_sleeve_rgba).rounded_rectangle([0, 0, sl_sz - 1, sl_sz - 1], radius=int(18 * scale), outline=(255, 255, 255, 115), width=max(2, int(2 * scale)))
            vinyl_disc_rgba = build_vinyl_disc_rgba(int(sl_sz * 0.92), accent_rgb)

    polaroid_card: Optional[Image.Image] = None
    if vtype == "polaroid_photo":
        src_p = photo_pil or artist_pil
        if src_p is not None:
            polaroid_card = _build_polaroid_card(
                src_p,
                str(scene.get("photo_caption") or scene.get("badge") or ""),
                int(out_w * 0.60),
                fonts["polaroid"],
                scale,
            )

    circ_left: Optional[Image.Image] = None
    circ_right: Optional[Image.Image] = None
    if vtype == "dual_compare":
        diam = int(out_w * 0.34)
        bpx = max(4, int(6 * scale))
        if photo_pil or artist_pil:
            circ_left = _prepare_circular_portrait(photo_pil or artist_pil, diam, bpx)  # type: ignore[arg-type]
        if artist_pil or photo_pil:
            circ_right = _prepare_circular_portrait(artist_pil or photo_pil, diam, bpx)  # type: ignore[arg-type]

    bw_portrait_base: Optional[Image.Image] = None
    portrait_vig: Optional[Image.Image] = None
    if vtype == "portrait_stat":
        src_p = photo_pil or artist_pil
        if src_p is not None:
            bw = ImageEnhance.Contrast(src_p.convert("L")).enhance(1.22).convert("RGB")
            bw_portrait_base = ImageEnhance.Brightness(bw).enhance(0.76)
            # Precompute pixel-smooth top & bottom editorial gradient vignette ONCE (0% banding!)
            portrait_vig = _build_smooth_vertical_vignette(
                out_w, out_h,
                top_ratio=0.34, top_alpha=185, top_pow=1.6,
                bot_ratio=0.46, bot_alpha=215, bot_pow=1.45,
                rgb=(4, 7, 14),
            )

    proc = subprocess.Popen(
        [
            ffmpeg_bin,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{out_w}x{out_h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-an",
            *_encode_video_args(low_mem),
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None

    try:
        for fi in range(n_frames):
            local_t = fi / float(fps)
            abs_t = abs_start_t + local_t
            p = fi / float(max(1, n_frames - 1))
            intro = ease_out_cubic(clamp01(p / 0.24))

            if vtype == "portrait_stat" and bw_portrait_base is not None:
                z = lerp(1.02, 1.12, p)
                pil_frame = _fit_cover_pil(bw_portrait_base, out_w, out_h, zoom=z).convert("RGBA")
                if portrait_vig is not None:
                    pil_frame = Image.alpha_composite(pil_frame, portrait_vig)
                draw = ImageDraw.Draw(pil_frame)

                # Giant GOLD + WHITE impact stat at top (auto-fitted so words NEVER truncate or overflow!)
                st_gold = str(scene.get("stat_gold") or "").strip().upper()[:20]
                st_white = str(scene.get("stat_white") or "").strip().upper()[:20]
                strike_first = bool(scene.get("strike_first"))
                if not st_gold and not st_white:
                    st_gold = str(scene.get("badge") or "SECRET").upper()[:16]

                parts_stat: List[Tuple[str, Tuple[int, int, int, int], bool]] = []
                if strike_first:
                    if st_white:
                        parts_stat.append((st_white, (*WHITE, 255), True))
                    if st_gold:
                        parts_stat.append((st_gold, (*accent_rgb, 255), False))
                else:
                    if st_gold:
                        parts_stat.append((st_gold, (*accent_rgb, 255), False))
                    if st_white:
                        parts_stat.append((st_white, (*WHITE, 255), False))

                gap = int(22 * scale)
                impact_p = _find_condensed_impact_font() or _find_bold_font_path()
                fnt = fonts["stat"]
                if impact_p:
                    for sz_try in range(126, 54, -8):
                        f_try = ImageFont.truetype(impact_p, max(20, int(round(sz_try * scale))))
                        ws_try = [draw.textbbox((0, 0), txt, font=f_try)[2] - draw.textbbox((0, 0), txt, font=f_try)[0] for txt, _, _ in parts_stat]
                        if sum(ws_try) + gap * max(0, len(parts_stat) - 1) <= int(out_w * 0.86):
                            fnt = f_try
                            break
                ws = [draw.textbbox((0, 0), txt, font=fnt)[2] - draw.textbbox((0, 0), txt, font=fnt)[0] for txt, _, _ in parts_stat]
                tot_w = sum(ws) + gap * max(0, len(parts_stat) - 1)
                sx = (out_w - tot_w) // 2
                sy = int(out_h * 0.145 + lerp(28 * scale, 0.0, intro))
                for (txt, col, do_strike), tw in zip(parts_stat, ws):
                    bb = draw.textbbox((0, 0), txt, font=fnt)
                    th = bb[3] - bb[1]
                    draw.text((sx - bb[0], sy + int(6 * scale) - bb[1]), txt, font=fnt, fill=(0, 0, 0, 210), stroke_width=max(3, int(6 * scale)), stroke_fill=(0, 0, 0, 210))
                    draw.text((sx - bb[0], sy - bb[1]), txt, font=fnt, fill=col, stroke_width=max(2, int(4 * scale)), stroke_fill=(0, 0, 0, 195))
                    if do_strike:
                        # Clean glowing strike-through bar across erased word
                        mid_y = sy + th // 2
                        draw.line([(sx - int(10 * scale), mid_y), (sx + tw + int(10 * scale), mid_y)], fill=(140, 190, 255, 255), width=max(6, int(10 * scale)))
                    sx += tw + gap
            else:
                frame_rgb = make_themed_backdrop_frame(
                    out_w,
                    out_h,
                    abs_t,
                    theme_name=theme_name,
                    ghost_word=ghost_word,
                    impact_font_path=impact_p,
                )

                if vtype == "vector_motion":
                    _draw_vector_template(
                        frame_rgb,
                        str(scene.get("vector_template") or "spotlight_podium"),
                        p,
                        abs_t,
                        out_w,
                        out_h,
                        scale,
                        svg_layers=svg_layers,
                        accent_rgb=accent_rgb,
                        scene=scene,
                    )

                pil_frame = Image.fromarray(frame_rgb).convert("RGBA")
                draw = ImageDraw.Draw(pil_frame)

                if vtype == "album_vinyl" and album_sleeve_rgba is not None:
                    sl_w, sl_h = album_sleeve_rgba.size
                    sc_s = lerp(0.84, 1.0, intro)
                    sw = max(64, int(sl_w * sc_s))
                    sh = max(64, int(sl_h * sc_s))
                    cy_a = int(out_h * 0.36 + math.sin(abs_t * 1.8) * 6 * scale)
                    # Slide spinning black vinyl record smoothly out behind right edge of album sleeve!
                    if vinyl_disc_rgba is not None:
                        slide_u = ease_out_cubic(clamp01((p - 0.12) / 0.42))
                        vd_sz = max(48, int(sw * 0.92))
                        v_rot = vinyl_disc_rgba.resize((vd_sz, vd_sz), Image.Resampling.BILINEAR).rotate(
                            -(abs_t * 48.0) % 360.0, resample=Image.Resampling.BILINEAR
                        )
                        vx = int(out_w * 0.46 - vd_sz // 2 + slide_u * sw * 0.46)
                        vy = cy_a - vd_sz // 2
                        pil_frame.alpha_composite(v_rot, (vx, vy))
                    sl_scaled = album_sleeve_rgba.resize((sw, sh), Image.Resampling.BILINEAR)
                    sx_a = int(out_w * 0.46 - sw // 2)
                    sy_a = cy_a - sh // 2
                    pil_frame.alpha_composite(sl_scaled, (sx_a, sy_a))
                    alb_pill = str(scene.get("pill_text") or scene.get("album_label") or "").strip()
                    if alb_pill:
                        _draw_top_capsule_pill(draw, out_w, out_h, alb_pill, fonts["pill_lg"], scale, style="dark", y_ratio=0.175)

                elif vtype == "calendar_date":
                    draw_calendar_date_card(
                        pil_frame,
                        month_label=str(scene.get("calendar_month") or "DATE"),
                        year_label=str(scene.get("calendar_year") or scene.get("stat_gold") or "2025"),
                        p=p,
                        abs_t=abs_t,
                        out_w=out_w,
                        out_h=out_h,
                        scale=scale,
                        impact_font_path=impact_p,
                        bold_font_path=bold_p,
                    )
                    draw = ImageDraw.Draw(pil_frame)
                    cal_pill = str(scene.get("pill_text") or "").strip()
                    if cal_pill:
                        _draw_top_capsule_pill(draw, out_w, out_h, cal_pill, fonts["pill_lg"], scale, style="dark", y_ratio=0.165)

                elif vtype == "subscribe_cta":
                    draw_subscribe_cta_card(
                        draw,
                        out_w=out_w,
                        out_h=out_h,
                        p=p,
                        abs_t=abs_t,
                        accent_rgb=accent_rgb,
                        scale=scale,
                        fonts=fonts,
                        top_line=str(scene.get("cta_top") or "Propose ton son"),
                        bottom_line=str(scene.get("cta_bottom") or "en commentaire"),
                    )

                elif vtype == "polaroid_photo" and polaroid_card is not None:
                    ang = lerp(-5.5, -1.8, p) + math.sin(abs_t * 1.4) * 0.8
                    sc_card = lerp(0.88, 1.02, intro) * lerp(0.98, 1.03, p)
                    cw = max(32, int(polaroid_card.width * sc_card))
                    ch = max(32, int(polaroid_card.height * sc_card))
                    card_scaled = polaroid_card.resize((cw, ch), Image.Resampling.BILINEAR)
                    rot = card_scaled.rotate(ang, resample=Image.Resampling.BICUBIC, expand=True)
                    px = (out_w - rot.width) // 2
                    py = int(out_h * 0.345 - rot.height // 2 + lerp(44 * scale, 0.0, intro) + math.sin(abs_t * 2.0) * 6 * scale)
                    pil_frame.alpha_composite(rot, (px, py))

                elif vtype == "dual_compare":
                    cy_c = int(out_h * 0.34)
                    if circ_left is not None:
                        u1 = ease_out_cubic(clamp01(p / 0.28))
                        sz1 = max(24, int(circ_left.width * lerp(0.72, 1.0, u1)))
                        c1 = circ_left.resize((sz1, sz1), Image.Resampling.BILINEAR)
                        pil_frame.alpha_composite(c1, (int(out_w * 0.27) - sz1 // 2, cy_c - sz1 // 2))
                    if circ_right is not None:
                        u2 = ease_out_cubic(clamp01((p - 0.14) / 0.28))
                        if u2 > 0.02:
                            sz2 = max(24, int(circ_right.width * lerp(0.72, 1.0, u2)))
                            c2 = circ_right.resize((sz2, sz2), Image.Resampling.BILINEAR)
                            pil_frame.alpha_composite(c2, (int(out_w * 0.73) - sz2 // 2, cy_c - sz2 // 2))

                elif vtype == "vector_motion":
                    src_pill = str(scene.get("source_pill") or "").strip()
                    pill_txt = str(scene.get("pill_text") or scene.get("badge") or "").strip()
                    pill_st = str(scene.get("pill_style") or "dark").strip().lower()
                    if src_pill:
                        # Clean white editorial source pill ("SELON SOCIETY") stacked above main pill!
                        bb_s = draw.textbbox((0, 0), src_pill.upper()[:28], font=fonts["pill"])
                        sw_p, sh_p = bb_s[2] - bb_s[0], bb_s[3] - bb_s[1]
                        cx_p, cy_p = out_w // 2, int(out_h * 0.135)
                        draw.rounded_rectangle(
                            [cx_p - sw_p // 2 - int(26 * scale), cy_p - sh_p // 2 - int(10 * scale), cx_p + sw_p // 2 + int(26 * scale), cy_p + sh_p // 2 + int(10 * scale)],
                            radius=int(24 * scale),
                            fill=(248, 248, 250, 248),
                        )
                        draw.text((cx_p - sw_p // 2 - bb_s[0], cy_p - sh_p // 2 - bb_s[1]), src_pill.upper()[:28], font=fonts["pill"], fill=(20, 22, 32, 255))
                    if pill_txt:
                        _draw_top_capsule_pill(draw, out_w, out_h, pill_txt, fonts["pill_lg"], scale, style=pill_st, y_ratio=0.205 if src_pill else 0.195)

                    # Extra crisp digital readout overlay for phone_lockscreen & speedometer_dial
                    vtpl_cur = str(scene.get("vector_template") or "").strip().lower()
                    if vtpl_cur == "phone_lockscreen":
                        clk_txt = str(scene.get("clock_text") or "03:12").strip()[:8]
                        f_clk = ImageFont.truetype(bold_p, max(24, int(74 * scale))) if bold_p else fonts["stat"]
                        bbc = draw.textbbox((0, 0), clk_txt, font=f_clk)
                        draw.text(((out_w - (bbc[2] - bbc[0])) // 2 - bbc[0], int(out_h * 0.305) - bbc[1]), clk_txt, font=f_clk, fill=(240, 244, 252, 245))
                    elif vtpl_cur == "speedometer_dial":
                        spd_txt = str(scene.get("dial_value") or "250 KM/H").strip().upper()[:14]
                        f_spd = ImageFont.truetype(impact_p, max(20, int(52 * scale))) if impact_p else fonts["pill_lg"]
                        bbs = draw.textbbox((0, 0), spd_txt, font=f_spd)
                        draw.text(((out_w - (bbs[2] - bbs[0])) // 2 - bbs[0], int(out_h * 0.545) - bbs[1]), spd_txt, font=f_spd, fill=(225, 228, 236, 230))

                elif vtype == "typography_reveal":
                    t_mode = str(scene.get("typo_mode") or "transform").strip().lower()
                    w_top = str(scene.get("word_top") or scene.get("badge") or "SECRET").strip().upper()[:20]
                    w_bot = str(scene.get("word_bottom") or "").strip()
                    w_bot_up = w_bot.upper()[:20]

                    def _fit_typo_font(word: str, base_px: int):
                        sz = base_px
                        while sz >= 46:
                            fnt_try = ImageFont.truetype(impact_p, max(20, int(round(sz * scale)))) if impact_p else fonts["typo_lg"]
                            bb_t = draw.textbbox((0, 0), word, font=fnt_try)
                            if (bb_t[2] - bb_t[0]) <= int(out_w * 0.84):
                                return fnt_try
                            sz -= 10
                        return fonts["typo_lg"]

                    fnt_xl = _fit_typo_font(w_top, 134)
                    fnt_lg = _fit_typo_font(w_top, 108)
                    fnt_bot = _fit_typo_font(w_bot_up or w_top, 134 if t_mode != "pair" else 108)

                    if t_mode == "split_word" and w_bot_up:
                        # Single compound word split visually into 2 contrasting halves (ANGE + LA, UR + ANUS)!
                        combined = w_top + w_bot_up
                        f_sp = _fit_typo_font(combined, 136)
                        bb_a = draw.textbbox((0, 0), w_top, font=f_sp)
                        bb_b = draw.textbbox((0, 0), w_bot_up, font=f_sp)
                        wa, wb = bb_a[2] - bb_a[0], bb_b[2] - bb_b[0]
                        split_gap = int(lerp(0, 14 * scale, ease_out_cubic(clamp01((p - 0.20) / 0.25))))
                        tx0 = (out_w - (wa + wb + split_gap)) // 2
                        ty0 = int(out_h * 0.34 - (bb_a[3] - bb_a[1]) // 2 - bb_a[1] + lerp(22 * scale, 0.0, intro))
                        draw.text((tx0 - bb_a[0], ty0), w_top, font=f_sp, fill=(*accent_rgb, 255))
                        draw.text((tx0 + wa + split_gap - bb_b[0], ty0), w_bot_up, font=f_sp, fill=(*WHITE, 255))

                    elif t_mode == "strike_bar":
                        # Minimalist person icon above + bold word slashed by horizontal crimson bar (3AMI ref!)
                        cx_i, cy_i = out_w // 2, int(out_h * 0.255)
                        hr = int(38 * scale * intro)
                        draw.ellipse([cx_i - hr, cy_i - hr - int(22 * scale), cx_i + hr, cy_i + hr - int(22 * scale)], fill=(*CREAM, 245))
                        draw.pieslice([cx_i - int(72 * scale * intro), cy_i + int(22 * scale), cx_i + int(72 * scale * intro), cy_i + int(140 * scale)], 180, 360, fill=(*CREAM, 245))
                        bb = draw.textbbox((0, 0), w_top, font=fnt_xl)
                        tw, th = bb[2] - bb[0], bb[3] - bb[1]
                        tx = (out_w - tw) // 2 - bb[0]
                        ty = int(out_h * 0.425 - th // 2 - bb[1])
                        draw.text((tx, ty), w_top, font=fnt_xl, fill=(*WHITE, 255))
                        if p > 0.24:
                            bu = ease_out_cubic(clamp01((p - 0.24) / 0.22))
                            bar_x0 = (out_w - tw) // 2 - int(24 * scale)
                            bar_x1 = bar_x0 + int((tw + int(48 * scale)) * bu)
                            bar_y = int(out_h * 0.425)
                            draw.line([(bar_x0, bar_y), (bar_x1, bar_y)], fill=(239, 68, 68, 255), width=max(10, int(16 * scale)))

                    elif t_mode == "stacked_serif" and w_bot:
                        # Giant impact uppercase headline + elegant golden italic serif line beneath (LA PHRASE / qui fait mal!)
                        bb1 = draw.textbbox((0, 0), w_top, font=fnt_lg)
                        tw1 = bb1[2] - bb1[0]
                        y1 = int(out_h * 0.30 - bb1[1] + lerp(22 * scale, 0.0, intro))
                        # Highlight last word in accent color if 2+ words!
                        ws_top = w_top.split()
                        if len(ws_top) >= 2:
                            sp_t = int(16 * scale)
                            w_ws = [draw.textbbox((0, 0), wd, font=fnt_lg)[2] - draw.textbbox((0, 0), wd, font=fnt_lg)[0] for wd in ws_top]
                            xt = (out_w - (sum(w_ws) + sp_t * (len(ws_top) - 1))) // 2
                            for wi, wd in enumerate(ws_top):
                                draw.text((xt, y1), wd, font=fnt_lg, fill=(*accent_rgb, 255) if wi == len(ws_top) - 1 else (*WHITE, 255))
                                xt += w_ws[wi] + sp_t
                        else:
                            draw.text(((out_w - tw1) // 2 - bb1[0], y1), w_top, font=fnt_lg, fill=(*WHITE, 255))
                        if p > 0.18:
                            u2 = ease_out_cubic(clamp01((p - 0.18) / 0.25))
                            f_sf = fonts["typo_serif"]
                            bb2 = draw.textbbox((0, 0), w_bot[:26], font=f_sf)
                            tw2 = bb2[2] - bb2[0]
                            draw.text(((out_w - tw2) // 2 - bb2[0], int(out_h * 0.405 - bb2[1] + lerp(18 * scale, 0.0, u2))), w_bot[:26], font=f_sf, fill=(*pal["accent_soft"], 245))

                    elif t_mode == "strike_x":
                        # Giant bold word + bold animated red X slamming on top (01:04 ref!)
                        bb = draw.textbbox((0, 0), w_top, font=fnt_xl)
                        tw, th = bb[2] - bb[0], bb[3] - bb[1]
                        tx = (out_w - tw) // 2 - bb[0]
                        ty = int(out_h * 0.34 - th // 2 - bb[1] + lerp(24 * scale, 0.0, intro))
                        draw.text((tx, ty), w_top, font=fnt_xl, fill=(*WHITE, 255))
                        if p > 0.26:
                            xu = ease_out_cubic(clamp01((p - 0.26) / 0.22))
                            cx_x, cy_x = out_w // 2, int(out_h * 0.34)
                            rad = int(165 * scale * lerp(1.35, 1.0, xu))
                            lw = max(14, int(34 * scale))
                            draw.line([(cx_x - rad, cy_x - rad), (cx_x + rad, cy_x + rad)], fill=(*CRIMSON, 255), width=lw)
                            draw.line([(cx_x + rad, cy_x - rad), (cx_x - rad, cy_x + rad)], fill=(*CRIMSON, 255), width=lw)

                    elif t_mode == "pair" and w_bot_up:
                        # Stacked bold names (00:50 "MALCOLM X" / "NINHO"!)
                        bb1 = draw.textbbox((0, 0), w_top, font=fnt_lg)
                        tw1 = bb1[2] - bb1[0]
                        draw.text(((out_w - tw1) // 2 - bb1[0], int(out_h * 0.24 - bb1[1] + lerp(24 * scale, 0.0, intro))), w_top, font=fnt_lg, fill=(*WHITE, 255))
                        if p > 0.18:
                            u2 = ease_out_cubic(clamp01((p - 0.18) / 0.26))
                            bb2 = draw.textbbox((0, 0), w_bot_up, font=fnt_bot)
                            tw2 = bb2[2] - bb2[0]
                            draw.text(((out_w - tw2) // 2 - bb2[0], int(out_h * 0.39 - bb2[1] + lerp(24 * scale, 0.0, u2))), w_bot_up, font=fnt_bot, fill=(*accent_rgb, 255))
                    else:
                        # Transform mode: WORD_TOP -> golden down arrow -> WORD_BOTTOM (00:56 "NINHO ↓ NIÑO"!)
                        bb1 = draw.textbbox((0, 0), w_top, font=fnt_xl)
                        tw1 = bb1[2] - bb1[0]
                        y1 = int(out_h * 0.24 - bb1[1] + lerp(22 * scale, 0.0, intro))
                        draw.text(((out_w - tw1) // 2 - bb1[0], y1), w_top, font=fnt_xl, fill=(*WHITE, 255))
                        if w_bot_up and p > 0.22:
                            u2 = ease_out_cubic(clamp01((p - 0.22) / 0.24))
                            ay0, ay1 = int(out_h * 0.335), int(out_h * 0.365)
                            draw.line([(out_w // 2, ay0), (out_w // 2, ay1)], fill=(*accent_rgb, 255), width=max(5, int(9 * scale)))
                            ah = int(16 * scale)
                            draw.polygon([(out_w // 2, ay1 + ah), (out_w // 2 - ah, ay1 - 2), (out_w // 2 + ah, ay1 - 2)], fill=(*accent_rgb, 255))
                            bb2 = draw.textbbox((0, 0), w_bot_up, font=fnt_bot)
                            tw2 = bb2[2] - bb2[0]
                            y2 = int(out_h * 0.395 - bb2[1] + lerp(22 * scale, 0.0, u2))
                            draw.text(((out_w - tw2) // 2 - bb2[0], y2), w_bot_up, font=fnt_bot, fill=(*accent_rgb, 255))

            # Top-right signature motif icon + crisp themed editorial subtitles + subtle bottom watermark
            draw_corner_motif(draw, out_w, out_h, motif_icon, accent_rgb, scale, abs_t=abs_t)
            active_txt = _active_block_for_time(blocks, local_t)
            _draw_editorial_subtitle(draw, out_w, out_h, active_txt, hi_words, fonts["sub"], scale, y_ratio=0.69, accent_rgb=accent_rgb)
            _draw_watermark(draw, out_w, out_h, watermark, fonts["wm"], scale)

            proc.stdin.write(pil_frame.convert("RGB").tobytes())
    except Exception:
        proc.kill()
        proc.wait()
        raise
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass

    rc = proc.wait(timeout=90)
    if rc != 0 or not out_mp4.exists():
        err = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        raise RuntimeError(f"Erreur rendu scène motion décryptage ({vtype}): {err[-300:]}")
    return out_mp4


def render_clip_overlay_scene_mp4(
    source_video: Path,
    clip_ts: float,
    scene_dur: float,
    scene: Dict[str, Any],
    blocks: List[Tuple[float, float, str]],
    fonts: Dict[str, Any],
    out_w: int,
    out_h: int,
    song_label: str,
    watermark: str,
    out_mp4: Path,
    work_dir: Path,
    idx: int,
    theme_name: str = "midnight_navy",
    motif_icon: str = "music",
) -> Path:
    """
    Renders real music-video scenes (clip_hook, clip_scene, lyric_break, quote_card,
    red_stamp, clip_icons, outro_question) at 30fps with dark cinema grading, sleek top song pill,
    TRUE word-by-word gold-sweeping Impact karaoke on lyric_break, slamming red rubber stamps,
    floating animated icons, frosted quote cards & comparison pills!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    scale = out_w / 1080.0
    vtype = str(scene.get("scene_type") or "clip_scene").strip().lower()
    hi_words = list(scene.get("highlight_words") or [])
    pal = get_theme_palette(theme_name)
    accent_rgb: Tuple[int, int, int] = tuple(pal["accent"])  # type: ignore[assignment]
    impact_p = _find_condensed_impact_font() or _find_bold_font_path()

    # 1. Build a crisp static RGBA HUD PNG starting with a pixel-smooth vertical cinema vignette!
    hud = _build_smooth_vertical_vignette(
        out_w, out_h,
        top_ratio=0.25, top_alpha=135, top_pow=1.45,
        bot_ratio=0.42, bot_alpha=240, bot_pow=1.35,
        rgb=(5, 9, 20),
    )
    hd = ImageDraw.Draw(hud)

    if vtype in ("clip_hook", "lyric_break"):
        _draw_song_pill(hd, out_w, out_h, song_label, fonts["pill"], scale, y_ratio=0.145)

    # Optional context pill on clip_scene / quote_card (e.g. "CE QUE JE FAIS", "PRISON")
    if vtype in ("clip_scene", "quote_card"):
        ctx_pill = str(scene.get("pill_text") or scene.get("source_pill") or "").strip()
        if ctx_pill and vtype == "clip_scene":
            _draw_top_capsule_pill(hd, out_w, out_h, ctx_pill, fonts["pill"], scale, style=str(scene.get("pill_style") or "dark"), y_ratio=0.175)
        # Optional twin white floating comparison pills (e.g. "DISQUE D'OR" vs "DISQUE DE DIAMANT"!)
        c_left = str(scene.get("compare_left") or "").strip().upper()[:22]
        c_right = str(scene.get("compare_right") or "").strip().upper()[:22]
        if c_left and c_right:
            for txt_c, xf, yf in ((c_left, 0.28, 0.34), (c_right, 0.66, 0.43)):
                bbc = hd.textbbox((0, 0), txt_c, font=fonts["pill"])
                cw_p, ch_p = bbc[2] - bbc[0], bbc[3] - bbc[1]
                cx_p, cy_p = int(out_w * xf), int(out_h * yf)
                px_p, py_p = int(26 * scale), int(12 * scale)
                hd.rounded_rectangle(
                    [cx_p - cw_p // 2 - px_p, cy_p - ch_p // 2 - py_p, cx_p + cw_p // 2 + px_p, cy_p + ch_p // 2 + py_p],
                    radius=int(26 * scale),
                    fill=(248, 248, 250, 245),
                )
                hd.text((cx_p - cw_p // 2 - bbc[0], cy_p - ch_p // 2 - bbc[1]), txt_c, font=fonts["pill"], fill=(18, 22, 32, 255))

    if vtype == "quote_card":
        # Sleek frosted rounded glass editorial quote box at top (00:42 ref!)
        q_txt = str(scene.get("quote_text") or scene.get("narration") or "").strip()[:76]
        q_hi = str(scene.get("quote_highlight") or "").strip().lower()
        if q_txt:
            disp = f"« {q_txt} »"
            fnt_q = fonts["quote"]
            fnt_qs = fonts["quote_sub"]
            q_words = disp.split()
            q_lines: List[List[str]] = []
            cur_q: List[str] = []
            for wd in q_words:
                cand = " ".join(cur_q + [wd])
                bb = hd.textbbox((0, 0), cand, font=fnt_q)
                if (bb[2] - bb[0]) <= int(out_w * 0.74) or not cur_q:
                    cur_q.append(wd)
                else:
                    q_lines.append(cur_q)
                    cur_q = [wd]
            if cur_q:
                q_lines.append(cur_q)
            q_lines = q_lines[:2]

            ql_h = int(56 * scale)
            box_w = int(out_w * 0.84)
            box_h = ql_h * len(q_lines) + int(76 * scale)
            bx0 = (out_w - box_w) // 2
            by0 = int(out_h * 0.145)
            hd.rounded_rectangle(
                [bx0, by0, bx0 + box_w, by0 + box_h],
                radius=int(24 * scale),
                fill=(10, 14, 22, 190),
                outline=(255, 255, 255, 80),
                width=2,
            )
            qy = by0 + int(22 * scale)
            sw_q = int(12 * scale)
            for ql in q_lines:
                ws_q = [hd.textbbox((0, 0), wd, font=fnt_q)[2] - hd.textbbox((0, 0), wd, font=fnt_q)[0] for wd in ql]
                tw_q = sum(ws_q) + sw_q * max(0, len(ql) - 1)
                qx = (out_w - tw_q) // 2
                for wi, wd in enumerate(ql):
                    is_qhi = bool(q_hi) and q_hi in wd.lower()
                    hd.text((qx, qy), wd, font=fnt_q, fill=(*accent_rgb, 255) if is_qhi else (*WHITE, 245))
                    qx += ws_q[wi] + sw_q
                qy += ql_h
            cred = (str(scene.get("source_pill") or song_label)).upper()[:34]
            if cred:
                cbb = hd.textbbox((0, 0), cred, font=fnt_qs)
                cw_c = cbb[2] - cbb[0]
                hd.text(((out_w - cw_c) // 2 - cbb[0], by0 + box_h - int(32 * scale)), cred, font=fnt_qs, fill=(210, 218, 232, 180))

    elif vtype == "outro_question":
        line1 = str(scene.get("outro_top") or "QUEL SON").strip().upper()[:18]
        line2 = str(scene.get("outro_bottom") or "APRÈS ?").strip().upper()[:18]
        fnt_o = fonts["outro"]
        bb1 = hd.textbbox((0, 0), line1, font=fnt_o)
        tw1 = bb1[2] - bb1[0]
        y1 = int(out_h * 0.145)
        hd.text(((out_w - tw1) // 2 - bb1[0], y1 + int(5 * scale)), line1, font=fnt_o, fill=(0, 0, 0, 210), stroke_width=max(3, int(6 * scale)), stroke_fill=(0, 0, 0, 210))
        hd.text(((out_w - tw1) // 2 - bb1[0], y1), line1, font=fnt_o, fill=(*WHITE, 255), stroke_width=max(2, int(4 * scale)), stroke_fill=(0, 0, 0, 190))

        bb2 = hd.textbbox((0, 0), line2, font=fnt_o)
        tw2 = bb2[2] - bb2[0]
        y2 = y1 + int(124 * scale)
        hd.text(((out_w - tw2) // 2 - bb2[0], y2 + int(5 * scale)), line2, font=fnt_o, fill=(0, 0, 0, 210), stroke_width=max(3, int(6 * scale)), stroke_fill=(0, 0, 0, 210))
        hd.text(((out_w - tw2) // 2 - bb2[0], y2), line2, font=fnt_o, fill=(*accent_rgb, 255), stroke_width=max(2, int(4 * scale)), stroke_fill=(0, 0, 0, 190))

    draw_corner_motif(hd, out_w, out_h, motif_icon, accent_rgb, scale, abs_t=float(idx))
    _draw_watermark(hd, out_w, out_h, watermark, fonts["wm"], scale)
    hud_png = work_dir / f"bd_hud_{idx:02d}.png"
    hud.save(hud_png, compress_level=1)

    # 2A. Animated word-by-word Impact Karaoke strip for lyric_break (exact @decode.rap signature!)
    fx_concat: Optional[Path] = None
    fx_y0 = int(out_h * 0.44)
    if vtype == "lyric_break":
        raw_lines = scene.get("lyric_lines") or []
        if isinstance(raw_lines, str):
            raw_lines = [ln.strip() for ln in raw_lines.split("\n") if ln.strip()]
        if not raw_lines:
            raw_lines = [str(scene.get("quote_text") or song_label).strip()]
        fnt_k = fonts["lyric_karaoke"]
        # Wrap uppercase lyrics cleanly into 2-5 tight punchy lines
        k_lines: List[List[str]] = []
        for raw_ln in raw_lines[:3]:
            cur_k: List[str] = []
            for wd in str(raw_ln).upper().split():
                cand = " ".join(cur_k + [wd])
                bb = hd.textbbox((0, 0), cand, font=fnt_k)
                if (bb[2] - bb[0]) <= int(out_w * 0.84) or not cur_k:
                    cur_k.append(wd)
                else:
                    k_lines.append(cur_k)
                    cur_k = [wd]
            if cur_k:
                k_lines.append(cur_k)
        k_lines = k_lines[:5]
        all_words = [wd for ln in k_lines for wd in ln]

        if all_words:
            k_dir = work_dir / f"bd_karaoke_{idx:02d}"
            k_dir.mkdir(parents=True, exist_ok=True)
            k_band_h = max(120, int(out_h * 0.36) // 2 * 2)
            fx_y0 = int(out_h * 0.46)
            # Weight each word duration proportionally to length for smooth lip-synced sweep
            wts = [max(2.0, float(len(re.sub(r"[^\w]", "", w)))) for w in all_words]
            tot_w = sum(wts) or 1.0
            lines_ff = ["ffconcat version 1.0"]
            lh_k = int(74 * scale)
            sp_k = int(15 * scale)
            start_y = (k_band_h - lh_k * len(k_lines)) // 2
            sh_k = max(3, int(5 * scale))

            last_img_p: Optional[Path] = None
            for step_i in range(len(all_words)):
                fdur = max(0.06, scene_dur * (wts[step_i] / tot_w))
                k_img = Image.new("RGBA", (out_w, k_band_h), (0, 0, 0, 0))
                kd = ImageDraw.Draw(k_img)
                cy_k = start_y
                w_global = 0
                for ln in k_lines:
                    ws_l = [kd.textbbox((0, 0), w, font=fnt_k)[2] - kd.textbbox((0, 0), w, font=fnt_k)[0] for w in ln]
                    lx_k = (out_w - (sum(ws_l) + sp_k * max(0, len(ln) - 1))) // 2
                    for wi, wd in enumerate(ln):
                        # Progressive gold/accent karaoke sweep (spoken + active word lit in theme accent!)
                        lit = w_global <= step_i
                        col = (*accent_rgb, 255) if lit else (250, 252, 255, 245)
                        kd.text((lx_k, cy_k + sh_k), wd, font=fnt_k, fill=(0, 0, 0, 220), stroke_width=max(3, int(5 * scale)), stroke_fill=(0, 0, 0, 210))
                        kd.text((lx_k, cy_k), wd, font=fnt_k, fill=col, stroke_width=max(2, int(3 * scale)), stroke_fill=(0, 0, 0, 195))
                        lx_k += ws_l[wi] + sp_k
                        w_global += 1
                    cy_k += lh_k
                kp = k_dir / f"k_{step_i:03d}.png"
                k_img.save(kp, compress_level=1)
                sp_k_str = str(kp.resolve()).replace("'", "'\\''")
                lines_ff.append(f"file '{sp_k_str}'")
                lines_ff.append(f"duration {fdur:.4f}")
                last_img_p = kp
            if last_img_p is not None:
                sp_last = str(last_img_p.resolve()).replace("'", "'\\''")
                lines_ff.append(f"file '{sp_last}'")
                fx_concat = k_dir / "karaoke.ffconcat"
                fx_concat.write_text("\n".join(lines_ff) + "\n", encoding="utf-8")

    # 2B. Animated slamming red rubber stamp OR floating glowing clip icons overlay!
    elif vtype in ("red_stamp", "clip_icons"):
        fx_dir = work_dir / f"bd_fx_{idx:02d}"
        fx_dir.mkdir(parents=True, exist_ok=True)
        fx_y0 = 0
        steps = 8 if vtype == "red_stamp" else 12
        lines_ff = ["ffconcat version 1.0"]
        last_fp: Optional[Path] = None
        for si in range(steps):
            p_f = si / float(max(1, steps - 1))
            fdur = (0.045 if (vtype == "red_stamp" and si < steps - 1) else max(0.08, scene_dur / float(steps)))
            if vtype == "red_stamp" and si == steps - 1:
                fdur = max(0.3, scene_dur - 0.045 * (steps - 1))
            ov_im = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
            if vtype == "red_stamp":
                draw_red_stamp_on_rgba(
                    ov_im,
                    str(scene.get("stamp_text") or scene.get("pill_text") or "CACHÉ"),
                    p_f,
                    out_w,
                    out_h,
                    scale,
                    impact_p,
                )
            else:
                od = ImageDraw.Draw(ov_im)
                draw_floating_clip_icons(
                    od,
                    str(scene.get("clip_icon") or "eyes"),
                    p_f,
                    p_f * scene_dur,
                    out_w,
                    out_h,
                    scale,
                    accent_rgb,
                )
            fp = fx_dir / f"fx_{si:02d}.png"
            ov_im.save(fp, compress_level=1)
            sp_f = str(fp.resolve()).replace("'", "'\\''")
            lines_ff.append(f"file '{sp_f}'")
            lines_ff.append(f"duration {fdur:.4f}")
            last_fp = fp
        if last_fp is not None:
            sp_last = str(last_fp.resolve()).replace("'", "'\\''")
            lines_ff.append(f"file '{sp_last}'")
            fx_concat = fx_dir / "fx.ffconcat"
            fx_concat.write_text("\n".join(lines_ff) + "\n", encoding="utf-8")

    # 2C. Build tight subtitle ffconcat strip ONLY for spoken scenes (NOT lyric_break!)
    sub_concat: Optional[Path] = None
    band_y0 = int(out_h * 0.62)
    band_h = max(64, int(out_h * 0.18) // 2 * 2)
    if vtype != "lyric_break" and blocks:
        sub_dir = work_dir / f"bd_subs_{idx:02d}"
        sub_dir.mkdir(parents=True, exist_ok=True)
        blank_p = sub_dir / "blank.png"
        Image.new("RGBA", (out_w, band_h), (0, 0, 0, 0)).save(blank_p, compress_level=1)
        lines_ff = ["ffconcat version 1.0"]
        cursor = 0.0

        def _push(p_img: Path, dur: float) -> None:
            if dur <= 0.015:
                return
            sp = str(p_img.resolve()).replace("'", "'\\''")
            lines_ff.append(f"file '{sp}'")
            lines_ff.append(f"duration {dur:.4f}")

        for bi, (bs, be, btxt) in enumerate(blocks):
            if bs > cursor + 0.02:
                _push(blank_p, bs - cursor)
                cursor = bs
            fdur = max(0.05, be - cursor)
            cursor += fdur
            s_img = Image.new("RGBA", (out_w, band_h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(s_img)
            _draw_editorial_subtitle(sd, out_w, band_h, btxt, hi_words, fonts["sub"], scale, y_ratio=0.50, accent_rgb=accent_rgb)
            s_p = sub_dir / f"s_{bi:03d}.png"
            s_img.save(s_p, compress_level=1)
            _push(s_p, fdur)

        if cursor < scene_dur + 0.25:
            _push(blank_p, (scene_dur + 0.25) - cursor)
        sp_b = str(blank_p.resolve()).replace("'", "'\\''")
        lines_ff.append(f"file '{sp_b}'")
        sub_concat = sub_dir / "subs.ffconcat"
        sub_concat.write_text("\n".join(lines_ff) + "\n", encoding="utf-8")

    # 3. Cut & cinema-grade real clip footage + composite HUD + FX/Karaoke + subtitles in ONE fast FFmpeg pass!
    grade = (
        "hue=s=0.14,eq=contrast=1.20:brightness=-0.06"
        if vtype in ("outro_question", "red_stamp")
        else (
            "eq=contrast=1.12:brightness=-0.11:saturation=0.78"
            if vtype in ("quote_card", "lyric_break", "clip_icons")
            else "eq=contrast=1.08:brightness=-0.04:saturation=1.06"
        )
    )
    speed_pts = "setpts=PTS-STARTPTS" if vtype == "lyric_break" else "setpts=1.06*(PTS-STARTPTS)"
    base_vf = (
        f"[0:v]fps=30,{speed_pts},"
        f"scale={int(out_w * 1.20)}:{int(out_h * 1.20)}:force_original_aspect_ratio=increase:flags=fast_bilinear,"
        f"crop={out_w}:{out_h}:(iw-{out_w})/2:(ih-{out_h})*0.14,{grade}[v0]"
    )

    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{max(0.0, clip_ts):.2f}",
        "-t",
        f"{scene_dur + 0.35:.3f}",
        "-i",
        str(source_video),
        "-i",
        str(hud_png),
    ]
    filter_parts = [
        base_vf,
        "[v0][1:v]overlay=0:0:repeatlast=1:eof_action=repeat[vhud]",
    ]
    last_v = "vhud"
    in_idx = 2

    if fx_concat is not None and fx_concat.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(fx_concat)])
        filter_parts.append(f"[{in_idx}:v]fps=30[fxv]")
        filter_parts.append(f"[{last_v}][fxv]overlay=0:{fx_y0}:eof_action=pass[vfx]")
        last_v = "vfx"
        in_idx += 1

    if sub_concat is not None and sub_concat.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(sub_concat)])
        filter_parts.append(f"[{in_idx}:v]fps=30[subv]")
        filter_parts.append(f"[{last_v}][subv]overlay=0:{band_y0}:eof_action=pass[vsub]")
        last_v = "vsub"

    filter_parts.append(f"[{last_v}]format=yuv420p[vout]")

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-an",
            "-t",
            f"{scene_dur:.3f}",
            *_encode_video_args(low_mem),
            str(out_mp4),
        ]
    )
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=90)
    if res.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Erreur découpe scène clip ({vtype}): {res.stderr[-300:]}")
    return out_mp4
