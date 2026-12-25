from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from services.security import parse_youtube_video_id


def _check_youtube(value: str, *, required: bool) -> str:
    v = (value or "").strip()
    if not v:
        if required:
            raise ValueError("Lien YouTube requis.")
        return ""
    if parse_youtube_video_id(v) is None:
        raise ValueError("Lien YouTube invalide.")
    return v


CaptionStyle = Literal["hormozi", "luxury_white", "mrbeast", "neon", "minimal", "none"]
ClipVisualLook = Literal["auto", "dark_mindset", "noir_bw", "podcast_card", "natural"]
ReportageVisualStyle = Literal["viral_white_card", "dark_matte_serie", "docu_immersif"]
SportVisualStyle = Literal["square_cinema", "dark_arena", "vintage_film", "clean_9_16", "broadcast_live"]
FramingMode = Literal["auto_9_16", "blur_cinema", "split_screen"]
TargetPlatform = Literal["tiktok", "reels", "shorts"]
TitleOverlayMode = Literal["hook_3s", "full_video", "none"]
MusicPreset = Literal[
    "auto_ai",
    "phonk_drive",
    "suspense_story",
    "luxury_trap",
    "hype_electro",
    "lofi_podcast",
    "none",
]
ScheduleStatus = Literal["scheduled", "publishing", "published", "failed"]
TikTokPostMode = Literal["inbox_draft", "direct_post"]
MontageMode = Literal[
    "best_moments",
    "reportage_series",
    "sport_highlights",
    "edit_core",
    "story_voiceover",
    "music_breakdown",
    "motion_2d",
    "satisfying_ball",
    "meme_pov",
]
SportCategory = Literal["boxing", "football", "mma", "basketball", "all"]
HighlightSelectionMode = Literal[
    "action_peaks",
    "continuous_sequence",
    "moment_focus",
    "manual_start",
]
MemeEffectStyle = Literal[
    "greenscreen_pov",
    "letterbox_pov",
    "drop_rage",
    "split_reaction",
    "flash_shake",
    "classic",
]
MemeTextPosition = Literal["center", "top", "bottom"]
MemeTextStyle = Literal["tiktok_classic", "white_box", "red_pill", "impact"]
ReportageArcMode = Literal["auto_ai", "topic_focus", "manual_start"]
SatisfyingPalette = Literal[
    "lecomparo",
    "cyber_pnl",
    "gold_ember",
    "neon_emerald",
    "rainbow_prism",
    "obsidian_violet",
    "ice_crimson",
]
SatisfyingSpiralStyle = Literal[
    "stem_unlocker",
    "rainbow_evolve",
    "zigzag_vortex",
    "double_helix",
    "pulse_rings",
    "neon_hexagon",
    "twin_balls",
    "gravity_grow",
]
CoreVibe = Literal["nostalgie_core", "hard_edit", "funny_core", "dark_street"]
CoreColorGrade = Literal[
    "auto",
    "nostalgie_35mm",
    "dark_cinema",
    "hdr_gloss",
    "bw_impact",
    "vhs_retro",
    "clean_vibrant",
]
CoreAudioMix = Literal["core_blend", "edit_drop", "music_only"]
CoreMusicStyle = Literal[
    "slowed_reverb",
    "phonk_drive",
    "luxury_trap",
    "suspense_story",
    "lofi_podcast",
    "custom_core",
    "youtube_sound",
    "none",
]
VoiceKey = Literal["henri", "remy", "denise", "vivienne"]
StoryAnimationStyle = Literal[
    "cartoon_2d",
    "pixel_retro",
    "thriller_pov",
    "ai_cinematic",
    "animated_character",
    "comic_dark",
    "youtube_broll",
]
MoraleVisualStyle = Literal["morale_cachee", "paper_mono", "neon_grid"]
BreakdownAngle = Literal["all_secrets", "hidden_symbols", "cinema_refs", "story_theory"]
BreakdownAudioMode = Literal["original_clip_audio", "royalty_free_bed"]
BreakdownVisualTheme = Literal[
    "auto",
    "midnight_navy",
    "luxury_espresso",
    "crimson_noir",
    "sunburst_gold",
    "cosmic_cyan",
    "emerald_noir",
]
RetentionBgPreset = Literal[
    "none",
    "gta_drive",
    "minecraft_parkour",
    "drift_night",
    "custom_file",
    "custom_url",
]


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class CreateJobRequest(BaseModel):
    youtube_url: str
    min_duration: int = Field(default=25, ge=8, le=180)
    max_duration: int = Field(default=45, ge=10, le=240)
    clip_count: int = Field(default=3, ge=1, le=8)
    caption_style: CaptionStyle = "luxury_white"
    visual_look: ClipVisualLook = "auto"
    framing_mode: FramingMode = "auto_9_16"
    pacing_speed: float = Field(default=1.05, ge=1.0, le=1.25)
    add_hook_banner: bool = True
    title_overlay_mode: TitleOverlayMode = "hook_3s"
    watermark_text: str = "@clip.rd54"
    auto_zoom: bool = True
    enhance_audio: bool = True
    target_platform: TargetPlatform = "tiktok"
    music_preset: MusicPreset = "auto_ai"
    music_volume: float = Field(default=0.22, ge=0.05, le=0.6)
    music_auto_duck: bool = True
    add_sfx_hook: bool = True
    face_tracking: bool = True
    active_speaker: bool = True
    remove_silences: bool = True
    use_whisper: bool = False
    subtitle_emojis: bool = True
    auto_broll: bool = False
    seamless_loop: bool = False
    progress_bar: bool = False
    follow_cta: bool = False
    retention_bg: RetentionBgPreset = "none"
    retention_bg_url: str = ""

    @field_validator("youtube_url")
    @classmethod
    def _validate_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=True)

    @field_validator("retention_bg_url")
    @classmethod
    def _validate_retention_bg_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class CreateSeriesJobRequest(BaseModel):
    mode: Literal["story_voiceover", "motion_2d"] = "story_voiceover"
    theme: str
    episode_count: int = Field(default=3, ge=2, le=7)
    target_duration: int = Field(default=45, ge=20, le=90)
    voice_key: VoiceKey = "henri"
    animation_style: StoryAnimationStyle = "cartoon_2d"
    visual_style: MoraleVisualStyle = "morale_cachee"
    music_preset: MusicPreset = "suspense_story"
    music_volume: float = Field(default=0.20, ge=0.05, le=0.5)
    watermark_text: str = "@clip.rd54"
    auto_schedule: bool = True


