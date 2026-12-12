# Room & Company

A local meeting-room reservation application for a shared office. FastAPI serves the React page and JSON API from the same origin; SQLite stores rooms, reservations, weekly schedules and calendar exceptions. No accounts or external services are involved.

## Setup and start

Requires the configured Python 3.12/uv and Node.js 22/npm toolchains and their offline package cache.

```sh
./setup.sh
./start.sh
```

Open <http://127.0.0.1:8000>. Setup installs the locked dependencies and builds the browser application. Node is used only for building and testing; Uvicorn serves the built application in the foreground.

```sh
HOST=127.0.0.1 PORT=8080 DATA_DIR=/tmp/office-rooms ./start.sh
```

Defaults are `HOST=127.0.0.1`, `PORT=8000`, and `DATA_DIR=./data`. Relative paths are resolved from the project root. Application state, including SQLite's transaction journal, stays under `DATA_DIR`. Stop with Ctrl+C. Restarting preserves the database. To reset, stop the server and delete the selected data directory; the next start initializes from the unchanged [seed](fixtures/seed.json). Do not delete a directory while the server is running.

The page starts with the seed date, **2027-03-15**, so its behavior is reproducible. Search, select a room, enter a title and confirm; use the reservations section to view, reschedule and cancel bookings. Select a Schedule room and Show schedule to see its week. Save exception accepts comma-separated opening times such as `09:00-12:00, 14:00-18:00`; leave Exception opening empty to close that date. Weekly schedule editing and exception deletion are available through the API. Tables scroll horizontally on small screens.

## Contracts and rules

The endpoint, response and error contracts are in the [initial requirements](requirements/initial.md) and [evolution requirements](requirements/evolution.md). The server validates every request, including unknown and repeated fields. JSON bodies require `application/json`; cancellation also accepts an absent body. Errors always use `{"error":{"code","message","field"}}`. Cross-origin changes are rejected with HTTP 403 / `foreign_origin`; unavailable storage returns 503 / `storage_unavailable`; unexpected failures return 500 / `internal_error`. Unknown routes and unsupported methods use the same envelope.

All times are office-local in **America/Lima (UTC−05:00)**, independent of the machine clock. Supported dates span 2000–2099. Times use quarter-hour increments. Bookings occupy half-open intervals `[start,end)`, last 15 minutes to 4 hours, and fit wholly inside the room’s effective opening on that date. Rooms default to 08:00–20:00 every day; configured weekly schedules may contain multiple intervals or closed days. Date exceptions override that weekday, including an empty list for a closure. Opening intervals lie within 06:00–22:00. Touching intervals behave as continuous opening. Availability searches use the 06:00–22:00 window; free intervals are clipped to effective opening hours. Capacity is 1–200; attendees must be positive and fit the selected room. Room names and booking titles are trimmed. Cancelled bookings never block time, and repeating a cancellation changes nothing. Free-interval responses show maximal gaps and may exceed the maximum booking duration.

The UI displays server messages, treats user text as plain text and remains usable after errors. Availability is a snapshot: another request can book a displayed room before confirmation. The server then rejects the booking without changing data; search again for current availability.

## Responsibilities and likely change points

| Location | Responsibility / likely changes |
| --- | --- |
| [app/domain.py](app/domain.py) | Exchange models, calendar/grid validation, interval rules, maximal free gaps |
| [app/opening.py](app/opening.py) | Weekly/exception exchange contracts, opening validation and continuous-opening rules |
| [app/store.py](app/store.py) | SQLite schema, atomic initialization, queries and transaction coordination |
| [app/validation.py](app/validation.py) | Exact request fields, duplicate detection, strict JSON and query parsing |
| [app/api.py](app/api.py) | HTTP routes, error mapping, origin protection, built asset hosting |
| [frontend/src](frontend/src) | React sections, request feedback, styling; English UI text in `en.ts` |
| [scripts/generate_contract.py](scripts/generate_contract.py) | TypeScript exchange types generated from Pydantic schemas |
| [tests](tests) / [frontend/e2e](frontend/e2e) | Domain/API/persistence tests / real browser flows |

