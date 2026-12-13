import io
import json
import os
import re
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import qrcode
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from services.editor import _find_bold_font_path, _wrap_text_lines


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


def generate_clip_cover_jpg(
    thumb_path: Optional[Path],
    title: str,
    hook_text: str,
    watermark_text: str,
    out_jpg: Path,
) -> Path:
    """
    Renders a clean, scroll-stopping 1080x1920 TikTok Profile Cover image so the user's
    @clip.rd profile grid looks cohesive and ultra-pro!
    """
    w, h = 1080, 1920
    if thumb_path and thumb_path.exists():
        with Image.open(thumb_path) as raw:
            im = raw.convert("RGB")
            # Fill 1080x1920 maintaining aspect ratio
            scale = max(w / im.width, h / im.height)
            nw, nh = int(im.width * scale), int(im.height * scale)
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            x0 = (nw - w) // 2
            y0 = (nh - h) // 2
            base = im.crop((x0, y0, x0 + w, y0 + h)).convert("RGBA")
    else:
        base = Image.new("RGBA", (w, h), (10, 12, 22, 255))

    # Dramatic center & bottom darkening vignette so cover typography pops on tiny TikTok grid tiles
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for y in range(h):
        u = y / float(h)
        alpha = int(170 * (0.28 + 0.72 * abs(u - 0.42)))
        od.line([(0, y), (w, y)], fill=(6, 7, 14, min(215, alpha)))
    base = Image.alpha_composite(base, ov)

    # Neon top & bottom border accent glow
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([w // 2 - 420, h // 2 - 220, w // 2 + 420, h // 2 + 220], fill=(254, 44, 85, 65))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=90))
    base = Image.alpha_composite(base, glow)

    draw = ImageDraw.Draw(base)
    fp = _find_bold_font_path()
    load_f = lambda sz: ImageFont.truetype(fp, sz) if fp else ImageFont.load_default()

    display_txt = re.sub(r"[^\w\s!?.,:'’\-€$%#/+@À-ÖØ-öø-ÿŒœ]", "", (hook_text or title).upper()).strip() or "CLIP VIRAL"

    # Auto-size huge bold cover headline (2-3 lines dead-center for TikTok 3:4 profile grid crop!)
    f_size = 86
    font = load_f(f_size)
    lines = _wrap_text_lines(display_txt, draw, font, max_width=880, max_lines=3) or ["CLIP VIRAL"]
    while f_size > 46:
        max_w = max((draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0]) for ln in lines)
        if max_w <= 880:
            break
        f_size -= 6
        font = load_f(f_size)
        lines = _wrap_text_lines(display_txt, draw, font, max_width=880, max_lines=3) or ["CLIP VIRAL"]

    metrics = [draw.textbbox((0, 0), ln, font=font) for ln in lines]
    line_hs = [bb[3] - bb[1] for bb in metrics]
    gap = 20
    total_h = sum(line_hs) + gap * max(0, len(lines) - 1)
    y_cur = (h - total_h) // 2 - 40

    # Subtle glowing pill frame behind cover headline
    max_tw = max((bb[2] - bb[0]) for bb in metrics)
    pad_x, pad_y = 48, 38
    draw.rounded_rectangle(
        [(w - max_tw) // 2 - pad_x, y_cur - pad_y, (w + max_tw) // 2 + pad_x, y_cur + total_h + pad_y],
        radius=36,
        fill=(10, 11, 20, 205),
        outline=(254, 44, 85, 240),
        width=6,
    )

    for idx, ln in enumerate(lines):
        bb = metrics[idx]
        lw = bb[2] - bb[0]
        tx = (w - lw) // 2 - bb[0]
        ty = y_cur - bb[1]
        col = (250, 204, 21, 255) if idx == len(lines) - 1 and len(lines) > 1 else (255, 255, 255, 255)
        draw.text((tx, ty + 5), ln, font=font, fill=(0, 0, 0, 220), stroke_width=8, stroke_fill=(0, 0, 0, 220))
        draw.text((tx, ty), ln, font=font, fill=col, stroke_width=6, stroke_fill=(0, 0, 0, 255))
        y_cur += line_hs[idx] + gap

    # Clean bottom watermark signature
    wm = watermark_text.strip() or "@clip.rd"
    wm_font = load_f(38)
    wbb = draw.textbbox((0, 0), wm, font=wm_font)
    wtw = wbb[2] - wbb[0]
    draw.rounded_rectangle(
        [(w - wtw) // 2 - 28, h - 250, (w + wtw) // 2 + 28, h - 182],
        radius=24,
        fill=(12, 14, 24, 215),
        outline=(37, 244, 238, 220),
        width=3,
    )
    draw.text(((w - wtw) // 2 - wbb[0], h - 236 - wbb[1]), wm, font=wm_font, fill=(255, 255, 255, 255))

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    base.convert("RGB").save(out_jpg, format="JPEG", quality=93)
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
