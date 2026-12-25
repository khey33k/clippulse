import unittest

from models import TranscriptSegment
from services.music_breakdown import (
    MOTION_SCENE_TYPES,
    _enforce_breakdown_variety,
    _estimate_script_duration,
    _snap_lyric_break_to_transcript,
)


class MusicBreakdownTests(unittest.TestCase):
    def setUp(self) -> None:
        self.segs = [
            TranscriptSegment(start=30.7, end=32.67, text="J'ai toujours rêvé d'être dans le top,"),
            TranscriptSegment(start=32.68, end=35.31, text="sourd face à la jalousie. On fait du"),
            TranscriptSegment(start=35.32, end=37.03, text="bénèf pour le confort, y a que le bon"),
            TranscriptSegment(start=37.04, end=39.51, text="Dieu qui m'adoucit."),
            TranscriptSegment(start=64.56, end=66.77, text="Crève et on arrivera sur le trône un"),
            TranscriptSegment(start=66.78, end=69.01, text="peu blessé. La seule chose qui aura"),
            TranscriptSegment(start=69.02, end=71.01, text="changé, c'est peut-être le prix du"),
            TranscriptSegment(start=71.02, end=73.01, text="blouson."),
            TranscriptSegment(start=84.62, end=86.05, text="Je n'ai pas travaillé pour l'argent, mais"),
            TranscriptSegment(start=86.06, end=88.09, text="j'ai aimé gagner de l'argent."),
        ]

    def test_lyric_break_snaps_to_exact_transcript_timestamp(self) -> None:
        # Even if Gemini hallucinates clip_timestamp=33.0 for the throne verse (actually at 64.56s!),
        # snapping must lock directly onto ~64.4s!
        snapped = _snap_lyric_break_to_transcript(
            ["On arrivera sur le trône un peu blessé", "La seule chose qui aura changé"],
            self.segs,
            claimed_ts=33.0,
            video_duration=178.0,
            used_ranges=[],
        )
        self.assertIsNotNone(snapped)
        ts, dur = snapped  # type: ignore[misc]
        self.assertGreaterEqual(ts, 63.8)
        self.assertLessEqual(ts, 66.0)
        self.assertGreaterEqual(dur, 3.0)
        self.assertLessEqual(dur, 4.8)

    def test_enforce_variety_prevents_clip_only_and_empty_narration(self) -> None:
        raw_script = {
            "title": "Test Jefe",
            "scenes": [
                {"scene_type": "clip_hook", "clip_timestamp": 10.0, "narration": "Pourquoi ce morceau cache autant de secrets ?"},
                {"scene_type": "clip_scene", "clip_timestamp": 25.0, "narration": "Regarde bien ce premier plan du clip."},
                {"scene_type": "lyric_break", "clip_timestamp": 12.0, "lyric_lines": ["On arrivera sur le trône un peu blessé", "La seule chose qui aura changé"]},
                {"scene_type": "polaroid_photo", "clip_timestamp": 85.0, "photo_query": "Charles Aznavour", "photo_caption": "Interview culte", "narration": ""},
                {"scene_type": "clip_scene", "clip_timestamp": 95.0, "narration": "Et ensuite la suite du couplet confirme le message."},
                {"scene_type": "clip_scene", "clip_timestamp": 120.0, "narration": "La fin du clip revient sur le même symbole."},
                {"scene_type": "outro_question", "clip_timestamp": 160.0, "narration": ""},
            ],
        }
        cleaned = _enforce_breakdown_variety(
            raw_script,
            "Ninho - Jefe (Clip officiel)",
            "Ninho",
            video_duration=178.0,
            target_duration=65,
            segs=self.segs,
            visual_theme="auto",
            include_subscribe_cta=True,
        )
        scenes = cleaned["scenes"]
        self.assertEqual(len(scenes), 7)
        self.assertEqual(scenes[0]["scene_type"], "clip_hook")
        self.assertEqual(scenes[-1]["scene_type"], "subscribe_cta")
        self.assertEqual(cleaned["visual_theme"], "luxury_espresso")
        # Empty narrations on polaroid_photo & subscribe_cta must be auto-filled (never dropped!)
        for sc in scenes:
            if sc["scene_type"] != "lyric_break":
                self.assertTrue(len(sc["narration"].strip()) > 10)
        # Lyric break must have snapped from 12.0s to ~64.4s
        lb = next(s for s in scenes if s["scene_type"] == "lyric_break")
        self.assertGreaterEqual(lb["clip_timestamp"], 63.8)
        # At least half of inner scenes must be motion-graphics documentary templates!
        inner = scenes[1:-1]
        motion_ct = sum(1 for s in inner if s["scene_type"] in MOTION_SCENE_TYPES)
        self.assertGreaterEqual(motion_ct, 3)

        # Verify outro_question is preserved when subscribe CTA is disabled
        cleaned_outro = _enforce_breakdown_variety(
            {**raw_script, "scenes": [dict(s) for s in raw_script["scenes"]]},
            "PNL - Capuche",
            "PNL",
            video_duration=178.0,
            target_duration=65,
            segs=self.segs,
            visual_theme="midnight_navy",
            include_subscribe_cta=False,
        )
        self.assertEqual(cleaned_outro["scenes"][-1]["scene_type"], "outro_question")
        self.assertEqual(cleaned_outro["visual_theme"], "midnight_navy")

    def test_unmatched_lyric_break_converts_to_quote_card(self) -> None:
        raw_script = {
            "title": "Test",
            "scenes": [
                {"scene_type": "clip_hook", "clip_timestamp": 10.0, "narration": "Accroche test rapide pour le clip."},
                {"scene_type": "lyric_break", "clip_timestamp": 40.0, "lyric_lines": ["Paroles totalement inventées inexistantes", "Jamais chantées ici"]},
                {"scene_type": "outro_question", "clip_timestamp": 150.0, "narration": "Quel son après ?"},
            ],
        }
        cleaned = _enforce_breakdown_variety(
            raw_script, "Ninho - Jefe", "Ninho", 178.0, target_duration=45, segs=self.segs
        )
        self.assertEqual(cleaned["scenes"][1]["scene_type"], "quote_card")
        self.assertTrue(len(cleaned["scenes"][1]["narration"]) > 10)

    def test_duration_estimator_scales_with_word_count(self) -> None:
        short_sc = [{"scene_type": "clip_hook", "narration": "Dix mots environ ici pour tester la durée courte."}] * 5
        long_sc = [{"scene_type": "clip_hook", "narration": " ".join(["mot"] * 15)}] * 15 + [
            {"scene_type": "lyric_break", "duration_sec": 3.6}
        ] * 3
        self.assertLess(_estimate_script_duration(short_sc), 28.0)
        self.assertGreaterEqual(_estimate_script_duration(long_sc), 85.0)


if __name__ == "__main__":
    unittest.main()
