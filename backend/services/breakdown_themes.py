"""
Signature Visual Themes, Official Album Vinyl Fetcher & Viral Motion Components
learned from trending @decode.rap-style French rap documentary breakdowns.

Supports 6 bespoke atmospheric themes (Midnight Navy, Luxury Espresso, Crimson Noir,
Sunburst Gold, Cosmic Cyan, Emerald Noir), official iTunes album art + spinning vinyl,
animated calendar date cards, red rubber stamps, floating clip icons, top-right motif
badges, and an animated cursor-click Subscribe CTA screen.
"""

from __future__ import annotations

import math
import re
import urllib.parse
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from services.morale_renderer import clamp01, ease_out_cubic, lerp

_HTTP_HEADERS = {
    "User-Agent": "ClipPulseEditorial/3.1 (https://github.com/khey33k/clippulse) httpx/0.27"
}

THEME_PALETTES: Dict[str, Dict[str, Any]] = {
    "midnight_navy": {
        "top": (8, 15, 34),
        "mid": (17, 34, 68),
        "bot": (5, 10, 24),
        "accent": (244, 185, 59),       # Warm Gold
        "accent_soft": (246, 214, 134),
        "secondary": (217, 43, 75),     # Crimson
        "dune": None,
        "sunburst": False,
        "star_tint": (205, 222, 255),
    },
    "luxury_espresso": {
        "top": (26, 16, 8),
        "mid": (54, 33, 15),
        "bot": (15, 9, 4),
        "accent": (244, 190, 70),       # Champagne Gold
        "accent_soft": (250, 220, 148),
        "secondary": (228, 72, 62),
        "dune": (38, 23, 11),
        "sunburst": False,
        "star_tint": (245, 215, 165),
    },
    "crimson_noir": {
        "top": (42, 9, 13),
        "mid": (74, 16, 22),
        "bot": (18, 4, 6),
        "accent": (244, 185, 59),       # Gold
        "accent_soft": (255, 120, 120),
        "secondary": (239, 68, 68),     # Bright Crimson
        "dune": (52, 12, 17),
        "sunburst": False,
        "star_tint": (255, 195, 185),
    },
    "sunburst_gold": {
        "top": (28, 22, 15),
        "mid": (52, 41, 26),
        "bot": (15, 12, 8),
        "accent": (246, 194, 66),       # Luxury Gold
        "accent_soft": (252, 226, 150),
        "secondary": (224, 72, 58),
        "dune": None,
        "sunburst": True,
        "star_tint": (252, 228, 170),
    },
    "cosmic_cyan": {
        "top": (6, 14, 32),
        "mid": (15, 38, 74),
        "bot": (4, 9, 20),
        "accent": (56, 189, 248),       # Electric Ice Cyan
        "accent_soft": (165, 228, 255),
        "secondary": (244, 185, 59),    # Gold contrast
        "dune": None,
        "sunburst": False,
        "star_tint": (185, 234, 255),
    },
    "emerald_noir": {
        "top": (6, 26, 22),
        "mid": (14, 52, 44),
        "bot": (4, 14, 12),
        "accent": (52, 211, 153),       # Rich Emerald
        "accent_soft": (167, 243, 208),
        "secondary": (244, 185, 59),
        "dune": (10, 38, 32),
        "sunburst": False,
        "star_tint": (185, 245, 225),
    },
}

VALID_THEMES = tuple(THEME_PALETTES.keys())
VALID_MOTIFS = ("moon", "crown", "mic", "pyramid", "diamond", "flame", "sprout", "music")


def resolve_theme_name(requested: str, song_title: str = "") -> str:
    req = (requested or "auto").strip().lower()
    if req in THEME_PALETTES:
        return req
    low = (song_title or "").lower()
    if any(k in low for k in ("fendi", "gucci", "dior", "lv", "louis", "prada", "luxe", "biff", "jefe")):
        return "luxury_espresso"
    if any(k in low for k in ("c63", "amg", "pyramide", "or", "diamant", "couronne", "king", "roi", "trone")):
        return "sunburst_gold"
    if any(k in low for k in ("boussole", "guerre", "sang", "mort", "feu", "scarface", "enfer", "malcolm")):
        return "crimson_noir"
    if any(k in low for k in ("uranus", "angela", "pluie", "ciel", "etoile", "planete", "space", "monde", "mer")):
        return "cosmic_cyan"
    if any(k in low for k in ("oseille", "billet", "dollars", "cash", "kichta", "benef", "love")):
        return "emerald_noir"
    return "midnight_navy"


def get_theme_palette(theme_name: str) -> Dict[str, Any]:
    return THEME_PALETTES.get(theme_name, THEME_PALETTES["midnight_navy"])


@lru_cache(maxsize=12)
def _theme_backdrop_base(w: int, h: int, theme_name: str) -> np.ndarray:
    pal = get_theme_palette(theme_name)
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    dist = np.sqrt(((xx - 0.5) * 1.15) ** 2 + ((yy - 0.40) * 0.92) ** 2)
    glow = np.clip(1.0 - dist * 1.12, 0.0, 1.0) ** 1.65

    bg = np.zeros((h, w, 3), dtype=np.float32)
    top, mid, bot = pal["top"], pal["mid"], pal["bot"]
    for c in range(3):
        vert = top[c] * (1.0 - yy) + bot[c] * yy
        bg[:, :, c] = vert + (mid[c] - vert) * glow * 1.38

    img = np.clip(bg, 0, 255).astype(np.uint8)

    # Baked fine starfield / luxury dust motes
    rng = np.random.default_rng(202605 + sum(ord(ch) for ch in theme_name))
    n_stars = 145
    sx = rng.integers(8, w - 8, size=n_stars)
    sy = rng.integers(8, h - 8, size=n_stars)
    sr = rng.choice([1, 1, 1, 2], size=n_stars)
    sb = rng.uniform(0.24, 0.78, size=n_stars)
    st = pal["star_tint"]
    for x, y, r, b in zip(sx, sy, sr, sb):
        col = (int(st[0] * b), int(st[1] * b), int(st[2] * b))
        cv2.circle(img, (int(x), int(y)), int(r), col, -1, cv2.LINE_AA)
    return img


