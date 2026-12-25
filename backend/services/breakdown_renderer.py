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
        "quote": _f(serif_p, 44),
        "quote_sub": _f(bold_p, 20),
        "polaroid": _f(serif_p, 30),
        "stat": _f(impact_p, 126),
        "typo_xl": _f(impact_p, 134),
        "typo_lg": _f(impact_p, 108),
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
            fill = (*GOLD, 255) if is_hi else (255, 255, 255, 255)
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
) -> None:
    """Renders minimalist @decode.rap 30fps flat 2D vector scenes onto the starry navy stage."""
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
) -> Path:
    """
    Renders a single 30fps @decode.rap motion-graphics scene MP4 (polaroid_photo,
    portrait_stat, dual_compare, typography_reveal, vector_motion) piped directly into FFmpeg.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    scale = out_w / 1080.0
    fps = 30
    n_frames = max(12, int(round(scene_dur * fps)))
    vtype = str(scene.get("scene_type") or "vector_motion").strip().lower()
    hi_words = list(scene.get("highlight_words") or [])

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
            # Precompute silky smooth top & bottom editorial gradient vignette ONCE (zero hard edges!)
            portrait_vig = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
            pvd = ImageDraw.Draw(portrait_vig)
            steps = 28
            for ys in range(steps):
                t_top = 1.0 - (ys / float(steps))
                a_top = int((t_top ** 1.6) * 185)
                ty0 = int(ys * (out_h * 0.34) / steps)
                ty1 = int((ys + 1) * (out_h * 0.34) / steps)
                pvd.rectangle([0, ty0, out_w, ty1], fill=(4, 7, 14, a_top))

                t_bot = (ys + 1) / float(steps)
                a_bot = int((t_bot ** 1.45) * 215)
                by0 = int(out_h * 0.54 + ys * (out_h * 0.46) / steps)
                by1 = int(out_h * 0.54 + (ys + 1) * (out_h * 0.46) / steps)
                pvd.rectangle([0, by0, out_w, by1], fill=(4, 7, 14, a_bot))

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
                        parts_stat.append((st_gold, (*GOLD, 255), False))
                else:
                    if st_gold:
                        parts_stat.append((st_gold, (*GOLD, 255), False))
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
                frame_rgb = make_starry_frame(out_w, out_h, abs_t)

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
                    )

                pil_frame = Image.fromarray(frame_rgb).convert("RGBA")
                draw = ImageDraw.Draw(pil_frame)

                if vtype == "polaroid_photo" and polaroid_card is not None:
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
                    pill_txt = str(scene.get("pill_text") or scene.get("badge") or "").strip()
                    pill_st = str(scene.get("pill_style") or "dark").strip().lower()
                    if pill_txt:
                        _draw_top_capsule_pill(draw, out_w, out_h, pill_txt, fonts["pill_lg"], scale, style=pill_st, y_ratio=0.195)

                elif vtype == "typography_reveal":
                    t_mode = str(scene.get("typo_mode") or "transform").strip().lower()
                    w_top = str(scene.get("word_top") or scene.get("badge") or "SECRET").strip().upper()[:18]
                    w_bot = str(scene.get("word_bottom") or "").strip().upper()[:18]
                    impact_p = _find_condensed_impact_font() or _find_bold_font_path()

                    def _fit_typo_font(word: str, base_px: int):
                        sz = base_px
                        while sz >= 48:
                            fnt_try = ImageFont.truetype(impact_p, max(20, int(round(sz * scale)))) if impact_p else fonts["typo_lg"]
                            bb_t = draw.textbbox((0, 0), word, font=fnt_try)
                            if (bb_t[2] - bb_t[0]) <= int(out_w * 0.84):
                                return fnt_try
                            sz -= 10
                        return fonts["typo_lg"]

                    fnt_xl = _fit_typo_font(w_top, 134)
                    fnt_lg = _fit_typo_font(w_top, 108)
                    fnt_bot = _fit_typo_font(w_bot or w_top, 134 if t_mode != "pair" else 108)

                    if t_mode == "strike_x":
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

                    elif t_mode == "pair" and w_bot:
                        # Stacked bold names (00:50 "MALCOLM X" / "NINHO"!)
                        bb1 = draw.textbbox((0, 0), w_top, font=fnt_lg)
                        tw1 = bb1[2] - bb1[0]
                        draw.text(((out_w - tw1) // 2 - bb1[0], int(out_h * 0.24 - bb1[1] + lerp(24 * scale, 0.0, intro))), w_top, font=fnt_lg, fill=(*WHITE, 255))
                        if p > 0.18:
                            u2 = ease_out_cubic(clamp01((p - 0.18) / 0.26))
                            bb2 = draw.textbbox((0, 0), w_bot, font=fnt_bot)
                            tw2 = bb2[2] - bb2[0]
                            draw.text(((out_w - tw2) // 2 - bb2[0], int(out_h * 0.39 - bb2[1] + lerp(24 * scale, 0.0, u2))), w_bot, font=fnt_bot, fill=(*GOLD, 255))
                    else:
                        # Transform mode: WORD_TOP -> golden down arrow -> WORD_BOTTOM (00:56 "NINHO ↓ NIÑO"!)
                        bb1 = draw.textbbox((0, 0), w_top, font=fnt_xl)
                        tw1 = bb1[2] - bb1[0]
                        y1 = int(out_h * 0.24 - bb1[1] + lerp(22 * scale, 0.0, intro))
                        draw.text(((out_w - tw1) // 2 - bb1[0], y1), w_top, font=fnt_xl, fill=(*WHITE, 255))
                        if w_bot and p > 0.22:
                            u2 = ease_out_cubic(clamp01((p - 0.22) / 0.24))
                            # Golden downward arrow between top and bottom words
                            ay0, ay1 = int(out_h * 0.335), int(out_h * 0.365)
                            draw.line([(out_w // 2, ay0), (out_w // 2, ay1)], fill=(*GOLD, 255), width=max(5, int(9 * scale)))
                            ah = int(16 * scale)
                            draw.polygon([(out_w // 2, ay1 + ah), (out_w // 2 - ah, ay1 - 2), (out_w // 2 + ah, ay1 - 2)], fill=(*GOLD, 255))
                            bb2 = draw.textbbox((0, 0), w_bot, font=fnt_bot)
                            tw2 = bb2[2] - bb2[0]
                            y2 = int(out_h * 0.395 - bb2[1] + lerp(22 * scale, 0.0, u2))
                            draw.text(((out_w - tw2) // 2 - bb2[0], y2), w_bot, font=fnt_bot, fill=(*GOLD, 255))

            # Crisp editorial subtitles + subtle bottom watermark
            active_txt = _active_block_for_time(blocks, local_t)
            _draw_editorial_subtitle(draw, out_w, out_h, active_txt, hi_words, fonts["sub"], scale, y_ratio=0.69)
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
) -> Path:
    """
    Renders real music-video scenes (clip_hook, clip_scene, lyric_break, quote_card, outro_question)
    at 30fps with dark cinema grading, sleek top song pill / frosted quote card / golden italic lyrics /
    editorial subtitles / giant outro question!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    scale = out_w / 1080.0
    vtype = str(scene.get("scene_type") or "clip_scene").strip().lower()
    hi_words = list(scene.get("highlight_words") or [])

    # 1. Build a crisp static RGBA HUD PNG for this scene (pill / quote card / italic lyrics / outro question / watermark)
    hud = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hud)

    # Subtle cinematic dark top & deeper bottom vignette (also masks any residual burned-in video subs!)
    for y_step in range(18):
        a_top = int((1.0 - y_step / 18.0) * 130)
        y0 = int(y_step * (out_h * 0.24) / 18.0)
        y1 = int((y_step + 1) * (out_h * 0.24) / 18.0)
        hd.rectangle([0, y0, out_w, y1], fill=(5, 8, 16, a_top))

        frac = y_step / 17.0
        a_bot = int((frac ** 1.25) * 238)
        by0 = int(out_h * 0.60 + y_step * (out_h * 0.40) / 18.0)
        by1 = int(out_h * 0.60 + (y_step + 1) * (out_h * 0.40) / 18.0)
        hd.rectangle([0, by0, out_w, by1], fill=(5, 9, 20, a_bot))

    if vtype in ("clip_hook", "lyric_break"):
        _draw_song_pill(hd, out_w, out_h, song_label, fonts["pill"], scale, y_ratio=0.145)

    if vtype == "lyric_break":
        # Golden-ivory italic serif lyric lines at lower third (00:06 / 00:24 / 00:44 ref!)
        raw_lines = scene.get("lyric_lines") or []
        if isinstance(raw_lines, str):
            raw_lines = [ln.strip() for ln in raw_lines.split("\n") if ln.strip()]
        if not raw_lines:
            raw_lines = [str(scene.get("quote_text") or scene.get("narration") or "").strip()]
        fnt_lyr = fonts["lyric"]
        wrapped: List[str] = []
        for raw_ln in raw_lines[:3]:
            cur: List[str] = []
            for wd in str(raw_ln).split():
                cand = " ".join(cur + [wd])
                bb = hd.textbbox((0, 0), cand, font=fnt_lyr)
                if (bb[2] - bb[0]) <= int(out_w * 0.84) or not cur:
                    cur.append(wd)
                else:
                    wrapped.append(" ".join(cur))
                    cur = [wd]
            if cur:
                wrapped.append(" ".join(cur))
        wrapped = wrapped[:3]
        lh = int(58 * scale)
        ly = int(out_h * 0.72) - (lh * len(wrapped)) // 2
        for ln in wrapped:
            bb = hd.textbbox((0, 0), ln, font=fnt_lyr)
            tw = bb[2] - bb[0]
            lx = (out_w - tw) // 2 - bb[0]
            hd.text((lx, ly + int(3 * scale)), ln, font=fnt_lyr, fill=(0, 0, 0, 200))
            hd.text((lx, ly), ln, font=fnt_lyr, fill=(*GOLD_SOFT, 255))
            ly += lh

    elif vtype == "quote_card":
        # Sleek frosted rounded glass editorial quote box at top (00:42 ref!)
        q_txt = str(scene.get("quote_text") or scene.get("narration") or "").strip()[:76]
        q_hi = str(scene.get("quote_highlight") or "").strip().lower()
        if q_txt:
            disp = f"« {q_txt} »"
            fnt_q = fonts["quote"]
            fnt_qs = fonts["quote_sub"]
            # Wrap into max 2 lines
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
                fill=(10, 14, 22, 185),
                outline=(255, 255, 255, 75),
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
                    hd.text((qx, qy), wd, font=fnt_q, fill=(*GOLD, 255) if is_qhi else (*WHITE, 245))
                    qx += ws_q[wi] + sw_q
                qy += ql_h
            # Small credit below quote
            cred = (song_label or "").upper()[:34]
            if cred:
                cbb = hd.textbbox((0, 0), cred, font=fnt_qs)
                cw_c = cbb[2] - cbb[0]
                hd.text(((out_w - cw_c) // 2 - cbb[0], by0 + box_h - int(32 * scale)), cred, font=fnt_qs, fill=(210, 218, 232, 175))

    elif vtype == "outro_question":
        # Giant stacked bold engagement question (01:12 "QUEL SON / APRÈS ?" ref!)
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
        hd.text(((out_w - tw2) // 2 - bb2[0], y2), line2, font=fnt_o, fill=(*GOLD, 255), stroke_width=max(2, int(4 * scale)), stroke_fill=(0, 0, 0, 190))

    _draw_watermark(hd, out_w, out_h, watermark, fonts["wm"], scale)
    hud_png = work_dir / f"bd_hud_{idx:02d}.png"
    hud.save(hud_png, compress_level=1)

    # 2. Build tight subtitle ffconcat strip ONLY for spoken scenes (NOT lyric_break!)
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
            _draw_editorial_subtitle(sd, out_w, band_h, btxt, hi_words, fonts["sub"], scale, y_ratio=0.50)
            s_p = sub_dir / f"s_{bi:03d}.png"
            s_img.save(s_p, compress_level=1)
            _push(s_p, fdur)

        if cursor < scene_dur + 0.25:
            _push(blank_p, (scene_dur + 0.25) - cursor)
        sp_b = str(blank_p.resolve()).replace("'", "'\\''")
        lines_ff.append(f"file '{sp_b}'")
        sub_concat = sub_dir / "subs.ffconcat"
        sub_concat.write_text("\n".join(lines_ff) + "\n", encoding="utf-8")

    # 3. Cut & cinema-grade real clip footage + composite HUD + strip subtitles in ONE fast FFmpeg pass!
    grade = (
        "hue=s=0.18,eq=contrast=1.18:brightness=-0.06"
        if vtype == "outro_question"
        else (
            "eq=contrast=1.10:brightness=-0.10:saturation=0.82"
            if vtype in ("quote_card", "lyric_break")
            else "eq=contrast=1.08:brightness=-0.04:saturation=1.06"
        )
    )
    # Use real 1.0x timing on lyric_break so lips & music stay 100% synced!
    # Scale 1.20x + upward crop bias (0.14) cleanly removes burned-in bottom YouTube subtitles
    # & letterbox bars while keeping the artist centered!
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

    if sub_concat is not None and sub_concat.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(sub_concat)])
        filter_parts.append("[2:v]fps=30[subv]")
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
