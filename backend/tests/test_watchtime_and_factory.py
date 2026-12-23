"""Tests unitaires pour les upgrades 1.2 (6 frames + 7 thèmes), 1.3 (Usine Auto) et 2 (Emojis, B-Roll, Active Speaker, Seamless Loop)."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import TranscriptSegment  # noqa: E402
from services.batch_factory import FactoryQueueManager  # noqa: E402
from services.broll_inserter import _render_ken_burns_broll, extract_broll_queries  # noqa: E402
from services.editor import (  # noqa: E402
    _build_concat_caption_stream,
    _detect_trailing_speech_end,
    _pick_chunk_emoji,
    generate_tiktok_ass_file,
    render_tiktok_clip,
    resolve_ffmpeg_bin,
)
from services.viral_pack import (  # noqa: E402
    COVER_THEME_PRESETS,
    extract_cover_candidate_frames,
    generate_clip_cover_jpg,
)


def test_dynamic_emoji_picker_and_no_repeat():
    assert _pick_chunk_emoji(["70°", "de", "pente", "glacier"]) == "❄️"
    assert _pick_chunk_emoji(["un", "million", "d'euros"]) == "💰"
    assert _pick_chunk_emoji(["un", "million", "d'euros"], prev_emoji="💰") == ""
    assert _pick_chunk_emoji(["la", "mort", "en", "face"]) == "💀"
    assert _pick_chunk_emoji(["bonjour", "tout", "le", "monde"]) == ""


def test_ass_and_pil_subtitles_with_emojis():
    tmp = Path(tempfile.mkdtemp(prefix="cp_test_sub_"))
    try:
        segs = [
            TranscriptSegment(start=0.0, end=2.2, text="C'est un danger mortel sur le glacier"),
            TranscriptSegment(start=2.3, end=4.8, text="Il gagne un million d'euros en finale"),
        ]
        ass = generate_tiktok_ass_file(
            segments=segs,
            clip_start=0.0,
            clip_end=5.0,
            pacing_speed=1.0,
            caption_style="hormozi",
            hook_text="TEST HOOK",
            title_overlay_mode="hook_3s",
            watermark_text="@clip.rd54",
            output_ass=tmp / "test.ass",
            subtitle_emojis=True,
        )
        content = ass.read_text(encoding="utf-8")
        assert "💰" in content
        assert "\\fscx115" in content

        concat_file, hook_ov, wm_png = _build_concat_caption_stream(
            segments=segs,
            clip_start=0.0,
            clip_end=5.0,
            pacing_speed=1.0,
            final_duration=5.0,
            caption_style="hormozi",
            hook_text="TEST HOOK",
            title_overlay_mode="hook_3s",
            watermark_text="@clip.rd54",
            overlay_dir=tmp / "ov",
            subtitle_emojis=True,
        )
        assert concat_file is not None and concat_file.exists()
        assert hook_ov is not None and wm_png is not None
        cap_pngs = sorted((tmp / "ov").glob("cap_*.png"))
        assert len(cap_pngs) >= 4
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_all_7_niche_cover_themes_and_6_frames():
    tmp = Path(tempfile.mkdtemp(prefix="cp_test_themes_"))
    try:
        ffmpeg = resolve_ffmpeg_bin()
        src_mp4 = tmp / "sample.mp4"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=25:duration=6",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=6",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-c:a",
                "aac",
                str(src_mp4),
            ],
            capture_output=True,
            check=True,
            timeout=25,
        )

        frames = extract_cover_candidate_frames(src_mp4, None, tmp / "frames", count=6)
        assert len(frames) == 6
        assert sum(1 for f in frames if f["is_best"]) == 1

        for style in COVER_THEME_PRESETS.keys():
            out = tmp / f"cov_{style}.jpg"
            generate_clip_cover_jpg(
                thumb_path=None,
                video_path=src_mp4,
                title="Partie 2/5 — Mentalité de Champion",
                hook_text="LA DISCIPLINE BAT LE TALENT",
                watermark_text="@clip.rd54",
                out_jpg=out,
                style=style,
                frame_pct=0.56,
            )
            assert out.exists() and out.stat().st_size > 20000
            with Image.open(out) as im:
                assert im.size == (1080, 1920)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_broll_query_and_ken_burns_render():
    qs = extract_broll_queries("70° de pente glacier", "C'est un danger sur la montagne et un million d'euros", count=2)
    assert len(qs) == 2

    tmp = Path(tempfile.mkdtemp(prefix="cp_test_br_"))
    try:
        photo = tmp / "photo.jpg"
        Image.new("RGB", (1200, 800), (40, 100, 160)).save(photo, format="JPEG")
        out_mp4 = tmp / "broll.mp4"
        ok = _render_ken_burns_broll(photo, out_mp4, 720, 1280, duration_sec=1.5)
        assert ok and out_mp4.exists() and out_mp4.stat().st_size > 15000
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_seamless_loop_trim_and_render():
    tmp = Path(tempfile.mkdtemp(prefix="cp_test_loop_"))
    try:
        ffmpeg = resolve_ffmpeg_bin()
        src_mp4 = tmp / "src.mp4"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=25:duration=7",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=330:duration=7",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-c:a",
                "aac",
                str(src_mp4),
            ],
            capture_output=True,
            check=True,
            timeout=25,
        )
        segs = [
            TranscriptSegment(start=0.2, end=2.5, text="Regarde ce secret incroyable"),
            TranscriptSegment(start=2.6, end=5.1, text="C'est un vrai choc mental"),
        ]
        trimmed_end = _detect_trailing_speech_end(src_mp4, 0.0, 6.8, segs)
        assert trimmed_end < 5.5

        out_mp4, out_thumb, dur = render_tiktok_clip(
            source_video=src_mp4,
            segments=segs,
            start_time=0.0,
            end_time=6.8,
            output_mp4=tmp / "out.mp4",
            output_thumb=tmp / "out.jpg",
            caption_style="hormozi",
            framing_mode="auto_9_16",
            pacing_speed=1.0,
            hook_text="TEST LOOP",
            add_hook_banner=True,
            auto_zoom=False,
            enhance_audio=True,
            work_dir=tmp / "work",
            music_preset="none",
            watermark_text="@clip.rd54",
            face_tracking=False,
            active_speaker=True,
            subtitle_emojis=True,
            auto_broll=False,
            seamless_loop=True,
        )
        assert out_mp4.exists() and out_mp4.stat().st_size > 20000
        assert out_thumb.exists()
        assert dur < 5.6
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_factory_queue_persistence_and_disk_guard():
    tmp = Path(tempfile.mkdtemp(prefix="cp_test_fac_"))
    try:
        mgr = FactoryQueueManager(tmp)
        snap = mgr.get_snapshot()
        assert snap["items"] == []
        assert snap["disk_free_gb"] > 0
        # Persist directly without starting worker thread on fake URL
        mgr.items.append({"id": "fac-1234", "status": "completed", "label": "Test"})
        mgr._save()
        mgr2 = FactoryQueueManager(tmp)
        assert len(mgr2.items) == 1
        assert mgr2.clear_finished() == 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
