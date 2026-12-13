import math
import os
import random
import subprocess
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFilter

from services.editor import resolve_ffmpeg_bin


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * _clamp(t)


def _ease_in_out(t: float) -> float:
    t = _clamp(t)
    return t * t * (3.0 - 2.0 * t)


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        return (254, 44, 85)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (254, 44, 85)


def _mix_rgb(
    c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float
) -> Tuple[int, int, int]:
    t = _clamp(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _bezier_quad(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    steps: int = 8,
) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / float(steps)
        u = 1.0 - t
        x = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
        y = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def _make_vertical_gradient(
    w: int,
    h: int,
    stops: List[Tuple[float, Tuple[int, int, int]]],
) -> Image.Image:
    """Pixel-perfect smooth vertical gradient with zero banding or gap artifacts."""
    strip = Image.new("RGB", (1, h))
    px = strip.load()
    assert px is not None
    for y in range(h):
        u = y / float(max(1, h - 1))
        col = stops[-1][1]
        for idx in range(len(stops) - 1):
            u0, c0 = stops[idx]
            u1, c1 = stops[idx + 1]
            if u0 <= u <= u1:
                span = max(1e-6, u1 - u0)
                col = _mix_rgb(c0, c1, (u - u0) / span)
                break
        px[0, y] = col
    return strip.resize((w, h), Image.Resampling.NEAREST).convert("RGBA")


def _build_cinematic_backdrop(
    w: int,
    h: int,
    scene_type: str,
    accent: Tuple[int, int, int],
) -> Image.Image:
    """
    Pre-renders a cinema-grade multi-layer atmospheric backdrop ONCE per scene:
    - Silky pixel-perfect twilight/cyber-noir vertical gradient
    - Luminous moon/halo + soft Gaussian volumetric light pools & bokeh orbs
    - Multi-depth parallax architecture (far misty towers + mid detailed skyline w/ neon signs)
    - Textured dark wet asphalt floor with glowing horizon light spill
    """
    scale = w / 1080.0
    horizon_y = int(h * 0.72)

    # 1. Silky smooth multi-stop sky gradient (zero stripes!)
    if scene_type == "triumph_finale":
        stops = [
            (0.0, _mix_rgb((10, 12, 26), accent, 0.12)),
            (0.38, _mix_rgb((24, 20, 44), accent, 0.30)),
            (0.68, _mix_rgb((46, 26, 48), accent, 0.52)),
            (0.73, (12, 13, 22)),
            (1.0, (5, 6, 11)),
        ]
    elif scene_type == "shock_twist":
        stops = [
            (0.0, (7, 7, 14)),
            (0.45, _mix_rgb((22, 12, 26), accent, 0.32)),
            (1.0, (6, 6, 11)),
        ]
    else:
        stops = [
            (0.0, _mix_rgb((5, 7, 16), accent, 0.10)),
            (0.32, _mix_rgb((12, 16, 32), accent, 0.22)),
            (0.68, _mix_rgb((22, 26, 48), accent, 0.36)),
            (0.73, (10, 12, 20)),
            (1.0, (5, 6, 10)),
        ]
    base = _make_vertical_gradient(w, h, stops)

    # 2. Atmospheric stars & soft volumetric glow pools
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    rng = random.Random(hash(scene_type) & 0xFFFF)

    # Subtle starry twilight sky
    if scene_type != "shock_twist":
        sd = ImageDraw.Draw(base, "RGBA")
        for _ in range(42):
            sx = rng.randint(10, w - 10)
            sy = rng.randint(int(h * 0.04), int(h * 0.44))
            sr = max(1, int(rng.choice([1, 1, 2]) * scale))
            sa = rng.randint(45, 130)
            sd.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(225, 235, 255, sa))

    # Hero key-light halo behind center action
    cx, cy = int(w * 0.50), int(h * 0.46)
    r_big = int(460 * scale)
    gd.ellipse([cx - r_big, cy - r_big, cx + r_big, cy + r_big], fill=(*accent, 95))
    r_sec = int(310 * scale)
    sec_col = (37, 244, 238) if accent != (37, 244, 238) else (139, 92, 246)
    gd.ellipse(
        [int(w * 0.20) - r_sec, int(h * 0.26) - r_sec, int(w * 0.20) + r_sec, int(h * 0.26) + r_sec],
        fill=(*sec_col, 62),
    )

    # Warm/neon bokeh orbs
    for _ in range(20):
        bx = rng.randint(int(w * 0.04), int(w * 0.96))
        by = rng.randint(int(h * 0.14), int(h * 0.66))
        br = int(rng.randint(14, 50) * scale)
        bcol = accent if rng.random() > 0.48 else (255, 212, 128)
        gd.ellipse([bx - br, by - br, bx + br, by + br], fill=(*bcol, rng.randint(24, 68)))

    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(18, int(56 * scale))))
    base = Image.alpha_composite(base, glow)

    # Soft misty crescent moon in upper sky for night scenes
    if scene_type in ("night_chase", "mystery_clue", "vault_heist"):
        moon = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        md = ImageDraw.Draw(moon)
        mx, my = int(w * 0.78), int(h * 0.19)
        mr = int(60 * scale)
        md.ellipse([mx - mr * 2.2, my - mr * 2.2, mx + mr * 2.2, my + mr * 2.2], fill=(220, 236, 255, 42))
        moon = moon.filter(ImageFilter.GaussianBlur(radius=max(14, int(30 * scale))))
        # Crisp glowing crescent carved cleanly on its own layer
        disc = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dd = ImageDraw.Draw(disc)
        dd.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(242, 248, 255, 228))
        # Carve shadow crescent so sky shows smoothly through
        dd.ellipse(
            [mx - mr + int(28 * scale), my - mr - int(14 * scale), mx + mr + int(28 * scale), my + mr - int(14 * scale)],
            fill=(0, 0, 0, 0),
        )
        base = Image.alpha_composite(base, moon)
        base = Image.alpha_composite(base, disc)

    # 3. Far & Mid Depth Environment Layers (with cinema Depth-of-Field blur)
    if scene_type != "shock_twist":
        far = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        fd = ImageDraw.Draw(far)

        if scene_type == "triumph_finale":
            # Layered misty Alpine ridge (far + near peaks)
            far_pts = [
                (0, horizon_y),
                (int(w * 0.14), int(h * 0.54)),
                (int(w * 0.30), int(h * 0.62)),
                (int(w * 0.52), int(h * 0.47)),
                (int(w * 0.74), int(h * 0.59)),
                (w, int(h * 0.50)),
                (w, horizon_y),
            ]
            fd.polygon(far_pts, fill=(18, 20, 36, 195))
            near_pts = [
                (0, horizon_y),
                (int(w * 0.20), int(h * 0.61)),
                (int(w * 0.42), int(h * 0.66)),
                (int(w * 0.66), int(h * 0.58)),
                (int(w * 0.88), int(h * 0.65)),
                (w, int(h * 0.62)),
                (w, horizon_y),
            ]
            fd.polygon(near_pts, fill=(10, 12, 22, 235))
        else:
            # Far hazy skyscrapers
            x = -15
            while x < w + 30:
                bw = int(rng.randint(68, 130) * scale)
                bh = int(rng.randint(240, 520) * scale)
                fd.rectangle([x, horizon_y - bh, x + bw, horizon_y], fill=(16, 20, 36, 175))
                if rng.random() < 0.45:
                    # Rooftop antenna + red beacon
                    ax = x + bw // 2
                    fd.line([(ax, horizon_y - bh), (ax, horizon_y - bh - int(45 * scale))], fill=(40, 48, 72, 180), width=2)
                    fd.ellipse([ax - 3, horizon_y - bh - int(48 * scale), ax + 3, horizon_y - bh - int(42 * scale)], fill=(254, 44, 85, 220))
                x += bw + int(rng.randint(4, 18) * scale)

            # Midground darker detailed buildings with warm & neon windows + rooftop signage
            x = -20
            while x < w + 40:
                bw = int(rng.randint(90, 170) * scale)
                bh = int(rng.randint(150, 340) * scale)
                fd.rectangle([x, horizon_y - bh, x + bw, horizon_y], fill=(9, 11, 20, 238))
                # Rim edge highlight on building roof
                fd.line([(x, horizon_y - bh), (x + bw, horizon_y - bh)], fill=(*accent, 70), width=2)
                # Lit window grids
                for wy in range(horizon_y - bh + int(22 * scale), horizon_y - int(24 * scale), int(26 * scale)):
                    for wx in range(x + int(14 * scale), x + bw - int(18 * scale), int(22 * scale)):
                        if rng.random() < 0.28:
                            wcol = (255, 214, 135, 145) if rng.random() > 0.35 else (*accent, 135)
                            fd.rectangle([wx, wy, wx + int(10 * scale), wy + int(12 * scale)], fill=wcol)
                # Occasional glowing neon billboard bar
                if rng.random() < 0.25:
                    ny = horizon_y - bh + int(34 * scale)
                    fd.rounded_rectangle(
                        [x + int(10 * scale), ny, x + bw - int(10 * scale), ny + int(14 * scale)],
                        radius=4,
                        fill=(*accent, 165),
                    )
                x += bw + int(rng.randint(8, 28) * scale)

        far = far.filter(ImageFilter.GaussianBlur(radius=max(2, int(3.5 * scale))))
        base = Image.alpha_composite(base, far)

        # Atmospheric horizon mist band
        mist = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        md = ImageDraw.Draw(mist)
        md.ellipse(
            [-int(w * 0.15), horizon_y - int(110 * scale), int(w * 1.15), horizon_y + int(75 * scale)],
            fill=(*accent, 52),
        )
        mist = mist.filter(ImageFilter.GaussianBlur(radius=max(16, int(44 * scale))))
        base = Image.alpha_composite(base, mist)

        # 4. Crisp wet reflective asphalt floor below horizon
        fd_base = ImageDraw.Draw(base, "RGBA")
        fd_base.rectangle([0, horizon_y, w, h], fill=(7, 8, 14, 255))
        # Subtle perspective pavement sheen lines
        for row in range(1, 9):
            ry = horizon_y + int((row ** 1.65) * 14 * scale)
            if ry < h:
                alpha = max(6, 36 - row * 4)
                fd_base.line([(0, ry), (w, ry)], fill=(*accent, alpha), width=max(1, int(2 * scale)))
        # Center wet road reflection light pool
        road_glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rgd = ImageDraw.Draw(road_glow)
        rgd.ellipse(
            [int(w * 0.10), horizon_y - int(8 * scale), int(w * 0.90), horizon_y + int(220 * scale)],
            fill=(*accent, 42),
        )
        road_glow = road_glow.filter(ImageFilter.GaussianBlur(radius=max(14, int(36 * scale))))
        base = Image.alpha_composite(base, road_glow)

    return base


