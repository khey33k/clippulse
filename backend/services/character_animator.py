import math
import os
import subprocess
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw

from services.editor import resolve_ffmpeg_bin


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        return (254, 44, 85)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (254, 44, 85)


def _draw_animated_actor(
    draw: ImageDraw.ImageDraw,
    cx: float,
    foot_y: float,
    scale: float,
    t_sec: float,
    action: str = "walk",  # walk | run | stand | talk | sneak | triumph
    facing: int = 1,
    accent: Tuple[int, int, int] = (37, 244, 238),
    coat_col: Tuple[int, int, int] = (232, 234, 244),
    is_shadow: bool = False,
) -> None:
    """
    Draws a crisp, expressive 2D illustrated character with animated legs, swinging arms,
    head tilt, blinking eyes, and subtle rim-light contour.
    """
    s = scale
    speed = 9.0 if action == "run" else (5.5 if action == "walk" else 2.8)
    phase = t_sec * speed

    leg_swing = (
        math.sin(phase) * 34 * s
        if action == "run"
        else (math.sin(phase) * 18 * s if action in ("walk", "sneak") else 0.0)
    )
    bob = (
        abs(math.cos(phase)) * (-12 * s)
        if action == "run"
        else (abs(math.cos(phase)) * (-5 * s) if action in ("walk", "sneak") else math.sin(t_sec * 2.5) * 3 * s)
    )
    crouch = 18 * s if action == "sneak" else 0.0

    hip_y = foot_y - 110 * s + bob + crouch
    shoulder_y = hip_y - 118 * s
    lean = (14 * s * facing) if action in ("run", "sneak") else 0.0

    body_dark = (14, 14, 20) if is_shadow else (22, 24, 34)
    torso_fill = (18, 18, 26) if is_shadow else coat_col
    outline_col = accent if is_shadow else (12, 12, 18)

    # Back & front animated legs
    leg_w = max(6, int(19 * s))
    draw.line(
        [(cx - 6 * s, hip_y), (cx - leg_swing, foot_y)],
        fill=(16, 16, 22),
        width=leg_w,
    )
    draw.line(
        [(cx + 6 * s, hip_y), (cx + leg_swing, foot_y)],
        fill=body_dark,
        width=leg_w,
    )

    # Back arm
    arm_w = max(5, int(15 * s))
    back_hand_x = cx + lean - leg_swing * 0.85
    back_hand_y = hip_y + 10 * s
    if action == "triumph":
        back_hand_x = cx - 58 * s
        back_hand_y = shoulder_y - 74 * s + math.sin(t_sec * 4) * 6 * s
    draw.line([(cx + lean, shoulder_y + 14 * s), (back_hand_x, back_hand_y)], fill=(28, 30, 42), width=arm_w)

    # Expressive tapered jacket / torso
    torso_pts = [
        (cx + lean - 42 * s, shoulder_y),
        (cx + lean + 42 * s, shoulder_y),
        (cx + 34 * s, hip_y + 10 * s),
        (cx - 34 * s, hip_y + 10 * s),
    ]
    draw.polygon(torso_pts, fill=torso_fill, outline=outline_col)
    # Stylish vertical lapel / collar highlight
    if not is_shadow:
        draw.line(
            [(cx + lean + 10 * s * facing, shoulder_y + 6 * s), (cx + 8 * s * facing, hip_y)],
            fill=accent,
            width=max(2, int(4 * s)),
        )

    # Front arm (gesturing when talking, raised in triumph, holding torch in clue)
    if action == "talk":
        gest = math.sin(t_sec * 6.5) * 18 * s
        fx = cx + lean + 56 * s * facing
        fy = shoulder_y + 44 * s + gest
    elif action == "triumph":
        fx = cx + 62 * s
        fy = shoulder_y - 82 * s + math.cos(t_sec * 4) * 6 * s
    else:
        fx = cx + lean + leg_swing * 0.95
        fy = hip_y + 12 * s
    draw.line([(cx + lean, shoulder_y + 16 * s), (fx, fy)], fill=torso_fill, width=arm_w)

    # Head with rim-light & expressive blinking eyes
    head_r = 40 * s
    hx = cx + lean + 4 * s * facing
    hy = shoulder_y - head_r - 8 * s
    # Subtle accent rim glow behind head
    draw.ellipse([hx - head_r - 3, hy - head_r - 3, hx + head_r + 3, hy + head_r + 3], fill=accent)
    draw.ellipse([hx - head_r, hy - head_r, hx + head_r, hy + head_r], fill=(16, 16, 24))

    # Eyes (blink smoothly every ~3.2s)
    blink = (t_sec % 3.2) > 3.06
    ex = hx + 16 * s * facing
    ey = hy - 3 * s
    if blink:
        draw.line([(ex - 8 * s, ey), (ex + 8 * s, ey)], fill=(255, 255, 255), width=max(2, int(3 * s)))
    else:
        er = max(3, int(6 * s))
        eye_col = (254, 44, 85) if is_shadow else (255, 255, 255)
        draw.ellipse([ex - er, ey - er, ex + er, ey + er], fill=eye_col)