class CreateStoryJobRequest(BaseModel):
    topic: str = ""
    youtube_url: str = ""
    target_duration: int = Field(default=45, ge=15, le=120)
    voice_key: VoiceKey = "henri"
    animation_style: StoryAnimationStyle = "cartoon_2d"
    caption_style: CaptionStyle = "hormozi"
    music_preset: MusicPreset = "suspense_story"
    music_volume: float = Field(default=0.22, ge=0.05, le=0.55)
    music_auto_duck: bool = True
    add_sfx_hook: bool = True
    pacing_speed: float = Field(default=1.05, ge=1.0, le=1.2)
    title_overlay_mode: TitleOverlayMode = "none"
    watermark_text: str = "@clip.rd54"

    @field_validator("youtube_url")
    @classmethod
    def _validate_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class CreateMusicBreakdownRequest(BaseModel):
    youtube_url: str
    angle: BreakdownAngle = "all_secrets"
    custom_focus: str = ""
    target_duration: int = Field(default=90, ge=20, le=120)
    voice_key: VoiceKey = "henri"
    audio_mode: BreakdownAudioMode = "original_clip_audio"
    visual_theme: BreakdownVisualTheme = "auto"
    include_subscribe_cta: bool = True
    music_preset: MusicPreset = "luxury_trap"
    music_volume: float = Field(default=0.2, ge=0.05, le=0.45)
    caption_style: CaptionStyle = "hormozi"
    pacing_speed: float = Field(default=1.05, ge=1.0, le=1.2)
    title_overlay_mode: TitleOverlayMode = "full_video"
    watermark_text: str = "@clip.rd54"

    @field_validator("youtube_url")
    @classmethod
    def _validate_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=True)


