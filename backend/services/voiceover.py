import asyncio
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple

from models import TranscriptSegment

FRENCH_VOICES: Dict[str, Dict[str, str]] = {
    "henri": {
        "id": "fr-FR-HenriNeural",
        "label": "Henri • Grave & Captivant",
        "style": "Storytelling, mystères, PNL, cinéma",
    },
    "remy": {
        "id": "fr-FR-RemyMultilingualNeural",
        "label": "Rémy • Dynamique TikTok",
        "style": "Rap, business, anecdotes rythmées",
    },
    "denise": {
        "id": "fr-FR-DeniseNeural",
        "label": "Denise • Claire & Moderne",
        "style": "Faits divers, psycho, culture",
    },
    "vivienne": {
        "id": "fr-FR-VivienneMultilingualNeural",
        "label": "Vivienne • Expressive",
        "style": "Histoires virales, twists",
    },
}


def resolve_voice_id(voice_key: str) -> str:
    return FRENCH_VOICES.get(voice_key, FRENCH_VOICES["henri"])["id"]


def probe_audio_duration(audio_path: Path) -> float:
    ffprobe = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    if Path(ffprobe).exists():
        try:
            res = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(audio_path),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            if res.returncode == 0 and res.stdout.strip():
                try:
                    return max(0.5, float(res.stdout.strip()))
                except ValueError:
                    pass
        except subprocess.TimeoutExpired:
            pass

    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    try:
        res = subprocess.run(
            [ffmpeg, "-i", str(audio_path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except subprocess.TimeoutExpired:
        pass
    return 4.0


async def _edge_tts_generate(
    text: str, voice_id: str, rate_str: str, out_mp3: Path
) -> List[TranscriptSegment]:
    import edge_tts  # type: ignore

    communicate = edge_tts.Communicate(
        text=text, voice=voice_id, rate=rate_str, boundary="WordBoundary"
    )
    word_segments: List[TranscriptSegment] = []

    with open(out_mp3, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = max(0.06, chunk["duration"] / 10_000_000.0)
                w_text = str(chunk.get("text", "")).strip()
                if w_text:
                    word_segments.append(
                        TranscriptSegment(
                            start=round(start_s, 3),
                            end=round(start_s + dur_s, 3),
                            text=w_text,
                        )
                    )

    return word_segments


def _fallback_macos_say(text: str, out_mp3: Path) -> List[TranscriptSegment]:
    aiff_path = out_mp3.with_suffix(".aiff")
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    say_bin = shutil.which("say")

    if say_bin:
        for mac_voice in ("Thomas", "Amelie", "Audrey", None):
            aiff_path.unlink(missing_ok=True)
            say_cmd = [say_bin, "-r", "195", "-o", str(aiff_path), text]
            if mac_voice:
                say_cmd[1:1] = ["-v", mac_voice]
            try:
                subprocess.run(
                    say_cmd,
                    check=False,
                    capture_output=True,
                    timeout=25,
                )
            except subprocess.TimeoutExpired:
                aiff_path.unlink(missing_ok=True)
                continue
            if aiff_path.exists() and aiff_path.stat().st_size > 500:
                try:
                    subprocess.run(
                        [ffmpeg, "-y", "-i", str(aiff_path), "-c:a", "libmp3lame", "-q:a", "3", str(out_mp3)],
                        check=False,
                        capture_output=True,
                        timeout=25,
                    )
                except subprocess.TimeoutExpired:
                    pass
                aiff_path.unlink(missing_ok=True)
                if out_mp3.exists() and out_mp3.stat().st_size >= 500:
                    break

    if not out_mp3.exists() or out_mp3.stat().st_size < 500:
        est_dur = max(3.0, len(text.split()) / 2.6)
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-t",
                f"{est_dur:.2f}",
                "-c:a",
                "libmp3lame",
                str(out_mp3),
            ],
            check=True,
            capture_output=True,
            timeout=25,
        )

    dur = probe_audio_duration(out_mp3)
    words = [w for w in re.findall(r"\S+", text) if w]
    if not words:
        return []
    total_chars = sum(max(1, len(w)) for w in words)
    segs: List[TranscriptSegment] = []
    cursor = 0.05
    usable = max(0.4, dur - 0.1)
    for w in words:
        w_dur = usable * (max(1, len(w)) / total_chars)
        segs.append(
            TranscriptSegment(
                start=round(cursor, 3),
                end=round(cursor + w_dur, 3),
                text=w,
            )
        )
        cursor += w_dur
    return segs


def _group_words_to_phrases(
    word_segs: List[TranscriptSegment],
) -> List[TranscriptSegment]:
    """
    Groups individual word boundaries into crisp 3-word TikTok caption phrases
    while preserving exact spoken timing and zero overlaps.
    """
    if not word_segs:
        return []
    phrases: List[TranscriptSegment] = []
    buf: List[TranscriptSegment] = []
    buf_chars = 0

    for ws in word_segs:
        if buf and (len(buf) >= 3 or buf_chars + len(ws.text) > 19):
            phrases.append(
                TranscriptSegment(
                    start=buf[0].start,
                    end=max(buf[0].start + 0.12, buf[-1].end),
                    text=" ".join(b.text for b in buf),
                )
            )
            buf = [ws]
            buf_chars = len(ws.text)
        else:
            buf.append(ws)
            buf_chars += len(ws.text) + 1

    if buf:
        phrases.append(
            TranscriptSegment(
                start=buf[0].start,
                end=max(buf[0].start + 0.12, buf[-1].end),
                text=" ".join(b.text for b in buf),
            )
        )

    # Strictly clamp consecutive phrases
    for i in range(len(phrases) - 1):
        if phrases[i].end > phrases[i + 1].start:
            phrases[i].end = max(phrases[i].start + 0.08, phrases[i + 1].start - 0.01)

    return phrases


def synthesize_french_voiceover(
    text: str,
    out_mp3: Path,
    voice_key: str = "henri",
    speed_multiplier: float = 1.05,
) -> Tuple[Path, float, List[TranscriptSegment]]:
    """
    Synthesizes studio-grade French neural voiceover with millisecond-synced
    caption phrases using Microsoft Edge Neural TTS (0€, no API key).
    Falls back gracefully to macOS native speech if offline.
    """
    clean_text = re.sub(r"\s+", " ", text).strip()
    if not clean_text:
        clean_text = "Regarde bien ce qui va se passer."

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    voice_id = resolve_voice_id(voice_key)
    pct = int(round((speed_multiplier - 1.0) * 100))
    # Default slightly punchy TikTok narration (+6% to +16%)
    pct = max(-10, min(28, pct + 6))
    rate_str = f"{pct:+d}%"

    word_segs: List[TranscriptSegment] = []
    try:
        word_segs = asyncio.run(
            asyncio.wait_for(
                _edge_tts_generate(clean_text, voice_id, rate_str, out_mp3),
                timeout=25.0,
            )
        )
        if not out_mp3.exists() or out_mp3.stat().st_size < 1000:
            raise RuntimeError("Empty edge-tts output")
    except Exception:
        out_mp3.unlink(missing_ok=True)
        word_segs = _fallback_macos_say(clean_text, out_mp3)

    duration = probe_audio_duration(out_mp3)
    if not word_segs:
        # Build proportional timing if provider omitted WordBoundary chunks
        words = re.findall(r"\S+", clean_text)
        total_chars = sum(max(1, len(w)) for w in words) or 1
        cur = 0.05
        usable = max(0.3, duration - 0.1)
        for w in words:
            d = usable * (max(1, len(w)) / total_chars)
            word_segs.append(TranscriptSegment(start=round(cur, 3), end=round(cur + d, 3), text=w))
            cur += d

    phrases = _group_words_to_phrases(word_segs)
    return out_mp3, duration, phrases
