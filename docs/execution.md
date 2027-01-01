# Execution boundaries

## Trusted local code

The Python API and CLI execute Python with the current user's privileges. Use reviewed inputs only. The supervisor launches separate workers for cumulative prefixes and the original program. It discards application output, frames worker results, limits memory and children, and terminates on a deadline or cancellation. On Windows it uses Job Objects. Linux requires libseccomp and process resource limits. The test-only `in_process=True` path bypasses supervision.

## Generated programs

The measured model trajectories ran inside a pinned Linux container with an unprivileged user, no network, no host bind mounts, a read-only root, a bounded non-executable temporary filesystem, no capabilities, no privilege escalation, a process limit and CPU and memory limits. The worker image contains no provider interface or evaluation rubric. The host uses bounded JSON and stores geometry bytes without opening a generated B-Rep in the host CAD kernel.

[Image preparation](../tools/build_runner.py) consumes a dedicated Linux Python 3.11 runtime and a dedicated wheel directory. Use a local Docker daemon and run the containment tests on each image. A matching interpreter alone does not reproduce the original image. Docker and the OS kernel remain trusted dependencies. Use a separately administered isolation service for hostile tenants.

The [transport adapters](../eval/providers.py) use host-only HTTPS requests. The [meter](../eval/meter.py) serializes reservations with a database transaction. The complete wire request plus a framing margin must fit the input ceiling. Reservations conservatively charge that full ceiling and the maximum output before sending. Unknown calls retain their reservation. Existing IDs never trigger an automatic resubmission. The [accounting pass](../eval/accounting.py) preserves original charges and records cache discounts separately.

The package includes generic adapter interfaces for OpenAI-compatible services and Ollama. The installed HTTP service does not load a paid provider or read provider keys. CI, website playback and offline aggregation cannot start a paid run.

## Local service

Run `geoassert studio` for replay only or `geoassert studio --enable-mock` for a streamed, parameterized plate example. The mock reads a whole bore diameter from 4 to 20 mm. The raw prompt is never interpreted as Python. The service binds to loopback, validates Host and Origin, accepts only the built-in provider ID and requires a session token for actions. The token is held in memory. It is unrelated to any provider credential.

`POST /api/run` emits server-sent events with a sequence number and run ID. Reconnect with `GET /api/runs/{id}/events?after={seq}`. Duplicate submissions are refused. `POST /api/runs/{id}/cancel` signals the worker supervisor. Only registered geometry is available under `/api/artifacts/{id}/{filename}`. Restarting the service ends the browser session. Local run files are kept in a session-specific temporary location for review.

The static build is served from `/GeoAssert/`. It does not probe a local service or accept keys.
