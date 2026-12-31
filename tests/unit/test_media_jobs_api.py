import httpx
import pytest

from thinkworks.control import app as control


class StubMediaJobs:
    async def submit(self, job_type, payload, **kwargs):
        return {"id": "123e4567-e89b-12d3-a456-426614174000", "job_type": job_type, "payload": payload, "status": "queued"}

    async def get(self, job_id):
        return {"id": job_id, "status": "running"}

    async def cancel(self, job_id):
        return {"id": job_id, "status": "cancelled"}


@pytest.mark.asyncio
async def test_media_job_routes_require_control_token(monkeypatch):
    monkeypatch.setenv("THINKWORKS_MEDIA_CONTROL_TOKEN", "t" * 32)
    monkeypatch.setattr(control, "_filmtool_client", StubMediaJobs)
    transport = httpx.ASGITransport(app=control.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        denied = await client.post("/v1/media-jobs", json={
            "job_type": "video.inspect", "payload": {"path": "/media/a.mp4"}
        })
        assert denied.status_code == 401
        accepted = await client.post(
            "/v1/media-jobs",
            headers={"Authorization": "Bearer " + "t" * 32},
            json={"job_type": "video.inspect", "payload": {"path": "/media/a.mp4"}},
        )
        assert accepted.status_code == 202
        assert accepted.json()["id"] == "123e4567-e89b-12d3-a456-426614174000"


@pytest.mark.asyncio
async def test_media_job_status_and_cancel_routes(monkeypatch):
    monkeypatch.setenv("THINKWORKS_MEDIA_CONTROL_TOKEN", "t" * 32)
    monkeypatch.setattr(control, "_filmtool_client", StubMediaJobs)
    transport = httpx.ASGITransport(app=control.app)
    headers = {"Authorization": "Bearer " + "t" * 32}
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        status = await client.get("/v1/media-jobs/123e4567-e89b-12d3-a456-426614174000", headers=headers)
        cancelled = await client.post("/v1/media-jobs/123e4567-e89b-12d3-a456-426614174000/cancel", headers=headers)
        assert status.json()["status"] == "running"
        assert cancelled.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_media_control_requires_configured_secret(monkeypatch):
    monkeypatch.delenv("THINKWORKS_MEDIA_CONTROL_TOKEN", raising=False)
    transport = httpx.ASGITransport(app=control.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/v1/media-jobs/123e4567-e89b-12d3-a456-426614174000")
        assert response.status_code == 503
