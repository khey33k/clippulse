import asyncio
import base64
import os
import re
import shutil
import subprocess
import threading
import time
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx

from models import TranscriptSegment

# Upgraded 2025/2026 voices:
# 1) Primary (when GEMINI_API_KEY is present): Gemini 2.5 Flash Preview TTS — studio human prosody!
# 2) Fallback (0 € no-key): Microsoft Edge Multilingual Neural voices (much warmer than old HenriNeural)
FRENCH_VOICES: Dict[str, Dict[str, str]] = {
    "henri": {
        "id": "fr-FR-RemyMultilingualNeural",
        "gemini_voice": "Charon",
        "label": "Henri • Grave & Captivant",
        "style": "Storytelling, mystères, PNL, cinéma",
    },
    "remy": {
        "id": "fr-FR-RemyMultilingualNeural",
        "gemini_voice": "Fenrir",
        "label": "Rémy • Dynamique TikTok",
        "style": "Rap, business, anecdotes rythmées",
    },
    "denise": {
        "id": "fr-FR-VivienneMultilingualNeural",
        "gemini_voice": "Aoede",
        "label": "Denise • Claire & Moderne",
        "style": "Faits divers, psycho, culture",
    },
    "vivienne": {
        "id": "fr-FR-VivienneMultilingualNeural",
        "gemini_voice": "Kore",
        "label": "Vivienne • Expressive",
        "style": "Histoires virales, twists",
    },
}

_GEMINI_TTS_LOCK = threading.Lock()
_GEMINI_TTS_LAST_TS = 0.0
_GEMINI_TTS_EXHAUSTED_UNTIL = 0.0


def resolve_voice_id(voice_key: str) -> str:
    return FRENCH_VOICES.get(voice_key, FRENCH_VOICES["henri"])["id"]


def resolve_gemini_voice(voice_key: str) -> str:
    return FRENCH_VOICES.get(voice_key, FRENCH_VOICES["henri"])["gemini_voice"]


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


def _polish_voice_audio(
    src_path: Path,
    out_mp3: Path,
    voice_key: str = "henri",
    speed_multiplier: float = 1.0,
    apply_tempo: bool = False,
) -> bool:
    """
    Studio podcast vocal mastering chain (removes metallic 24kHz/48kbps sheen from TTS):
    - Trims dead air cleanly
    - Adds warm studio chest resonance + de-nasal dip + crisp vocal presence + 44.1kHz stereo 192k
    """
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    warm_gain = 2.8 if voice_key == "henri" else 2.0
    af_parts = [
        "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB",
        "areverse,silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,areverse",
        "highpass=f=75",
        f"equalizer=f=175:width_type=o:width=1.2:g={warm_gain:.1f}",
        "equalizer=f=950:width_type=o:width=1.4:g=-1.5",
        "equalizer=f=3200:width_type=o:width=1.2:g=1.8",
        "equalizer=f=8500:width_type=o:width=1.5:g=1.2",
    ]
    if apply_tempo:
        tempo = max(0.92, min(1.16, float(speed_multiplier)))
        if abs(tempo - 1.0) >= 0.02:
            af_parts.append(f"atempo={tempo:.2f}")
    af_parts.append("aresample=44100")

    tmp_out = out_mp3.with_suffix(".pol.mp3")
    res = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(src_path),
            "-af",
            ",".join(af_parts),
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(tmp_out),
        ],
        capture_output=True,
        check=False,
        timeout=30,
    )
    if res.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 1200:
        tmp_out.replace(out_mp3)
        return True
    tmp_out.unlink(missing_ok=True)
    return False


