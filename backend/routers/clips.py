"""Clip library endpoints: listing, editing/re-rendering, subtitles, A/B hooks, cover, QR, download, delete."""

import json
import os
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from core.state import (
    CACHE_DIR,
    CLIPS_DIR,
    CLIP_SOURCES_DIR,
    COVERS_DIR,
    INDEX_LOCK,
    STORAGE_DIR,
    THUMBS_DIR,
    WORK_DIR,
    ensure_cached_source,
    ensure_clip_cover,
    is_complete_av_file,
    load_saved_clips,
    resolve_clean_cover_source,
    save_clips_index,
    validate_clip_id,
)
from models import EditClipRequest, TranscriptSegment
from services.core_editor import recomposite_special_clip
from services.drive_export import build_clip_pack_zip_file
from services.editor import render_tiktok_clip
from services.retention_bg import resolve_retention_bg_video
from services.viral_pack import (
    detect_lan_ip,
    extract_cover_candidate_frames,
    generate_ab_hooks,
    generate_qr_png_bytes,
)
from services.youtube import extract_video_id

router = APIRouter(tags=["clips"])


class RegenerateCoverRequest(BaseModel):
    headline: str = ""
    style: Literal[
        "cinema",
        "impact",
        "clean",
        "reportage",
        "mindset",
        "foot_neon",
        "balle_neon",
    ] = "cinema"
    frame_pct: Optional[float] = None


