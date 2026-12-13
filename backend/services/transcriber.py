import os
import subprocess
import threading
from pathlib import Path
from typing import List, Optional

from models import TranscriptSegment
from services.editor import resolve_ffmpeg_bin

_MODEL_LOCK = threading.Lock()
_WHISPER_MODEL = None


def _get_whisper_model():
    """
    Lazily loads a lightweight local faster-whisper model (int8 on Apple Silicon CPU):
    - ~145 MB disk footprint (base) or ~75 MB (tiny in low-memory mode)
    - 100% free, offline after first download, millisecond word-level timestamps!
    """
    global _WHISPER_MODEL
    if _WHISPER_MODEL is not None:
        return _WHISPER_MODEL
    with _MODEL_LOCK:
        if _WHISPER_MODEL is not None:
            return _WHISPER_MODEL
        from faster_whisper import WhisperModel  # type: ignore

        model_size = os.getenv(
            "WHISPER_MODEL",
            "tiny" if os.getenv("LOW_MEMORY_MODE") == "1" else "base",
        )
        _WHISPER_MODEL = WhisperModel(model_size, device="cpu", compute_type="int8")
        return _WHISPER_MODEL


def transcribe_clip_with_whisper(
    video_path: Path,
    work_dir: Path,
    time_offset: float = 0.0,
    language: Optional[str] = None,
    start_sec: float = 0.0,
    duration_sec: Optional[float] = None,
    clip_tag: str = "",
) -> List[TranscriptSegment]:
    """
    Extracts at most 180s of 16kHz mono WAV from video_path[start_sec : start_sec+duration_sec]
    and transcribes word-by-word with local faster-whisper, grouping words into crisp 2-3 word
    TikTok karaoke phrases with exact millisecond timestamps.

    Strictly capped at <= 180s (<= 6.5 MB PCM WAV) so a full-length podcast can NEVER freeze CPU.
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    safe_tag = f"_{clip_tag}" if clip_tag else ""
    wav_path = work_dir / f"whisper_16k{safe_tag}.wav"

    capped_dur = min(180.0, max(2.0, float(duration_sec))) if duration_sec is not None else 180.0
    cmd = [ffmpeg_bin, "-y"]
    if start_sec > 0.01:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-t", f"{capped_dur:.3f}", "-i", str(video_path)])
    cmd.extend(
        [
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "wav",
            str(wav_path),
        ]
    )

    try:
        res = subprocess.run(cmd, capture_output=True, check=False, timeout=60)
        if res.returncode != 0 or not wav_path.exists():
            return []

        wav_size = wav_path.stat().st_size
        # 16kHz * 2 bytes/sample = 32,000 bytes/sec -> 6.5 MB is ~203s max safety guard
        if wav_size < 1600 or wav_size > 6_500_000:
            return []

        model = _get_whisper_model()
        segments_iter, _info = model.transcribe(
            str(wav_path),
            language=language,
            word_timestamps=True,
            vad_filter=True,
            beam_size=1,
        )

        words_flat = []
        for seg in segments_iter:
            if getattr(seg, "words", None):
                for w in seg.words:
                    txt = str(w.word or "").strip()
                    if txt:
                        words_flat.append((float(w.start), float(w.end), txt))
            else:
                txt = str(seg.text or "").strip()
                if txt:
                    words_flat.append((float(seg.start), float(seg.end), txt))

        if not words_flat:
            return []

        # Group into crisp non-overlapping 2-3 word TikTok Hormozi karaoke chunks
        phrases: List[TranscriptSegment] = []
        buf: List[str] = []
        b_start = words_flat[0][0]
        b_end = words_flat[0][1]

        for ws, we, wt in words_flat:
            gap = ws - b_end if buf else 0.0
            should_flush = (
                len(buf) >= 3
                or (buf and len(" ".join(buf)) + len(wt) > 19)
                or (buf and gap > 0.35)
                or (buf and buf[-1].endswith((".", "!", "?", ",")))
            )
            if should_flush:
                phrases.append(
                    TranscriptSegment(
                        start=round(time_offset + b_start, 3),
                        end=round(time_offset + max(b_end, b_start + 0.14), 3),
                        text=" ".join(buf),
                    )
                )
                buf = [wt]
                b_start = ws
                b_end = we
            else:
                if not buf:
                    b_start = ws
                buf.append(wt)
                b_end = we

        if buf:
            phrases.append(
                TranscriptSegment(
                    start=round(time_offset + b_start, 3),
                    end=round(time_offset + max(b_end, b_start + 0.14), 3),
                    text=" ".join(buf),
                )
            )

        # Enforce strict non-overlap guarantee
        cleaned: List[TranscriptSegment] = []
        for idx, ph in enumerate(phrases):
            s = ph.start
            e = ph.end
            if idx + 1 < len(phrases) and e > phrases[idx + 1].start - 0.015:
                e = max(s + 0.1, round(phrases[idx + 1].start - 0.015, 3))
            cleaned.append(TranscriptSegment(start=s, end=e, text=ph.text))

        return cleaned
    except Exception:
        return []
    finally:
        wav_path.unlink(missing_ok=True)
