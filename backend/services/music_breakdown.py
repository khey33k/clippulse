import base64
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from models import (
    CaptionStyle,
    MusicPreset,
    TitleOverlayMode,
    TranscriptSegment,
)
from services.editor import (
    _build_concat_caption_stream,
    _escape_ffmpeg_path,
    _find_bold_font_path,
    ffmpeg_supports_ass,
    generate_tiktok_ass_file,
    resolve_ffmpeg_bin,
)
from services.music import prepare_background_music
from services.voiceover import synthesize_french_voiceover

ANGLE_PROMPTS = {
    "all_secrets": "tous les secrets cachés, symboles visuels, références cinéma et détails que 99% des spectateurs ratent",
    "hidden_symbols": "les symboles cachés, métaphores visuelles, couleurs, objets et messages subliminaux",
    "cinema_refs": "les références cinéma, manga, pop-culture, réalisations et plans inspirés de films cultes",
    "story_theory": "l'histoire secrète racontée dans le clip, le lore de l'artiste et les théories des fans",
}


def extract_music_video_keyframes(
    source_video: Path, video_duration: float, work_dir: Path, count: int = 8
) -> List[Tuple[float, Path]]:
    """
    Extracts evenly-spaced visual frames from the real music video so Gemini 2.5 Flash
    Vision can literally SEE the scenes, symbols, clothing, locations and references!
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    frames_dir = work_dir / "keyframes"
    frames_dir.mkdir(parents=True, exist_ok=True)
    total = max(20.0, video_duration)
    usable_start = min(8.0, total * 0.06)
    usable_end = max(usable_start + 5.0, total * 0.94)

    keyframes: List[Tuple[float, Path]] = []
    for i in range(count):
        ts = usable_start + (usable_end - usable_start) * (i / max(1, count - 1))
        out_jpg = frames_dir / f"frame_{i:02d}.jpg"
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                f"{ts:.2f}",
                "-i",
                str(source_video),
                "-vframes",
                "1",
                "-vf",
                "scale=512:-2",
                "-q:v",
                "5",
                str(out_jpg),
            ],
            capture_output=True,
            check=False,
        )
        if out_jpg.exists() and out_jpg.stat().st_size > 1000:
            keyframes.append((round(ts, 1), out_jpg))

    return keyframes


def analyze_music_video_with_vision(
    source_title: str,
    channel: str,
    video_duration: float,
    keyframes: List[Tuple[float, Path]],
    lyrics_excerpt: str,
    angle: str = "all_secrets",
    target_duration: int = 45,
    custom_focus: str = "",
) -> Dict[str, Any]:
    """
    Uses Gemini 2.5 Flash Multimodal Vision (free tier!) to analyze the ACTUAL frames
    of a music video (e.g. PNL - Au DD, Onizuka, Naha, Damso, Orelsan...) and produce
    a scene-synced French TikTok breakdown script pointing to exact real timestamps!
    """
    angle_desc = ANGLE_PROMPTS.get(angle, ANGLE_PROMPTS["all_secrets"])
    target_words = max(75, int(target_duration * 2.7))
    point_count = max(4, min(6, round(target_duration / 9)))

    ts_summary = ", ".join(f"Image {i+1} = {ts}s" for i, (ts, _) in enumerate(keyframes))

    prompt = f"""
Tu es un créateur TikTok français expert en décryptage de clips de musique (style vidéos virales à 2M de vues qui expliquent les clips de PNL, Damso, Orelsan, Travis Scott, etc.).

VIDÉO ANALYSÉE :
- Titre : "{source_title}"
- Chaîne / Artiste : "{channel}"
- Durée totale : {video_duration:.0f} secondes
- Angle demandé : {angle_desc}
{f"- Précision de l'utilisateur : {custom_focus}" if custom_focus else ""}
{f"- Extrait paroles / sous-titres : {lyrics_excerpt[:2500]}" if lyrics_excerpt else ""}
- Images clés extraites du clip (jointes ci-dessous) : {ts_summary}

