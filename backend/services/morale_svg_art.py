import os
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np
from PIL import Image

try:
    import resvg_py  # type: ignore
except Exception:
    resvg_py = None


_SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", _SVG_NS)


def _strip_tag_name(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _parse_num(val: Optional[str]) -> float:
    if not val:
        return 0.0
    m = re.search(r"[-+]?\d*\.?\d+", str(val))
    return float(m.group(0)) if m else 0.0


def _sanitize_svg_root(svg_text: str) -> Optional[ET.Element]:
    """
    Parses and cleans an AI-generated SVG:
    - Removes unsafe/text elements (<script>, <image>, <text>, <tspan>, <foreignObject>)
    - Strips opaque full-canvas background <rect> elements so the artwork sits seamlessly
      on top of our volumetric 3D studio stage with transparent alpha!
    """
    cleaned = svg_text.strip()
    cleaned = re.sub(r"^```(?:svg|xml|html)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    m = re.search(r"<svg\b[^>]*>.*</svg>", cleaned, re.S | re.I)
    if not m:
        return None
    cleaned = m.group(0)
    # Escape stray unescaped ampersands
    cleaned = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", cleaned)

    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError:
        return None

    if not root.attrib.get("viewBox"):
        root.attrib["viewBox"] = "0 0 800 800"
    root.attrib["width"] = "800"
    root.attrib["height"] = "800"

    banned = {"script", "image", "text", "tspan", "foreignobject", "animate", "animatetransform", "set"}

    def _clean_elem(parent: ET.Element) -> None:
        to_remove: List[ET.Element] = []
        for child in list(parent):
            tname = _strip_tag_name(child.tag)
            if tname in banned:
                to_remove.append(child)
                continue
            # Strip full-canvas opaque background rects (e.g. rect x=0 y=0 width=800 height=800)
            if tname == "rect":
                rw = _parse_num(child.attrib.get("width"))
                rh = _parse_num(child.attrib.get("height"))
                w_str = str(child.attrib.get("width") or "")
                h_str = str(child.attrib.get("height") or "")
                if (rw >= 700 and rh >= 700) or ("100%" in w_str and "100%" in h_str):
                    to_remove.append(child)
                    continue
            _clean_elem(child)
        for ch in to_remove:
            parent.remove(ch)

    _clean_elem(root)
    return root


def _rasterize_svg_element(root: ET.Element, size: int = 800) -> Optional[np.ndarray]:
    if resvg_py is None:
        return None
    try:
        svg_str = ET.tostring(root, encoding="unicode")
        png_bytes = resvg_py.svg_to_bytes(svg_string=svg_str, width=size, height=size)
        if not png_bytes or len(png_bytes) < 200:
            return None
        im = Image.open(BytesIO(png_bytes)).convert("RGBA")
        arr = np.asarray(im, dtype=np.uint8)
        if int(arr[:, :, 3].max()) < 15:
            return None
        return arr
    except Exception:
        return None


def _split_and_rasterize_layers(
    svg_text: str, size: int = 800, debug_dir: Optional[Path] = None, key: str = ""
) -> Optional[Dict[str, np.ndarray]]:
    """
    Splits a 3-layer SVG (<g id="bg">, <g id="subject">, <g id="fx">) into separate
    RGBA numpy arrays so morale_renderer.py can animate each layer independently at 30fps!
    """
    root = _sanitize_svg_root(svg_text)
    if root is None:
        return None

    if debug_dir is not None and key:
        try:
            debug_dir.mkdir(parents=True, exist_ok=True)
            (debug_dir / f"{key}.svg").write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
        except Exception:
            pass

    defs_elems: List[ET.Element] = []
    named_groups: Dict[str, ET.Element] = {}
    other_elems: List[ET.Element] = []

    for child in list(root):
        tname = _strip_tag_name(child.tag)
        if tname == "defs":
            defs_elems.append(child)
        elif tname == "g":
            gid = str(child.attrib.get("id") or "").strip().lower()
            if gid in ("bg", "background", "backdrop"):
                named_groups["bg"] = child
            elif gid in ("subject", "main", "hero", "character"):
                named_groups["subject"] = child
            elif gid in ("fx", "effects", "particles", "sparks", "glow"):
                named_groups["fx"] = child
            else:
                other_elems.append(child)
        else:
            other_elems.append(child)

    def _build_layer_svg(elems: List[ET.Element]) -> ET.Element:
        layer_root = ET.Element(
            f"{{{_SVG_NS}}}svg",
            {"viewBox": root.attrib.get("viewBox", "0 0 800 800"), "width": str(size), "height": str(size)},
        )
        for d in defs_elems:
            layer_root.append(d)
        for e in elems:
            layer_root.append(e)
        return layer_root

    layers: Dict[str, np.ndarray] = {}
    if "subject" in named_groups:
        if "bg" in named_groups:
            bg_arr = _rasterize_svg_element(_build_layer_svg([named_groups["bg"]]), size)
            if bg_arr is not None:
                layers["bg"] = bg_arr
        subj_elems = [named_groups["subject"]] + other_elems
        subj_arr = _rasterize_svg_element(_build_layer_svg(subj_elems), size)
        if subj_arr is not None:
            layers["subject"] = subj_arr
        if "fx" in named_groups:
            fx_arr = _rasterize_svg_element(_build_layer_svg([named_groups["fx"]]), size)
            if fx_arr is not None:
                layers["fx"] = fx_arr
    else:
        full_arr = _rasterize_svg_element(root, size)
        if full_arr is not None:
            layers["subject"] = full_arr

    if not layers:
        return None

    if debug_dir is not None and key and "subject" in layers:
        try:
            Image.fromarray(layers["subject"]).save(debug_dir / f"{key}_subject.png")
        except Exception:
            pass

    return layers


def _generate_single_scene_svg(
    akey: str,
    idx: int,
    sc: Dict[str, Any],
    topic: str,
    size: int,
    debug_dir: Optional[Path],
    visual_style: str = "morale_cachee",
) -> Optional[Dict[str, np.ndarray]]:
    """
    Requests ONE raw standalone <svg>...</svg> directly from Gemini 2.5 Flash (NO JSON wrapping ->
    zero quote-escaping failures, full output token budget, 100% per-scene reliability!).
    Adapts palette & drawing style to the chosen Morale 2D visual universe:
    - morale_cachee: tactile Kurzgesagt x MoraleCachée shaded flat-2D vector art
    - paper_mono: editorial charcoal ink (#18181D) on cream paper + single strategic gold/crimson accent
    - neon_grid: luminous neon magenta/violet/cyan glowing silhouettes & wireframe on dark void
    """
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    narration = str(sc.get("narration") or "").strip()
    mood = str(sc.get("mood") or "cool").strip()
    idea = str(sc.get("art_prompt") or "").strip()

    if visual_style == "paper_mono":
        style_header = (
            'Design ONE ultra-clean editorial monochrome ink-on-paper 2D vector SVG illustration '
            '(style @moneyinmono / @silencecapital, viewBox="0 0 800 800") that LITERALLY depicts this exact scene.'
        )
        mood_accents = {
            "cool": "crisp charcoal ink (#18181D), warm parchment highlights (#FAF7F0), slate gray (#4B5563), single gold accent (#D97706)",
            "warm": "crisp charcoal ink (#18181D), warm ivory fills (#FFFDF8), single amber-gold pop (#D97706)",
            "danger": "crisp charcoal ink (#18181D), ivory fills (#FAF7F0), single vivid crimson pop (#DC2626)",
            "gold": "crisp charcoal ink (#18181D), ivory fills (#FFFBEB), single emerald (#059669) or gold (#D97706) pop",
        }.get(mood, "crisp charcoal ink (#18181D), ivory fills (#FAF7F0), single gold accent (#D97706)")
        contrast_rule = (
            '2. **EDITORIAL INK ON CREAM PAPER**: Placed on a warm light cream paper background (#F4F0E8), so use '
            'bold dark charcoal outlines (stroke="#18181D" stroke-width="5..8"), clean cream/white or soft gray interior '
            'fills, and ONLY ONE vivid accent color for the key focal symbol (arrow, coin, flame, highlight)!'
        )
    elif visual_style == "neon_grid":
        style_header = (
            'Design ONE striking neon synthwave glowing 2D vector SVG illustration '
            '(style @jay.story15, viewBox="0 0 800 800") that LITERALLY depicts this exact scene.'
        )
        mood_accents = "luminous neon magenta (#F43F9E), electric violet (#A855F7), hot pink (#EC4899), crisp neon white (#FFFFFF), cyan rim (#38BDF8)"
        contrast_rule = (
            '2. **LUMINOUS NEON ON OBSIDIAN VOID**: Placed on pure dark purple-black (#07040F), so EVERY shape MUST '
            'glow brightly using neon violet/magenta fills, crisp white cores (#FFFFFF), and bright glowing outlines!'
        )
    else:
        style_header = (
            'Design ONE stunning, award-winning Kurzgesagt x MoraleCachée tactile flat-2D vector SVG illustration '
            '(viewBox="0 0 800 800") that LITERALLY and UNMISTAKABLY depicts this exact scene.'
        )
        mood_accents = {
            "cool": "electric cyan (#38BDF8), crisp white (#F8FAFC), warm slate (#94A3B8), coral red alert (#FF4B4B)",
            "warm": "warm amber (#F59E0B), soft cream (#FEF3C7), crisp white (#F8FAFC), coral red accent (#FF4B4B)",
            "danger": "bright coral red (#FF4B4B), crimson (#F43F5E), glowing amber (#FBBF24), crisp white (#F8FAFC)",
            "gold": "radiant gold (#FDE047), warm amber (#F59E0B), ivory white (#FFFBEB), emerald accent (#34D399)",
        }.get(mood, "electric cyan (#38BDF8), radiant gold (#FDE047), crisp white (#F8FAFC)")
        contrast_rule = (
            '2. **HIGH-CONTRAST TACTILE STUDIO COLORS (NEVER BLACK-ON-BLACK!)**: Placed on a rich studio backdrop, so EVERY '
            'object and character MUST be tactile, smoothly shaded with <linearGradient>/<radialGradient> fills, clean off-white '
            '(#F8FAFC) or vibrant colors, and crisp highlights so it reads effortlessly on an iPhone screen!'
        )

    prompt = (
        f'{style_header}\n\n'
        f'TOPIC: "{topic}"\n'
        f'SCENE #{idx + 1} SPOKEN NARRATION: "{narration}"\n'
        f'VISUAL CONCEPT TO DRAW: "{idea}"\n'
        f'PALETTE: {mood_accents}\n\n'
        'STRICT RULES:\n'
        '1. **100% TRANSPARENT BACKGROUND**: NEVER draw a full-canvas background <rect>! Leave outer canvas transparent.\n'
        f'{contrast_rule}\n'
        '3. **LARGE HERO FRAMING**: Fill 75%-85% of the 800x800 canvas (centered around x=400, y=420) with 35-65 clean '
        'vector shapes so the metaphor reads in 0.5 seconds.\n'
        '4. **EXACT 3 LAYER GROUPS** (all gradients in <defs>):\n'
        '   - <g id="bg">: soft circular halo, stylized platform/horizon or subtle backdrop elements.\n'
        '   - <g id="subject">: main literal characters & key visual props (expressive geometric human figures, '
        'objects from the story, puzzle pieces, clocks, coins, doors, shields, pathways, etc.).\n'
        '   - <g id="fx">: floating sparks, particles, motion lines, ripples, warning triangle or checkmark icons.\n'
        '5. **ZERO <text> OR <tspan>**: Pure visual storytelling — NO letters, NO words, NO numbers!\n'
        '6. Output ONLY raw valid SVG XML starting with <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800"> '
        'and ending with </svg>. No markdown fences, no commentary.'
    )

    for attempt in range(2):
        raw_svg = ""
        if gemini_key:
            model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            try:
                with httpx.Client(timeout=48.0) as client:
                    r = client.post(
                        url,
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {
                                "temperature": 0.55 if attempt == 0 else 0.35,
                                "maxOutputTokens": 4096,
                            },
                        },
                    )
                    if r.status_code == 200:
                        raw_svg = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            except Exception:
                raw_svg = ""

        if not raw_svg and openai_key:
            model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            try:
                with httpx.Client(timeout=48.0) as client:
                    r = client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {openai_key}"},
                        json={
                            "model": model,
                            "messages": [{"role": "user", "content": prompt}],
                        },
                    )
                    if r.status_code == 200:
                        raw_svg = r.json()["choices"][0]["message"]["content"]
            except Exception:
                raw_svg = ""

        if raw_svg:
            layers = _split_and_rasterize_layers(raw_svg, size=size, debug_dir=debug_dir, key=akey)
            if layers:
                return layers

    return None


def generate_layered_morale_svgs(
    art_scenes: List[Tuple[str, int, Dict[str, Any]]],
    topic: str,
    size: int = 800,
    debug_dir: Optional[Path] = None,
    visual_style: str = "morale_cachee",
) -> Dict[str, Dict[str, np.ndarray]]:
    """
    Generates ALL bespoke 3-layer 2D animated vector illustrations for a Morale 2D video in parallel
    using raw standalone SVG responses (zero JSON escaping failures, zero watermarks, zero rate limits!).
    """
    if resvg_py is None or not art_scenes:
        return {}
    if not os.getenv("GEMINI_API_KEY", "").strip() and not os.getenv("OPENAI_API_KEY", "").strip():
        return {}

    result: Dict[str, Dict[str, np.ndarray]] = {}
    with ThreadPoolExecutor(max_workers=min(3, len(art_scenes))) as pool:
        futs = [
            (akey, pool.submit(_generate_single_scene_svg, akey, idx, sc, topic, size, debug_dir, visual_style))
            for (akey, idx, sc) in art_scenes
        ]
        for akey, fut in futs:
            try:
                layers = fut.result(timeout=75)
                if layers:
                    result[akey] = layers
            except Exception:
                pass
    return result