def _unlink_silent(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


@router.get("/api/clips")
def list_clips():
    return {"clips": [c.model_dump() for c in load_saved_clips()]}


@router.get("/api/clips/{clip_id}/subtitles")
def get_clip_subtitles(clip_id: str):
    """Returns clip-local 0-based subtitle lines for instant inline editing."""
    validate_clip_id(clip_id)
    sub_file = CLIP_SOURCES_DIR / f"{clip_id}.json"
    if sub_file.exists():
        try:
            return {"subtitles": json.loads(sub_file.read_text(encoding="utf-8"))}
        except Exception:
            pass
    clips = load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip and clip.source_url:
        try:
            vid = extract_video_id(clip.source_url)
            tf = CACHE_DIR / vid / "transcript.json"
            if tf.exists():
                raw = json.loads(tf.read_text(encoding="utf-8"))
                sliced = [
                    {
                        "start": round(max(0.0, float(s["start"]) - clip.start_time), 3),
                        "end": round(max(0.1, float(s["end"]) - clip.start_time), 3),
                        "text": s["text"],
                    }
                    for s in raw
                    if float(s["end"]) > clip.start_time - 0.3
                    and float(s["start"]) < clip.end_time + 0.3
                ]
                return {"subtitles": sliced}
        except Exception:
            pass
    return {"subtitles": []}


@router.post("/api/clips/{clip_id}/hooks")
def create_clip_ab_hooks(clip_id: str):
    validate_clip_id(clip_id)
    clips = load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    return generate_ab_hooks(
        title=clip.title,
        transcript_excerpt=clip.transcript_excerpt,
        current_hook=clip.hook_text,
    )


@router.get("/api/clips/{clip_id}/cover")
def get_clip_cover(
    clip_id: str,
    style: str = Query(default="cinema"),
    refresh: bool = Query(default=False),
):
    validate_clip_id(clip_id)
    clips = load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    cover_path = ensure_clip_cover(
        clip,
        force=refresh or style != "cinema",
        style=style,
    )
    return FileResponse(
        path=str(cover_path),
        media_type="image/jpeg",
        filename=f"miniature-{clip_id}.jpg",
    )


@router.get("/api/clips/{clip_id}/cover/frames")
def get_clip_cover_frames(clip_id: str):
    """Returns 6 evenly-spaced candidate hero frames for the miniature frame picker."""
    validate_clip_id(clip_id)
    clips = load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    frames_dir = COVERS_DIR / "frames" / clip_id
    video_path = resolve_clean_cover_source(clip_id)
    thumb_path = THUMBS_DIR / f"{clip_id}.jpg"
    raw_frames = extract_cover_candidate_frames(
        video_path=video_path,
        fallback_thumb=thumb_path if thumb_path.exists() else None,
        out_dir=frames_dir,
        count=6,
    )
    bust = int(time.time())
    frames = [
        {
            "index": f["index"],
            "pct": f["pct"],
            "time_sec": f["time_sec"],
            "score": f["score"],
            "is_best": f["is_best"],
            "url": f"/media/covers/frames/{clip_id}/{f['filename']}?v={bust}",
        }
        for f in raw_frames
    ]
    return {"clip_id": clip_id, "frames": frames}


@router.post("/api/clips/{clip_id}/cover/regenerate")
def regenerate_clip_cover(clip_id: str, req: RegenerateCoverRequest):
    validate_clip_id(clip_id)
    with INDEX_LOCK:
        clips = load_saved_clips()
        idx = next((i for i, c in enumerate(clips) if c.id == clip_id), None)
        if idx is None:
            raise HTTPException(status_code=404, detail="Clip introuvable")
        clip = clips[idx]
        ensure_clip_cover(
            clip,
            force=True,
            style=req.style,
            custom_text=req.headline.strip() or None,
            frame_pct=req.frame_pct,
        )
        bust = int(time.time())
        cov_url = f"/media/covers/{clip_id}_cover.jpg?v={bust}"
        updated = clip.model_copy(update={"cover_url": cov_url})
        clips[idx] = updated
        save_clips_index(clips)
    return {"clip": updated.model_dump(), "cover_url": cov_url}


@router.get("/api/clips/{clip_id}/pack")
def download_clip_pack(clip_id: str):
    """Downloads a ready-for-Drive folder (.zip) containing video.mp4 + miniature.jpg + description.txt."""
    validate_clip_id(clip_id)
    clips = load_saved_clips()
    clip = next((c for c in clips if c.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    mp4_path = CLIPS_DIR / f"{clip_id}.mp4"
    if not mp4_path.exists():
        raise HTTPException(status_code=404, detail="Fichier MP4 introuvable")
    cover_path = ensure_clip_cover(clip, force=False)
    zip_name, tmp_zip = build_clip_pack_zip_file(clip, mp4_path, cover_path, storage_dir=STORAGE_DIR)
    return FileResponse(
        path=str(tmp_zip),
        media_type="application/zip",
        filename=zip_name,
        background=BackgroundTask(_unlink_silent, tmp_zip),
    )


@router.get("/api/clips/{clip_id}/download")
def download_clip_file(clip_id: str):
    validate_clip_id(clip_id)
    mp4_path = CLIPS_DIR / f"{clip_id}.mp4"
    if not mp4_path.exists():
        raise HTTPException(status_code=404, detail="Fichier MP4 introuvable")
    return FileResponse(
        path=str(mp4_path),
        media_type="video/mp4",
        filename=f"clippulse-{clip_id}.mp4",
    )


@router.get("/api/clips/{clip_id}/qr")
def get_clip_qr(clip_id: str):
    validate_clip_id(clip_id)
    mp4_path = CLIPS_DIR / f"{clip_id}.mp4"
    if not mp4_path.exists():
        raise HTTPException(status_code=404, detail="Clip introuvable")
    lan_ip = detect_lan_ip()
    public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    api_port = os.getenv("PORT", "8000")
    base = public_base or f"http://{lan_ip}:{api_port}"
    dl_url = f"{base}/api/clips/{clip_id}/download"
    png_bytes = generate_qr_png_bytes(dl_url)
    return Response(content=png_bytes, media_type="image/png")


@router.post("/api/clips/{clip_id}/edit")
def edit_clip(clip_id: str, req: EditClipRequest):
    validate_clip_id(clip_id)
    clips = load_saved_clips()
    idx = next((i for i, c in enumerate(clips) if c.id == clip_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")

    clip = clips[idx]
    new_start = req.start_time if req.start_time is not None else clip.start_time
    new_end = req.end_time if req.end_time is not None else clip.end_time
    if new_end <= new_start + 3:
        raise HTTPException(
            status_code=400,
            detail="La fin du clip doit être au moins 3s après le début.",
        )

    saved_subs = CLIP_SOURCES_DIR / f"{clip_id}.json"
    if req.custom_subtitles is not None:
        CLIP_SOURCES_DIR.mkdir(parents=True, exist_ok=True)
        saved_subs.write_text(
            json.dumps(
                [s.model_dump() for s in req.custom_subtitles], ensure_ascii=False
            ),
            encoding="utf-8",
        )

    new_duration = clip.duration
    video_url = clip.video_url
    thumb_url = clip.thumbnail_url

    if req.rerender_video:
        edit_work_dir = WORK_DIR / f"edit-{uuid.uuid4().hex[:8]}"
        edit_work_dir.mkdir(parents=True, exist_ok=True)
        try:
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            tmp_mp4 = edit_work_dir / f"{clip_id}.mp4"
            tmp_thumb = edit_work_dir / f"{clip_id}.jpg"

            if clip.montage_mode not in ("best_moments", "reportage_series", "sport_highlights"):
                clean_master = CLIP_SOURCES_DIR / f"{clip_id}_clean.mp4"
                has_clean = clean_master.exists() and is_complete_av_file(clean_master)
                if has_clean:
                    src_for_edit = clean_master
                elif out_mp4.exists() and is_complete_av_file(out_mp4):
                    src_for_edit = edit_work_dir / "existing_special.mp4"
                    shutil.copy2(out_mp4, src_for_edit)
                else:
                    raise HTTPException(
                        status_code=404,
                        detail="Fichier MP4 introuvable pour ce montage.",
                    )

                edit_segs: List[TranscriptSegment] = []
                if req.custom_subtitles is not None:
                    edit_segs = req.custom_subtitles
                elif saved_subs.exists():
                    try:
                        edit_segs = [
                            TranscriptSegment(**s)
                            for s in json.loads(saved_subs.read_text(encoding="utf-8"))
                        ]
                    except Exception:
                        edit_segs = []

                _, _, new_duration = recomposite_special_clip(
                    source_mp4=src_for_edit,
                    has_clean_master=has_clean,
                    output_mp4=tmp_mp4,
                    output_thumb=tmp_thumb,
                    work_dir=edit_work_dir,
                    trim_start=new_start,
                    trim_end=new_end,
                    hook_text=req.hook_text,
                    title_overlay_mode=req.title_overlay_mode,
                    watermark_text=req.watermark_text,
                    prev_watermark_text=clip.watermark_text,
                    caption_style=req.caption_style,
                    segments=edit_segs,
                    music_preset=req.music_preset,
                    prev_music_preset=clip.music_preset,
                    music_volume=req.music_volume,
                    montage_mode=clip.montage_mode,
                )
                if not tmp_mp4.exists() or tmp_mp4.stat().st_size < 10000:
                    raise RuntimeError("Le fichier MP4 re-rendu est vide ou incomplet.")
                shutil.move(str(tmp_mp4), str(out_mp4))
                if tmp_thumb.exists() and tmp_thumb.stat().st_size > 500:
                    shutil.move(str(tmp_thumb), str(out_thumb))
                if not has_clean:
                    new_start = 0.0
                    new_end = new_duration

                bust = int(time.time())
                video_url = f"/media/clips/{clip_id}.mp4?v={bust}"
                if out_thumb.exists():
                    thumb_url = f"/media/thumbs/{clip_id}.jpg?v={bust}"
            else:
                saved_slice = CLIP_SOURCES_DIR / f"{clip_id}.mp4"

                retention_bg_path = (
                    resolve_retention_bg_video(
                        req.retention_bg, req.retention_bg_url, edit_work_dir
                    )
                    if req.retention_bg != "none"
                    else None
                )

                trim_unchanged = (
                    abs(new_start - clip.start_time) < 0.25
                    and abs(new_end - clip.end_time) < 0.25
                )

                source_video: Path
                segments: List[TranscriptSegment]
                render_start: float
                render_end: float

                if saved_slice.exists() and is_complete_av_file(saved_slice) and trim_unchanged:
                    source_video = saved_slice
                    render_start = 0.0
                    render_end = max(4.0, clip.end_time - clip.start_time)
                    if req.custom_subtitles is not None:
                        segments = req.custom_subtitles
                    elif saved_subs.exists():
                        try:
                            segments = [
                                TranscriptSegment(**s)
                                for s in json.loads(saved_subs.read_text(encoding="utf-8"))
                            ]
                        except Exception:
                            segments = []
                    else:
                        segments = []
                else:
                    try:
                        if not clip.source_url:
                            raise RuntimeError("NO_SOURCE_URL")
                        source_video, segments, _meta = ensure_cached_source(
                            clip.source_url, edit_work_dir
                        )
                        render_start = new_start
                        render_end = new_end
                        if req.custom_subtitles is not None:
                            segments = [
                                TranscriptSegment(
                                    start=round(new_start + s.start, 3),
                                    end=round(new_start + s.end, 3),
                                    text=s.text,
                                )
                                for s in req.custom_subtitles
                            ]
                    except Exception:
                        if not out_mp4.exists():
                            raise
                        local_copy = edit_work_dir / "existing_clip.mp4"
                        shutil.copy2(out_mp4, local_copy)
                        source_video = local_copy
                        render_start = 0.0
                        render_end = max(4.0, clip.duration)
                        segments = (
                            req.custom_subtitles if req.custom_subtitles is not None else []
                        )

                series_badge = ""
                series_outro = ""
                if clip.montage_mode == "reportage_series":
                    pm = re.search(r"partie\s+(\d+)\s*/\s*(\d+)", req.title or clip.title, re.I)
                    if pm:
                        p_i, p_n = int(pm.group(1)), int(pm.group(2))
                        series_badge = f"PARTIE {p_i} / {p_n}"
                        series_outro = (
                            f"SUITE EN PARTIE {p_i + 1}  ›"
                            if p_i < p_n
                            else "FIN DE LA SÉRIE • ABONNE-TOI"
                        )
                elif clip.montage_mode == "sport_highlights":
                    sm = re.search(
                        r"(boxe|foot|mma|nba|sport)\s+(\d+)\s*/\s*(\d+)",
                        req.title or clip.title,
                        re.I,
                    )
                    if sm:
                        sp_tag = sm.group(1).upper()
                        p_i, p_n = int(sm.group(2)), int(sm.group(3))
                        series_badge = f"{sp_tag} • {p_i} / {p_n}"
                        series_outro = (
                            f"ACTION {p_i + 1} / {p_n} SUR LE PROFIL  ›"
                            if p_i < p_n
                            else "ABONNE-TOI • HIGHLIGHTS CHAQUE JOUR"
                        )

                _, _, new_duration = render_tiktok_clip(
                    source_video=source_video,
                    segments=segments,
                    start_time=render_start,
                    end_time=render_end,
                    output_mp4=tmp_mp4,
                    output_thumb=tmp_thumb,
                    caption_style=req.caption_style,
                    framing_mode=req.framing_mode,
                    pacing_speed=req.pacing_speed,
                    hook_text=req.hook_text,
                    add_hook_banner=req.title_overlay_mode != "none",
                    title_overlay_mode=req.title_overlay_mode,
                    watermark_text=req.watermark_text,
                    auto_zoom=req.framing_mode == "auto_9_16",
                    enhance_audio=True,
                    work_dir=edit_work_dir,
                    music_preset=req.music_preset,
                    music_volume=req.music_volume,
                    music_auto_duck=req.music_auto_duck,
                    add_sfx_hook=clip.montage_mode not in ("reportage_series", "sport_highlights"),
                    clip_title=req.title,
                    emotion_score=clip.score_breakdown.emotion,
                    pacing_score=clip.score_breakdown.pacing,
                    retention_bg_video=retention_bg_path,
                    series_badge_text=series_badge,
                    outro_cta_text=series_outro,
                )
                if not tmp_mp4.exists() or tmp_mp4.stat().st_size < 10000:
                    raise RuntimeError("Le fichier MP4 re-rendu est vide ou incomplet.")
                shutil.move(str(tmp_mp4), str(out_mp4))
                if tmp_thumb.exists() and tmp_thumb.stat().st_size > 500:
                    shutil.move(str(tmp_thumb), str(out_thumb))

                bust = int(time.time())
                video_url = f"/media/clips/{clip_id}.mp4?v={bust}"
                if out_thumb.exists():
                    thumb_url = f"/media/thumbs/{clip_id}.jpg?v={bust}"
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Erreur lors du re-montage : {exc}"
            )
        finally:
            shutil.rmtree(edit_work_dir, ignore_errors=True)

    with INDEX_LOCK:
        latest_clips = load_saved_clips()
        latest_idx = next((i for i, c in enumerate(latest_clips) if c.id == clip_id), None)
        if latest_idx is None:
            raise HTTPException(status_code=404, detail="Clip introuvable")
        updated = latest_clips[latest_idx].model_copy(
            update={
                "title": req.title.strip() or clip.title,
                "hook_text": req.hook_text.strip(),
                "title_overlay_mode": req.title_overlay_mode,
                "watermark_text": req.watermark_text.strip(),
                "caption_text": req.caption_text,
                "hashtags": req.hashtags,
                "caption_style": req.caption_style,
                "framing_mode": req.framing_mode,
                "music_preset": req.music_preset,
                "start_time": round(new_start, 2),
                "end_time": round(new_end, 2),
                "duration": new_duration,
                "video_url": video_url,
                "thumbnail_url": thumb_url,
            }
        )
        try:
            cov_path = ensure_clip_cover(updated, force=True)
            if cov_path.exists():
                updated = updated.model_copy(
                    update={"cover_url": f"/media/covers/{clip_id}_cover.jpg?v={int(time.time())}"}
                )
        except Exception:
            pass
        latest_clips[latest_idx] = updated
        save_clips_index(latest_clips)
    return {"clip": updated.model_dump()}


@router.delete("/api/clips/{clip_id}")
def delete_clip(clip_id: str):
    validate_clip_id(clip_id)
    with INDEX_LOCK:
        clips = load_saved_clips()
        remaining = [c for c in clips if c.id != clip_id]
        save_clips_index(remaining)
    for p in (
        CLIPS_DIR / f"{clip_id}.mp4",
        THUMBS_DIR / f"{clip_id}.jpg",
        CLIP_SOURCES_DIR / f"{clip_id}.mp4",
        CLIP_SOURCES_DIR / f"{clip_id}_clean.mp4",
        CLIP_SOURCES_DIR / f"{clip_id}.json",
        COVERS_DIR / f"{clip_id}_cover.jpg",
    ):
        if p.exists():
            p.unlink(missing_ok=True)
    frames_dir = COVERS_DIR / "frames" / clip_id
    if frames_dir.exists():
        shutil.rmtree(frames_dir, ignore_errors=True)
    return {"deleted": clip_id}
