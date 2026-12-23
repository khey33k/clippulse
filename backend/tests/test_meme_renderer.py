"""End-to-end tests for Meme POV / Funny Reaction renderer."""
from pathlib import Path
import subprocess
import tempfile

from PIL import Image

from services.meme_renderer import (
    _build_vine_boom_wav,
    _render_meme_overlay_png,
    generate_meme_ideas,
    render_meme_pov_video,
    resolve_meme_media_path,
)


def test_meme_overlay_and_ideas(tmp_path: Path):
    ideas = generate_meme_ideas("parents")
    assert len(ideas) >= 1
    assert any("mere" in i["caption"].lower() or "mère" in i["caption"].lower() for i in ideas)

    png = _render_meme_overlay_png(
        caption_text="ta eu le malheur de reveiller ta mere en plein milieu de la nuit",
        text_position="center",
        text_style="tiktok_classic",
        watermark_text="@clip.rd54",
        out_png=tmp_path / "overlay.png",
    )
    assert png.exists() and png.stat().st_size > 4000
    with Image.open(png) as im:
        assert im.size == (1080, 1920)


def test_meme_media_id_validation(tmp_path: Path):
    assert resolve_meme_media_path(tmp_path, "../etc/passwd") is None
    valid = tmp_path / "mm-abc123456789.jpg"
    Image.new("RGB", (640, 640), (30, 50, 90)).save(valid)
    assert resolve_meme_media_path(tmp_path, "mm-abc123456789") == valid


def test_meme_split_reaction_full_render(tmp_path: Path):
    img1 = tmp_path / "setup.jpg"
    img2 = tmp_path / "drop.jpg"
    Image.new("RGB", (720, 1280), (45, 70, 120)).save(img1)
    Image.new("RGB", (720, 1280), (180, 40, 40)).save(img2)

    boom = _build_vine_boom_wav(tmp_path / "boom.wav", duration=5.0, drop_sec=2.1)
    assert boom.exists() and boom.stat().st_size > 100000

    out_mp4 = tmp_path / "meme_split.mp4"
    res = render_meme_pov_video(
        caption_text="ta eu le malheur de reveiller ta mere en plein milieu de la nuit",
        media_1=img1,
        media_2=img2,
        output_mp4=out_mp4,
        work_dir=tmp_path / "work",
        effect_style="split_reaction",
        text_position="center",
        text_style="tiktok_classic",
        target_duration=5.0,
        drop_ratio=0.42,
        red_rage_filter=True,
        bass_boost_drop=True,
        music_preset="none",
        watermark_text="@clip.rd54",
    )
    assert res.exists() and res.stat().st_size > 30000
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert probe.stdout.strip() == "1080,1920"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        test_meme_overlay_and_ideas(p)
        test_meme_media_id_validation(p)
        test_meme_split_reaction_full_render(p)
    print("ALL MEME POV RENDERER TESTS PASSED!")