def _draw_closeup_shock_face(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    t_sec: float,
    p: float,
    accent: Tuple[int, int, int],
    scale: float,
) -> None:
    cx, cy = w // 2, int(h * 0.50)
    # Dramatic radial speed lines (anime/thriller impact!)
    for i in range(32):
        ang = (i / 32.0) * math.tau + t_sec * 0.15
        r0 = (260 + 20 * math.sin(t_sec * 14 + i)) * scale
        r1 = 980 * scale
        col = accent if i % 4 == 0 else (75, 78, 98)
        draw.line(
            [(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0), (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)],
            fill=col,
            width=max(2, int((4 if i % 4 == 0 else 2) * scale)),
        )

    # Subtle thriller micro-shake on character close-up
    sx = int(math.sin(t_sec * 28.0) * 6 * scale)
    sy = int(math.cos(t_sec * 24.0) * 4 * scale)
    fcx, fcy = cx + sx, cy + sy

    # Shoulders
    draw.ellipse([fcx - int(240 * scale), fcy + int(120 * scale), fcx + int(240 * scale), fcy + int(420 * scale)], fill=(22, 24, 34), outline=accent, width=4)

    # Expressive dramatic close-up head
    hr = int(165 * scale)
    draw.ellipse([fcx - hr - 6, fcy - hr - 6, fcx + hr + 6, fcy + hr + 6], fill=accent)
    draw.ellipse([fcx - hr, fcy - hr, fcx + hr, fcy + hr], fill=(16, 16, 24))

    # Wide shocked expressive eyes (dilating pupils!)
    for side in (-1, 1):
        ex = fcx + int(side * 60 * scale)
        ey = fcy - int(18 * scale)
        erx, ery = int(34 * scale), int(40 * scale)
        draw.ellipse([ex - erx, ey - ery, ex + erx, ey + ery], fill=(255, 255, 255))
        pr = int((14 - 4 * p) * scale)
        draw.ellipse([ex - pr, ey - pr, ex + pr, ey + pr], fill=(12, 12, 18))
        # Sharp raised eyebrows
        draw.line(
            [(ex - int(32 * scale), ey - int(58 * scale)), (ex + int(32 * scale), ey - int((46 if side == -1 else 66) * scale))],
            fill=accent,
            width=max(4, int(9 * scale)),
        )

    # Animated sweat drop falling on temple
    drop_y = fcy - int(65 * scale) + int(((t_sec * 95) % 140) * scale)
    drop_x = fcx + int(118 * scale)
    draw.ellipse([drop_x - int(11 * scale), drop_y, drop_x + int(11 * scale), drop_y + int(28 * scale)], fill=(37, 244, 238))


