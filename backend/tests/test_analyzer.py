"""Tests unitaires pour l'analyseur de scènes virales (backend/services/analyzer.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import TranscriptSegment  # noqa: E402
from services.analyzer import (  # noqa: E402
    _extract_json_array,
    _heuristic_detect_clips,
    detect_viral_scenes,
    get_active_ai_provider,
)


def test_get_active_ai_provider(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert get_active_ai_provider() == "Heuristique locale"

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert get_active_ai_provider() == "OpenAI GPT-4o-mini"

    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    assert get_active_ai_provider() == "Gemini 2.5 Flash"


def test_extract_json_array_variants():
    assert _extract_json_array('[{"a": 1}]') == [{"a": 1}]
    assert _extract_json_array('```json\n[{"a": 2}]\n```') == [{"a": 2}]
    assert _extract_json_array('Voici les clips:\n[{"ok": true}]\nMerci.') == [{"ok": True}]
    with pytest.raises(ValueError):
        _extract_json_array("aucun tableau ici")


def _sample_segments() -> list[TranscriptSegment]:
    texts = [
        "Bienvenue dans cet épisode calme sur la logistique.",
        "Le secret incroyable que personne ne t'a jamais dit sur l'argent !",
        "Pourquoi cette erreur coûte des millions chaque année ? Regarde ça !",
        "Ensuite on passe à la présentation classique des chiffres du trimestre.",
        "Voici le pire piège à éviter absolument si tu veux un vrai résultat !",
        "Et la vérité choc sur les coulisses de l'industrie, c'est complètement fou !",
        "Merci d'avoir suivi cette analyse détaillée jusqu'à la fin.",
    ]
    segs = []
    t = 0.0
    for txt in texts:
        segs.append(TranscriptSegment(start=t, end=t + 20.0, text=txt))
        t += 20.0
    return segs


def test_heuristic_detect_clips_respects_bounds_and_non_overlap():
    segs = _sample_segments()
    duration = 140.0
    clips = _heuristic_detect_clips(
        segments=segs,
        video_duration=duration,
        min_duration=20,
        max_duration=45,
        clip_count=3,
        source_title="Interview Test",
    )
    assert len(clips) == 3
    for c in clips:
        assert 0.0 <= c["start_time"] < c["end_time"] <= duration
        length = c["end_time"] - c["start_time"]
        assert 19.5 <= length <= 45.5
        assert 60 <= c["viral_score"] <= 99
        assert set(c["score_breakdown"].keys()) == {"hook", "retention", "emotion", "pacing"}
        assert c["hashtags"]

    # Check non-overlap (with the analyzer's 3s boundary tolerance)
    ordered = sorted(clips, key=lambda x: x["start_time"])
    for a, b in zip(ordered, ordered[1:]):
        assert a["end_time"] <= b["start_time"] + 3.01


def test_heuristic_fallback_without_transcript():
    clips = _heuristic_detect_clips(
        segments=[],
        video_duration=120.0,
        min_duration=25,
        max_duration=45,
        clip_count=2,
        source_title="Vidéo sans sous-titres",
    )
    assert len(clips) == 2
    for c in clips:
        assert 0.0 <= c["start_time"] < c["end_time"] <= 120.0


def test_detect_viral_scenes_falls_back_to_heuristic_without_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    clips = detect_viral_scenes(
        segments=_sample_segments(),
        video_duration=140.0,
        min_duration=25,
        max_duration=45,
        clip_count=2,
        source_title="Test Local 0€",
    )
    assert len(clips) == 2
    assert clips[0]["viral_score"] >= clips[1]["viral_score"]