MISSION :
Regarde attentivement les images réelles du clip + tes connaissances culturelles sur ce clip et cet artiste, et écris un **décryptage TikTok ultra-captivant** d'environ {target_duration} secondes (~{target_words} mots), découpé en {point_count} séquences visuelles synchronisées sur les **VRAIS TIMESTAMPS** du clip !

RÈGLES STRICTES :
1. Scène 1 = HOOK CHOC 3s (ex: "99% des gens ont raté ce détail caché dans ce clip de PNL...").
2. Chaque séquence indique un `clip_timestamp` RÉEL (entre 2 et {max(10, int(video_duration - 8))} secondes) correspondant exactement au moment du clip que la voix off est en train d'expliquer !
3. `narration` doit être en français oral fluide, passionnant, SANS emojis ni astérisques (lu par voix off neurale).
4. `badge` = court badge affiché à l'écran (ex: "DÉTAIL #1", "SYMBOLE #2", "RÉFÉRENCE #3", "LA FIN CACHÉE").
5. Termine par une chute qui provoque les commentaires ("Tu l'avais remarqué ? Dis-moi quel clip tu veux ensuite !").

Réponds UNIQUEMENT en JSON valide :
{{
  "title": "Explication choc du clip : ...",
  "hook_text": "TU AVAIS RATÉ CE DÉTAIL DANS LE CLIP ?",
  "viral_score": 96,
  "score_breakdown": {{"hook": 98, "retention": 96, "emotion": 93, "pacing": 95}},
  "caption_text": "Légende TikTok optimisée pour les commentaires",
  "hashtags": ["#pourtoi", "#fyp", "#decryptage", "#clip", "#rapfrancais", "#cliprd"],
  "reason": "Décryptage visuel plan par plan à très fort taux de favoris et partages.",
  "scenes": [
    {{
      "badge": "DÉTAIL #1",
      "clip_timestamp": 18.0,
      "narration": "Texte parlé fluide sans emoji.",
      "effect": "slow_zoom"
    }}
  ]
}}
"""
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"

        parts: List[Dict[str, Any]] = [{"text": prompt}]
        for _ts, jpg_path in keyframes[:8]:
            b64 = base64.b64encode(jpg_path.read_bytes()).decode("ascii")
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.55,
                "responseMimeType": "application/json",
            },
        }
        try:
            with httpx.Client(timeout=60.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
                m = re.search(r"\{.*\}", cleaned, re.DOTALL)
                if m:
                    parsed = json.loads(m.group(0))
                    if parsed.get("scenes"):
                        return parsed
        except Exception:
            pass

    # Fallback if no Gemini key or API temporarily unavailable
    step = max(8.0, (video_duration - 12.0) / 4.0)
    return {
        "title": f"Décryptage caché : {source_title[:55]}",
        "hook_text": f"LES SECRETS CACHÉS DE {source_title[:28].upper()}",
        "viral_score": 93,
        "score_breakdown": {"hook": 95, "retention": 92, "emotion": 91, "pacing": 94},
        "caption_text": f"Tu avais remarqué tous ces détails dans {source_title} ? Dis-moi quel clip tu veux ensuite !",
        "hashtags": ["#pourtoi", "#fyp", "#decryptage", "#clip", "#musique", "#cliprd"],
        "reason": "Format décryptage de clip très apprécié des fans de musique sur TikTok.",
        "scenes": [
            {
                "badge": "INTRO CHOC",
                "clip_timestamp": round(min(video_duration * 0.1, 15.0), 1),
                "narration": f"Si tu penses avoir tout compris au clip {source_title}, regarde bien les détails cachés que presque tout le monde a ratés.",
                "effect": "slow_zoom",
            },
            {
                "badge": "SYMBOLE #1",
                "clip_timestamp": round(step, 1),
                "narration": "Dès les premiers plans, la mise en scène et le jeu de couleurs installent une atmosphère cinématographique lourde de sens.",
                "effect": "slow_zoom",
            },
            {
                "badge": "DÉTAIL #2",
                "clip_timestamp": round(step * 2, 1),
                "narration": "Regarde ce plan précis : chaque cadrage et chaque mouvement de caméra renforce le contraste entre l'ascension et l'isolement.",
                "effect": "cinematic_pan",
            },
            {
                "badge": "LA FIN",
                "clip_timestamp": round(step * 3, 1),
                "narration": "Et sur la séquence finale, tout prend son sens. Dis-moi en commentaire quel autre clip tu veux qu'on décrypte !",
                "effect": "slow_zoom",
            },
        ],
    }


def _create_detail_badge_png(badge_text: str, out_png: Path) -> Optional[Path]:
    clean = re.sub(r"[^\w\s!?.,:'’\-À-ÖØ-öø-ÿŒœ#]", "", badge_text.upper()).strip()
    if not clean:
        return None
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except ImportError:
        return None

    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fp = _find_bold_font_path()
    font = ImageFont.truetype(fp, 34) if fp else ImageFont.load_default()
    bb = draw.textbbox((0, 0), clean, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 26, 12
    x0 = (1080 - tw) // 2 - pad_x
    x1 = (1080 + tw) // 2 + pad_x
    y0 = 325
    y1 = y0 + th + pad_y * 2
    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=20,
        fill=(12, 12, 22, 220),
        outline=(37, 244, 238, 230),
        width=3,
    )
    draw.text(
        ((1080 - tw) // 2 - bb[0], y0 + pad_y - bb[1]),
        clean,
        font=font,
        fill=(37, 244, 238, 255),
    )
    img.save(out_png)
    return out_png


def render_music_breakdown_video(
    source_video: Path,
    video_duration: float,
    script: Dict[str, Any],
    voice_key: str,
    audio_mode: str,  # "original_clip_audio" or "royalty_free_bed"
    music_preset: MusicPreset,
    music_volume: float,
    caption_style: CaptionStyle,
    pacing_speed: float,
    title_overlay_mode: TitleOverlayMode,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
) -> Tuple[Path, Path, float]:
    """
    Renders a TikTok-grade Music Video Breakdown MP4:
    - Cuts the EXACT real scenes from the YouTube music video matching each explanation point
    - Applies stylish slight slow-mo + zoom focus + detail badge (#1, #2, #3...)
    - Adds studio French neural voiceover with millisecond karaoke captions
    - Mixes either ducked original clip audio OR copyright-safe background music + @clip.rd
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    out_w, out_h = (720, 1280) if low_mem else (1080, 1920)
    scenes = script.get("scenes") or []
    if not scenes:
        raise RuntimeError("Aucune séquence de décryptage générée.")

    voice_files: List[Path] = []
    video_segments: List[Path] = []
    badge_overlays: List[Tuple[Path, float, float]] = []
    all_segments: List[TranscriptSegment] = []
    timeline_offset = 0.0

    for idx, sc in enumerate(scenes):
        narration = str(sc.get("narration") or "").strip()
        if not narration:
            continue

        v_mp3 = work_dir / f"bd_voice_{idx:02d}.mp3"
        _, seg_dur, seg_phrases = synthesize_french_voiceover(
            text=narration,
            out_mp3=v_mp3,
            voice_key=voice_key,
            speed_multiplier=pacing_speed,
        )
        scene_dur = round(seg_dur + 0.14, 3)

        for ph in seg_phrases:
            all_segments.append(
                TranscriptSegment(
                    start=round(timeline_offset + ph.start, 3),
                    end=round(timeline_offset + ph.end, 3),
                    text=ph.text,
                )
            )
        voice_files.append(v_mp3)

        # Cut exact matching timestamp from the real music video with slight stylish 0.88x slow-motion zoom
        raw_ts = float(sc.get("clip_timestamp") or (idx * 25.0))
        safe_ts = max(0.0, min(max(0.0, video_duration - scene_dur - 1.0), raw_ts))
        seg_mp4 = work_dir / f"bd_clip_{idx:02d}.mp4"

        vf = (
            f"scale={int(out_w * 1.12)}:{int(out_h * 1.12)}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h}:(iw-{out_w})/2:(ih-{out_h})/2,"
            f"setpts=1.12*PTS,fps=30,fade=t=in:st=0:d=0.14,format=yuv420p"
        )
        cmd_cut = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{safe_ts:.2f}",
            "-t",
            f"{scene_dur:.3f}",
            "-i",
            str(source_video),
            "-vf",
            vf,
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "22",
            str(seg_mp4),
        ]
        res = subprocess.run(cmd_cut, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Erreur découpe scène clip musical : {res.stderr[-300:]}")
        video_segments.append(seg_mp4)

        badge_text = str(sc.get("badge") or f"DÉTAIL #{idx + 1}")
        badge_png = _create_detail_badge_png(badge_text, work_dir / f"badge_{idx:02d}.png")
        if badge_png:
            badge_overlays.append((badge_png, timeline_offset + 0.08, timeline_offset + scene_dur - 0.1))

        timeline_offset += scene_dur

    total_duration = round(timeline_offset, 2)

    # Stitch visual breakdown scenes
    v_list = work_dir / "bd_vconcat.txt"
    v_list.write_text(
        "\n".join(f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in video_segments) + "\n",
        encoding="utf-8",
    )
    stitched_v = work_dir / "bd_stitched.mp4"
    subprocess.run(
        [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(v_list), "-c", "copy", str(stitched_v)],
        check=True,
        capture_output=True,
    )

    # Stitch voiceover audio
    a_inputs: List[str] = []
    a_filters: List[str] = []
    for i, vf in enumerate(voice_files):
        a_inputs.extend(["-i", str(vf)])
        a_filters.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur=0.14[a{i}]")
    concat_in = "".join(f"[a{i}]" for i in range(len(voice_files)))
    a_filters.append(f"{concat_in}concat=n={len(voice_files)}:v=0:a=1[vo_all]")
    full_voice = work_dir / "bd_voice.wav"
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

    # Background audio: either original music video soundtrack (softly ducked!) OR royalty-free bed
    bgm_file: Optional[Path] = None
    if audio_mode == "original_clip_audio":
        orig_audio = work_dir / "orig_clip_bgm.wav"
        start_music = min(20.0, max(0.0, video_duration * 0.15))
        r_a = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                f"{start_music:.2f}",
                "-t",
                f"{total_duration:.2f}",
                "-i",
                str(source_video),
                "-vn",
                "-ar",
                "44100",
                "-ac",
                "2",
                str(orig_audio),
            ],
            capture_output=True,
            check=False,
        )
        if r_a.returncode == 0 and orig_audio.exists():
            bgm_file = orig_audio

    if bgm_file is None and music_preset != "none":
        bgm_file = prepare_background_music(
            preset=music_preset,
            duration_sec=total_duration,
            add_sfx_hook=True,
            output_wav=work_dir / "bd_bgm.wav",
            title=str(script.get("title") or ""),
        )

    # Subtitles + Hook + @clip.rd watermark
    hook_text = str(script.get("hook_text") or script.get("title") or "")
    use_ass = ffmpeg_supports_ass()
    ass_path: Optional[Path] = None
    caption_concat: Optional[Path] = None
    hook_overlay: Optional[Tuple[Path, float, float]] = None
    watermark_png: Optional[Path] = None

    if use_ass:
        ass_path = generate_tiktok_ass_file(
            segments=all_segments,
            clip_start=0.0,
            clip_end=total_duration,
            pacing_speed=1.0,
            caption_style=caption_style,
            hook_text=hook_text,
            title_overlay_mode=title_overlay_mode,
            watermark_text=watermark_text,
            output_ass=work_dir / "bd.ass",
        )
    else:
        caption_concat, hook_overlay, watermark_png = _build_concat_caption_stream(
            segments=all_segments,
            clip_start=0.0,
            clip_end=total_duration,
            pacing_speed=1.0,
            final_duration=total_duration,
            caption_style=caption_style,
            hook_text=hook_text,
            title_overlay_mode=title_overlay_mode,
            watermark_text=watermark_text,
            overlay_dir=work_dir / "bd_overlays",
        )

    cmd = [ffmpeg_bin, "-y", "-i", str(stitched_v), "-i", str(full_voice)]
    next_idx = 2

    bgm_idx: Optional[int] = None
    if bgm_file and bgm_file.exists():
        cmd.extend(["-stream_loop", "-1", "-t", f"{total_duration:.2f}", "-i", str(bgm_file)])
        bgm_idx = next_idx
        next_idx += 1

    cap_idx: Optional[int] = None
    if caption_concat and caption_concat.exists():
        cmd.extend(["-f", "concat", "-safe", "0", "-i", str(caption_concat)])
        cap_idx = next_idx
        next_idx += 1

    hook_idx: Optional[int] = None
    if hook_overlay:
        cmd.extend(["-loop", "1", "-i", str(hook_overlay[0])])
        hook_idx = next_idx
        next_idx += 1

    wm_idx: Optional[int] = None
    if watermark_png and watermark_png.exists():
        cmd.extend(["-loop", "1", "-i", str(watermark_png)])
        wm_idx = next_idx
        next_idx += 1

    badge_inputs: List[Tuple[int, float, float]] = []
    for b_png, bs, be in badge_overlays:
        cmd.extend(["-loop", "1", "-i", str(b_png)])
        badge_inputs.append((next_idx, bs, be))
        next_idx += 1

    filter_parts: List[str] = []
    last_v = "0:v"

    # Overlay detail badges (#1, #2, #3...)
    for bi, (b_inp, bs, be) in enumerate(badge_inputs):
        filter_parts.append(f"[{b_inp}:v]scale={out_w}:{out_h}[bdg{bi}]")
        filter_parts.append(
            f"[{last_v}][bdg{bi}]overlay=0:0:shortest=1:enable='between(t,{bs:.2f},{be:.2f})'[vb{bi}]"
        )
        last_v = f"vb{bi}"

    if ass_path:
        filter_parts.append(f"[{last_v}]ass='{_escape_ffmpeg_path(ass_path)}'[v_ass]")
        last_v = "v_ass"
    else:
        if cap_idx is not None:
            filter_parts.append(f"[{cap_idx}:v]scale={out_w}:{out_h},fps=30[cap_s]")
            filter_parts.append(f"[{last_v}][cap_s]overlay=0:0:shortest=1[v_cap]")
            last_v = "v_cap"
        if hook_idx is not None and hook_overlay:
            _, hs, he = hook_overlay
            filter_parts.append(f"[{hook_idx}:v]scale={out_w}:{out_h}[hook_s]")
            filter_parts.append(
                f"[{last_v}][hook_s]overlay=0:0:shortest=1:enable='between(t,{hs:.2f},{he:.2f})'[v_hook]"
            )
            last_v = "v_hook"
        if wm_idx is not None:
            filter_parts.append(f"[{wm_idx}:v]scale={out_w}:{out_h}[wm_s]")
            filter_parts.append(f"[{last_v}][wm_s]overlay=0:0:shortest=1[v_wm]")
            last_v = "v_wm"

    filter_parts.append(f"[{last_v}]format=yuv420p[vout]")

    # Audio mix with strong Auto-Ducking so French voiceover cuts cleanly over the music video beat
    if bgm_idx is not None:
        vol = max(0.08, min(0.45, music_volume))
        fade_out = max(0.5, total_duration - 0.8)
        filter_parts.append(
            f"[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9,asplit=2[vo_m][vo_sc];"
            f"[{bgm_idx}:a]volume={vol:.3f},afade=t=in:st=0:d=0.2,afade=t=out:st={fade_out:.2f}:d=0.8[bgm_r];"
            f"[bgm_r][vo_sc]sidechaincompress=threshold=0.018:ratio=7:attack=15:release=250[bgm_d];"
            f"[vo_m][bgm_d]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
    else:
        filter_parts.append("[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9[aout]")

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-t",
            f"{total_duration:.2f}",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "22",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(output_mp4),
        ]
    )

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur rendu Décryptage Clip : {res.stderr[-450:]}")

    subprocess.run(
        [ffmpeg_bin, "-y", "-ss", "1.0", "-i", str(output_mp4), "-vframes", "1", "-q:v", "3", str(output_thumb)],
        capture_output=True,
        check=False,
    )
    return output_mp4, output_thumb, total_duration
