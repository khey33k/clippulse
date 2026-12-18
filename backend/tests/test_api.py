"""Tests d'intégration de l'API (pas de ffmpeg/yt-dlp requis)."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("cv2", reason="main.py importe tout le pipeline vidéo (OpenCV...)")

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402


@pytest.fixture()
def client():
    return TestClient(main.app)


def test_secrets_are_not_served_via_media(client):
    cookie_path = main.STORAGE_DIR / "youtube_cookies.txt"
    created_cookie = not cookie_path.exists()
    probe_path = main.STORAGE_DIR / "_test_probe_secret.txt"
    if created_cookie:
        cookie_path.write_text("secret" * 20, encoding="utf-8")
    probe_path.write_text("probe-secret", encoding="utf-8")
    try:
        for path in (
            "/media/youtube_cookies.txt",
            "/media/_test_probe_secret.txt",
            "/media/publish_config.json",
            "/media/clips_index.json",
            "/media/../youtube_cookies.txt",
        ):
            assert client.get(path).status_code == 404, path
    finally:
        probe_path.unlink(missing_ok=True)
        if created_cookie:
            cookie_path.unlink(missing_ok=True)


def test_ai_key_env_injection_rejected(client, monkeypatch):
    monkeypatch.delenv("CLIPPULSE_API_TOKEN", raising=False)
    r = client.post(
        "/api/config/ai-key",
        json={"provider": "gemini", "api_key": "abc\nCLIPPULSE_API_TOKEN="},
    )
    assert r.status_code == 400
    assert "CLIPPULSE_API_TOKEN" not in os.environ


def test_job_rejects_option_injection(client):
    r = client.post("/api/jobs", json={"youtube_url": "--exec=id https://youtu.be/dQw4w9WgXcQ"})
    assert r.status_code == 422


def test_webhook_private_target_rejected(client):
    r = client.post("/api/publish/config", json={"webhook_url": "http://169.254.169.254/"})
    assert r.status_code == 400


def test_api_token_enforced_when_configured(client, monkeypatch):
    monkeypatch.setenv("CLIPPULSE_API_TOKEN", "s3cret")
    assert client.get("/api/health").status_code == 200  # santé publique
    assert client.get("/api/clips").status_code == 401
    assert client.get("/api/clips", headers={"X-API-Key": "bad"}).status_code == 401
    assert client.get("/api/clips", headers={"X-API-Key": "s3cret"}).status_code == 200
    # préflight CORS jamais bloqué
    pre = client.options(
        "/api/clips",
        headers={"Origin": "http://x", "Access-Control-Request-Method": "GET"},
    )
    assert pre.status_code != 401


def test_no_token_means_open_local_mode(client, monkeypatch):
    monkeypatch.delenv("CLIPPULSE_API_TOKEN", raising=False)
    assert client.get("/api/clips").status_code == 200


def test_config_router_read_endpoints(client, monkeypatch):
    monkeypatch.delenv("CLIPPULSE_API_TOKEN", raising=False)
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert "ai_provider" in body
    assert "ffmpeg" in body
    assert "yt_dlp" in body
    assert body["version"] == "3.0.0"

    net = client.get("/api/network/info")
    assert net.status_code == 200
    assert "lan_ip" in net.json()

    stats = client.get("/api/storage/stats")
    assert stats.status_code == 200
    assert "total_app_mb" in stats.json()
    assert "disk_free_gb" in stats.json()


def test_assets_router_endpoints_and_validation(client, monkeypatch):
    monkeypatch.delenv("CLIPPULSE_API_TOKEN", raising=False)
    assert client.get("/api/music/custom").status_code == 200
    assert client.delete("/api/music/custom/invalid_preset").status_code == 400
    assert client.get("/api/retention/status").status_code == 200
    assert client.get("/api/assets/core-audio").status_code == 200


def test_jobs_router_ideas_trends_and_404(client, monkeypatch):
    monkeypatch.delenv("CLIPPULSE_API_TOKEN", raising=False)
    assert client.get("/api/morale/ideas").status_code == 200
    assert client.get("/api/story/ideas").status_code == 200
    assert client.get("/api/trends").status_code == 200
    assert client.get("/api/jobs/nonexistent-job-id").status_code == 404


def test_clips_router_validation_and_404(client, monkeypatch):
    monkeypatch.delenv("CLIPPULSE_API_TOKEN", raising=False)
    assert client.get("/api/clips").status_code == 200
    # Invalid clip_id rejected before touching filesystem
    assert client.get("/api/clips/bad!id/subtitles").status_code == 400
    assert client.get("/api/clips/bad!id/download").status_code == 400
    assert client.delete("/api/clips/bad!id").status_code == 400
    # Valid-format nonexistent clip returns 404
    assert client.get("/api/clips/clip-missing999/download").status_code == 404
    assert client.post(
        "/api/clips/clip-missing999/edit",
        json={"title": "Test", "hook_text": "HOOK TEST", "rerender_video": False},
    ).status_code == 404


def test_schedule_router_read_and_404(client, monkeypatch):
    monkeypatch.delenv("CLIPPULSE_API_TOKEN", raising=False)
    sched = client.get("/api/schedule")
    assert sched.status_code == 200
    data = sched.json()
    assert "items" in data and "upcoming_peaks" in data and "config" in data

    cfg = client.get("/api/publish/config")
    assert cfg.status_code == 200
    assert "timezone" in cfg.json()

    assert client.patch("/api/schedule/sched-missing999", json={"caption_text": "x"}).status_code == 404
    assert client.post("/api/schedule/sched-missing999/publish-now").status_code == 404


def test_api_token_401_includes_cors_header(client, monkeypatch):
    monkeypatch.setenv("CLIPPULSE_API_TOKEN", "secret-cors-token")
    res = client.get("/api/clips", headers={"Origin": "https://clippulse54.lovable.app"})
    assert res.status_code == 401
    assert res.headers.get("access-control-allow-origin") in (
        "*",
        "https://clippulse54.lovable.app",
    )
