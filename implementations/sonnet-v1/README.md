# Meeting-room reservations

A small local web app to register meeting rooms, find free rooms, and book, reschedule or cancel reservations.
Rooms can have weekly opening schedules and per-date calendar exceptions (default: 08:00-20:00 every day).
Backend: Python + FastAPI + SQLite. Frontend: TypeScript + React (built with Vite, served by FastAPI;
Node is only needed to build).

All times are office-local (`America/Lima`); the application never reads the machine clock.

## Set up

```bash
./setup.sh
```

Creates `.venv`, installs the Python packages from `requirements-dev.txt` and the npm packages from
`frontend/package-lock.json` (offline, from the configured package caches) and builds the UI into
`frontend/dist`.

## Start

```bash
./start.sh                       # http://127.0.0.1:8000
HOST=127.0.0.1 PORT=9000 DATA_DIR=/path/to/data ./start.sh
```

`HOST` (default `127.0.0.1`), `PORT` (default `8000`) and `DATA_DIR` (default `./data`) are optional.
The UI is served at `/`, the JSON API under `/api`.

## Data and reset

All mutable data lives in a SQLite file inside `$DATA_DIR` (`meeting-rooms.sqlite3`). When the directory has
no database, it is created from `fixtures/seed.json`. Data survives restarts. To reset to the seed, stop the
app, delete the data directory (`rm -rf data`) and start again. A data directory created from an older seed
(before schedules/exceptions existed) is not migrated; reset it.

## Test

```bash
.venv/bin/python -m pytest          # API tests (backend/tests) + browser tests (e2e, Playwright/Chromium)
(cd frontend && npm test)           # component tests (Vitest)
(cd frontend && npm run build)      # type-check + production build
```

The browser tests launch `start.sh` on a free port with a temporary data directory.

## Layout

- `backend/app` — `rules.py` (validation, opening-hours and domain rules), `db.py` (SQLite), `main.py` (routes).
- `frontend/src` — React UI (`App.tsx`, `api.ts`).
- `fixtures/seed.json` — seed data (do not modify).
