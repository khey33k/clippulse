import json
import math
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from PIL import Image, ImageDraw, ImageFont

from models import MusicPreset, TranscriptSegment
from services.editor import _find_bold_font_path, resolve_ffmpeg_bin
from services.music import prepare_background_music
from services.voiceover import synthesize_french_voiceover

CURATED_MORALE_IDEAS: List[Dict[str, Any]] = [
    {
        "id": "morale-grenouille",
        "category": "psycho",
        "title": "Pourquoi la grenouille ne saute pas hors de l'eau qui chauffe",
        "hook": "Le danger vient toujours un degré à la fois",
        "duration_rec": 60,
        "why": "Parabole virale (+500K vues) sur l'habituation aux relations toxiques et au burnout.",
    },
    {
        "id": "morale-elephant",
        "category": "mindset",
        "title": "Pourquoi un éléphant de 5 tonnes reste bloqué par une petite corde",
        "hook": "Tes limites ne sont que des souvenirs d'enfance",
        "duration_rec": 45,
        "why": "Métaphore puissante sur l'impuissance apprise — taux d'enregistrement massif.",
    },
    {
        "id": "morale-crabes",
        "category": "relations",
        "title": "La mentalité du crabe dans le seau : pourquoi certains ne veulent pas te voir réussir",
        "hook": "Un crabe seul s'échappe. Ensemble, personne ne sort.",
        "duration_rec": 45,
        "why": "Sujet ultra-partagé en DM sur l'entourage et la jalousie silencieuse.",
    },
    {
        "id": "morale-1pourcent",
        "category": "discipline",
        "title": "Pourquoi tu abandonnes toujours juste avant le point de bascule (la règle du 1%)",
        "hook": "Les résultats sont invisibles pendant 90 jours… puis explosent",
        "duration_rec": 45,
        "why": "Courbe exponentielle animée très hypnotique + forte valeur motivationnelle.",
    },
    {
        "id": "morale-gentils",
        "category": "psycho",
        "title": "Pourquoi les personnes trop gentilles finissent par couper les ponts du jour au lendemain",
        "hook": "Ce n'est jamais une seule goutte qui fait déborder le vase",
        "duration_rec": 60,
        "why": "Sujet psychologique très personnel qui déclenche des centaines de commentaires.",
    },
    {
        "id": "morale-temps",
        "category": "philo",
        "title": "Tu n'as pas un problème de temps, tu as un problème de fuites d'énergie",
        "hook": "Ta batterie se vide avant même que ta journée commence",
        "duration_rec": 45,
        "why": "Visuel batterie/énergie qui se vide très satisfaisant à regarder.",
    },
]


def _extract_json(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not m:
        raise ValueError("JSON introuvable")
    return json.loads(m.group(0))


def _call_llm_morale(prompt: str) -> Dict[str, Any]:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.65,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=45.0) as client:
            r = client.post(url, json=payload)
            r.raise_for_status()
            return _extract_json(r.json()["candidates"][0]["content"]["parts"][0]["text"])

    if openai_key:
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        with httpx.Client(timeout=45.0) as client:
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            r.raise_for_status()
            return _extract_json(r.json()["choices"][0]["message"]["content"])

    raise RuntimeError("NO_KEY")


def generate_morale_ideas(category: str = "all") -> List[Dict[str, Any]]:
    base = [
        i for i in CURATED_MORALE_IDEAS if category == "all" or i["category"] == category
    ]
    if not os.getenv("GEMINI_API_KEY") and not os.getenv("OPENAI_API_KEY"):
        return base

    prompt = f"""
Propose 4 idées ORIGINALES de vidéos courtes TikTok style "Morale Cachée" (paraboles, effets psychologiques, leçons de vie avec métaphores visuelles 2D simples et hypnotiques, catégorie: {category}).
Réponds en JSON :
{{
  "ideas": [
    {{
      "id": "m-ia-1",
      "category": "{category if category != 'all' else 'psycho'}",
      "title": "Titre intrigant de la parabole ou leçon",
      "hook": "Phrase choc courte (5-8 mots)",
      "duration_rec": 50,
      "why": "Pourquoi cette morale fait énormément d'enregistrements et commentaires"
    }}
  ]
}}
"""
    try:
        data = _call_llm_morale(prompt)
        return (data.get("ideas") or [])[:4] + base[:4]
    except Exception:
        return base


