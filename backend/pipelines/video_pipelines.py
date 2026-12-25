"""Background execution pipelines driven by YouTube video sources (Best Moments, Edit/Core, Music Breakdown)."""

import os
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from core.state import (
    CLIPS_DIR,
    CLIP_SOURCES_DIR,
    SCHEDULER,
    THUMBS_DIR,
    WORK_DIR,
    append_clips,
    ensure_cached_source,
    ensure_meta_and_transcript,
    is_complete_av_file,
    save_clip_source_assets,
    update_job,
)
from models import (
    ClipModel,
    CreateEditCoreRequest,
    CreateJobRequest,
    CreateMusicBreakdownRequest,
    CreateReportageSeriesRequest,
    CreateSportHighlightsRequest,
    ScoreBreakdown,
    TranscriptSegment,
)
from services.analyzer import detect_viral_scenes
from services.core_editor import render_edit_core_video, select_core_moments
from services.editor import render_tiktok_clip
from services.music_breakdown import (
    analyze_music_video_with_vision,
    extract_music_video_keyframes,
    render_music_breakdown_video,
)
from services.reportage_series import format_mmss, plan_reportage_series
from services.retention_bg import resolve_retention_bg_video
from services.sport_highlights import detect_audio_crowd_peaks, plan_sport_highlights
from services.youtube import download_video_section


