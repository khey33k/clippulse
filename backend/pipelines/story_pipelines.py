"""Background execution pipelines for AI-narrated Story, Morale 2D, and Batch Series modes."""

import shutil
import uuid
from datetime import datetime, timezone
from typing import List

from core.state import (
    CLIPS_DIR,
    SCHEDULER,
    THUMBS_DIR,
    WORK_DIR,
    append_clips,
    ensure_cached_source,
    update_job,
)
from models import (
    ClipModel,
    CreateMemeJobRequest,
    CreateMoraleJobRequest,
    CreateSatisfyingJobRequest,
    CreateSeriesJobRequest,
    CreateStoryJobRequest,
    ScoreBreakdown,
)
from services.motion_explainer import (
    generate_morale_script,
    render_motion_explainer_video,
)
from services.satisfying_engine import render_satisfying_ring_video
from services.story_engine import generate_story_script, render_animated_story_video
from services.viral_pack import generate_series_episodes


def run_story_pipeline(job_id: str, req: CreateStoryJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        source_video = None
        source_duration = 0.0
        source_context = ""
        source_title = req.topic.strip() or "Histoire Virale"
        source_url = req.youtube_url.strip()

        if source_url:
            update_job(
                job_id,
                status="downloading",
                progress=14,
                step_label="Analyse de la vidéo source YouTube...",
            )
            source_video, segs, meta = ensure_cached_source(source_url, job_work_dir)
            source_duration = float(meta.get("duration") or 0)
            source_title = req.topic.strip() or meta.get("title") or source_title
            source_context = " ".join(s.text for s in segs if s.text)[:6500]
            update_job(
                job_id,
                source_title=source_title,
                source_thumbnail=meta.get("thumbnail"),
                source_channel=meta.get("channel"),
            )

        update_job(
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

        update_job(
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
            hashtags=list(
                script.get("hashtags") or ["#pourtoi", "#fyp", "#storytime"]
            ),
            reason=str(
                script.get("reason")
                or "Histoire animée avec voix off neurale et sous-titres synchronisés."
            ),
            transcript_excerpt=excerpt,
            caption_style=req.caption_style,
            framing_mode="auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode=req.title_overlay_mode,
            montage_mode="story_voiceover",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        append_clips([clip_item])
        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton histoire animée avec voix off est prête !",
            clips=[clip_item],
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la création d'histoire",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_morale_pipeline(job_id: str, req: CreateMoraleJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        source_context = ""
        source_title = req.topic.strip() or "Parabole Morale Cachée"
        source_url = req.youtube_url.strip()

        if source_url:
            update_job(
                job_id,
                status="downloading",
                progress=14,
                step_label="Lecture de la vidéo source pour extraire la morale...",
            )
            _, segs, meta = ensure_cached_source(source_url, job_work_dir)
            source_title = req.topic.strip() or meta.get("title") or source_title
            source_context = " ".join(s.text for s in segs if s.text)[:4500]

        update_job(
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
            visual_style=req.visual_style,
        )

        update_job(
            job_id,
            status="rendering",
            progress=60,
            source_title=str(script.get("title") or source_title),
            step_label=f"Rendu Animation 2D 30fps ({req.visual_style}) + Voix FR...",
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
            visual_style=req.visual_style,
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

        append_clips([clip_item])
        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton animation 2D Morale Cachée est prête !",
            clips=[clip_item],
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de l'animation 2D",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_series_pipeline(job_id: str, req: CreateSeriesJobRequest) -> None:
    """Batch-generates N cohesive TikTok episodes (Story or Morale 2D) & optionally auto-schedules 1/day."""
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        update_job(
            job_id,
            status="analyzing",
            progress=10,
            step_label=f"Planification IA de la série ({req.episode_count} épisodes)...",
            source_title=f"Série : {req.theme[:55]}",
        )
        episodes = generate_series_episodes(
            theme=req.theme,
            mode=req.mode,
            episode_count=req.episode_count,
        )
        created_clips: List[ClipModel] = []
        total_ep = max(1, len(episodes))

        for i, ep in enumerate(episodes):
            ep_topic = str(
                ep.get("topic") or f"PARTIE {i + 1}/{total_ep} : {req.theme}"
            )
            ep_work = job_work_dir / f"ep_{i + 1:02d}"
            ep_work.mkdir(parents=True, exist_ok=True)
            pct = 15 + (i / total_ep) * 78
            update_job(
                job_id,
                status="rendering",
                progress=round(pct, 1),
                step_label=f"Production Épisode {i + 1}/{total_ep} : {ep_topic[:44]}...",
            )

            if req.mode == "motion_2d":
                script = generate_morale_script(
                    topic=ep_topic,
                    target_duration=req.target_duration,
                    visual_style=req.visual_style,
                )
                clip_id = f"morale-{uuid.uuid4().hex[:9]}"
                out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
                out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
                _, _, final_dur = render_motion_explainer_video(
                    script=script,
                    voice_key=req.voice_key,
                    music_preset=req.music_preset,
                    music_volume=req.music_volume,
                    music_auto_duck=True,
                    pacing_speed=1.0,
                    watermark_text=req.watermark_text,
                    output_mp4=out_mp4,
                    output_thumb=out_thumb,
                    work_dir=ep_work,
                    visual_style=req.visual_style,
                )
                montage_mode = "motion_2d"
            else:
                script = generate_story_script(
                    topic=ep_topic,
                    target_duration=req.target_duration,
                    animation_style=req.animation_style,
                )
                clip_id = f"story-{uuid.uuid4().hex[:10]}"
                out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
                out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
                _, _, final_dur = render_animated_story_video(
                    script=script,
                    voice_key=req.voice_key,
                    animation_style=req.animation_style,
                    caption_style="hormozi",
                    music_preset=req.music_preset,
                    music_volume=req.music_volume,
                    music_auto_duck=True,
                    add_sfx_hook=True,
                    pacing_speed=1.05,
                    title_overlay_mode="hook_3s",
                    watermark_text=req.watermark_text,
                    output_mp4=out_mp4,
                    output_thumb=out_thumb,
                    work_dir=ep_work,
                )
                montage_mode = "story_voiceover"

            sb = script.get("score_breakdown") or {}
            excerpt = " ".join(
                str(sc.get("narration") or "") for sc in (script.get("scenes") or [])[:2]
            )[:160]
            created_clips.append(
                ClipModel(
                    id=clip_id,
                    title=ep_topic[:78],
                    hook_text=str(
                        ep.get("hook") or script.get("hook_text") or ep_topic[:45]
                    ),
                    viral_score=int(script.get("viral_score") or 95),
                    score_breakdown=ScoreBreakdown(
                        hook=int(sb.get("hook", 96)),
                        retention=int(sb.get("retention", 95)),
                        emotion=int(sb.get("emotion", 94)),
                        pacing=int(sb.get("pacing", 95)),
                    ),
                    start_time=0.0,
                    end_time=final_dur,
                    duration=final_dur,
                    video_url=f"/media/clips/{clip_id}.mp4",
                    thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
                    source_title=f"Série : {req.theme[:55]}",
                    source_url="",
                    caption_text=str(
                        script.get("caption_text")
                        or f"{ep_topic} — Abonne-toi pour la suite !"
                    ),
                    hashtags=list(
                        script.get("hashtags")
                        or ["#pourtoi", "#fyp", "#serie", "#cliprd"]
                    ),
                    reason=str(
                        script.get("reason")
                        or "Format série multi-épisodes conçu pour maximiser les abonnements."
                    ),
                    transcript_excerpt=excerpt,
                    caption_style="hormozi",
                    framing_mode="auto_9_16",
                    music_preset=req.music_preset,
                    watermark_text=req.watermark_text,
                    title_overlay_mode=(
                        "hook_3s" if montage_mode == "story_voiceover" else "none"
                    ),
                    montage_mode=montage_mode,
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            )

        append_clips(created_clips)
        if req.auto_schedule and created_clips:
            SCHEDULER.auto_queue_clips([c.id for c in created_clips])

        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label=(
                f"Série de {len(created_clips)} épisodes prête & planifiée (1/jour) !"
                if req.auto_schedule
                else f"Série de {len(created_clips)} épisodes prête !"
            ),
            clips=created_clips,
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la génération de série",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_satisfying_pipeline(job_id: str, req: CreateSatisfyingJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)
    try:
        update_job(
            job_id,
            status="rendering",
            progress=22,
            source_title=req.reveal_text.strip() or f"Spirale {req.ring_count} anneaux",
            step_label=(
                f"Rendu physique Spirale Néon ({req.ring_count} anneaux • {req.target_duration}s) "
                "+ synchronisation audio..."
            ),
        )
        clip_id = f"sat-{uuid.uuid4().hex[:9]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur, eff_reveal = render_satisfying_ring_video(
            ring_count=req.ring_count,
            target_duration=req.target_duration,
            palette_name=req.palette,
            spiral_style=req.spiral_style,
            reveal_symbol=req.reveal_symbol,
            reveal_text=req.reveal_text,
            hook_text=req.hook_text,
            music_style=req.music_style,
            music_youtube_url=req.music_youtube_url,
            audio_start_sec=req.audio_start_sec,
            bounce_sfx=req.bounce_sfx,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
            audio_gate_effect=req.audio_gate_effect,
        )

        mapped_music = (
            req.music_style
            if req.music_style
            in ("phonk_drive", "luxury_trap", "suspense_story", "lofi_podcast", "none")
            else "auto_ai"
        )
        display_title = f"{eff_reveal} ({req.ring_count} anneaux)"
        clip_item = ClipModel(
            id=clip_id,
            title=display_title[:90],
            hook_text=eff_reveal[:42],
            viral_score=97,
            score_breakdown=ScoreBreakdown(hook=98, retention=99, emotion=94, pacing=97),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg" if out_thumb.exists() else "",
            source_title="Balle Satisfaisante • Spirale Néon",
            source_url=req.music_youtube_url.strip(),
            caption_text=f"Tu as trouvé le son avant le 0 ? 👀🔥 Commente !",
            hashtags=[
                "#satisfying",
                "#devineleson",
                "#hypnotic",
                "#pourtoi",
                "#fyp",
                "#tiktokfrance",
            ],
            reason=(
                f"Format ultra-rétention ({req.ring_count} anneaux spirale néon → explosion audio-réactive) "
                "conçu pour atteindre +90% de watch-time sur TikTok."
            ),
            transcript_excerpt=f"Compte à rebours {req.ring_count} → 0 • Révélation : {eff_reveal}",
            caption_style="none",
            framing_mode="auto_9_16",
            music_preset=mapped_music,  # type: ignore[arg-type]
            watermark_text=req.watermark_text,
            title_overlay_mode="none",
            montage_mode="satisfying_ball",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        append_clips([clip_item])
        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ta vidéo Balle Satisfaisante est prête !",
            clips=[clip_item],
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du rendu Balle Satisfaisante",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_meme_pov_pipeline(job_id: str, req: CreateMemeJobRequest) -> None:
    """Renders a viral funny POV / reaction meme 9:16 video from photos/videos, YouTube, or AI auto-found media."""
    from core.state import STORAGE_DIR, ensure_clip_cover
    from services.meme_renderer import (
        auto_find_meme_media,
        render_meme_pov_video,
        resolve_meme_media_path,
    )

    job_work_dir = WORK_DIR / f"meme_{job_id}"
    job_work_dir.mkdir(parents=True, exist_ok=True)
    meme_media_dir = STORAGE_DIR / "meme_media"

    try:
        update_job(
            job_id,
            status="analyzing",
            progress=12,
            step_label="Préparation des médias de réaction...",
        )

        media_1: Optional[Path] = resolve_meme_media_path(meme_media_dir, req.media_1_id)
        if media_1 is None and req.youtube_url_1.strip():
            update_job(
                job_id,
                status="downloading",
                progress=18,
                step_label="Téléchargement du média 1 depuis YouTube...",
            )
            dl1 = download_youtube_video(req.youtube_url_1.strip(), CACHE_DIR)
            media_1 = dl1.video_path

        media_2: Optional[Path] = resolve_meme_media_path(meme_media_dir, req.media_2_id)
        if media_2 is None and req.youtube_url_2.strip():
            update_job(
                job_id,
                status="downloading",
                progress=24,
                step_label="Téléchargement du média 2 (Drop) depuis YouTube...",
            )
            dl2 = download_youtube_video(req.youtube_url_2.strip(), CACHE_DIR)
            media_2 = dl2.video_path

        need_m1 = media_1 is None or not media_1.exists()
        need_m2 = (
            (media_2 is None or not media_2.exists())
            and req.effect_style != "classic"
            and need_m1
        )
        if need_m1 and req.auto_find_media:
            update_job(
                job_id,
                status="analyzing",
                progress=22,
                step_label=f"Recherche IA des {'vidéos' if req.auto_media_kind == 'video' else 'photos'} qui matchent ta phrase...",
            )
            found = auto_find_meme_media(
                caption_text=req.caption_text.strip(),
                media_dir=meme_media_dir,
                prefer_kind=req.auto_media_kind,
                need_second=need_m2,
                effect_style=req.effect_style,
            )
            if found.get("media_1"):
                media_1 = resolve_meme_media_path(meme_media_dir, found["media_1"]["id"])
            if need_m2 and found.get("media_2"):
                media_2 = resolve_meme_media_path(meme_media_dir, found["media_2"]["id"])

        if media_1 is None or not media_1.exists():
            raise RuntimeError(
                "Impossible de trouver automatiquement un média pour cette phrase. Réessaie ou importe une photo/vidéo."
            )

        custom_audio: Optional[Path] = None
        if req.music_youtube_url.strip():
            update_job(
                job_id,
                status="downloading",
                progress=30,
                step_label="Extraction du son TikTok depuis YouTube...",
            )
            custom_audio = download_youtube_audio(req.music_youtube_url.strip(), CACHE_DIR)

        clip_id = f"meme-{uuid.uuid4().hex[:10]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        def _prog(pct: int, msg: str) -> None:
            update_job(job_id, status="rendering", progress=pct, step_label=msg)

        render_meme_pov_video(
            caption_text=req.caption_text.strip(),
            media_1=media_1,
            media_2=media_2,
            output_mp4=out_mp4,
            work_dir=job_work_dir,
            effect_style=req.effect_style,
            text_position=req.text_position,
            text_style=req.text_style,
            target_duration=req.target_duration,
            drop_ratio=req.drop_ratio,
            red_rage_filter=req.red_rage_filter,
            bass_boost_drop=req.bass_boost_drop,
            music_preset=req.music_preset,
            custom_audio_path=custom_audio,
            audio_start_sec=req.audio_start_sec,
            music_volume=req.music_volume,
            watermark_text=req.watermark_text,
            start_1=req.youtube_start_1,
            start_2=req.youtube_start_2,
            on_progress=_prog,
        )

        # Extract crisp thumbnail near the drop/punchline
        thumb_ts = min(max(0.5, req.target_duration * 0.6), max(0.5, req.target_duration - 0.5))
        generate_thumbnail(out_mp4, out_thumb, at_sec=thumb_ts)

        short_title = req.caption_text.strip()
        if len(short_title) > 58:
            short_title = short_title[:55].rstrip() + "..."

        clip_item = ClipModel(
            id=clip_id,
            title=short_title,
            hook_text=short_title.upper()[:48],
            start_time=0.0,
            end_time=float(req.target_duration),
            duration=float(req.target_duration),
            viral_score=96,
            score_breakdown=ScoreBreakdown(hook=97, retention=96, emotion=98, pacing=95),
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=f"/media/thumbs/{clip_id}.jpg",
            source_title="Mème POV / Réaction",
            source_url=req.youtube_url_1.strip() or req.music_youtube_url.strip() or "",
            caption_text=f"{req.caption_text.strip()} 😭💀",
            hashtags=["#pov", "#humour", "#meme", "#relatable", "#pourtoi", "#fyp"],
            reason="Format Mème POV court (relecture en boucle + drop réaction).",
            transcript_excerpt=req.caption_text.strip(),
            caption_style="none",
            framing_mode="split_screen" if req.effect_style == "split_reaction" else "auto_9_16",
            music_preset=req.music_preset,
            watermark_text=req.watermark_text,
            title_overlay_mode="none",
            montage_mode="meme_pov",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        ensure_clip_cover(clip_item, style="impact")
        append_clips([clip_item])
        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton Mème POV viral est prêt !",
            clips=[clip_item],
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du rendu Mème POV",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)
