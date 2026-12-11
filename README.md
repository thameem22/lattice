# Lattice

MIT-licensed **workflow runner**. Define workflows in YAML with typed activities.
Workers claim work activities and report status back to the API. Query workflow
and activity status at any time.

No Docker for the app. Python 3.12+ and Postgres 14+.

## Activity types

| Type | Role |
|------|------|
| `script` | Run a command (worker executes, reports outcome) |
| `sleep` | Wait N seconds |
| `test` | Assert a condition |
| `retry` | Re-run a child activity up to `max_attempts` |
| `parallel` | Run branches concurrently (max 10), then continue |
| `mutex` | Hold a named lock while `then` runs |
| `sequence` | Run `children` in order |

Control types (`parallel`, `mutex`, `retry`, `sequence`) are advanced by the engine.
Worker types (`script`, `sleep`, `test`) are claimed and reported by workers.

## Example

See `examples/workflows/nightly.yaml` and `simple.yaml`.

```bash
POST /api/v1/workflows          # register YAML
POST /api/v1/runs               # start a run
GET  /api/v1/runs/{id}          # run + activities
GET  /api/v1/runs/{id}/status   # progress counts
GET  /api/v1/runs/{id}/activities?status=queued
GET  /api/v1/activities/{id}
POST /api/v1/activities/{id}/claim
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

Uses in-memory SQLite (no Postgres required for unit tests).

## License

MIT — see [LICENSE](LICENSE).
