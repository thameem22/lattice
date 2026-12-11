# Lattice

MIT-licensed **workflow runner**. Define workflows in YAML using **ten typed activities**.
Workers claim work activities and report status to the API. Query workflow and activity
status at any time.

No Docker for the app. Python 3.12+ and Postgres 14+.

## Ten activity types

| Type | Category | Role |
|------|----------|------|
| `script` | worker | Run a command/script |
| `sleep` | worker | Wait N seconds |
| `test` | worker | Assert a condition |
| `http` | worker | HTTP request with expected status |
| `retry` | control | Retry a child activity |
| `parallel` | control | Run branches concurrently (≤10) |
| `mutex` | control | Exclusive named lock around `then` |
| `sequence` | control | Run children in order |
| `switch` | control | Branch on `input.*` / `vars.*` |
| `set` | control | Merge vars into run context |

Authoring help:

- `GET /api/v1/activity-types` — machine-readable field catalog  
- `GET /api/v1/activity-types/docs` — cheatsheet + markdown  

Definitions live in `app/activities/` and drive YAML validation.

## Example

See `examples/workflows/` (`simple.yaml`, `nightly.yaml`, `kitchen_sink.yaml`).

```bash
POST /api/v1/workflows
POST /api/v1/runs
GET  /api/v1/runs/{id}
GET  /api/v1/runs/{id}/status
GET  /api/v1/runs/{id}/activities?status=queued
GET  /api/v1/activities/{id}
POST /api/v1/activities/{id}/claim   # returns execution payload for workers
POST /api/v1/activities/{id}/report
```

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

## Tests

```bash
pytest -q
```

## License

MIT — see [LICENSE](LICENSE).
