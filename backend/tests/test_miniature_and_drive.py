"""Tests unitaires pour la génération de miniatures 9:16, packs dossier (.zip) et export Drive."""

import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import ClipModel, ScoreBreakdown  # noqa: E402
from services.drive_export import (  # noqa: E402
    build_batch_pack_zip_file,
    build_clip_description_txt,
    build_clip_pack_zip_file,
    export_clips_to_drive,
    extract_drive_folder_id,
    save_drive_config,
    slugify_folder_name,
)
from services.viral_pack import generate_clip_cover_jpg  # noqa: E402


def _sample_clip(cid: str = "rep-test123") -> ClipModel:
    return ClipModel(
        id=cid,
        title="Partie 1/5 — 70° de pente : la mort en face",
        hook_text="70° DE PENTE : LA MORT EN FACE",
        viral_score=96,
        score_breakdown=ScoreBreakdown(hook=97, retention=96, emotion=94, pacing=95),
        start_time=10.0,
        end_time=69.0,
        duration=59.0,
        video_url=f"/media/clips/{cid}.mp4",
        thumbnail_url=f"/media/thumbs/{cid}.jpg",
        cover_url=f"/media/covers/{cid}_cover.jpg",
        source_title="70° DE PENTE • Mike Horn",
        source_url="https://youtu.be/Opx_CxLg2Xo",
        caption_text="Partie 1/5 — 70 degrés de vide sous les pieds avec Mike Horn.",
        hashtags=["#mikehorn", "#alpinisme", "#partie1", "#pourtoi"],
        reason="Tension extrême",
        transcript_excerpt="C'est vraiment raide là.",
        caption_style="hormozi",
        framing_mode="blur_cinema",
        music_preset="lofi_podcast",
        watermark_text="@clip.rd54",
        title_overlay_mode="full_video",
        montage_mode="reportage_series",
        created_at="2026-12-20T09:34:32+00:00",
    )


def test_slugify_and_drive_folder_id():
    assert slugify_folder_name("../../etc/passwd") == "etc_passwd"
    assert slugify_folder_name("Partie 1/5 — 70° de pente!") == "Partie_1_5_70_de_pente"
    assert (
        extract_drive_folder_id(
            "https://drive.google.com/drive/folders/1qwfkCCWGALliQ_WHHD5OVLqZytWCyIH7?usp=sharing"
        )
        == "1qwfkCCWGALliQ_WHHD5OVLqZytWCyIH7"
    )
    assert extract_drive_folder_id("not valid!!!") == ""


def test_cover_generation_all_styles():
    tmp = Path(tempfile.mkdtemp(prefix="cp_test_cov_"))
    try:
        src_thumb = tmp / "thumb.jpg"
        Image.new("RGB", (720, 1280), (45, 90, 140)).save(src_thumb, format="JPEG")
        for style in ("cinema", "impact", "clean"):
            out = tmp / f"cover_{style}.jpg"
            generate_clip_cover_jpg(
                thumb_path=src_thumb,
                title="Partie 1/5 — 70° de pente : la mort en face",
                hook_text="70° DE PENTE : LA MORT EN FACE",
                watermark_text="@clip.rd54",
                out_jpg=out,
                montage_mode="reportage_series",
                viral_score=96,
                style=style,
            )
            assert out.exists() and out.stat().st_size > 20000
            with Image.open(out) as im:
                assert im.size == (1080, 1920)
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)


def test_description_and_zip_packs():
    tmp = Path(tempfile.mkdtemp(prefix="cp_test_zip_"))
    try:
        clip1 = _sample_clip("rep-aaa111")
        clip2 = _sample_clip("rep-bbb222").model_copy(
            update={"title": "Partie 2/5 — Si je fais un pas de travers"}
        )
        mp4 = tmp / "v.mp4"
        mp4.write_bytes(b"FAKE_MP4_DATA" * 100)
        cov = tmp / "c.jpg"
        Image.new("RGB", (1080, 1920), (20, 30, 50)).save(cov, format="JPEG")

        desc = build_clip_description_txt(clip1)
        assert "Partie 1/5" in desc
        assert "#mikehorn" in desc
        assert "video.mp4" in desc and "miniature.jpg" in desc

        zname, zpath = build_clip_pack_zip_file(clip1, mp4, cov)
        assert zname.endswith(".zip")
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            assert any(n.endswith("/video.mp4") for n in names)
            assert any(n.endswith("/miniature.jpg") for n in names)
            assert any(n.endswith("/description.txt") for n in names)
        zpath.unlink(missing_ok=True)

        bname, bpath = build_batch_pack_zip_file([(clip1, mp4, cov), (clip2, mp4, cov)], "Serie_Mike_Horn")
        assert bname == "Serie_Mike_Horn.zip"
        with zipfile.ZipFile(bpath) as zf:
            names = zf.namelist()
            assert any(n.endswith("/00_TOUTES_LES_DESCRIPTIONS.txt") for n in names)
            assert len([n for n in names if n.endswith("/video.mp4")]) == 2
            assert len([n for n in names if n.endswith("/miniature.jpg")]) == 2
        bpath.unlink(missing_ok=True)
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)


def test_local_sync_drive_export():
    home_tmp = Path(tempfile.mkdtemp(prefix="cp_drive_sync_", dir=str(Path.home() / ".gemini/antigravity/scratch")))
    storage_tmp = home_tmp / "storage"
    drive_tmp = home_tmp / "MyDrive"
    storage_tmp.mkdir(parents=True)
    drive_tmp.mkdir(parents=True)
    try:
        clip = _sample_clip("rep-sync01")
        mp4 = home_tmp / "v.mp4"
        mp4.write_bytes(b"MP4BYTES" * 100)
        cov = home_tmp / "c.jpg"
        Image.new("RGB", (1080, 1920), (30, 40, 60)).save(cov, format="JPEG")

        cfg = save_drive_config(
            storage_tmp,
            folder_name="clip.rd54",
            local_sync_dir=str(drive_tmp),
        )
        assert cfg["ready"] is True
        assert cfg["active_mode"] == "local_sync"

        res = export_clips_to_drive(storage_tmp, [(clip, mp4, cov)])
        assert res["status"] == "ok"
        assert res["files_count"] == 3
        out_dir = Path(res["folder_path"])
        assert (out_dir / "video.mp4").exists()
        assert (out_dir / "miniature.jpg").exists()
        assert (out_dir / "description.txt").exists()
    finally:
        import shutil

        shutil.rmtree(home_tmp, ignore_errors=True)