def _build_vignette_overlay(w: int, h: int) -> Image.Image:
    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    pad = int(min(w, h) * 0.07)
    vd.rectangle([0, 0, w, h], fill=(0, 0, 0, 128))
    vd.ellipse([-pad, int(h * 0.05), w + pad, int(h * 0.89)], fill=(0, 0, 0, 0))
    return vig.filter(ImageFilter.GaussianBlur(radius=max(32, w // 9)))


def _draw_tapered_limb(
    draw: ImageDraw.ImageDraw,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    w1: float,
    w2: float,
    fill: Tuple[int, int, int, int],
    rim: Tuple[int, int, int, int] = (255, 255, 255, 0),
) -> None:
    """Draws an anatomically tapered limb segment with rounded joints and crisp rim highlight."""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    dist = max(1e-4, math.hypot(dx, dy))
    nx = -dy / dist
    ny = dx / dist
    r1 = w1 * 0.5
    r2 = w2 * 0.5

    quad = [
        (p1[0] + nx * r1, p1[1] + ny * r1),
        (p2[0] + nx * r2, p2[1] + ny * r2),
        (p2[0] - nx * r2, p2[1] - ny * r2),
        (p1[0] - nx * r1, p1[1] - ny * r1),
    ]
    draw.polygon(quad, fill=fill)
    draw.ellipse([p1[0] - r1, p1[1] - r1, p1[0] + r1, p1[1] + r1], fill=fill)
    draw.ellipse([p2[0] - r2, p2[1] - r2, p2[0] + r2, p2[1] + r2], fill=fill)
    if rim[3] > 0:
        draw.line(
            [(p1[0] + nx * r1 * 0.82, p1[1] + ny * r1 * 0.82), (p2[0] + nx * r2 * 0.82, p2[1] + ny * r2 * 0.82)],
            fill=rim,
            width=max(2, int(min(w1, w2) * 0.14)),
        )


def _draw_pro_character(
    char_layer: Image.Image,
    bloom_layer: Image.Image,
    cx: float,
    foot_y: float,
    scale: float,
    t_sec: float,
    action: str = "walk",
    facing: int = 1,
    accent: Tuple[int, int, int] = (37, 244, 238),
    is_villain: bool = False,
    holding: str = "none",
) -> None:
    """
    Draws a high-craft cel-shaded graphic-novel / anime 2D character:
    - Anatomically tapered 2-joint legs & sneakers with white soles
    - Curved Bezier trench-coat / streetwear hoodie with multi-tone cel shading, lapels & flowing wind scarf
    - Sculpted jawline + ear + multi-layered hair with swept bangs & glossy rim highlight
    - Expressive blinking eyes (glowing crimson bloom for antagonist)
    - Dedicated neon rim-lighting drawn onto both crisp layer & soft bloom layer
    """
    draw = ImageDraw.Draw(char_layer, "RGBA")
    bdraw = ImageDraw.Draw(bloom_layer, "RGBA")
    s = scale
    f = float(facing)

    # Natural kinematics
    freq = 8.4 if action == "run" else (4.8 if action in ("walk", "sneak") else 2.2)
    ph = t_sec * freq

    bob = (
        abs(math.sin(ph)) * (-16 * s)
        if action == "run"
        else (abs(math.sin(ph)) * (-7 * s) if action in ("walk", "sneak") else math.sin(t_sec * 2.2) * 3.5 * s)
    )
    crouch = 28 * s if action == "sneak" else (12 * s if action == "run" else 0.0)
    lean = (26 * s * f) if action == "run" else ((20 * s * f) if action == "sneak" else (6 * s * f if action == "talk" else 0.0))

    # Ground contact shadow
    draw.ellipse([cx - 78 * s, foot_y - 11 * s, cx + 78 * s, foot_y + 15 * s], fill=(0, 0, 0, 175))

    hip_x = cx + lean * 0.25
    hip_y = foot_y - 172 * s + bob + crouch
    sh_x = cx + lean
    sh_y = hip_y - 138 * s

    # Cel-shaded color palette
    if is_villain:
        pants_back = (11, 12, 20, 255)
        pants_front = (19, 20, 32, 255)
        coat_base = (20, 21, 34, 255)
        coat_mid = (14, 15, 25, 255)
        coat_dark = (8, 9, 16, 255)
        inner_col = (44, 14, 24, 255)
        scarf_col = (190, 28, 62, 255)
        skin_lit = (42, 36, 48, 255)
        skin_shade = (22, 20, 30, 255)
        hair_col = (10, 10, 16, 255)
    else:
        pants_back = (18, 22, 36, 255)
        pants_front = (30, 36, 56, 255)
        coat_base = (232, 237, 248, 255)
        coat_mid = (196, 205, 224, 255)
        coat_dark = (142, 154, 180, 255)
        inner_col = (24, 28, 42, 255)
        scarf_col = (*accent, 255)
        skin_lit = (238, 198, 170, 255)
        skin_shade = (196, 152, 126, 255)
        hair_col = (18, 20, 32, 255)

    rim_col = (*accent, 235)
    rim_soft = (*accent, 110)

    # 1. Flowing scarf / coat tail behind character (dynamic wind wave!)
    wind1 = math.sin(t_sec * 7.2) * (18 * s if action == "run" else 8 * s)
    wind2 = math.cos(t_sec * 6.0) * (14 * s if action == "run" else 6 * s)
    scarf_tail = (
        _bezier_quad(
            (sh_x - 10 * s * f, sh_y + 10 * s),
            (sh_x - 75 * s * f, sh_y + 22 * s + wind1),
            (sh_x - 125 * s * f, sh_y + 42 * s + wind2),
            8,
        )
        + _bezier_quad(
            (sh_x - 125 * s * f, sh_y + 62 * s + wind2),
            (sh_x - 70 * s * f, sh_y + 46 * s + wind1),
            (sh_x - 8 * s * f, sh_y + 30 * s),
            8,
        )
    )
    draw.polygon(scarf_tail, fill=scarf_col)

    # 2. Articulated 2-joint legs (back leg then front leg)
    stride = 58 * s if action == "run" else (32 * s if action in ("walk", "sneak") else 6 * s)
    for is_front in (False, True):
        p_leg = ph if is_front else ph + math.pi
        ang = math.sin(p_leg)
        lift = max(0.0, math.cos(p_leg)) * (36 * s if action == "run" else (15 * s if action in ("walk", "sneak") else 0.0))

        ankle_x = cx + (ang * stride if action in ("run", "walk", "sneak") else (20 * s * f if is_front else -18 * s * f))
        ankle_y = foot_y - 8 * s - lift
        knee_x = (hip_x + ankle_x) * 0.5 + (28 * s * f if action in ("run", "sneak") else 10 * s * f) + ang * 10 * s
        knee_y = (hip_y + ankle_y) * 0.5 - (10 * s if lift > 0 else 0)

        col = pants_front if is_front else pants_back
        l_rim = rim_col if is_front else (255, 255, 255, 16)
        _draw_tapered_limb(draw, (hip_x, hip_y), (knee_x, knee_y), 32 * s, 24 * s, col, l_rim)
        _draw_tapered_limb(draw, (knee_x, knee_y), (ankle_x, ankle_y), 23 * s, 17 * s, col, l_rim)

        # Stylized sneaker + crisp white sole
        toe_x = ankle_x + 30 * s * f
        heel_x = ankle_x - 13 * s * f
        x0, x1 = min(heel_x, toe_x), max(heel_x, toe_x)
        draw.rounded_rectangle([x0, ankle_y - 10 * s, x1, ankle_y + 8 * s], radius=max(3, int(7 * s)), fill=(16, 18, 28, 255))
        draw.line([(x0 + 3 * s, ankle_y + 7 * s), (x1 - 3 * s, ankle_y + 7 * s)], fill=(235, 240, 250, 230) if not is_villain else (*accent, 180), width=max(2, int(4 * s)))

    # 3. Back arm (behind torso)
    arm_sw = -math.sin(ph) * (42 * s if action == "run" else 22 * s) if action in ("run", "walk", "sneak") else 0.0
    if action == "triumph":
        b_elb = (sh_x - 46 * s, sh_y - 20 * s)
        b_hand = (sh_x - 82 * s, sh_y - 102 * s + math.sin(t_sec * 4.2) * 7 * s)
    else:
        b_elb = (sh_x - 16 * s * f + arm_sw * 0.5, sh_y + 52 * s)
        b_hand = (sh_x - 8 * s * f + arm_sw, sh_y + 104 * s)
    _draw_tapered_limb(draw, (sh_x - 16 * s * f, sh_y + 16 * s), b_elb, 24 * s, 19 * s, coat_dark)
    _draw_tapered_limb(draw, b_elb, b_hand, 19 * s, 15 * s, coat_dark)

    # 4. Curved, sculpted trench-coat / hoodie silhouette (Bezier curves, NOT boxy trapezoids!)
    sway = math.sin(t_sec * 6.5) * (18 * s if action == "run" else 6 * s)
    trail = -36 * s * f if action == "run" else (-10 * s * f if action == "sneak" else 0.0)

    sh_l = (sh_x - 44 * s, sh_y + 14 * s)
    sh_r = (sh_x + 44 * s, sh_y + 14 * s)
    hem_l = (hip_x - 56 * s + trail + sway, hip_y + 68 * s)
    hem_r = (hip_x + 52 * s + trail * 0.4, hip_y + 62 * s)

    coat_poly = (
        _bezier_quad(sh_l, (sh_x, sh_y - 6 * s), sh_r, 8)
        + _bezier_quad(sh_r, (sh_x + 50 * s, (sh_y + hip_y) * 0.55), hem_r, 8)
        + _bezier_quad(hem_r, (hip_x + trail * 0.5, hip_y + 74 * s), hem_l, 8)
        + _bezier_quad(hem_l, (sh_x - 52 * s + trail * 0.4, (sh_y + hip_y) * 0.55), sh_l, 8)
    )
    draw.polygon(coat_poly, fill=coat_base)

    # Cel-shaded mid-shadow half on coat (back side away from light)
    if f > 0:
        shade_poly = (
            _bezier_quad(sh_l, (sh_x - 16 * s, sh_y - 2 * s), (sh_x + 4 * s, sh_y + 12 * s), 6)
            + [(hip_x - 4 * s + trail * 0.5, hip_y + 68 * s)]
            + _bezier_quad(hem_l, (sh_x - 52 * s + trail * 0.4, (sh_y + hip_y) * 0.55), sh_l, 6)
        )
        rim_curve = _bezier_quad(sh_r, (sh_x + 50 * s, (sh_y + hip_y) * 0.55), hem_r, 8)
    else:
        shade_poly = (
            _bezier_quad((sh_x - 4 * s, sh_y + 12 * s), (sh_x + 16 * s, sh_y - 2 * s), sh_r, 6)
            + _bezier_quad(sh_r, (sh_x + 50 * s, (sh_y + hip_y) * 0.55), hem_r, 6)
            + [(hip_x + 4 * s + trail * 0.5, hip_y + 68 * s)]
        )
        rim_curve = _bezier_quad(sh_l, (sh_x - 52 * s + trail * 0.4, (sh_y + hip_y) * 0.55), hem_l, 8)
    draw.polygon(shade_poly, fill=coat_mid)

    # Dark inner shirt V-opening + crisp jacket lapel fold
    lapel_x = sh_x + 14 * s * f
    draw.polygon(
        [(lapel_x - 18 * s, sh_y + 12 * s), (lapel_x + 18 * s, sh_y + 12 * s), (lapel_x + 4 * s * f, sh_y + 92 * s)],
        fill=inner_col,
    )
    # Crisp glowing rim highlight along front silhouette (drawn on crisp + bloom layers!)
    draw.line(rim_curve, fill=rim_col, width=max(2, int(4.5 * s)))
    bdraw.line(rim_curve, fill=rim_soft, width=max(5, int(11 * s)))

    # Sculpted neck collar / wrapped scarf
    draw.rounded_rectangle(
        [sh_x - 32 * s, sh_y - 12 * s, sh_x + 32 * s, sh_y + 20 * s],
        radius=max(4, int(12 * s)),
        fill=scarf_col,
    )

    # 5. Neck & Sculpted Anime / Graphic-Novel Head
    neck_x = sh_x + 5 * s * f
    neck_y = sh_y - 12 * s
    draw.rounded_rectangle([neck_x - 12 * s, neck_y - 24 * s, neck_x + 12 * s, neck_y + 6 * s], radius=4, fill=skin_shade)

    hx = neck_x + 5 * s * f
    hy = neck_y - 46 * s

    # Sculpted head with natural tapered chin (NOT a raw oval!)
    head_pts = (
        _bezier_quad((hx - 36 * s, hy - 14 * s), (hx, hy - 54 * s), (hx + 36 * s, hy - 14 * s), 8)
        + _bezier_quad((hx + 36 * s, hy - 14 * s), (hx + 38 * s, hy + 24 * s), (hx + 6 * s * f, hy + 46 * s), 8)
        + _bezier_quad((hx + 6 * s * f, hy + 46 * s), (hx - 34 * s, hy + 26 * s), (hx - 36 * s, hy - 14 * s), 8)
    )
    # Rim halo behind head
    rim_head = [(px + 4 * s * f, py - 1 * s) for (px, py) in head_pts]
    draw.polygon(rim_head, fill=rim_col)
    bdraw.polygon(rim_head, fill=rim_soft)
    draw.polygon(head_pts, fill=skin_lit)

    # Soft cel-shadow on back cheek + subtle ear silhouette
    sh_alpha = 95 if not is_villain else 160
    sh_col = (skin_shade[0], skin_shade[1], skin_shade[2], sh_alpha)
    if f > 0:
        draw.ellipse([hx - 38 * s, hy - 8 * s, hx - 22 * s, hy + 14 * s], fill=skin_shade)
        draw.polygon(
            [(hx - 35 * s, hy - 14 * s), (hx - 6 * s, hy - 14 * s), (hx - 10 * s, hy + 38 * s), (hx - 31 * s, hy + 18 * s)],
            fill=sh_col,
        )
    else:
        draw.ellipse([hx + 22 * s, hy - 8 * s, hx + 38 * s, hy + 14 * s], fill=skin_shade)
        draw.polygon(
            [(hx + 6 * s, hy - 14 * s), (hx + 35 * s, hy - 14 * s), (hx + 31 * s, hy + 18 * s), (hx + 10 * s, hy + 38 * s)],
            fill=sh_col,
        )

    # Stylized swept graphic-novel hair (or dramatic hood for villain)
    if is_villain:
        hood_pts = (
            _bezier_quad((hx - 46 * s, hy + 22 * s), (hx - 50 * s, hy - 56 * s), (hx, hy - 64 * s), 8)
            + _bezier_quad((hx, hy - 64 * s), (hx + 52 * s, hy - 54 * s), (hx + 48 * s, hy + 18 * s), 8)
            + [(hx + 32 * s * f, hy - 10 * s), (hx - 14 * s * f, hy - 18 * s), (hx - 36 * s * f, hy + 16 * s)]
        )
        draw.polygon(hood_pts, fill=(14, 15, 24, 255))
        draw.line(_bezier_quad((hx - 46 * s, hy - 22 * s), (hx, hy - 64 * s), (hx + 46 * s, hy - 22 * s), 8), fill=rim_col, width=max(2, int(3.5 * s)))
    else:
        hair_pts = (
            _bezier_quad((hx - 42 * s, hy + 12 * s), (hx - 48 * s, hy - 48 * s), (hx - 8 * s, hy - 60 * s), 8)
            + _bezier_quad((hx - 8 * s, hy - 60 * s), (hx + 34 * s, hy - 58 * s), (hx + 48 * s * f, hy - 12 * s), 8)
            + [
                (hx + 24 * s * f, hy - 4 * s),
                (hx + 10 * s * f, hy - 20 * s),
                (hx - 10 * s * f, hy - 6 * s),
                (hx - 24 * s * f, hy - 22 * s),
            ]
        )
        draw.polygon(hair_pts, fill=hair_col)
        # Specular rim highlight arc on hair crown
        crown = _bezier_quad((hx - 16 * s, hy - 56 * s), (hx + 16 * s, hy - 58 * s), (hx + 36 * s * f, hy - 34 * s), 6)
        draw.line(crown, fill=rim_col, width=max(2, int(3.5 * s)))

    # Expressive eye + brow + subtle specular catchlight
    ex = hx + 16 * s * f
    ey = hy + 2 * s
    blink = (t_sec % 3.2) > 3.07
    if blink:
        draw.line([(ex - 9 * s, ey + 1 * s), (ex + 9 * s, ey + 1 * s)], fill=(20, 22, 34, 255), width=max(2, int(3 * s)))
    else:
        if is_villain:
            # Piercing glowing crimson eye with bloom!
            draw.polygon(
                [(ex - 11 * s, ey - 3 * s), (ex + 11 * s, ey - 1 * s), (ex + 7 * s, ey + 5 * s), (ex - 8 * s, ey + 4 * s)],
                fill=(255, 65, 100, 255),
            )
            bdraw.ellipse([ex - 16 * s, ey - 12 * s, ex + 16 * s, ey + 12 * s], fill=(254, 44, 85, 195))
        else:
            draw.ellipse([ex - 9 * s, ey - 6 * s, ex + 9 * s, ey + 6 * s], fill=(252, 252, 255, 255))
            draw.ellipse([ex - 3 * s + 2 * s * f, ey - 4.5 * s, ex + 6 * s + 2 * s * f, ey + 4.5 * s], fill=(28, 44, 72, 255))
            draw.ellipse([ex - 1 * s + 2 * s * f, ey - 2.5 * s, ex + 4 * s + 2 * s * f, ey + 2.5 * s], fill=(10, 12, 18, 255))
            draw.ellipse([ex - 2 * s, ey - 4 * s, ex + 1 * s, ey - 1 * s], fill=(255, 255, 255, 255))
            # Crisp upper eyelid line
            draw.line([(ex - 10 * s, ey - 5 * s), (ex + 10 * s, ey - 4 * s)], fill=(14, 16, 26, 255), width=max(2, int(3 * s)))

    brow_tilt = 4.5 * s if is_villain else -2 * s
    draw.line(
        [(ex - 11 * s, ey - 13 * s - brow_tilt), (ex + 11 * s, ey - 13 * s + brow_tilt)],
        fill=(*accent, 235) if is_villain else hair_col,
        width=max(2, int(3.8 * s)),
    )

    # 6. Front arm (drawn over torso for real depth)
    if action == "talk":
        gest = math.sin(t_sec * 5.6) * 20 * s
        f_elb = (sh_x + 26 * s * f, sh_y + 56 * s)
        f_hand = (sh_x + 76 * s * f, sh_y + 32 * s + gest)
    elif action == "triumph":
        f_elb = (sh_x + 48 * s, sh_y - 22 * s)
        f_hand = (sh_x + 84 * s, sh_y - 106 * s + math.cos(t_sec * 4.2) * 7 * s)
    elif holding == "flashlight":
        f_elb = (sh_x + 28 * s * f, sh_y + 52 * s)
        f_hand = (sh_x + 80 * s * f, sh_y + 34 * s + math.sin(t_sec * 2.1) * 14 * s)
    else:
        f_elb = (sh_x + 12 * s * f - arm_sw * 0.5, sh_y + 56 * s)
        f_hand = (sh_x + 20 * s * f - arm_sw, sh_y + 106 * s)

    _draw_tapered_limb(draw, (sh_x + 16 * s * f, sh_y + 18 * s), f_elb, 25 * s, 20 * s, coat_base, rim_col)
    _draw_tapered_limb(draw, f_elb, f_hand, 20 * s, 16 * s, coat_base, rim_col)
    draw.ellipse([f_hand[0] - 10 * s, f_hand[1] - 10 * s, f_hand[0] + 10 * s, f_hand[1] + 10 * s], fill=skin_lit)


def _draw_cinematic_shock_portrait(
    char_layer: Image.Image,
    bloom_layer: Image.Image,
    w: int,
    h: int,
    t_sec: float,
    p: float,
    accent: Tuple[int, int, int],
    scale: float,
) -> None:
    draw = ImageDraw.Draw(char_layer, "RGBA")
    bdraw = ImageDraw.Draw(bloom_layer, "RGBA")
    cx, cy = w // 2, int(h * 0.48)

    # Dynamic manga/thriller speed rays (crisp + glowing accent rays)
    for i in range(48):
        ang = (i / 48.0) * math.tau + t_sec * 0.14
        r0 = (265 + 32 * math.sin(t_sec * 18 + i)) * scale
        r1 = 1120 * scale
        is_key = i % 4 == 0
        col = (*accent, 175) if is_key else (210, 220, 248, 56)
        p0 = (cx + math.cos(ang) * r0, cy + math.sin(ang) * r0)
        p1 = (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)
        draw.line([p0, p1], fill=col, width=max(2, int((5 if is_key else 2) * scale)))
        if is_key:
            bdraw.line([p0, p1], fill=(*accent, 95), width=max(6, int(12 * scale)))

    # Smooth zoom-in push + subtle thriller micro-tremor
    z = 1.0 + _ease_in_out(p) * 0.14
    sx = int(math.sin(t_sec * 25.0) * 5 * scale)
    sy = int(math.cos(t_sec * 21.0) * 3 * scale)
    fcx, fcy = cx + sx, cy + sy
    s = scale * z

    # Sculpted curved shoulders & layered jacket collar extending naturally to bottom of frame
    sh_pts = (
        [(fcx - 420 * s, h + 120)]
        + _bezier_quad((fcx - 360 * s, fcy + 520 * s), (fcx - 295 * s, fcy + 185 * s), (fcx - 135 * s, fcy + 165 * s), 8)
        + [(fcx + 135 * s, fcy + 165 * s)]
        + _bezier_quad((fcx + 135 * s, fcy + 165 * s), (fcx + 295 * s, fcy + 185 * s), (fcx + 360 * s, fcy + 520 * s), 8)
        + [(fcx + 420 * s, h + 120)]
    )
    draw.polygon(sh_pts, fill=(18, 21, 34, 255))
    draw.polygon(
        [(fcx - 108 * s, fcy + 165 * s), (fcx, fcy + 285 * s), (fcx + 108 * s, fcy + 165 * s)],
        fill=(*accent, 235),
    )

    # Neck with chin cast shadow
    draw.rectangle([fcx - 52 * s, fcy + 88 * s, fcx + 52 * s, fcy + 185 * s], fill=(186, 148, 124, 255))
    draw.ellipse([fcx - 58 * s, fcy + 78 * s, fcx + 58 * s, fcy + 150 * s], fill=(128, 96, 84, 215))

    # Sculpted graphic-novel jawline face
    face_pts = (
        _bezier_quad((fcx - 144 * s, fcy - 30 * s), (fcx, fcy - 210 * s), (fcx + 144 * s, fcy - 30 * s), 10)
        + _bezier_quad((fcx + 144 * s, fcy - 30 * s), (fcx + 138 * s, fcy + 125 * s), (fcx, fcy + 178 * s), 10)
        + _bezier_quad((fcx, fcy + 178 * s), (fcx - 138 * s, fcy + 125 * s), (fcx - 144 * s, fcy - 30 * s), 10)
    )
    rim_face = [(px + 9 * s, py - 2 * s) for (px, py) in face_pts]
    draw.polygon(rim_face, fill=(*accent, 240))
    bdraw.polygon(rim_face, fill=(*accent, 140))
    draw.polygon(face_pts, fill=(234, 194, 166, 255))

    # Dramatic thriller half-shadow across left half of face
    shadow_pts = (
        [(fcx, fcy - 180 * s), (fcx - 8 * s, fcy - 20 * s), (fcx + 4 * s, fcy + 178 * s)]
        + _bezier_quad((fcx, fcy + 178 * s), (fcx - 138 * s, fcy + 125 * s), (fcx - 144 * s, fcy - 30 * s), 8)
        + _bezier_quad((fcx - 144 * s, fcy - 30 * s), (fcx - 80 * s, fcy - 155 * s), (fcx, fcy - 180 * s), 8)
    )
    draw.polygon(shadow_pts, fill=(144, 108, 96, 175))

    # Subtle nose bridge shadow
    draw.polygon([(fcx, fcy - 6 * s), (fcx - 16 * s, fcy + 48 * s), (fcx + 6 * s, fcy + 46 * s)], fill=(156, 118, 98, 170))

    # Layered swept anime hair with bangs + crown rim highlight
    hair = (
        _bezier_quad((fcx - 158 * s, fcy - 12 * s), (fcx - 168 * s, fcy - 175 * s), (fcx - 42 * s, fcy - 216 * s), 8)
        + _bezier_quad((fcx - 42 * s, fcy - 216 * s), (fcx + 92 * s, fcy - 210 * s), (fcx + 162 * s, fcy - 45 * s), 8)
        + [
            (fcx + 152 * s, fcy + 12 * s),
            (fcx + 115 * s, fcy - 68 * s),
            (fcx + 76 * s, fcy - 32 * s),
            (fcx + 48 * s, fcy - 86 * s),
            (fcx + 4 * s, fcy - 38 * s),
            (fcx - 36 * s, fcy - 92 * s),
            (fcx - 84 * s, fcy - 44 * s),
            (fcx - 126 * s, fcy - 78 * s),
        ]
    )
    draw.polygon(hair, fill=(14, 16, 26, 255))
    draw.line(
        _bezier_quad((fcx - 42 * s, fcy - 212 * s), (fcx + 68 * s, fcy - 204 * s), (fcx + 148 * s, fcy - 85 * s), 8),
        fill=(*accent, 230),
        width=max(3, int(6 * s)),
    )

    # Expressive wide anime eyes with layered iris, shrinking shock pupil & dual catchlights
    for side in (-1, 1):
        ex = fcx + side * 56 * s
        ey = fcy - 6 * s
        # Sclera
        draw.ellipse([ex - 35 * s, ey - 25 * s, ex + 35 * s, ey + 25 * s], fill=(252, 253, 255, 255))
        # Upper lash shadow inside eye
        draw.pieslice([ex - 35 * s, ey - 25 * s, ex + 35 * s, ey + 25 * s], start=190, end=350, fill=(215, 222, 238, 160))
        # Layered iris + shrinking pupil
        ir = 16 * s
        draw.ellipse([ex - ir, ey - ir, ex + ir, ey + ir], fill=(42, 68, 108, 255))
        draw.ellipse([ex - ir * 0.72, ey - ir * 0.72, ex + ir * 0.72, ey + ir * 0.72], fill=(64, 112, 168, 255))
        pr = (8.8 - 3.4 * p) * s
        draw.ellipse([ex - pr, ey - pr, ex + pr, ey + pr], fill=(8, 10, 18, 255))
        # Dual white specular catchlights
        draw.ellipse([ex - 9 * s, ey - 10 * s, ex - 2 * s, ey - 3 * s], fill=(255, 255, 255, 255))
        draw.ellipse([ex + 4 * s, ey + 4 * s, ex + 8 * s, ey + 8 * s], fill=(255, 255, 255, 210))
        # Bold curved upper eyelash + subtle lower lid
        draw.arc([ex - 37 * s, ey - 27 * s, ex + 37 * s, ey + 27 * s], start=195, end=345, fill=(12, 14, 22, 255), width=max(4, int(7 * s)))
        # Shocked arched eyebrow
        draw.line(
            [(ex - 36 * s, ey - 42 * s), (ex + 34 * s, ey - (54 if side == -1 else 36) * s)],
            fill=(14, 16, 26, 255),
            width=max(5, int(9 * s)),
        )

    # Tense expression mouth
    draw.arc([fcx - 28 * s, fcy + 78 * s, fcx + 28 * s, fcy + 114 * s], start=195, end=345, fill=(68, 38, 42, 255), width=max(3, int(6 * s)))

    # Animated glowing cyan sweat drop
    dy = fcy - 44 * s + ((t_sec * 115) % 135) * s
    dx = fcx + 114 * s
    draw.polygon([(dx, dy - 18 * s), (dx - 11 * s, dy + 8 * s), (dx + 11 * s, dy + 8 * s)], fill=(37, 244, 238, 235))
    draw.ellipse([dx - 11 * s, dy - 2 * s, dx + 11 * s, dy + 18 * s], fill=(37, 244, 238, 235))
    bdraw.ellipse([dx - 14 * s, dy - 6 * s, dx + 14 * s, dy + 22 * s], fill=(37, 244, 238, 120))


def _composite_wet_reflection(
    frame: Image.Image,
    char_layer: Image.Image,
    ground_y: int,
    scale: float,
) -> Image.Image:
    """
    Creates a realistic cinema wet-asphalt reflection of the characters below ground_y:
    crops characters above ground_y, flips vertically, squashes to perspective,
    softens with light blur, and composites with low alpha!
    """
    w, h = frame.size
    crop_h = min(ground_y, int(440 * scale))
    if crop_h < 40 or ground_y >= h - 20:
        return frame
    refl_h = min(h - ground_y, int(175 * scale))
    slice_img = char_layer.crop((0, ground_y - crop_h, w, ground_y))
    refl = slice_img.transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize(
        (w, refl_h), Image.Resampling.BILINEAR
    )
    # Soft water-surface blur + fade alpha to ~24%
    refl = refl.filter(ImageFilter.GaussianBlur(radius=max(2, int(3.5 * scale))))
    r, g, b, a = refl.split()
    a = a.point(lambda v: int(v * 0.24))
    refl = Image.merge("RGBA", (r, g, b, a))

    refl_full = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    refl_full.paste(refl, (0, ground_y))
    return Image.alpha_composite(frame, refl_full)


def _apply_fast_bloom(frame: Image.Image, bloom_layer: Image.Image) -> Image.Image:
    """Fast 1/4-res Deep-Glow cinema bloom composite (~2ms/frame)."""
    w, h = frame.size
    small = bloom_layer.resize((max(1, w // 4), max(1, h // 4)), Image.Resampling.BILINEAR)
    blurred = small.filter(ImageFilter.GaussianBlur(radius=9))
    glow = blurred.resize((w, h), Image.Resampling.BILINEAR)
    return Image.alpha_composite(frame, glow)


def render_animated_character_scene(
    scene_type: str,
    accent_hex: str,
    duration_sec: float,
    out_mp4: Path,
    out_w: int = 1080,
    out_h: int = 1920,
) -> Path:
    """
    Renders a studio-grade 30fps graphic-novel / anime-noir 2D animated character scene:
    - Pixel-perfect smooth multi-stop atmospheric backdrop + moon + blurred DoF skyline
    - Sculpted curved cel-shaded characters with wind-animated scarves, tapered limbs & blinking eyes
    - Real mirrored wet-asphalt character reflections & drifting atmospheric fog
    - Fast 1/4-res Deep-Glow bloom pass on neon lights, eyes, lasers & rim highlights
    - Smooth live camera push-in zoom + cinema vignette + fade transitions
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    fps = 30
    scale = out_w / 1080.0
    accent = _hex_to_rgb(accent_hex)
    n_frames = max(15, int(math.ceil(duration_sec * fps)))

    # Pre-compute rich static atmospheric layers ONCE per scene
    backdrop = _build_cinematic_backdrop(out_w, out_h, scene_type, accent)
    vignette = _build_vignette_overlay(out_w, out_h)
    ground_y = int(out_h * 0.72)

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
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    assert proc.stdin is not None

    try:
        for fi in range(n_frames):
            t_sec = fi / fps
            p = fi / max(1, n_frames - 1)
            ep = _ease_in_out(p)

            frame = backdrop.copy()
            env_layer = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
            char_layer = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
            bloom_layer = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))

            ed = ImageDraw.Draw(env_layer, "RGBA")
            bd = ImageDraw.Draw(bloom_layer, "RGBA")

            if scene_type == "shock_twist":
                _draw_cinematic_shock_portrait(char_layer, bloom_layer, out_w, out_h, t_sec, p, accent, scale)

            elif scene_type == "confrontation":
                # Volumetric swinging overhead spotlight cone + floor light pool
                sway = math.sin(t_sec * 1.45) * 60 * scale
                cone = [(out_w // 2, 0), (int(out_w * 0.04 + sway), ground_y + 25), (int(out_w * 0.96 + sway), ground_y + 25)]
                ed.polygon(cone, fill=(*accent, 26))
                ed.polygon(
                    [(out_w // 2, 0), (int(out_w * 0.22 + sway * 0.8), ground_y + 15), (int(out_w * 0.78 + sway * 0.8), ground_y + 15)],
                    fill=(255, 255, 255, 22),
                )
                bd.ellipse(
                    [int(out_w * 0.16 + sway * 0.6), ground_y - int(28 * scale), int(out_w * 0.84 + sway * 0.6), ground_y + int(68 * scale)],
                    fill=(*accent, 75),
                )
                # Floating dust motes illuminated in spotlight
                for di in range(28):
                    dx = int(out_w * 0.14 + ((di * 79 + t_sec * 18) % (out_w * 0.72)))
                    dy = int(out_h * 0.18 + ((di * 113 + t_sec * 24) % (out_h * 0.52)))
                    r = int((2 + (di % 3)) * scale)
                    ed.ellipse([dx - r, dy - r, dx + r, dy + r], fill=(255, 245, 220, 140))

                _draw_pro_character(char_layer, bloom_layer, int(out_w * 0.29), ground_y, scale * 1.12, t_sec, action="talk", facing=1, accent=(37, 244, 238), is_villain=False)
                _draw_pro_character(char_layer, bloom_layer, int(out_w * 0.72), ground_y, scale * 1.18, t_sec + 0.7, action="stand", facing=-1, accent=(254, 44, 85), is_villain=True)

            elif scene_type == "vault_heist":
                # Sweeping glowing security laser grid
                for li in range(5):
                    ly0 = int(out_h * (0.27 + li * 0.088))
                    ly1 = ly0 + int(math.sin(t_sec * 2.1 + li * 1.1) * 98 * scale)
                    bd.line([(0, ly0), (out_w, ly1)], fill=(254, 44, 85, 145), width=max(8, int(18 * scale)))
                    ed.line([(0, ly0), (out_w, ly1)], fill=(255, 185, 195, 245), width=max(2, int(3.5 * scale)))

                # Vault pedestal + glowing levitating diamond
                px = int(out_w * 0.78)
                ed.rounded_rectangle(
                    [px - int(60 * scale), ground_y - int(130 * scale), px + int(60 * scale), ground_y],
                    radius=16,
                    fill=(20, 24, 38, 255),
                    outline=(90, 105, 140, 255),
                    width=3,
                )
                dy = ground_y - int((185 + math.sin(t_sec * 3.8) * 14) * scale)
                bd.ellipse([px - int(72 * scale), dy - int(72 * scale), px + int(72 * scale), dy + int(72 * scale)], fill=(37, 244, 238, 155))
                ed.polygon(
                    [(px, dy - int(44 * scale)), (px + int(36 * scale), dy), (px, dy + int(44 * scale)), (px - int(36 * scale), dy)],
                    fill=(140, 252, 250, 250),
                    outline=(255, 255, 255, 255),
                )

                hero_x = _lerp(out_w * 0.22, out_w * 0.55, ep)
                _draw_pro_character(char_layer, bloom_layer, hero_x, ground_y, scale * 1.08, t_sec, action="sneak", facing=1, accent=(37, 244, 238))

            elif scene_type == "mystery_clue":
                hx = int(out_w * 0.26)
                beam_y = int(ground_y - (135 + math.sin(t_sec * 2.1) * 95) * scale)
                cone = [
                    (hx + int(82 * scale), ground_y - int(248 * scale)),
                    (int(out_w * 0.99), beam_y - int(135 * scale)),
                    (int(out_w * 0.99), beam_y + int(135 * scale)),
                ]
                ed.polygon(cone, fill=(255, 245, 200, 44))
                bd.polygon(cone, fill=(255, 235, 175, 58))

                # Glowing secret evidence board / dossier
                dx0, dy0 = int(out_w * 0.62), ground_y - int(228 * scale)
                dx1, dy1 = int(out_w * 0.90), ground_y - int(52 * scale)
                ed.rounded_rectangle([dx0, dy0, dx1, dy1], radius=18, fill=(242, 236, 222, 248), outline=(*accent, 235), width=4)
                ed.rounded_rectangle([dx0 + int(18 * scale), dy0 + int(18 * scale), dx0 + int(134 * scale), dy0 + int(52 * scale)], radius=8, fill=(224, 42, 56, 245))
                for row in range(4):
                    ry = dy0 + int((78 + row * 24) * scale)
                    ed.line([(dx0 + int(20 * scale), ry), (dx1 - int(22 * scale), ry)], fill=(45, 48, 62, 220), width=max(3, int(6 * scale)))

                _draw_pro_character(char_layer, bloom_layer, hx, ground_y, scale * 1.14, t_sec, action="stand", facing=1, accent=(37, 244, 238), holding="flashlight")

            elif scene_type == "triumph_finale":
                # Epic glowing sunset eclipse behind hero
                sr = int(192 * scale)
                sx, sy = out_w // 2, int(out_h * 0.42)
                bd.ellipse([sx - sr - int(45 * scale), sy - sr - int(45 * scale), sx + sr + int(45 * scale), sy + sr + int(45 * scale)], fill=(*accent, 145))
                ed.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(*accent, 235))
                ed.ellipse([sx - int(sr * 0.86), sy - int(sr * 0.86), sx + int(sr * 0.86), sy + int(sr * 0.86)], fill=(255, 232, 168, 220))
                # Rising glowing golden embers
                for ei in range(34):
                    ex = int(((ei * 97 + math.sin(t_sec * 1.9 + ei) * 44) % out_w))
                    ey = int((out_h - ((t_sec * (70 + (ei % 4) * 28) + ei * 77) % out_h)))
                    er = int((2.5 + (ei % 3) * 1.4) * scale)
                    ed.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(255, 224, 110, 230))
                    bd.ellipse([ex - er * 2, ey - er * 2, ex + er * 2, ey + er * 2], fill=(255, 190, 60, 120))

                _draw_pro_character(char_layer, bloom_layer, out_w // 2, ground_y, scale * 1.20, t_sec, action="triumph", facing=1, accent=(250, 204, 21))

            else:
                # night_chase: Parallax scrolling street lamps + volumetric lamp cones + neon rain + pursuit!
                scroll = int(t_sec * 145 * scale)
                for li in range(3):
                    lx = int(((li * 460 * scale - scroll) % (out_w + 300 * scale)) - 150 * scale)
                    top_y = ground_y - int(430 * scale)
                    ed.line([(lx, top_y), (lx, ground_y)], fill=(26, 30, 44, 255), width=max(4, int(9 * scale)))
                    # Lamp head + glowing halo
                    ed.ellipse([lx - int(16 * scale), top_y - int(10 * scale), lx + int(16 * scale), top_y + int(10 * scale)], fill=(255, 240, 205, 245))
                    bd.ellipse([lx - int(48 * scale), top_y - int(36 * scale), lx + int(48 * scale), top_y + int(36 * scale)], fill=(*accent, 140))
                    ed.polygon([(lx, top_y + int(6 * scale)), (lx - int(125 * scale), ground_y), (lx + int(125 * scale), ground_y)], fill=(*accent, 24))

                # Diagonal rain streaks + puddle splash rings
                for ri in range(54):
                    rx = int(((ri * 83 + t_sec * 230) % out_w))
                    ry = int(((ri * 149 + t_sec * 980) % (ground_y + 90)))
                    ed.line([(rx, ry), (rx - int(12 * scale), ry + int(36 * scale))], fill=(195, 222, 252, 125), width=2)

                hero_x = _lerp(out_w * 0.44, out_w * 0.66, ep)
                chaser_x = hero_x - int(275 * scale)
                _draw_pro_character(char_layer, bloom_layer, chaser_x, ground_y, scale * 1.02, t_sec + 0.35, action="run", facing=1, accent=(254, 44, 85), is_villain=True)
                _draw_pro_character(char_layer, bloom_layer, hero_x, ground_y, scale * 1.14, t_sec, action="run", facing=1, accent=(37, 244, 238), is_villain=False)

            # Composite environment + real wet-asphalt reflection + crisp characters + cinema bloom!
            frame = Image.alpha_composite(frame, env_layer)
            if scene_type != "shock_twist":
                frame = _composite_wet_reflection(frame, char_layer, ground_y, scale)
            frame = Image.alpha_composite(frame, char_layer)
            frame = _apply_fast_bloom(frame, bloom_layer)

            # Smooth live cinema camera push-in (1.00 -> 1.06) for organic motion!
            if scene_type != "shock_twist":
                zoom = 1.0 + ep * 0.055
                cw = int(out_w / zoom)
                ch = int(out_h / zoom)
                x0 = (out_w - cw) // 2
                y0 = int((out_h - ch) * 0.45)
                frame = frame.crop((x0, y0, x0 + cw, y0 + ch)).resize((out_w, out_h), Image.Resampling.BILINEAR)

            frame = Image.alpha_composite(frame, vignette)

            # Smooth cinematic fade-in / fade-out (0.2s)
            if t_sec < 0.2:
                alpha_black = int((1.0 - t_sec / 0.2) * 200)
                fade_ov = Image.new("RGBA", (out_w, out_h), (0, 0, 0, alpha_black))
                frame = Image.alpha_composite(frame, fade_ov)
            elif t_sec > duration_sec - 0.18:
                alpha_black = int(((t_sec - (duration_sec - 0.18)) / 0.18) * 185)
                fade_ov = Image.new("RGBA", (out_w, out_h), (0, 0, 0, min(225, max(0, alpha_black))))
                frame = Image.alpha_composite(frame, fade_ov)

            proc.stdin.write(frame.convert("RGB").tobytes())
    except Exception:
        proc.kill()
        proc.wait()
        raise
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass

    try:
        rc = proc.wait(timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise RuntimeError("Timeout pendant l'encodage de l'animation personnage.")
    stderr_txt = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    if rc != 0:
        raise RuntimeError(f"Erreur animation personnage pro : {stderr_txt[-350:]}")
    return out_mp4
