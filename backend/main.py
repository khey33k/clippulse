import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from models import (
    AutoQueueRequest,
    ClipModel,
    CreateJobRequest,
    CreateMoraleJobRequest,
    CreateMusicBreakdownRequest,
    CreateStoryJobRequest,
    EditClipRequest,
    JobResponse,
    ScheduleClipRequest,
    ScoreBreakdown,
    TranscriptSegment,
    UpdatePublishConfigRequest,
    UpdateScheduleRequest,
)
from services.analyzer import detect_viral_scenes, get_active_ai_provider
from services.editor import render_tiktok_clip
from services.motion_explainer import (
    generate_morale_ideas,
    generate_morale_script,
    render_motion_explainer_video,
)
from services.music_breakdown import (
    analyze_music_video_with_vision,
    extract_music_video_keyframes,
    render_music_breakdown_video,
)
from services.scheduler import AutoPublishScheduler
from services.story_engine import (
    generate_story_ideas,
    generate_story_script,
    render_animated_story_video,
)
from services.trends import discover_viral_videos
from services.youtube import (
    download_video,
    extract_video_id,
    fetch_transcript,
    fetch_video_metadata,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
CLIPS_DIR = STORAGE_DIR / "clips"
THUMBS_DIR = STORAGE_DIR / "thumbs"
WORK_DIR = STORAGE_DIR / "work"
CACHE_DIR = STORAGE_DIR / "cache"
CLIPS_INDEX = STORAGE_DIR / "clips_index.json"

for d in (STORAGE_DIR, CLIPS_DIR, THUMBS_DIR, WORK_DIR, CACHE_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="ClipPulse Video Engine API", version="1.3.0")

allowed_origins = os.getenv("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory=str(STORAGE_DIR)), name="media")

JOBS: Dict[str, JobResponse] = {}
INDEX_LOCK = threading.Lock()


def _load_saved_clips() -> List[ClipModel]:
    if not CLIPS_INDEX.exists():
        return []
    try:
        raw = json.loads(CLIPS_INDEX.read_text(encoding="utf-8"))
        return [ClipModel(**item) for item in raw]
    except Exception:
        return []


def _save_clips_index(clips: List[ClipModel]) -> None:
    with INDEX_LOCK:
        CLIPS_INDEX.write_text(
            json.dumps([c.model_dump() for c in clips], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def _append_clips(new_clips: List[ClipModel]) -> None:
    existing = _load_saved_clips()
    _save_clips_index(new_clips + existing)


def _update_job(job_id: str, **kwargs) -> None:
    current = JOBS[job_id]
    updated = current.model_copy(update=kwargs)
    JOBS[job_id] = updated


def _write_env_key(env_name: str, value: str) -> None:
    env_path = BASE_DIR / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    updated = False
    new_lines: List[str] = []
    for line in lines:
        if line.strip().startswith(f"{env_name}="):
            new_lines.append(f"{env_name}={value}")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"{env_name}={value}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


SCHEDULER = AutoPublishScheduler(
    storage_dir=STORAGE_DIR,
    clips_dir=CLIPS_DIR,
    get_clips_fn=_load_saved_clips,
    write_env_fn=_write_env_key,
)
SCHEDULER.start_background_loop()


def _is_complete_av_file(video_path: Path) -> bool:
    """Verifies a cached video file is not a partial DASH stream and has both video + audio."""
    if not video_path.exists() or video_path.stat().st_size < 50000:
        return False
    # Reject yt-dlp unmerged format fragments like videoId.f399.mp4 or .part
    if re.search(r"\.f\d+\.", video_path.name) or ".part" in video_path.name:
        return False
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return True
    res = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    types = {ln.strip() for ln in res.stdout.splitlines() if ln.strip()}
    return "video" in types and "audio" in types


def _ensure_cached_source(
    youtube_url: str, fallback_work_dir: Path
) -> Tuple[Path, List[TranscriptSegment], Dict]:
    vid = extract_video_id(youtube_url)
    vcache = CACHE_DIR / vid
    vcache.mkdir(parents=True, exist_ok=True)

    meta_file = vcache / "meta.json"
    transcript_file = vcache / "transcript.json"

    if meta_file.exists():
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    else:
        meta = fetch_video_metadata(youtube_url)
        meta_file.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    # Purge any broken/partial DASH fragments (.f399.mp4, .part, etc.) from interrupted runs
    for f in list(vcache.glob(f"{vid}.*")):
        if re.search(r"\.f\d+\.", f.name) or ".part" in f.name or ".ytdl" in f.name:
            f.unlink(missing_ok=True)

    cached_videos = sorted(
        vcache.glob(f"{vid}.*"), key=lambda p: p.stat().st_size, reverse=True
    )
    cached_videos = [
        p
        for p in cached_videos
        if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
        and _is_complete_av_file(p)
    ]
    if cached_videos:
        source_video = cached_videos[0]
    else:
        source_video = download_video(
            youtube_url, vcache, duration_hint=float(meta.get("duration") or 0)
        )

    if transcript_file.exists():
        raw_segs = json.loads(transcript_file.read_text(encoding="utf-8"))
        segments = [TranscriptSegment(**s) for s in raw_segs]
    else:
        segments, _ = fetch_transcript(
            youtube_url, fallback_work_dir, meta.get("duration", 0)
        )
        transcript_file.write_text(
            json.dumps([s.model_dump() for s in segments], ensure_ascii=False),
            encoding="utf-8",
        )

    all_caches = sorted(
        [p for p in CACHE_DIR.iterdir() if p.is_dir()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for stale in all_caches[2:]:
        if stale.name != vid:
            shutil.rmtree(stale, ignore_errors=True)

    return source_video, segments, meta


def _run_pipeline(job_id: str, req: CreateJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        _update_job(
            job_id,
            status="downloading",
            progress=12,
            step_label="Téléchargement & mise en cache YouTube HD...",
        )
        source_video, segments, meta = _ensure_cached_source(
            req.youtube_url, job_work_dir
        )
        _update_job(
            job_id,
            source_title=meta["title"],
            source_thumbnail=meta["thumbnail"],
            source_channel=meta["channel"],
            status="analyzing",
            progress=52,
            step_label=f"Détection IA des {req.clip_count} meilleures scènes virales...",
        )

        scenes = detect_viral_scenes(
            segments=segments,
            video_duration=meta["duration"],
            min_duration=req.min_duration,
            max_duration=req.max_duration,
            clip_count=req.clip_count,
            source_title=meta["title"],
            target_platform=req.target_platform,
        )

        rendered_clips: List[ClipModel] = []
        total_scenes = max(1, len(scenes))
        effective_title_mode = req.title_overlay_mode if req.add_hook_banner else "none"

        for idx, scene in enumerate(scenes):
            pct = 60 + ((idx) / total_scenes) * 36
            _update_job(
                job_id,
                status="rendering",
                progress=round(pct, 1),
                step_label=f"Montage 9:16 + {req.watermark_text} — Clip {idx + 1}/{total_scenes}...",
            )
            clip_id = f"clip-{uuid.uuid4().hex[:10]}"
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            sb = scene.get("score_breakdown") or {}

            _, _, final_dur = render_tiktok_clip(
                source_video=source_video,
                segments=segments,
                start_time=scene["start_time"],
                end_time=scene["end_time"],
                output_mp4=out_mp4,
                output_thumb=out_thumb,
                caption_style=req.caption_style,
                framing_mode=req.framing_mode,
                pacing_speed=req.pacing_speed,
                hook_text=scene["hook_text"],
                add_hook_banner=req.add_hook_banner,
                title_overlay_mode=effective_title_mode,
                watermark_text=req.watermark_text,
                auto_zoom=req.auto_zoom,
                enhance_audio=req.enhance_audio,
                work_dir=job_work_dir,
                music_preset=req.music_preset,
                music_volume=req.music_volume,
                music_auto_duck=req.music_auto_duck,
                add_sfx_hook=req.add_sfx_hook,
                clip_title=scene["title"],
                emotion_score=int(sb.get("emotion", 85)),
                pacing_score=int(sb.get("pacing", 85)),
                face_tracking=req.face_tracking,
                remove_silences=req.remove_silences,
                use_whisper=req.use_whisper,
            )

            thumb_url = (
                f"/media/thumbs/{clip_id}.jpg"
                if out_thumb.exists()
                else meta["thumbnail"]
            )

            rendered_clips.append(
                ClipModel(
                    id=clip_id,
                    title=scene["title"],
                    hook_text=scene["hook_text"],
                    viral_score=scene["viral_score"],
                    score_breakdown=ScoreBreakdown(**scene["score_breakdown"]),
                    start_time=scene["start_time"],
                    end_time=scene["end_time"],
                    duration=final_dur,
                    video_url=f"/media/clips/{clip_id}.mp4",
                    thumbnail_url=thumb_url,
                    source_title=meta["title"],
                    source_url=req.youtube_url,
                    caption_text=scene["caption_text"],
                    hashtags=scene["hashtags"],
                    reason=scene["reason"],
                    transcript_excerpt=scene["transcript_excerpt"],
                    caption_style=req.caption_style,
                    framing_mode=req.framing_mode,
                    music_preset=req.music_preset,
                    watermark_text=req.watermark_text,
                    title_overlay_mode=effective_title_mode,
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            )

        _append_clips(rendered_clips)
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Tous tes clips TikTok sont prêts !",
            clips=rendered_clips,
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du traitement",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def _run_story_pipeline(job_id: str, req: CreateStoryJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        source_video = None
        source_duration = 0.0
        source_context = ""
        source_title = req.topic.strip() or "Histoire Virale"
        source_url = req.youtube_url.strip()

        if source_url:
            _update_job(
                job_id,
                status="downloading",
                progress=14,
                step_label="Analyse de la vidéo source YouTube...",
            )
            source_video, segs, meta = _ensure_cached_source(source_url, job_work_dir)
            source_duration = float(meta.get("duration") or 0)
            source_title = req.topic.strip() or meta.get("title") or source_title
            source_context = " ".join(s.text for s in segs if s.text)[:6500]
            _update_job(
                job_id,
                source_title=source_title,
                source_thumbnail=meta.get("thumbnail"),
                source_channel=meta.get("channel"),
            )

        _update_job(
            job_id,
            status="analyzing",
            progress=34,
            step_label="Écriture IA du script viral scène par scène...",
        )
        script = generate_story_script(
            topic=source_title,
            target_duration=req.target_duration,
            source_context=source_context,
            animation_style=req.animation_style,
        )

        _update_job(
            job_id,
            status="rendering",
            progress=58,
            source_title=script.get("title") or source_title,
            step_label="Voix off neurale FR + animations cinéma 9:16 + mixage...",
        )

        clip_id = f"story-{uuid.uuid4().hex[:10]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_animated_story_video(
            script=script,
            voice_key=req.voice_key,
            animation_style=req.animation_style,
            caption_style=req.caption_style,
            music_preset=req.music_preset,
            music_volume=req.music_volume,
            music_auto_duck=req.music_auto_duck,
            add_sfx_hook=req.add_sfx_hook,
            pacing_speed=req.pacing_speed,
            title_overlay_mode=req.title_overlay_mode,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
            source_video=source_video,
            source_duration=source_duration,
        )

        sb = script.get("score_breakdown") or {}
        excerpt = " ".join(
            str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2]
        )[:160]

        clip_item = ClipModel(
            id=clip_id,
            title=str(script.get("title") or source_title),
            hook_text=str(script.get("hook_text") or source_title[:45]),
            viral_score=int(script.get("viral_score") or 94),
            score_breakdown=ScoreBreakdown(
                hook=int(sb.get("hook", 96)),
                retention=int(sb.get("retention", 94)),
                emotion=int(sb.get("emotion", 93)),
                pacing=int(sb.get("pacing", 95)),
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
            source_title=source_title,
            source_url=source_url,
            caption_text=str(script.get("caption_text") or ""),
            hashtags=list(script.get("hashtags") or ["#pourtoi", "#fyp", "#storytime"]),
            reason=str(script.get("reason") or "Histoire animée avec voix off neurale et sous-titres synchronisés."),
            transcript_excerpt=excerpt,
            caption_style=req.caption_style,
            framing_mode="auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode=req.title_overlay_mode,
            montage_mode="story_voiceover",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        _append_clips([clip_item])
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton histoire animée avec voix off est prête !",
            clips=[clip_item],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la création d'histoire",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def _run_music_breakdown_pipeline(
    job_id: str, req: CreateMusicBreakdownRequest
) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        _update_job(
            job_id,
            status="downloading",
            progress=14,
            step_label="Téléchargement du clip de musique HD...",
        )
        source_video, segs, meta = _ensure_cached_source(req.youtube_url, job_work_dir)
        video_dur = float(meta.get("duration") or 180.0)
        _update_job(
            job_id,
            source_title=meta.get("title"),
            source_thumbnail=meta.get("thumbnail"),
            source_channel=meta.get("channel"),
            status="transcribing",
            progress=32,
            step_label="Extraction des images clés du clip pour analyse visuelle...",
        )

        keyframes = extract_music_video_keyframes(
            source_video=source_video,
            video_duration=video_dur,
            work_dir=job_work_dir,
            count=8,
        )

        _update_job(
            job_id,
            status="analyzing",
            progress=52,
            step_label="Analyse visuelle IA (Gemini Vision) des symboles & détails cachés...",
        )
        lyrics_excerpt = " ".join(s.text for s in segs if s.text)[:2500]
        script = analyze_music_video_with_vision(
            source_title=str(meta.get("title") or "Clip Musical"),
            channel=str(meta.get("channel") or "Artiste"),
            video_duration=video_dur,
            keyframes=keyframes,
            lyrics_excerpt=lyrics_excerpt,
            angle=req.angle,
            target_duration=req.target_duration,
            custom_focus=req.custom_focus,
        )

        _update_job(
            job_id,
            status="rendering",
            progress=74,
            step_label="Voix off FR + zooms synchronisés sur les plans du clip + mixage...",
        )

        clip_id = f"clip-bd-{uuid.uuid4().hex[:8]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_music_breakdown_video(
            source_video=source_video,
            video_duration=video_dur,
            script=script,
            voice_key=req.voice_key,
            audio_mode=req.audio_mode,
            music_preset=req.music_preset,
            music_volume=req.music_volume,
            caption_style=req.caption_style,
            pacing_speed=req.pacing_speed,
            title_overlay_mode=req.title_overlay_mode,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
        )

        sb = script.get("score_breakdown") or {}
        excerpt = " ".join(
            str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2]
        )[:160]

        clip_item = ClipModel(
            id=clip_id,
            title=str(script.get("title") or f"Décryptage : {meta.get('title')}"),
            hook_text=str(script.get("hook_text") or "DÉTAILS CACHÉS DU CLIP"),
            viral_score=int(script.get("viral_score") or 95),
            score_breakdown=ScoreBreakdown(
                hook=int(sb.get("hook", 97)),
                retention=int(sb.get("retention", 95)),
                emotion=int(sb.get("emotion", 93)),
                pacing=int(sb.get("pacing", 95)),
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
            source_title=str(meta.get("title") or "Clip Musical"),
            source_url=req.youtube_url,
            caption_text=str(script.get("caption_text") or ""),
            hashtags=list(
                script.get("hashtags")
                or ["#pourtoi", "#fyp", "#decryptage", "#clip", "#rapfrancais"]
            ),
            reason=str(
                script.get("reason")
                or "Décryptage visuel plan par plan synchronisé sur les scènes clés du clip."
            ),
            transcript_excerpt=excerpt,
            caption_style=req.caption_style,
            framing_mode="auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode=req.title_overlay_mode,
            montage_mode="music_breakdown",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        _append_clips([clip_item])
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton décryptage de clip est prêt !",
            clips=[clip_item],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du décryptage de clip",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def _run_morale_pipeline(job_id: str, req: CreateMoraleJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        source_context = ""
        source_title = req.topic.strip() or "Parabole Morale Cachée"
        source_url = req.youtube_url.strip()

        if source_url:
            _update_job(
                job_id,
                status="downloading",
                progress=14,
                step_label="Lecture de la vidéo source pour extraire la morale...",
            )
            _, segs, meta = _ensure_cached_source(source_url, job_work_dir)
            source_title = req.topic.strip() or meta.get("title") or source_title
            source_context = " ".join(s.text for s in segs if s.text)[:4500]

        _update_job(
            job_id,
            status="analyzing",
            progress=34,
            source_title=source_title,
            step_label="Écriture IA de la parabole & choix des animations 2D...",
        )
        script = generate_morale_script(
            topic=source_title,
            target_duration=req.target_duration,
            source_context=source_context,
        )

        _update_job(
            job_id,
            status="rendering",
            progress=60,
            source_title=str(script.get("title") or source_title),
            step_label="Rendu Animation 2D 30fps (grille, jauges, personnage) + Voix FR...",
        )

        clip_id = f"morale-{uuid.uuid4().hex[:9]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_motion_explainer_video(
            script=script,
            voice_key=req.voice_key,
            music_preset=req.music_preset,
            music_volume=req.music_volume,
            music_auto_duck=req.music_auto_duck,
            pacing_speed=req.pacing_speed,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
        )

        sb = script.get("score_breakdown") or {}
        excerpt = " ".join(
            str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2]
        )[:160]

        clip_item = ClipModel(
            id=clip_id,
            title=str(script.get("title") or source_title),
            hook_text=str(script.get("hook_text") or source_title[:48]),
            viral_score=int(script.get("viral_score") or 96),
            score_breakdown=ScoreBreakdown(
                hook=int(sb.get("hook", 97)),
                retention=int(sb.get("retention", 96)),
                emotion=int(sb.get("emotion", 96)),
                pacing=int(sb.get("pacing", 94)),
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
            source_title=source_title,
            source_url=source_url,
            caption_text=str(script.get("caption_text") or ""),
            hashtags=list(
                script.get("hashtags")
                or ["#pourtoi", "#fyp", "#psychologie", "#morale", "#cliprd"]
            ),
            reason=str(
                script.get("reason")
                or "Animation 2D minimaliste style MoraleCachée à très fort taux d'enregistrement."
            ),
            transcript_excerpt=excerpt,
            caption_style="hormozi",
            framing_mode="auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode="none",
            montage_mode="motion_2d",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        _append_clips([clip_item])
        _update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton animation 2D Morale Cachée est prête !",
            clips=[clip_item],
        )
    except Exception as exc:
        _update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de l'animation 2D",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


class AiKeyRequest(BaseModel):
    provider: str = "gemini"
    api_key: str = ""


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


class StorageCleanupRequest(BaseModel):
    target: str = "cache"  # "cache" | "old_clips"


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "yt_dlp": shutil.which("yt-dlp") is not None,
        "ai_provider": get_active_ai_provider(),
        "has_gemini_key": bool(os.getenv("GEMINI_API_KEY")),
        "has_openai_key": bool(os.getenv("OPENAI_API_KEY")),
        "has_hf_token": bool(os.getenv("HF_TOKEN")),
        "music_engine": True,
        "sfx_engine": True,
        "face_tracking": True,
        "whisper_ready": True,
        "scheduler_active": True,
        "version": "2.0.0",
    }


@app.get("/api/storage/stats")
def get_storage_stats():
    usage = shutil.disk_usage(STORAGE_DIR)
    cache_bytes = _dir_size_bytes(CACHE_DIR)
    work_bytes = _dir_size_bytes(WORK_DIR)
    clips_bytes = _dir_size_bytes(CLIPS_DIR) + _dir_size_bytes(THUMBS_DIR)
    clip_count = len([p for p in CLIPS_DIR.glob("*.mp4") if p.is_file()]) if CLIPS_DIR.exists() else 0
    return {
        "disk_free_gb": round(usage.free / (1024 ** 3), 2),
        "disk_total_gb": round(usage.total / (1024 ** 3), 1),
        "cache_mb": round(cache_bytes / (1024 ** 2), 1),
        "work_mb": round(work_bytes / (1024 ** 2), 1),
        "clips_mb": round(clips_bytes / (1024 ** 2), 1),
        "clip_files_count": clip_count,
        "total_app_mb": round((cache_bytes + work_bytes + clips_bytes) / (1024 ** 2), 1),
    }


@app.post("/api/storage/cleanup")
def cleanup_storage(payload: StorageCleanupRequest):
    before_bytes = _dir_size_bytes(CACHE_DIR) + _dir_size_bytes(WORK_DIR) + _dir_size_bytes(CLIPS_DIR)

    # Always clean temp work + YouTube source cache
    if CACHE_DIR.exists():
        for child in CACHE_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
    if WORK_DIR.exists():
        for child in WORK_DIR.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)

    removed_clips = 0
    if payload.target == "old_clips":
        # Keep the 5 most recent clips, delete older MP4s & thumbs + update index
        existing = _load_clips()
        keep_ids = {c.id for c in existing[:5]}
        if CLIPS_DIR.exists():
            for mp4 in CLIPS_DIR.glob("*.mp4"):
                if mp4.stem not in keep_ids:
                    mp4.unlink(missing_ok=True)
                    removed_clips += 1
        if THUMBS_DIR.exists():
            for jpg in THUMBS_DIR.glob("*.jpg"):
                if jpg.stem not in keep_ids:
                    jpg.unlink(missing_ok=True)
        _save_clips(existing[:5])

    after_bytes = _dir_size_bytes(CACHE_DIR) + _dir_size_bytes(WORK_DIR) + _dir_size_bytes(CLIPS_DIR)
    freed_mb = max(0.0, round((before_bytes - after_bytes) / (1024 ** 2), 1))
    stats = get_storage_stats()
    return {
        "freed_mb": freed_mb,
        "removed_clips": removed_clips,
        **stats,
    }


@app.post("/api/config/ai-key")
def save_ai_key(payload: AiKeyRequest):
    provider = payload.provider.strip().lower()
    key = payload.api_key.strip()
    if provider not in ("gemini", "openai", "huggingface"):
        raise HTTPException(
            status_code=400,
            detail="Provider invalide (gemini, openai ou huggingface).",
        )

    env_map = {
        "gemini": "GEMINI_API_KEY",
        "openai": "OPENAI_API_KEY",
        "huggingface": "HF_TOKEN",
    }
    env_name = env_map[provider]
    if key:
        os.environ[env_name] = key
    else:
        os.environ.pop(env_name, None)

    _write_env_key(env_name, key)
    return health()


@app.get("/api/morale/ideas")
def get_morale_ideas(category: str = Query(default="all")):
    return {"ideas": generate_morale_ideas(category=category)}


@app.post("/api/jobs/morale")
def create_morale_job(req: CreateMoraleJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.topic.strip() and not req.youtube_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Choisis une parabole suggérée, écris ton idée ou colle un lien YouTube.",
        )

    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = JobResponse(
        job_id=job_id,
        status="queued",
        progress=5,
        step_label="Initialisation du moteur Animation 2D Morale Cachée...",
        clips=[],
    )
    threading.Thread(
        target=_run_morale_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@app.get("/api/story/ideas")
def get_story_ideas(category: str = Query(default="all")):
    return {"ideas": generate_story_ideas(category=category)}


@app.post("/api/jobs/story")
def create_story_job(req: CreateStoryJobRequest):
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=503, detail="ffmpeg non installé.")
    if not req.topic.strip() and not req.youtube_url.strip():
        raise HTTPException(
            status_code=400,
            detail="Indique une idée d'histoire, choisis une suggestion ou colle un lien YouTube.",
        )

    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = JobResponse(
        job_id=job_id,
        status="queued",
        progress=5,
        step_label="Préparation du studio Histoire Animée + Voix Off...",
        clips=[],
    )
    threading.Thread(
        target=_run_story_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@app.post("/api/jobs/music-breakdown")
def create_music_breakdown_job(req: CreateMusicBreakdownRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503, detail="ffmpeg ou yt-dlp non installé."
        )

    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = JobResponse(
        job_id=job_id,
        status="queued",
        progress=5,
        step_label="Initialisation du décryptage visuel de clip...",
        clips=[],
    )
    threading.Thread(
        target=_run_music_breakdown_pipeline, args=(job_id, req), daemon=True
    ).start()
    return {"job_id": job_id}


@app.post("/api/jobs")
def create_job(req: CreateJobRequest):
    if shutil.which("ffmpeg") is None or shutil.which("yt-dlp") is None:
        raise HTTPException(
            status_code=503,
            detail="ffmpeg ou yt-dlp n'est pas installé sur le serveur backend.",
        )

    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = JobResponse(
        job_id=job_id,
        status="queued",
        progress=5,
        step_label="Initialisation du pipeline...",
        clips=[],
    )

    worker = threading.Thread(target=_run_pipeline, args=(job_id, req), daemon=True)
    worker.start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job introuvable")
    return JOBS[job_id]


@app.get("/api/clips")
def list_clips():
    return {"clips": [c.model_dump() for c in _load_saved_clips()]}


@app.post("/api/clips/{clip_id}/edit")
def edit_clip(clip_id: str, req: EditClipRequest):
    clips = _load_saved_clips()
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

    new_duration = clip.duration
    video_url = clip.video_url
    thumb_url = clip.thumbnail_url

    if req.rerender_video:
        edit_work_dir = WORK_DIR / f"edit-{uuid.uuid4().hex[:8]}"
        edit_work_dir.mkdir(parents=True, exist_ok=True)
        try:
            source_video, segments, _meta = _ensure_cached_source(
                clip.source_url, edit_work_dir
            )
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            _, _, new_duration = render_tiktok_clip(
                source_video=source_video,
                segments=segments,
                start_time=new_start,
                end_time=new_end,
                output_mp4=out_mp4,
                output_thumb=out_thumb,
                caption_style=req.caption_style,
                framing_mode=req.framing_mode,
                pacing_speed=req.pacing_speed,
                hook_text=req.hook_text,
                add_hook_banner=req.title_overlay_mode != "none",
                title_overlay_mode=req.title_overlay_mode,
                watermark_text=req.watermark_text,
                auto_zoom=True,
                enhance_audio=True,
                work_dir=edit_work_dir,
                music_preset=req.music_preset,
                music_volume=req.music_volume,
                music_auto_duck=req.music_auto_duck,
                add_sfx_hook=True,
                clip_title=req.title,
                emotion_score=clip.score_breakdown.emotion,
                pacing_score=clip.score_breakdown.pacing,
            )
            bust = int(time.time())
            video_url = f"/media/clips/{clip_id}.mp4?v={bust}"
            if out_thumb.exists():
                thumb_url = f"/media/thumbs/{clip_id}.jpg?v={bust}"
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Erreur lors du re-montage : {exc}"
            )
        finally:
            shutil.rmtree(edit_work_dir, ignore_errors=True)

    updated = clip.model_copy(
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
    clips[idx] = updated
    _save_clips_index(clips)
    return {"clip": updated.model_dump()}


@app.delete("/api/clips/{clip_id}")
def delete_clip(clip_id: str):
    clips = _load_saved_clips()
    remaining = [c for c in clips if c.id != clip_id]
    _save_clips_index(remaining)
    for p in (CLIPS_DIR / f"{clip_id}.mp4", THUMBS_DIR / f"{clip_id}.jpg"):
        if p.exists():
            p.unlink(missing_ok=True)
    return {"deleted": clip_id}


# --- Auto-Publish Scheduler Endpoints (1 clip/day at TikTok FR Peak Times) ---


@app.get("/api/schedule")
def get_schedule():
    return {
        "items": [i.model_dump() for i in SCHEDULER.load_schedule()],
        "upcoming_peaks": SCHEDULER.get_upcoming_peak_slots(7),
        "config": SCHEDULER.load_config().model_dump(),
    }


@app.post("/api/schedule")
def schedule_clip(req: ScheduleClipRequest):
    clips = _load_saved_clips()
    clip = next((c for c in clips if c.id == req.clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Clip introuvable")
    post = SCHEDULER.schedule_clip(clip, scheduled_at=req.scheduled_at)
    return {"item": post.model_dump()}


@app.post("/api/schedule/auto-queue")
def auto_queue_schedule(req: AutoQueueRequest):
    created = SCHEDULER.auto_queue_clips(req.clip_ids)
    return {
        "created": [c.model_dump() for c in created],
        "items": [i.model_dump() for i in SCHEDULER.load_schedule()],
    }


@app.patch("/api/schedule/{item_id}")
def update_scheduled_post(item_id: str, req: UpdateScheduleRequest):
    items = SCHEDULER.load_schedule()
    idx = next((i for i, p in enumerate(items) if p.id == item_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Créneau introuvable")
    cur = items[idx]
    patch: Dict = {}
    if req.scheduled_at:
        patch["scheduled_at"] = req.scheduled_at
        patch["status"] = "scheduled"
        patch["last_error"] = None
    if req.caption_text is not None:
        patch["caption_text"] = req.caption_text
    if req.hashtags is not None:
        patch["hashtags"] = req.hashtags
    updated = cur.model_copy(update=patch)
    items[idx] = updated
    SCHEDULER.save_schedule(items)
    return {"item": updated.model_dump()}


@app.post("/api/schedule/{item_id}/publish-now")
def publish_scheduled_now(item_id: str):
    try:
        updated = SCHEDULER.publish_post_now(item_id)
        return {"item": updated.model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.delete("/api/schedule/{item_id}")
def delete_scheduled_post(item_id: str):
    items = SCHEDULER.load_schedule()
    remaining = [i for i in items if i.id != item_id]
    SCHEDULER.save_schedule(remaining)
    return {"deleted": item_id}


@app.get("/api/publish/config")
def get_publish_config():
    return SCHEDULER.load_config().model_dump()


@app.post("/api/publish/config")
def update_publish_config(req: UpdatePublishConfigRequest):
    return SCHEDULER.update_config(req).model_dump()


@app.post("/api/publish/test")
def test_publish_channels():
    return SCHEDULER.send_test_ping()


@app.get("/api/trends")
def get_trends(
    niche: str = Query(default="all"),
    query: str = Query(default=""),
):
    if shutil.which("yt-dlp") is None:
        return {"suggestions": []}
    try:
        items = discover_viral_videos(niche=niche, query=query, limit=8)
        return {"suggestions": [i.model_dump() for i in items]}
    except Exception:
        return {"suggestions": []}