class CreateMoraleJobRequest(BaseModel):
    topic: str = ""
    youtube_url: str = ""
    target_duration: int = Field(default=50, ge=20, le=120)
    voice_key: VoiceKey = "henri"
    visual_style: MoraleVisualStyle = "morale_cachee"
    music_preset: MusicPreset = "suspense_story"
    music_volume: float = Field(default=0.18, ge=0.05, le=0.45)
    music_auto_duck: bool = True
    pacing_speed: float = Field(default=1.0, ge=0.95, le=1.15)
    watermark_text: str = "@clip.rd54"

    @field_validator("youtube_url")
    @classmethod
    def _validate_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class CreateEditCoreRequest(BaseModel):
    youtube_urls: List[str] = Field(default_factory=list, min_length=1, max_length=4)
    vibe: CoreVibe = "nostalgie_core"
    core_title: str = ""
    target_duration: int = Field(default=30, ge=15, le=75)
    clip_count: int = Field(default=12, ge=5, le=24)
    color_grade: CoreColorGrade = "auto"
    music_style: CoreMusicStyle = "slowed_reverb"
    music_youtube_url: str = ""
    audio_mix: CoreAudioMix = "core_blend"
    music_volume: float = Field(default=0.42, ge=0.08, le=0.85)
    caption_style: CaptionStyle = "minimal"
    face_tracking: bool = True
    beat_flash: bool = True
    velocity_effects: bool = True
    cinema_bars: bool = False
    show_title: bool = True
    transition_sfx: bool = False
    watermark_text: str = "@clip.rd54"

    @field_validator("youtube_urls")
    @classmethod
    def _validate_youtube_urls(cls, value: List[str]) -> List[str]:
        return [_check_youtube(u, required=True) for u in value if u and u.strip()]

    @field_validator("music_youtube_url")
    @classmethod
    def _validate_music_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class CreateReportageSeriesRequest(BaseModel):
    youtube_url: str
    part_count: int = Field(default=5, ge=2, le=10)
    part_duration: int = Field(default=60, ge=25, le=120)
    arc_mode: ReportageArcMode = "auto_ai"
    focus_topic: str = ""
    start_time_sec: float = Field(default=0.0, ge=0.0, le=21600.0)
    series_title: str = ""
    visual_style: ReportageVisualStyle = "viral_white_card"
    caption_style: CaptionStyle = "hormozi"
    framing_mode: FramingMode = "blur_cinema"
    pacing_speed: float = Field(default=1.0, ge=1.0, le=1.2)
    title_overlay_mode: TitleOverlayMode = "full_video"
    show_part_badge: bool = True
    show_next_part_cta: bool = True
    watermark_text: str = "@clip.rd54"
    enhance_audio: bool = True
    face_tracking: bool = True
    active_speaker: bool = True
    remove_silences: bool = False
    use_whisper: bool = False
    subtitle_emojis: bool = True
    auto_broll: bool = False
    seamless_loop: bool = False
    progress_bar: bool = False
    follow_cta: bool = False
    music_preset: MusicPreset = "none"
    music_volume: float = Field(default=0.14, ge=0.05, le=0.5)
    music_auto_duck: bool = True
    retention_bg: RetentionBgPreset = "none"
    retention_bg_url: str = ""
    auto_schedule: bool = False

    @field_validator("youtube_url")
    @classmethod
    def _validate_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=True)

    @field_validator("retention_bg_url")
    @classmethod
    def _validate_retention_bg_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class CreateSportHighlightsRequest(BaseModel):
    youtube_url: str
    sport: SportCategory = "all"
    part_count: int = Field(default=5, ge=2, le=10)
    part_duration: int = Field(default=35, ge=15, le=90)
    selection_mode: HighlightSelectionMode = "action_peaks"
    focus_moment: str = ""
    start_time_sec: float = Field(default=0.0, ge=0.0, le=21600.0)
    match_title: str = ""
    visual_style: SportVisualStyle = "square_cinema"
    caption_style: CaptionStyle = "none"
    framing_mode: FramingMode = "blur_cinema"
    pacing_speed: float = Field(default=1.0, ge=1.0, le=1.2)
    title_overlay_mode: TitleOverlayMode = "hook_3s"
    show_part_badge: bool = False
    show_next_part_cta: bool = False
    watermark_text: str = "@clip.rd54"
    enhance_audio: bool = True
    face_tracking: bool = True
    active_speaker: bool = False
    remove_silences: bool = False
    use_whisper: bool = False
    subtitle_emojis: bool = True
    progress_bar: bool = False
    follow_cta: bool = False
    music_preset: MusicPreset = "none"
    music_volume: float = Field(default=0.14, ge=0.05, le=0.5)
    music_auto_duck: bool = True
    retention_bg: RetentionBgPreset = "none"
    retention_bg_url: str = ""
    auto_schedule: bool = False

    @field_validator("youtube_url")
    @classmethod
    def _validate_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=True)

    @field_validator("retention_bg_url")
    @classmethod
    def _validate_retention_bg_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class CreateSatisfyingJobRequest(BaseModel):
    ring_count: int = Field(default=1500, ge=100, le=2500)
    target_duration: int = Field(default=30, ge=12, le=60)
    palette: SatisfyingPalette = "lecomparo"
    spiral_style: SatisfyingSpiralStyle = "zigzag_vortex"
    reveal_symbol: str = "?"
    reveal_text: str = ""
    hook_text: str = ""
    music_style: CoreMusicStyle = "youtube_sound"
    music_youtube_url: str = ""
    audio_start_sec: float = Field(default=-1.0, ge=-1.0, le=300.0)
    audio_gate_effect: bool = True
    bounce_sfx: bool = False
    watermark_text: str = "@clip.rd"

    @field_validator("music_youtube_url")
    @classmethod
    def _validate_music_youtube_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class CreateMemeJobRequest(BaseModel):
    caption_text: str = Field(..., min_length=2, max_length=240)
    media_1_id: str = ""
    media_2_id: str = ""
    auto_find_media: bool = True
    auto_media_kind: Literal["image", "video"] = "image"
    youtube_url_1: str = ""
    youtube_start_1: float = Field(default=0.0, ge=0.0, le=14400.0)
    youtube_url_2: str = ""
    youtube_start_2: float = Field(default=0.0, ge=0.0, le=14400.0)
    effect_style: MemeEffectStyle = "drop_rage"
    text_position: MemeTextPosition = "center"
    text_style: MemeTextStyle = "tiktok_classic"
    target_duration: float = Field(default=8.0, ge=4.0, le=20.0)
    drop_ratio: float = Field(default=0.42, ge=0.2, le=0.75)
    red_rage_filter: bool = True
    bass_boost_drop: bool = True
    music_preset: MusicPreset = "phonk_drive"
    music_youtube_url: str = ""
    audio_start_sec: float = Field(default=0.0, ge=0.0, le=600.0)
    music_volume: float = Field(default=0.75, ge=0.0, le=1.0)
    watermark_text: str = "@clip.rd54"

    @field_validator("youtube_url_1", "youtube_url_2", "music_youtube_url")
    @classmethod
    def _validate_optional_yt(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class EditClipRequest(BaseModel):
    title: str
    hook_text: str
    title_overlay_mode: TitleOverlayMode = "full_video"
    watermark_text: str = "@clip.rd"
    caption_text: str = ""
    hashtags: List[str] = []
    caption_style: CaptionStyle = "hormozi"
    framing_mode: FramingMode = "auto_9_16"
    music_preset: MusicPreset = "auto_ai"
    music_volume: float = Field(default=0.22, ge=0.05, le=0.6)
    music_auto_duck: bool = True
    pacing_speed: float = Field(default=1.05, ge=1.0, le=1.25)
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    rerender_video: bool = True
    retention_bg: RetentionBgPreset = "none"
    retention_bg_url: str = ""
    custom_subtitles: Optional[List[TranscriptSegment]] = None

    @field_validator("retention_bg_url")
    @classmethod
    def _validate_retention_bg_url(cls, value: str) -> str:
        return _check_youtube(value, required=False)


class ScoreBreakdown(BaseModel):
    hook: int
    retention: int
    emotion: int
    pacing: int


class ClipModel(BaseModel):
    id: str
    title: str
    hook_text: str
    viral_score: int
    score_breakdown: ScoreBreakdown
    start_time: float
    end_time: float
    duration: float
    video_url: str
    thumbnail_url: str
    cover_url: str = ""
    source_title: str
    source_url: str
    caption_text: str
    hashtags: List[str]
    reason: str
    transcript_excerpt: str
    caption_style: CaptionStyle
    framing_mode: FramingMode
    music_preset: MusicPreset = "auto_ai"
    watermark_text: str = "@clip.rd"
    title_overlay_mode: TitleOverlayMode = "hook_3s"
    montage_mode: MontageMode = "best_moments"
    created_at: str


class JobResponse(BaseModel):
    job_id: str
    status: Literal[
        "queued",
        "downloading",
        "transcribing",
        "analyzing",
        "rendering",
        "completed",
        "failed",
    ]
    progress: float
    step_label: str
    source_title: Optional[str] = None
    source_thumbnail: Optional[str] = None
    source_channel: Optional[str] = None
    clips: List[ClipModel] = []
    error: Optional[str] = None


class ViralSuggestionModel(BaseModel):
    id: str
    title: str
    channel: str
    youtube_url: str
    thumbnail: str
    duration_label: str
    views_label: str
    niche: str
    viral_potential: int
    recommended_duration: str
    why_it_works: str
    suggested_hooks: List[str]


class ScheduledPostModel(BaseModel):
    id: str
    clip_id: str
    clip_title: str
    clip_thumbnail: str
    clip_video_url: str
    caption_text: str
    hashtags: List[str]
    scheduled_at: str  # ISO 8601 in Europe/Paris timezone
    peak_label: str
    peak_score: int
    status: ScheduleStatus = "scheduled"
    published_at: Optional[str] = None
    delivery_log: Optional[str] = None
    last_error: Optional[str] = None


class ScheduleClipRequest(BaseModel):
    clip_id: str
    scheduled_at: Optional[str] = None  # If omitted, auto-assigns next free peak day


class AutoQueueRequest(BaseModel):
    clip_ids: List[str] = []


class UpdateScheduleRequest(BaseModel):
    scheduled_at: Optional[str] = None
    caption_text: Optional[str] = None
    hashtags: Optional[List[str]] = None


class PublishConfigModel(BaseModel):
    timezone: str = "Europe/Paris"
    posts_per_day: int = 1
    public_base_url: str = ""
    ntfy_topic: str = ""
    webhook_url: str = ""
    tiktok_enabled: bool = False
    tiktok_post_mode: TikTokPostMode = "inbox_draft"
    tiktok_access_token_set: bool = False


class UpdatePublishConfigRequest(BaseModel):
    public_base_url: Optional[str] = None
    ntfy_topic: Optional[str] = None
    webhook_url: Optional[str] = None
    tiktok_enabled: Optional[bool] = None
    tiktok_post_mode: Optional[TikTokPostMode] = None
    tiktok_access_token: Optional[str] = None