def render_animated_character_scene(
    scene_type: str,
    accent_hex: str,
    duration_sec: float,
    out_mp4: Path,
    out_w: int = 1080,
    out_h: int = 1920,
) -> Path:
    """
    Renders a true 30fps 2D cinematic animated character scene (night chase, confrontation,
    mystery clue, vault heist, shock close-up, triumph finale) streamed directly to FFmpeg.
    Zero API limits, zero boring static text cards!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    fps = 30
    scale = out_w / 1080.0
    accent = _hex_to_rgb(accent_hex)
    n_frames = max(15, int(math.ceil(duration_sec * fps)))

    proc = subprocess.Popen(
        [
            ffmpeg_bin,
            "-y",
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
            "22",
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    assert proc.stdin is not None
    ground_y = int(out_h * 0.72)

    try:
        for fi in range(n_frames):
            t_sec = fi / fps
            p = fi / max(1, n_frames - 1)

            # Deep moody thriller gradient background
            img = Image.new("RGB", (out_w, out_h), (10, 11, 18))
            draw = ImageDraw.Draw(img)

            # Layered atmospheric sky glow
            for band in range(16):
                by0 = int((band / 16.0) * out_h)
                by1 = int(((band + 1) / 16.0) * out_h) + 1
                ratio = 1.0 - abs((band / 15.0) - 0.35) * 1.4
                ratio = max(0.0, ratio)
                col = (
                    int(10 + accent[0] * 0.16 * ratio),
                    int(11 + accent[1] * 0.16 * ratio),
                    int(20 + accent[2] * 0.22 * ratio),
                )
                draw.rectangle([0, by0, out_w, by1], fill=col)

            if scene_type == "shock_twist":
                _draw_closeup_shock_face(draw, out_w, out_h, t_sec, p, accent, scale)

            elif scene_type == "confrontation":
                # Overhead swinging spotlight cone
                sway = math.sin(t_sec * 1.8) * 60 * scale
                draw.polygon(
                    [(out_w // 2, 0), (int(out_w * 0.08 + sway), ground_y), (int(out_w * 0.92 + sway), ground_y)],
                    fill=(24, 26, 40),
                )
                draw.rectangle([0, ground_y, out_w, out_h], fill=(16, 17, 26))
                draw.line([(0, ground_y), (out_w, ground_y)], fill=accent, width=3)

                # Floating dust motes in spotlight
                for di in range(18):
                    dx = int((out_w * 0.2 + ((di * 79 + t_sec * 18) % (out_w * 0.6))))
                    dy = int((out_h * 0.25 + ((di * 113 + t_sec * 24) % (out_h * 0.45))))
                    draw.ellipse([dx - 3, dy - 3, dx + 3, dy + 3], fill=(220, 225, 240))

                # Hero talking on left vs shadowy rival on right
                _draw_animated_actor(draw, int(out_w * 0.31), ground_y, scale * 1.15, t_sec, action="talk", facing=1, accent=(37, 244, 238))
                _draw_animated_actor(draw, int(out_w * 0.70), ground_y, scale * 1.22, t_sec + 0.5, action="stand", facing=-1, accent=(254, 44, 85), is_shadow=True)

            elif scene_type == "vault_heist":
                # Dark vault background + sweeping security lasers
                draw.rectangle([0, ground_y, out_w, out_h], fill=(14, 15, 22))
                for li in range(5):
                    ly0 = int(out_h * (0.28 + li * 0.09))
                    ly1 = ly0 + int(math.sin(t_sec * 2.4 + li) * 90 * scale)
                    draw.line([(0, ly0), (out_w, ly1)], fill=(254, 44, 85), width=max(2, int(4 * scale)))

                # Glowing treasure / diamond pedestal on right
                px = int(out_w * 0.78)
                draw.rectangle([px - int(55 * scale), ground_y - int(115 * scale), px + int(55 * scale), ground_y], fill=(32, 36, 52), outline=(90, 96, 120), width=3)
                dy = ground_y - int((165 + math.sin(t_sec * 4.0) * 12) * scale)
                draw.polygon([(px, dy - int(36 * scale)), (px + int(32 * scale), dy), (px, dy + int(36 * scale)), (px - int(32 * scale), dy)], fill=(37, 244, 238), outline=(255, 255, 255))

                # Sneaking protagonist moving toward vault prize
                hero_x = _lerp(out_w * 0.22, out_w * 0.56, p)
                _draw_animated_actor(draw, hero_x, ground_y, scale * 1.1, t_sec, action="sneak", facing=1, accent=accent)

            elif scene_type == "mystery_clue":
                # Moonlit window + sweeping flashlight beam
                wx0, wy0, wx1, wy1 = int(out_w * 0.58), int(out_h * 0.24), int(out_w * 0.88), int(out_h * 0.48)
                draw.rectangle([wx0, wy0, wx1, wy1], fill=(26, 36, 58), outline=(72, 84, 110), width=4)
                draw.line([((wx0 + wx1) // 2, wy0), ((wx0 + wx1) // 2, wy1)], fill=(18, 22, 34), width=5)
                draw.line([(wx0, (wy0 + wy1) // 2), (wx1, (wy0 + wy1) // 2)], fill=(18, 22, 34), width=5)

                draw.rectangle([0, ground_y, out_w, out_h], fill=(16, 17, 25))

                # Character holding glowing flashlight beam sweeping across secret dossier
                hx = int(out_w * 0.30)
                beam_y = int(ground_y - (110 + math.sin(t_sec * 2.2) * 85) * scale)
                draw.polygon(
                    [(hx + int(45 * scale), ground_y - int(180 * scale)), (int(out_w * 0.92), beam_y - int(110 * scale)), (int(out_w * 0.92), beam_y + int(110 * scale))],
                    fill=(42, 52, 68),
                )
                # Glowing secret document floating on desk
                draw.rounded_rectangle([int(out_w * 0.64), ground_y - int(130 * scale), int(out_w * 0.86), ground_y - int(25 * scale)], radius=14, fill=(238, 232, 215), outline=accent, width=4)
                for row in range(3):
                    ry = ground_y - int((105 - row * 26) * scale)
                    draw.line([(int(out_w * 0.67), ry), (int(out_w * 0.83), ry)], fill=(40, 42, 55), width=5)

                _draw_animated_actor(draw, hx, ground_y, scale * 1.15, t_sec, action="talk", facing=1, accent=(37, 244, 238))

            elif scene_type == "triumph_finale":
                # Epic glowing moon / sun behind mountain peak
                sr = int(170 * scale)
                sx, sy = out_w // 2, int(out_h * 0.42)
                draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=accent)
                draw.polygon([(0, out_h), (int(out_w * 0.25), int(out_h * 0.62)), (int(out_w * 0.50), ground_y - int(20 * scale)), (int(out_w * 0.78), int(out_h * 0.65)), (out_w, out_h)], fill=(18, 19, 28))
                draw.rectangle([0, ground_y, out_w, out_h], fill=(14, 15, 22))

                # Rising golden embers
                for ei in range(22):
                    ex = int(((ei * 101 + math.sin(t_sec * 2 + ei) * 35) % out_w))
                    ey = int((out_h - ((t_sec * (70 + (ei % 4) * 25) + ei * 85) % out_h)))
                    draw.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill=(250, 204, 21))

                _draw_animated_actor(draw, out_w // 2, ground_y, scale * 1.25, t_sec, action="triumph", facing=1, accent=(250, 204, 21))

            else:
                # night_chase: Parallax scrolling neon city skyline + falling rain + running character!
                scroll = int(t_sec * 90 * scale)
                for bi in range(10):
                    bw = int((130 + (bi % 3) * 45) * scale)
                    bh = int((280 + (bi % 4) * 115) * scale)
                    bx = int(((bi * 165 * scale - scroll) % (out_w + 260 * scale)) - 130 * scale)
                    draw.rectangle([bx, ground_y - bh, bx + bw, ground_y], fill=(18, 20, 32), outline=(36, 40, 58), width=2)
                    # Lit neon windows
                    for wy in range(ground_y - bh + int(24 * scale), ground_y - int(30 * scale), int(38 * scale)):
                        for wx in range(bx + int(18 * scale), bx + bw - int(22 * scale), int(30 * scale)):
                            if (wx + wy + bi) % 3 == 0:
                                draw.rectangle([wx, wy, wx + int(12 * scale), wy + int(16 * scale)], fill=accent if (bi % 2 == 0) else (250, 204, 21))

                # Wet neon street reflection
                draw.rectangle([0, ground_y, out_w, out_h], fill=(12, 14, 22))
                draw.line([(0, ground_y), (out_w, ground_y)], fill=accent, width=4)

                # Falling diagonal rain streaks
                for ri in range(38):
                    rx = int(((ri * 83 + t_sec * 160) % out_w))
                    ry = int(((ri * 149 + t_sec * 780) % ground_y))
                    draw.line([(rx, ry), (rx - int(10 * scale), ry + int(28 * scale))], fill=(140, 170, 210), width=2)

                # Running protagonist + shadowy pursuer
                hero_x = _lerp(out_w * 0.42, out_w * 0.64, p)
                chaser_x = hero_x - int(260 * scale)
                _draw_animated_actor(draw, chaser_x, ground_y, scale * 1.05, t_sec + 0.4, action="run", facing=1, accent=(254, 44, 85), is_shadow=True)
                _draw_animated_actor(draw, hero_x, ground_y, scale * 1.15, t_sec, action="run", facing=1, accent=(37, 244, 238))

            proc.stdin.write(img.tobytes())
    finally:
        proc.stdin.close()

    stderr_txt = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(f"Erreur animation personnage : {stderr_txt[-350:]}")
    return out_mp4
