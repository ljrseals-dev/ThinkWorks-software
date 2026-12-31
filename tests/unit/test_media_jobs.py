import httpx
import pytest

from thinkworks.media_jobs import FilmtoolMediaJobs


@pytest.mark.asyncio
async def test_submit_uses_bearer_auth_and_control_plane_route():
    observed = {}

    async def handler(request):
        observed["path"] = request.url.path
        observed["auth"] = request.headers["authorization"]
        observed["body"] = request.read()
        return httpx.Response(202, json={"id": "123e4567-e89b-12d3-a456-426614174000", "status": "queued"})

    client = FilmtoolMediaJobs(
        "http://127.0.0.1:8765",
        "x" * 32,
        transport=httpx.MockTransport(handler),
    )
    result = await client.submit("video.inspect", {"path": "/media/demo.mp4"})
    assert result["id"] == "123e4567-e89b-12d3-a456-426614174000"
    assert observed["path"] == "/v1/jobs"
    assert observed["auth"] == "Bearer " + "x" * 32
    assert b"video.inspect" in observed["body"]


@pytest.mark.asyncio
async def test_get_and_cancel_use_job_routes():
    paths = []

    async def handler(request):
        paths.append((request.method, request.url.path))
        return httpx.Response(200, json={"id": "123e4567-e89b-12d3-a456-426614174000", "status": "running"})

    client = FilmtoolMediaJobs("http://localhost:8765", "y" * 32, transport=httpx.MockTransport(handler))
    await client.get("123e4567-e89b-12d3-a456-426614174000")
    await client.cancel("123e4567-e89b-12d3-a456-426614174000")
    assert paths == [("GET", "/v1/jobs/123e4567-e89b-12d3-a456-426614174000"), ("POST", "/v1/jobs/123e4567-e89b-12d3-a456-426614174000/cancel")]


def test_remote_plain_http_is_rejected():
    with pytest.raises(ValueError, match="HTTPS"):
        FilmtoolMediaJobs("http://media.example.com", "z" * 32)
