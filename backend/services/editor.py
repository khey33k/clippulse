import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from models import (
    CaptionStyle,
    FramingMode,
    MusicPreset,
    TitleOverlayMode,
    TranscriptSegment,
)
from services.music import prepare_background_music


def resolve_ffmpeg_bin() -> str:
    full_brew = Path("/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg")
    if full_brew.exists():
        return str(full_brew)
    return shutil.which("ffmpeg") or "ffmpeg"


@lru_cache(maxsize=1)
def ffmpeg_supports_ass() -> bool:
    try:
        res = subprocess.run(
            [resolve_ffmpeg_bin(), "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        return bool(re.search(r"\bass\b", res.stdout))
    except Exception:
        return False


@lru_cache(maxsize=1)
def ffmpeg_supports_videotoolbox() -> bool:
    """Probes whether Apple Silicon hardware H.264 (h264_videotoolbox) is live & usable."""
    if os.getenv("DISABLE_HW_ENCODE") == "1":
        return False
    try:
        res = subprocess.run(
            [
                resolve_ffmpeg_bin(),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=128x128:d=0.1:r=10",
                "-c:v",
                "h264_videotoolbox",
                "-b:v",
                "500k",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        return res.returncode == 0
    except Exception:
        return False


def _ass_time(seconds: float) -> str:
    sec = max(0.0, seconds)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return (
        text.replace("\\", "")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\n", " ")
        .strip()
    )


def _escape_ffmpeg_path(path: Path) -> str:
    raw = str(path.resolve())
    return raw.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _find_bold_font_path() -> Optional[str]:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/HelveticaNeue.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def _wrap_text_lines(text: str, draw, font, max_width: int, max_lines: int = 2) -> List[str]:
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        bb = draw.textbbox((0, 0), candidate, font=font)
        if (bb[2] - bb[0]) <= max_width or len(lines) >= max_lines - 1:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


_EMOJI_KEYWORD_MAP: List[Tuple[Tuple[str, ...], str]] = [
    (("mort", "mourir", "tuer", "cadavre", "tombe", "enfer"), "💀"),
    (("danger", "risque", "risqué", "attention", "piège", "accident", "urgence", "grave"), "⚠️"),
    (("feu", "chaud", "brûl", "explos", "incroyable", "dingue", "fou", "folle", "hallucin", "monstre"), "🔥"),
    (("argent", "million", "milliard", "euro", "dollar", "riche", "fortune", "cash", "salaire", "payer", "cher"), "💰"),
    (("cerveau", "mental", "mindset", "psycholog", "intellect", "pensée", "discipline", "focus"), "🧠"),
    (("secret", "caché", "cacher", "confidentiel", "personne sait", "jamais dit"), "🤫"),
    (("choc", "choqu", "impossible", "jamais vu", "vraiment", "hallucine"), "🤯"),
    (("peur", "frousse", "terreur", "panique", "cauchemar", "horreur", "effray"), "😱"),
    (("pleur", "larme", "triste", "douleur", "souffr", "malheur"), "😭"),
    (("colère", "énerv", "rage", "haine", "furieux", "gueule", "casse"), "😡"),
    (("foot", "football", "ballon", "stade", "but", "match", "penalty", "dribble"), "⚽"),
    (("champion", "victoire", "gagner", "gagné", "trophée", "record", "numéro un", "meilleur"), "🏆"),
    (("roi", "reine", "légende", "goat", "boss", "empire", "trône"), "👑"),
    (("famille", "père", "mère", "enfant", "fils", "fille", "frère", "amour", "coeur"), "❤️"),
    (("trahison", "trahir", "mentir", "mensonge", "rupture", "quitter", "abandon"), "💔"),
    (("glacier", "neige", "froid", "gelé", "glace"), "❄️"),
    (("montagne", "sommet", "pente", "alpinis", "escalad", "vide"), "🏔️"),
    (("temps", "heure", "seconde", "minute", "retard", "trop tard", "nuit"), "⏳"),
    (("police", "prison", "cellule", "arrestation", "perquisition", "braquage", "voler"), "🚔"),
    (("combat", "boxe", "frapp", "bataille", "guerre", "force", "entraînement"), "🥊"),
    (("avion", "voler", "pilote", "décoll", "crash"), "✈️"),
    (("voiture", "vitesse", "course", "drift", "moteur", "bolide"), "🏎️"),
    (("musique", "rap", "son", "album", "refrain", "studio", "concert"), "🎵"),
    (("idée", "vérité", "leçon", "astuce", "comprendre", "révélation"), "💡"),
    (("regarde", "observe", "yeux", "voir", "remarqu", "détail"), "👀"),
    (("objectif", "cible", "réussir", "succès", "travail", "effort"), "🎯"),
    (("énergie", "rapide", "puissant", "éclair", "choc", "vitesse"), "⚡"),
    (("diamant", "luxe", "or", "précieux", "rare"), "💎"),
]


def _pick_chunk_emoji(words: List[str], prev_emoji: str = "") -> str:
    """Picks at most 1 contextually relevant viral emoji for a 2-3 word caption chunk."""
    joined = " ".join(words).lower()
    for stems, emoji in _EMOJI_KEYWORD_MAP:
        if any(st in joined for st in stems):
            if emoji == prev_emoji:
                return ""
            return emoji
    return ""


def _find_emoji_font_path() -> Optional[str]:
    for path in (
        "/System/Library/Fonts/Apple Color Emoji.ttc",
        "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    ):
        if Path(path).exists():
            return path
    return None


def _detect_trailing_speech_end(
    video_path: Path,
    clip_start: float,
    clip_end: float,
    segments: List[TranscriptSegment],
) -> float:
    """Finds the tightest end timestamp right after the last spoken word for seamless TikTok looping."""
    raw_len = max(4.0, clip_end - clip_start)
    # 1. Prefer transcript end if speech finishes near clip_end
    spoken_ends = [
        float(s.end)
        for s in segments
        if s.text.strip() and s.end > clip_start + 3.0 and s.end <= clip_end
    ]
    if spoken_ends:
        last_word_end = max(spoken_ends)
        if clip_end - last_word_end > 0.35 and (last_word_end - clip_start) >= max(4.2, raw_len * 0.70):
            return min(clip_end, last_word_end + 0.14)

    # 2. Fallback: FFmpeg silencedetect on the last 3.5 seconds
    ffmpeg_bin = resolve_ffmpeg_bin()
    probe_start = max(clip_start, clip_end - 3.5)
    probe_dur = max(0.5, clip_end - probe_start)
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-ss",
                f"{probe_start:.3f}",
                "-t",
                f"{probe_dur:.3f}",
                "-i",
                str(video_path),
                "-af",
                "silencedetect=noise=-34dB:d=0.25",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        starts = [float(m.group(1)) for m in re.finditer(r"silence_start:\s*([0-9.]+)", res.stderr or "")]
        ends = [float(m.group(1)) for m in re.finditer(r"silence_end:\s*([0-9.]+)", res.stderr or "")]
        if starts and len(starts) > len(ends):
            # Silence runs right until the end of the clip -> trim cleanly!
            cut_at = probe_start + starts[-1] + 0.10
            if cut_at > clip_start + 4.5 and cut_at < clip_end - 0.18:
                return cut_at
    except Exception:
        pass
    return clip_end


def _build_caption_chunks(
    segments: List[TranscriptSegment],
    clip_start: float,
    clip_end: float,
    pacing_speed: float,
) -> List[Tuple[float, float, List[str], int]]:
    """
    Returns strictly non-overlapping (start_sec, end_sec, chunk_words, active_word_index)
    covering the full clip duration with zero overlapping timestamps.
    """
    max_rel = max(0.5, (clip_end - clip_start) / pacing_speed)

    relevant = sorted(
        [
            s
            for s in segments
            if s.text.strip() and s.end > clip_start and s.start < clip_end
        ],
        key=lambda s: s.start,
    )

    clamped_segs: List[Tuple[float, float, str]] = []
    for i, seg in enumerate(relevant):
        r_start = max(0.0, (seg.start - clip_start) / pacing_speed)
        r_end = min(max_rel, (seg.end - clip_start) / pacing_speed)
        if i + 1 < len(relevant):
            next_start = max(0.0, (relevant[i + 1].start - clip_start) / pacing_speed)
            r_end = min(r_end, next_start)
        if r_end > r_start + 0.08:
            clamped_segs.append((r_start, r_end, seg.text))

    items: List[Tuple[float, float, List[str], int]] = []
    cursor_end = 0.0

    for rel_start, rel_end, raw_text in clamped_segs:
        rel_start = max(rel_start, cursor_end)
        if rel_end <= rel_start + 0.08:
            continue

        words = re.findall(r"\S+", _escape_ass_text(raw_text))
        if not words:
            continue

        chunks: List[List[str]] = []
        buf: List[str] = []
        buf_len = 0
        for w in words:
            if buf and (len(buf) >= 3 or buf_len + len(w) > 19):
                chunks.append(buf)
                buf = [w]
                buf_len = len(w)
            else:
                buf.append(w)
                buf_len += len(w) + 1
        if buf:
            chunks.append(buf)

        total_chars = sum(max(1, sum(len(w) for w in ch)) for ch in chunks)
        t_pos = rel_start
        seg_span = rel_end - rel_start

        for chunk_words in chunks:
            ch_chars = max(1, sum(len(w) for w in chunk_words))
            chunk_dur = seg_span * (ch_chars / total_chars)
            c_start = t_pos
            c_end = min(rel_end, c_start + chunk_dur)
            t_pos = c_end

            if c_end <= c_start + 0.06:
                continue

            word_chars = sum(max(1, len(w)) for w in chunk_words)
            w_pos = c_start
            for active_i, token in enumerate(chunk_words):
                w_dur = (c_end - c_start) * (max(1, len(token)) / word_chars)
                w_start = w_pos
                w_end = (
                    c_end
                    if active_i == len(chunk_words) - 1
                    else min(c_end, w_start + w_dur)
                )
                w_pos = w_end
                if w_end > w_start + 0.04:
                    items.append(
                        (round(w_start, 3), round(w_end, 3), chunk_words, active_i)
                    )
                    cursor_end = max(cursor_end, round(w_end, 3))

    clean_items: List[Tuple[float, float, List[str], int]] = []
    for s_t, e_t, words, active_i in items:
        if clean_items and s_t < clean_items[-1][1]:
            s_t = clean_items[-1][1]
        if e_t > s_t + 0.03:
            clean_items.append((s_t, e_t, words, active_i))

    return clean_items


def generate_tiktok_ass_file(
    segments: List[TranscriptSegment],
    clip_start: float,
    clip_end: float,
    pacing_speed: float,
    caption_style: CaptionStyle,
    hook_text: str,
    title_overlay_mode: TitleOverlayMode,
    watermark_text: str,
    output_ass: Path,
    has_series_badge: bool = False,
    subtitle_emojis: bool = True,
) -> Path:
    style_configs = {
        "hormozi": {
            "font": "DejaVu Sans",
            "size": 76,
            "primary": "&H00FFFFFF",
            "highlight": "&H0026E9FF",
            "outline": "&H00000000",
            "back": "&H90000000",
            "border_style": 1,
            "outline_w": 7,
            "shadow": 3,
            "upper": True,
        },
        "luxury_white": {
            "font": "DejaVu Sans",
            "size": 68,
            "primary": "&H00FFFFFF",
            "highlight": "&H003BB9F4",
            "outline": "&H00000000",
            "back": "&H80000000",
            "border_style": 1,
            "outline_w": 3,
            "shadow": 4,
            "upper": False,
        },
        "mrbeast": {
            "font": "DejaVu Sans",
            "size": 80,
            "primary": "&H00FFFFFF",
            "highlight": "&H0035E6A3",
            "outline": "&H00000000",
            "back": "&HA0000000",
            "border_style": 1,
            "outline_w": 8,
            "shadow": 4,
            "upper": True,
        },
        "neon": {
            "font": "DejaVu Sans",
            "size": 74,
            "primary": "&H00FFFFFF",
            "highlight": "&H00EEF425",
            "outline": "&H00552CFE",
            "back": "&H80000000",
            "border_style": 1,
            "outline_w": 6,
            "shadow": 2,
            "upper": True,
        },
        "minimal": {
            "font": "DejaVu Sans",
            "size": 60,
            "primary": "&H00F4F4F5",
            "highlight": "&H00FFFFFF",
            "outline": "&H0012121B",
            "back": "&HA809090E",
            "border_style": 3,
            "outline_w": 10,
            "shadow": 0,
            "upper": False,
        },
    }

    cfg = style_configs.get(caption_style, style_configs["hormozi"])
    final_dur = max(1.0, (clip_end - clip_start) / pacing_speed)

    hook_margin_v = 248 if has_series_badge else 210
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{cfg['font']},{cfg['size']},{cfg['primary']},{cfg['highlight']},{cfg['outline']},{cfg['back']},-1,0,0,0,100,100,0,0,{cfg['border_style']},{cfg['outline_w']},{cfg['shadow']},2,75,75,410,1
Style: HookBanner,{cfg['font']},50,&H00FFFFFF,&H00FFFFFF,&H00552CFE,&HD8552CFE,-1,0,0,0,100,100,0,0,3,16,0,8,80,80,{hook_margin_v},1
Style: Watermark,{cfg['font']},34,&H40FFFFFF,&H40FFFFFF,&H60000000,&H00000000,-1,0,0,0,100,100,1,0,1,3,1,2,40,40,125,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: List[str] = []

    if title_overlay_mode != "none" and hook_text.strip():
        clean_hook = _escape_ass_text(hook_text)
        hook_end = final_dur if title_overlay_mode == "full_video" else min(3.5, max(1.5, final_dur))
        events.append(
            f"Dialogue: 1,{_ass_time(0.05)},{_ass_time(hook_end)},HookBanner,,0,0,0,,"
            f"{{\\fad(120,200)}}{clean_hook}"
        )

    if watermark_text.strip():
        clean_wm = _escape_ass_text(watermark_text.strip())
        events.append(
            f"Dialogue: 2,{_ass_time(0.0)},{_ass_time(final_dur)},Watermark,,0,0,0,,{clean_wm}"
        )

    if caption_style != "none":
        last_chunk_key = None
        last_emoji = ""
        current_emoji = ""
        for w_start, w_end, chunk_words, active_i in _build_caption_chunks(
            segments, clip_start, clip_end, pacing_speed
        ):
            chunk_key = tuple(chunk_words)
            if chunk_key != last_chunk_key:
                last_chunk_key = chunk_key
                current_emoji = _pick_chunk_emoji(chunk_words, last_emoji) if subtitle_emojis else ""
                if current_emoji:
                    last_emoji = current_emoji
            rendered_tokens: List[str] = []
            for w_idx, token in enumerate(chunk_words):
                display = token.upper() if cfg["upper"] else token
                if w_idx == active_i:
                    rendered_tokens.append(
                        f"{{\\c{cfg['highlight']}\\t(0,85,\\fscx115\\fscy115)\\t(85,180,\\fscx107\\fscy107)}}{display}{{\\r}}"
                    )
                else:
                    rendered_tokens.append(display)
            line = " ".join(rendered_tokens)
            if current_emoji:
                line = f"{line} {current_emoji}"
            events.append(
                f"Dialogue: 0,{_ass_time(w_start)},{_ass_time(w_end)},Caption,,0,0,0,,{line}"
            )

    output_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return output_ass


def _find_serif_font_path() -> Optional[str]:
    for candidate in (
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/NewYork.ttf",
        "/System/Library/Fonts/Supplemental/Baskerville.ttc",
        "/System/Library/Fonts/Palatino.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    ):
        if Path(candidate).exists():
            return candidate
    return _find_bold_font_path()


def _build_sport_outro_png(
    watermark_text: str,
    overlay_dir: Path,
    golden: bool = False,
) -> Optional[Path]:
    """
    Renders a sleek glowing brand outro on pure #000000 black (inspired by @visiioner's
    signature closing frame) so viewers instantly remember & follow the account!
    """
    clean_wm = re.sub(
        r"[^\w\s@._\-À-ÖØ-öø-ÿŒœ]", "", (watermark_text or "").strip()
    ).strip()
    if not clean_wm:
        return None
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont  # type: ignore
    except ImportError:
        return None

    overlay_dir.mkdir(parents=True, exist_ok=True)
    serif_fp = _find_serif_font_path() or _find_bold_font_path()
    font = ImageFont.truetype(serif_fp, 44) if serif_fp else ImageFont.load_default()
    spaced = " ".join(list(clean_wm.upper()))

    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 255))
    glow = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    bb = gdraw.textbbox((0, 0), spaced, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (1080 - tw) // 2 - bb[0]
    ty = (1920 - th) // 2 - bb[1]

    glow_col = (246, 206, 118, 220) if golden else (255, 255, 255, 205)
    main_col = (255, 238, 196, 250) if golden else (246, 248, 252, 250)
    gdraw.text((tx, ty), spaced, font=font, fill=glow_col)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=16))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)
    draw.text((tx, ty), spaced, font=font, fill=main_col)

    out_p = overlay_dir / "sport_brand_outro.png"
    img.save(out_p)
    return out_p


def _build_concat_caption_stream(
    segments: List[TranscriptSegment],
    clip_start: float,
    clip_end: float,
    pacing_speed: float,
    final_duration: float,
    caption_style: CaptionStyle,
    hook_text: str,
    title_overlay_mode: TitleOverlayMode,
    watermark_text: str,
    overlay_dir: Path,
    has_series_badge: bool = False,
    subtitle_emojis: bool = True,
    strip_band: Optional[Tuple[int, int]] = None,
    hook_card_style: str = "white_card",  # "white_card", "matte_gray", "crimson_live", "minimal_sport"
    caption_y: int = 1410,
    watermark_style: str = "standard",  # "standard", "spaced_white", "spaced_gold"
    use_serif_luxury: bool = False,
) -> Tuple[Optional[Path], Optional[Tuple[Path, float, float]], Optional[Path]]:
    """
    Universal, zero-overlap, unlimited-duration subtitle + title + watermark renderer
    for FFmpeg builds without libass:
    Returns:
      - captions.ffconcat (strictly non-overlapping bottom karaoke captions)
      - hook_overlay (optional top title banner PNG + start/end times)
      - watermark_png (optional permanent bottom-center small watermark PNG like @clip.rd)
    """
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except ImportError:
        return None, None, None

    overlay_dir.mkdir(parents=True, exist_ok=True)
    font_path = _find_bold_font_path()
    serif_font_path = _find_serif_font_path()

    def load_font(size: int, serif: bool = False):
        fp = serif_font_path if (serif and serif_font_path) else font_path
        return ImageFont.truetype(fp, size) if fp else ImageFont.load_default()

    # 1. Permanent Bottom-Center Small Watermark (standard OR spaced golden/white luxury sport signature)
    watermark_png: Optional[Path] = None
    if watermark_text.strip():
        clean_wm = re.sub(
            r"[^\w\s@._\-À-ÖØ-öø-ÿŒœ]", "", watermark_text.strip()
        ).strip()
        if clean_wm:
            from PIL import ImageFilter  # type: ignore

            wm_img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            wm_draw = ImageDraw.Draw(wm_img)
            if watermark_style in ("spaced_white", "spaced_gold"):
                disp_wm = " ".join(list(clean_wm.upper()))
                wm_font = load_font(26, serif=True)
                bb = wm_draw.textbbox((0, 0), disp_wm, font=wm_font)
                tw = bb[2] - bb[0]
                tx = (1080 - tw) // 2 - bb[0]
                ty = 1608 - bb[1]
                glow_col = (244, 198, 102, 190) if watermark_style == "spaced_gold" else (255, 255, 255, 165)
                fill_col = (252, 232, 182, 235) if watermark_style == "spaced_gold" else (244, 246, 250, 225)
                glow_l = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
                ImageDraw.Draw(glow_l).text((tx, ty), disp_wm, font=wm_font, fill=glow_col)
                glow_l = glow_l.filter(ImageFilter.GaussianBlur(radius=9))
                wm_img = Image.alpha_composite(wm_img, glow_l)
                wm_draw = ImageDraw.Draw(wm_img)
                wm_draw.text((tx, ty), disp_wm, font=wm_font, fill=fill_col)
            else:
                wm_font = load_font(30)
                bb = wm_draw.textbbox((0, 0), clean_wm, font=wm_font)
                tw = bb[2] - bb[0]
                tx = (1080 - tw) // 2 - bb[0]
                ty = 1755 - bb[1]
                # Subtle shadow + crisp small bottom-center signature
                wm_draw.text(
                    (tx, ty + 2),
                    clean_wm,
                    font=wm_font,
                    fill=(0, 0, 0, 150),
                    stroke_width=3,
                    stroke_fill=(0, 0, 0, 150),
                )
                wm_draw.text(
                    (tx, ty),
                    clean_wm,
                    font=wm_font,
                    fill=(255, 255, 255, 200),
                    stroke_width=2,
                    stroke_fill=(0, 0, 0, 175),
                )
            watermark_png = overlay_dir / "watermark.png"
            wm_img.save(watermark_png)

    # 2. Top Title / Hook Card PNG (native viral TikTok white card / matte reportage card / sport live banner)
    hook_overlay: Optional[Tuple[Path, float, float]] = None
    if title_overlay_mode != "none" and hook_text.strip():
        from PIL import ImageFilter  # type: ignore

        clean_hook = re.sub(
            r"[^\w\s!?.,:'’()\-€$%#/+@À-ÖØ-öø-ÿŒœ]", "", hook_text.strip()
        ).strip()
        clean_hook = re.sub(r"\s+", " ", clean_hook) or "Ce passage change tout"

        img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        is_card = hook_card_style in ("white_card", "matte_gray")
        is_minimal_sport = hook_card_style == "minimal_sport"
        max_lines_hook = 3 if is_card else 2
        max_w_hook = 820 if is_card else 860
        font_size = 42 if is_minimal_sport else (44 if is_card else 46)
        hook_font = load_font(font_size)
        lines = _wrap_text_lines(clean_hook, draw, hook_font, max_width=max_w_hook, max_lines=max_lines_hook) or ["Ce passage change tout"]
        while font_size > 28:
            max_line_w = max(
                draw.textbbox((0, 0), ln, font=hook_font)[2]
                - draw.textbbox((0, 0), ln, font=hook_font)[0]
                for ln in lines
            )
            if max_line_w <= max_w_hook:
                break
            font_size -= 3
            hook_font = load_font(font_size)
            lines = _wrap_text_lines(clean_hook, draw, hook_font, max_width=max_w_hook, max_lines=max_lines_hook) or ["Ce passage change tout"]

        line_metrics = [draw.textbbox((0, 0), ln, font=hook_font) for ln in lines]
        max_tw = max((bb[2] - bb[0]) for bb in line_metrics)
        line_heights = [(bb[3] - bb[1]) for bb in line_metrics]
        line_gap = 14 if is_card else 12
        total_th = sum(line_heights) + line_gap * max(0, len(lines) - 1)

        pad_x = 42 if is_card else 38
        pad_y = 26 if is_card else 22
        x0 = (1080 - max_tw) // 2 - pad_x
        x1 = (1080 + max_tw) // 2 + pad_x
        if hook_card_style == "matte_gray":
            y0 = 265
        elif is_minimal_sport:
            # Clean 1-line minimalist sport title above the centered square/4:5 video (@ab.ftbl / @avr.2208)
            y0 = 265
        elif has_series_badge:
            y0 = 232
        else:
            y0 = 188 if is_card else 195
        y1 = y0 + total_th + pad_y * 2

        if is_minimal_sport:
            # Pure minimalist white text with subtle shadow — ZERO bulky banner box!
            text_fill = (252, 252, 255, 248)
        elif hook_card_style == "white_card":
            # Native viral TikTok white rounded card (@actus.magazine / @succes.et.vision / @documentaire2026)
            sh = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle([x0, y0 + 8, x1, y1 + 8], radius=30, fill=(0, 0, 0, 130))
            sh = sh.filter(ImageFilter.GaussianBlur(radius=10))
            img = Image.alpha_composite(img, sh)
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle([x0, y0, x1, y1], radius=30, fill=(250, 250, 252, 248))
            text_fill = (18, 20, 26, 255)
        elif hook_card_style == "matte_gray":
            # Soft warm-silver rounded story box (@reportagefr8 signature!)
            sh = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle([x0, y0 + 6, x1, y1 + 6], radius=26, fill=(0, 0, 0, 145))
            sh = sh.filter(ImageFilter.GaussianBlur(radius=8))
            img = Image.alpha_composite(img, sh)
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle([x0, y0, x1, y1], radius=26, fill=(214, 212, 208, 242))
            text_fill = (18, 19, 24, 255)
        else:
            # High-energy sport broadcast banner
            draw.rounded_rectangle([x0, y0 + 6, x1, y1 + 6], radius=26, fill=(0, 0, 0, 145))
            draw.rounded_rectangle([x0, y0, x1, y1], radius=26, fill=(254, 44, 85, 244))
            text_fill = (255, 255, 255, 255)

        cur_y = y0 + pad_y
        for idx, ln in enumerate(lines):
            bb = line_metrics[idx]
            lw = bb[2] - bb[0]
            tx_h = (1080 - lw) // 2 - bb[0]
            ty_h = cur_y - bb[1]
            if is_minimal_sport:
                draw.text((tx_h, ty_h + 3), ln, font=hook_font, fill=(0, 0, 0, 215), stroke_width=3, stroke_fill=(0, 0, 0, 195))
                draw.text((tx_h, ty_h), ln, font=hook_font, fill=text_fill, stroke_width=2, stroke_fill=(0, 0, 0, 180))
            else:
                draw.text((tx_h, ty_h), ln, font=hook_font, fill=text_fill)
            cur_y += line_heights[idx] + line_gap

        hook_png = overlay_dir / "hook_banner.png"
        img.save(hook_png)
        hook_end = (
            final_duration
            if title_overlay_mode == "full_video"
            else min(4.0 if is_card else 3.5, max(1.5, final_duration))
        )
        hook_overlay = (hook_png, 0.05, hook_end)

    # 3. Karaoke Subtitle ffconcat Stream (100% non-overlapping, unlimited length)
    if caption_style == "none":
        return None, hook_overlay, watermark_png

    chunks = _build_caption_chunks(segments, clip_start, clip_end, pacing_speed)
    if not chunks:
        return None, hook_overlay, watermark_png

    palette = {
        "hormozi": {"hi_fill": (253, 224, 71, 255), "pill": None, "upper": True},
        "luxury_white": {"hi_fill": (244, 185, 59, 255), "pill": None, "upper": bool(use_serif_luxury)},
        "mrbeast": {"hi_fill": (12, 12, 18, 255), "pill": (163, 230, 53, 255), "upper": True},
        "neon": {"hi_fill": (37, 244, 238, 255), "pill": None, "upper": True},
        "minimal": {"hi_fill": (255, 255, 255, 255), "pill": (14, 14, 22, 225), "upper": False},
    }
    style_cfg = palette.get(caption_style, palette["hormozi"])
    # Luxury mindset style stays ultra-clean without cluttered cartoon emojis!
    eff_emojis = subtitle_emojis and (caption_style != "luxury_white")

    band_y0, band_y1 = strip_band if strip_band is not None else (0, 1920)
    band_h = max(64, band_y1 - band_y0)
    blank_png = overlay_dir / "blank.png"
    Image.new("RGBA", (1080, band_h), (0, 0, 0, 0)).save(blank_png, compress_level=1)

    concat_lines: List[str] = ["ffconcat version 1.0"]
    timeline_cursor = 0.0

    emoji_font = None
    if eff_emojis:
        ef_path = _find_emoji_font_path()
        if ef_path:
            try:
                emoji_font = ImageFont.truetype(ef_path, 64)
            except Exception:
                emoji_font = None

    def push_frame(img_path: Path, dur: float) -> None:
        if dur <= 0.01:
            return
        safe_p = str(img_path.resolve()).replace("'", "'\\''")
        concat_lines.append(f"file '{safe_p}'")
        concat_lines.append(f"duration {dur:.4f}")

    last_chunk_key = None
    last_emoji = ""
    current_emoji = ""

    for k, (w_start, w_end, chunk_words, active_i) in enumerate(chunks):
        chunk_key = tuple(chunk_words)
        if chunk_key != last_chunk_key:
            last_chunk_key = chunk_key
            current_emoji = _pick_chunk_emoji(chunk_words, last_emoji) if eff_emojis else ""
            if current_emoji:
                last_emoji = current_emoji

        if w_start > timeline_cursor + 0.015:
            push_frame(blank_png, w_start - timeline_cursor)
            timeline_cursor = w_start

        frame_dur = max(0.03, w_end - timeline_cursor)
        timeline_cursor += frame_dur

        display_words = [
            (w.upper() if style_cfg["upper"] else w) for w in chunk_words
        ]

        img = Image.new("RGBA", (1080, band_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font_size = 64 if caption_style == "luxury_white" else (70 if caption_style != "minimal" else 56)
        use_serif_cap = bool(use_serif_luxury and caption_style == "luxury_white")
        cap_font = load_font(font_size, serif=use_serif_cap)
        space_w = 24
        while font_size > 34:
            widths = [
                draw.textbbox((0, 0), w, font=cap_font)[2]
                - draw.textbbox((0, 0), w, font=cap_font)[0]
                for w in display_words
            ]
            total_w = sum(widths) + space_w * max(0, len(display_words) - 1)
            if total_w <= 900:
                break
            font_size -= 4
            cap_font = load_font(font_size, serif=use_serif_cap)
            space_w = max(14, int(font_size * 0.34))

        bboxes = [draw.textbbox((0, 0), w, font=cap_font) for w in display_words]
        widths = [bb[2] - bb[0] for bb in bboxes]
        max_h = max((bb[3] - bb[1]) for bb in bboxes) if bboxes else font_size
        total_w = sum(widths) + space_w * max(0, len(display_words) - 1)
        cursor_x = (1080 - total_w) // 2
        base_y = caption_y - band_y0

        # Floating native color emoji badge centered right above the active caption chunk
        if current_emoji and emoji_font is not None:
            try:
                em_layer = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
                em_draw = ImageDraw.Draw(em_layer)
                em_draw.text((28, 22), current_emoji, font=emoji_font, embedded_color=True)
                eb = em_layer.getbbox()
                if eb:
                    cropped_em = em_layer.crop(eb)
                    # Subtle pop-bounce scale on first active word of chunk
                    target_sz = 84 if active_i == 0 else 74
                    cropped_em.thumbnail((target_sz, target_sz), Image.Resampling.LANCZOS)
                    ex = (1080 - cropped_em.width) // 2
                    ey = base_y - cropped_em.height - 26
                    img.alpha_composite(cropped_em, (ex, ey))
            except Exception:
                pass

        if caption_style == "minimal":
            draw.rounded_rectangle(
                [cursor_x - 28, base_y - 18, cursor_x + total_w + 28, base_y + max_h + 24],
                radius=22,
                fill=(10, 10, 18, 215),
            )

        for w_idx, word in enumerate(display_words):
            is_hi = w_idx == active_i
            w_w = widths[w_idx]
            bb = bboxes[w_idx]

            if is_hi and style_cfg["pill"] and caption_style != "minimal":
                draw.rounded_rectangle(
                    [cursor_x - 16, base_y - 12, cursor_x + w_w + 16, base_y + max_h + 16],
                    radius=18,
                    fill=style_cfg["pill"],
                )

            fill = style_cfg["hi_fill"] if is_hi else (255, 255, 255, 255)
            stroke_w = (
                0
                if (is_hi and style_cfg["pill"] and caption_style != "minimal")
                else (3 if caption_style == "luxury_white" else (7 if caption_style != "minimal" else 2))
            )
            stroke_fill = (
                (254, 44, 85, 255)
                if (caption_style == "neon" and is_hi)
                else ((0, 0, 0, 185) if caption_style == "luxury_white" else (0, 0, 0, 255))
            )

            tx = cursor_x - bb[0]
            # Slight kinetic lift on the actively spoken word
            ty = (base_y - (4 if is_hi and caption_style != "minimal" else 0)) - bb[1]
            if caption_style != "minimal" and not (is_hi and style_cfg["pill"]):
                draw.text(
                    (tx, ty + (6 if caption_style == "luxury_white" else 5)),
                    word,
                    font=cap_font,
                    fill=(0, 0, 0, 215),
                    stroke_width=stroke_w,
                    stroke_fill=(0, 0, 0, 195),
                )

            draw.text(
                (tx, ty),
                word,
                font=cap_font,
                fill=fill,
                stroke_width=stroke_w,
                stroke_fill=stroke_fill,
            )
            cursor_x += w_w + space_w

        cap_png = overlay_dir / f"cap_{k:04d}.png"
        img.save(cap_png, compress_level=1)
        push_frame(cap_png, frame_dur)

    if timeline_cursor < final_duration + 0.5:
        push_frame(blank_png, (final_duration + 0.5) - timeline_cursor)

    safe_blank = str(blank_png.resolve()).replace("'", "'\\''")
    concat_lines.append(f"file '{safe_blank}'")

    concat_file = overlay_dir / "captions.ffconcat"
    concat_file.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
    return concat_file, hook_overlay, watermark_png


def _build_series_overlays_png(
    series_badge_text: str,
    outro_cta_text: str,
    overlay_dir: Path,
    reportage_visual_style: str = "",
) -> Tuple[Optional[Path], Optional[Path]]:
    """
    Renders pixel-crisp 1080x1920 RGBA PNG overlays for Reportage Series & Sport Highlights:
    - 'dark_matte_serie' (@reportagefr8): sleek rounded matte 'Partie 1' pill BELOW 16:9 frame
      (y=1375) + clean permanent viral trigger 'Partie 2 déjà postée' right below (y=1505)!
    - 'viral_white_card' (@actus.magazine): '(Partie 1)' lives cleanly inside the top white card,
      and outro_cta renders a sleek dark-glass 'Partie 2 déjà postée' pill at the bottom!
    - Sport highlights ('BOXE • 1/5', 'FOOT • 1/5', etc.): keeps the sport-colored broadcast pill!
    """
    if not series_badge_text.strip() and not outro_cta_text.strip():
        return None, None
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except ImportError:
        return None, None

    overlay_dir.mkdir(parents=True, exist_ok=True)
    font_path = _find_bold_font_path()

    def load_font(size: int):
        return ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()

    # Special @reportagefr8 layout: both 'Partie N' pill + 'Partie N+1 déjà postée' sit permanently below the 16:9 frame!
    if reportage_visual_style == "dark_matte_serie":
        img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        has_any = False
        if series_badge_text.strip():
            clean_b = re.sub(r"[^\w\s/•\-!?.,:'’#À-ÖØ-öø-ÿŒœ]", "", series_badge_text.strip()).strip()
            if clean_b:
                b_font = load_font(40)
                bb = draw.textbbox((0, 0), clean_b, font=b_font)
                tw, th = bb[2] - bb[0], bb[3] - bb[1]
                pad_x, pad_y = 38, 18
                x0, x1 = (1080 - tw) // 2 - pad_x, (1080 + tw) // 2 + pad_x
                y0, y1 = 1385, 1385 + th + pad_y * 2
                draw.rounded_rectangle([x0, y0 + 5, x1, y1 + 5], radius=22, fill=(0, 0, 0, 145))
                draw.rounded_rectangle([x0, y0, x1, y1], radius=22, fill=(214, 212, 208, 240))
                draw.text(((1080 - tw) // 2 - bb[0], y0 + pad_y - bb[1]), clean_b, font=b_font, fill=(18, 20, 26, 255))
                has_any = True
        if outro_cta_text.strip():
            clean_o = re.sub(r"[^\w\s/•›>→\-!?.,:'’#@À-ÖØ-öø-ÿŒœ]", "", outro_cta_text.strip()).strip()
            if clean_o:
                o_font = load_font(34)
                bb = draw.textbbox((0, 0), clean_o, font=o_font)
                tw = bb[2] - bb[0]
                tx = (1080 - tw) // 2 - bb[0]
                ty = 1520 - bb[1]
                draw.text((tx, ty + 2), clean_o, font=o_font, fill=(0, 0, 0, 175))
                draw.text((tx, ty), clean_o, font=o_font, fill=(242, 244, 248, 238))
                has_any = True
        if has_any:
            badge_png = overlay_dir / "series_badge.png"
            img.save(badge_png)
            return badge_png, None
        return None, None

    badge_png: Optional[Path] = None
    # For viral_white_card & docu_immersif, '(Partie N)' is already cleanly inside the top white card -> skip duplicate top pill!
    skip_top_badge = reportage_visual_style in ("viral_white_card", "docu_immersif")
    if series_badge_text.strip() and not skip_top_badge:
        clean_b = re.sub(
            r"[^\w\s/•\-!?.,:'’#À-ÖØ-öø-ÿŒœ]", "", series_badge_text.strip()
        ).strip().upper()
        if clean_b:
            img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            b_font = load_font(36)
            bb = draw.textbbox((0, 0), clean_b, font=b_font)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            pad_x, pad_y = 34, 16
            x0 = (1080 - tw) // 2 - pad_x
            x1 = (1080 + tw) // 2 + pad_x
            y0 = 122
            y1 = y0 + th + pad_y * 2
            if clean_b.startswith("FOOT"):
                accent_rgba = (16, 185, 129, 255)
            elif clean_b.startswith(("BOXE", "MMA")):
                accent_rgba = (245, 158, 11, 255)
            elif clean_b.startswith("NBA"):
                accent_rgba = (249, 115, 22, 255)
            elif clean_b.startswith("SPORT"):
                accent_rgba = (37, 244, 238, 255)
            else:
                accent_rgba = (254, 44, 85, 255)

            draw.rounded_rectangle([x0, y0 + 5, x1, y1 + 5], radius=32, fill=(0, 0, 0, 170))
            draw.rounded_rectangle(
                [x0, y0, x1, y1],
                radius=32,
                fill=(15, 16, 26, 238),
                outline=accent_rgba,
                width=4,
            )
            dot_r = 7
            dot_cx = x0 + 20
            dot_cy = (y0 + y1) // 2
            draw.ellipse(
                [dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r],
                fill=accent_rgba,
            )
            draw.text(
                ((1080 - tw) // 2 - bb[0] + 6, y0 + pad_y - bb[1]),
                clean_b,
                font=b_font,
                fill=(255, 255, 255, 255),
            )
            badge_png = overlay_dir / "series_badge.png"
            img.save(badge_png)

    outro_png: Optional[Path] = None
    if outro_cta_text.strip():
        clean_o = re.sub(
            r"[^\w\s/•›>→\-!?.,:'’#@À-ÖØ-öø-ÿŒœ]", "", outro_cta_text.strip()
        ).strip()
        if clean_o:
            img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            o_font = load_font(36)
            disp_o = clean_o if reportage_visual_style else clean_o.upper()
            bb = draw.textbbox((0, 0), disp_o, font=o_font)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            pad_x, pad_y = 38, 18
            x0 = (1080 - tw) // 2 - pad_x
            x1 = (1080 + tw) // 2 + pad_x
            y0 = 1565 if reportage_visual_style else 1522
            y1 = y0 + th + pad_y * 2
            draw.rounded_rectangle([x0, y0 + 6, x1, y1 + 6], radius=32, fill=(0, 0, 0, 175))
            if reportage_visual_style:
                # Sleek native white/gold-trimmed dark glass callout ('Partie 2 déjà postée')
                draw.rounded_rectangle(
                    [x0, y0, x1, y1],
                    radius=32,
                    fill=(14, 16, 26, 232),
                    outline=(244, 185, 59, 240),
                    width=3,
                )
            else:
                draw.rounded_rectangle(
                    [x0, y0, x1, y1],
                    radius=36,
                    fill=(12, 14, 24, 240),
                    outline=(37, 244, 238, 255),
                    width=4,
                )
            draw.text(
                ((1080 - tw) // 2 - bb[0], y0 + pad_y - bb[1]),
                disp_o,
                font=o_font,
                fill=(255, 255, 255, 255),
            )
            outro_png = overlay_dir / "series_outro_cta.png"
            img.save(outro_png)

    return badge_png, outro_png


def render_tiktok_clip(
    source_video: Path,
    segments: List[TranscriptSegment],
    start_time: float,
    end_time: float,
    output_mp4: Path,
    output_thumb: Path,
    caption_style: CaptionStyle,
    framing_mode: FramingMode,
    pacing_speed: float,
    hook_text: str,
    add_hook_banner: bool,
    auto_zoom: bool,
    enhance_audio: bool,
    work_dir: Path,
    music_preset: MusicPreset = "auto_ai",
    music_volume: float = 0.22,
    music_auto_duck: bool = True,
    add_sfx_hook: bool = True,
    clip_title: str = "",
    emotion_score: int = 85,
    pacing_score: int = 85,
    watermark_text: str = "@clip.rd",
    title_overlay_mode: Optional[TitleOverlayMode] = None,
    face_tracking: bool = True,
    active_speaker: bool = True,
    remove_silences: bool = False,
    use_whisper: bool = False,
    subtitle_emojis: bool = True,
    auto_broll: bool = False,
    seamless_loop: bool = False,
    retention_bg_video: Optional[Path] = None,
    series_badge_text: str = "",
    outro_cta_text: str = "",
    progress_bar: bool = False,
    follow_cta: bool = False,
    visual_look: str = "natural",
    reportage_visual_style: str = "",
    sport_visual_style: str = "",
) -> Tuple[Path, Path, float]:
    """
    Renders a 1080x1920 (9:16) H.264/AAC TikTok-ready MP4 clip with FFmpeg:
    - Smart OpenCV Face Tracking + Auto 2-Speaker Podcast Split-Screen
    - Optional Auto Silence Removal (Jump-Cuts + subtle punch-in zooms)
    - Optional Local faster-whisper word-level subtitles (auto-activates if YT subs missing)
    - Studio 44.1kHz stereo background music + Auto-Ducking + @clip.rd watermark
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    work_dir.mkdir(parents=True, exist_ok=True)
    effective_speed = max(1.0, min(1.25, pacing_speed))

    if follow_cta and not outro_cta_text.strip():
        wm_handle = re.sub(r"[^\w@._\-]", "", (watermark_text or "").strip())
        outro_cta_text = f"ABONNE-TOI {wm_handle} ›" if wm_handle else "ABONNE-TOI ›"

    active_src = source_video
    active_start = max(0.0, float(start_time))
    active_end = float(end_time)
    active_segments = segments

    # Guard against out-of-bounds timestamps (never seek past real video EOF!)
    ffprobe_bin = shutil.which("ffprobe")
    real_src_dur = 0.0
    if ffprobe_bin:
        try:
            pr_dur = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(source_video),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            real_src_dur = float(pr_dur.stdout.strip() or 0.0)
        except Exception:
            real_src_dur = 0.0

    desired_len = max(6.0, active_end - active_start) if active_end > active_start + 3.0 else 35.0
    if real_src_dur > 4.0:
        if active_start >= real_src_dur - 4.0:
            active_start = max(0.0, real_src_dur - min(desired_len, real_src_dur))
        active_end = min(real_src_dur, max(active_start + 4.0, active_end))
        if active_end <= active_start + 3.0:
            active_end = min(real_src_dur, active_start + desired_len)
    elif active_end <= active_start + 3.0:
        active_end = active_start + desired_len

    # 1. Optional Auto Silence Removal (Jump-Cuts + punch-in zoom)
    if remove_silences:
        try:
            from services.silence_cutter import apply_jump_cuts_to_clip

            jc_mp4 = work_dir / f"{output_mp4.stem}_jc.mp4"
            jc_vid, jc_dur, remapped, _cuts = apply_jump_cuts_to_clip(
                source_video=source_video,
                clip_start=active_start,
                clip_end=active_end,
                segments=segments,
                work_dir=work_dir,
                out_mp4=jc_mp4,
            )
            if jc_vid.exists() and jc_vid != source_video and jc_dur >= 3.0:
                active_src = jc_vid
                # Shift remapped segments to 0-based since jc_vid starts at 0.0
                active_segments = [
                    TranscriptSegment(
                        start=max(0.0, round(s.start - active_start, 3)),
                        end=max(0.1, round(s.end - active_start, 3)),
                        text=s.text,
                    )
                    for s in remapped
                ]
                active_start = 0.0
                active_end = jc_dur
        except Exception:
            pass

    if seamless_loop:
        active_end = _detect_trailing_speech_end(
            video_path=active_src,
            clip_start=active_start,
            clip_end=active_end,
            segments=active_segments,
        )

    raw_duration = max(4.0, active_end - active_start)
    final_duration = round(raw_duration / effective_speed, 2)

    # 2. Local faster-whisper word-level subtitles (when enabled OR when YT transcript has no speech in clip)
    has_clip_subs = any(
        (s.end > active_start + 0.1 and s.start < active_end - 0.1 and s.text.strip())
        for s in active_segments
    )
    if caption_style != "none" and (use_whisper or not has_clip_subs):
        try:
            from services.transcriber import transcribe_clip_with_whisper

            whisper_segs = transcribe_clip_with_whisper(
                video_path=active_src,
                work_dir=work_dir,
                time_offset=active_start,
                start_sec=active_start,
                duration_sec=min(180.0, raw_duration),
                clip_tag=output_mp4.stem,
            )
            if whisper_segs:
                active_segments = whisper_segs
        except Exception:
            pass

    effective_title_mode: TitleOverlayMode = (
        title_overlay_mode
        if title_overlay_mode is not None
        else ("hook_3s" if add_hook_banner else "none")
    )

    use_ass = ffmpeg_supports_ass()
    ass_path: Optional[Path] = None
    caption_concat_file: Optional[Path] = None
    hook_overlay: Optional[Tuple[Path, float, float]] = None
    watermark_png: Optional[Path] = None

    needs_visual_text = (
        caption_style != "none"
        or (effective_title_mode != "none" and bool(hook_text.strip()))
        or bool(watermark_text.strip())
    )

    has_series_badge = bool(series_badge_text.strip()) and reportage_visual_style not in ("viral_white_card", "docu_immersif", "dark_matte_serie")
    series_badge_png, outro_cta_png = _build_series_overlays_png(
        series_badge_text=series_badge_text,
        outro_cta_text=outro_cta_text,
        overlay_dir=work_dir / f"{output_mp4.stem}_overlays",
        reportage_visual_style=reportage_visual_style,
    )

    # Choose viral native hook card style matching the mode & reference benchmarks
    is_clean_sport_cinema = sport_visual_style in ("square_cinema", "dark_arena", "vintage_film", "clean_9_16")
    if reportage_visual_style == "dark_matte_serie":
        hook_card_style = "matte_gray"
    elif is_clean_sport_cinema:
        hook_card_style = "minimal_sport"
    elif sport_visual_style == "broadcast_live" or series_badge_text.strip().upper().startswith(("FOOT", "BOXE", "MMA", "NBA", "SPORT")):
        hook_card_style = "crimson_live"
    else:
        hook_card_style = "white_card"

    eff_wm_style = (
        "spaced_gold"
        if sport_visual_style == "vintage_film"
        else ("spaced_white" if sport_visual_style in ("square_cinema", "dark_arena") else "standard")
    )

    # Optional glowing @visiioner-style signature brand outro on pure black (last 1.45s of sport cinema clips!)
    sport_outro_png: Optional[Path] = None
    if sport_visual_style in ("square_cinema", "vintage_film") and final_duration >= 8.0 and watermark_text.strip():
        sport_outro_png = _build_sport_outro_png(
            watermark_text=watermark_text,
            overlay_dir=work_dir / f"{output_mp4.stem}_overlays",
            golden=(sport_visual_style == "vintage_film"),
        )

    # Keep captions cleanly above 'Partie 1' pill in dark_matte_serie (zero overlap!)
    eff_cap_y = 1265 if reportage_visual_style == "dark_matte_serie" else 1410
    eff_strip_band = (1095, 1415) if reportage_visual_style == "dark_matte_serie" else (1240, 1560)

    if needs_visual_text:
        if use_ass:
            ass_path = generate_tiktok_ass_file(
                segments=active_segments,
                clip_start=active_start,
                clip_end=active_end,
                pacing_speed=effective_speed,
                caption_style=caption_style,
                hook_text=hook_text,
                title_overlay_mode=effective_title_mode,
                watermark_text=watermark_text,
                output_ass=work_dir / f"{output_mp4.stem}.ass",
                has_series_badge=has_series_badge,
                subtitle_emojis=subtitle_emojis,
            )
        else:
            caption_concat_file, hook_overlay, watermark_png = _build_concat_caption_stream(
                segments=active_segments,
                clip_start=active_start,
                clip_end=active_end,
                pacing_speed=effective_speed,
                final_duration=final_duration,
                caption_style=caption_style,
                hook_text=hook_text,
                title_overlay_mode=effective_title_mode,
                watermark_text=watermark_text,
                overlay_dir=work_dir / f"{output_mp4.stem}_overlays",
                has_series_badge=has_series_badge,
                subtitle_emojis=subtitle_emojis,
                strip_band=eff_strip_band,
                hook_card_style=hook_card_style,
                caption_y=eff_cap_y,
                watermark_style=eff_wm_style,
            )

    music_file: Optional[Path] = prepare_background_music(
        preset=music_preset,
        duration_sec=final_duration,
        add_sfx_hook=add_sfx_hook,
        output_wav=work_dir / f"{output_mp4.stem}_bgm.wav",
        title=clip_title,
        emotion_score=emotion_score,
        pacing_score=pacing_score,
    )

    pts_factor = f"{1.0 / effective_speed:.5f}"

    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    half_h = out_h // 2

    # 3. Smart OpenCV Face Tracking + Active Speaker + Auto 2-Speaker Podcast Split-Screen
    face_track = None
    if framing_mode == "auto_9_16" and face_tracking:
        try:
            from services.face_tracker import analyze_faces_for_clip

            face_track = analyze_faces_for_clip(
                source_video=active_src,
                clip_start=active_start,
                clip_end=active_end,
                allow_auto_split=True,
                active_speaker=active_speaker,
            )
        except Exception:
            face_track = None

    # 3b. Optional Auto B-Roll Cutaways (anti-ennui visual pacing on talking-head clips)
    broll_overlays: List[Tuple[Path, float, float]] = []
    has_retention_bg = retention_bg_video is not None and retention_bg_video.exists()
    if auto_broll and not low_mem and not has_retention_bg:
        try:
            from services.broll_inserter import prepare_auto_broll_overlays

            clip_transcript = " ".join(
                s.text
                for s in active_segments
                if s.text.strip() and s.end > active_start and s.start < active_end
            )
            broll_overlays = prepare_auto_broll_overlays(
                title=clip_title or hook_text,
                transcript_text=clip_transcript,
                clip_duration=final_duration,
                work_dir=work_dir,
                out_w=out_w,
                out_h=out_h,
                clip_tag=output_mp4.stem,
            )
        except Exception:
            broll_overlays = []

    pre_fps = f"setpts={pts_factor}*PTS,fps=30"

    if has_retention_bg:
        # 50/50 Split-Screen Retention layout: Top = Face-tracked podcast/video, Bottom = Satisfying gameplay loop
        top_crop = (
            f"crop='min(iw,ih*{out_w}/{half_h})':ih:'{face_track.crop_x_expr}':0,scale={out_w}:{half_h}:flags=lanczos"
            if (face_track and face_track.mode == "single_track")
            else f"scale={out_w}:{half_h}:force_original_aspect_ratio=increase,crop={out_w}:{half_h}"
        )
        base_filter = (
            f"[0:v]{pre_fps},{top_crop}[rtop];"
            f"[RET_IDX:v]fps=30,scale={out_w}:{half_h}:force_original_aspect_ratio=increase,crop={out_w}:{half_h}[rbot];"
            f"[rtop][rbot]vstack=inputs=2,drawbox=x=0:y={half_h - 2}:w={out_w}:h=4:color=0x25F4EE@0.85:t=fill[vbase]"
        )
    elif reportage_visual_style == "dark_matte_serie":
        # Viral @reportagefr8 dark charcoal matte frame around full uncropped 16:9 TV reportage!
        proxy_w = max(120, (out_w // 8) // 2 * 2)
        proxy_h = max(214, (out_h // 8) // 2 * 2)
        base_filter = (
            f"[0:v]{pre_fps},split=2[bg][fg];"
            f"[bg]scale={proxy_w}:{proxy_h}:force_original_aspect_ratio=increase:flags=fast_bilinear,"
            f"crop={proxy_w}:{proxy_h},boxblur=8:1,eq=brightness=-0.46:saturation=0.25:contrast=0.85,"
            f"scale={out_w}:{out_h}:flags=fast_bilinear[bgb];"
            f"[fg]scale={out_w}:-2:force_original_aspect_ratio=decrease:flags=fast_bilinear[fgscaled];"
            f"[bgb][fgscaled]overlay=(W-w)/2:(H-h)/2-{int(out_h * 0.03)}:format=yuv420[vbase]"
        )
    elif sport_visual_style in ("square_cinema", "vintage_film"):
        # Viral Sport 1:1 Square Cinema (1080x1080 graded BEFORE pure OLED #000000 black padding!)
        sq = out_w
        sq_grade = (
            "curves=r='0/0.02 0.25/0.25 0.5/0.52 0.85/0.87 1/0.96':"
            "g='0/0.02 0.25/0.24 0.5/0.50 0.85/0.85 1/0.95':"
            "b='0/0.015 0.25/0.21 0.5/0.46 0.85/0.79 1/0.88',"
            "eq=contrast=1.14:saturation=0.76,noise=alls=4:allf=t+u"
            if sport_visual_style == "vintage_film"
            else "eq=contrast=1.10:saturation=1.12,unsharp=5:5:0.75:5:5:0.0"
        )
        base_filter = (
            f"[0:v]{pre_fps},scale={sq}:{sq}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={sq}:{sq}:(iw-{sq})/2:(ih-{sq})/2,{sq_grade},"
            f"pad={out_w}:{out_h}:0:(oh-ih)/2:color=black[vbase]"
        )
    elif sport_visual_style == "dark_arena":
        # Viral Boxing/UFC 4:5 Dark Arena (1080x1350 graded BEFORE pure OLED #000000 black padding!)
        box_h = int(round(out_w * 1.25)) // 2 * 2
        base_filter = (
            f"[0:v]{pre_fps},scale={out_w}:{box_h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={out_w}:{box_h}:(iw-{out_w})/2:(ih-{box_h})/2,"
            f"eq=contrast=1.22:brightness=-0.05:saturation=0.86,unsharp=5:5:0.85:5:5:0.0,"
            f"pad={out_w}:{out_h}:0:(oh-ih)/2:color=black[vbase]"
        )
    elif framing_mode == "blur_cinema":
        # Ultra-fast proxy blur (136x240 -> boxblur -> upscale) at 30fps with subtle dark polish
        proxy_w = max(120, (out_w // 8) // 2 * 2)
        proxy_h = max(214, (out_h // 8) // 2 * 2)
        base_filter = (
            f"[0:v]{pre_fps},split=2[bg][fg];"
            f"[bg]scale={proxy_w}:{proxy_h}:force_original_aspect_ratio=increase:flags=fast_bilinear,"
            f"crop={proxy_w}:{proxy_h},boxblur=5:1,eq=brightness=-0.10:saturation=0.85,"
            f"scale={out_w}:{out_h}:flags=fast_bilinear[bgb];"
            f"[fg]scale={out_w}:-2:force_original_aspect_ratio=decrease:flags=fast_bilinear[fgscaled];"
            "[bgb][fgscaled]overlay=(W-w)/2:(H-h)/2:format=yuv420[vbase]"
        )
    elif framing_mode == "split_screen" or (face_track and face_track.mode == "two_face_split"):
        lx = face_track.left_face_norm if (face_track and face_track.mode == "two_face_split") else 0.28
        rx = face_track.right_face_norm if (face_track and face_track.mode == "two_face_split") else 0.72
        base_filter = (
            f"[0:v]{pre_fps},split=2[top][bot];"
            f"[top]crop='min(iw,ih*{out_w}/{half_h})':ih:'clip(iw*{lx:.3f}-ow/2,0,iw-ow)':0,scale={out_w}:{half_h}:flags=lanczos[topc];"
            f"[bot]crop='min(iw,ih*{out_w}/{half_h})':ih:'clip(iw*{rx:.3f}-ow/2,0,iw-ow)':0,scale={out_w}:{half_h}:flags=lanczos[botc];"
            f"[topc][botc]vstack=inputs=2,drawbox=x=0:y={half_h - 2}:w={out_w}:h=4:color=0xFE2C55@0.85:t=fill[vbase]"
        )
    else:
        if face_track and face_track.mode == "single_track":
            base_filter = (
                f"[0:v]{pre_fps},crop='min(iw,trunc(ih*9/16/2)*2)':ih:'{face_track.crop_x_expr}':0,"
                f"scale={out_w}:{out_h}:flags=lanczos[vbase]"
            )
        elif auto_zoom and not low_mem:
            base_filter = (
                f"[0:v]{pre_fps},scale=1160:2062:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h}:(iw-{out_w})/2:(ih-{out_h})/2,"
                f"scale='trunc({out_w}*(1+0.03*abs(sin(t*0.55)))/2)*2':'trunc({out_h}*(1+0.03*abs(sin(t*0.55)))/2)*2':eval=frame,"
                f"crop={out_w}:{out_h}[vbase]"
            )
        else:
            base_filter = (
                f"[0:v]{pre_fps},scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h}[vbase]"
            )

    post_steps: List[str] = []
    # Apply signature viral cinema color grading (padded sport styles already graded inside crop for pure OLED black bars!)
    if sport_visual_style == "clean_9_16":
        post_steps.append("eq=contrast=1.08:saturation=1.10,unsharp=5:5:0.65:5:5:0.0")
    elif sport_visual_style in ("square_cinema", "dark_arena", "vintage_film"):
        pass
    elif visual_look == "dark_mindset":
        post_steps.append("eq=contrast=1.22:brightness=-0.07:saturation=0.58,vignette=PI/4.5")
    elif visual_look == "noir_bw":
        post_steps.append("hue=s=0,eq=contrast=1.30:brightness=-0.04,vignette=PI/4.3")
    elif visual_look == "podcast_card":
        post_steps.append("eq=contrast=1.06:saturation=1.08")
    if ass_path is not None:
        post_steps.append(f"ass='{_escape_ffmpeg_path(ass_path)}'")

    # Pre-merge static full-duration RGBA overlays (watermark + series badge + full-video title banner)
    # into ONE single pre-sized PNG in Pillow -> eliminates 2-3 full-HD FFmpeg overlay passes!
    static_png_layers: List[Path] = []
    if watermark_png is not None and watermark_png.exists():
        static_png_layers.append(watermark_png)
        watermark_png = None
    if series_badge_png is not None and series_badge_png.exists():
        static_png_layers.append(series_badge_png)
        series_badge_png = None
    if (
        hook_overlay is not None
        and hook_overlay[0].exists()
        and hook_overlay[1] <= 0.05
        and hook_overlay[2] >= final_duration - 0.1
    ):
        static_png_layers.append(hook_overlay[0])
        hook_overlay = None

    merged_static_png: Optional[Path] = None
    if static_png_layers:
        try:
            from PIL import Image  # type: ignore

            canvas = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
            for layer_p in static_png_layers:
                with Image.open(layer_p) as lim:
                    rgba = lim.convert("RGBA")
                    if rgba.size != (out_w, out_h):
                        rgba = rgba.resize((out_w, out_h), Image.Resampling.LANCZOS)
                    canvas = Image.alpha_composite(canvas, rgba)
            merged_static_png = work_dir / f"{output_mp4.stem}_static_hud.png"
            canvas.save(merged_static_png)
        except Exception:
            merged_static_png = static_png_layers[0]

    def _presize_png(png_path: Path) -> Path:
        if out_w == 1080 and out_h == 1920:
            return png_path
        try:
            from PIL import Image  # type: ignore

            with Image.open(png_path) as pim:
                if pim.size == (out_w, out_h):
                    return png_path
                resized_p = png_path.with_name(f"{png_path.stem}_{out_w}.png")
                pim.convert("RGBA").resize((out_w, out_h), Image.Resampling.LANCZOS).save(resized_p)
                return resized_p
        except Exception:
            return png_path

    if hook_overlay is not None and hook_overlay[0].exists():
        hook_overlay = (_presize_png(hook_overlay[0]), hook_overlay[1], hook_overlay[2])
    if outro_cta_png is not None and outro_cta_png.exists():
        outro_cta_png = _presize_png(outro_cta_png)
    if sport_outro_png is not None and sport_outro_png.exists():
        sport_outro_png = _presize_png(sport_outro_png)

    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{active_start:.3f}",
        "-t",
        f"{raw_duration:.3f}",
        "-i",
        str(active_src),
    ]

    next_input_idx = 1
    if has_retention_bg and retention_bg_video is not None:
        cmd.extend(["-stream_loop", "-1", "-t", f"{raw_duration + 1.0:.3f}", "-i", str(retention_bg_video)])
        base_filter = base_filter.replace("RET_IDX", str(next_input_idx))
        next_input_idx += 1
    music_input_idx: Optional[int] = None
    if music_file is not None and music_file.exists():
        cmd.extend(["-stream_loop", "-1", "-t", f"{final_duration:.3f}", "-i", str(music_file)])
        music_input_idx = next_input_idx
        next_input_idx += 1

    caption_stream_idx: Optional[int] = None
    if caption_concat_file is not None and caption_concat_file.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(caption_concat_file)])
        caption_stream_idx = next_input_idx
        next_input_idx += 1

    # Single-frame PNG inputs (NO -loop 1!) + overlay=repeatlast=1 decode each PNG ONCE instead of 25x/sec!
    hook_input_idx: Optional[int] = None
    if hook_overlay is not None:
        cmd.extend(["-i", str(hook_overlay[0])])
        hook_input_idx = next_input_idx
        next_input_idx += 1

    static_hud_input_idx: Optional[int] = None
    if merged_static_png is not None and merged_static_png.exists():
        cmd.extend(["-i", str(merged_static_png)])
        static_hud_input_idx = next_input_idx
        next_input_idx += 1

    broll_inputs: List[Tuple[int, float, float]] = []
    for b_mp4, b_s, b_e in broll_overlays:
        if b_mp4.exists():
            cmd.extend(["-i", str(b_mp4)])
            broll_inputs.append((next_input_idx, b_s, b_e))
            next_input_idx += 1

    outro_cta_input_idx: Optional[int] = None
    if outro_cta_png is not None and outro_cta_png.exists():
        cmd.extend(["-i", str(outro_cta_png)])
        outro_cta_input_idx = next_input_idx
        next_input_idx += 1

    sport_outro_input_idx: Optional[int] = None
    if sport_outro_png is not None and sport_outro_png.exists():
        cmd.extend(["-loop", "1", "-t", f"{final_duration + 0.5:.2f}", "-i", str(sport_outro_png)])
        sport_outro_input_idx = next_input_idx
        next_input_idx += 1

    progress_input_idx: Optional[int] = None
    if progress_bar:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c=0xFE2C55:s={out_w}x10:r=30:d={final_duration + 0.5:.2f}",
            ]
        )
        progress_input_idx = next_input_idx
        next_input_idx += 1

    filter_parts = [base_filter]
    # Apply B-Roll BEFORE ASS/PIL subtitles so captions & watermark stay 100% crisp over B-roll!
    if broll_inputs:
        br_cur = "vbase"
        for b_i, (in_idx, b_s, b_e) in enumerate(broll_inputs):
            filter_parts.append(
                f"[{in_idx}:v]scale={out_w}:{out_h},fps=30,setpts=PTS-STARTPTS+{b_s:.2f}/TB[br{b_i}]"
            )
            nxt = f"v_br{b_i}"
            filter_parts.append(
                f"[{br_cur}][br{b_i}]overlay=0:0:enable='between(t,{b_s:.2f},{b_e:.2f})':eof_action=pass[{nxt}]"
            )
            br_cur = nxt
        if ass_path is not None:
            filter_parts.append(f"[{br_cur}]ass='{_escape_ffmpeg_path(ass_path)}'[v0]")
        else:
            filter_parts.append(f"[{br_cur}]null[v0]")
    else:
        if post_steps:
            filter_parts.append(f"[vbase]{','.join(post_steps)}[v0]")
        else:
            filter_parts.append("[vbase]null[v0]")
    last_label = "v0"

    if caption_stream_idx is not None:
        cap_y = int(round(out_h * eff_strip_band[0] / 1920.0))
        cap_h = max(32, int(round(out_h * (eff_strip_band[1] - eff_strip_band[0]) / 1920.0)) // 2 * 2)
        if out_w == 1080 and out_h == 1920:
            filter_parts.append(f"[{caption_stream_idx}:v]fps=30[cap_v]")
        else:
            filter_parts.append(f"[{caption_stream_idx}:v]scale={out_w}:{cap_h}:flags=fast_bilinear,fps=30[cap_v]")
        filter_parts.append(f"[{last_label}][cap_v]overlay=0:{cap_y}:eof_action=pass[v_cap]")
        last_label = "v_cap"

    if hook_input_idx is not None and hook_overlay is not None:
        _, h_start, h_end = hook_overlay
        filter_parts.append(
            f"[{last_label}][{hook_input_idx}:v]overlay=0:0:repeatlast=1:eof_action=repeat:enable='between(t,{h_start:.2f},{h_end:.2f})'[v_hook]"
        )
        last_label = "v_hook"

    if static_hud_input_idx is not None:
        filter_parts.append(
            f"[{last_label}][{static_hud_input_idx}:v]overlay=0:0:repeatlast=1:eof_action=repeat[v_hud]"
        )
        last_label = "v_hud"

    if outro_cta_input_idx is not None:
        cta_start = max(0.5, final_duration - 2.9)
        filter_parts.append(
            f"[{last_label}][{outro_cta_input_idx}:v]overlay=0:0:repeatlast=1:eof_action=repeat:enable='between(t,{cta_start:.2f},{final_duration:.2f})'[v_scta]"
        )
        last_label = "v_scta"

    if sport_outro_input_idx is not None:
        so_start = max(0.5, final_duration - 1.45)
        filter_parts.append(
            f"[{sport_outro_input_idx}:v]format=rgba,fade=t=in:st={so_start:.2f}:d=0.45:alpha=1[s_outro_f]"
        )
        filter_parts.append(
            f"[{last_label}][s_outro_f]overlay=0:0:eof_action=pass:enable='gte(t,{so_start:.2f})'[v_soutro]"
        )
        last_label = "v_soutro"

    if progress_input_idx is not None:
        # Barre de progression TikTok rose qui se remplit sur toute la durée (boost rétention)
        filter_parts.append(
            f"[{last_label}][{progress_input_idx}:v]overlay=x='-w+w*t/{max(1.0, final_duration):.3f}':y=H-h-4:eof_action=pass[v_pbar]"
        )
        last_label = "v_pbar"

    filter_parts.append(f"[{last_label}]format=yuv420p[vout]")

    # Detect whether input video actually has an audio stream (guards against silent clips!)
    ffprobe_bin = shutil.which("ffprobe")
    has_src_audio = True
    if ffprobe_bin:
        try:
            pr = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-select_streams",
                    "a",
                    "-show_entries",
                    "stream=index",
                    "-of",
                    "csv=p=0",
                    str(active_src),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            has_src_audio = bool(pr.stdout.strip())
        except subprocess.TimeoutExpired:
            has_src_audio = True

    # Voice audio prep + music mixing
    voice_steps: List[str] = []
    if effective_speed > 1.001:
        voice_steps.append(f"atempo={effective_speed:.3f}")
    if enhance_audio:
        voice_steps.append("highpass=f=80")
        voice_steps.append("loudnorm=I=-14:TP=-1.5:LRA=9")
        voice_steps.append("aresample=44100")
    voice_filter = ",".join(voice_steps) if voice_steps else "anull"

    if music_input_idx is not None:
        vol = max(0.05, min(0.6, music_volume))
        fade_in_d = 0.06 if seamless_loop else 0.15
        fade_out_d = 0.10 if seamless_loop else 0.80
        fade_out_start = max(0.4, final_duration - fade_out_d)
        if not has_src_audio:
            filter_parts.append(
                f"[{music_input_idx}:a]volume={max(vol, 0.35):.3f},afade=t=in:st=0:d={fade_in_d:.2f},afade=t=out:st={fade_out_start:.2f}:d={fade_out_d:.2f}[aout]"
            )
        elif music_auto_duck:
            filter_parts.append(
                f"[0:a]{voice_filter},asplit=2[voice_main][voice_sc];"
                f"[{music_input_idx}:a]volume={vol:.3f},afade=t=in:st=0:d={fade_in_d:.2f},afade=t=out:st={fade_out_start:.2f}:d={fade_out_d:.2f}[bgm_raw];"
                f"[bgm_raw][voice_sc]sidechaincompress=threshold=0.025:ratio=6:attack=18:release=260[bgm_ducked];"
                f"[voice_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        else:
            filter_parts.append(
                f"[0:a]{voice_filter}[voice_main];"
                f"[{music_input_idx}:a]volume={vol:.3f},afade=t=in:st=0:d={fade_in_d:.2f},afade=t=out:st={fade_out_start:.2f}:d={fade_out_d:.2f}[bgm];"
                f"[voice_main][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[vout]", "-map", "[aout]"])
    else:
        if seamless_loop and has_src_audio:
            fade_out_start = max(0.4, final_duration - 0.10)
            voice_steps.append("afade=t=in:st=0:d=0.05")
            voice_steps.append(f"afade=t=out:st={fade_out_start:.2f}:d=0.10")
            voice_filter = ",".join(voice_steps)
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[vout]", "-map", "0:a?"])
        if voice_steps and has_src_audio:
            cmd.extend(["-af", voice_filter])

    use_vt = not low_mem and ffmpeg_supports_videotoolbox()
    if use_vt:
        v_enc_args = [
            "-c:v",
            "h264_videotoolbox",
            "-b:v",
            "5500k",
            "-maxrate",
            "8000k",
            "-bufsize",
            "11000k",
            "-allow_sw",
            "1",
        ]
    else:
        v_enc_args = [
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "superfast",
            "-crf",
            "23" if low_mem else "22",
        ]

    cmd.extend(
        [
            "-t",
            f"{final_duration:.3f}",
            "-threads",
            "2" if low_mem else "0",
            *v_enc_args,
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-b:a",
            "128k" if low_mem else "160k",
            str(output_mp4),
        ]
    )

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=420)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Le montage FFmpeg a dépassé le délai maximum (7 min) sur ce clip.")
    if res.returncode != 0:
        raise RuntimeError(f"Erreur FFmpeg pendant le montage : {res.stderr[-500:]}")

    thumb_cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{min(1.5, final_duration / 3):.2f}",
        "-i",
        str(output_mp4),
        "-vframes",
        "1",
        "-q:v",
        "3",
        str(output_thumb),
    ]
    try:
        subprocess.run(thumb_cmd, capture_output=True, text=True, check=False, timeout=20)
    except subprocess.TimeoutExpired:
        pass

    return output_mp4, output_thumb, final_duration
