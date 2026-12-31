"""Async control-plane client for the separate Filmtool offline media service.

This client is intentionally not imported by or called from the voice/TDM path.
"""
from __future__ import annotations

import math
import uuid
from urllib.parse import urlsplit
from typing import Any

import httpx


class FilmtoolMediaJobs:
    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not isinstance(base_url, str):
            raise ValueError("Filmtool media service URL is required")
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("Filmtool media service URL must be an absolute HTTP(S) URL without credentials")
        if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("remote Filmtool media service URLs must use HTTPS")
        if not isinstance(token, str) or len(token) < 24:
            raise ValueError("Filmtool media service token must contain at least 24 characters")
        if not isinstance(timeout_seconds, (int, float)) or isinstance(timeout_seconds, bool) or not math.isfinite(timeout_seconds) or not 0.1 <= timeout_seconds <= 60:
            raise ValueError("timeout_seconds must be between 0.1 and 60")
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout_seconds = float(timeout_seconds)
        self.transport = transport

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
            timeout=self.timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.request(method, path, **kwargs)
            response.raise_for_status()
            value = response.json()
            if not isinstance(value, dict):
                raise ValueError("Filmtool media service returned a non-object response")
            return value

    async def submit(
        self,
        job_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "job_type": job_type,
            "payload": payload,
            "max_attempts": max_attempts,
        }
        if idempotency_key is not None:
            body["idempotency_key"] = idempotency_key
        return await self._request("POST", "/v1/jobs", json=body)

    @staticmethod
    def _job_path(job_id: str) -> str:
        try:
            canonical = str(uuid.UUID(job_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("job_id must be a canonical UUID") from exc
        if canonical != job_id:
            raise ValueError("job_id must be a canonical lowercase UUID")
        return f"/v1/jobs/{canonical}"

    async def get(self, job_id: str) -> dict[str, Any]:
        return await self._request("GET", self._job_path(job_id))

    async def cancel(self, job_id: str) -> dict[str, Any]:
        return await self._request("POST", self._job_path(job_id) + "/cancel")
