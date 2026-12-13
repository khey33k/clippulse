"""Tests de sécurité : `cd backend && pytest -q`."""
import asyncio
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.security import (  # noqa: E402
    canonical_youtube_url,
    parse_youtube_video_id,
    read_upload_limited,
    sanitize_env_value,
    validate_public_http_url,
)

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VID}",
        f"https://www.youtube.com/watch?feature=share&v={VID}&t=10s",
        f"https://m.youtube.com/watch?v={VID}",
        f"https://youtu.be/{VID}?si=abc",
        f"youtube.com/shorts/{VID}",
        f"https://www.youtube.com/live/{VID}",
        f"https://www.youtube.com/embed/{VID}",
        VID,
    ],
)
def test_valid_youtube_urls(url):
    assert parse_youtube_video_id(url) == VID
    assert canonical_youtube_url(url) == f"https://www.youtube.com/watch?v={VID}"


@pytest.mark.parametrize(
    "url",
    [
        f"--exec=touch /tmp/pwn https://youtu.be/{VID}",
        f"-o /tmp/x https://youtu.be/{VID}",
        f"https://evil.com/watch?v={VID}",
        f"https://youtube.com.evil.com/watch?v={VID}",
        f"https://evil.com/?u=youtube.com/watch?v={VID}",
        f"file:///etc/passwd#youtu.be/{VID}",
        f"https://youtu.be/{VID}\n--exec=id",
        "",
        "https://www.youtube.com/playlist?list=PL1234567890",
        "x" * 5000,
    ],
)
def test_rejected_youtube_urls(url):
    assert parse_youtube_video_id(url) is None
    with pytest.raises(ValueError):
        canonical_youtube_url(url)


def test_env_value_rejects_injection():
    assert sanitize_env_value("  AIza-key_123 ") == "AIza-key_123"
    with pytest.raises(ValueError):
        sanitize_env_value("abc\nCLIPPULSE_API_TOKEN=")
    with pytest.raises(ValueError):
        sanitize_env_value("abc\rdef")


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/api/config/ai-key",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.168.1.1/",
        "http://10.0.0.5/",
        "http://[::1]/",
        "http://printer.local/",
        "ftp://example.com/x",
        "https://user:pw@example.com/",
    ],
)
def test_webhook_ssrf_blocked(url):
    with pytest.raises(ValueError):
        validate_public_http_url(url, resolve_dns=False)


def test_webhook_public_ok_and_empty():
    assert validate_public_http_url("https://8.8.8.8/hook", resolve_dns=False)
    assert validate_public_http_url("") == ""
    assert validate_public_http_url("http://192.168.1.20:8000", allow_private=True)


def test_upload_limit():
    class F:
        def __init__(self, data):
            self.b = io.BytesIO(data)

        async def read(self, n):
            return self.b.read(n)

    assert asyncio.run(read_upload_limited(F(b"a" * 100), 1000)) == b"a" * 100
    with pytest.raises(ValueError):
        asyncio.run(read_upload_limited(F(b"a" * 5000), 1000, chunk_size=512))
