import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Easing & Color Utilities
# ---------------------------------------------------------------------------

def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp01(t)


def ease_out_cubic(t: float) -> float:
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp01(t)
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def ease_out_back(t: float) -> float:
    t = clamp01(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def lerp_rgb(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = clamp01(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


# ---------------------------------------------------------------------------
# Studio Backdrop Cache (Pre-baked Volumetric Spotlight + Depth Grid + Floor)
# ---------------------------------------------------------------------------

_BACKDROP_CACHE: Dict[Tuple[int, int, str, str], np.ndarray] = {}


def get_studio_backdrop(
    w: int, h: int, mood: str, visual_style: str = "morale_cachee"
) -> np.ndarray:
    """
    Generates a studio-grade backdrop (RGB uint8) tailored to the 3 Pack-06 viral universes:
    - morale_cachee (@moralecachee): warm tactile studio slate/tile surface + volumetric spotlight
    - paper_mono (@moneyinmono / @silencecapital): warm tactile cream paper (#F4F0E8) + subtle fiber grain + drafting lines
    - neon_grid (@jay.story15): deep obsidian void + true 3D perspective receding synthwave neon floor grid!
    """
    key = (w, h, mood, visual_style)
    if key in _BACKDROP_CACHE:
        return _BACKDROP_CACHE[key].copy()

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    if visual_style == "paper_mono":
        # Warm tactile cream/ivory editorial paper (@moneyinmono / @silencecapital)
        nx = (xx - w * 0.5) / (w * 0.65)
        ny = (yy - h * 0.45) / (h * 0.55)
        dist2 = nx * nx + ny * ny
        vign = np.clip(1.0 - dist2 * 0.085, 0.90, 1.0)
        base_rgb = (245.0, 241.0, 232.0)
        canvas = np.zeros((h, w, 3), dtype=np.float32)
        for ch in range(3):
            canvas[:, :, ch] = base_rgb[ch] * vign
        # Deterministic organic fine paper grain
        rng = np.random.default_rng(42)
        grain = rng.normal(0.0, 2.3, size=(h, w, 1)).astype(np.float32)
        canvas += grain
        # Ultra-delicate editorial drafting grid
        step = max(64, w // 10)
        grid_m = np.zeros((h, w), dtype=np.float32)
        grid_m[:, ::step] = 1.0
        grid_m[::step, :] = 1.0
        canvas = canvas * (1.0 - grid_m[:, :, None] * 0.045) + 185.0 * (grid_m[:, :, None] * 0.045)
        # Clean minimalist ink horizon line at floor_y (71.5%)
        floor_y = int(h * 0.715)
        margin_x = int(w * 0.12)
        canvas[floor_y : floor_y + 2, margin_x : w - margin_x, :] = 42.0
        out = np.clip(canvas, 0, 255).astype(np.uint8)
        _BACKDROP_CACHE[key] = out
        return out.copy()

    if visual_style == "neon_grid":
        # Obsidian void + true 3D perspective synthwave glowing neon floor grid (@jay.story15)
        canvas = np.zeros((h, w, 3), dtype=np.float32)
        horizon_y = int(h * 0.69)
        # Deep purple-black sky gradient with glowing horizon aura
        sky_g = np.exp(-((yy - horizon_y) / (h * 0.22)) ** 2) * np.exp(-((xx - w * 0.5) / (w * 0.62)) ** 2)
        canvas[:, :, 0] = 8.0 + sky_g * 78.0
        canvas[:, :, 1] = 4.0 + sky_g * 14.0
        canvas[:, :, 2] = 16.0 + sky_g * 98.0
        out = np.clip(canvas, 0, 255).astype(np.uint8)
        # True 3D perspective floor grid lines below horizon_y
        vp_x, vp_y = w // 2, horizon_y
        grid_layer = np.zeros_like(out)
        # Perspective radiating lines
        for i in range(-9, 10):
            bx = int(vp_x + i * (w * 0.24))
            cv2.line(grid_layer, (vp_x, vp_y), (bx, h), (195, 58, 225), max(1, w // 540), cv2.LINE_AA)
        # Exponentially spaced receding horizontal bars
        for k in range(1, 13):
            frac = (k / 12.0) ** 2.25
            gy = int(horizon_y + frac * (h - horizon_y))
            cv2.line(grid_layer, (0, gy), (w, gy), (168, 56, 240), max(1, w // 540), cv2.LINE_AA)
        # Luminous horizon bar
        cv2.line(grid_layer, (0, horizon_y), (w, horizon_y), (245, 110, 255), max(2, w // 360), cv2.LINE_AA)
        # Soft optical bloom on grid lines
        glow_grid = cv2.GaussianBlur(grid_layer, (0, 0), sigmaX=max(3.0, w * 0.008))
        out = np.clip(out.astype(np.float32) + grid_layer.astype(np.float32) * 0.65 + glow_grid.astype(np.float32) * 0.85, 0, 255).astype(np.uint8)
        _BACKDROP_CACHE[key] = out
        return out.copy()

    # Default: morale_cachee (@moralecachee tactile studio look with rich mood lighting!)
    palettes = {
        "cool": ((18, 22, 34), (38, 52, 76), (62, 168, 220), (28, 33, 48)),
        "warm": ((34, 24, 18), (74, 52, 34), (242, 162, 74), (48, 34, 24)),
        "danger": ((24, 12, 16), (68, 20, 24), (248, 72, 78), (38, 17, 20)),
        "gold": ((22, 19, 14), (62, 48, 26), (250, 204, 72), (36, 30, 20)),
    }
    base_c, spot_c, accent_c, floor_c = palettes.get(mood, palettes["cool"])

    nx = (xx - w * 0.5) / (w * 0.62)
    ny = (yy - h * 0.44) / (h * 0.42)
    dist2 = nx * nx + ny * ny

    # Radial studio spotlight + corner vignette
    spot = np.exp(-dist2 * 1.40)
    vign = np.clip(1.0 - dist2 * 0.24, 0.46, 1.0)

    canvas = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        val = (base_c[ch] * (1.0 - spot) + spot_c[ch] * spot) * vign
        val += accent_c[ch] * (np.exp(-dist2 * 3.6) * 0.14)
        canvas[:, :, ch] = val

    # Tactile studio architectural tiles (subtle @moralecachee feel)
    step = max(72, w // 9)
    grid_mask = np.zeros((h, w), dtype=np.float32)
    grid_mask[:, ::step] = 1.0
    grid_mask[::step, :] = 1.0
    grid_alpha = np.clip(spot * 0.90 + 0.16, 0.0, 1.0) * 0.11
    for ch in range(3):
        canvas[:, :, ch] = canvas[:, :, ch] * (1.0 - grid_mask * grid_alpha) + (
            min(255.0, accent_c[ch] * 0.50 + 140.0)
        ) * (grid_mask * grid_alpha)

    # Studio floor plane positioned cleanly above the bottom smoked-glass caption band
    floor_y = int(h * 0.715)
    fy_grad = np.clip((yy[floor_y:, :] - floor_y) / max(1.0, h - floor_y), 0.0, 1.0)
    for ch in range(3):
        canvas[floor_y:, :, ch] = (
            floor_c[ch] * (1.0 - fy_grad * 0.55)
            + accent_c[ch] * (np.exp(-((xx[floor_y:, :] - w * 0.5) / (w * 0.42)) ** 2) * 0.10 * (1.0 - fy_grad))
        )

    for dy, alpha in ((-1, 0.20), (0, 0.50), (1, 0.25)):
        ry = floor_y + dy
        if 0 <= ry < h:
            hl = np.exp(-((xx[ry, :] - w * 0.5) / (w * 0.48)) ** 2) * alpha
            for ch in range(3):
                canvas[ry, :, ch] = canvas[ry, :, ch] * (1.0 - hl) + min(255.0, accent_c[ch] * 0.65 + 115.0) * hl

    out = np.clip(canvas, 0, 255).astype(np.uint8)
    _BACKDROP_CACHE[key] = out
    return out.copy()


# ---------------------------------------------------------------------------
# Anti-Aliased Vector Drawing Primitives (OpenCV cv2.LINE_AA + Alpha Blending)
# ---------------------------------------------------------------------------

def _blend_circle(img: np.ndarray, cx: int, cy: int, r: int, color: Tuple[int, int, int], alpha: float) -> None:
    if r <= 0 or alpha <= 0.01:
        return
    h, w = img.shape[:2]
    x0 = max(0, cx - r - 2)
    y0 = max(0, cy - r - 2)
    x1 = min(w, cx + r + 3)
    y1 = min(h, cy + r + 3)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    overlay = roi.copy()
    cv2.circle(overlay, (cx - x0, cy - y0), r, color, -1, cv2.LINE_AA)
    cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0, roi)


def _blend_ellipse(
    img: np.ndarray,
    cx: int,
    cy: int,
    rx: int,
    ry: int,
    color: Tuple[int, int, int],
    alpha: float,
    angle: float = 0.0,
) -> None:
    if rx <= 0 or ry <= 0 or alpha <= 0.01:
        return
    h, w = img.shape[:2]
    m = max(rx, ry) + 4
    x0, y0 = max(0, cx - m), max(0, cy - m)
    x1, y1 = min(w, cx + m), min(h, cy + m)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    overlay = roi.copy()
    cv2.ellipse(overlay, (cx - x0, cy - y0), (rx, ry), angle, 0, 360, color, -1, cv2.LINE_AA)
    cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0, roi)


def _blend_poly(img: np.ndarray, pts: List[Tuple[int, int]], color: Tuple[int, int, int], alpha: float) -> None:
    if len(pts) < 3 or alpha <= 0.01:
        return
    arr = np.array(pts, dtype=np.int32)
    x, y, rw, rh = cv2.boundingRect(arr)
    h, w = img.shape[:2]
    x0, y0 = max(0, x - 2), max(0, y - 2)
    x1, y1 = min(w, x + rw + 3), min(h, y + rh + 3)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    overlay = roi.copy()
    cv2.fillPoly(overlay, [arr - np.array([x0, y0])], color, cv2.LINE_AA)
    cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0, roi)


def _draw_glow(img: np.ndarray, cx: int, cy: int, radius: int, color: Tuple[int, int, int], strength: float = 0.45) -> None:
    """True smooth Gaussian radial optical glow (After Effects look, zero concentric banding!)."""
    if radius <= 2 or strength <= 0.01:
        return
    h, w = img.shape[:2]
    x0 = max(0, cx - radius)
    y0 = max(0, cy - radius)
    x1 = min(w, cx + radius)
    y1 = min(h, cy + radius)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    sigma2 = float(radius * radius) * 0.19
    g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / max(1.0, sigma2)) * (strength * 0.72)
    g3 = g[:, :, None]
    col_arr = np.array(color, dtype=np.float32)[None, None, :]
    blended = roi.astype(np.float32) * (1.0 - g3) + np.minimum(255.0, roi.astype(np.float32) + col_arr) * g3
    roi[:] = np.clip(blended, 0, 255).astype(np.uint8)


def _draw_soft_shadow(img: np.ndarray, cx: int, cy: int, rx: int, ry: int, alpha: float = 0.42) -> None:
    _blend_ellipse(img, cx, cy, int(rx * 1.18), int(ry * 1.25), (6, 6, 10), alpha * 0.45)
    _blend_ellipse(img, cx, cy, rx, ry, (4, 4, 8), alpha)


def _draw_rounded_rect_aa(
    img: np.ndarray,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    radius: int,
    fill: Tuple[int, int, int],
    alpha: float = 1.0,
    border_col: Optional[Tuple[int, int, int]] = None,
    border_w: int = 2,
) -> None:
    if x1 <= x0 or y1 <= y0:
        return
    r = max(0, min(radius, (x1 - x0) // 2, (y1 - y0) // 2))
    h, w = img.shape[:2]
    bx0, by0 = max(0, x0 - 4), max(0, y0 - 4)
    bx1, by1 = min(w, x1 + 5), min(h, y1 + 5)
    if bx1 <= bx0 or by1 <= by0:
        return
    roi = img[by0:by1, bx0:bx1]
    overlay = roi.copy() if alpha < 0.999 else roi
    lx0, ly0, lx1, ly1 = x0 - bx0, y0 - by0, x1 - bx0, y1 - by0
    if r == 0:
        cv2.rectangle(overlay, (lx0, ly0), (lx1, ly1), fill, -1)
    else:
        cv2.rectangle(overlay, (lx0 + r, ly0), (lx1 - r, ly1), fill, -1)
        cv2.rectangle(overlay, (lx0, ly0 + r), (lx1, ly1 - r), fill, -1)
        for ccx, ccy in ((lx0 + r, ly0 + r), (lx1 - r, ly0 + r), (lx0 + r, ly1 - r), (lx1 - r, ly1 - r)):
            cv2.circle(overlay, (ccx, ccy), r, fill, -1, cv2.LINE_AA)
    if border_col is not None and border_w > 0:
        if r == 0:
            cv2.rectangle(overlay, (lx0, ly0), (lx1, ly1), border_col, border_w, cv2.LINE_AA)
        else:
            cv2.line(overlay, (lx0 + r, ly0), (lx1 - r, ly0), border_col, border_w, cv2.LINE_AA)
            cv2.line(overlay, (lx0 + r, ly1), (lx1 - r, ly1), border_col, border_w, cv2.LINE_AA)
            cv2.line(overlay, (lx0, ly0 + r), (lx0, ly1 - r), border_col, border_w, cv2.LINE_AA)
            cv2.line(overlay, (lx1, ly0 + r), (lx1, ly1 - r), border_col, border_w, cv2.LINE_AA)
            cv2.ellipse(overlay, (lx0 + r, ly0 + r), (r, r), 180, 0, 90, border_col, border_w, cv2.LINE_AA)
            cv2.ellipse(overlay, (lx1 - r, ly0 + r), (r, r), 270, 0, 90, border_col, border_w, cv2.LINE_AA)
            cv2.ellipse(overlay, (lx1 - r, ly1 - r), (r, r), 0, 0, 90, border_col, border_w, cv2.LINE_AA)
            cv2.ellipse(overlay, (lx0 + r, ly1 - r), (r, r), 90, 0, 90, border_col, border_w, cv2.LINE_AA)
    if alpha < 0.999:
        cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0, roi)


def _draw_ambient_particles(
    img: np.ndarray, w: int, h: int, t: float, mood: str, visual_style: str = "morale_cachee"
) -> None:
    if visual_style == "paper_mono":
        col = (190, 150, 72) if mood in ("warm", "gold") else (120, 118, 114)
        for i in range(10):
            seed = i * 2.13
            px = int(((math.sin(seed * 1.9 + t * 0.2) * 0.44 + 0.5) * w) % w)
            py = int((h * 0.70 - ((t * (12 + (i % 4) * 5) + i * 113) % (h * 0.56))))
            _blend_circle(img, px, py, 2 + (i % 2), col, 0.18)
        return
    if visual_style == "neon_grid":
        for i in range(20):
            seed = i * 1.731
            px = int(((math.sin(seed * 2.1 + t * 0.32) * 0.46 + 0.5) * w) % w)
            py = int((h * 0.74 - ((t * (24 + (i % 5) * 9) + i * 97) % (h * 0.62))))
            col = (244, 63, 158) if i % 2 == 0 else (168, 85, 247)
            _blend_circle(img, px, py, 2 + (i % 3), col, 0.34)
        return
    cols = {
        "cool": (120, 210, 255),
        "warm": (255, 195, 115),
        "danger": (255, 95, 85),
        "gold": (255, 224, 110),
    }
    col = cols.get(mood, (180, 215, 255))
    for i in range(18):
        seed = i * 1.731
        px = int(((math.sin(seed * 2.1 + t * 0.25) * 0.45 + 0.5) * w) % w)
        py = int((h * 0.72 - ((t * (18 + (i % 5) * 7) + i * 97) % (h * 0.58))))
        r = 2 + (i % 3)
        a = 0.14 + 0.16 * (0.5 + 0.5 * math.sin(t * 2.2 + i))
        _blend_circle(img, px, py, r, col, a)


# ---------------------------------------------------------------------------
# Expressive Kurzgesagt-Style Articulated Character & Shaded Actors
# ---------------------------------------------------------------------------

def draw_studio_character(
    img: np.ndarray,
    cx: int,
    foot_y: int,
    s: float,
    t: float,
    facing: int = 1,
    posture: str = "idle",  # idle | stressed | walk | victory | carrying
    tint: Tuple[int, int, int] = (244, 245, 250),
    accent: Tuple[int, int, int] = (56, 189, 248),
) -> None:
    """
    Studio-shaded articulated 2D character (Kurzgesagt x MoraleCachée Pro):
    - Ground contact shadow
    - Articulated animated legs & swinging arms
    - Smoothly shaded capsule torso with subtle collar/rim light
    - Expressive head with blinking glowing eye & posture tilt
    """
    bob = math.sin(t * (5.2 if posture == "walk" else 2.8)) * (6.0 if posture == "walk" else 3.5) * s
    lean = int((-10 if posture == "stressed" else (12 if posture == "carrying" else 0)) * s * facing)
    _draw_soft_shadow(img, cx, foot_y + int(4 * s), int(56 * s), int(14 * s), 0.45)

    # Legs (animated stride when walking)
    leg_h = int(116 * s)
    hip_y = foot_y - leg_h + int(bob * 0.3)
    stride = math.sin(t * 5.2) * 26 * s if posture in ("walk", "carrying") else 0.0
    l_foot = (int(cx - 16 * s - stride), foot_y)
    r_foot = (int(cx + 16 * s + stride), foot_y)
    cv2.line(img, (int(cx - 14 * s), hip_y), l_foot, (24, 28, 38), max(4, int(19 * s)), cv2.LINE_AA)
    cv2.line(img, (int(cx + 14 * s), hip_y), r_foot, (34, 40, 54), max(4, int(19 * s)), cv2.LINE_AA)
    # Shoes
    cv2.ellipse(img, (l_foot[0] + int(6 * s * facing), foot_y), (int(16 * s), int(8 * s)), 0, 0, 360, (16, 18, 24), -1, cv2.LINE_AA)
    cv2.ellipse(img, (r_foot[0] + int(6 * s * facing), foot_y), (int(16 * s), int(8 * s)), 0, 0, 360, (22, 24, 32), -1, cv2.LINE_AA)

    # Torso (rounded shaded coat/sweater)
    torso_w = int(46 * s)
    torso_h = int(146 * s)
    tx = cx + lean // 2
    ty1 = hip_y + int(16 * s)
    ty0 = ty1 - torso_h + int(bob)

    # Back arm
    sh_y = ty0 + int(34 * s)
    if posture == "victory":
        arm_ang = -1.15 + 0.14 * math.sin(t * 5.0)
    elif posture == "stressed":
        arm_ang = 0.45 + 0.08 * math.sin(t * 6.0)
    else:
        arm_ang = 0.85 + (math.sin(t * 5.2) * 0.35 if posture == "walk" else math.sin(t * 2.2) * 0.08)
    arm_len = int(84 * s)
    ax_b = int(tx - 24 * s * facing - math.cos(arm_ang) * arm_len * 0.65 * facing)
    ay_b = int(sh_y + math.sin(arm_ang) * arm_len)
    cv2.line(img, (int(tx - 20 * s * facing), sh_y), (ax_b, ay_b), (185, 190, 204), max(4, int(16 * s)), cv2.LINE_AA)

    # Shaded torso body
    _draw_rounded_rect_aa(img, tx - torso_w, ty0, tx + torso_w, ty1, int(34 * s), tint, 1.0, (24, 28, 38), max(2, int(3 * s)))
    # Side shading highlight strip
    _draw_rounded_rect_aa(
        img,
        tx - torso_w + int(8 * s),
        ty0 + int(10 * s),
        tx - int(6 * s),
        ty1 - int(14 * s),
        int(18 * s),
        (255, 255, 255),
        0.28,
    )
    # Collar accent ring
    cv2.ellipse(img, (tx, ty0 + int(6 * s)), (int(22 * s), int(8 * s)), 0, 0, 180, accent, max(2, int(5 * s)), cv2.LINE_AA)

    # Front arm
    if posture == "victory":
        ax_f = int(tx + 36 * s * facing + math.cos(0.95) * arm_len * 0.7 * facing)
        ay_f = int(sh_y - int(64 * s) + math.sin(t * 5.0) * 8 * s)
    elif posture == "stressed":
        ax_f = int(tx + 36 * s * facing)
        ay_f = int(ty0 - int(16 * s))
    else:
        f_ang = 0.92 - (math.sin(t * 5.2) * 0.35 if posture == "walk" else math.sin(t * 2.2) * 0.08)
        ax_f = int(tx + 24 * s * facing + math.cos(f_ang) * arm_len * 0.65 * facing)
        ay_f = int(sh_y + math.sin(f_ang) * arm_len)
    cv2.line(img, (int(tx + 20 * s * facing), sh_y), (ax_f, ay_f), (232, 235, 244), max(4, int(16 * s)), cv2.LINE_AA)
    cv2.circle(img, (ax_f, ay_f), max(4, int(10 * s)), (24, 28, 38), -1, cv2.LINE_AA)

    # Head with subtle rim light & expressive blinking eye
    head_r = int(42 * s)
    hx = tx + lean // 2
    hy = ty0 - head_r - int(8 * s) + (int(8 * s) if posture == "stressed" else 0)
    cv2.circle(img, (hx, hy), head_r, (18, 20, 28), -1, cv2.LINE_AA)
    # Soft rim light arc on head
    cv2.ellipse(img, (hx, hy), (head_r - int(4 * s), head_r - int(4 * s)), 0, 205, 325, accent, max(2, int(3 * s)), cv2.LINE_AA)

    # Blink every ~3.4 seconds
    blink = (t % 3.4) > 3.26
    ex = hx + int(17 * s * facing)
    ey = hy - int(4 * s)
    if blink:
        cv2.line(img, (ex - int(7 * s), ey), (ex + int(7 * s), ey), (255, 255, 255), max(2, int(3 * s)), cv2.LINE_AA)
    else:
        cv2.circle(img, (ex, ey), max(3, int(7 * s)), (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(img, (ex + int(2 * s * facing), ey - int(1 * s)), max(2, int(2.5 * s)), accent, -1, cv2.LINE_AA)


def draw_detailed_crab(
    img: np.ndarray,
    cx: int,
    cy: int,
    s: float,
    t: float,
    shell_main: Tuple[int, int, int] = (232, 74, 54),
    shell_dark: Tuple[int, int, int] = (165, 38, 28),
    highlight_glow: bool = False,
    pinch_angle: float = 0.0,
    phase_off: float = 0.0,
) -> None:
    """
    Richly shaded articulated animated crab (Kurzgesagt quality!):
    - 6 scurrying articulated legs with joints
    - Twin raised snapping pincer claws
    - Shaded carapace shell with glossy specular highlight
    - Stalk eyes with glossy pupils
    """
    if highlight_glow:
        _draw_glow(img, cx, cy, int(86 * s), (255, 205, 85), 0.55)

    # 6 articulated legs (3 left, 3 right)
    for side in (-1, 1):
        for li in range(3):
            wig = math.sin(t * 9.5 + phase_off + li * 1.4 + side) * 9.0 * s
            sx = cx + int(side * (34 + li * 4) * s)
            sy = cy + int((li * 10 - 4) * s)
            kx = cx + int(side * (64 + li * 7) * s)
            ky = cy + int((li * 14 - 12) * s + wig * 0.5)
            fx = cx + int(side * (78 + li * 5) * s)
            fy = cy + int((li * 16 + 14) * s + wig)
            cv2.line(img, (sx, sy), (kx, ky), shell_dark, max(3, int(7 * s)), cv2.LINE_AA)
            cv2.line(img, (kx, ky), (fx, fy), shell_main, max(2, int(5.5 * s)), cv2.LINE_AA)

    # Twin snapping claws reaching upward!
    snap = abs(math.sin(t * 7.2 + phase_off)) * 0.35 + pinch_angle
    for side in (-1, 1):
        arm_x = cx + int(side * 34 * s)
        arm_y = cy - int(14 * s)
        el_x = cx + int(side * 58 * s)
        el_y = cy - int(36 * s)
        cl_x = cx + int(side * 48 * s)
        cl_y = cy - int(66 * s + math.sin(t * 5.0 + phase_off + side) * 6 * s)
        cv2.line(img, (arm_x, arm_y), (el_x, el_y), shell_dark, max(4, int(9 * s)), cv2.LINE_AA)
        cv2.line(img, (el_x, el_y), (cl_x, cl_y), shell_main, max(4, int(9 * s)), cv2.LINE_AA)
        # Pincer halves (open/close snapping!)
        cr = int(20 * s)
        cv2.ellipse(img, (cl_x, cl_y), (cr, int(cr * 1.15)), side * (18 + snap * 24), 40, 310, shell_main, -1, cv2.LINE_AA)
        cv2.ellipse(img, (cl_x, cl_y), (cr, int(cr * 1.15)), side * (18 + snap * 24), 40, 310, (255, 195, 165), max(1, int(2.5 * s)), cv2.LINE_AA)

    # Carapace body (shadow bottom + bright top + glossy specular spot)
    bw, bh = int(48 * s), int(34 * s)
    cv2.ellipse(img, (cx, cy + int(5 * s)), (bw, bh), 0, 0, 360, shell_dark, -1, cv2.LINE_AA)
    cv2.ellipse(img, (cx, cy), (bw, int(bh * 0.92)), 0, 0, 360, shell_main, -1, cv2.LINE_AA)
    # Glossy shell highlight
    _blend_ellipse(img, cx - int(12 * s), cy - int(10 * s), int(22 * s), int(10 * s), (255, 225, 200), 0.42, -12)
    # Shell contour outline
    cv2.ellipse(img, (cx, cy), (bw, int(bh * 0.92)), 0, 0, 360, (110, 22, 18), max(2, int(3 * s)), cv2.LINE_AA)

    # Expressive stalk eyes
    for side in (-1, 1):
        ex = cx + int(side * 16 * s)
        ey = cy - int(36 * s)
        cv2.line(img, (cx + int(side * 12 * s), cy - int(22 * s)), (ex, ey), shell_dark, max(2, int(4 * s)), cv2.LINE_AA)
        er = max(4, int(9 * s))
        cv2.circle(img, (ex, ey), er, (250, 252, 255), -1, cv2.LINE_AA)
        cv2.circle(img, (ex, ey), er, (30, 20, 20), max(1, int(2 * s)), cv2.LINE_AA)
        cv2.circle(img, (ex + int(side * 1.5 * s), ey - int(1.5 * s)), max(2, int(4 * s)), (18, 18, 26), -1, cv2.LINE_AA)
        cv2.circle(img, (ex - int(2 * s), ey - int(3 * s)), max(1, int(2 * s)), (255, 255, 255), -1, cv2.LINE_AA)


def draw_detailed_frog(
    img: np.ndarray,
    cx: int,
    cy: int,
    s: float,
    t: float,
    heat_pct: float = 0.2,
) -> None:
    """Expressive shaded Kurzgesagt frog with thighs, bright belly, blinking eyes & sweat drops!"""
    body_col = lerp_rgb((76, 198, 108), (195, 130, 82), heat_pct * 0.55)
    dark_col = lerp_rgb((44, 135, 72), (138, 72, 48), heat_pct * 0.55)
    belly_col = (196, 240, 178)

    # Folded back legs
    for side in (-1, 1):
        cv2.ellipse(img, (cx + int(side * 44 * s), cy + int(16 * s)), (int(26 * s), int(18 * s)), side * 25, 0, 360, dark_col, -1, cv2.LINE_AA)
        cv2.ellipse(img, (cx + int(side * 42 * s), cy + int(12 * s)), (int(22 * s), int(15 * s)), side * 20, 0, 360, body_col, -1, cv2.LINE_AA)

    # Main shaded rounded frog body
    cv2.ellipse(img, (cx, cy + int(4 * s)), (int(50 * s), int(34 * s)), 0, 0, 360, dark_col, -1, cv2.LINE_AA)
    cv2.ellipse(img, (cx, cy), (int(48 * s), int(32 * s)), 0, 0, 360, body_col, -1, cv2.LINE_AA)
    cv2.ellipse(img, (cx, cy + int(10 * s)), (int(34 * s), int(18 * s)), 0, 0, 360, belly_col, -1, cv2.LINE_AA)
    _blend_ellipse(img, cx - int(10 * s), cy - int(12 * s), int(22 * s), int(9 * s), (225, 255, 220), 0.35, -10)

    # Big cute glossy popping eyes
    blink = (t % 3.1) > 2.98
    for side in (-1, 1):
        ex = cx + int(side * 22 * s)
        ey = cy - int(26 * s)
        cv2.circle(img, (ex, ey), int(16 * s), dark_col, -1, cv2.LINE_AA)
        cv2.circle(img, (ex, ey), int(13 * s), (248, 252, 255), -1, cv2.LINE_AA)
        if blink:
            cv2.line(img, (ex - int(8 * s), ey), (ex + int(8 * s), ey), (30, 45, 35), max(2, int(3 * s)), cv2.LINE_AA)
        else:
            cv2.circle(img, (ex, ey), int(6 * s), (18, 24, 22), -1, cv2.LINE_AA)
            cv2.circle(img, (ex - int(3 * s), ey - int(3 * s)), max(2, int(2.5 * s)), (255, 255, 255), -1, cv2.LINE_AA)

    # Expressive mouth (calm smile when cool -> worried wavy mouth when hot!)
    if heat_pct < 0.55:
        cv2.ellipse(img, (cx, cy - int(2 * s)), (int(18 * s), int(9 * s)), 0, 15, 165, dark_col, max(2, int(3 * s)), cv2.LINE_AA)
    else:
        cv2.ellipse(img, (cx, cy + int(8 * s)), (int(16 * s), int(8 * s)), 0, 195, 345, (90, 28, 28), max(2, int(3.5 * s)), cv2.LINE_AA)
        # Sweat droplet sliding down cheek when hot!
        sw_y = int(cy - 14 * s + ((t * 48) % 32) * s)
        cv2.circle(img, (cx + int(36 * s), sw_y), max(3, int(6 * s)), (120, 220, 255), -1, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Glassmorphism HUD Widgets (Gauge + Thermometer + Pills)
# ---------------------------------------------------------------------------

def draw_glass_hud_gauge(
    img: np.ndarray,
    draw_pil: ImageDraw.ImageDraw,
    x: int,
    y: int,
    bar_w: int,
    label: str,
    val_pct: float,
    font_sm,
    s: float,
    accent_override: Optional[Tuple[int, int, int]] = None,
) -> None:
    pct = clamp01(val_pct / 100.0)
    bar_h = int(28 * s)
    # Frosted dark glass card container
    _draw_rounded_rect_aa(
        img,
        x - int(18 * s),
        y - int(44 * s),
        x + bar_w + int(18 * s),
        y + bar_h + int(16 * s),
        int(18 * s),
        (16, 20, 30),
        0.78,
        (255, 255, 255),
        1,
    )
    # Bar track
    _draw_rounded_rect_aa(img, x, y, x + bar_w, y + bar_h, bar_h // 2, (34, 38, 52), 1.0)
    if accent_override:
        fill_col = accent_override
    elif pct > 0.55:
        fill_col = lerp_rgb((245, 185, 66), (52, 211, 153), (pct - 0.55) / 0.45)
    elif pct > 0.28:
        fill_col = lerp_rgb((239, 68, 68), (245, 185, 66), (pct - 0.28) / 0.27)
    else:
        fill_col = (239, 68, 68)

    fw = max(bar_h, int(bar_w * pct))
    _draw_glow(img, x + fw, y + bar_h // 2, int(26 * s), fill_col, 0.45)
    _draw_rounded_rect_aa(img, x, y, x + fw, y + bar_h, bar_h // 2, fill_col, 1.0)
    # Specular glossy bar strip
    _draw_rounded_rect_aa(img, x + int(6 * s), y + int(4 * s), x + fw - int(6 * s), y + int(11 * s), int(4 * s), (255, 255, 255), 0.35)


def draw_studio_thermometer(
    img: np.ndarray,
    x: int,
    y_top: int,
    height: int,
    temp_val: float,
    s: float,
) -> Tuple[int, int, str]:
    tube_w = int(38 * s)
    bulb_r = int(40 * s)
    y_bot = y_top + height
    pct = clamp01(max(0.06, temp_val / 100.0))

    if pct < 0.5:
        liq = lerp_rgb((72, 165, 235), (245, 158, 66), pct * 2.0)
    else:
        liq = lerp_rgb((245, 158, 66), (239, 52, 58), (pct - 0.5) * 2.0)

    _draw_glow(img, x, y_bot, int(74 * s), liq, 0.48)
    # Frosted glass casing
    _draw_rounded_rect_aa(img, x - tube_w // 2, y_top, x + tube_w // 2, y_bot, tube_w // 2, (230, 236, 245), 0.92, (140, 155, 175), max(2, int(3 * s)))
    cv2.circle(img, (x, y_bot), bulb_r, (230, 236, 245), -1, cv2.LINE_AA)
    cv2.circle(img, (x, y_bot), bulb_r, (140, 155, 175), max(2, int(3 * s)), cv2.LINE_AA)

    # Glowing mercury column
    fill_h = int((height - int(24 * s)) * pct)
    in_w = max(10, tube_w - int(14 * s))
    _draw_rounded_rect_aa(img, x - in_w // 2, y_bot - fill_h, x + in_w // 2, y_bot, in_w // 2, liq, 1.0)
    cv2.circle(img, (x, y_bot), bulb_r - int(9 * s), liq, -1, cv2.LINE_AA)
    # Glass specular reflection
    _draw_rounded_rect_aa(img, x - tube_w // 2 + int(6 * s), y_top + int(18 * s), x - tube_w // 2 + int(11 * s), y_bot - int(36 * s), 3, (255, 255, 255), 0.55)
    _blend_circle(img, x - int(12 * s), y_bot - int(12 * s), int(10 * s), (255, 255, 255), 0.48)
    # Degree ticks
    for tk in range(5):
        ty = y_top + int(24 * s + tk * (height - 48 * s) / 4.0)
        cv2.line(img, (x + tube_w // 2 + int(5 * s), ty), (x + tube_w // 2 + int(16 * s), ty), (185, 195, 215), max(2, int(2.5 * s)), cv2.LINE_AA)

    return x, y_top - int(54 * s), f"{int(round(temp_val))}°"


def _composite_rgba_layer(
    dst_rgb: np.ndarray,
    rgba: np.ndarray,
    center_x: float,
    center_y: float,
    target_size: float,
    dx: float = 0.0,
    dy: float = 0.0,
    alpha_mult: float = 1.0,
    angle_deg: float = 0.0,
) -> None:
    """
    Subpixel-accurate, alpha-premultiplied compositing of a transparent RGBA vector layer
    directly onto our 3D studio stage at 30fps (supports scale, drift, rotation & shimmer).
    """
    h_dst, w_dst = dst_rgb.shape[:2]
    sh, sw = rgba.shape[:2]
    if sw < 2 or sh < 2 or target_size < 4 or alpha_mult <= 0.01:
        return

    sc = target_size / float(max(sw, sh))
    if abs(angle_deg) > 0.01:
        M = cv2.getRotationMatrix2D((sw * 0.5, sh * 0.5), angle_deg, sc)
        M[0, 2] += (center_x + dx) - sw * 0.5
        M[1, 2] += (center_y + dy) - sh * 0.5
    else:
        M = np.array(
            [
                [sc, 0.0, (center_x + dx) - sw * 0.5 * sc],
                [0.0, sc, (center_y + dy) - sh * 0.5 * sc],
            ],
            dtype=np.float32,
        )

    # Compute tight destination ROI to keep 30fps rendering blazing fast!
    pad = int(target_size * 0.62) + 8
    x0 = max(0, int(center_x + dx) - pad)
    y0 = max(0, int(center_y + dy) - pad)
    x1 = min(w_dst, int(center_x + dx) + pad)
    y1 = min(h_dst, int(center_y + dy) + pad)
    rw, rh = x1 - x0, y1 - y0
    if rw < 4 or rh < 4:
        return

    M_roi = M.copy()
    M_roi[0, 2] -= x0
    M_roi[1, 2] -= y0

    warped = cv2.warpAffine(
        rgba,
        M_roi,
        (rw, rh),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )
    a = (warped[:, :, 3].astype(np.float32) * (alpha_mult / 255.0))[:, :, None]
    roi = dst_rgb[y0:y1, x0:x1]
    blended = warped[:, :, :3].astype(np.float32) * a + roi.astype(np.float32) * (1.0 - a)
    roi[:] = np.clip(blended, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# 22+ Story-Adapted Masterpiece Scenes (Each Returns Overlay Text Requests!)
# ---------------------------------------------------------------------------

def render_morale_scene_frame(
    w: int,
    h: int,
    scene: Dict[str, Any],
    p: float,
    abs_t: float,
    fonts: Dict[str, Any],
    scale: float,
    active_caption: str,
    watermark: str,
    art_cache: Optional[Dict[str, Any]] = None,
    visual_style: str = "morale_cachee",
) -> np.ndarray:
    """
    Renders a single 1080x1920 studio-grade 2D motion-graphics frame (RGB uint8)
    supporting all 3 Pack-06 viral universes (morale_cachee, paper_mono, neon_grid)!
    """
    s = scale
    vtype = str(scene.get("visual_type") or "energy_gauge")
    mood = str(scene.get("mood") or "cool")
    phase = str(scene.get("phase") or "").lower()
    g_label = str(scene.get("gauge_label") or "PROGRÈS").upper()[:16]
    g_from = float(scene.get("gauge_from", 80))
    g_to = float(scene.get("gauge_to", 30))
    g_val = lerp(g_from, g_to, ease_in_out_cubic(p))
    t_from = float(scene.get("temp_from", 28))
    t_to = float(scene.get("temp_to", 86))
    t_val = lerp(t_from, t_to, ease_in_out_cubic(p))
    pills = [str(x).upper()[:24] for x in (scene.get("pills") or []) if str(x).strip()]
    hi_words = list(scene.get("highlight_words") or [])

    img = get_studio_backdrop(w, h, mood, visual_style=visual_style)
    _draw_ambient_particles(img, w, h, abs_t, mood, visual_style=visual_style)

    # Clear unobstructed hero stage: floor_y sits cleanly above bottom captions in morale_cachee / paper_mono!
    floor_y = int(h * (0.755 if visual_style == "neon_grid" else 0.715))
    cx = w // 2
    ep = ease_out_cubic(p)

    # Deferred crisp Pillow typography calls: list of (x, y, text, font_key, fill, align, stroke)
    text_ops: List[Tuple[int, int, str, str, Tuple[int, int, int], str, int]] = []

    # =========================================================================
    # 1. CRAB BUCKET ("La mentalité du crabe") — 3D Shaded Bucket + 4 Articulated Crabs!
    # =========================================================================
    if vtype == "crab_bucket":
        bw_top = int(255 * s)
        bw_bot = int(195 * s)
        bh = int(430 * s)
        by_bot = floor_y - int(10 * s)
        by_top = by_bot - bh
        _draw_soft_shadow(img, cx, by_bot + int(10 * s), int(235 * s), int(26 * s), 0.55)

        # Glowing freedom beacon above the bucket!
        beacon_col = (255, 215, 95) if phase == "escape" else (90, 215, 255)
        _draw_glow(img, cx, by_top - int(110 * s), int(185 * s), beacon_col, 0.50)

        # Back rim & dark interior wall of metallic bucket
        cv2.ellipse(img, (cx, by_top), (bw_top, int(44 * s)), 0, 0, 360, (44, 52, 66), -1, cv2.LINE_AA)
        back_pts = [(cx - bw_top, by_top), (cx + bw_top, by_top), (cx + bw_bot, by_bot), (cx - bw_bot, by_bot)]
        cv2.fillPoly(img, [np.array(back_pts, dtype=np.int32)], (52, 60, 74), cv2.LINE_AA)

        # Determine Hero Crab trajectory according to story phase!
        if phase == "escape" or mood == "gold":
            hero_y = int(lerp(by_top + 40 * s, by_top - 155 * s, ease_out_back(min(1.0, p * 1.15))))
            hero_x = int(cx + math.sin(abs_t * 3.0) * 14 * s)
            pullers_reach = 0.25
        elif phase == "pull_down" or mood == "danger":
            # Climbs near top rim (0..0.42), then gets grabbed & yanked DOWN with red shockwave!
            if p < 0.42:
                u = ease_out_cubic(p / 0.42)
                hero_y = int(lerp(by_top + 115 * s, by_top - 18 * s, u))
                pullers_reach = u
            else:
                u = ease_in_out_cubic((p - 0.42) / 0.58)
                hero_y = int(lerp(by_top - 18 * s, by_top + 165 * s, u))
                pullers_reach = 1.0
                # Red shockwave impact ring when pulled down!
                if p < 0.72:
                    rw = int(lerp(24 * s, 210 * s, (p - 0.42) / 0.30))
                    cv2.circle(img, (cx, hero_y), rw, (239, 68, 68), max(2, int(6 * s)), cv2.LINE_AA)
            hero_x = int(cx + math.sin(abs_t * 14.0) * (10 * s if p >= 0.42 else 3 * s))
        else:
            # Default: climbs boldly up, starts getting tugged at the rim
            climb_u = ease_in_out_cubic(p)
            hero_y = int(lerp(by_top + 150 * s, by_top - 32 * s, climb_u))
            hero_x = int(cx + math.sin(abs_t * 5.0) * 8 * s)
            pullers_reach = clamp01((p - 0.35) * 1.5)

        # Draw Hero Crab (golden-coral rim glow!)
        draw_detailed_crab(
            img,
            hero_x,
            hero_y,
            s * 1.12,
            abs_t,
            shell_main=(255, 118, 64),
            shell_dark=(195, 58, 32),
            highlight_glow=True,
            pinch_angle=0.25,
            phase_off=0.0,
        )

        # Draw 3 jealous crabs inside the bucket reaching UP & clamping onto hero crab!
        crab_positions = [
            (cx - int(110 * s), int(lerp(by_top + 180 * s, hero_y + 72 * s, pullers_reach)), 0.92, 1.2),
            (cx + int(112 * s), int(lerp(by_top + 195 * s, hero_y + 78 * s, pullers_reach)), 0.90, 2.7),
            (cx - int(8 * s), int(by_top + 235 * s + math.sin(abs_t * 3.0) * 8 * s), 0.86, 4.1),
        ]
        for crx, cry, crs, ph_off in crab_positions:
            draw_detailed_crab(
                img,
                crx,
                cry,
                s * crs,
                abs_t,
                shell_main=(188, 42, 42),
                shell_dark=(118, 22, 26),
                highlight_glow=False,
                pinch_angle=0.45 * pullers_reach,
                phase_off=ph_off,
            )

        # Front 3D-shaded translucent-cutaway metallic bucket wall (shows crabs inside + metallic 3D shine!)
        front_y_top = by_top + int(34 * s)
        front_pts = [
            (cx - bw_top + int(4 * s), front_y_top),
            (cx + bw_top - int(4 * s), front_y_top),
            (cx + bw_bot, by_bot),
            (cx - bw_bot, by_bot),
        ]
        _blend_poly(img, front_pts, (125, 142, 166), 0.56)
        # Metallic vertical specular highlight streak on left side of bucket
        shine_pts = [
            (cx - bw_top + int(42 * s), front_y_top + int(8 * s)),
            (cx - bw_top + int(92 * s), front_y_top + int(8 * s)),
            (cx - bw_bot + int(68 * s), by_bot - int(12 * s)),
            (cx - bw_bot + int(28 * s), by_bot - int(12 * s)),
        ]
        _blend_poly(img, shine_pts, (235, 245, 255), 0.22)
        # Steel ribs & rim rings
        for frac in (0.32, 0.68):
            ry = int(lerp(front_y_top, by_bot, frac))
            rw_f = int(lerp(bw_top, bw_bot, frac))
            cv2.ellipse(img, (cx, ry), (rw_f, int(20 * s)), 0, 0, 180, (185, 200, 220), max(2, int(4 * s)), cv2.LINE_AA)
        cv2.ellipse(img, (cx, by_top), (bw_top, int(44 * s)), 0, 0, 360, (215, 225, 240), max(3, int(6 * s)), cv2.LINE_AA)
        cv2.ellipse(img, (cx, by_bot), (bw_bot, int(28 * s)), 0, 0, 180, (165, 180, 200), max(3, int(5 * s)), cv2.LINE_AA)
        # Side contours
        cv2.line(img, (cx - bw_top, by_top), (cx - bw_bot, by_bot), (200, 212, 230), max(3, int(5 * s)), cv2.LINE_AA)
        cv2.line(img, (cx + bw_top, by_top), (cx + bw_bot, by_bot), (160, 174, 195), max(3, int(5 * s)), cv2.LINE_AA)

        # Escape burst sparkles in gold finale!
        if phase == "escape" or mood == "gold":
            for si in range(12):
                ang = si * math.pi / 6.0 + abs_t * 1.4
                dist = lerp(45 * s, 175 * s, p)
                sx = int(hero_x + math.cos(ang) * dist)
                sy = int(hero_y + math.sin(ang) * dist)
                _blend_circle(img, sx, sy, int(6 * s), (255, 228, 110), 0.85)
            text_ops.append((cx, hero_y - int(148 * s), "LIBERTÉ", "badge", (253, 224, 71), "center", 3))
        elif phase == "pull_down" or mood == "danger":
            text_ops.append((cx, by_top - int(152 * s), "JALOUSIE • SABOTAGE", "badge", (255, 115, 115), "center", 3))

        # Glass HUD gauge top-left
        gx, gy, gw = int(w * 0.11), int(h * 0.34), int(w * 0.42)
        draw_glass_hud_gauge(img, ImageDraw.Draw(Image.new("RGB", (1, 1))), gx, gy, gw, g_label, g_val, fonts["sm"], s)
        text_ops.append((gx, gy - int(34 * s), f"{g_label}  {int(round(g_val))}%", "sm", (235, 240, 250), "left", 0))

    # =========================================================================
    # 2. ELEPHANT & TINY ROPE ("L'éléphant de 5 tonnes bloqué par une corde")
    # =========================================================================
    elif vtype == "elephant_rope":
        break_free = phase == "break_free" or mood == "gold"
        el_x = int(cx - 50 * s + (lerp(0, 110 * s, ease_out_cubic(max(0.0, (p - 0.35) / 0.65))) if break_free else math.sin(abs_t * 1.8) * 6 * s))
        el_y = floor_y - int(155 * s)
        _draw_soft_shadow(img, el_x, floor_y + int(8 * s), int(210 * s), int(26 * s), 0.52)

        # Massive majestic shaded elephant (legs, body, ear, head, tusks, swaying trunk)
        el_dark = (88, 98, 118)
        el_main = (122, 134, 158)
        el_hi = (165, 178, 202)
        # 4 thick pillar legs
        for lx_off, col in ((-115, el_dark), (-45, el_main), (45, el_dark), (105, el_main)):
            lx = el_x + int(lx_off * s)
            _draw_rounded_rect_aa(img, lx - int(28 * s), el_y + int(45 * s), lx + int(28 * s), floor_y, int(18 * s), col, 1.0)
            # Toenails
            for tn in (-14, 0, 14):
                cv2.ellipse(img, (lx + int(tn * s), floor_y - int(4 * s)), (int(7 * s), int(5 * s)), 0, 0, 360, (215, 220, 232), -1, cv2.LINE_AA)
        # Huge body dome
        cv2.ellipse(img, (el_x - int(10 * s), el_y + int(10 * s)), (int(168 * s), int(122 * s)), 0, 0, 360, el_dark, -1, cv2.LINE_AA)
        cv2.ellipse(img, (el_x - int(12 * s), el_y), (int(164 * s), int(116 * s)), 0, 0, 360, el_main, -1, cv2.LINE_AA)
        _blend_ellipse(img, el_x - int(35 * s), el_y - int(55 * s), int(95 * s), int(40 * s), el_hi, 0.35, -8)

        # Head + big flapping ear + white curved tusk + swaying trunk
        hx, hy = el_x + int(142 * s), el_y - int(32 * s)
        ear_flap = math.sin(abs_t * 2.5) * 10 * s
        cv2.ellipse(img, (hx - int(52 * s), hy + int(8 * s + ear_flap * 0.4)), (int(66 * s), int(84 * s)), -12, 0, 360, el_dark, -1, cv2.LINE_AA)
        cv2.ellipse(img, (hx - int(48 * s), hy + int(4 * s + ear_flap * 0.4)), (int(56 * s), int(72 * s)), -12, 0, 360, (142, 154, 178), -1, cv2.LINE_AA)
        cv2.circle(img, (hx, hy), int(78 * s), el_main, -1, cv2.LINE_AA)
        # Trunk curve
        tw = math.sin(abs_t * 2.4) * 18 * s
        trunk_pts = [
            (hx + int(56 * s), hy + int(10 * s)),
            (hx + int(92 * s), hy + int(68 * s)),
            (hx + int(86 * s + tw), hy + int(134 * s)),
            (hx + int(58 * s + tw * 1.2), hy + int(152 * s)),
        ]
        for ti in range(len(trunk_pts) - 1):
            thick = max(6, int((34 - ti * 7) * s))
            cv2.line(img, trunk_pts[ti], trunk_pts[ti + 1], el_main, thick, cv2.LINE_AA)
        # Ivory tusk
        tusk = np.array([(hx + int(36 * s), hy + int(36 * s)), (hx + int(102 * s), hy + int(52 * s)), (hx + int(82 * s), hy + int(68 * s)), (hx + int(32 * s), hy + int(52 * s))], dtype=np.int32)
        cv2.fillPoly(img, [tusk], (250, 245, 228), cv2.LINE_AA)
        # Expressive eye
        cv2.circle(img, (hx + int(22 * s), hy - int(16 * s)), max(4, int(10 * s)), (248, 250, 255), -1, cv2.LINE_AA)
        cv2.circle(img, (hx + int(25 * s), hy - int(16 * s)), max(3, int(5 * s)), (18, 22, 30), -1, cv2.LINE_AA)

        # Tiny wooden peg in ground + thin rope tied to back ankle!
        peg_x = int(w * 0.14)
        peg_y = floor_y
        _draw_rounded_rect_aa(img, peg_x - int(10 * s), peg_y - int(58 * s), peg_x + int(10 * s), peg_y + int(6 * s), 4, (158, 102, 58), 1.0, (92, 54, 28), 2)
        ankle_x = el_x - int(115 * s)
        ankle_y = floor_y - int(24 * s)

        if break_free and p > 0.35:
            # ROPE SNAPPED in golden sparks!
            snap_u = clamp01((p - 0.35) / 0.45)
            mid_x = (peg_x + ankle_x) // 2
            cv2.line(img, (peg_x, peg_y - int(32 * s)), (int(lerp(mid_x, peg_x + 40 * s, snap_u)), floor_y - int(8 * s)), (225, 178, 108), max(3, int(5 * s)), cv2.LINE_AA)
            _draw_glow(img, mid_x, ankle_y - int(14 * s), int(95 * s), (253, 224, 71), 0.7 * (1.0 - snap_u * 0.5))
            for si in range(12):
                ang = si * math.pi / 6.0
                d = lerp(10 * s, 140 * s, snap_u)
                cv2.circle(img, (int(mid_x + math.cos(ang) * d), int(ankle_y + math.sin(ang) * d)), max(3, int(6 * s)), (253, 224, 71), -1, cv2.LINE_AA)
            text_ops.append((cx, el_y - int(185 * s), "LIBÉRÉ DU PASSÉ", "badge", (253, 224, 71), "center", 3))
        else:
            # Thin taut rope contrasting with 5-TONNE giant!
            sag = int(14 * s * (1.0 - 0.5 * abs(math.sin(abs_t * 2.5))))
            rpts = [(peg_x, peg_y - int(32 * s)), ((peg_x + ankle_x) // 2, ankle_y + sag), (ankle_x, ankle_y)]
            for ri in range(len(rpts) - 1):
                cv2.line(img, rpts[ri], rpts[ri + 1], (228, 182, 114), max(3, int(6 * s)), cv2.LINE_AA)
            # Visual contrast badges: "5 000 KG" vs "CORDE 5 KG"
            _draw_rounded_rect_aa(img, el_x - int(120 * s), el_y - int(190 * s), el_x + int(110 * s), el_y - int(128 * s), int(18 * s), (22, 28, 42), 0.86, (96, 165, 250), 2)
            text_ops.append((el_x - int(5 * s), el_y - int(172 * s), "FORCE : 5 000 KG", "sm", (147, 197, 253), "center", 0))
            _draw_rounded_rect_aa(img, peg_x - int(25 * s), peg_y - int(138 * s), peg_x + int(205 * s), peg_y - int(84 * s), int(14 * s), (54, 22, 26), 0.88, (248, 113, 113), 2)
            text_ops.append((peg_x + int(90 * s), peg_y - int(122 * s), "CORDE : 5 KG", "sm", (252, 165, 165), "center", 0))

    # =========================================================================
    # 3. OVERFLOWING GLASS ("La goutte qui fait déborder le vase / Trop gentil")
    # =========================================================================
    elif vtype == "overflowing_glass":
        gw_top = int(205 * s)
        gw_bot = int(155 * s)
        gh = int(430 * s)
        gy_bot = floor_y - int(10 * s)
        gy_top = gy_bot - gh
        _draw_soft_shadow(img, cx, gy_bot + int(10 * s), int(185 * s), int(22 * s), 0.48)

        fill_pct = clamp01(lerp(g_from / 100.0, g_to / 100.0, ease_in_out_cubic(p)))
        overflowing = fill_pct >= 0.94 or phase == "overflow" or mood == "danger"
        water_col = lerp_rgb((56, 189, 248), (239, 68, 68), clamp01((fill_pct - 0.55) * 2.2))
        _draw_glow(img, cx, gy_top + gh // 2, int(210 * s), water_col, 0.40)

        # Falling water droplets from above!
        drop_cycle = (abs_t * 2.1) % 1.0
        wy = int(lerp(gy_bot - 30 * s, gy_top + 12 * s, min(1.0, fill_pct)))
        drop_y = int(lerp(gy_top - 220 * s, wy, drop_cycle * drop_cycle))
        cv2.circle(img, (cx, drop_y), int(13 * s), water_col, -1, cv2.LINE_AA)
        cv2.fillPoly(img, [np.array([(cx - int(12 * s), drop_y - int(4 * s)), (cx, drop_y - int(32 * s)), (cx + int(12 * s), drop_y - int(4 * s))], dtype=np.int32)], water_col, cv2.LINE_AA)
        _blend_circle(img, cx - int(4 * s), drop_y - int(3 * s), int(4 * s), (255, 255, 255), 0.7)

        # Liquid inside glass with live sine waves!
        w_ratio = (wy - gy_top) / max(1.0, float(gh))
        cur_w = int(lerp(gw_top, gw_bot, clamp01(w_ratio)))
        wave_pts: List[Tuple[int, int]] = []
        for k in range(25):
            u = k / 24.0
            wx = int(lerp(cx - cur_w + 8 * s, cx + cur_w - 8 * s, u))
            amp = (12.0 if overflowing else 6.0) * s
            wy_k = int(wy + math.sin(u * 8.0 + abs_t * 6.5) * amp)
            wave_pts.append((wx, wy_k))
        wave_pts.extend([(cx + gw_bot - int(6 * s), gy_bot - int(6 * s)), (cx - gw_bot + int(6 * s), gy_bot - int(6 * s))])
        _blend_poly(img, wave_pts, water_col, 0.78)
        # Expanding impact ripple
        if drop_cycle < 0.35:
            rr = int(lerp(14 * s, cur_w * 0.75, drop_cycle / 0.35))
            cv2.ellipse(img, (cx, wy), (rr, int(10 * s)), 0, 0, 360, (255, 255, 255), max(1, int(3 * s)), cv2.LINE_AA)

        # Overflowing curved liquid streams cascading gracefully over BOTH rims + floor puddle!
        if overflowing:
            spill_prog = clamp01(p * 1.35)
            for side in (-1, 1):
                rx = cx + side * gw_top
                curve_pts: List[Tuple[int, int]] = []
                steps_s = 14
                max_y = int(lerp(gy_top + 40 * s, floor_y, spill_prog))
                for sk in range(steps_s + 1):
                    su = sk / float(steps_s)
                    sy_k = int(lerp(gy_top + 6 * s, max_y, su))
                    sx_k = int(rx + side * (16 * s * math.sqrt(su) + 28 * s * su + math.sin(su * 7 + abs_t * 8) * 3 * s))
                    curve_pts.append((sx_k, sy_k))
                if len(curve_pts) >= 2:
                    cv2.polylines(img, [np.array(curve_pts, dtype=np.int32)], False, water_col, max(6, int(13 * s)), cv2.LINE_AA)
                    cv2.polylines(img, [np.array(curve_pts, dtype=np.int32)], False, (255, 225, 225), max(2, int(3 * s)), cv2.LINE_AA)
                # Splash droplets arcing outward
                for sp in range(4):
                    sa = (abs_t * 3.2 + sp * 0.27) % 1.0
                    spx = int(rx + side * (22 + sa * 95) * s)
                    spy = int(gy_top - 24 * s + (sa * sa) * 240 * s)
                    cv2.circle(img, (spx, spy), max(3, int(6 * s)), water_col, -1, cv2.LINE_AA)
            # Expanding puddle on floor
            _blend_ellipse(img, cx, floor_y + int(6 * s), int((gw_bot + 130 * spill_prog) * s), int(18 * s), water_col, 0.55)

        # 3D Crystal Glass Vessel Outline + Specular Highlights
        glass_pts = [(cx - gw_top, gy_top), (cx + gw_top, gy_top), (cx + gw_bot, gy_bot), (cx - gw_bot, gy_bot)]
        _blend_poly(img, glass_pts, (210, 235, 255), 0.14)
        shine = [(cx - gw_top + int(24 * s), gy_top + int(18 * s)), (cx - gw_top + int(56 * s), gy_top + int(18 * s)), (cx - gw_bot + int(44 * s), gy_bot - int(18 * s)), (cx - gw_bot + int(18 * s), gy_bot - int(18 * s))]
        _blend_poly(img, shine, (255, 255, 255), 0.24)
        cv2.line(img, (cx - gw_top, gy_top), (cx - gw_bot, gy_bot), (220, 238, 255), max(3, int(5 * s)), cv2.LINE_AA)
        cv2.line(img, (cx + gw_top, gy_top), (cx + gw_bot, gy_bot), (220, 238, 255), max(3, int(5 * s)), cv2.LINE_AA)
        cv2.ellipse(img, (cx, gy_top), (gw_top, int(26 * s)), 0, 0, 360, (235, 245, 255), max(3, int(5 * s)), cv2.LINE_AA)
        cv2.ellipse(img, (cx, gy_bot), (gw_bot, int(20 * s)), 0, 0, 180, (210, 228, 248), max(3, int(5 * s)), cv2.LINE_AA)

        gx, gy, gw = int(w * 0.11), int(h * 0.33), int(w * 0.44)
        draw_glass_hud_gauge(img, ImageDraw.Draw(Image.new("RGB", (1, 1))), gx, gy, gw, g_label, fill_pct * 100.0, fonts["sm"], s, accent_override=water_col)
        text_ops.append((gx, gy - int(34 * s), f"{g_label}  {int(round(fill_pct * 100))}%", "sm", (240, 245, 255), "left", 0))

    # =========================================================================
    # 4. BOILING POT (Upgraded Kurzgesagt 3D Glass Cauldron + Shaded Expressive Frog!)
    # =========================================================================
    elif vtype == "boiling_pot":
        heat = clamp01((t_val - 20.0) / 80.0)
        pot_w, pot_h = int(470 * s), int(330 * s)
        px0 = int(w * 0.41) - pot_w // 2
        py1 = floor_y - int(36 * s)
        py0 = py1 - pot_h
        pot_cx = px0 + pot_w // 2
        _draw_soft_shadow(img, pot_cx, floor_y + int(6 * s), int(250 * s), int(22 * s), 0.50)

        # Warm volumetric fire glow + organic curved dancing teardrop flames underneath!
        _draw_glow(img, pot_cx, py1 + int(18 * s), int((175 + 115 * heat) * s), (255, 115, 38), 0.45 + 0.35 * heat)
        flame_count = 7
        for fi in range(flame_count):
            fx = px0 + int(56 * s + fi * (pot_w - 112 * s) / (flame_count - 1))
            fh = int((28 + heat * 64) * s * (0.80 + 0.25 * math.sin(abs_t * 10.5 + fi * 1.4)))
            fw_f = int((18 + heat * 10) * s)
            sway = int(math.sin(abs_t * 9.0 + fi) * 7 * s)
            fbase = py1 + int(24 * s)
            fcol = lerp_rgb((72, 165, 255), (255, 88, 32), heat)
            cv2.ellipse(img, (fx, fbase - fw_f // 2), (fw_f, fw_f), 0, 0, 360, fcol, -1, cv2.LINE_AA)
            f_tip = np.array([(fx - fw_f, fbase - fw_f // 2), (fx + sway, fbase - fh), (fx + fw_f, fbase - fw_f // 2)], dtype=np.int32)
            cv2.fillPoly(img, [f_tip], fcol, cv2.LINE_AA)
            cv2.ellipse(img, (fx, fbase - fw_f // 3), (fw_f // 2, fw_f // 2), 0, 0, 360, (255, 232, 125), -1, cv2.LINE_AA)
            f_in = np.array([(fx - fw_f // 2, fbase - fw_f // 3), (fx + sway // 2, fbase - int(fh * 0.65)), (fx + fw_f // 2, fbase - fw_f // 3)], dtype=np.int32)
            cv2.fillPoly(img, [f_in], (255, 232, 125), cv2.LINE_AA)

        # Shaded heated water with animated waves & rising bubbles
        water_col = lerp_rgb((62, 138, 198), (218, 76, 62), heat * 0.85)
        water_top = py0 + int(62 * s)
        wpts: List[Tuple[int, int]] = []
        for k in range(25):
            u = k / 24.0
            wx = int(lerp(px0 + 10 * s, px0 + pot_w - 10 * s, u))
            wy_k = int(water_top + math.sin(u * 9.0 + abs_t * (3.5 + 5.5 * heat)) * (5 + 9 * heat) * s)
            wpts.append((wx, wy_k))
        wpts.extend([(px0 + pot_w - int(10 * s), py1 - int(10 * s)), (px0 + int(10 * s), py1 - int(10 * s))])
        _blend_poly(img, wpts, water_col, 0.78)

        # Shimmering rising bubbles
        for bi in range(14):
            bx = px0 + int(40 * s + ((bi * 89) % max(10, pot_w - int(80 * s))))
            spd = (0.35 + heat * 1.1) * (0.8 + (bi % 4) * 0.2)
            prog = (abs_t * spd + bi * 0.19) % 1.0
            by = int(lerp(py1 - 24 * s, water_top + 12 * s, prog))
            br = int((6 + (bi % 4) * 4) * s)
            cv2.circle(img, (bx, by), br, (220, 245, 255), max(1, int(2.5 * s)), cv2.LINE_AA)

        # Expressive Shaded Frog bobbing in the water!
        frog_y = int(water_top + math.sin(abs_t * 3.2) * 8 * s)
        draw_detailed_frog(img, pot_cx, frog_y, s * 1.15, abs_t, heat)

        # 3D Glass Pot shell + glossy reflection streaks
        _draw_rounded_rect_aa(img, px0, py0, px0 + pot_w, py1, int(28 * s), (210, 235, 255), 0.12, (225, 240, 255), max(3, int(5 * s)))
        _draw_rounded_rect_aa(img, px0 + int(22 * s), py0 + int(24 * s), px0 + int(48 * s), py1 - int(28 * s), int(12 * s), (255, 255, 255), 0.26)

        # Glowing Studio Thermometer + Glass HUD
        tx, ty_lbl, t_txt = draw_studio_thermometer(img, int(w * 0.83), int(h * 0.36), int(h * 0.34), t_val, s)
        text_ops.append((tx, ty_lbl, t_txt, "num", (255, 255, 255), "center", 3))
        gx, gy, gw = int(w * 0.09), int(h * 0.36), int(w * 0.44)
        draw_glass_hud_gauge(img, ImageDraw.Draw(Image.new("RGB", (1, 1))), gx, gy, gw, g_label, g_val, fonts["sm"], s)
        text_ops.append((gx, gy - int(34 * s), f"{g_label}  {int(round(g_val))}%", "sm", (240, 245, 255), "left", 0))

    # =========================================================================
    # 5. EAGLE & CROW ("L'aigle et le corbeau — s'élever au-dessus des critiques")
    # =========================================================================
    elif vtype == "eagle_crow":
        # Layered glowing clouds drifting downward as the eagle climbs higher!
        for ci in range(5):
            cl_y = int((h * 0.35 + ci * 140 * s + abs_t * (55 + ci * 12)) % (h * 0.65) + h * 0.25)
            cl_x = int(w * (0.18 + (ci * 0.21) % 0.72))
            _blend_ellipse(img, cl_x, cl_y, int(145 * s), int(42 * s), (215, 228, 248), 0.16)
            _blend_ellipse(img, cl_x + int(55 * s), cl_y - int(18 * s), int(95 * s), int(38 * s), (235, 242, 255), 0.14)

        ea_y = int(lerp(h * 0.68, h * 0.38, ease_out_cubic(p)))
        ea_x = cx + int(math.sin(abs_t * 1.8) * 18 * s)
        _draw_glow(img, ea_x, ea_y, int(195 * s), (253, 224, 71), 0.45)

        # Majestic eagle sweeping wings (smooth wing-flap curve!)
        flap = math.sin(abs_t * 4.5) * 42 * s
        for side in (-1, 1):
            wing = np.array([
                (ea_x, ea_y),
                (ea_x + int(side * 120 * s), int(ea_y - 68 * s + flap * 0.6)),
                (ea_x + int(side * 255 * s), int(ea_y - 36 * s + flap)),
                (ea_x + int(side * 210 * s), int(ea_y + 22 * s + flap * 0.7)),
                (ea_x + int(side * 75 * s), ea_y + int(28 * s)),
            ], dtype=np.int32)
            cv2.fillPoly(img, [wing], (138, 86, 48), cv2.LINE_AA)
            cv2.polylines(img, [wing], True, (253, 214, 118), max(2, int(3 * s)), cv2.LINE_AA)
        # Body + white eagle head + golden beak
        cv2.ellipse(img, (ea_x, ea_y + int(8 * s)), (int(46 * s), int(26 * s)), 0, 0, 360, (108, 64, 36), -1, cv2.LINE_AA)
        cv2.circle(img, (ea_x, ea_y - int(26 * s)), int(28 * s), (246, 248, 252), -1, cv2.LINE_AA)
        beak = np.array([(ea_x - int(10 * s), ea_y - int(22 * s)), (ea_x + int(10 * s), ea_y - int(22 * s)), (ea_x, ea_y - int(2 * s))], dtype=np.int32)
        cv2.fillPoly(img, [beak], (250, 198, 52), cv2.LINE_AA)

        # Small dark crow detaching & falling away as altitude rises!
        drop_u = clamp01((p - 0.35) / 0.65)
        crow_x = int(ea_x + lerp(16 * s, 165 * s, drop_u))
        crow_y = int(ea_y - 42 * s + (drop_u * drop_u) * 440 * s)
        cv2.ellipse(img, (crow_x, crow_y), (int(26 * s), int(16 * s)), int(drop_u * 65), 0, 360, (24, 24, 34), -1, cv2.LINE_AA)
        cv2.ellipse(img, (crow_x, crow_y), (int(26 * s), int(16 * s)), int(drop_u * 65), 0, 360, (120, 125, 145), 2, cv2.LINE_AA)

        gx, gy, gw = int(w * 0.11), int(h * 0.30), int(w * 0.44)
        draw_glass_hud_gauge(img, ImageDraw.Draw(Image.new("RGB", (1, 1))), gx, gy, gw, "ALTITUDE", lerp(25, 100, ep), fonts["sm"], s, (253, 224, 71))
        text_ops.append((gx, gy - int(34 * s), f"ALTITUDE  {int(lerp(25, 100, ep))}%", "sm", (253, 234, 140), "left", 0))

    # =========================================================================
    # 6. BUTTERFLY & COCOON ("Le papillon et le cocon — l'effort rend fort")
    # =========================================================================
    elif vtype == "butterfly_cocoon":
        br_y = int(h * 0.40)
        cv2.line(img, (int(w * 0.08), br_y - int(30 * s)), (int(w * 0.92), br_y + int(18 * s)), (112, 74, 46), max(6, int(14 * s)), cv2.LINE_AA)
        coc_y = br_y + int(115 * s)

        if p < 0.50:
            # Pulsing glowing chrysalis straining to crack open!
            pulse = 1.0 + 0.08 * math.sin(abs_t * 9.0) * (p * 2.0)
            _draw_glow(img, cx, coc_y, int(130 * s), (250, 195, 72), 0.35 + p * 0.5)
            cv2.ellipse(img, (cx, coc_y), (int(58 * s * pulse), int(102 * s * pulse)), 0, 0, 360, (98, 124, 88), -1, cv2.LINE_AA)
            cv2.ellipse(img, (cx, coc_y), (int(58 * s * pulse), int(102 * s * pulse)), 0, 0, 360, (253, 224, 71), max(2, int(4 * s)), cv2.LINE_AA)
            # Glowing golden crack emerging
            if p > 0.25:
                ck = [(cx, coc_y - int(65 * s)), (cx - int(14 * s), coc_y - int(15 * s)), (cx + int(12 * s), coc_y + int(24 * s)), (cx - int(6 * s), coc_y + int(68 * s))]
                cv2.polylines(img, [np.array(ck, dtype=np.int32)], False, (255, 240, 140), max(3, int(5 * s)), cv2.LINE_AA)
        else:
            # Radiant Monarch Butterfly soaring with golden stardust!
            u = ease_out_back((p - 0.50) / 0.50)
            by = int(lerp(coc_y, h * 0.50, u) + math.sin(abs_t * 4.5) * 14 * s)
            flap_w = 0.55 + 0.45 * abs(math.sin(abs_t * 6.5))
            _draw_glow(img, cx, by, int(210 * s), (255, 165, 55), 0.60)
            for side in (-1, 1):
                # Upper wing
                cv2.ellipse(img, (cx + int(side * 96 * s * flap_w), by - int(42 * s)), (int(104 * s * flap_w), int(74 * s)), side * -22, 0, 360, (252, 146, 36), -1, cv2.LINE_AA)
                cv2.ellipse(img, (cx + int(side * 96 * s * flap_w), by - int(42 * s)), (int(104 * s * flap_w), int(74 * s)), side * -22, 0, 360, (255, 232, 130), max(2, int(4 * s)), cv2.LINE_AA)
                # Lower wing
                cv2.ellipse(img, (cx + int(side * 68 * s * flap_w), by + int(48 * s)), (int(72 * s * flap_w), int(56 * s)), side * 24, 0, 360, (240, 108, 28), -1, cv2.LINE_AA)
            cv2.ellipse(img, (cx, by), (int(14 * s), int(62 * s)), 0, 0, 360, (24, 24, 34), -1, cv2.LINE_AA)

    # =========================================================================
    # 7. SEED & DEEP ROOTS ("Le bambou chinois / La patience")
    # =========================================================================
    elif vtype == "seed_roots":
        soil_y = int(h * 0.54)
        # Soil cross-section
        _draw_rounded_rect_aa(img, 0, soil_y, w, floor_y, 0, (42, 28, 22), 0.92)
        cv2.line(img, (0, soil_y), (w, soil_y), (112, 178, 86), max(4, int(8 * s)), cv2.LINE_AA)

        # Deep sprawling golden underground roots growing throughout!
        root_prog = clamp01(p * 1.45)
        for ri in range(7):
            ang = math.radians(28 + ri * 20.5)
            rlen = int(lerp(20 * s, 280 * s, root_prog))
            rx1 = int(cx + math.cos(ang) * rlen)
            ry1 = int(soil_y + 35 * s + math.sin(ang) * rlen * 0.88)
            mid_x = int((cx + rx1) / 2 + math.sin(ri * 2.1) * 26 * s)
            mid_y = int((soil_y + 35 * s + ry1) / 2)
            cv2.line(img, (cx, soil_y + int(28 * s)), (mid_x, mid_y), (238, 188, 84), max(3, int(7 * s)), cv2.LINE_AA)
            cv2.line(img, (mid_x, mid_y), (rx1, ry1), (253, 224, 115), max(2, int(4 * s)), cv2.LINE_AA)
        # Glowing seed core
        _draw_glow(img, cx, soil_y + int(28 * s), int(65 * s), (253, 224, 71), 0.55)
        cv2.ellipse(img, (cx, soil_y + int(28 * s)), (int(22 * s), int(16 * s)), 0, 0, 360, (250, 204, 72), -1, cv2.LINE_AA)

        # Sudden explosive green shoot skyward after roots are strong!
        if p > 0.45:
            su = ease_out_back((p - 0.45) / 0.55)
            stem_top = int(lerp(soil_y, h * 0.28, su))
            _draw_glow(img, cx, stem_top, int(115 * s), (74, 222, 128), 0.48)
            cv2.line(img, (cx, soil_y), (cx, stem_top), (74, 222, 128), max(6, int(14 * s)), cv2.LINE_AA)
            # Lush emerald leaves
            for li, (side, ly_off) in enumerate(((-1, 20), (1, 55), (-1, 95))):
                ly = stem_top + int(ly_off * s)
                if ly < soil_y - 10:
                    cv2.ellipse(img, (cx + int(side * 46 * s), ly), (int(48 * s), int(20 * s)), side * -28, 0, 360, (52, 211, 153), -1, cv2.LINE_AA)

        text_ops.append((cx, soil_y + int(265 * s), "FONDATIONS INVISIBLES", "sm", (253, 224, 115), "center", 2))

    # =========================================================================
    # 8. WEIGHT BACKPACK ("Charge mentale / Rancune / Lâcher prise")
    # =========================================================================
    elif vtype == "weight_backpack":
        drop = phase == "release" or mood == "gold"
        char_x = int(w * 0.42)
        draw_studio_character(img, char_x, floor_y, s * 1.15, abs_t, 1, "victory" if (drop and p > 0.45) else "carrying")
        bag_x = int(char_x - (lerp(66 * s, 210 * s, clamp01((p - 0.35) * 2.0)) if drop else 66 * s))
        bag_y = int((floor_y - 150 * s) if not drop else lerp(floor_y - 150 * s, floor_y - 52 * s, clamp01((p - 0.35) * 2.0)))
        # Heavy dark glowing stone sack
        cv2.circle(img, (bag_x, bag_y), int(76 * s), (56, 48, 62), -1, cv2.LINE_AA)
        cv2.circle(img, (bag_x, bag_y), int(76 * s), (239, 68, 68) if not drop else (120, 125, 140), max(3, int(5 * s)), cv2.LINE_AA)
        lbls = pills[:3] or ["PASSÉ", "PEUR", "DOUTES"]
        text_ops.append((bag_x, bag_y - int(18 * s), lbls[0][:10], "sm", (252, 165, 165), "center", 2))
        gx, gy, gw = int(w * 0.12), int(h * 0.33), int(w * 0.46)
        draw_glass_hud_gauge(img, ImageDraw.Draw(Image.new("RGB", (1, 1))), gx, gy, gw, g_label, g_val, fonts["sm"], s)
        text_ops.append((gx, gy - int(34 * s), f"{g_label}  {int(round(g_val))}%", "sm", (240, 245, 255), "left", 0))

    # =========================================================================
    # 9. MIRROR SHADOW ("Le miroir / Confiance / Potentiel caché")
    # =========================================================================
    elif vtype == "mirror_shadow":
        draw_studio_character(img, int(w * 0.28), floor_y, s * 1.05, abs_t, 1, "idle")
        mx0, my0, mx1, my1 = int(w * 0.52), int(h * 0.34), int(w * 0.86), floor_y - int(8 * s)
        mcx = (mx0 + mx1) // 2
        _draw_glow(img, mcx, (my0 + my1) // 2, int(230 * s), (250, 204, 72), 0.45)
        _draw_rounded_rect_aa(img, mx0, my0, mx1, my1, int(36 * s), (28, 36, 56), 0.92, (250, 204, 72), max(4, int(7 * s)))
        # Giant radiant golden reflection inside mirror!
        draw_studio_character(img, mcx, my1 - int(14 * s), s * 1.25, abs_t, -1, "victory", tint=(253, 224, 71), accent=(255, 255, 255))
        # Crown hovering above reflection
        cr_y = my0 + int(68 * s + math.sin(abs_t * 3.5) * 6 * s)
        crown = np.array([(mcx - int(34 * s), cr_y), (mcx - int(26 * s), cr_y - int(34 * s)), (mcx - int(8 * s), cr_y - int(14 * s)), (mcx, cr_y - int(40 * s)), (mcx + int(8 * s), cr_y - int(14 * s)), (mcx + int(26 * s), cr_y - int(34 * s)), (mcx + int(34 * s), cr_y)], dtype=np.int32)
        cv2.fillPoly(img, [crown], (253, 224, 71), cv2.LINE_AA)

    # =========================================================================
    # 10. STACKED PILLS (Upgraded Studio Shaded Character + Spring-Overshoot Glass Pills!)
    # =========================================================================
    elif vtype == "stacked_pills":
        draw_studio_character(img, int(w * 0.20), floor_y, s * 1.15, abs_t, 1, "stressed" if mood == "danger" else "idle")
        tx, ty_lbl, t_txt = draw_studio_thermometer(img, int(w * 0.85), int(h * 0.37), int(h * 0.35), t_val, s)
        text_ops.append((tx, ty_lbl, t_txt, "num", (255, 255, 255), "center", 3))

        items = pills[:3] or ["CE N'EST PAS GRAVE", "JUSTE CETTE FOIS", "PETITES CHOSES"]
        pill_cx = int(w * 0.52)
        base_y = floor_y - int(130 * s)
        for idx, txt in enumerate(items):
            appear = clamp01((p - idx * 0.22) / 0.24)
            if appear <= 0.01:
                continue
            sp = ease_out_back(appear)
            pw = int(385 * s * min(1.04, sp))
            ph = int(78 * s)
            py = int(base_y - idx * (ph + 24 * s) - (1.0 - appear) * 30 * s)
            col = (216, 44, 52) if mood == "danger" else (218, 92, 52)
            _draw_glow(img, pill_cx, py + ph // 2, int(90 * s), col, 0.32)
            _draw_rounded_rect_aa(img, pill_cx - pw // 2, py, pill_cx + pw // 2, py + ph, int(20 * s), col, 0.94, (255, 195, 195), 2)
            text_ops.append((pill_cx, py + int(21 * s), txt, "pill", (255, 255, 255), "center", 0))

    # =========================================================================
    # 11. ENERGY GAUGE (Sleek 3D Glowing Glass Battery + Expressive Character!)
    # =========================================================================
    elif vtype == "energy_gauge":
        draw_studio_character(img, int(w * 0.26), floor_y, s * 1.18, abs_t, 1, "stressed" if g_val < 35 else "idle")
        bx, by_bot = int(w * 0.68), floor_y - int(18 * s)
        bw, bh = int(210 * s), int(390 * s)
        by_top = by_bot - bh
        _draw_soft_shadow(img, bx, floor_y + int(8 * s), int(120 * s), int(18 * s), 0.45)

        pct = clamp01(g_val / 100.0)
        col = lerp_rgb((239, 68, 68), (52, 211, 153), pct)
        _draw_glow(img, bx, by_bot - bh // 2, int(190 * s), col, 0.45)
        # Battery cap
        _draw_rounded_rect_aa(img, bx - int(46 * s), by_top - int(32 * s), bx + int(46 * s), by_top + int(4 * s), int(10 * s), (195, 206, 224), 1.0)
        # Battery shell
        _draw_rounded_rect_aa(img, bx - bw // 2, by_top, bx + bw // 2, by_bot, int(30 * s), (22, 28, 42), 0.90, (210, 222, 240), max(3, int(6 * s)))
        fh = max(int(26 * s), int((bh - int(28 * s)) * pct))
        _draw_rounded_rect_aa(img, bx - bw // 2 + int(16 * s), by_bot - int(14 * s) - fh, bx + bw // 2 - int(16 * s), by_bot - int(14 * s), int(20 * s), col, 0.95)
        # Glass highlight
        _draw_rounded_rect_aa(img, bx - bw // 2 + int(24 * s), by_top + int(22 * s), bx - bw // 2 + int(44 * s), by_bot - int(26 * s), int(10 * s), (255, 255, 255), 0.24)
        text_ops.append((bx, by_top - int(96 * s), f"{int(round(g_val))}%", "big", (255, 255, 255), "center", 3))
        text_ops.append((bx, by_bot - fh // 2 - int(18 * s), g_label, "sm", (15, 20, 28), "center", 0))

    # =========================================================================
    # 12. GROWTH CURVE (Neon Glowing Exponential Curve + Tipping Point Spark!)
    # =========================================================================
    elif vtype == "growth_curve":
        gx0, gy1 = int(w * 0.13), floor_y - int(42 * s)
        gx1, gy0 = int(w * 0.88), int(h * 0.36)
        cv2.line(img, (gx0, gy1), (gx1, gy1), (190, 202, 224), max(3, int(5 * s)), cv2.LINE_AA)
        cv2.line(img, (gx0, gy1), (gx0, gy0), (190, 202, 224), max(3, int(5 * s)), cv2.LINE_AA)

        steps = max(4, int(56 * max(0.06, ep)))
        pts: List[Tuple[int, int]] = []
        for i in range(steps + 1):
            u = i / 56.0
            px = int(lerp(gx0, gx1 - 16 * s, u))
            py = int(lerp(gy1 - 12 * s, gy0 + 24 * s, u ** 2.7))
            pts.append((px, py))
        if len(pts) >= 2:
            # Soft glowing fill under curve
            area = pts + [(pts[-1][0], gy1), (gx0, gy1)]
            _blend_poly(img, area, (250, 204, 72), 0.16)
            cv2.polylines(img, [np.array(pts, dtype=np.int32)], False, (253, 224, 71), max(5, int(10 * s)), cv2.LINE_AA)
            lx, ly = pts[-1]
            _draw_glow(img, lx, ly, int(75 * s), (253, 224, 71), 0.72)
            cv2.circle(img, (lx, ly), int(18 * s), (255, 245, 165), -1, cv2.LINE_AA)
        text_ops.append((gx1 - int(110 * s), gy0 - int(32 * s), g_label, "badge", (253, 224, 71), "center", 2))

    # =========================================================================
    # 13. ICEBERG HIDDEN (Faceted Crystal Tip vs Deep Luminous 90% Underwater Base)
    # =========================================================================
    elif vtype == "iceberg_hidden":
        water_y = int(h * 0.49)
        _blend_poly(img, [(0, water_y), (w, water_y), (w, floor_y), (0, floor_y)], (16, 68, 108), 0.72)
        # Shimmering waterline wave
        wline = [(int(lerp(0, w, i / 28.0)), int(water_y + math.sin(i * 0.7 + abs_t * 3.8) * 7 * s)) for i in range(29)]
        cv2.polylines(img, [np.array(wline, dtype=np.int32)], False, (125, 225, 255), max(3, int(6 * s)), cv2.LINE_AA)

        # Faceted bright glacier tip (10% visible)
        tip_l = np.array([(cx - int(118 * s), water_y), (cx - int(14 * s), water_y - int(165 * s)), (cx + int(6 * s), water_y)], dtype=np.int32)
        tip_r = np.array([(cx + int(6 * s), water_y), (cx - int(14 * s), water_y - int(165 * s)), (cx + int(112 * s), water_y)], dtype=np.int32)
        cv2.fillPoly(img, [tip_l], (238, 250, 255), cv2.LINE_AA)
        cv2.fillPoly(img, [tip_r], (182, 222, 246), cv2.LINE_AA)

        # Massive glowing hidden underwater iceberg (90% hidden!)
        sub_h = int(lerp(90 * s, 395 * s, ep))
        sub_l = np.array([(cx - int(124 * s), water_y), (cx - int(255 * s), water_y + int(sub_h * 0.46)), (cx - int(45 * s), water_y + sub_h), (cx + int(10 * s), water_y)], dtype=np.int32)
        sub_r = np.array([(cx + int(10 * s), water_y), (cx - int(45 * s), water_y + sub_h), (cx + int(235 * s), water_y + int(sub_h * 0.52)), (cx + int(120 * s), water_y)], dtype=np.int32)
        _draw_glow(img, cx, water_y + sub_h // 2, int(240 * s), (56, 189, 248), 0.35)
        cv2.fillPoly(img, [sub_l], (64, 152, 206), cv2.LINE_AA)
        cv2.fillPoly(img, [sub_r], (38, 108, 162), cv2.LINE_AA)
        cv2.polylines(img, [sub_l], True, (140, 220, 255), 2, cv2.LINE_AA)

        text_ops.append((cx, water_y - int(218 * s), "10% VISIBLE", "badge", (255, 255, 255), "center", 3))
        if p > 0.25:
            text_ops.append((cx, water_y + int(sub_h * 0.50), f"90% {g_label}", "badge", (253, 224, 71), "center", 3))

    # =========================================================================
    # 14. HOURGLASS TIME (Ornate Brushed Gold & Glass Hourglass + Streaming Sand)
    # =========================================================================
    elif vtype == "hourglass_time":
        top_y, bot_y = int(h * 0.35), floor_y - int(34 * s)
        mid_y = (top_y + bot_y) // 2
        hw = int(175 * s)
        _draw_glow(img, cx, mid_y, int(210 * s), (250, 204, 72), 0.36)
        # Glass bulbs
        top_tri = [(cx - hw, top_y), (cx + hw, top_y), (cx, mid_y)]
        bot_tri = [(cx, mid_y), (cx + hw, bot_y), (cx - hw, bot_y)]
        _blend_poly(img, top_tri, (190, 225, 250), 0.16)
        _blend_poly(img, bot_tri, (190, 225, 250), 0.16)

        rem = clamp01(1.0 - ep * 0.88)
        sand_top_y = int(lerp(mid_y - 12 * s, top_y + 18 * s, rem))
        sand_top_w = int(hw * rem * 0.92)
        cv2.fillPoly(img, [np.array([(cx - sand_top_w, sand_top_y), (cx + sand_top_w, sand_top_y), (cx, mid_y - int(4 * s))], dtype=np.int32)], (250, 204, 72), cv2.LINE_AA)

        pile_h = int((bot_y - mid_y - 20 * s) * ep * 0.88)
        cv2.fillPoly(img, [np.array([(cx - hw + int(16 * s), bot_y - int(8 * s)), (cx, bot_y - int(8 * s) - pile_h), (cx + hw - int(16 * s), bot_y - int(8 * s))], dtype=np.int32)], (245, 185, 52), cv2.LINE_AA)
        # Falling golden sand stream
        cv2.line(img, (cx, mid_y), (cx, bot_y - pile_h), (255, 232, 130), max(3, int(6 * s)), cv2.LINE_AA)
        # Ornate glass rim + brushed gold caps
        cv2.polylines(img, [np.array(top_tri, dtype=np.int32)], True, (220, 238, 255), max(3, int(5 * s)), cv2.LINE_AA)
        cv2.polylines(img, [np.array(bot_tri, dtype=np.int32)], True, (220, 238, 255), max(3, int(5 * s)), cv2.LINE_AA)
        _draw_rounded_rect_aa(img, cx - hw - int(24 * s), top_y - int(22 * s), cx + hw + int(24 * s), top_y + int(10 * s), int(10 * s), (235, 192, 86), 1.0)
        _draw_rounded_rect_aa(img, cx - hw - int(24 * s), bot_y - int(10 * s), cx + hw + int(24 * s), bot_y + int(22 * s), int(10 * s), (235, 192, 86), 1.0)
        text_ops.append((cx, top_y - int(86 * s), f"{g_label}  {int(round(g_val))}%", "badge", (253, 224, 71), "center", 3))

    # =========================================================================
    # 15. DOPAMINE BRAIN (Glowing Neural Brain + Neon Firing Synapses)
    # =========================================================================
    elif vtype == "dopamine_brain":
        by = int(h * 0.52)
        pulse = 1.0 + 0.06 * math.sin(abs_t * 7.5)
        glow_col = (244, 63, 94) if mood == "danger" else (56, 189, 248)
        _draw_glow(img, cx, by, int(235 * s * pulse), glow_col, 0.52)
        # Stylized twin brain hemispheres
        for side in (-1, 1):
            cv2.ellipse(img, (cx + int(side * 66 * s), by - int(18 * s)), (int(110 * s * pulse), int(134 * s * pulse)), side * 12, 0, 360, (44, 34, 62), -1, cv2.LINE_AA)
            cv2.ellipse(img, (cx + int(side * 66 * s), by - int(18 * s)), (int(110 * s * pulse), int(134 * s * pulse)), side * 12, 0, 360, glow_col, max(3, int(5 * s)), cv2.LINE_AA)
        # Firing electric synapses
        nodes = [(cx - 72 * s, by - 58 * s), (cx + 76 * s, by - 46 * s), (cx - 48 * s, by + 44 * s), (cx + 58 * s, by + 50 * s), (cx, by - 8 * s)]
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                if (i + j) % 2 == 0:
                    cv2.line(img, (int(nodes[i][0]), int(nodes[i][1])), (int(nodes[j][0]), int(nodes[j][1])), (253, 224, 71), max(2, int(3.5 * s)), cv2.LINE_AA)
        for ni, (nx_n, ny_n) in enumerate(nodes):
            nr = int((12 + 7 * abs(math.sin(abs_t * 8.0 + ni * 1.4))) * s)
            _draw_glow(img, int(nx_n), int(ny_n), nr * 2, (253, 224, 71), 0.7)
            cv2.circle(img, (int(nx_n), int(ny_n)), nr, (255, 248, 195), -1, cv2.LINE_AA)
        gx, gy, gw = int(w * 0.16), floor_y - int(84 * s), int(w * 0.68)
        draw_glass_hud_gauge(img, ImageDraw.Draw(Image.new("RGB", (1, 1))), gx, gy, gw, g_label, g_val, fonts["sm"], s, glow_col)
        text_ops.append((gx, gy - int(34 * s), f"{g_label}  {int(round(g_val))}%", "sm", (240, 245, 255), "left", 0))

    # =========================================================================
    # 16. BROKEN CHAIN (3D Metallic Links Straining -> Shattering in Golden Sparks!)
    # =========================================================================
    elif vtype == "broken_chain":
        cy_c = int(h * 0.56)
        snapped = p > 0.50
        gap = int(lerp(0, 125 * s, ease_out_cubic((p - 0.50) / 0.50))) if snapped else int(math.sin(abs_t * 32.0) * 5 * s * p)
        if snapped:
            _draw_glow(img, cx, cy_c, int(195 * s), (253, 224, 71), 0.65)
        for side in (-1, 1):
            for li in range(3):
                lx = cx + side * (gap + int((48 + li * 98) * s))
                lw_c, lh_c = int(60 * s), int(32 * s)
                col = (253, 224, 71) if (snapped and li == 0) else (188, 198, 215)
                cv2.ellipse(img, (lx, cy_c), (lw_c, lh_c), 0, 0, 360, col, max(7, int(14 * s)), cv2.LINE_AA)
        if snapped:
            sp_u = (p - 0.50) / 0.50
            for si in range(14):
                ang = si * (2 * math.pi / 14.0)
                dist = lerp(18 * s, 220 * s, ease_out_cubic(sp_u))
                cv2.circle(img, (int(cx + math.cos(ang) * dist), int(cy_c + math.sin(ang) * dist)), max(3, int(8 * s * (1.0 - sp_u * 0.5))), (253, 224, 71), -1, cv2.LINE_AA)
            text_ops.append((cx, cy_c - int(165 * s), g_label, "badge", (253, 224, 71), "center", 3))

    # =========================================================================
    # 17. STAIRS FAILURE (Luminous 3D Steps + Character Rising to Golden Summit)
    # =========================================================================
    elif vtype == "stairs_failure":
        steps_n = 5
        st_w = int(w * 0.145)
        st_h = int(76 * s)
        sx0 = int(w * 0.13)
        for i in range(steps_n):
            bx0 = sx0 + i * st_w
            by0 = floor_y - (i + 1) * st_h
            is_top = i == steps_n - 1
            col = (245, 196, 62) if is_top else lerp_rgb((54, 62, 82), (88, 104, 138), i / 4.0)
            _draw_rounded_rect_aa(img, bx0, by0, bx0 + st_w + int(4 * s), floor_y, int(8 * s), col, 0.96, (210, 222, 240), 2)
        # Glowing star at summit
        top_cx = sx0 + (steps_n - 1) * st_w + st_w // 2
        top_y = floor_y - steps_n * st_h - int(64 * s)
        _draw_glow(img, top_cx, top_y, int(105 * s), (253, 224, 71), 0.65)
        cv2.circle(img, (top_cx, top_y), int(20 * s), (255, 245, 165), -1, cv2.LINE_AA)
        # Character climbs, hesitates at step 2, then leaps to summit!
        step_prog = (p / 0.45) * 2.0 if p < 0.45 else (2.0 - ((p - 0.45) / 0.15) * 0.35 if p < 0.60 else lerp(1.65, 4.0, ease_out_cubic((p - 0.60) / 0.40)))
        ch_x = int(sx0 + step_prog * st_w + st_w * 0.5)
        ch_y = int(floor_y - (int(step_prog) + 1) * st_h)
        draw_studio_character(img, ch_x, ch_y, s * 0.72, abs_t, 1, "victory" if step_prog > 3.6 else "walk")

    # =========================================================================
    # 18. SOCIAL MASK (Shaded Porcelain Smile Mask Lifting -> True Face Revealed)
    # =========================================================================
    elif vtype == "social_mask":
        face_y = int(h * 0.52)
        _draw_glow(img, cx, face_y, int(230 * s), (96, 165, 250), 0.42)
        # Subtle stylized shoulders & hood silhouette grounding the character on stage
        cv2.ellipse(img, (cx, floor_y + int(18 * s)), (int(215 * s), int(175 * s)), 0, 180, 360, (28, 36, 56), -1, cv2.LINE_AA)
        cv2.ellipse(img, (cx, floor_y + int(18 * s)), (int(215 * s), int(175 * s)), 0, 180, 360, (96, 155, 225), max(3, int(4 * s)), cv2.LINE_AA)
        # True face behind mask (somber/vulnerable)
        cv2.circle(img, (cx, face_y), int(124 * s), (30, 38, 56), -1, cv2.LINE_AA)
        cv2.circle(img, (cx, face_y), int(124 * s), (125, 155, 210), max(3, int(4 * s)), cv2.LINE_AA)
        for side in (-1, 1):
            cv2.circle(img, (cx + int(side * 42 * s), face_y - int(22 * s)), int(10 * s), (210, 225, 248), -1, cv2.LINE_AA)
        cv2.ellipse(img, (cx, face_y + int(48 * s)), (int(42 * s), int(22 * s)), 0, 200, 340, (175, 195, 225), max(3, int(5 * s)), cv2.LINE_AA)
        # Glowing tear drop
        cv2.circle(img, (cx + int(42 * s), int(face_y + 12 * s + (p * 48 * s))), int(9 * s), (96, 205, 255), -1, cv2.LINE_AA)

        # White smiling porcelain mask lifting upward & drifting right from early beat!
        lift = ease_out_cubic(clamp01(0.14 + p * 0.86))
        mx = int(cx + lift * 145 * s)
        my = int(face_y - lift * 138 * s)
        cv2.ellipse(img, (mx, my), (int(126 * s), int(144 * s)), int(lift * 16), 0, 360, (246, 246, 250), -1, cv2.LINE_AA)
        cv2.ellipse(img, (mx, my), (int(126 * s), int(144 * s)), int(lift * 16), 0, 360, (32, 34, 46), max(3, int(5 * s)), cv2.LINE_AA)
        for side in (-1, 1):
            cv2.ellipse(img, (mx + int(side * 42 * s), my - int(24 * s)), (int(22 * s), int(14 * s)), 0, 190, 350, (24, 24, 34), max(3, int(5 * s)), cv2.LINE_AA)
        cv2.ellipse(img, (mx, my + int(18 * s)), (int(56 * s), int(38 * s)), 0, 15, 165, (239, 68, 68), max(4, int(7 * s)), cv2.LINE_AA)

    # =========================================================================
    # 19. COMPASS DIRECTION (Brushed Gold Compass Locking onto North Star)
    # =========================================================================
    elif vtype == "compass_direction":
        ccy = int(h * 0.56)
        r = int(195 * s)
        _draw_glow(img, cx, ccy, int(235 * s), (250, 204, 72), 0.40)
        cv2.circle(img, (cx, ccy), r, (24, 28, 42), -1, cv2.LINE_AA)
        cv2.circle(img, (cx, ccy), r, (240, 196, 86), max(5, int(10 * s)), cv2.LINE_AA)
        for deg in range(0, 360, 15):
            a = math.radians(deg)
            tl = 22 * s if deg % 90 == 0 else 10 * s
            cv2.line(img, (int(cx + math.cos(a) * (r - 12 * s)), int(ccy + math.sin(a) * (r - 12 * s))), (int(cx + math.cos(a) * (r - 12 * s - tl)), int(ccy + math.sin(a) * (r - 12 * s - tl))), (200, 210, 230), 2, cv2.LINE_AA)
        # Needle wobbles wildly then snaps cleanly North (-pi/2)!
        ang = -math.pi / 2.0 + math.sin(abs_t * 8.5) * 1.45 * ((1.0 - p) ** 2.1)
        nx1, ny1 = int(cx + math.cos(ang) * (r * 0.72)), int(ccy + math.sin(ang) * (r * 0.72))
        nx2, ny2 = int(cx - math.cos(ang) * (r * 0.58)), int(ccy - math.sin(ang) * (r * 0.58))
        px_p, py_p = int(-math.sin(ang) * 20 * s), int(math.cos(ang) * 20 * s)
        cv2.fillPoly(img, [np.array([(nx1, ny1), (cx + px_p, ccy + py_p), (cx - px_p, ccy - py_p)], dtype=np.int32)], (239, 68, 68), cv2.LINE_AA)
        cv2.fillPoly(img, [np.array([(nx2, ny2), (cx + px_p, ccy + py_p), (cx - px_p, ccy - py_p)], dtype=np.int32)], (230, 236, 248), cv2.LINE_AA)
        cv2.circle(img, (cx, ccy), int(16 * s), (253, 224, 71), -1, cv2.LINE_AA)
        text_ops.append((cx, ccy - r - int(66 * s), g_label, "badge", (253, 224, 71), "center", 3))

    # =========================================================================
    # 20. DOMINO EFFECT (Exponentially Growing Obsidian & Gold Domino Cascade!)
    # =========================================================================
    elif vtype == "domino_effect":
        count = 7
        for i in range(count):
            dx = int(w * (0.14 + i * 0.115))
            dh = int((105 + i * 44) * s)
            dw = int((22 + i * 4.5) * s)
            fall_start = i * 0.11
            fu = clamp01((p - fall_start) / 0.18)
            ang = ease_out_cubic(fu) * (66.0 if i < count - 1 else 78.0)
            rad = math.radians(ang)
            # Compute rotated rectangle corners pivoting at bottom-right
            c0 = (dx, floor_y)
            c1 = (int(dx + math.sin(rad) * dh), int(floor_y - math.cos(rad) * dh))
            c2 = (int(c1[0] - math.cos(rad) * dw), int(c1[1] - math.sin(rad) * dw))
            c3 = (int(dx - math.cos(rad) * dw), int(floor_y - math.sin(rad) * dw))
            col = (250, 204, 72) if i == count - 1 else lerp_rgb((52, 62, 86), (110, 130, 175), i / 6.0)
            cv2.fillPoly(img, [np.array([c0, c1, c2, c3], dtype=np.int32)], col, cv2.LINE_AA)
            cv2.polylines(img, [np.array([c0, c1, c2, c3], dtype=np.int32)], True, (235, 242, 255), 2, cv2.LINE_AA)
        text_ops.append((cx, int(h * 0.32), g_label, "badge", (253, 224, 71), "center", 3))

    # =========================================================================
    # 21. BALANCE SCALE (Ornate Shaded Golden Balance Tipping with Glass Labels)
    # =========================================================================
    elif vtype == "balance_scale":
        piv_y = int(h * 0.50)
        tilt = lerp(-0.24, 0.28, ease_in_out_cubic(p))
        arm = int(265 * s)
        # Pillar
        cv2.line(img, (cx, floor_y), (cx, piv_y), (225, 195, 118), max(6, int(14 * s)), cv2.LINE_AA)
        _draw_rounded_rect_aa(img, cx - int(96 * s), floor_y - int(22 * s), cx + int(96 * s), floor_y + int(6 * s), int(10 * s), (225, 195, 118), 1.0)
        lx, ly = int(cx - math.cos(tilt) * arm), int(piv_y - math.sin(tilt) * arm)
        rx, ry = int(cx + math.cos(tilt) * arm), int(piv_y + math.sin(tilt) * arm)
        cv2.line(img, (lx, ly), (rx, ry), (250, 215, 110), max(5, int(10 * s)), cv2.LINE_AA)
        cv2.circle(img, (cx, piv_y), int(18 * s), (253, 224, 71), -1, cv2.LINE_AA)
        lbls = pills[:2] or ["ILLUSION", "VÉRITÉ"]
        for sx, sy, lbl, col in ((lx, ly, lbls[0], (239, 68, 68)), (rx, ry, lbls[1] if len(lbls) > 1 else "ACTION", (52, 211, 153))):
            pan_y = sy + int(120 * s)
            cv2.line(img, (sx, sy), (sx - int(54 * s), pan_y), (200, 210, 225), 2, cv2.LINE_AA)
            cv2.line(img, (sx, sy), (sx + int(54 * s), pan_y), (200, 210, 225), 2, cv2.LINE_AA)
            _draw_glow(img, sx, pan_y - int(20 * s), int(85 * s), col, 0.35)
            cv2.ellipse(img, (sx, pan_y), (int(78 * s), int(22 * s)), 0, 0, 180, col, -1, cv2.LINE_AA)
            text_ops.append((sx, pan_y - int(58 * s), lbl[:14], "pill", (255, 255, 255), "center", 2))

    # =========================================================================
    # 22. CHOICE PATHS (Character Facing Two Backlit Doors — Shadow vs Gold!)
    # =========================================================================
    elif vtype == "choice_paths":
        lbls = pills[:2] or ["RESTER", "AGIR"]
        dw, dh = int(185 * s), int(330 * s)
        d_top = floor_y - dh
        l_cx, r_cx = int(w * 0.25), int(w * 0.75)
        # Left shadowed door
        _draw_rounded_rect_aa(img, l_cx - dw // 2, d_top, l_cx + dw // 2, floor_y, int(20 * s), (36, 40, 52), 0.95, (110, 118, 138), 3)
        # Right radiant golden portal!
        _draw_glow(img, r_cx, d_top + dh // 2, int(215 * s), (253, 224, 71), 0.52 + 0.12 * math.sin(abs_t * 3.2))
        _draw_rounded_rect_aa(img, r_cx - dw // 2, d_top, r_cx + dw // 2, floor_y, int(20 * s), (252, 212, 82), 0.96, (255, 250, 210), 4)
        text_ops.append((l_cx, d_top - int(54 * s), lbls[0][:14], "pill", (185, 195, 215), "center", 2))
        text_ops.append((r_cx, d_top - int(54 * s), (lbls[1] if len(lbls) > 1 else "AGIR")[:14], "pill", (253, 224, 71), "center", 2))
        ch_x = int(lerp(cx, r_cx - int(80 * s), ease_out_cubic(p)))
        draw_studio_character(img, ch_x, floor_y, s * 1.05, abs_t, 1, "walk")

    # =========================================================================
    # 22b. ROBOT PERFECTION (@moralecachee mo_06: Square vs Round Robot Top-Down!)
    # =========================================================================
    elif vtype == "robot_perfection":
        stage_y = int(h * 0.43)
        # Clean top-down studio wood/tile room frame
        room_w, room_h = int(w * 0.78), int(h * 0.46)
        rx0, ry0 = cx - room_w // 2, stage_y - room_h // 2
        _draw_soft_shadow(img, cx, ry0 + room_h + int(12 * s), int(room_w * 0.46), int(22 * s), 0.35)
        room_bg = (212, 178, 134) if phase != "blocked" else (218, 222, 226)
        _draw_rounded_rect_aa(img, rx0, ry0, rx0 + room_w, ry0 + room_h, int(26 * s), room_bg, 0.96, (72, 62, 52), 4)
        # Tactile floor planks / tiles inside room
        plank_step = int(92 * s)
        for px in range(rx0 + plank_step, rx0 + room_w, plank_step):
            cv2.line(img, (px, ry0 + 4), (px, ry0 + room_h - 4), (165, 132, 92) if phase != "blocked" else (182, 186, 192), 2, cv2.LINE_AA)

        if phase == "round":
            # Round matte-black vacuum gliding effortlessly in smooth spiral circles
            ang = p * math.pi * 2.2
            rad_orbit = int(118 * s)
            rbx = int(cx + math.cos(ang) * rad_orbit)
            rby = int(stage_y + math.sin(ang) * rad_orbit * 0.75)
            # Swept circular trail rings
            for tr in (int(180 * s), int(140 * s), int(100 * s)):
                cv2.circle(img, (cx, stage_y), tr, (238, 222, 188), max(2, int(4 * s)), cv2.LINE_AA)
            _draw_soft_shadow(img, rbx, rby + int(10 * s), int(84 * s), int(78 * s), 0.35)
            cv2.circle(img, (rbx, rby), int(82 * s), (36, 40, 48), -1, cv2.LINE_AA)
            cv2.circle(img, (rbx, rby), int(82 * s), (82, 88, 102), 3, cv2.LINE_AA)
            cv2.circle(img, (rbx, rby - int(14 * s)), int(22 * s), (22, 24, 30), -1, cv2.LINE_AA)
            cv2.circle(img, (rbx, rby + int(22 * s)), int(16 * s), (52, 211, 153), max(3, int(4 * s)), cv2.LINE_AA)
        else:
            # Square glossy white robot (reaches corner cleanly OR gets wedged in corridor!)
            stuck = phase == "blocked"
            r_sz = int(152 * s)
            if stuck:
                wobble = math.sin(abs_t * 14.0) * 4.0
                rbx = cx + int(wobble * s)
                rby = stage_y
                # Corridor walls squeezing robot
                _draw_rounded_rect_aa(img, rx0, ry0, rx0 + int(155 * s), ry0 + room_h, 0, (130, 134, 142), 0.92)
                _draw_rounded_rect_aa(img, rx0 + room_w - int(155 * s), ry0, rx0 + room_w, ry0 + room_h, 0, (130, 134, 142), 0.92)
                # Red warning triangle above!
                tri = np.array([(cx, ry0 + int(36 * s)), (cx - int(44 * s), ry0 + int(112 * s)), (cx + int(44 * s), ry0 + int(112 * s))], dtype=np.int32)
                cv2.fillPoly(img, [tri], (244, 63, 94), cv2.LINE_AA)
                text_ops.append((cx, ry0 + int(62 * s), "!", "badge", (255, 255, 255), "center", 0))
                led_col = (244, 63, 94)
            else:
                rbx = int(lerp(cx, rx0 + r_sz // 2 + int(18 * s), ease_out_cubic(p)))
                rby = int(lerp(stage_y + int(70 * s), ry0 + r_sz // 2 + int(18 * s), ease_out_cubic(p)))
                led_col = (56, 189, 248)
            _draw_soft_shadow(img, rbx, rby + int(10 * s), r_sz // 2, r_sz // 2, 0.30)
            _draw_rounded_rect_aa(img, rbx - r_sz // 2, rby - r_sz // 2, rbx + r_sz // 2, rby + r_sz // 2, int(24 * s), (242, 244, 248), 1.0, (160, 168, 180), 3)
            cv2.circle(img, (rbx, rby - int(18 * s)), int(20 * s), (26, 28, 36), -1, cv2.LINE_AA)
            cv2.circle(img, (rbx, rby + int(24 * s)), int(16 * s), led_col, max(3, int(4 * s)), cv2.LINE_AA)

    # =========================================================================
    # 22c. BULLET WATER / NEON WALL (@jay.story15 mo_07: Neon Wall + STOP Sign!)
    # =========================================================================
    elif vtype == "bullet_water":
        if phase == "stop":
            # Giant glowing neon STOP octagon on dark synthwave stage!
            oct_cy = int(h * 0.50)
            oct_r = int(220 * s * (0.94 + 0.06 * math.sin(abs_t * 5.0)))
            _draw_glow(img, cx, oct_cy, int(300 * s), (244, 63, 158), 0.65)
            oct_pts = [
                (int(cx + math.cos(math.radians(22.5 + k * 45)) * oct_r), int(oct_cy + math.sin(math.radians(22.5 + k * 45)) * oct_r))
                for k in range(8)
            ]
            cv2.fillPoly(img, [np.array(oct_pts, dtype=np.int32)], (236, 72, 153), cv2.LINE_AA)
            cv2.polylines(img, [np.array(oct_pts, dtype=np.int32)], True, (255, 240, 250), max(5, int(10 * s)), cv2.LINE_AA)
            text_ops.append((cx, oct_cy - int(42 * s), "STOP", "big", (255, 255, 255), "center", 0))
        else:
            # Neon glowing brick barrier + luminous silhouette pushing against resistance!
            wx0, wy0 = int(w * 0.52), int(h * 0.28)
            wx1, wy1 = int(w * 0.88), floor_y
            _draw_glow(img, (wx0 + wx1) // 2, (wy0 + wy1) // 2, int(250 * s), (192, 38, 211), 0.45)
            _draw_rounded_rect_aa(img, wx0, wy0, wx1, wy1, int(8 * s), (26, 10, 48), 0.92, (236, 72, 153), max(3, int(6 * s)))
            row_h = int(46 * s)
            for r_i, by in enumerate(range(wy0 + row_h, wy1, row_h)):
                cv2.line(img, (wx0 + 4, by), (wx1 - 4, by), (168, 85, 247), 2, cv2.LINE_AA)
                off = int(38 * s) if r_i % 2 == 0 else 0
                for bx in range(wx0 + off + int(56 * s), wx1 - 8, int(92 * s)):
                    cv2.line(img, (bx, by - row_h), (bx, by), (168, 85, 247), 2, cv2.LINE_AA)
            ch_x = int(lerp(w * 0.24, wx0 - int(66 * s), ease_out_cubic(p)))
            _draw_glow(img, ch_x, floor_y - int(150 * s), int(145 * s), (139, 92, 246), 0.55)
            draw_studio_character(img, ch_x, floor_y, s * 1.15, abs_t, 1, "carrying", tint=(168, 120, 255), accent=(244, 63, 158))

    # =========================================================================
    # 23. BESPOKE AI VECTOR ILLUSTRATION SCENE ("ai_story_art" — ANY Custom Story!)
    # =========================================================================
    else:
        art_key = str(scene.get("_art_key") or "")
        art_entry = art_cache.get(art_key) if (art_cache and art_key) else None
        if visual_style == "paper_mono":
            accent_border = (217, 119, 6) if mood in ("warm", "gold") else ((220, 38, 38) if mood == "danger" else (24, 24, 29))
        elif visual_style == "neon_grid":
            accent_border = (244, 63, 158) if mood in ("danger", "warm") else (168, 85, 247)
        else:
            accent_border = (
                (253, 224, 71)
                if mood == "gold"
                else ((255, 75, 75) if mood == "danger" else ((251, 146, 60) if mood == "warm" else (56, 189, 248)))
            )

        if isinstance(art_entry, dict) and art_entry:
            # TRUE 30 FPS MULTI-LAYER TRANSPARENT 2D MOTION GRAPHICS ON OUR STUDIO STAGE!
            stage_cy = int(h * (0.50 if visual_style == "neon_grid" else 0.42))
            base_sz = float(min(w * 0.90, h * 0.48))
            intro = ease_out_cubic(clamp01(p / 0.22))
            if visual_style != "paper_mono":
                _draw_soft_shadow(img, cx, floor_y + int(6 * s), int(base_sz * 0.34 * (0.7 + 0.3 * intro)), int(20 * s), 0.40)
                _draw_glow(img, cx, stage_cy, int(base_sz * 0.52), accent_border, 0.30 + 0.08 * math.sin(abs_t * 2.5))
            else:
                _blend_ellipse(img, cx, floor_y + int(4 * s), int(base_sz * 0.28 * intro), int(12 * s), (195, 190, 180), 0.45)

            if "bg" in art_entry:
                bg_sz = base_sz * lerp(0.90, 1.06, p)
                bg_alpha = clamp01((0.76 + 0.20 * math.sin(abs_t * 2.2)) * intro)
                _composite_rgba_layer(img, art_entry["bg"], cx, stage_cy, bg_sz, dx=0.0, dy=0.0, alpha_mult=bg_alpha)

            if "subject" in art_entry:
                subj_sz = base_sz * lerp(0.94, 1.07, p) * lerp(0.90, 1.0, intro)
                subj_dy = lerp(38.0 * s, 0.0, intro) + math.sin(abs_t * 2.6) * 7.0 * s
                subj_dx = math.sin(abs_t * 1.35) * 5.5 * s
                subj_rot = math.sin(abs_t * 1.6) * 1.2
                _composite_rgba_layer(
                    img,
                    art_entry["subject"],
                    cx,
                    stage_cy,
                    subj_sz,
                    dx=subj_dx,
                    dy=subj_dy,
                    alpha_mult=intro,
                    angle_deg=subj_rot,
                )

            if "fx" in art_entry:
                fx_intro = ease_out_cubic(clamp01((p - 0.06) / 0.24))
                fx_sz = base_sz * (0.96 + 0.08 * math.sin(abs_t * 4.8)) * lerp(0.92, 1.06, p)
                fx_dy = -math.sin(p * math.pi) * 16.0 * s + math.cos(abs_t * 4.2) * 5.5 * s
                fx_dx = math.cos(abs_t * 2.4) * 5.0 * s
                fx_alpha = clamp01((0.72 + 0.28 * abs(math.sin(abs_t * 3.8))) * fx_intro)
                _composite_rgba_layer(img, art_entry["fx"], cx, stage_cy, fx_sz, dx=fx_dx, dy=fx_dy, alpha_mult=fx_alpha)

            pill_y0 = int(h * 0.115) if visual_style != "neon_grid" else (floor_y + int(30 * s))
        elif isinstance(art_entry, np.ndarray):
            # Fallback raster card (auto-crop bottom 10% to ensure zero free-API watermark!)
            card_w, card_h = int(w * 0.86), int(h * 0.46)
            cx0, cy0 = (w - card_w) // 2, int(h * (0.28 if visual_style == "neon_grid" else 0.19))
            _draw_soft_shadow(img, cx, cy0 + card_h + int(12 * s), int(card_w * 0.46), int(20 * s), 0.45)
            if visual_style != "paper_mono":
                _draw_glow(img, cx, cy0 + card_h // 2, int(card_w * 0.56), accent_border, 0.34)
            ah_full, aw = art_entry.shape[:2]
            ah = max(16, int(ah_full * 0.90))
            clean_art = art_entry[:ah, :, :3]
            zoom = lerp(1.03, 1.13, p)
            cover_scale = max(card_w / float(max(1, aw)), card_h / float(max(1, ah))) * zoom
            scaled_w = aw * cover_scale
            scaled_h = ah * cover_scale
            slack_x = max(0.0, scaled_w - card_w)
            slack_y = max(0.0, scaled_h - card_h)
            tx = -(slack_x * (0.35 + 0.30 * p))
            ty = -(slack_y * (0.46 + 0.08 * p))
            M = np.array([[cover_scale, 0.0, tx], [0.0, cover_scale, ty]], dtype=np.float32)
            resized = cv2.warpAffine(
                clean_art,
                M,
                (card_w, card_h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )
            mask = np.zeros((card_h, card_w), dtype=np.uint8)
            rr = int(38 * s)
            cv2.rectangle(mask, (rr, 0), (card_w - rr, card_h), 255, -1)
            cv2.rectangle(mask, (0, rr), (card_w, card_h - rr), 255, -1)
            for mcx, mcy in ((rr, rr), (card_w - rr, rr), (rr, card_h - rr), (card_w - rr, card_h - rr)):
                cv2.circle(mask, (mcx, mcy), rr, 255, -1, cv2.LINE_AA)
            roi = img[cy0 : cy0 + card_h, cx0 : cx0 + card_w]
            m3 = (mask.astype(np.float32) / 255.0)[:, :, None]
            roi[:] = (resized.astype(np.float32) * m3 + roi.astype(np.float32) * (1.0 - m3)).astype(np.uint8)
            _draw_rounded_rect_aa(img, cx0, cy0, cx0 + card_w, cy0 + card_h, rr, (0, 0, 0), 0.0, accent_border, max(3, int(4 * s)))
            pill_y0 = int(h * 0.105) if visual_style != "neon_grid" else (cy0 + card_h + int(30 * s))
        else:
            # Clean thematic fallback adapted to visual_style
            ch_tint = (28, 30, 38) if visual_style == "paper_mono" else ((168, 120, 255) if visual_style == "neon_grid" else (244, 245, 250))
            draw_studio_character(img, int(w * 0.30), floor_y, s * 1.12, abs_t, 1, "idle", tint=ch_tint, accent=accent_border)
            orb_x, orb_y = int(w * 0.68), int(h * 0.44)
            if visual_style != "paper_mono":
                _draw_glow(img, orb_x, orb_y, int(165 * s), accent_border, 0.45)
            for ri in range(3):
                rr_orb = int((64 + ri * 36 + 6 * math.sin(abs_t * 3.0 + ri)) * s)
                cv2.circle(img, (orb_x, orb_y), rr_orb, accent_border, max(2, int((4 - ri) * s)), cv2.LINE_AA)
            pill_y0 = int(h * 0.115) if visual_style != "neon_grid" else (floor_y + int(30 * s))

        # Sleek single concept badge
        if g_label and visual_style != "paper_mono":
            pill_w = int(min(w * 0.68, max(230 * s, (len(g_label) + 4) * 24 * s)))
            pill_h = int(54 * s)
            px0 = cx - pill_w // 2
            _draw_rounded_rect_aa(img, px0, pill_y0, px0 + pill_w, pill_y0 + pill_h, int(27 * s), (18, 22, 34), 0.86, accent_border, 2)
            text_ops.append((cx, pill_y0 + int(12 * s), g_label, "pill", accent_border, "center", 0))

    # =========================================================================
    # Sleek Bottom Smoked-Glass Band for @moralecachee captions (zero stage overlap!)
    # =========================================================================
    if visual_style == "morale_cachee" and active_caption.strip():
        band_y0 = int(h * 0.715)
        band_y1 = int(h * 0.885)
        bh_f = max(1, band_y1 - band_y0)
        roi_b = img[band_y0:band_y1, :]
        # Smooth bell-curve dark smoke alpha peaking behind text
        yy_b = np.linspace(0.0, math.pi, bh_f, dtype=np.float32)[:, None, None]
        smoke_a = np.clip(np.maximum(0.0, np.sin(yy_b)) ** 0.65 * 0.72, 0.0, 0.75)
        roi_b[:] = (roi_b.astype(np.float32) * (1.0 - smoke_a) + 8.0 * smoke_a).astype(np.uint8)

    # =========================================================================
    # Crisp Pillow Typography Pass (Adapted to morale_cachee / paper_mono / neon_grid)
    # =========================================================================
    pil_img = Image.fromarray(img)
    draw = ImageDraw.Draw(pil_img)

    # 1. Scene-specific labels & numbers
    for tx, ty, txt, fkey, col, align, stw in text_ops:
        fnt = fonts.get(fkey, fonts["sm"])
        bb = draw.textbbox((0, 0), txt, font=fnt)
        tw = bb[2] - bb[0]
        dx = tx - tw // 2 - bb[0] if align == "center" else (tx - tw - bb[0] if align == "right" else tx - bb[0])
        if visual_style == "paper_mono":
            ink_col = (24, 24, 29) if col == (255, 255, 255) else col
            draw.text((dx, ty), txt, font=fnt, fill=ink_col)
        else:
            if stw > 0:
                draw.text((dx, ty + 2), txt, font=fnt, fill=(0, 0, 0), stroke_width=stw, stroke_fill=(0, 0, 0))
            draw.text((dx, ty), txt, font=fnt, fill=col, stroke_width=stw, stroke_fill=(0, 0, 0) if stw > 0 else None)

    # 2. Pack-06 Trained Editorial Captions
    pil_img = _draw_morale_captions(
        pil_img=pil_img,
        w=w,
        h=h,
        text=active_caption,
        highlight_words=hi_words,
        font=fonts["caption"],
        s=s,
        visual_style=visual_style,
    )
    draw = ImageDraw.Draw(pil_img)

    # 3. Bottom-Center Subtle Watermark (@clip.rd54)
    if watermark:
        wbb = draw.textbbox((0, 0), watermark, font=fonts["wm"])
        wx = (w - (wbb[2] - wbb[0])) // 2 - wbb[0]
        wy = int(h * 0.918)
        if visual_style == "paper_mono":
            draw.text((wx, wy), watermark, font=fonts["wm"], fill=(68, 66, 62))
        else:
            draw.text((wx, wy), watermark, font=fonts["wm"], fill=(235, 240, 248), stroke_width=2, stroke_fill=(0, 0, 0))

    return np.asarray(pil_img)


def _draw_morale_captions(
    pil_img: Image.Image,
    w: int,
    h: int,
    text: str,
    highlight_words: List[str],
    font,
    s: float,
    visual_style: str = "morale_cachee",
) -> Image.Image:
    """
    Renders Pack-06 authentic captions:
    - morale_cachee (@moralecachee): BOLD ALL-CAPS WHITE + CORAL-RED (#FF4B4B) highlights inside bottom smoked band!
    - paper_mono (@moneyinmono): Crisp editorial charcoal ink (#18181D) + crimson/gold accent at bottom!
    - neon_grid (@jay.story15): Giant white-bloom glowing uppercase impact captions at top!
    """
    if not text.strip():
        return pil_img

    hi_set = {
        re_sub.lower()
        for hw in highlight_words
        for re_sub in [hw.strip(".,!?;:\"'«»()")]
        if len(re_sub) >= 3
    }
    raw_tokens = text.split()
    # Keep French spaced punctuation (! ? : ;) attached to the preceding word so it never orphans onto a new line!
    raw_words: List[str] = []
    for tok in raw_tokens:
        if raw_words and tok in ("!", "?", ":", ";", "…", "»"):
            raw_words[-1] = f"{raw_words[-1]} {tok}"
        else:
            raw_words.append(tok)
    use_upper = visual_style in ("morale_cachee", "neon_grid")
    words = [wd.upper() if use_upper else wd for wd in raw_words]

    draw = ImageDraw.Draw(pil_img)
    max_w = int(w * 0.86)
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
    lines = lines[:3]

    line_h = int(72 * s)
    space_w = int(16 * s)
    total_h = len(lines) * line_h

    if visual_style == "neon_grid":
        y = int(h * 0.13)
        # Optical neon white/magenta bloom pass behind text!
        glow_rgba = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow_rgba)
        cy = y
        for ln in lines:
            widths = [draw.textbbox((0, 0), wd, font=font)[2] - draw.textbbox((0, 0), wd, font=font)[0] for wd in ln]
            total_w = sum(widths) + space_w * max(0, len(ln) - 1)
            x = (w - total_w) // 2
            for idx, wd in enumerate(ln):
                clean = wd.strip(".,!?;:\"'«»()").lower()
                is_hi = clean in hi_set or any(len(hw) >= 4 and hw in clean for hw in hi_set)
                gcol = (244, 63, 158, 240) if is_hi else (235, 225, 255, 210)
                gdraw.text((x, cy), wd, font=font, fill=gcol)
                x += widths[idx] + space_w
            cy += line_h
        glow_rgba = glow_rgba.filter(ImageFilter.GaussianBlur(radius=max(6, int(14 * s))))
        pil_img = Image.alpha_composite(pil_img.convert("RGBA"), glow_rgba).convert("RGB")
        draw = ImageDraw.Draw(pil_img)
        for ln in lines:
            widths = [draw.textbbox((0, 0), wd, font=font)[2] - draw.textbbox((0, 0), wd, font=font)[0] for wd in ln]
            total_w = sum(widths) + space_w * max(0, len(ln) - 1)
            x = (w - total_w) // 2
            for idx, wd in enumerate(ln):
                clean = wd.strip(".,!?;:\"'«»()").lower()
                is_hi = clean in hi_set or any(len(hw) >= 4 and hw in clean for hw in hi_set)
                fill = (255, 130, 210) if is_hi else (255, 255, 255)
                draw.text((x, y), wd, font=font, fill=fill)
                x += widths[idx] + space_w
            y += line_h
        return pil_img

    # Bottom placement for morale_cachee & paper_mono (keeps 100% of central 2D stage crystal clear!)
    center_y = int(h * 0.80)
    y = center_y - total_h // 2

    if visual_style == "paper_mono":
        for ln in lines:
            widths = [draw.textbbox((0, 0), wd, font=font)[2] - draw.textbbox((0, 0), wd, font=font)[0] for wd in ln]
            total_w = sum(widths) + space_w * max(0, len(ln) - 1)
            x = (w - total_w) // 2
            for idx, wd in enumerate(ln):
                clean = wd.strip(".,!?;:\"'«»()").lower()
                is_hi = clean in hi_set or any(len(hw) >= 4 and hw in clean for hw in hi_set)
                fill = (210, 42, 42) if is_hi else (22, 22, 27)
                draw.text((x, y), wd, font=font, fill=fill)
                x += widths[idx] + space_w
            y += line_h
        return pil_img

    # Default morale_cachee: crisp ALL-CAPS white + signature @moralecachee coral-red (#FF4B4B) highlight!
    stw = max(2, int(4 * s))
    for ln in lines:
        widths = [draw.textbbox((0, 0), wd, font=font)[2] - draw.textbbox((0, 0), wd, font=font)[0] for wd in ln]
        total_w = sum(widths) + space_w * max(0, len(ln) - 1)
        x = (w - total_w) // 2
        for idx, wd in enumerate(ln):
            clean = wd.strip(".,!?;:\"'«»()").lower()
            is_hi = clean in hi_set or any(len(hw) >= 4 and hw in clean for hw in hi_set)
            fill = (255, 78, 72) if is_hi else (252, 252, 255)
            draw.text((x, y + int(3 * s)), wd, font=font, fill=(0, 0, 0), stroke_width=stw, stroke_fill=(0, 0, 0))
            draw.text((x, y), wd, font=font, fill=fill, stroke_width=stw, stroke_fill=(0, 0, 0))
            x += widths[idx] + space_w
        y += line_h
    return pil_img