def _try_gemini_tts(
    text: str,
    voice_key: str,
    speed_multiplier: float,
    out_mp3: Path,
) -> bool:
    """
    Synthesizes ultra-natural, human-grade French storytelling narration using
    Gemini 2.5 Flash Preview TTS (real breathing, warm tone, zero robotic cadence).
    """
    global _GEMINI_TTS_LAST_TS, _GEMINI_TTS_EXHAUSTED_UNTIL

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or time.time() < _GEMINI_TTS_EXHAUSTED_UNTIL:
        return False

    gemini_voice = resolve_gemini_voice(voice_key)
    style_hint = (
        "Lis exactement ce texte en français avec une voix humaine naturelle, chaleureuse, "
        "posée et captivante de narrateur documentaire TikTok (sans rien ajouter, sans commentaire) :\n"
    )

    with _GEMINI_TTS_LOCK:
        # Gentle spacing to avoid burst 429 when multiple scenes run in parallel
        gap = time.time() - _GEMINI_TTS_LAST_TS
        if gap < 0.75:
            time.sleep(0.75 - gap)
        _GEMINI_TTS_LAST_TS = time.time()

    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key={api_key}",
                json={
                    "contents": [{"parts": [{"text": f"{style_hint}{text}"}]}],
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {
                            "voiceConfig": {
                                "prebuiltVoiceConfig": {"voiceName": gemini_voice}
                            }
                        },
                    },
                },
            )
        if r.status_code == 429:
            _GEMINI_TTS_EXHAUSTED_UNTIL = time.time() + 120.0
            return False
        if r.status_code != 200:
            return False

        parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
        inline = next((p.get("inlineData") for p in parts if p.get("inlineData")), None)
        if not inline or not inline.get("data"):
            return False

        pcm_bytes = base64.b64decode(inline["data"])
        if len(pcm_bytes) < 2000:
            return False

        mime = str(inline.get("mimeType") or "")
        sr_m = re.search(r"rate=(\d+)", mime)
        sr = int(sr_m.group(1)) if sr_m else 24000

        raw_wav = out_mp3.with_suffix(".gem.wav")
        with wave.open(str(raw_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm_bytes)

        ok = _polish_voice_audio(
            raw_wav, out_mp3, voice_key=voice_key, speed_multiplier=speed_multiplier, apply_tempo=True
        )
        raw_wav.unlink(missing_ok=True)
        return ok
    except Exception:
        return False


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
            say_cmd = [say_bin, "-r", "185", "-o", str(aiff_path), text]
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

    return _build_weighted_word_timings(text, probe_audio_duration(out_mp3))


def _build_weighted_word_timings(text: str, duration: float) -> List[TranscriptSegment]:
    """Builds natural speech-weighted word timings (respecting punctuation pauses)."""
    words = [w for w in re.findall(r"\S+", text) if w]
    if not words:
        return []
    weights: List[float] = []
    for w in words:
        base = max(2.0, float(len(re.sub(r"[^\w]", "", w))))
        if w.endswith((".", "!", "?", "…")):
            base += 4.5
        elif w.endswith((",", ";", ":")):
            base += 2.2
        weights.append(base)
    total_w = sum(weights) or 1.0
    cursor = 0.04
    usable = max(0.35, duration - 0.08)
    segs: List[TranscriptSegment] = []
    for w, wt in zip(words, weights):
        d = usable * (wt / total_w)
        segs.append(
            TranscriptSegment(
                start=round(cursor, 3),
                end=round(cursor + d, 3),
                text=w,
            )
        )
        cursor += d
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
    Synthesizes human-grade French narration:
    1. Gemini 2.5 Flash Preview TTS (studio-natural human breathing & intonation, 0 €)
    2. Microsoft Edge Multilingual Neural TTS fallback (natural rate, zero robotic speedup)
    3. macOS native speech offline fallback
    """
    clean_text = re.sub(r"\s+", " ", text).strip()
    if not clean_text:
        clean_text = "Regarde bien ce qui va se passer."

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    word_segs: List[TranscriptSegment] = []

    # 1. Primary: Gemini 2.5 Flash human narrator
    used_gemini = _try_gemini_tts(clean_text, voice_key, speed_multiplier, out_mp3)

    if not used_gemini:
        # 2. Fallback: Edge Multilingual Neural + Broadcast Studio Vocal Mastering (warm, 44.1kHz, 192k!)
        voice_id = resolve_voice_id(voice_key)
        base_offset = -8 if voice_key == "henri" else (-2 if voice_key == "remy" else -4)
        pct = max(-12, min(8, int(round((speed_multiplier - 1.0) * 100)) + base_offset))
        rate_str = f"{pct:+d}%"
        raw_edge = out_mp3.with_suffix(".edge.mp3")
        try:
            word_segs = asyncio.run(
                asyncio.wait_for(
                    _edge_tts_generate(clean_text, voice_id, rate_str, raw_edge),
                    timeout=25.0,
                )
            )
            if not raw_edge.exists() or raw_edge.stat().st_size < 1000:
                raise RuntimeError("Empty edge-tts output")
            if not _polish_voice_audio(raw_edge, out_mp3, voice_key=voice_key, apply_tempo=False):
                raw_edge.replace(out_mp3)
            else:
                raw_edge.unlink(missing_ok=True)
        except Exception:
            raw_edge.unlink(missing_ok=True)
            out_mp3.unlink(missing_ok=True)
            word_segs = _fallback_macos_say(clean_text, out_mp3)

    duration = probe_audio_duration(out_mp3)
    if not word_segs:
        word_segs = _build_weighted_word_timings(clean_text, duration)

    phrases = _group_words_to_phrases(word_segs)
    return out_mp3, duration, phrases


def _synthesize_batch_chunk(
    clean_texts: List[str],
    out_mp3s: List[Path],
    voice_key: str,
    speed_multiplier: float,
    chunk_tag: str,
) -> List[Tuple[Path, float, List[TranscriptSegment]]]:
    if len(clean_texts) == 1:
        return [synthesize_french_voiceover(clean_texts[0], out_mp3s[0], voice_key, speed_multiplier)]

    joined = "\n\n...\n\n".join(clean_texts)
    full_mp3 = out_mp3s[0].parent / f"_batch_gemini_voice_{chunk_tag}.mp3"
    full_mp3.parent.mkdir(parents=True, exist_ok=True)

    if _try_gemini_tts(
        "Fais une courte pause silencieuse entre chaque paragraphe, ne lis pas les points de suspension :\n\n"
        + joined,
        voice_key=voice_key,
        speed_multiplier=speed_multiplier,
        out_mp3=full_mp3,
    ):
        total_dur = probe_audio_duration(full_mp3)
        total_words = sum(len(t.split()) for t in clean_texts)
        min_expected = max(2.5, len(clean_texts) * 1.1, total_words / 4.2)
        if total_dur >= min_expected:
            ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
            sd = subprocess.run(
                [ffmpeg, "-i", str(full_mp3), "-af", "silencedetect=noise=-34dB:d=0.18", "-f", "null", "-"],
                capture_output=True,
                text=True,
                check=False,
                timeout=25,
            )
            pauses: List[Tuple[float, float]] = []
            for m in re.finditer(
                r"silence_start:\s*([\d.]+).*?silence_end:\s*([\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)",
                sd.stderr,
                re.S,
            ):
                s0, s1, dur_p = float(m.group(1)), float(m.group(2)), float(m.group(3))
                pauses.append(((s0 + s1) * 0.5, dur_p))

            # Character-proportion expected split times, snapped to deepest nearby breath pause
            char_lens = [max(8, len(t)) for t in clean_texts]
            total_chars = float(sum(char_lens))
            cuts: List[float] = [0.0]
            cum = 0.0
            for cl in char_lens[:-1]:
                cum += cl
                expected = total_dur * (cum / total_chars)
                win = max(1.1, (total_dur / len(clean_texts)) * 0.48)
                candidates = [
                    (mid, pdur)
                    for (mid, pdur) in pauses
                    if abs(mid - expected) <= win and mid > cuts[-1] + 0.8 and mid < total_dur - 0.8
                ]
                if candidates:
                    best_mid = max(
                        candidates,
                        key=lambda x: x[1] - 0.12 * abs(x[0] - expected),
                    )[0]
                    cuts.append(round(best_mid, 3))
                else:
                    cuts.append(round(max(cuts[-1] + 0.8, min(total_dur - 0.8, expected)), 3))
            cuts.append(round(total_dur, 3))

            results: List[Tuple[Path, float, List[TranscriptSegment]]] = []
            all_ok = True
            for i, (txt, out_p) in enumerate(zip(clean_texts, out_mp3s)):
                t_a, t_b = cuts[i], cuts[i + 1]
                seg_d = max(0.5, t_b - t_a)
                fade_out_st = max(0.05, seg_d - 0.02)
                res = subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-ss",
                        f"{t_a:.3f}",
                        "-t",
                        f"{seg_d:.3f}",
                        "-i",
                        str(full_mp3),
                        "-af",
                        f"afade=t=in:st=0:d=0.015,afade=t=out:st={fade_out_st:.3f}:d=0.02",
                        "-ar",
                        "44100",
                        "-ac",
                        "2",
                        "-c:a",
                        "libmp3lame",
                        "-b:a",
                        "192k",
                        str(out_p),
                    ],
                    capture_output=True,
                    check=False,
                    timeout=20,
                )
                if res.returncode != 0 or not out_p.exists() or out_p.stat().st_size < 1000:
                    all_ok = False
                    break
                actual_dur = probe_audio_duration(out_p)
                if actual_dur < max(0.8, len(txt.split()) / 5.2):
                    all_ok = False
                    break
                wsegs = _build_weighted_word_timings(txt, actual_dur)
                results.append((out_p, actual_dur, _group_words_to_phrases(wsegs)))

            full_mp3.unlink(missing_ok=True)
            if all_ok and len(results) == len(clean_texts):
                return results
        else:
            full_mp3.unlink(missing_ok=True)

    # Fallback: per-scene studio-mastered Edge Multilingual Neural
    return [
        synthesize_french_voiceover(txt, out_p, voice_key=voice_key, speed_multiplier=speed_multiplier)
        for txt, out_p in zip(clean_texts, out_mp3s)
    ]


def synthesize_scenes_voiceover(
    narrations: List[str],
    out_mp3s: List[Path],
    voice_key: str = "henri",
    speed_multiplier: float = 1.03,
) -> List[Tuple[Path, float, List[TranscriptSegment]]]:
    """
    Quota-smart multi-scene French voiceover engine:
    - Chunks multi-scene narrations into safe <=6-scene Gemini 2.5 Flash Preview TTS batches
      (so even 18-scene 90s documentaries stay well under API audio duration limits while keeping
      continuous studio-natural breathing & prosody!)
    - Seamlessly falls back to studio-mastered Edge Multilingual Neural (192k / 44.1kHz warm EQ)
      whenever Gemini TTS quota is exhausted.
    """
    if not narrations:
        return []
    if len(narrations) == 1:
        return [synthesize_french_voiceover(narrations[0], out_mp3s[0], voice_key, speed_multiplier)]

    clean_texts = [re.sub(r"\s+", " ", t).strip() or "Regarde bien." for t in narrations]
    chunk_size = 6
    all_results: List[Tuple[Path, float, List[TranscriptSegment]]] = []
    for c_idx, start in enumerate(range(0, len(clean_texts), chunk_size)):
        sub_texts = clean_texts[start : start + chunk_size]
        sub_paths = out_mp3s[start : start + chunk_size]
        all_results.extend(
            _synthesize_batch_chunk(
                sub_texts,
                sub_paths,
                voice_key=voice_key,
                speed_multiplier=speed_multiplier,
                chunk_tag=f"c{c_idx}",
            )
        )
    return all_results