def run_best_moments_pipeline(job_id: str, req: CreateJobRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        update_job(
            job_id,
            status="transcribing",
            progress=12,
            step_label="Lecture rapide des métadonnées & transcription YouTube...",
        )
        vid, vcache, segments, meta = ensure_meta_and_transcript(
            req.youtube_url, job_work_dir
        )
        video_dur = float(meta.get("duration") or 0)

        update_job(
            job_id,
            source_title=meta["title"],
            source_thumbnail=meta["thumbnail"],
            source_channel=meta["channel"],
            status="analyzing",
            progress=32,
            step_label=f"Détection IA des {req.clip_count} meilleures scènes virales...",
        )

        scenes = detect_viral_scenes(
            segments=segments,
            video_duration=video_dur,
            min_duration=req.min_duration,
            max_duration=req.max_duration,
            clip_count=req.clip_count,
            source_title=meta["title"],
            target_platform=req.target_platform,
        )

        retention_bg_path = None
        if req.retention_bg != "none":
            update_job(
                job_id,
                status="downloading",
                progress=42,
                step_label="Préparation du fond Split-Screen Rétention...",
            )
            retention_bg_path = resolve_retention_bg_video(
                preset=req.retention_bg,
                custom_url=req.retention_bg_url,
                work_dir=job_work_dir,
            )

        cached_full = next(
            (
                p
                for p in sorted(
                    vcache.glob(f"{vid}.*"),
                    key=lambda x: x.stat().st_size,
                    reverse=True,
                )
                if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
                and is_complete_av_file(p)
            ),
            None,
        )

        use_surgical = cached_full is None and video_dur > 600.0
        full_source_video = cached_full

        if not use_surgical and full_source_video is None:
            update_job(
                job_id,
                status="downloading",
                progress=48,
                step_label="Téléchargement YouTube HD...",
            )
            full_source_video, segments, meta = ensure_cached_source(
                req.youtube_url, job_work_dir
            )

        rendered_clips: List[ClipModel] = []
        total_scenes = max(1, len(scenes))
        effective_title_mode = req.title_overlay_mode if req.add_hook_banner else "none"

        for idx, scene in enumerate(scenes):
            pct = 55 + (idx / total_scenes) * 40
            clip_id = f"clip-{uuid.uuid4().hex[:10]}"
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            sb = scene.get("score_breakdown") or {}
            sc_start = float(scene["start_time"])
            sc_end = float(scene["end_time"])

            src_for_render = full_source_video
            r_start = sc_start
            r_end = sc_end
            r_segments = segments

            if use_surgical:
                update_job(
                    job_id,
                    status="downloading",
                    progress=round(pct, 1),
                    step_label=f"Découpe chirurgicale rapide (Clip {idx + 1}/{total_scenes})...",
                )
                slice_pad = 1.5
                dl_s = max(0.0, sc_start - slice_pad)
                dl_e = (
                    min(video_dur, sc_end + slice_pad)
                    if video_dur > 0
                    else sc_end + slice_pad
                )
                slice_mp4 = job_work_dir / f"surgical_{idx:02d}.mp4"
                try:
                    download_video_section(
                        req.youtube_url, dl_s, dl_e, slice_mp4, max_height=720
                    )
                    if is_complete_av_file(slice_mp4):
                        src_for_render = slice_mp4
                        r_start = max(0.0, sc_start - dl_s)
                        r_end = max(r_start + 4.0, sc_end - dl_s)
                        r_segments = [
                            TranscriptSegment(
                                start=round(max(0.0, s.start - dl_s), 3),
                                end=round(max(0.1, s.end - dl_s), 3),
                                text=s.text,
                            )
                            for s in segments
                            if s.end > dl_s - 0.5 and s.start < dl_e + 0.5
                        ]
                except Exception:
                    if full_source_video is None:
                        full_source_video, segments, meta = ensure_cached_source(
                            req.youtube_url, job_work_dir
                        )
                    src_for_render = full_source_video
                    use_surgical = False

            assert src_for_render is not None

            save_clip_source_assets(
                clip_id=clip_id,
                src_video=src_for_render,
                slice_start=r_start,
                slice_end=r_end,
                segments=r_segments,
                is_already_sliced=False,
            )

            update_job(
                job_id,
                status="rendering",
                progress=round(pct + 4, 1),
                step_label=f"Montage 9:16 + {req.watermark_text} — Clip {idx + 1}/{total_scenes}...",
            )

            resolved_look = (
                req.visual_look
                if req.visual_look != "auto"
                else str(scene.get("visual_look") or "dark_mindset")
            )

            _, _, final_dur = render_tiktok_clip(
                source_video=src_for_render,
                segments=r_segments,
                start_time=r_start,
                end_time=r_end,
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
                active_speaker=req.active_speaker,
                remove_silences=req.remove_silences,
                use_whisper=req.use_whisper,
                subtitle_emojis=req.subtitle_emojis,
                auto_broll=req.auto_broll,
                seamless_loop=req.seamless_loop,
                progress_bar=req.progress_bar,
                follow_cta=req.follow_cta,
                retention_bg_video=retention_bg_path,
                visual_look=resolved_look,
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
                    start_time=sc_start,
                    end_time=sc_end,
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

        append_clips(rendered_clips)
        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Tous tes clips TikTok sont prêts !",
            clips=rendered_clips,
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du traitement",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_music_breakdown_pipeline(
    job_id: str, req: CreateMusicBreakdownRequest
) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        update_job(
            job_id,
            status="downloading",
            progress=14,
            step_label="Téléchargement du clip de musique HD...",
        )
        source_video, segs, meta = ensure_cached_source(req.youtube_url, job_work_dir)
        video_dur = float(meta.get("duration") or 180.0)
        update_job(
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
            count=10,
        )

        update_job(
            job_id,
            status="analyzing",
            progress=48,
            step_label="Analyse IA (Gemini Vision + paroles) → scénario @decode.rap...",
        )
        # Preserve full real timestamps on lyrics so Gemini places Lyric Breaks on the EXACT bars!
        lyrics_excerpt = "\n".join(
            f"[{int(s.start // 60)}:{int(s.start % 60):02d} | {s.start:.1f}s] {s.text.strip()}"
            for s in segs
            if s.text.strip()
        )[:6800]
        script = analyze_music_video_with_vision(
            source_title=str(meta.get("title") or "Clip Musical"),
            channel=str(meta.get("channel") or "Artiste"),
            video_duration=video_dur,
            keyframes=keyframes,
            lyrics_excerpt=lyrics_excerpt,
            angle=req.angle,
            target_duration=req.target_duration,
            custom_focus=req.custom_focus,
            segs=segs,
            visual_theme=req.visual_theme,
            include_subscribe_cta=req.include_subscribe_cta,
        )

        update_job(
            job_id,
            status="rendering",
            progress=70,
            step_label="Voix humaine studio + Polaroïds, animations 2D & extraits paroles...",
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
            visual_theme=req.visual_theme,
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

        append_clips([clip_item])
        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton décryptage de clip est prêt !",
            clips=[clip_item],
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du décryptage de clip",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_edit_core_pipeline(job_id: str, req: CreateEditCoreRequest) -> None:
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        clean_urls = [u.strip() for u in req.youtube_urls if u and u.strip()][:4]
        if not clean_urls:
            raise RuntimeError(
                "Ajoute au moins un lien YouTube pour créer ton Edit / Core."
            )

        sources: List[Dict] = []
        seen_vids: set = set()
        for s_idx, url in enumerate(clean_urls):
            update_job(
                job_id,
                status="transcribing",
                progress=round(10 + (s_idx / len(clean_urls)) * 18, 1),
                step_label=f"Analyse vidéo {s_idx + 1}/{len(clean_urls)} (métadonnées & sous-titres)...",
            )
            vid, vcache, segs, meta = ensure_meta_and_transcript(url, job_work_dir)
            if vid in seen_vids:
                continue
            seen_vids.add(vid)
            cached_full = next(
                (
                    p
                    for p in sorted(
                        vcache.glob(f"{vid}.*"),
                        key=lambda x: x.stat().st_size,
                        reverse=True,
                    )
                    if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
                    and is_complete_av_file(p)
                ),
                None,
            )
            sources.append(
                {
                    "url": url,
                    "vid": vid,
                    "vcache": vcache,
                    "segments": segs,
                    "meta": meta,
                    "cached_video": cached_full,
                }
            )

        protected_vids = {s["vid"] for s in sources}
        primary_meta = sources[0]["meta"]
        update_job(
            job_id,
            source_title=primary_meta.get("title"),
            source_thumbnail=primary_meta.get("thumbnail"),
            source_channel=primary_meta.get("channel"),
            status="analyzing",
            progress=32,
            step_label=f"Sélection IA équilibrée de {req.clip_count} plans sur {len(sources)} vidéo(s)...",
        )

        # Pre-download videos up to 18 min (7 min in low-mem mode) BEFORE moment picking
        # so our Multi-Frame Face + Motion + Audio-Peak + Anti-Credits Hero Scanner inspects EVERY episode!
        pre_dl_limit = 420.0 if os.getenv("LOW_MEMORY_MODE") == "1" else 1080.0
        for s_idx, src in enumerate(sources):
            src_dur = float(src["meta"].get("duration") or 0.0)
            if src["cached_video"] is None and 0 < src_dur <= pre_dl_limit:
                update_job(
                    job_id,
                    status="downloading",
                    progress=round(33 + (s_idx / max(1, len(sources))) * 14, 1),
                    step_label=f"Téléchargement vidéo {s_idx + 1}/{len(sources)} pour analyse visuelle IA...",
                )
                full_v, full_segs, _ = ensure_cached_source(
                    src["url"], job_work_dir, protected_vids=protected_vids
                )
                src["cached_video"] = full_v
                src["segments"] = full_segs

        plan = select_core_moments(
            sources=sources,
            vibe=req.vibe,
            clip_count=req.clip_count,
            target_duration=req.target_duration,
            custom_title=req.core_title,
            work_dir=job_work_dir,
        )
        moments = plan["moments"]

        shot_specs: List[Dict] = []
        total_m = max(1, len(moments))
        for m_idx, m in enumerate(moments):
            src = sources[m["source_idx"]]
            src_dur = float(src["meta"].get("duration") or 600.0)
            st = float(m["start_time"])
            en = float(m["end_time"])

            update_job(
                job_id,
                status="downloading",
                progress=round(44 + (m_idx / total_m) * 24, 1),
                step_label=f"Extraction plan {m_idx + 1}/{total_m} (Vidéo {m['source_idx'] + 1}/{len(sources)})...",
            )

            cached_vid: Optional[Path] = src.get("cached_video")
            if cached_vid is not None and cached_vid.exists():
                shot_specs.append(
                    {
                        "video_path": cached_vid,
                        "rel_start": st,
                        "start_time": st,
                        "end_time": en,
                        "seg_offset": st,
                        "segments": src["segments"],
                    }
                )
            elif src_dur > pre_dl_limit:
                slice_pad = 1.2
                dl_s = max(0.0, st - slice_pad)
                dl_e = min(src_dur, en + 2.2)
                slice_mp4 = job_work_dir / f"core_dl_{m_idx:02d}.mp4"
                try:
                    download_video_section(
                        src["url"], dl_s, dl_e, slice_mp4, max_height=720
                    )
                    if is_complete_av_file(slice_mp4):
                        rel_segs = [
                            TranscriptSegment(
                                start=round(max(0.0, sg.start - dl_s), 3),
                                end=round(max(0.1, sg.end - dl_s), 3),
                                text=sg.text,
                            )
                            for sg in src["segments"]
                            if sg.end > dl_s - 0.5 and sg.start < dl_e + 0.5
                        ]
                        shot_specs.append(
                            {
                                "video_path": slice_mp4,
                                "rel_start": max(0.0, st - dl_s),
                                "start_time": st,
                                "end_time": en,
                                "seg_offset": max(0.0, st - dl_s),
                                "segments": rel_segs,
                            }
                        )
                        continue
                except Exception:
                    pass
                full_v, full_segs, _ = ensure_cached_source(
                    src["url"], job_work_dir, protected_vids=protected_vids
                )
                src["cached_video"] = full_v
                src["segments"] = full_segs
                shot_specs.append(
                    {
                        "video_path": full_v,
                        "rel_start": st,
                        "start_time": st,
                        "end_time": en,
                        "seg_offset": st,
                        "segments": full_segs,
                    }
                )
            else:
                full_v, full_segs, _ = ensure_cached_source(
                    src["url"], job_work_dir, protected_vids=protected_vids
                )
                src["cached_video"] = full_v
                src["segments"] = full_segs
                shot_specs.append(
                    {
                        "video_path": full_v,
                        "rel_start": st,
                        "start_time": st,
                        "end_time": en,
                        "seg_offset": st,
                        "segments": full_segs,
                    }
                )

        update_job(
            job_id,
            status="rendering",
            progress=72,
            source_title=plan["core_title"],
            step_label=f"Montage Edit / Core beat-sync ({len(shot_specs)} plans + étalonnage + musique)...",
        )

        clip_id = f"core-{uuid.uuid4().hex[:9]}"
        out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
        out_thumb = THUMBS_DIR / f"{clip_id}.jpg"

        _, _, final_dur = render_edit_core_video(
            shot_specs=shot_specs,
            vibe=req.vibe,
            core_title=plan["core_title"],
            target_duration=req.target_duration,
            color_grade=req.color_grade,
            music_style=req.music_style,
            audio_mix=req.audio_mix,
            music_volume=req.music_volume,
            caption_style=req.caption_style,
            face_tracking=req.face_tracking,
            beat_flash=req.beat_flash,
            watermark_text=req.watermark_text,
            output_mp4=out_mp4,
            output_thumb=out_thumb,
            work_dir=job_work_dir,
            music_youtube_url=req.music_youtube_url,
            velocity_effects=req.velocity_effects,
            cinema_bars=req.cinema_bars,
            show_title=req.show_title,
            transition_sfx=req.transition_sfx,
            clean_master_mp4=CLIP_SOURCES_DIR / f"{clip_id}_clean.mp4",
        )

        mapped_music: str = (
            req.music_style
            if req.music_style
            in ("phonk_drive", "luxury_trap", "suspense_story", "lofi_podcast", "none")
            else "auto_ai"
        )
        excerpt = " • ".join(m["quote"] for m in moments[:3] if m.get("quote"))[:160]
        if not excerpt:
            excerpt = f"Edit / Core {len(shot_specs)} moments cultes — {plan['core_title']}"

        clip_item = ClipModel(
            id=clip_id,
            title=plan["title"],
            hook_text=plan["core_title"],
            viral_score=int(plan["viral_score"]),
            score_breakdown=ScoreBreakdown(
                hook=96,
                retention=97,
                emotion=95 if req.vibe == "nostalgie_core" else 93,
                pacing=98 if req.vibe == "hard_edit" else 94,
            ),
            start_time=0.0,
            end_time=final_dur,
            duration=final_dur,
            video_url=f"/media/clips/{clip_id}.mp4",
            thumbnail_url=(
                f"/media/thumbs/{clip_id}.jpg"
                if out_thumb.exists()
                else primary_meta.get("thumbnail", "")
            ),
            source_title=primary_meta.get("title") or plan["title"],
            source_url=clean_urls[0],
            caption_text=plan["caption_text"],
            hashtags=plan["hashtags"],
            reason=plan["reason"],
            transcript_excerpt=excerpt,
            caption_style=req.caption_style,
            framing_mode="auto_9_16",
            music_preset=mapped_music,  # type: ignore[arg-type]
            watermark_text=req.watermark_text,
            title_overlay_mode="hook_3s" if req.show_title else "none",
            montage_mode="edit_core",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

        append_clips([clip_item])
        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label="Ton Edit / Core viral est prêt !",
            clips=[clip_item],
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la création Edit / Core",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_reportage_series_pipeline(
    job_id: str, req: CreateReportageSeriesRequest
) -> None:
    """
    Turns a long YouTube documentary / reportage into a chronological TikTok/Reels series
    (Partie 1/N .. Partie N/N) extracted from the single most gripping continuous arc,
    with sentence-clean cliffhanger cuts, persistent PARTIE X/Y badge, next-part CTA,
    and optional 1-click daily auto-scheduling!
    """
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        update_job(
            job_id,
            status="transcribing",
            progress=10,
            step_label="Lecture rapide du reportage & récupération de la transcription...",
        )
        vid, vcache, segments, meta = ensure_meta_and_transcript(
            req.youtube_url, job_work_dir
        )
        video_dur = float(meta.get("duration") or 0)

        update_job(
            job_id,
            source_title=meta["title"],
            source_thumbnail=meta["thumbnail"],
            source_channel=meta["channel"],
            status="analyzing",
            progress=26,
            step_label=(
                f"Analyse IA intégrale du reportage → découpage en {req.part_count} parties "
                f"avec cliffhangers..."
            ),
        )

        plan = plan_reportage_series(
            segments=segments,
            video_duration=video_dur,
            part_count=req.part_count,
            part_duration=req.part_duration,
            source_title=meta["title"],
            arc_mode=req.arc_mode,
            focus_topic=req.focus_topic,
            start_time_sec=req.start_time_sec,
            custom_series_title=req.series_title,
            show_part_badge=req.show_part_badge,
            show_next_part_cta=req.show_next_part_cta,
        )
        parts = plan.get("parts") or []
        if not parts:
            raise RuntimeError(
                "Impossible de découper ce reportage en parties exploitables."
            )

        series_title = str(plan.get("series_title") or meta["title"])
        arc_label = f"{format_mmss(float(plan['arc_start']))} → {format_mmss(float(plan['arc_end']))}"

        retention_bg_path = None
        if req.retention_bg != "none":
            update_job(
                job_id,
                status="downloading",
                progress=34,
                step_label="Préparation du fond Split-Screen Rétention...",
            )
            retention_bg_path = resolve_retention_bg_video(
                preset=req.retention_bg,
                custom_url=req.retention_bg_url,
                work_dir=job_work_dir,
            )

        cached_full = next(
            (
                p
                for p in sorted(
                    vcache.glob(f"{vid}.*"),
                    key=lambda x: x.stat().st_size,
                    reverse=True,
                )
                if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
                and is_complete_av_file(p)
            ),
            None,
        )

        # Surgical per-part download for long documentaries (> 10 min) saves gigabytes & minutes!
        use_surgical = cached_full is None and video_dur > 600.0
        full_source_video = cached_full

        if not use_surgical and full_source_video is None:
            update_job(
                job_id,
                status="downloading",
                progress=40,
                step_label=f"Téléchargement du reportage ({arc_label})...",
            )
            full_source_video, segments, meta = ensure_cached_source(
                req.youtube_url, job_work_dir
            )

        rendered_clips: List[ClipModel] = []
        total_parts = len(parts)
        base_created = datetime.now(timezone.utc)

        for idx, ep in enumerate(parts):
            p_num = int(ep["part_number"])
            pct = 44 + (idx / max(1, total_parts)) * 52
            clip_id = f"rep-{uuid.uuid4().hex[:9]}"
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            sb = ep.get("score_breakdown") or {}
            sc_start = float(ep["start_time"])
            sc_end = float(ep["end_time"])

            src_for_render = full_source_video
            r_start = sc_start
            r_end = sc_end
            r_segments = segments
            temp_slice_to_clean: Optional[Path] = None

            if use_surgical:
                update_job(
                    job_id,
                    status="downloading",
                    progress=round(pct, 1),
                    step_label=(
                        f"Extraction chirurgicale Partie {p_num}/{total_parts} "
                        f"({format_mmss(sc_start)}–{format_mmss(sc_end)})..."
                    ),
                )
                slice_pad = 1.5
                dl_s = max(0.0, sc_start - slice_pad)
                dl_e = (
                    min(video_dur, sc_end + slice_pad)
                    if video_dur > 0
                    else sc_end + slice_pad
                )
                slice_mp4 = job_work_dir / f"rep_slice_{idx:02d}.mp4"
                try:
                    download_video_section(
                        req.youtube_url, dl_s, dl_e, slice_mp4, max_height=720
                    )
                    if is_complete_av_file(slice_mp4):
                        src_for_render = slice_mp4
                        temp_slice_to_clean = slice_mp4
                        r_start = max(0.0, sc_start - dl_s)
                        r_end = max(r_start + 4.0, sc_end - dl_s)
                        r_segments = [
                            TranscriptSegment(
                                start=round(max(0.0, s.start - dl_s), 3),
                                end=round(max(0.1, s.end - dl_s), 3),
                                text=s.text,
                            )
                            for s in segments
                            if s.end > dl_s - 0.5 and s.start < dl_e + 0.5
                        ]
                except Exception:
                    if full_source_video is None:
                        full_source_video, segments, meta = ensure_cached_source(
                            req.youtube_url, job_work_dir
                        )
                    src_for_render = full_source_video
                    use_surgical = False

            assert src_for_render is not None

            save_clip_source_assets(
                clip_id=clip_id,
                src_video=src_for_render,
                slice_start=r_start,
                slice_end=r_end,
                segments=r_segments,
                is_already_sliced=False,
            )

            update_job(
                job_id,
                status="rendering",
                progress=round(pct + (24.0 / max(1, total_parts)), 1),
                step_label=(
                    f"Montage Série Reportage — Partie {p_num}/{total_parts} "
                    f"({series_title[:28]})..."
                ),
            )

            # Adapt hook text, framing & title duration cleanly to the selected viral reportage layout
            rep_style = req.visual_style
            rep_framing = (
                "auto_9_16"
                if rep_style == "docu_immersif"
                else ("blur_cinema" if rep_style == "dark_matte_serie" else req.framing_mode)
            )
            rep_title_mode = (
                "hook_3s"
                if rep_style == "docu_immersif"
                else req.title_overlay_mode
            )
            rep_hook_text = (
                ep["series_title"]
                if rep_style in ("dark_matte_serie", "docu_immersif")
                else ep["hook_text"]
            )

            _, _, final_dur = render_tiktok_clip(
                source_video=src_for_render,
                segments=r_segments,
                start_time=r_start,
                end_time=r_end,
                output_mp4=out_mp4,
                output_thumb=out_thumb,
                caption_style=req.caption_style,
                framing_mode=rep_framing,
                pacing_speed=req.pacing_speed,
                hook_text=rep_hook_text,
                add_hook_banner=rep_title_mode != "none",
                title_overlay_mode=rep_title_mode,
                watermark_text=req.watermark_text,
                auto_zoom=rep_framing == "auto_9_16",
                enhance_audio=req.enhance_audio,
                work_dir=job_work_dir,
                music_preset=req.music_preset,
                music_volume=req.music_volume,
                music_auto_duck=req.music_auto_duck,
                add_sfx_hook=False,
                clip_title=ep["title"],
                emotion_score=int(sb.get("emotion", 90)),
                pacing_score=int(sb.get("pacing", 88)),
                face_tracking=req.face_tracking,
                active_speaker=req.active_speaker,
                remove_silences=req.remove_silences,
                use_whisper=req.use_whisper,
                subtitle_emojis=req.subtitle_emojis,
                auto_broll=req.auto_broll,
                seamless_loop=req.seamless_loop,
                progress_bar=req.progress_bar,
                follow_cta=req.follow_cta,
                retention_bg_video=retention_bg_path,
                series_badge_text=ep["part_badge"],
                outro_cta_text=ep["outro_cta"],
                reportage_visual_style=rep_style,
            )

            # Immediately free surgical temp file after rendering this part (disk hygiene!)
            if temp_slice_to_clean is not None:
                temp_slice_to_clean.unlink(missing_ok=True)

            thumb_url = (
                f"/media/thumbs/{clip_id}.jpg"
                if out_thumb.exists()
                else meta["thumbnail"]
            )

            # Descending 1s offset so Partie 1/N displays FIRST in Mes Clips ('recent' sort)!
            ep_created = (base_created + timedelta(seconds=(total_parts - idx))).isoformat()

            rendered_clips.append(
                ClipModel(
                    id=clip_id,
                    title=ep["title"],
                    hook_text=ep["hook_text"],
                    viral_score=ep["viral_score"],
                    score_breakdown=ScoreBreakdown(**ep["score_breakdown"]),
                    start_time=sc_start,
                    end_time=sc_end,
                    duration=final_dur,
                    video_url=f"/media/clips/{clip_id}.mp4",
                    thumbnail_url=thumb_url,
                    source_title=f"{series_title} • {meta['title'][:45]}",
                    source_url=req.youtube_url,
                    caption_text=ep["caption_text"],
                    hashtags=ep["hashtags"],
                    reason=ep["reason"],
                    transcript_excerpt=ep["transcript_excerpt"],
                    caption_style=req.caption_style,
                    framing_mode=req.framing_mode,
                    music_preset=req.music_preset,
                    watermark_text=req.watermark_text,
                    title_overlay_mode=req.title_overlay_mode,
                    montage_mode="reportage_series",
                    created_at=ep_created,
                )
            )

        append_clips(rendered_clips)
        if req.auto_schedule and rendered_clips:
            SCHEDULER.auto_queue_clips([c.id for c in rendered_clips])

        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label=(
                f"Série Reportage prête : {len(rendered_clips)} parties ({arc_label}) "
                + ("& planifiées (1/jour) !" if req.auto_schedule else "en ordre 1 → " + str(len(rendered_clips)) + " !")
            ),
            clips=rendered_clips,
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec du découpage en Série Reportage",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)


def run_sport_highlights_pipeline(
    job_id: str, req: CreateSportHighlightsRequest
) -> None:
    """
    Turns a boxing fight, football match, UFC/MMA bout, or NBA game (e.g. yesterday's highlights
    or full replay) into a chronological viral TikTok/Reels Highlights series (1/N .. N/N),
    using the exact same rock-solid surgical architecture as Série Reportage plus YouTube chapters
    and FFmpeg crowd-roar audio peak detection!
    """
    job_work_dir = WORK_DIR / job_id
    job_work_dir.mkdir(parents=True, exist_ok=True)

    try:
        update_job(
            job_id,
            status="transcribing",
            progress=10,
            step_label="Lecture du match / combat, chapitres YouTube & commentaires...",
        )
        vid, vcache, segments, meta = ensure_meta_and_transcript(
            req.youtube_url, job_work_dir
        )
        video_dur = float(meta.get("duration") or 0)
        chapters = list(meta.get("chapters") or [])

        cached_full = next(
            (
                p
                for p in sorted(
                    vcache.glob(f"{vid}.*"),
                    key=lambda x: x.stat().st_size,
                    reverse=True,
                )
                if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")
                and is_complete_av_file(p)
            ),
            None,
        )

        # For highlights/fights with sparse subtitles and reasonable duration (<= 25 min),
        # download first so we can run FFmpeg crowd-roar / KO audio-peak detection!
        full_source_video = cached_full
        audio_peaks = []
        if full_source_video is None and (video_dur <= 1500.0 and (len(segments) < 8 or video_dur <= 600.0)):
            update_job(
                job_id,
                source_title=meta["title"],
                source_thumbnail=meta["thumbnail"],
                source_channel=meta["channel"],
                status="downloading",
                progress=22,
                step_label="Téléchargement du résumé / combat pour détecter les explosions stade & KO...",
            )
            full_source_video, segments, meta = ensure_cached_source(
                req.youtube_url, job_work_dir
            )
            if not chapters:
                chapters = list(meta.get("chapters") or [])

        if full_source_video is not None:
            update_job(
                job_id,
                source_title=meta["title"],
                source_thumbnail=meta["thumbnail"],
                source_channel=meta["channel"],
                status="analyzing",
                progress=30,
                step_label="Scan des pics sonores stade / commentateurs (buts, KO, cloches)...",
            )
            audio_peaks = detect_audio_crowd_peaks(
                full_source_video,
                top_k=max(10, req.part_count * 2),
                min_gap_sec=max(14.0, req.part_duration * 0.72),
            )

        update_job(
            job_id,
            source_title=meta["title"],
            source_thumbnail=meta["thumbnail"],
            source_channel=meta["channel"],
            status="analyzing",
            progress=36,
            step_label=(
                f"Sélection IA des {req.part_count} meilleurs highlights "
                f"({len(chapters)} chapitres • {len(audio_peaks)} pics audio)..."
            ),
        )

        plan = plan_sport_highlights(
            segments=segments,
            video_duration=video_dur,
            part_count=req.part_count,
            part_duration=req.part_duration,
            source_title=meta["title"],
            sport=req.sport,
            selection_mode=req.selection_mode,
            focus_moment=req.focus_moment,
            start_time_sec=req.start_time_sec,
            custom_match_title=req.match_title,
            chapters=chapters,
            audio_peaks=audio_peaks,
            show_part_badge=req.show_part_badge,
            show_next_part_cta=req.show_next_part_cta,
        )
        parts = plan.get("parts") or []
        if not parts:
            raise RuntimeError(
                "Impossible d'extraire des highlights exploitables sur cette vidéo."
            )

        match_title = str(plan.get("match_title") or meta["title"])
        arc_label = f"{format_mmss(float(plan['arc_start']))} → {format_mmss(float(plan['arc_end']))}"

        retention_bg_path = None
        if req.retention_bg != "none":
            update_job(
                job_id,
                status="downloading",
                progress=40,
                step_label="Préparation du fond Split-Screen Rétention...",
            )
            retention_bg_path = resolve_retention_bg_video(
                preset=req.retention_bg,
                custom_url=req.retention_bg_url,
                work_dir=job_work_dir,
            )

        use_surgical = full_source_video is None and video_dur > 600.0
        if not use_surgical and full_source_video is None:
            update_job(
                job_id,
                status="downloading",
                progress=42,
                step_label=f"Téléchargement du match / combat ({arc_label})...",
            )
            full_source_video, segments, meta = ensure_cached_source(
                req.youtube_url, job_work_dir
            )

        rendered_clips: List[ClipModel] = []
        total_parts = len(parts)
        base_created = datetime.now(timezone.utc)

        for idx, ep in enumerate(parts):
            p_num = int(ep["part_number"])
            pct = 46 + (idx / max(1, total_parts)) * 50
            clip_id = f"hl-{uuid.uuid4().hex[:9]}"
            out_mp4 = CLIPS_DIR / f"{clip_id}.mp4"
            out_thumb = THUMBS_DIR / f"{clip_id}.jpg"
            sb = ep.get("score_breakdown") or {}
            sc_start = float(ep["start_time"])
            sc_end = float(ep["end_time"])

            src_for_render = full_source_video
            r_start = sc_start
            r_end = sc_end
            r_segments = segments
            temp_slice_to_clean: Optional[Path] = None

            if use_surgical:
                update_job(
                    job_id,
                    status="downloading",
                    progress=round(pct, 1),
                    step_label=(
                        f"Extraction chirurgicale Highlight {p_num}/{total_parts} "
                        f"({format_mmss(sc_start)}–{format_mmss(sc_end)})..."
                    ),
                )
                slice_pad = 1.5
                dl_s = max(0.0, sc_start - slice_pad)
                dl_e = (
                    min(video_dur, sc_end + slice_pad)
                    if video_dur > 0
                    else sc_end + slice_pad
                )
                slice_mp4 = job_work_dir / f"hl_slice_{idx:02d}.mp4"
                try:
                    download_video_section(
                        req.youtube_url, dl_s, dl_e, slice_mp4, max_height=720
                    )
                    if is_complete_av_file(slice_mp4):
                        src_for_render = slice_mp4
                        temp_slice_to_clean = slice_mp4
                        r_start = max(0.0, sc_start - dl_s)
                        r_end = max(r_start + 4.0, sc_end - dl_s)
                        r_segments = [
                            TranscriptSegment(
                                start=round(max(0.0, s.start - dl_s), 3),
                                end=round(max(0.1, s.end - dl_s), 3),
                                text=s.text,
                            )
                            for s in segments
                            if s.end > dl_s - 0.5 and s.start < dl_e + 0.5
                        ]
                except Exception:
                    if full_source_video is None:
                        full_source_video, segments, meta = ensure_cached_source(
                            req.youtube_url, job_work_dir
                        )
                    src_for_render = full_source_video
                    use_surgical = False

            assert src_for_render is not None

            save_clip_source_assets(
                clip_id=clip_id,
                src_video=src_for_render,
                slice_start=r_start,
                slice_end=r_end,
                segments=r_segments,
                is_already_sliced=False,
            )

            update_job(
                job_id,
                status="rendering",
                progress=round(pct + (24.0 / max(1, total_parts)), 1),
                step_label=(
                    f"Montage Highlight {p_num}/{total_parts} "
                    f"({match_title[:28]})..."
                ),
            )

            eff_sport_framing = (
                "auto_9_16" if req.visual_style == "clean_9_16" else req.framing_mode
            )
            _, _, final_dur = render_tiktok_clip(
                source_video=src_for_render,
                segments=r_segments,
                start_time=r_start,
                end_time=r_end,
                output_mp4=out_mp4,
                output_thumb=out_thumb,
                caption_style=req.caption_style,
                framing_mode=eff_sport_framing,
                pacing_speed=req.pacing_speed,
                hook_text=ep["hook_text"],
                add_hook_banner=req.title_overlay_mode != "none",
                title_overlay_mode=req.title_overlay_mode,
                watermark_text=req.watermark_text,
                auto_zoom=eff_sport_framing == "auto_9_16" and req.visual_style not in ("square_cinema", "dark_arena", "vintage_film"),
                enhance_audio=req.enhance_audio,
                work_dir=job_work_dir,
                music_preset=req.music_preset,
                music_volume=req.music_volume,
                music_auto_duck=req.music_auto_duck,
                add_sfx_hook=False,
                clip_title=ep["title"],
                emotion_score=int(sb.get("emotion", 94)),
                pacing_score=int(sb.get("pacing", 94)),
                face_tracking=req.face_tracking,
                active_speaker=req.active_speaker,
                remove_silences=req.remove_silences,
                use_whisper=req.use_whisper,
                subtitle_emojis=req.subtitle_emojis,
                auto_broll=False,
                seamless_loop=False,
                progress_bar=req.progress_bar,
                follow_cta=req.follow_cta,
                retention_bg_video=retention_bg_path,
                series_badge_text=ep["part_badge"],
                outro_cta_text=ep["outro_cta"],
                sport_visual_style=req.visual_style,
            )

            if temp_slice_to_clean is not None:
                temp_slice_to_clean.unlink(missing_ok=True)

            thumb_url = (
                f"/media/thumbs/{clip_id}.jpg"
                if out_thumb.exists()
                else meta["thumbnail"]
            )

            # Descending 1s offset so Highlight 1/N displays FIRST in Mes Clips!
            ep_created = (base_created + timedelta(seconds=(total_parts - idx))).isoformat()

            rendered_clips.append(
                ClipModel(
                    id=clip_id,
                    title=ep["title"],
                    hook_text=ep["hook_text"],
                    viral_score=ep["viral_score"],
                    score_breakdown=ScoreBreakdown(**ep["score_breakdown"]),
                    start_time=sc_start,
                    end_time=sc_end,
                    duration=final_dur,
                    video_url=f"/media/clips/{clip_id}.mp4",
                    thumbnail_url=thumb_url,
                    source_title=f"{match_title} • {meta['title'][:45]}",
                    source_url=req.youtube_url,
                    caption_text=ep["caption_text"],
                    hashtags=ep["hashtags"],
                    reason=ep["reason"],
                    transcript_excerpt=ep["transcript_excerpt"],
                    caption_style=req.caption_style,
                    framing_mode=req.framing_mode,
                    music_preset=req.music_preset,
                    watermark_text=req.watermark_text,
                    title_overlay_mode=req.title_overlay_mode,
                    montage_mode="sport_highlights",
                    created_at=ep_created,
                )
            )

        append_clips(rendered_clips)
        if req.auto_schedule and rendered_clips:
            SCHEDULER.auto_queue_clips([c.id for c in rendered_clips])

        update_job(
            job_id,
            status="completed",
            progress=100,
            step_label=(
                f"Highlights Sport prêts : {len(rendered_clips)} clips ({arc_label}) "
                + (
                    "& planifiés (1/jour) !"
                    if req.auto_schedule
                    else "en ordre 1 → " + str(len(rendered_clips)) + " !"
                )
            ),
            clips=rendered_clips,
        )
    except Exception as exc:
        update_job(
            job_id,
            status="failed",
            progress=100,
            step_label="Échec de la génération des Highlights Sport",
            error=str(exc),
        )
    finally:
        shutil.rmtree(job_work_dir, ignore_errors=True)