@lru_cache(maxsize=8)
def _ghost_title_layer(w: int, h: int, ghost_word: str, font_path: Optional[str]) -> Optional[np.ndarray]:
    """Subtle giant low-opacity song-title watermark anchored near bottom (like @decode.rap CAPUCHE)."""
    clean = re.sub(r"[^A-Z0-9ÉÈÊÀÂÇÙÛÔÎ\s-]", "", (ghost_word or "").upper()).strip()[:14]
    if not clean:
        return None
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    scale = w / 1080.0
    fnt = None
    if font_path:
        for sz in range(250, 90, -14):
            try:
                f_try = ImageFont.truetype(font_path, max(36, int(sz * scale)))
                bb = d.textbbox((0, 0), clean, font=f_try)
                if (bb[2] - bb[0]) <= int(w * 0.94):
                    fnt = f_try
                    break
            except Exception:
                break
    if fnt is None:
        return None
    bb = d.textbbox((0, 0), clean, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (w - tw) // 2 - bb[0]
    ty = int(h * 0.855) - th // 2 - bb[1]
    d.text((tx, ty), clean, font=fnt, fill=(255, 255, 255, 13))
    return np.array(layer, dtype=np.uint8)


def make_themed_backdrop_frame(
    w: int,
    h: int,
    abs_t: float,
    theme_name: str = "midnight_navy",
    ghost_word: str = "",
    impact_font_path: Optional[str] = None,
) -> np.ndarray:
    """
    Generates a living 30fps themed documentary stage:
    - Rotating golden sunburst rays (sunburst_gold)
    - Smoothly drifting layered dunes (luxury_espresso, crimson_noir, emerald_noir)
    - Twinkling starfield + subtle ghost song-title watermark
    """
    pal = get_theme_palette(theme_name)
    frame = _theme_backdrop_base(w, h, theme_name).copy()

    # 1. Animated Sunburst Rays (Werenoi C63 signature!)
    if pal.get("sunburst"):
        ov = frame.copy()
        ox, oy = w // 2, -int(h * 0.08)
        n_rays = 24
        rot = abs_t * 0.055
        radius = int(max(w, h) * 1.45)
        ray_col = (68, 55, 36)
        for ri in range(n_rays):
            a0 = rot + ri * (2.0 * math.pi / n_rays)
            a1 = a0 + (math.pi / n_rays) * 0.72
            pts = np.array(
                [
                    (ox, oy),
                    (int(ox + math.cos(a0) * radius), int(oy + math.sin(a0) * radius)),
                    (int(ox + math.cos(a1) * radius), int(oy + math.sin(a1) * radius)),
                ],
                dtype=np.int32,
            )
            cv2.fillPoly(ov, [pts], ray_col, cv2.LINE_AA)
        # Soft top spotlight dome
        cv2.circle(ov, (w // 2, int(h * 0.02)), int(w * 0.56), (92, 74, 46), -1, cv2.LINE_AA)
        frame = cv2.addWeighted(ov, 0.34, frame, 0.66, 0)

    # 2. Silky Layered Animated Dunes at bottom (Fendi / Boussole signature!)
    dune_col = pal.get("dune")
    if dune_col is not None:
        xs = np.linspace(0, w, 40, dtype=np.float32)
        for li, (base_y_frac, amp_px, freq, phase_spd, mult) in enumerate(
            [
                (0.75, 28.0, 0.0042, 0.55, 1.0),
                (0.83, 22.0, 0.0055, -0.42, 0.72),
            ]
        ):
            ys = (
                h * base_y_frac
                + np.sin(xs * freq + abs_t * phase_spd + li * 1.7) * (amp_px * (w / 1080.0))
            )
            poly = np.vstack(
                [
                    np.column_stack([xs, ys]),
                    np.array([[w, h], [0, h]], dtype=np.float32),
                ]
            ).astype(np.int32)
            c_use = tuple(int(min(255, c * mult)) for c in dune_col)
            ov_d = frame.copy()
            cv2.fillPoly(ov_d, [poly], c_use, cv2.LINE_AA)
            frame = cv2.addWeighted(ov_d, 0.68, frame, 0.32, 0)

    # 3. Twinkling ambient stars / motes
    st = pal["star_tint"]
    for i in range(18):
        x = int(((i * 197 + 83) % 94 + 3) / 100.0 * w)
        y = int(((i * 313 + 47) % 92 + 4) / 100.0 * h)
        tw = 0.32 + 0.68 * abs(math.sin(abs_t * (1.2 + (i % 5) * 0.35) + i * 1.7))
        col = (int(st[0] * tw), int(st[1] * tw), int(st[2] * tw))
        r = 2 if (i % 4 == 0 and w >= 900) else 1
        cv2.circle(frame, (x, y), r, col, -1, cv2.LINE_AA)

    # 4. Giant ultra-subtle ghost title watermark at bottom
    if ghost_word:
        gl = _ghost_title_layer(w, h, ghost_word, impact_font_path)
        if gl is not None:
            alpha = (gl[:, :, 3:4].astype(np.float32) / 255.0)
            frame = np.clip(
                frame.astype(np.float32) * (1.0 - alpha) + gl[:, :, :3].astype(np.float32) * alpha,
                0,
                255,
            ).astype(np.uint8)

    return frame


def draw_corner_motif(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    motif: str,
    accent_rgb: Tuple[int, int, int],
    scale: float,
    abs_t: float = 0.0,
) -> None:
    """Signature small glowing motif badge in the top-right corner (moon, crown, mic, pyramid, etc.)."""
    m = (motif or "music").strip().lower()
    cx = int(w * 0.915)
    cy = int(h * 0.055 + math.sin(abs_t * 1.8) * 3.0 * scale)
    r = int(20 * scale)
    acc = (*accent_rgb, 235)
    soft = (255, 250, 230, 235)

    if m == "moon":
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=soft)
        draw.ellipse([cx - int(r * 0.25), cy - int(r * 1.05), cx + int(r * 1.35), cy + int(r * 0.85)], fill=(12, 18, 34, 240))
    elif m == "crown":
        pts = [
            (cx - r, cy + int(r * 0.6)),
            (cx - int(r * 1.05), cy - int(r * 0.5)),
            (cx - int(r * 0.4), cy + int(r * 0.05)),
            (cx, cy - int(r * 0.85)),
            (cx + int(r * 0.4), cy + int(r * 0.05)),
            (cx + int(r * 1.05), cy - int(r * 0.5)),
            (cx + r, cy + int(r * 0.6)),
        ]
        draw.polygon(pts, fill=acc)
    elif m == "pyramid":
        pts = [(cx, cy - r), (cx - int(r * 1.1), cy + int(r * 0.85)), (cx + int(r * 1.1), cy + int(r * 0.85))]
        draw.polygon(pts, fill=acc)
        draw.line([(cx, cy - r), (cx, cy + int(r * 0.85))], fill=(30, 24, 14, 180), width=max(1, int(2 * scale)))
    elif m == "diamond":
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        draw.polygon(pts, fill=acc, outline=soft)
    elif m == "mic":
        draw.rounded_rectangle([cx - int(r * 0.48), cy - r, cx + int(r * 0.48), cy + int(r * 0.15)], radius=int(r * 0.45), fill=soft)
        draw.arc([cx - int(r * 0.78), cy - int(r * 0.35), cx + int(r * 0.78), cy + int(r * 0.55)], 0, 180, fill=acc, width=max(2, int(3 * scale)))
        draw.line([(cx, cy + int(r * 0.55)), (cx, cy + int(r * 0.95))], fill=acc, width=max(2, int(3 * scale)))
    elif m == "sprout":
        draw.line([(cx, cy + int(r * 0.9)), (cx, cy - int(r * 0.2))], fill=(74, 222, 128, 240), width=max(2, int(3 * scale)))
        draw.ellipse([cx - int(r * 0.95), cy - int(r * 0.85), cx, cy - int(r * 0.05)], fill=(74, 222, 128, 240))
        draw.ellipse([cx, cy - int(r * 0.95), cx + int(r * 0.95), cy - int(r * 0.15)], fill=(134, 239, 172, 240))
    elif m == "flame":
        pts = [
            (cx, cy - int(r * 1.1)),
            (cx + int(r * 0.75), cy + int(r * 0.1)),
            (cx + int(r * 0.5), cy + int(r * 0.85)),
            (cx, cy + int(r * 1.0)),
            (cx - int(r * 0.5), cy + int(r * 0.85)),
            (cx - int(r * 0.75), cy + int(r * 0.1)),
        ]
        draw.polygon(pts, fill=acc)
    else:
        # Clean vinyl/note circle
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=acc, width=max(2, int(3 * scale)))
        draw.ellipse([cx - int(r * 0.32), cy - int(r * 0.32), cx + int(r * 0.32), cy + int(r * 0.32)], fill=acc)


def fetch_album_cover(
    query: str,
    out_jpg: Path,
    fallback_path: Optional[Path] = None,
) -> Optional[Path]:
    """
    Fetches ultra-crisp 600x600 official album/single artwork via Apple iTunes Search API
    (0 €, zero API key, reliable, watermark-free!) for the spinning album_vinyl scene.
    """
    clean_q = re.sub(r"\s+", " ", (query or "").strip())
    if not clean_q:
        return fallback_path if (fallback_path and fallback_path.exists()) else None
    if out_jpg.exists() and out_jpg.stat().st_size > 4000:
        return out_jpg

    try:
        tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9éèêàâçùûôî]+", clean_q) if len(t) >= 3]
        with httpx.Client(timeout=8.0, follow_redirects=True, headers=_HTTP_HEADERS) as client:
            for entity in ("album", "song"):
                r = client.get(
                    "https://itunes.apple.com/search",
                    params={"term": clean_q, "country": "fr", "entity": entity, "limit": 8},
                )
                if r.status_code != 200:
                    continue
                results = r.json().get("results") or []
                if not results:
                    continue
                # Score results so we strongly prefer the EXACT artist + album/track name (never random covers!)
                def _score_item(it: Dict[str, Any]) -> int:
                    hay = f"{it.get('artistName', '')} {it.get('collectionName', '')} {it.get('trackName', '')}".lower()
                    artist_hay = str(it.get("artistName", "")).lower()
                    sc = sum(2 for tok in tokens if tok in hay)
                    if tokens and tokens[0] in artist_hay:
                        sc += 5
                    if "remix" in hay or "karaoke" in hay or "tribute" in hay or "instrumental" in hay:
                        sc -= 6
                    return sc

                results.sort(key=_score_item, reverse=True)
                for item in results:
                    if _score_item(item) < 2:
                        continue
                    art_url = str(item.get("artworkUrl100") or "").strip()
                    if not art_url:
                        continue
                    hi_url = art_url.replace("100x100bb", "600x600bb")
                    ir = client.get(hi_url)
                    if ir.status_code == 200 and len(ir.content) > 5000:
                        with Image.open(BytesIO(ir.content)) as im:
                            im.load()
                            if im.width >= 200 and im.height >= 200:
                                out_jpg.parent.mkdir(parents=True, exist_ok=True)
                                im.convert("RGB").save(out_jpg, format="JPEG", quality=93)
                                return out_jpg
    except Exception:
        pass

    return fallback_path if (fallback_path and fallback_path.exists()) else None


