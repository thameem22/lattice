# Lattice

MIT-licensed **durable plan runner**. Plans are generic YAML DAGs of steps. Workers
claim steps and report status; only the next sequenced, correctly fenced report is
applied. Named exclusive leases prevent two workers from holding the same lock.

No Docker required for the API. Python 3.12+ and Postgres 14+.

## Concepts

| Concept | Role |
|---------|------|
| **Plan** | Versioned YAML DAG (`run`, `fork`≤10, `join`, `exclusive`, `call`) |
| **Run** | One execution of a plan |
| **Step** | State machine: `pending → queued → running → succeeded\|failed` |
| **Report** | Accepted only if `seq` is next and `fence_token` matches |
| **Lease** | Named exclusive lock with TTL / reclaim |
| **Replay log** | Append-only engine events for recovery |
| **Transition log** | Append-only step status history (interval index later) |

## Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env

# create DB/user in local Postgres, then:
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Docs: http://localhost:8000/docs

## Tests

```bash
pytest -q
```

Uses in-memory SQLite — no Postgres needed for unit/API tests.

## Example plan

See `examples/plans/sequential.yaml` and `fork_join.yaml`.

Flow:

1. `POST /api/v1/plans` with YAML  
2. `POST /api/v1/runs` with `plan_id`  
3. `POST /api/v1/steps/{id}/claim`  
4. `POST /api/v1/steps/{id}/report` with fence + seq  

## License

MIT — see [LICENSE](LICENSE).
