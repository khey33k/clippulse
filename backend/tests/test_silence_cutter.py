"""Tests unitaires pour le recalage des sous-titres après jump-cuts (backend/services/silence_cutter.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import TranscriptSegment  # noqa: E402
from services.silence_cutter import remap_segments_after_jumpcuts  # noqa: E402


def test_remap_empty_keep_ranges_returns_unchanged():
    segs = [TranscriptSegment(start=10.0, end=12.5, text="Bonjour")]
    assert remap_segments_after_jumpcuts(segs, [], clip_start=10.0) == segs


def test_remap_shifts_timestamps_accurately_across_jumpcuts():
    # Clip starts at 100.0s; dead air removed between [4.0..7.0] (3s cut) and [11.0..13.0] (2s cut)
    clip_start = 100.0
    keep_ranges = [(0.0, 4.0), (7.0, 11.0), (13.0, 18.0)]
    segs = [
        TranscriptSegment(start=95.0, end=99.0, text="avant le clip"),
        TranscriptSegment(start=100.5, end=103.5, text="premier bloc"),
        TranscriptSegment(start=104.5, end=106.5, text="dans le silence coupe"),
        TranscriptSegment(start=107.5, end=110.5, text="deuxieme bloc"),
        TranscriptSegment(start=114.0, end=117.0, text="troisieme bloc"),
    ]

    remapped = remap_segments_after_jumpcuts(segs, keep_ranges, clip_start=clip_start)
    assert [s.text for s in remapped] == ["premier bloc", "deuxieme bloc", "troisieme bloc"]

    # First kept interval [0..4] -> new [0..4]
    assert remapped[0].start == 100.5
    assert remapped[0].end == 103.5

    # Second kept interval [7..11] -> new [4..8] (-3.0s shift)
    assert remapped[1].start == 104.5
    assert remapped[1].end == 107.5

    # Third kept interval [13..18] -> new [8..13] (-5.0s shift)
    assert remapped[2].start == 109.0
    assert remapped[2].end == 112.0


def test_remap_keeps_chronological_order_and_positive_durations():
    keep_ranges = [(0.0, 5.0), (8.0, 14.0)]
    segs = [
        TranscriptSegment(start=10.0, end=12.0, text="A"),
        TranscriptSegment(start=12.0, end=16.0, text="B"),  # spans across cut
        TranscriptSegment(start=19.0, end=23.0, text="C"),
    ]
    remapped = remap_segments_after_jumpcuts(segs, keep_ranges, clip_start=10.0)
    assert len(remapped) == 3
    for seg in remapped:
        assert seg.end > seg.start
    for a, b in zip(remapped, remapped[1:]):
        assert a.start <= b.start
