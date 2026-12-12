# Meeting-room reservations

A small local web application for registering meeting rooms, finding free rooms and booking or
cancelling them. Backend: Python 3.12 + FastAPI + SQLite. Frontend: TypeScript + React (built with
Vite; Node.js is only needed to build, never to serve). All times are local office time
(`America/Lima`).

## Set up

```sh
./setup.sh
```

Installs the Python (uv) and npm dependencies from the offline package cache and builds the
frontend into `frontend/dist`. It is non-interactive.

## Start

```sh
./start.sh
```

Serves the UI at `/` and the JSON API under `/api` on `http://$HOST:$PORT`
(defaults `127.0.0.1` and `8000`). All mutable data lives in `$DATA_DIR` (default `./data`,
created if missing) as one SQLite file. When the directory holds no database it is initialised
from `fixtures/seed.json`.

## Reset

Stop the server and delete the data directory (`rm -rf ./data`, or whatever `$DATA_DIR` is). The
next start re-creates it from the seed. A data directory created by an earlier version (before
room schedules existed) is not migrated; reset it.

## Opening hours

Rooms are open `08:00–20:00` every day unless they have a weekly schedule
(`GET`/`PUT /api/rooms/{id}/schedule`). Calendar exceptions for single dates
(`GET /api/rooms/{id}/exceptions`, `PUT`/`DELETE /api/rooms/{id}/exceptions/{date}`) override the
weekly schedule. Reservations can be rescheduled with `PATCH /api/reservations/{id}`.

## Test and check

```sh
# backend
uv run pytest --cov=app
uv run ruff check . && uv run ruff format --check .
uv run mypy .

# frontend (run inside frontend/)
npm test                # Vitest unit/component tests
npm run coverage
npm run lint && npm run typecheck && npm run format:check
npm run e2e             # Playwright; needs ./setup.sh first, starts its own server and data dir
```

## Layout

- `app/` – FastAPI application (`api.py` routes, `validation.py` input parsing, `service.py`
  business rules and SQL, `opening.py` effective opening hours, `db.py` schema/seeding,
  `errors.py` error envelope, `main.py` factory).
- `tests/` – backend tests (pytest, in-process client, temporary data directories).
- `frontend/` – React UI (`src/`), unit tests next to the sources, Playwright test in `e2e/`.
- `fixtures/seed.json` – seed data (never modified).
