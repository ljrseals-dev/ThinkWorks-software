"""FastAPI control plane. Media jobs are asynchronous and outside the voice hot path."""
from __future__ import annotations

import hmac
import os
import uuid
from typing import Any, Awaitable, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

from thinkworks.media_jobs import FilmtoolMediaJobs

app = FastAPI(
    title="ThinkWorks Control Plane",
    version="0.2.0",
    description="Tenant, model, node, and asynchronous media-job control. Not on the voice path.",
)


class Health(BaseModel):
    status: str
    version: str


class MediaJobSubmission(BaseModel):
    job_type: Literal["video.inspect", "video.list_frames", "pose.render_sprite_sheet"]
    payload: dict[str, Any]
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)
    max_attempts: int = Field(default=3, ge=1, le=20)


def _authorize_media_control(authorization: str | None = Header(default=None)) -> None:
    expected = os.environ.get("THINKWORKS_MEDIA_CONTROL_TOKEN", "")
    if len(expected) < 24:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="media control authentication is not configured",
        )
    supplied = authorization or ""
    prefix = "Bearer "
    candidate = supplied[len(prefix):] if supplied.startswith(prefix) else ""
    if not hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")


def _filmtool_client() -> FilmtoolMediaJobs:
    base_url = os.environ.get("FILMTOOL_MEDIA_JOBS_URL", "")
    token = os.environ.get("FILMTOOL_MEDIA_JOBS_TOKEN", "")
    if not base_url or len(token) < 24:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Filmtool media service is not configured",
        )
    try:
        return FilmtoolMediaJobs(base_url, token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Filmtool media service configuration is invalid") from exc


async def _forward(operation: Awaitable[dict[str, Any]]) -> dict[str, Any]:
    try:
        return await operation
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code == 404:
            raise HTTPException(status_code=404, detail="media job not found") from exc
        if code == 400:
            raise HTTPException(status_code=422, detail="media job request was rejected") from exc
        raise HTTPException(status_code=502, detail="Filmtool media service returned an error") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Filmtool media service is unavailable") from exc


@app.get("/healthz", response_model=Health)
def healthz() -> Health:
    return Health(status="ok", version="0.2.0")


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "thinkworks",
        "role": "control-plane",
        "docs": "/docs",
        "promise": "p99 end-to-end voice latency ≤ 300 ms",
    }


@app.post("/v1/media-jobs", status_code=status.HTTP_202_ACCEPTED)
async def submit_media_job(
    request: MediaJobSubmission,
    _: None = Depends(_authorize_media_control),
) -> dict[str, Any]:
    client = _filmtool_client()
    return await _forward(client.submit(
        request.job_type,
        request.payload,
        idempotency_key=request.idempotency_key,
        max_attempts=request.max_attempts,
    ))


@app.get("/v1/media-jobs/{job_id}")
async def get_media_job(
    job_id: str,
    _: None = Depends(_authorize_media_control),
) -> dict[str, Any]:
    try:
        canonical_id = str(uuid.UUID(job_id))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="job_id must be a UUID") from exc
    return await _forward(_filmtool_client().get(canonical_id))


@app.post("/v1/media-jobs/{job_id}/cancel")
async def cancel_media_job(
    job_id: str,
    _: None = Depends(_authorize_media_control),
) -> dict[str, Any]:
    try:
        canonical_id = str(uuid.UUID(job_id))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="job_id must be a UUID") from exc
    return await _forward(_filmtool_client().cancel(canonical_id))