def build_vinyl_disc_rgba(diam: int, accent_rgb: Tuple[int, int, int]) -> Image.Image:
    """Pre-builds a crisp grooved black vinyl record RGBA image with metallic grooves & golden center label."""
    disc = Image.new("RGBA", (diam, diam), (0, 0, 0, 0))
    d = ImageDraw.Draw(disc)
    cx, cy = diam // 2, diam // 2
    r_outer = diam // 2 - 2
    d.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], fill=(14, 15, 20, 255), outline=(48, 52, 64, 255), width=2)
    # Subtle concentric vinyl grooves
    for gr in range(int(r_outer * 0.42), int(r_outer * 0.94), max(4, diam // 42)):
        col = (34, 38, 48, 220) if (gr % 2 == 0) else (22, 24, 32, 220)
        d.ellipse([cx - gr, cy - gr, cx + gr, cy + gr], outline=col, width=1)
    # Diagonal specular shine on vinyl so rotation is visibly hypnotic!
    for a_off in (35, 215):
        d.pieslice(
            [cx - r_outer + 4, cy - r_outer + 4, cx + r_outer - 4, cy + r_outer - 4],
            start=a_off,
            end=a_off + 24,
            fill=(255, 255, 255, 20),
        )
    # Center accent label + spindle hole
    rl = int(r_outer * 0.34)
    d.ellipse([cx - rl, cy - rl, cx + rl, cy + rl], fill=(*accent_rgb, 255), outline=(255, 240, 190, 255), width=2)
    # Tiny marker notch on label so spin reads smoothly
    d.line([(cx, cy - rl + 4), (cx, cy - int(rl * 0.35))], fill=(18, 16, 12, 220), width=max(2, diam // 120))
    rh = max(5, int(r_outer * 0.08))
    d.ellipse([cx - rh, cy - rh, cx + rh, cy + rh], fill=(10, 12, 18, 255))
    return disc


def draw_calendar_date_card(
    pil_frame: Image.Image,
    month_label: str,
    year_label: str,
    p: float,
    abs_t: float,
    out_w: int,
    out_h: int,
    scale: float,
    impact_font_path: Optional[str],
    bold_font_path: Optional[str],
) -> None:
    """Renders an iconic spring-pop iOS-style editorial calendar card (e.g. MAI / 2025, DÉC / 2021)."""
    intro = ease_out_cubic(clamp01(p / 0.24))
    overshoot = 1.0 + 0.06 * math.sin(clamp01(p / 0.35) * math.pi)
    sc = lerp(0.72, 1.0, intro) * overshoot
    cw = max(80, int(360 * scale * sc))
    ch = max(80, int(385 * scale * sc))
    rad = int(38 * scale * sc)
    hdr_h = int(ch * 0.28)

    card = Image.new("RGBA", (cw + 40, ch + 40), (0, 0, 0, 0))
    # Soft drop shadow
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([20, 28, 20 + cw, 28 + ch], radius=rad, fill=(0, 0, 0, 155))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(6, int(14 * scale))))
    card = Image.alpha_composite(card, sh)

    cd = ImageDraw.Draw(card)
    x0, y0 = 20, 20
    # Crisp off-white calendar body
    cd.rounded_rectangle([x0, y0, x0 + cw, y0 + ch], radius=rad, fill=(248, 248, 250, 255))
    # Crimson calendar top banner
    cd.rounded_rectangle([x0, y0, x0 + cw, y0 + hdr_h + rad], radius=rad, fill=(230, 56, 72, 255))
    cd.rectangle([x0, y0 + hdr_h, x0 + cw, y0 + hdr_h + rad + 2], fill=(248, 248, 250, 255))

    m_txt = (month_label or "DATE").strip().upper()[:10]
    y_txt = (year_label or "2025").strip().upper()[:8]
    f_mon = ImageFont.truetype(bold_font_path, max(16, int(52 * scale * sc))) if bold_font_path else ImageFont.load_default()
    f_yr = ImageFont.truetype(impact_font_path, max(24, int(124 * scale * sc))) if impact_font_path else ImageFont.load_default()
    # Auto-fit year text if wider than card
    if impact_font_path:
        for sz in range(124, 52, -8):
            f_try = ImageFont.truetype(impact_font_path, max(20, int(sz * scale * sc)))
            bb_t = cd.textbbox((0, 0), y_txt, font=f_try)
            if (bb_t[2] - bb_t[0]) <= int(cw * 0.84):
                f_yr = f_try
                break

    bm = cd.textbbox((0, 0), m_txt, font=f_mon)
    cd.text(
        (x0 + (cw - (bm[2] - bm[0])) // 2 - bm[0], y0 + (hdr_h - (bm[3] - bm[1])) // 2 - bm[1]),
        m_txt,
        font=f_mon,
        fill=(255, 255, 255, 255),
    )
    by = cd.textbbox((0, 0), y_txt, font=f_yr)
    body_mid = y0 + hdr_h + (ch - hdr_h) // 2
    cd.text(
        (x0 + (cw - (by[2] - by[0])) // 2 - by[0], body_mid - (by[3] - by[1]) // 2 - by[1]),
        y_txt,
        font=f_yr,
        fill=(22, 24, 32, 255),
    )

    px = (out_w - card.width) // 2
    py = int(out_h * 0.34 - card.height // 2 + lerp(44 * scale, 0.0, intro) + math.sin(abs_t * 2.0) * 5 * scale)
    pil_frame.alpha_composite(card, (px, py))


def draw_subscribe_cta_card(
    draw: ImageDraw.ImageDraw,
    out_w: int,
    out_h: int,
    p: float,
    abs_t: float,
    accent_rgb: Tuple[int, int, int],
    scale: float,
    fonts: Dict[str, Any],
    top_line: str = "Propose ton son",
    bottom_line: str = "en commentaire",
) -> None:
    """
    Renders the signature viral closing CTA card (@decode.rap 01:20 style):
    - Floating golden down arrow ↓
    - Bold stacked headline ('Propose ton son' / 'en commentaire' with accent highlight)
    - Circular music note emblem
    - Animated cursor gliding in & clicking 'S'abonner' -> pops into 'Abonné ✓' with ripple!
    """
    intro = ease_out_cubic(clamp01(p / 0.24))
    cx = out_w // 2

    # 1. Animated bouncing golden downward arrow
    ay = int(out_h * 0.245 + math.sin(abs_t * 5.0) * 7 * scale)
    ah = int(20 * scale)
    draw.line([(cx, ay - ah), (cx, ay + int(8 * scale))], fill=(*accent_rgb, 240), width=max(3, int(6 * scale)))
    draw.polygon(
        [(cx, ay + int(18 * scale)), (cx - int(14 * scale), ay), (cx + int(14 * scale), ay)],
        fill=(*accent_rgb, 240),
    )

    # 2. Stacked editorial headline
    f_cta = fonts["sub"]
    l1 = (top_line or "Propose ton son").strip()[:28]
    l2 = (bottom_line or "en commentaire").strip()[:28]
    y1 = int(out_h * 0.295 + lerp(20 * scale, 0.0, intro))
    bb1 = draw.textbbox((0, 0), l1, font=f_cta)
    draw.text(((out_w - (bb1[2] - bb1[0])) // 2 - bb1[0], y1), l1, font=f_cta, fill=(255, 255, 255, 255))

    y2 = y1 + int(70 * scale)
    words2 = l2.split()
    sp = int(14 * scale)
    ws2 = [draw.textbbox((0, 0), wd, font=f_cta)[2] - draw.textbbox((0, 0), wd, font=f_cta)[0] for wd in words2]
    x2 = (out_w - (sum(ws2) + sp * max(0, len(words2) - 1))) // 2
    for wi, wd in enumerate(words2):
        col = (*accent_rgb, 255) if wi == len(words2) - 1 else (255, 255, 255, 255)
        draw.text((x2, y2), wd, font=f_cta, fill=col)
        x2 += ws2[wi] + sp

    # 3. Circular music badge
    cy_m = int(out_h * 0.445)
    rm = int(42 * scale)
    draw.ellipse([cx - rm, cy_m - rm, cx + rm, cy_m + rm], fill=(32, 38, 54, 235), outline=(255, 255, 255, 110), width=max(2, int(3 * scale)))
    f_p = fonts["pill_lg"]
    nb = draw.textbbox((0, 0), "♪", font=f_p)
    draw.text((cx - (nb[2] - nb[0]) // 2 - nb[0], cy_m - (nb[3] - nb[1]) // 2 - nb[1]), "♪", font=f_p, fill=(*accent_rgb, 255))

    # 4. Animated Subscribe Pill ('S'abonner' -> click at p=0.52 -> 'Abonné ✓' + burst ring!)
    clicked = p >= 0.52
    click_u = clamp01((p - 0.52) / 0.22) if clicked else 0.0
    btn_scale = 1.0 - 0.07 * math.sin(clamp01((p - 0.48) / 0.14) * math.pi) if 0.48 <= p <= 0.62 else 1.0
    bw = int(285 * scale * btn_scale)
    bh = int(84 * scale * btn_scale)
    by = int(out_h * 0.545)

    # Expanding click ripple ring
    if clicked and click_u < 0.95:
        rr = int(lerp(bh * 0.5, bw * 0.68, ease_out_cubic(click_u)))
        ra = int((1.0 - click_u) * 190)
        draw.ellipse([cx - rr, by - int(rr * 0.55), cx + rr, by + int(rr * 0.55)], outline=(*accent_rgb, ra), width=max(2, int(4 * scale)))

    btn_fill = (82, 92, 112, 235) if clicked else (238, 45, 82, 248)
    btn_out = (*accent_rgb, 210) if clicked else (255, 140, 160, 210)
    draw.rounded_rectangle(
        [cx - bw // 2, by - bh // 2, cx + bw // 2, by + bh // 2],
        radius=bh // 2,
        fill=btn_fill,
        outline=btn_out,
        width=max(2, int(3 * scale)),
    )
    btn_txt = "Abonné" if clicked else "S'abonner"
    btb = draw.textbbox((0, 0), btn_txt, font=f_p)
    tw_b = btb[2] - btb[0]
    th_b = btb[3] - btb[1]
    chk_w = int(34 * scale) if clicked else 0
    tx_b = cx - (tw_b + chk_w) // 2
    draw.text(
        (tx_b - btb[0], by - th_b // 2 - btb[1]),
        btn_txt,
        font=f_p,
        fill=(255, 255, 255, 255),
    )
    if clicked:
        # Crisp custom 2-stroke vector checkmark (zero missing-glyph tofu box on any font!)
        ck_x = tx_b + tw_b + int(12 * scale)
        ck_y = by + int(2 * scale)
        draw.line(
            [
                (ck_x, ck_y),
                (ck_x + int(7 * scale), ck_y + int(8 * scale)),
                (ck_x + int(20 * scale), ck_y - int(9 * scale)),
            ],
            fill=(*accent_rgb, 255),
            width=max(3, int(4 * scale)),
            joint="curve",
        )

    # 5. Sleek animated white pointer cursor gliding to button and clicking!
    cur_u = ease_out_cubic(clamp01((p - 0.12) / 0.36))
    cur_x = int(lerp(cx + 185 * scale, cx + 44 * scale, cur_u))
    cur_y = int(lerp(by + 165 * scale, by + 12 * scale, cur_u))
    if 0.48 <= p <= 0.57:
        cur_y += int(6 * scale)  # physical press depression
    s_c = 1.0 * scale
    cursor_pts = [
        (cur_x, cur_y),
        (cur_x, cur_y + int(44 * s_c)),
        (cur_x + int(11 * s_c), cur_y + int(33 * s_c)),
        (cur_x + int(20 * s_c), cur_y + int(48 * s_c)),
        (cur_x + int(27 * s_c), cur_y + int(44 * s_c)),
        (cur_x + int(18 * s_c), cur_y + int(29 * s_c)),
        (cur_x + int(33 * s_c), cur_y + int(29 * s_c)),
    ]
    draw.polygon(cursor_pts, fill=(255, 255, 255, 255), outline=(14, 18, 28, 255))


def draw_extra_vector_template(
    frame_rgb: np.ndarray,
    template: str,
    p: float,
    abs_t: float,
    w: int,
    h: int,
    scale: float,
    accent_rgb: Tuple[int, int, int],
    scene: Dict[str, Any],
) -> bool:
    """
    Renders the new viral 30fps vector templates learned from the 9 trending videos:
    - 'padlock_reveal'  (golden padlock locking/unlocking smoothly)
    - 'phone_lockscreen' (sleek iPhone with 03:12 clock + floating notification hearts)
    - 'speedometer_dial' (luxury tachometer/watch dial with sweeping red needle)
    Returns True if handled, False to let caller handle core templates.
    """
    cx = w // 2
    cy = int(h * 0.435)
    intro = ease_out_cubic(clamp01(p / 0.25))
    tpl = (template or "").strip().lower()

    if tpl == "padlock_reveal":
        # Golden padlock (PNL Capuche / Dans ta rue / Fendi / Boussole signature!)
        sc = lerp(0.74, 1.0, intro)
        bw = int(196 * scale * sc)
        bh = int(154 * scale * sc)
        by0 = cy - int(22 * scale * sc)
        # Soft radial aura
        for rm, ag in ((1.3, 0.04), (0.85, 0.07)):
            ov = frame_rgb.copy()
            cv2.circle(ov, (cx, cy + int(20 * scale)), int(165 * scale * rm), accent_rgb, -1, cv2.LINE_AA)
            frame_rgb[:] = cv2.addWeighted(ov, ag * intro, frame_rgb, 1.0 - ag * intro, 0)

        # Metallic silver shackle animating smoothly (pops open slightly at p > 0.48)
        sh_lift = int(lerp(0, 26 * scale, ease_out_cubic(clamp01((p - 0.48) / 0.28))))
        sh_w = int(66 * scale * sc)
        sh_h = int(76 * scale * sc)
        sh_cy = by0 - int(10 * scale * sc) - sh_lift
        cv2.ellipse(frame_rgb, (cx, sh_cy), (sh_w, sh_h), 0, 180, 360, (218, 224, 236), max(12, int(22 * scale * sc)), cv2.LINE_AA)
        cv2.line(frame_rgb, (cx - sh_w, sh_cy), (cx - sh_w, by0 + int(18 * scale)), (218, 224, 236), max(12, int(22 * scale * sc)), cv2.LINE_AA)
        cv2.line(frame_rgb, (cx + sh_w, sh_cy), (cx + sh_w, by0 + int(18 * scale) - sh_lift), (218, 224, 236), max(12, int(22 * scale * sc)), cv2.LINE_AA)

        # Rounded golden padlock body
        x0, x1 = cx - bw // 2, cx + bw // 2
        y1 = by0 + bh
        rad = int(28 * scale * sc)
        cv2.rectangle(frame_rgb, (x0 + rad, by0), (x1 - rad, y1), accent_rgb, -1)
        cv2.rectangle(frame_rgb, (x0, by0 + rad), (x1, y1 - rad), accent_rgb, -1)
        for ccx, ccy in ((x0 + rad, by0 + rad), (x1 - rad, by0 + rad), (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
            cv2.circle(frame_rgb, (ccx, ccy), rad, accent_rgb, -1, cv2.LINE_AA)
        # Keyhole silhouette
        kh_y = by0 + int(bh * 0.44)
        cv2.circle(frame_rgb, (cx, kh_y), max(10, int(18 * scale * sc)), (22, 24, 34), -1, cv2.LINE_AA)
        k_pts = np.array(
            [(cx - int(9 * scale * sc), kh_y + int(6 * scale)), (cx + int(9 * scale * sc), kh_y + int(6 * scale)), (cx + int(15 * scale * sc), kh_y + int(46 * scale * sc)), (cx - int(15 * scale * sc), kh_y + int(46 * scale * sc))],
            dtype=np.int32,
        )
        cv2.fillPoly(frame_rgb, [k_pts], (22, 24, 34), cv2.LINE_AA)
        return True

    if tpl == "phone_lockscreen":
        # Sleek dark iPhone silhouette with glowing bezel & floating notification pulses (PNL Capuche!)
        sc = lerp(0.84, 1.0, intro)
        pw = int(310 * scale * sc)
        ph = int(580 * scale * sc)
        x0, y0 = cx - pw // 2, int(h * 0.42 - ph // 2 + math.sin(abs_t * 1.8) * 6 * scale)
        x1, y1 = x0 + pw, y0 + ph
        rad = int(46 * scale * sc)
        # Dark glass body
        cv2.rectangle(frame_rgb, (x0 + rad, y0), (x1 - rad, y1), (12, 16, 28), -1)
        cv2.rectangle(frame_rgb, (x0, y0 + rad), (x1, y1 - rad), (12, 16, 28), -1)
        for ccx, ccy in ((x0 + rad, y0 + rad), (x1 - rad, y0 + rad), (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
            cv2.circle(frame_rgb, (ccx, ccy), rad, (12, 16, 28), -1, cv2.LINE_AA)
        # Glowing metallic frame outline
        cv2.rectangle(frame_rgb, (x0 + rad, y0), (x1 - rad, y0 + 3), (120, 136, 170), -1)
        cv2.rectangle(frame_rgb, (x0 + rad, y1 - 3), (x1 - rad, y1), (95, 110, 145), -1)
        cv2.rectangle(frame_rgb, (x0, y0 + rad), (x0 + 3, y1 - rad), (108, 122, 155), -1)
        cv2.rectangle(frame_rgb, (x1 - 3, y0 + rad), (x1, y1 - rad), (108, 122, 155), -1)
        # Dynamic Island pill
        cv2.rectangle(frame_rgb, (cx - int(42 * scale), y0 + int(22 * scale)), (cx + int(42 * scale), y0 + int(38 * scale)), (4, 6, 10), -1)
        # Animated notification bars popping in sequentially!
        for ni in range(3):
            np_u = ease_out_cubic(clamp01((p - (0.20 + ni * 0.16)) / 0.20))
            if np_u <= 0.02:
                continue
            ny = y0 + int((230 + ni * 84) * scale * sc) + int((1.0 - np_u) * 26 * scale)
            nbw = int(pw * 0.82)
            nbh = int(62 * scale * sc)
            nx0 = cx - nbw // 2
            ov = frame_rgb.copy()
            cv2.rectangle(ov, (nx0, ny), (nx0 + nbw, ny + nbh), (42, 54, 82), -1)
            frame_rgb[:] = cv2.addWeighted(ov, 0.72 * np_u, frame_rgb, 1.0 - 0.72 * np_u, 0)
            cv2.circle(frame_rgb, (nx0 + int(32 * scale), ny + nbh // 2), max(8, int(14 * scale)), accent_rgb if ni == 0 else (235, 68, 92), -1, cv2.LINE_AA)
            cv2.rectangle(frame_rgb, (nx0 + int(62 * scale), ny + int(18 * scale)), (nx0 + int(nbw * 0.78), ny + int(29 * scale)), (225, 232, 245), -1)
            cv2.rectangle(frame_rgb, (nx0 + int(62 * scale), ny + int(37 * scale)), (nx0 + int(nbw * 0.56), ny + int(46 * scale)), (140, 155, 185), -1)
        return True

    if tpl == "speedometer_dial":
        # Luxury golden-rimmed speedometer / watch dial with sweeping red needle (Werenoi C63!)
        rad = int(175 * scale * lerp(0.80, 1.0, intro))
        cv2.circle(frame_rgb, (cx, cy), rad, (18, 20, 26), -1, cv2.LINE_AA)
        cv2.circle(frame_rgb, (cx, cy), rad, accent_rgb, max(8, int(14 * scale)), cv2.LINE_AA)
        # Dial tick marks around 270 deg arc
        for ti in range(13):
            ang = math.radians(135 + ti * (270.0 / 12.0))
            r_in = rad - int((28 if ti % 3 == 0 else 18) * scale)
            r_out = rad - int(10 * scale)
            p0 = (int(cx + math.cos(ang) * r_in), int(cy + math.sin(ang) * r_in))
            p1 = (int(cx + math.cos(ang) * r_out), int(cy + math.sin(ang) * r_out))
            col = (239, 68, 68) if ti >= 10 else (235, 235, 240)
            cv2.line(frame_rgb, p0, p1, col, max(3, int(5 * scale)), cv2.LINE_AA)
        # Sweeping needle revving smoothly up to peak!
        sweep = ease_out_cubic(clamp01((p - 0.08) / 0.65))
        rev_jitter = math.sin(abs_t * 14.0) * 3.5 * sweep
        n_ang = math.radians(145 + sweep * 235.0 + rev_jitter)
        nx = int(cx + math.cos(n_ang) * (rad * 0.72))
        ny = int(cy + math.sin(n_ang) * (rad * 0.72))
        cv2.line(frame_rgb, (cx, cy), (nx, ny), (239, 68, 68), max(6, int(11 * scale)), cv2.LINE_AA)
        cv2.circle(frame_rgb, (cx, cy), max(10, int(18 * scale)), accent_rgb, -1, cv2.LINE_AA)
        return True

    return False


def draw_red_stamp_on_rgba(
    canvas: Image.Image,
    stamp_text: str,
    p: float,
    out_w: int,
    out_h: int,
    scale: float,
    impact_font_path: Optional[str],
) -> None:
    """Slams a tilted distressed crimson rubber stamp onto a desaturated clip frame (PNL Dans ta rue!)."""
    txt = (stamp_text or "CACHÉ").strip().upper()[:22]
    if not txt:
        return
    u = ease_out_cubic(clamp01(p / 0.22))
    sc = lerp(1.65, 1.0, u)
    alpha = int(clamp01(p / 0.14) * 232)

    fnt = ImageFont.truetype(impact_font_path, max(24, int(74 * scale))) if impact_font_path else ImageFont.load_default()
    tmp_d = ImageDraw.Draw(canvas)
    if impact_font_path:
        for sz in range(74, 34, -6):
            ft = ImageFont.truetype(impact_font_path, max(18, int(sz * scale)))
            bb = tmp_d.textbbox((0, 0), txt, font=ft)
            if (bb[2] - bb[0]) <= int(out_w * 0.66):
                fnt = ft
                break
    bb = tmp_d.textbbox((0, 0), txt, font=fnt)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = int(32 * scale), int(18 * scale)
    sw, sh = tw + pad_x * 2, th + pad_y * 2

    stamp = Image.new("RGBA", (sw + 16, sh + 16), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    red = (224, 42, 56, alpha)
    bw = max(4, int(7 * scale))
    sd.rounded_rectangle([8, 8, 8 + sw, 8 + sh], radius=int(12 * scale), outline=red, width=bw)
    sd.rounded_rectangle([16, 16, sw, sh], radius=int(8 * scale), outline=(224, 42, 56, int(alpha * 0.7)), width=max(2, int(2 * scale)))
    sd.text((8 + pad_x - bb[0], 8 + pad_y - bb[1]), txt, font=fnt, fill=red)

    nw, nh = max(32, int(stamp.width * sc)), max(32, int(stamp.height * sc))
    stamp = stamp.resize((nw, nh), Image.Resampling.BILINEAR).rotate(7.5, resample=Image.Resampling.BICUBIC, expand=True)
    px = (out_w - stamp.width) // 2
    py = int(out_h * 0.36 - stamp.height // 2)
    canvas.alpha_composite(stamp, (px, py))


def draw_floating_clip_icons(
    draw: ImageDraw.ImageDraw,
    icon_kind: str,
    p: float,
    abs_t: float,
    out_w: int,
    out_h: int,
    scale: float,
    accent_rgb: Tuple[int, int, int],
) -> None:
    """
    Renders floating animated minimalist icons directly onto a real dimmed music video clip
    (PNL Capuche eyes watching from the crowd / glowing padlock / floating crown / diamond).
    """
    kind = (icon_kind or "eyes").strip().lower()
    intro = ease_out_cubic(clamp01(p / 0.25))

    if kind == "eyes":
        spots = [(0.20, 0.22), (0.80, 0.22), (0.24, 0.46), (0.76, 0.44)]
        for i, (xf, yf) in enumerate(spots):
            u = ease_out_cubic(clamp01((p - i * 0.08) / 0.22))
            if u <= 0.02:
                continue
            ex = int(out_w * xf)
            ey = int(out_h * yf + math.sin(abs_t * 2.2 + i) * 7 * scale)
            ew = int(52 * scale * u)
            eh = int(28 * scale * u)
            draw.ellipse([ex - ew, ey - eh, ex + ew, ey + eh], fill=(248, 248, 252, 240), outline=(20, 24, 36, 220), width=max(2, int(3 * scale)))
            pr = int(17 * scale * u)
            look_x = int(math.sin(abs_t * 1.9 + i) * 7 * scale)
            draw.ellipse([ex - pr + look_x, ey - pr, ex + pr + look_x, ey + pr], fill=(*accent_rgb, 255))
            ir = int(8 * scale * u)
            draw.ellipse([ex - ir + look_x, ey - ir, ex + ir + look_x, ey + ir], fill=(12, 14, 20, 255))
    elif kind == "padlock":
        cx, cy = out_w // 2, int(out_h * 0.36 + math.sin(abs_t * 2.0) * 8 * scale)
        sc = intro
        bw, bh = int(130 * scale * sc), int(102 * scale * sc)
        draw.arc([cx - int(44 * scale * sc), cy - int(92 * scale * sc), cx + int(44 * scale * sc), cy - int(6 * scale * sc)], 180, 360, fill=(226, 232, 242, 245), width=max(8, int(14 * scale * sc)))
        draw.rounded_rectangle([cx - bw // 2, cy - int(40 * scale * sc), cx + bw // 2, cy - int(40 * scale * sc) + bh], radius=int(20 * scale * sc), fill=(*accent_rgb, 245))
        draw.ellipse([cx - int(11 * scale * sc), cy - int(2 * scale * sc), cx + int(11 * scale * sc), cy + int(20 * scale * sc)], fill=(20, 22, 32, 255))
        draw.rectangle([cx - int(5 * scale * sc), cy + int(12 * scale * sc), cx + int(5 * scale * sc), cy + int(38 * scale * sc)], fill=(20, 22, 32, 255))
    else:
        # Floating glowing diamond or crown centered above artist
        cx, cy = out_w // 2, int(out_h * 0.32 + math.sin(abs_t * 2.4) * 10 * scale)
        r = int(68 * scale * intro)
        if kind == "crown":
            pts = [
                (cx - r, cy + int(r * 0.5)),
                (cx - int(r * 1.1), cy - int(r * 0.45)),
                (cx - int(r * 0.42), cy + int(r * 0.05)),
                (cx, cy - int(r * 0.8)),
                (cx + int(r * 0.42), cy + int(r * 0.05)),
                (cx + int(r * 1.1), cy - int(r * 0.45)),
                (cx + r, cy + int(r * 0.5)),
            ]
            draw.polygon(pts, fill=(*accent_rgb, 242), outline=(255, 250, 230, 240))
        else:
            pts = [(cx, cy - r), (cx + int(r * 0.9), cy - int(r * 0.15)), (cx, cy + r), (cx - int(r * 0.9), cy - int(r * 0.15))]
            draw.polygon(pts, fill=(*accent_rgb, 238), outline=(255, 255, 255, 240))
