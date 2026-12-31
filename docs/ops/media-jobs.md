# Offline media job control plane

ThinkWorks exposes a small authenticated control-plane façade for long-running
Filmtool media jobs. This integration is deliberately separate from the
real-time voice path and does not use the TDM pacer, ASR stages, or voice slot
calendar.

## Configuration

Set these environment variables on the ThinkWorks control-plane process:

- `FILMTOOL_MEDIA_JOBS_URL`: Filmtool queue URL, e.g.
  `http://127.0.0.1:8765` for a same-host deployment or an HTTPS URL behind a
  trusted TLS proxy.
- `FILMTOOL_MEDIA_JOBS_TOKEN`: the same high-entropy bearer token configured
  as `FILMTOOL_JOBS_TOKEN` on Filmtool.
- `THINKWORKS_MEDIA_CONTROL_TOKEN`: a separate high-entropy bearer token
  required by ThinkWorks callers.

Never commit tokens to source control. Remote Filmtool URLs must use HTTPS.
For a same-host deployment, keep the Filmtool API bound to loopback.

## Routes

All routes below require
`Authorization: Bearer $THINKWORKS_MEDIA_CONTROL_TOKEN`.

- `POST /v1/media-jobs`: submit one of the explicit job types
  `video.inspect`, `video.list_frames`, or `pose.render_sprite_sheet`.
- `GET /v1/media-jobs/{job_id}`: query durable job state/result.
- `POST /v1/media-jobs/{job_id}/cancel`: cancel queued work or request
  cooperative cancellation.

ThinkWorks forwards the request to Filmtool's authenticated `/v1/jobs`
service. Filmtool owns durable state, worker leases, retries, and event history.
The control plane maps downstream failures to bounded HTTP errors and does not
expose upstream credentials.

## Isolation and limits

- These endpoints are asynchronous control-plane operations only.
- No route is invoked from the TDM voice scheduler or its stage callbacks.
- Filmtool workers must be separately deployed and explicitly configured with
  local input/output roots.
- Media paths and artifacts remain local to the Filmtool worker host; the
  control plane does not upload, download, or proxy media bytes.
- The service is not a distributed scheduler or multi-tenant authorization
  system. Deploy behind the organization's existing identity-aware gateway
  before exposing it to multiple tenants.