def generate_morale_script(
    topic: str, target_duration: int = 50, source_context: str = ""
) -> Dict[str, Any]:
    target_words = max(75, int(target_duration * 2.5))
    scene_count = max(4, min(6, round(target_duration / 10)))

    prompt = f"""
Écris un script TikTok/Shorts en français EXACTEMENT dans le style de la chaîne virale "MoraleCachée" (narration calme, profonde, percutante, phrases courtes qui frappent l'esprit, métaphore visuelle progressive + conclusion qui pousse à commenter).

SUJET : "{topic}"
{f"CONTEXTE SOURCE : {source_context[:4500]}" if source_context else ""}

DURÉE CIBLE : ~{target_duration} secondes (~{target_words} mots), découpé en {scene_count} scènes progressives.

Pour chaque scène, choisis une animation 2D DIFFÉRENTE (ne répète pas la même scène sauf si c'est une progression directe) parmi ces 14 métaphores :
- "boiling_pot" : casserole sur feu + thermomètre qui monte + bulles + jauge d'énergie (danger progressif, habitudes, burnout, grenouille)
- "stacked_pills" : personnage minimaliste + pile de 3 badges rouges qui apparaissent + thermomètre (excuses, tolérance, relations toxiques, pression)
- "energy_gauge" : personnage minimaliste + grande batterie qui se vide ou se remplit avec % animé (énergie, confiance, motivation)
- "growth_curve" : graphique exponentiel avec point lumineux qui grimpe (discipline, 1% par jour, effet cumulé)
- "balance_scale" : balance 2D qui bascule avec 2 labels courts (choix, sacrifices, illusion vs réalité)
- "choice_paths" : personnage face à 2 portes illuminées (décision, liberté, changement de vie)
- "iceberg_hidden" : sommet d'iceberg au-dessus de l'eau (10% visible) vs immense base cachée sous l'eau (90% caché) (efforts invisibles, succès, traumatismes)
- "hourglass_time" : grand sablier doré dont le sable s'écoule grain par grain avec compte à rebours (temps qui passe, procrastination, urgence)
- "dopamine_brain" : cerveau lumineux avec impulsions électriques néon + jauge de pic (addiction téléphone, dopamine, concentration, anxiété)
- "broken_chain" : grosse chaîne métallique qui se tend puis se brise en étincelles dorées (croyances limitantes, peur, libération, éléphant/corde)
- "stairs_failure" : personnage qui monte un escalier lumineux, trébuche puis saute jusqu'au sommet doré (échecs, résilience, persévérance)
- "social_mask" : masque souriant qui se soulève doucement pour révéler le vrai visage caché dessous (faux-semblants, hypocrisie, personnes trop gentilles)
- "compass_direction" : boussole de précision dont l'aiguille s'affole puis se verrouille vers une étoile dorée (clarté, objectif, se retrouver)
- "domino_effect" : rangée de dominos de plus en plus grands qui tombent en cascade jusqu'à un géant (petite habitude → énorme résultat)

RÈGLES STRICTES :
- `narration` : français oral fluide, SANS emoji ni astérisque (lu par voix off).
- `highlight_words` : 2 à 4 mots clés importants présents dans `narration` qui seront surlignés en JAUNE DORÉ dans le texte en haut de l'écran !
- `mood` : "cool" (gris sombre neutre), "warm" (ambre/tension), ou "danger" (bordeaux/rouge profond).
- `gauge_label` : court label en MAJUSCULES (ex: "ÉNERGIE", "TOLÉRANCE", "LIBERTÉ", "PRESSION", "PROGRÈS").
- `gauge_from` & `gauge_to` : entiers 0 à 100 (ex: 85 → 20, ou 25 → 100).
- `pills` : 3 très courtes phrases en MAJUSCULES (2-4 mots max chacune, ex: ["CE N'EST PAS GRAVE", "JUSTE CETTE FOIS", "PETITES CHOSES"]) si `visual_type == "stacked_pills"`, ou 2 labels pour `balance_scale` / `choice_paths`.

Réponds UNIQUEMENT en JSON valide :
{{
  "title": "Titre viral court",
  "hook_text": "Phrase choc courte",
  "viral_score": 96,
  "score_breakdown": {{"hook": 97, "retention": 96, "emotion": 96, "pacing": 94}},
  "caption_text": "Description courte + question miroir qui fait réagir en commentaire",
  "hashtags": ["#pourtoi", "#fyp", "#psychologie", "#morale", "#mindset", "#cliprd"],
  "reason": "Parabole visuelle 2D hypnotique avec chute émotionnelle forte.",
  "scenes": [
    {{
      "visual_type": "boiling_pot",
      "mood": "cool",
      "narration": "Texte parlé fluide.",
      "highlight_words": ["danger", "sauve"],
      "gauge_label": "ÉNERGIE",
      "gauge_from": 90,
      "gauge_to": 65,
      "temp_from": 25,
      "temp_to": 55,
      "pills": ["CE N'EST PAS GRAVE", "JUSTE CETTE FOIS", "PETITES CHOSES"]
    }}
  ]
}}
"""
    try:
        res = _call_llm_morale(prompt)
        if res.get("scenes"):
            return res
    except Exception:
        pass

    return {
        "title": topic[:75],
        "hook_text": topic[:48],
        "viral_score": 95,
        "score_breakdown": {"hook": 96, "retention": 95, "emotion": 95, "pacing": 94},
        "caption_text": f"{topic} — Et toi, tu t'es habitué ou tu agis maintenant ?",
        "hashtags": ["#pourtoi", "#fyp", "#psychologie", "#morale", "#mindset", "#cliprd"],
        "reason": "Animation 2D minimaliste haute rétention inspirée des vidéos MoraleCachée.",
        "scenes": [
            {
                "visual_type": "boiling_pot",
                "mood": "cool",
                "narration": "Si tu jettes une grenouille dans l'eau bouillante, elle sent le danger et elle saute tout de suite.",
                "highlight_words": ["danger", "saute"],
                "gauge_label": "ÉNERGIE",
                "gauge_from": 95,
                "gauge_to": 85,
                "temp_from": 30,
                "temp_to": 60,
                "pills": [],
            },
            {
                "visual_type": "boiling_pot",
                "mood": "danger",
                "narration": "Mais si tu chauffes l'eau doucement, elle s'habitue à chaque degré, jusqu'à ne plus avoir la force de sortir.",
                "highlight_words": ["s'habitue", "force"],
                "gauge_label": "ÉNERGIE",
                "gauge_from": 60,
                "gauge_to": 8,
                "temp_from": 60,
                "temp_to": 100,
                "pills": [],
            },
            {
                "visual_type": "stacked_pills",
                "mood": "danger",
                "narration": "Dans la vie, un travail qui t'épuise ou une liberté qu'on te retire commence toujours par ce n'est pas grave.",
                "highlight_words": ["liberté", "pas", "grave"],
                "gauge_label": "PRESSION",
                "gauge_from": 35,
                "gauge_to": 85,
                "temp_from": 45,
                "temp_to": 85,
                "pills": ["CE N'EST PAS GRAVE", "JUSTE CETTE FOIS", "PETITES CHOSES"],
            },
            {
                "visual_type": "choice_paths",
                "mood": "warm",
                "narration": "Alors pose-toi une seule question aujourd'hui. Est-ce que tu es vraiment bien, ou tu t'es juste habitué à la chaleur ?",
                "highlight_words": ["vraiment", "habitué", "chaleur"],
                "gauge_label": "CLARTÉ",
                "gauge_from": 20,
                "gauge_to": 100,
                "temp_from": 50,
                "temp_to": 25,
                "pills": ["RESTER", "AGIR"],
            },
        ],
    }


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


def _lerp_rgb(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _draw_grid_background(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    mood: str,
    progress: float,
) -> None:
    if mood == "danger":
        bg = _lerp_rgb((42, 34, 34), (58, 26, 22), progress)
        grid = (255, 210, 190, 18)
    elif mood == "warm":
        bg = _lerp_rgb((36, 33, 38), (48, 34, 28), progress)
        grid = (255, 235, 200, 16)
    else:
        bg = _lerp_rgb((36, 36, 40), (44, 38, 42), progress)
        grid = (255, 255, 255, 14)

    draw.rectangle([0, 0, w, h], fill=bg)
    step = max(56, w // 11)
    line_col = (
        min(255, bg[0] + 10),
        min(255, bg[1] + 10),
        min(255, bg[2] + 10),
    )
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=line_col, width=2)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=line_col, width=2)


def _draw_minimal_character(
    draw: ImageDraw.ImageDraw,
    cx: int,
    foot_y: int,
    scale: float,
    bob: float = 0.0,
    facing: int = 1,
) -> None:
    """
    Signature MoraleCachée minimalist character:
    Black circle head with single crisp white eye dot, rounded white torso, dark slim legs.
    """
    s = scale
    y_off = int(bob * s)
    # Legs
    leg_h = int(115 * s)
    leg_w = int(20 * s)
    draw.rectangle([cx - int(22 * s), foot_y - leg_h, cx - int(2 * s), foot_y], fill=(24, 24, 30))
    draw.rectangle([cx + int(4 * s), foot_y - leg_h, cx + int(24 * s), foot_y], fill=(32, 32, 40))

    # Torso (white rounded trapezoid / capsule)
    torso_h = int(145 * s)
    torso_w = int(48 * s)
    ty1 = foot_y - leg_h + int(8 * s) + y_off
    ty0 = ty1 - torso_h
    draw.rounded_rectangle(
        [cx - torso_w, ty0, cx + torso_w, ty1],
        radius=int(30 * s),
        fill=(242, 242, 246),
        outline=(20, 20, 26),
        width=max(2, int(3 * s)),
    )

    # Head (clean black circle + white eye dot)
    head_r = int(42 * s)
    hy = ty0 - head_r - int(8 * s)
    draw.ellipse([cx - head_r, hy - head_r, cx + head_r, hy + head_r], fill=(16, 16, 22))
    eye_r = max(3, int(6 * s))
    ex = cx + int(18 * s * facing)
    ey = hy - int(4 * s)
    draw.ellipse([ex - eye_r, ey - eye_r, ex + eye_r, ey + eye_r], fill=(255, 255, 255))