After changing exchange models, run `uv run python -m scripts.generate_contract`. Setup and the backend suite detect contract drift. This version initializes the supplied evolution seed only for new databases. Databases created by the previous version are deliberately not migrated: stop the server and reset DATA_DIR before running this version. Existing databases created by this version survive restarts without reseeding.

## Architecture Decisions

**Atomic reservation creation.** Both a process-local mutex and a SQLite `BEGIN IMMEDIATE` transaction could serialize booking decisions in this local application. The transaction is selected because it covers multiple processes as well as threads and rolls back a rejected or failed operation. Each operation owns and closes its connection. Availability checks and inserts share one write transaction; all SQL values are parameterized. Cancellation and registration also serialize their decisions. SQLite waits up to 10 seconds for locks; there are no application retries.

**Shared exchange contract.** Hand-maintained TypeScript interfaces and generated interfaces are both viable at this size. Generation from the existing Pydantic JSON schemas is selected to keep finite statuses, field sets and nullability synchronized without adding a dependency. Only exchange types are generated; domain logic stays in Python. Actual browser tests verify interoperability.

**Opening persistence.** Normalized weekday/interval tables and validated JSON per room/date are both viable. JSON is selected because schedules and exceptions are replaced as complete values and this small local app does not query individual opening intervals in SQL. Separate keyed schedule/exception tables retain room foreign keys and exception uniqueness. The pure opening rules own validation and continuous containment; SQL stays in Store. Schedule changes are tentatively written and checked against active reservations inside the same transaction, so a rejection rolls back every write. Read transactions keep multi-query availability and free-time results consistent.

**Rescheduling.** Creation and rescheduling share capacity, opening containment and overlap validation. A patch merges only supplied fields into the existing reservation and excludes its identity from overlap checks. Its identity, title and status are preserved. Empty patches, nulls and unknown fields are rejected. Cancelled reservations return `reservation_cancelled`; opening changes that would exclude an active reservation return `opening_conflict` (including deleting an exception). Cancelled reservations are ignored by these opening guards.

**UI sections.** Each React section owns its request state and related form/table. The shared hook owns request feedback, and the API helper owns transport. The section functions exceed the 60-line review signal because they include cohesive JSX and its handlers; splitting each form and table would add prop coordination without a separate change responsibility. No section exceeds the TypeScript file-size signal. RoomSchedule owns its independent schedule/exception feedback while sharing the current room list; RescheduleForm owns the editing fields, while Reservations owns row updates. There is no generic repository interface or service framework: SQLite is used directly, while pure rules remain independent of persistence.

## Test and verify

Run setup first so API hosting tests can inspect the built page.

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run pytest
cd frontend
npm run lint
npm run typecheck
npm run format:check
npm test
npm run build
npm run e2e
```

Playwright uses cached Chromium (`PLAYWRIGHT_BROWSERS_PATH` is configured by the supplied environment). Its web-server configuration starts the real built application and browser client in one command with an isolated temporary data directory. Browser tests do not touch the normal data directory.

Engineering checks from the project root:

```sh
bash quality/checks.sh signals
CRITICAL_PATHS='app/store.py' bash quality/checks.sh coverage
UV_OFFLINE=1 npm_config_offline=true bash quality/checks.sh security
bash quality/checks.sh docs
```

Reports default to `/tmp/quality-reports`. In this offline environment vulnerability advisory lookups cannot run; the security command explicitly reports this gap while still checking secrets, lock consistency and generating SBOMs. Run the standard security command without offline flags when advisory services are available. This application is intended for synthetic data and loopback HTTP; there is no authentication or ASVS conformance claim.

See [DELIVERY.md](DELIVERY.md) for requirement evidence, verification results and remaining limitations.
