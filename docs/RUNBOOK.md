# Runbook

Operational notes for running EcoLens as a hosted service. For the variable
inventory see [configuration.md](configuration.md); for the roadmap see the
release plan in the repository root.

## What runs where

| Piece | Where | Notes |
|---|---|---|
| Static frontend + marketing pages | `public/` (served by the API, or Vercel) | Same origin as the API, so CORS is not involved. |
| Engine API (FastAPI) | Container (`Dockerfile`) on Fly.io, Render, Cloud Run, or any host with a container runtime | Holds `data/`, indexes databases, runs the solver. |
| Database files | Volume mounted at `/app/data/databases` | Optional; without it only bundled data is available. |

The serverless path (Vercel, `api/index.py`, 30 s `maxDuration`) exists for
lightweight template calculations only. A full ecoinvent-sized database (about
20,000 processes) does not fit that budget: run it in the container.

## Deploy

1. Build and push the image:

   ```bash
   docker build -t ecolens .
   docker run --rm -p 8000:8000 -v "$PWD/data/databases:/app/data/databases" ecolens
   ```

2. Set the production environment:

   ```
   ECOLENS_ENV=production
   ECOLENS_HOSTED_MODE=1        # already the default on Vercel/Cloud Run/Fly/Render/Heroku,
                                # but set it so a move to another host stays safe
   ECOLENS_CORS_ORIGINS=https://your-domain.example
   ECOLENS_AGENT_PROVIDER=none
   ECOLENS_AGENT_DAILY_LIMIT=500
   ECOLENS_LOG_JSON=1
   SENTRY_DSN=https://...        # optional
   ```

3. Verify:

   ```bash
   curl -fsS https://your-domain.example/api/health   # {"status":"ok"}
   curl -fsS https://your-domain.example/api/ready    # {"status":"ready",...}
   curl -s -o /dev/null -w '%{http_code}\n' -X POST \
     -H 'Content-Type: application/json' -d '{"filename":"x.zip","content_base64":"UEs="}' \
     https://your-domain.example/api/databases/upload   # 403 in hosted mode
   ```

Point the platform's health check at `/api/health` (liveness) and its readiness
check at `/api/ready` (data directory readable, templates and methods load).

## Roll back

The image is the whole application; nothing is stored in it that a rollback can
lose (databases live on the volume).

```bash
# Container host
docker pull <registry>/ecolens:<previous-tag>
docker run ... <registry>/ecolens:<previous-tag>

# Fly.io / Render / Cloud Run
fly deploy --image <registry>/ecolens:<previous-tag>
render deploys rollback <service> <deploy-id>
gcloud run services update-traffic ecolens --to-revisions=<revision>=100
```

A rollback also rolls back the project schema version. A project saved by a
newer release fails to open on an older one with an explicit message
("saved by a newer EcoLens release"), which is expected.

## Read the logs

Access logs are one JSON object per request on the `ecolens.request` logger:

```json
{"request_id":"8f2c...","method":"POST","path":"/api/calculate","status":200,"duration_ms":143.2,"client":"203.0.113.7"}
```

* `docker logs -f <container>` or the host's log viewer.
* Filter errors: `docker logs <container> | grep '"status":5'`.
* Every response carries `X-Request-ID`; send that id when reporting a problem
  and grep for it to find the matching line.
* `ECOLENS_LOG_LEVEL=DEBUG` for a noisy investigation; `ECOLENS_LOG_JSON=0` for
  human-readable lines.

## Rotate the agent's LLM key

1. Issue the new key at the provider.
2. Update the secret (`fly secrets set ECOLENS_AGENT_API_KEY=...`, Render
   dashboard, or Cloud Run secret).
3. Restart or redeploy so the process picks it up.
4. Confirm: `curl -fsS https://your-domain.example/api/agent/status` reports the
   provider, then run one short agent turn.
5. Revoke the old key at the provider.

The key never reaches the browser: the agent runs server-side only.

## Disable the agent

Set `ECOLENS_AGENT_ENABLED=0` and restart. Every `/api/agent/*` route answers 403
with a message naming the switch; calculation, export, and database routes keep
working. To stop LLM spend without losing the deterministic planner, set
`ECOLENS_AGENT_PROVIDER=none` instead (the default).

If the agent is already over budget, `ECOLENS_AGENT_DAILY_LIMIT=0` means
unlimited: prefer raising the limit over removing it.

## Handle abuse

1. The rate limiter answers 429 with `Retry-After`. Counters are per process, so
   with several instances each counts separately: for a global limit, put the
   platform firewall in front (`ECOLENS_TRUST_PROXY=1` so the real client IP is
   used) or install a shared limiter through
   `ecolens.api.limits.set_rate_limiter`.
2. If one address is the problem, block it at the proxy; that is more durable
   than editing application config.
3. If a payload is the problem, lower `ECOLENS_MAX_REQUEST_BODY_MB`,
   `ECOLENS_MAX_DIAGRAM_NODES` or `ECOLENS_MAX_DIAGRAM_EDGES` and redeploy.

## Refresh a database

```bash
# Local or on the volume
python -m ecolens.databases.pack_builder          # rebuild the compact pack
python scripts/db_status.py                       # what is indexed
```

The store indexes an archive the first time it sees it and keeps a SQLite index
next to it. Replace the `.zip` on the volume and restart; the file signature
change triggers a re-index.

## Known failure modes

| Symptom | Cause | Fix |
|---|---|---|
| `/api/ready` 503 with `templates: false` | `ECOLENS_DATA_DIR` wrong, or `data/templates` missing from the image | Check the mount and `ECOLENS_DATA_DIR`. |
| Every write route 403 | Hosted mode is on, which is correct for a public deployment | Run locally for imports; do not disable hosted mode on a shared host. |
| 413 on a request that used to work | Body above `ECOLENS_MAX_REQUEST_BODY_MB` | Raise the cap or send less; a 20k-process archive belongs on the volume, not in a POST. |
| 422 "Diagram has N nodes" | Payload above the diagram cap | Raise `ECOLENS_MAX_DIAGRAM_NODES` if the work is legitimate. |
| 429 on calculations | Rate limit | Raise `ECOLENS_RATE_LIMIT_REQUESTS` or use the shared-store hook. |
| Agent 429 | Daily budget spent | Raise `ECOLENS_AGENT_DAILY_LIMIT`; it resets at 00:00 UTC. |
| Solver slow or timing out | Database too large for the instance | More memory, or run the large study locally (see `paper/results/scale_table.md`). |

## Uptime and alerts

* Point an uptime monitor at `/api/ready` (not just `/api/health`): readiness
  fails when the data directory is unreadable, which liveness alone misses.
* With `SENTRY_DSN` set, unhandled exceptions are reported; keep
  `traces_sample_rate` at 0 unless transaction tracing is wanted.
