# Roomwise

A local meeting-room reservation application built with FastAPI, SQLite, React and TypeScript. The Python server serves both the JSON API under `/api` and the compiled browser UI at `/`.

## Set up and start

Requires Python 3.12, uv, Node.js 22 and npm. In the supplied environment, package managers use the configured offline cache.

```bash
./setup.sh
./start.sh
```

Open http://127.0.0.1:8000. Setup installs the locked Python and npm dependencies and builds the frontend. Start runs the built application in the foreground; Node.js is not used at runtime.

To customize the listener and storage:

```bash
HOST=127.0.0.1 PORT=8080 DATA_DIR=/absolute/path/to/room-data ./start.sh
```

Defaults are `HOST=127.0.0.1`, `PORT=8000`, and `DATA_DIR=./data`. Relative storage paths resolve from the project root. SQLite and its transaction files live in `DATA_DIR`, which is created on startup. A new database imports `fixtures/seed.json` once. Existing data survives restarts; reads do not write data. Stop with Ctrl+C.

## Use and reset

The page supports room registration, availability searches, booking, cancellation, rescheduling, weekly schedule viewing, and calendar exception management. Start with **2027-03-15** to explore the seeded schedule. Dates and times are office-local in **America/Lima (UTC−05:00)**; the application never uses the machine's current date to decide whether a booking is allowed. Rooms default to 08:00–20:00 every day. Each room may instead have weekly hours with breaks or closed weekdays, overridden by date-specific exceptions. Opening intervals may run from 06:00 to 22:00. Availability and booking use the effective hours for the selected room and date. Bookings last 15 minutes to four hours, on quarter-hour boundaries. Adjacent bookings are allowed, cancelled bookings release their time, and room capacity is enforced.

Stop the server and delete the configured data directory to reset. For the default directory:

```bash
rm -rf ./data
./start.sh
```

This permanently discards local changes and restores the supplied seed on next startup. Data directories from the previous release are not migrated: reset them before using this release so the new schedules and exceptions are imported. The seed file is never modified.

## Schedules, exceptions and rescheduling

Choose **Schedule room** and **Show schedule** to see all seven weekdays and the room’s date exceptions. Under **Exceptions**, enter a date and opening intervals such as `09:00-12:00, 14:00-18:00`; an empty **Exception opening** closes the room for that date. **Save exception** creates or replaces the date override. **Remove** restores weekly hours, provided that doing so leaves active reservations within opening hours.

In **Reservations**, use the row’s **Reschedule** button to change its date and times. On success the table switches to the new date and shows the updated reservation. Failed changes keep the form open and show the server’s message. Cancelled reservations cannot be rescheduled.

Weekly schedule updates are available through `PUT /api/rooms/{room_id}/schedule`, with a JSON body containing `weekly` and all seven lowercase weekday keys (`monday` through `sunday`). Each value is an ordered list of `{ "start": "HH:MM", "end": "HH:MM" }` intervals, or `[]` for closed. Touching intervals work as one continuous opening. The browser displays weekly hours; it edits date exceptions. API endpoints also support listing exceptions (`GET /api/rooms/{room_id}/exceptions`), saving them (`PUT /api/rooms/{room_id}/exceptions/{date}` with `{ "intervals": [...] }`), deleting them (`DELETE` on the same path), and rescheduling (`PATCH /api/reservations/{id}` with one or more of `room_id`, `date`, `start`, `end`, `attendees`).

Schedule and exception changes return `409 opening_conflict` if an active reservation would fall outside the resulting opening hours. Booking, rescheduling, and opening changes run in SQLite write transactions, so competing changes preserve these rules. Cancelled reservations do not block opening changes or availability.

The seed demonstrates Atacama’s closed weekends, Titicaca’s split weekdays and touching exception on **2027-03-19**, and Andes’ closure on **2027-03-17**.

## Verification

Build before running backend tests, since they also verify the built UI:

```bash
./setup.sh
uv run pytest --cov=backend --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
uv run mypy backend tests
uv run radon cc -s .
cd frontend
npm run build
npm test
npm run coverage
npm run lint
npm run typecheck
npm run format:check
npm run measure
PLAYWRIGHT_BROWSERS_PATH=/home/runner/cache/ms-playwright npm run e2e
```

The Playwright command uses Chromium from the supplied local browser cache. Elsewhere, point `PLAYWRIGHT_BROWSERS_PATH` to a compatible installed Playwright browser. Browser tests start their own Python server and isolated temporary database in the same command, then clean them up; they do not use your application data. Tests cover the original and evolution API contracts, strict errors, effective opening hours, atomic rejection and concurrency, restart/reset behavior, keyboard booking/rescheduling flows, exception management, and mobile overflow.

## Design

`backend/validation.py` validates exact fields, JSON types and local dates/times before business rules. `backend/opening.py` merges touching openings, tests containment and subtracts reservations to calculate free intervals. `backend/store.py` owns SQLite operations, schedule/exception resolution, initialization and persistence. Booking, rescheduling and opening-change checks and writes share a `BEGIN IMMEDIATE` transaction so competing requests cannot double-book a room or close it over an active reservation. Conflicting opening changes roll back their tentative writes. Reservation IDs are server-generated UUIDs; reservations are retained after cancellation. `backend/main.py` exposes the API and static build. `frontend/src` contains the one-page UI and same-origin API client.

The application is deliberately local and has no login or external service dependencies. It is intended for the synthetic office workflow described in `requirements/initial.md` and `requirements/evolution.md`.
