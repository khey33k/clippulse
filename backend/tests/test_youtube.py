"""Tests unitaires pour le service YouTube (profiles yt-dlp, retry 403, erreurs FR)."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import youtube  # noqa: E402


def test_client_profiles_exclude_visionos_with_cookies():
    with patch.object(youtube, "_ytdlp_cookie_args", return_value=["--cookies", "/tmp/c.txt"]):
        profiles = youtube._ytdlp_client_profiles()
    assert len(profiles) == 4
    # First profile uses cookies + excludes visionos
    assert profiles[0][0] == ["--cookies", "/tmp/c.txt"]
    assert "default,-visionos" in profiles[0][1][1]
    # Second profile retries cookieless excluding visionos
    assert profiles[1][0] == []
    assert "default,-visionos" in profiles[1][1][1]
    # Third and fourth use web_safari fallback
    assert "web_safari" in profiles[2][1][1]
    assert "web_safari" in profiles[3][1][1]


def test_client_profiles_deduplicate_without_cookies():
    with patch.object(youtube, "_ytdlp_cookie_args", return_value=[]):
        profiles = youtube._ytdlp_client_profiles()
    assert len(profiles) == 2
    assert profiles[0][0] == []
    assert "default,-visionos" in profiles[0][1][1]
    assert profiles[1][0] == []
    assert "web_safari" in profiles[1][1][1]


def test_download_video_section_retries_on_403_and_succeeds(tmp_path: Path):
    out_mp4 = tmp_path / "slice.mp4"
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            return SimpleNamespace(returncode=1, stderr="HTTP Error 403: Forbidden", stdout="")
        out_mp4.write_bytes(b"\x00" * 40000)
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    with (
        patch.object(youtube, "_ytdlp_cookie_args", return_value=["--cookies", "/tmp/c.txt"]),
        patch.object(youtube.subprocess, "run", side_effect=fake_run),
    ):
        result = youtube.download_video_section(
            "https://www.youtube.com/watch?v=OnUz9Ewnlto",
            60.0,
            90.0,
            out_mp4,
        )

    assert result == out_mp4
    assert len(calls) == 2
    assert "--cookies" in calls[0]
    assert "--cookies" not in calls[1]
    assert "youtube:player_client=default,-visionos" in calls[0]
    assert "youtube:player_client=default,-visionos" in calls[1]


def test_download_video_retries_on_403_and_cleans_partials(tmp_path: Path):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            (tmp_path / "OnUz9Ewnlto.f136.mp4.part").write_bytes(b"partial")
            return SimpleNamespace(
                returncode=1,
                stderr="ERROR: unable to download video data: HTTP Error 403: Forbidden",
                stdout="",
            )
        (tmp_path / "OnUz9Ewnlto.mp4").write_bytes(b"\x00" * 100000)
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    with (
        patch.object(youtube, "_ytdlp_cookie_args", return_value=["--cookies", "/tmp/c.txt"]),
        patch.object(youtube.subprocess, "run", side_effect=fake_run),
    ):
        mp4 = youtube.download_video(
            "https://www.youtube.com/watch?v=OnUz9Ewnlto",
            tmp_path,
            duration_hint=2000.0,
        )

    assert mp4 == tmp_path / "OnUz9Ewnlto.mp4"
    assert len(calls) == 2
    assert not (tmp_path / "OnUz9Ewnlto.f136.mp4.part").exists()


def test_friendly_ytdlp_error_formats_403():
    msg = youtube._friendly_ytdlp_error(
        "ERROR: unable to download video data: HTTP Error 403: Forbidden",
        "Échec du téléchargement YouTube",
    )
    assert "HTTP 403" in msg
    assert "cookies.txt" in msg