def _draw_thermometer(
    draw: ImageDraw.ImageDraw,
    x: int,
    y_top: int,
    height: int,
    temp_val: float,
    font,
    scale: float,
) -> None:
    tube_w = int(34 * scale)
    bulb_r = int(36 * scale)
    y_bot = y_top + height
    pct = max(0.05, min(1.0, temp_val / 100.0))

    # Degree label above thermometer
    label = f"{int(round(temp_val))}°"
    bb = draw.textbbox((0, 0), label, font=font)
    lw = bb[2] - bb[0]
    draw.text(
        (x - lw // 2 - bb[0], y_top - int(58 * scale)),
        label,
        font=font,
        fill=(255, 255, 255),
        stroke_width=max(2, int(4 * scale)),
        stroke_fill=(0, 0, 0),
    )

    # Outer white casing
    draw.rounded_rectangle(
        [x - tube_w // 2, y_top, x + tube_w // 2, y_bot],
        radius=tube_w // 2,
        fill=(230, 230, 236),
        outline=(110, 110, 120),
        width=max(2, int(3 * scale)),
    )
    draw.ellipse(
        [x - bulb_r, y_bot - bulb_r, x + bulb_r, y_bot + bulb_r],
        fill=(230, 230, 236),
        outline=(110, 110, 120),
        width=max(2, int(3 * scale)),
    )

    # Liquid color shifts smoothly from cool slate-violet -> warm amber -> danger crimson
    if pct < 0.5:
        liq_col = _lerp_rgb((115, 115, 165), (210, 120, 95), pct * 2)
    else:
        liq_col = _lerp_rgb((210, 120, 95), (220, 42, 42), (pct - 0.5) * 2)

    fill_h = int((height - int(24 * scale)) * pct)
    inner_w = max(8, tube_w - int(12 * scale))
    draw.rounded_rectangle(
        [x - inner_w // 2, y_bot - fill_h, x + inner_w // 2, y_bot],
        radius=inner_w // 2,
        fill=liq_col,
    )
    inner_r = bulb_r - int(8 * scale)
    draw.ellipse([x - inner_r, y_bot - inner_r, x + inner_r, y_bot + inner_r], fill=liq_col)


def _draw_top_caption_block(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    text: str,
    highlight_words: List[str],
    font,
    scale: float,
) -> None:
    """
    Signature MoraleCachée top narrative caption:
    Clean bold white text with thick black outline + golden yellow (#FACC15) highlighted keywords!
    """
    words = [wd for wd in text.split() if wd]
    if not words:
        return
    hi_set = {re.sub(r"[^\wÀ-ÖØ-öø-ÿ']", "", hw.lower()) for hw in highlight_words}

    max_line_w = int(w * 0.84)
    space_w = int(18 * scale)

    # Word wrap cleanly into 1-3 balanced lines
    lines: List[List[str]] = []
    cur: List[str] = []
    cur_w = 0
    for wd in words:
        bb = draw.textbbox((0, 0), wd, font=font)
        ww = bb[2] - bb[0]
        if cur and cur_w + space_w + ww > max_line_w:
            lines.append(cur)
            cur = [wd]
            cur_w = ww
        else:
            cur.append(wd)
            cur_w = (cur_w + space_w + ww) if len(cur) > 1 else ww
    if cur:
        lines.append(cur)

    line_h = int(76 * scale)
    start_y = int(h * 0.14)
    stroke_w = max(4, int(7 * scale))

    for l_idx, line_words in enumerate(lines[:3]):
        widths = [
            draw.textbbox((0, 0), wd, font=font)[2]
            - draw.textbbox((0, 0), wd, font=font)[0]
            for wd in line_words
        ]
        total_w = sum(widths) + space_w * max(0, len(line_words) - 1)
        cx = (w - total_w) // 2
        cy = start_y + l_idx * line_h

        for w_idx, wd in enumerate(line_words):
            clean_key = re.sub(r"[^\wÀ-ÖØ-öø-ÿ']", "", wd.lower())
            is_hi = clean_key in hi_set and len(clean_key) >= 2
            fill = (250, 204, 21) if is_hi else (255, 255, 255)
            # Soft drop shadow
            draw.text((cx, cy + int(4 * scale)), wd, font=font, fill=(0, 0, 0), stroke_width=stroke_w, stroke_fill=(0, 0, 0))
            draw.text((cx, cy), wd, font=font, fill=fill, stroke_width=stroke_w, stroke_fill=(0, 0, 0))
            cx += widths[w_idx] + space_w


def _draw_scene_visual(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    scene: Dict[str, Any],
    p: float,
    t_sec: float,
    fonts: Dict[str, Any],
    scale: float,
) -> None:
    vtype = str(scene.get("visual_type") or "stacked_pills")
    gauge_label = str(scene.get("gauge_label") or "ÉNERGIE").upper()[:16]
    g_val = _lerp(float(scene.get("gauge_from", 80)), float(scene.get("gauge_to", 25)), p)
    t_val = _lerp(float(scene.get("temp_from", 35)), float(scene.get("temp_to", 95)), p)
    pills = [str(x).upper()[:24] for x in (scene.get("pills") or [])]

    floor_y = int(h * 0.77)

    if vtype == "boiling_pot":
        # Stove counter at bottom
        draw.rectangle([0, floor_y, w, h], fill=(120, 126, 134))
        draw.rectangle([0, floor_y, w, floor_y + int(18 * scale)], fill=(195, 200, 208))
        # Stove dial knob
        kx, ky, kr = int(w * 0.14), floor_y + int(95 * scale), int(40 * scale)
        draw.ellipse([kx - kr, ky - kr, kx + kr, ky + kr], fill=(42, 46, 52))
        ang = -0.8 + p * 2.2
        draw.line([(kx, ky), (kx + int(math.cos(ang) * kr * 0.7), ky + int(math.sin(ang) * kr * 0.7))], fill=(235, 235, 240), width=max(3, int(6 * scale)))

        # Energy gauge bar upper-left (just like MoraleCachée!)
        gx0, gy0 = int(w * 0.08), int(h * 0.34)
        gw, gh = int(w * 0.42), int(62 * scale)
        draw.rounded_rectangle([gx0, gy0, gx0 + gw, gy0 + gh], radius=int(14 * scale), fill=(26, 22, 22), outline=(70, 56, 56), width=2)
        draw.text((gx0 + int(14 * scale), gy0 + int(8 * scale)), gauge_label, font=fonts["tiny"], fill=(225, 220, 220))
        bar_y0, bar_y1 = gy0 + int(34 * scale), gy0 + int(50 * scale)
        draw.rounded_rectangle([gx0 + int(14 * scale), bar_y0, gx0 + gw - int(14 * scale), bar_y1], radius=6, fill=(52, 46, 46))
        bar_w = int((gw - int(28 * scale)) * max(0.04, g_val / 100.0))
        bar_col = (220, 52, 46) if g_val < 35 else ((245, 170, 42) if g_val < 65 else (62, 210, 135))
        draw.rounded_rectangle([gx0 + int(14 * scale), bar_y0, gx0 + int(14 * scale) + bar_w, bar_y1], radius=6, fill=bar_col)

        # Flames under pot
        pot_x0, pot_x1 = int(w * 0.17), int(w * 0.77)
        pot_y0, pot_y1 = int(h * 0.51), floor_y - int(20 * scale)
        for fi in range(7):
            fx = pot_x0 + int((pot_x1 - pot_x0) * (0.12 + 0.76 * fi / 6.0))
            fh = int((22 + 8 * math.sin(t_sec * 12 + fi)) * scale)
            draw.polygon([(fx - int(16 * scale), floor_y), (fx + int(16 * scale), floor_y), (fx, floor_y - fh)], fill=(65, 135, 245))
            draw.polygon([(fx - int(8 * scale), floor_y), (fx + int(8 * scale), floor_y), (fx, floor_y - int(fh * 0.65))], fill=(250, 165, 55))

        # Pot handles & metal body
        draw.rounded_rectangle([pot_x0 - int(62 * scale), pot_y0 + int(14 * scale), pot_x0 + int(10 * scale), pot_y0 + int(36 * scale)], radius=10, fill=(38, 42, 48))
        draw.rounded_rectangle([pot_x1 - int(10 * scale), pot_y0 + int(14 * scale), pot_x1 + int(62 * scale), pot_y0 + int(36 * scale)], radius=10, fill=(38, 42, 48))
        draw.rounded_rectangle([pot_x0, pot_y0, pot_x1, pot_y1], radius=int(18 * scale), fill=(52, 56, 62), outline=(145, 152, 162), width=max(5, int(9 * scale)))

        # Water level shifting from cool blue-slate to boiling terracotta-red
        water_col = _lerp_rgb((82, 104, 132), (178, 72, 48), max(0.0, min(1.0, (t_val - 25) / 75.0)))
        wy0 = pot_y0 + int(56 * scale)
        draw.rectangle([pot_x0 + int(10 * scale), wy0, pot_x1 - int(10 * scale), pot_y1 - int(10 * scale)], fill=water_col)

        # Animated wavy surface
        wave_pts = []
        for wx in range(pot_x0 + int(10 * scale), pot_x1 - int(10 * scale), max(10, int(18 * scale))):
            wy = wy0 + int(math.sin(wx * 0.03 + t_sec * 5.0) * 6 * scale)
            wave_pts.append((wx, wy))
        if len(wave_pts) >= 2:
            draw.line(wave_pts, fill=(235, 225, 220), width=max(2, int(4 * scale)))

        # Rising bubbles & steam puffs
        for bi in range(14):
            bx = pot_x0 + int(30 * scale) + int(((bi * 97) % max(1, (pot_x1 - pot_x0 - int(60 * scale)))))
            by_prog = (t_sec * (0.45 + (bi % 4) * 0.14) + bi * 0.19) % 1.0
            by = int(_lerp(pot_y1 - int(22 * scale), wy0 + int(12 * scale), by_prog))
            br = int((8 + (bi % 4) * 4) * scale)
            draw.ellipse([bx - br, by - br, bx + br, by + br], outline=(255, 220, 195), width=2)

        # Floating minimalist frog/character in water
        fx = (pot_x0 + pot_x1) // 2
        fy = wy0 + int((12 + 8 * math.sin(t_sec * 3.0)) * scale)
        frog_col = _lerp_rgb((86, 195, 92), (218, 108, 62), max(0.0, min(1.0, (t_val - 40) / 60.0)))
        draw.ellipse([fx - int(62 * scale), fy - int(36 * scale), fx + int(62 * scale), fy + int(36 * scale)], fill=frog_col, outline=(36, 48, 32), width=3)
        # Eyes
        for ex_off in (int(20 * scale), int(44 * scale)):
            draw.ellipse([fx + ex_off - int(14 * scale), fy - int(48 * scale), fx + ex_off + int(14 * scale), fy - int(20 * scale)], fill=frog_col, outline=(36, 48, 32), width=2)
            draw.ellipse([fx + ex_off - int(6 * scale), fy - int(40 * scale), fx + ex_off + int(6 * scale), fy - int(28 * scale)], fill=(255, 255, 255))
            draw.ellipse([fx + ex_off - int(2 * scale), fy - int(36 * scale), fx + ex_off + int(4 * scale), fy - int(30 * scale)], fill=(15, 15, 18))

        # Right thermometer
        _draw_thermometer(draw, int(w * 0.89), int(h * 0.39), int(h * 0.28), t_val, fonts["small"], scale)

    elif vtype == "stacked_pills":
        # Warm dark floor
        draw.rectangle([0, floor_y, w, h], fill=(72, 42, 30))
        # Subtle heat waves
        for hi in range(5):
            hx = int(w * (0.14 + hi * 0.17))
            pts = [(hx + int(math.sin(y * 0.015 + t_sec * 3.2 + hi) * 14 * scale), y) for y in range(int(h * 0.38), floor_y, int(24 * scale))]
            if len(pts) >= 2:
                draw.line(pts, fill=(92, 68, 62), width=2)

        # Character standing left-center
        _draw_minimal_character(draw, int(w * 0.36), floor_y, scale * 1.15, bob=math.sin(t_sec * 3.0) * 3.0)

        # Popping stacked warning pills (exactly like frame 4 of MoraleCachée!)
        active_pills = pills[:3] or ["CE N'EST PAS GRAVE", "JUSTE CETTE FOIS", "PETITES CHOSES"]
        for pi, pill_txt in enumerate(active_pills):
            appear_at = pi * 0.22
            if p < appear_at:
                continue
            local_p = min(1.0, (p - appear_at) / 0.16)
            y_base = int(h * 0.44) + pi * int(84 * scale) - int((1.0 - local_p) * 28 * scale)
            bb = draw.textbbox((0, 0), pill_txt, font=fonts["badge"])
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            px0 = int(w * 0.48) - tw // 2 - int(26 * scale)
            px1 = int(w * 0.48) + tw // 2 + int(26 * scale)
            py0, py1 = y_base, y_base + th + int(28 * scale)
            draw.rounded_rectangle([px0, py0, px1, py1], radius=int(18 * scale), fill=(192, 46, 36), outline=(24, 14, 14), width=3)
            draw.text((int(w * 0.48) - tw // 2 - bb[0], py0 + int(12 * scale) - bb[1]), pill_txt, font=fonts["badge"], fill=(255, 255, 255))

        # Right thermometer
        _draw_thermometer(draw, int(w * 0.85), int(h * 0.38), int(h * 0.28), t_val, fonts["small"], scale)

    elif vtype == "growth_curve":
        # Clean minimalist chart card
        cx0, cy0 = int(w * 0.12), int(h * 0.39)
        cx1, cy1 = int(w * 0.88), int(h * 0.72)
        draw.line([(cx0, cy1), (cx1, cy1)], fill=(180, 180, 195), width=4)
        draw.line([(cx0, cy0), (cx0, cy1)], fill=(180, 180, 195), width=4)

        # Animated exponential curve
        steps = max(4, int(55 * p))
        pts = []
        for i in range(steps + 1):
            u = i / 55.0
            px = int(_lerp(cx0 + 8, cx1 - 12, u))
            py = int(_lerp(cy1 - 12, cy0 + 24, u ** 2.6))
            pts.append((px, py))
        if len(pts) >= 2:
            draw.line(pts, fill=(37, 244, 238), width=max(5, int(10 * scale)))
            lx, ly = pts[-1]
            r = int(16 * scale)
            draw.ellipse([lx - r, ly - r, lx + r, ly + r], fill=(250, 204, 21), outline=(0, 0, 0), width=3)

        pct_txt = f"{gauge_label} : {int(round(g_val))}%"
        bb = draw.textbbox((0, 0), pct_txt, font=fonts["small"])
        draw.text(((w - (bb[2] - bb[0])) // 2, cy1 + int(34 * scale)), pct_txt, font=fonts["small"], fill=(250, 204, 21))

    elif vtype == "balance_scale":
        pivot_x, pivot_y = w // 2, int(h * 0.56)
        tilt = _lerp(-0.22, 0.28, p)
        arm = int(w * 0.31)
        lx, ly = pivot_x - int(math.cos(tilt) * arm), pivot_y - int(math.sin(tilt) * arm)
        rx, ry = pivot_x + int(math.cos(tilt) * arm), pivot_y + int(math.sin(tilt) * arm)

        # Stand
        draw.polygon([(pivot_x - int(55 * scale), floor_y), (pivot_x + int(55 * scale), floor_y), (pivot_x, pivot_y)], fill=(95, 98, 112))
        draw.line([(lx, ly), (rx, ry)], fill=(235, 235, 242), width=max(6, int(11 * scale)))
        draw.ellipse([pivot_x - int(18 * scale), pivot_y - int(18 * scale), pivot_x + int(18 * scale), pivot_y + int(18 * scale)], fill=(250, 204, 21))

        l_label = pills[0] if len(pills) >= 1 else "ILLUSION"
        r_label = pills[1] if len(pills) >= 2 else "RÉALITÉ"
        for (px, py, txt, col) in [(lx, ly, l_label, (92, 112, 145)), (rx, ry, r_label, (220, 52, 52))]:
            draw.line([(px, py), (px, py + int(95 * scale))], fill=(180, 180, 195), width=3)
            bw = int(125 * scale)
            draw.rounded_rectangle([px - bw, py + int(95 * scale), px + bw, py + int(165 * scale)], radius=18, fill=col, outline=(255, 255, 255), width=2)
            bb = draw.textbbox((0, 0), txt, font=fonts["badge"])
            draw.text((px - (bb[2] - bb[0]) // 2, py + int(116 * scale) - bb[1]), txt, font=fonts["badge"], fill=(255, 255, 255))

    elif vtype == "choice_paths":
        draw.rectangle([0, floor_y, w, h], fill=(48, 44, 52))
        l_txt = pills[0] if len(pills) >= 1 else "HABITUDE"
        r_txt = pills[1] if len(pills) >= 2 else "LIBERTÉ"

        # Two glowing doors
        dw, dh = int(w * 0.27), int(h * 0.25)
        dy0, dy1 = floor_y - dh, floor_y
        # Left dim door
        lx0 = int(w * 0.14)
        draw.rounded_rectangle([lx0, dy0, lx0 + dw, dy1], radius=24, fill=(65, 58, 62), outline=(120, 112, 118), width=3)
        bb1 = draw.textbbox((0, 0), l_txt, font=fonts["badge"])
        draw.text((lx0 + (dw - (bb1[2] - bb1[0])) // 2, dy0 - int(48 * scale)), l_txt, font=fonts["badge"], fill=(195, 190, 195))

        # Right glowing bright door
        rx0 = int(w * 0.59)
        glow_col = _lerp_rgb((180, 140, 40), (250, 215, 70), p)
        draw.rounded_rectangle([rx0, dy0, rx0 + dw, dy1], radius=24, fill=glow_col, outline=(255, 250, 220), width=4)
        bb2 = draw.textbbox((0, 0), r_txt, font=fonts["badge"])
        draw.text((rx0 + (dw - (bb2[2] - bb2[0])) // 2, dy0 - int(48 * scale)), r_txt, font=fonts["badge"], fill=(250, 204, 21))

        # Character slowly walking toward the glowing choice
        char_x = int(_lerp(w * 0.45, w * 0.56, p))
        _draw_minimal_character(draw, char_x, floor_y, scale * 1.1, bob=math.sin(t_sec * 5.0) * 4.0, facing=1)

    elif vtype == "iceberg_hidden":
        # Waterline + animated waves
        water_y = int(h * 0.53)
        draw.rectangle([0, water_y, w, h], fill=(18, 42, 66))
        cx = w // 2
        # Submerged giant glowing base (reveals smoothly downward!)
        depth = int(_lerp(h * 0.16, h * 0.34, p))
        sub_pts = [
            (cx - int(115 * scale), water_y),
            (cx + int(115 * scale), water_y),
            (cx + int(275 * scale), water_y + int(depth * 0.48)),
            (cx + int(165 * scale), water_y + depth),
            (cx - int(195 * scale), water_y + int(depth * 0.92)),
            (cx - int(265 * scale), water_y + int(depth * 0.42)),
        ]
        draw.polygon(sub_pts, fill=(42, 132, 168), outline=(37, 244, 238), width=4)
        # Inner ice facet shadow
        draw.polygon([(cx, water_y), (cx + int(275 * scale), water_y + int(depth * 0.48)), (cx + int(165 * scale), water_y + depth), (cx - int(20 * scale), water_y + int(depth * 0.75))], fill=(26, 94, 134))
        # Tip above water
        tip_pts = [
            (cx - int(115 * scale), water_y),
            (cx - int(32 * scale), water_y - int(148 * scale)),
            (cx + int(24 * scale), water_y - int(115 * scale)),
            (cx + int(56 * scale), water_y - int(134 * scale)),
            (cx + int(115 * scale), water_y),
        ]
        draw.polygon(tip_pts, fill=(238, 244, 252), outline=(180, 200, 220), width=3)
        # Animated surface wave line
        wpts = [(wx, water_y + int(math.sin(wx * 0.025 + t_sec * 4.0) * 6 * scale)) for wx in range(0, w + 16, int(18 * scale))]
        draw.line(wpts, fill=(140, 235, 250), width=max(3, int(5 * scale)))
        # Labels
        top_lbl = pills[0] if len(pills) >= 1 else "10% VISIBLE"
        bot_lbl = pills[1] if len(pills) >= 2 else "90% CACHÉ"
        bb1 = draw.textbbox((0, 0), top_lbl, font=fonts["badge"])
        draw.text((cx - (bb1[2] - bb1[0]) // 2, water_y - int(202 * scale)), top_lbl, font=fonts["badge"], fill=(255, 255, 255))
        bb2 = draw.textbbox((0, 0), bot_lbl, font=fonts["small"])
        draw.text((cx - (bb2[2] - bb2[0]) // 2, water_y + int(depth * 0.44)), bot_lbl, font=fonts["small"], fill=(250, 204, 21), stroke_width=3, stroke_fill=(0, 0, 0))

    elif vtype == "hourglass_time":
        cx, cy = w // 2, int(h * 0.57)
        hw, hh = int(170 * scale), int(230 * scale)
        # Wooden/gold frame bars
        draw.rounded_rectangle([cx - hw - int(22 * scale), cy - hh - int(26 * scale), cx + hw + int(22 * scale), cy - hh + int(8 * scale)], radius=12, fill=(235, 190, 75), outline=(30, 24, 18), width=3)
        draw.rounded_rectangle([cx - hw - int(22 * scale), cy + hh - int(8 * scale), cx + hw + int(22 * scale), cy + hh + int(26 * scale)], radius=12, fill=(235, 190, 75), outline=(30, 24, 18), width=3)
        # Glass bulbs
        draw.polygon([(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + int(16 * scale), cy), (cx - int(16 * scale), cy)], fill=(26, 30, 40), outline=(210, 220, 235), width=4)
        draw.polygon([(cx - int(16 * scale), cy), (cx + int(16 * scale), cy), (cx + hw, cy + hh), (cx - hw, cy + hh)], fill=(26, 30, 40), outline=(210, 220, 235), width=4)
        # Draining top sand cone
        rem = max(0.05, 1.0 - p * 0.92)
        tw_top = int(hw * rem * 0.90)
        th_top = int(hh * rem * 0.88)
        draw.polygon([(cx - tw_top, cy - th_top), (cx + tw_top, cy - th_top), (cx, cy - int(6 * scale))], fill=(250, 204, 21))
        # Falling golden sand stream + animated grains
        draw.line([(cx, cy), (cx, cy + hh - int(12 * scale))], fill=(250, 204, 21), width=max(3, int(6 * scale)))
        for gi in range(7):
            gy = cy + int(((t_sec * 260 + gi * 36) % max(10, hh - int(20 * scale))))
            gr = int(4 * scale)
            draw.ellipse([cx - gr, gy - gr, cx + gr, gy + gr], fill=(255, 232, 120))
        # Rising bottom sand pile
        fill_p = max(0.06, p * 0.92)
        bw_bot = int(hw * min(0.95, 0.25 + fill_p * 0.72))
        bh_bot = int(hh * fill_p * 0.78)
        draw.polygon([(cx - bw_bot, cy + hh - int(6 * scale)), (cx + bw_bot, cy + hh - int(6 * scale)), (cx, cy + hh - bh_bot)], fill=(245, 180, 35))
        pct_t = f"{gauge_label} : {int(round(rem * 100))}%"
        bb = draw.textbbox((0, 0), pct_t, font=fonts["small"])
        draw.text((cx - (bb[2] - bb[0]) // 2, cy + hh + int(48 * scale)), pct_t, font=fonts["small"], fill=(250, 204, 21))

    elif vtype == "dopamine_brain":
        cx, cy = w // 2, int(h * 0.54)
        # Stylized glowing dual-hemisphere brain silhouette
        for side in (-1, 1):
            bx = cx + int(side * 68 * scale)
            draw.ellipse([bx - int(115 * scale), cy - int(125 * scale), bx + int(115 * scale), cy + int(110 * scale)], fill=(44, 42, 62), outline=(37, 244, 238), width=5)
            draw.ellipse([bx - int(90 * scale), cy - int(60 * scale), bx + int(90 * scale), cy + int(130 * scale)], fill=(44, 42, 62), outline=(37, 244, 238), width=4)
        # Pulsing neural network nodes & firing synapses
        nodes = [
            (cx - int(95 * scale), cy - int(50 * scale)),
            (cx - int(45 * scale), cy + int(35 * scale)),
            (cx - int(115 * scale), cy + int(40 * scale)),
            (cx + int(50 * scale), cy - int(60 * scale)),
            (cx + int(105 * scale), cy + int(15 * scale)),
            (cx + int(40 * scale), cy + int(75 * scale)),
            (cx, cy - int(10 * scale)),
        ]
        for i in range(len(nodes)):
            n1 = nodes[i]
            n2 = nodes[(i + 2) % len(nodes)]
            pulse = 0.5 + 0.5 * math.sin(t_sec * 8.0 + i * 1.3)
            col = _lerp_rgb((70, 90, 120), (250, 204, 21) if pulse > 0.65 else (37, 244, 238), pulse)
            draw.line([n1, n2], fill=col, width=max(3, int(5 * scale)))
        for i, (nx, ny) in enumerate(nodes):
            r = int((10 + 5 * math.sin(t_sec * 9.0 + i)) * scale)
            draw.ellipse([nx - r, ny - r, nx + r, ny + r], fill=(250, 204, 21) if i % 2 == 0 else (254, 44, 85), outline=(255, 255, 255), width=2)
        # Spike level bar below brain
        gx0, gy0 = int(w * 0.18), int(h * 0.72)
        gw, gh = int(w * 0.64), int(56 * scale)
        draw.rounded_rectangle([gx0, gy0, gx0 + gw, gy0 + gh], radius=16, fill=(24, 24, 34), outline=(90, 95, 115), width=3)
        bw = int((gw - int(20 * scale)) * max(0.06, g_val / 100.0))
        bcol = (254, 44, 85) if g_val > 70 else (37, 244, 238)
        draw.rounded_rectangle([gx0 + int(10 * scale), gy0 + int(10 * scale), gx0 + int(10 * scale) + bw, gy0 + gh - int(10 * scale)], radius=10, fill=bcol)
        lbl = f"{gauge_label} : {int(round(g_val))}%"
        bb = draw.textbbox((0, 0), lbl, font=fonts["badge"])
        draw.text((cx - (bb[2] - bb[0]) // 2, gy0 - int(44 * scale)), lbl, font=fonts["badge"], fill=(250, 204, 21))

    elif vtype == "broken_chain":
        cy = int(h * 0.56)
        snap = p >= 0.52
        sep = int(_lerp(0, 115 * scale, (p - 0.52) / 0.48)) if snap else 0
        shake = int(math.sin(t_sec * 42.0) * 6 * scale) if (0.28 < p < 0.52) else 0
        # Left & right heavy steel chain links
        for li in range(3):
            lx = int(w * 0.14) + li * int(96 * scale) - sep + shake
            draw.rounded_rectangle([lx, cy - int(36 * scale), lx + int(110 * scale), cy + int(36 * scale)], radius=int(32 * scale), outline=(185, 195, 210), width=max(8, int(14 * scale)))
            rx = int(w * 0.86) - (li + 1) * int(96 * scale) + sep - shake
            draw.rounded_rectangle([rx, cy - int(36 * scale), rx + int(110 * scale), cy + int(36 * scale)], radius=int(32 * scale), outline=(185, 195, 210), width=max(8, int(14 * scale)))
        if not snap:
            # Straining center link turning glowing red-orange before snapping!
            col = _lerp_rgb((200, 205, 215), (254, 70, 65), p / 0.52)
            draw.rounded_rectangle([w // 2 - int(60 * scale) + shake, cy - int(38 * scale), w // 2 + int(60 * scale) + shake, cy + int(38 * scale)], radius=int(34 * scale), outline=col, width=max(8, int(15 * scale)))
        else:
            # Explosive golden liberation sparks at snap center!
            sp = (p - 0.52) / 0.48
            for si in range(10):
                ang = (si / 10.0) * math.tau + 0.3
                r0 = int((24 + sp * 140) * scale)
                r1 = int((64 + sp * 200) * scale)
                draw.line([(w // 2 + math.cos(ang) * r0, cy + math.sin(ang) * r0), (w // 2 + math.cos(ang) * r1, cy + math.sin(ang) * r1)], fill=(250, 204, 21), width=max(3, int(6 * scale)))
            lbl = pills[0] if pills else gauge_label
            bb = draw.textbbox((0, 0), lbl, font=fonts["small"])
            draw.text((w // 2 - (bb[2] - bb[0]) // 2, cy + int(195 * scale)), lbl, font=fonts["small"], fill=(250, 204, 21))

    elif vtype == "stairs_failure":
        # Ascending minimalist steps -> stumble at step 2 -> triumph at golden top!
        n_steps = 5
        base_x = int(w * 0.14)
        step_w = int(w * 0.145)
        step_h = int(66 * scale)
        for si in range(n_steps):
            sx0 = base_x + si * step_w
            sy0 = floor_y - (si + 1) * step_h
            col = (250, 204, 21) if si == n_steps - 1 else (72, 78, 96)
            draw.rectangle([sx0, sy0, sx0 + step_w + 4, floor_y], fill=col, outline=(25, 26, 34), width=3)
        # Character climbing smoothly along steps
        step_pos = p * (n_steps - 1)
        cur_i = min(n_steps - 1, int(step_pos))
        frac = step_pos - cur_i
        cx = int(base_x + (cur_i + frac) * step_w + step_w * 0.5)
        hop = math.sin(frac * math.pi) * 34 * scale
        cy = int(floor_y - (cur_i + 1 + frac) * step_h - hop)
        _draw_minimal_character(draw, cx, min(floor_y, cy), scale * 0.78, bob=0.0, facing=1)

    elif vtype == "social_mask":
        cx, cy = w // 2, int(h * 0.57)
        # Shadowed true face underneath (introspective/tired)
        r = int(140 * scale)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(42, 46, 62), outline=(110, 118, 140), width=4)
        for side in (-1, 1):
            draw.ellipse([cx + int(side * 48 * scale) - int(12 * scale), cy - int(22 * scale), cx + int(side * 48 * scale) + int(12 * scale), cy + int(2 * scale)], fill=(210, 215, 230))
        draw.arc([cx - int(45 * scale), cy + int(42 * scale), cx + int(45 * scale), cy + int(85 * scale)], start=195, end=345, fill=(210, 215, 230), width=max(4, int(7 * scale)))
        # Bright smiling white mask lifting up & right to reveal the truth!
        lift = max(0.0, (p - 0.18) / 0.82)
        mx = cx + int(lift * 165 * scale)
        my = cy - int(lift * 145 * scale)
        mr = int(136 * scale)
        draw.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(248, 248, 252), outline=(250, 204, 21), width=5)
        for side in (-1, 1):
            draw.arc([mx + int(side * 48 * scale) - int(22 * scale), my - int(32 * scale), mx + int(side * 48 * scale) + int(22 * scale), my + int(4 * scale)], start=190, end=350, fill=(20, 20, 26), width=max(4, int(7 * scale)))
        draw.arc([mx - int(54 * scale), my + int(10 * scale), mx + int(54 * scale), my + int(76 * scale)], start=15, end=165, fill=(20, 20, 26), width=max(5, int(8 * scale)))

    elif vtype == "compass_direction":
        cx, cy = w // 2, int(h * 0.57)
        cr = int(195 * scale)
        draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(26, 28, 38), outline=(220, 224, 236), width=6)
        draw.ellipse([cx - int(cr * 0.86), cy - int(cr * 0.86), cx + int(cr * 0.86), cy + int(cr * 0.86)], outline=(85, 92, 112), width=2)
        # Cardinal N/E/S/W labels
        for txt, dx, dy in [("N", 0, -cr + int(34 * scale)), ("S", 0, cr - int(58 * scale)), ("E", cr - int(42 * scale), -int(14 * scale)), ("O", -cr + int(24 * scale), -int(14 * scale))]:
            draw.text((cx + dx - int(10 * scale), cy + dy), txt, font=fonts["badge"], fill=(250, 204, 21) if txt == "N" else (175, 182, 198))
        # Needle wobbles wildly at first, then locks sharply dead-north (-pi/2)!
        damping = max(0.0, 1.0 - p * 1.35)
        ang = -math.pi / 2.0 + math.sin(t_sec * 10.5) * 2.2 * damping
        nx = cx + int(math.cos(ang) * cr * 0.72)
        ny = cy + int(math.sin(ang) * cr * 0.72)
        sx = cx - int(math.cos(ang) * cr * 0.55)
        sy = cy - int(math.sin(ang) * cr * 0.55)
        px = -math.sin(ang) * 22 * scale
        py = math.cos(ang) * 22 * scale
        draw.polygon([(nx, ny), (cx + px, cy + py), (cx - px, cy - py)], fill=(254, 44, 85))
        draw.polygon([(sx, sy), (cx + px, cy + py), (cx - px, cy - py)], fill=(225, 230, 240))
        draw.ellipse([cx - int(16 * scale), cy - int(16 * scale), cx + int(16 * scale), cy + int(16 * scale)], fill=(250, 204, 21))

    elif vtype == "domino_effect":
        draw.rectangle([0, floor_y, w, h], fill=(46, 44, 54))
        n_dom = 6
        start_x = int(w * 0.14)
        spacing = int(w * 0.14)
        for di in range(n_dom):
            dx = start_x + di * spacing
            dh = int((95 + di * 36) * scale)
            dw = int((22 + di * 4) * scale)
            trigger = di * 0.13
            fall = max(0.0, min(1.0, (p - trigger) / 0.24))
            tilt = fall * 1.08 if di < n_dom - 1 else fall * 0.85
            # Pivot at bottom-right corner
            c, s_a = math.cos(tilt), math.sin(tilt)
            def rot(ox: float, oy: float) -> Tuple[float, float]:
                return (dx + ox * c - oy * s_a, floor_y + ox * s_a + oy * c)
            pts = [rot(-dw, -dh), rot(0, -dh), rot(0, 0), rot(-dw, 0)]
            col = (250, 204, 21) if di == n_dom - 1 else ((37, 244, 238) if di == 0 else (232, 236, 245))
            draw.polygon(pts, fill=col, outline=(20, 22, 30), width=3)

    else:
        # energy_gauge: Large animated battery + minimalist character
        draw.rectangle([0, floor_y, w, h], fill=(46, 44, 54))
        _draw_minimal_character(draw, int(w * 0.28), floor_y, scale * 1.2, bob=math.sin(t_sec * 3.0) * 3.0)

        bx0, by0 = int(w * 0.52), int(h * 0.43)
        bw, bh = int(w * 0.30), int(h * 0.28)
        # Battery cap
        draw.rounded_rectangle([bx0 + bw // 3, by0 - int(22 * scale), bx0 + (bw * 2) // 3, by0 + 4], radius=8, fill=(180, 185, 195))
        draw.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=24, fill=(28, 28, 38), outline=(210, 215, 225), width=5)

        fill_h = int((bh - int(24 * scale)) * max(0.05, g_val / 100.0))
        b_col = (225, 52, 48) if g_val < 30 else ((250, 188, 35) if g_val < 65 else (56, 218, 138))
        draw.rounded_rectangle([bx0 + int(12 * scale), by0 + bh - int(12 * scale) - fill_h, bx0 + bw - int(12 * scale), by0 + bh - int(12 * scale)], radius=14, fill=b_col)

        pct_str = f"{int(round(g_val))}%"
        bb = draw.textbbox((0, 0), pct_str, font=fonts["small"])
        draw.text((bx0 + (bw - (bb[2] - bb[0])) // 2, by0 + bh + int(24 * scale)), pct_str, font=fonts["small"], fill=(255, 255, 255))
        bb_l = draw.textbbox((0, 0), gauge_label, font=fonts["badge"])
        draw.text((bx0 + (bw - (bb_l[2] - bb_l[0])) // 2, by0 - int(66 * scale)), gauge_label, font=fonts["badge"], fill=(250, 204, 21))


def render_motion_explainer_video(
    script: Dict[str, Any],
    voice_key: str,
    music_preset: MusicPreset,
    music_volume: float,
    music_auto_duck: bool,
    pacing_speed: float,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
) -> Tuple[Path, Path, float]:
    """
    Renders a razor-sharp 30fps 2D vector motion-graphics video inspired by MoraleCachée:
    - Dark charcoal grid canvas shifting mood dynamically
    - Bold white/golden-yellow narrative captions at the top
    - Smooth 30fps animated 2D vector scenes (boiling pot, thermometer, minimalist character,
      popping warning pills, balance scale, growth curve, energy battery, glowing doors)
    - Small bottom-center @clip.rd watermark
    - Neural French voiceover + Auto-Ducked ambient background music
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    w, h = (720, 1280) if low_mem else (1080, 1920)
    scale = w / 1080.0
    fps = 30

    scenes = script.get("scenes") or []
    if not scenes:
        raise RuntimeError("Aucune scène générée pour la vidéo Morale 2D.")

    work_dir.mkdir(parents=True, exist_ok=True)
    fp = _find_bold_font_path()
    fonts = {
        "caption": ImageFont.truetype(fp, int(60 * scale)) if fp else ImageFont.load_default(),
        "small": ImageFont.truetype(fp, int(40 * scale)) if fp else ImageFont.load_default(),
        "badge": ImageFont.truetype(fp, int(28 * scale)) if fp else ImageFont.load_default(),
        "tiny": ImageFont.truetype(fp, int(22 * scale)) if fp else ImageFont.load_default(),
        "wm": ImageFont.truetype(fp, int(30 * scale)) if fp else ImageFont.load_default(),
    }

    # 1. Synthesize neural French voiceover for each scene & collect exact phrase timings
    voice_files: List[Path] = []
    scene_timeline: List[Dict[str, Any]] = []
    offset = 0.0

    for idx, sc in enumerate(scenes):
        narration = str(sc.get("narration") or "").strip()
        if not narration:
            continue
        v_mp3 = work_dir / f"m_voice_{idx:02d}.mp3"
        _, seg_dur, seg_phrases = synthesize_french_voiceover(
            text=narration,
            out_mp3=v_mp3,
            voice_key=voice_key,
            speed_multiplier=pacing_speed,
        )
        scene_dur = round(seg_dur + 0.22, 3)

        # Group short 3-word phrases into readable 6-8 word upper-screen sentences (MoraleCachée style!)
        display_blocks: List[Tuple[float, float, str]] = []
        if seg_phrases:
            buf_txt: List[str] = []
            b_start = seg_phrases[0].start
            b_end = seg_phrases[0].end
            for ph in seg_phrases:
                cand = (" ".join(buf_txt + [ph.text])).strip()
                if buf_txt and len(cand) > 46:
                    display_blocks.append((b_start, b_end, " ".join(buf_txt)))
                    buf_txt = [ph.text]
                    b_start = ph.start
                    b_end = ph.end
                else:
                    buf_txt.append(ph.text)
                    b_end = ph.end
            if buf_txt:
                display_blocks.append((b_start, max(b_end, seg_dur), " ".join(buf_txt)))
        else:
            display_blocks.append((0.0, seg_dur, narration))

        voice_files.append(v_mp3)
        scene_timeline.append(
            {
                "scene": sc,
                "start": offset,
                "duration": scene_dur,
                "blocks": display_blocks,
            }
        )
        offset += scene_dur

    total_duration = round(offset, 2)

    # 2. Stitch voiceover audio
    a_inputs: List[str] = []
    a_filters: List[str] = []
    for i, vf in enumerate(voice_files):
        a_inputs.extend(["-i", str(vf)])
        a_filters.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur=0.22[a{i}]")
    concat_in = "".join(f"[a{i}]" for i in range(len(voice_files)))
    a_filters.append(f"{concat_in}concat=n={len(voice_files)}:v=0:a=1[vo_all]")
    full_voice = work_dir / "morale_voice.wav"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            *a_inputs,
            "-filter_complex",
            ";".join(a_filters),
            "-map",
            "[vo_all]",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(full_voice),
        ],
        check=True,
        capture_output=True,
    )

    # 2b. Mix crisp MoraleCachée-style micro-SFX (pop on scene reveals & stacked pills, ding on finale!)
    from services.sfx import mix_sfx_events_into_wav

    morale_sfx: List[Tuple[float, str, float]] = [(0.04, "pop", 0.34)]
    for s_idx, entry in enumerate(scene_timeline):
        st = float(entry["start"])
        sd = float(entry["duration"])
        vtype = str(entry["scene"].get("visual_type") or "")
        if s_idx > 0:
            morale_sfx.append((max(0.0, st - 0.05), "whoosh", 0.26))
        if vtype == "stacked_pills":
            for pi in range(3):
                morale_sfx.append((round(st + sd * (pi * 0.22), 3), "pop", 0.32))
        elif vtype == "broken_chain":
            morale_sfx.append((round(st + sd * 0.52, 3), "boom", 0.36))
        elif s_idx == len(scene_timeline) - 1:
            morale_sfx.append((round(st + sd * 0.45, 3), "ding", 0.34))
    full_voice = mix_sfx_events_into_wav(full_voice, morale_sfx, work_dir / "morale_voice_sfx.wav")

    # 3. Prepare subtle atmospheric background music
    bgm_file = prepare_background_music(
        preset=music_preset,
        duration_sec=total_duration,
        add_sfx_hook=True,
        output_wav=work_dir / "morale_bgm.wav",
        title=str(script.get("title") or ""),
    )

    # 4. Stream 30fps crisp 2D vector frames directly into FFmpeg stdin pipe (fast & zero temp PNG bloat!)
    raw_video_mp4 = work_dir / "morale_visuals.mp4"
    ff_proc = subprocess.Popen(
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
            f"{w}x{h}",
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
            "21",
            "-pix_fmt",
            "yuv420p",
            str(raw_video_mp4),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    clean_wm = watermark_text.strip()
    assert ff_proc.stdin is not None

    try:
        for entry in scene_timeline:
            sc = entry["scene"]
            dur = entry["duration"]
            blocks = entry["blocks"]
            hi_words = list(sc.get("highlight_words") or [])
            mood = str(sc.get("mood") or "cool")
            n_frames = max(1, int(round(dur * fps)))

            for f_i in range(n_frames):
                local_t = f_i / fps
                p = f_i / max(1, n_frames - 1)

                img = Image.new("RGB", (w, h), (34, 34, 38))
                draw = ImageDraw.Draw(img)

                _draw_grid_background(draw, w, h, mood, p)
                _draw_scene_visual(draw, w, h, sc, p, entry["start"] + local_t, fonts, scale)

                # Active top narrative caption block
                active_text = blocks[-1][2]
                for bs, be, btxt in blocks:
                    if bs <= local_t <= be + 0.15:
                        active_text = btxt
                        break
                _draw_top_caption_block(draw, w, h, active_text, hi_words, fonts["caption"], scale)

                # Small bottom-center @clip.rd watermark
                if clean_wm:
                    wbb = draw.textbbox((0, 0), clean_wm, font=fonts["wm"])
                    wtw = wbb[2] - wbb[0]
                    wx = (w - wtw) // 2 - wbb[0]
                    wy = int(h * 0.915)
                    draw.text((wx, wy), clean_wm, font=fonts["wm"], fill=(235, 235, 240), stroke_width=2, stroke_fill=(0, 0, 0))

                ff_proc.stdin.write(img.tobytes())
    finally:
        ff_proc.stdin.close()

    stderr_out = ff_proc.stderr.read().decode("utf-8", errors="ignore") if ff_proc.stderr else ""
    if ff_proc.wait() != 0:
        raise RuntimeError(f"Erreur rendu 2D Motion : {stderr_out[-400:]}")

    # 5. Final mux: 30fps 2D visuals + Neural Voiceover + Auto-Ducked Background Music
    cmd = [ffmpeg_bin, "-y", "-i", str(raw_video_mp4), "-i", str(full_voice)]
    if bgm_file and bgm_file.exists():
        vol = max(0.05, min(0.45, music_volume))
        fade_out = max(0.5, total_duration - 0.8)
        cmd.extend(["-stream_loop", "-1", "-t", f"{total_duration:.2f}", "-i", str(bgm_file)])
        if music_auto_duck:
            af = (
                f"[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9,asplit=2[vm][vsc];"
                f"[2:a]volume={vol:.3f},afade=t=in:st=0:d=0.2,afade=t=out:st={fade_out:.2f}:d=0.8[bm];"
                f"[bm][vsc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=260[bd];"
                f"[vm][bd]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        else:
            af = (
                f"[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9[vm];"
                f"[2:a]volume={vol:.3f},afade=t=in:st=0:d=0.2,afade=t=out:st={fade_out:.2f}:d=0.8[bm];"
                f"[vm][bm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        cmd.extend(["-filter_complex", af, "-map", "0:v", "-map", "[aout]"])
    else:
        cmd.extend(["-filter_complex", "[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9[aout]", "-map", "0:v", "-map", "[aout]"])

    cmd.extend([
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        "-shortest",
        str(output_mp4),
    ])
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur mixage final Morale 2D : {res.stderr[-400:]}")

    subprocess.run(
        [ffmpeg_bin, "-y", "-ss", f"{min(2.5, total_duration * 0.25):.2f}", "-i", str(output_mp4), "-vframes", "1", "-q:v", "3", str(output_thumb)],
        capture_output=True,
        check=False,
    )
    return output_mp4, output_thumb, total_duration
