# Roomline

A local meeting-room reservation app for office staff. FastAPI serves the React/TypeScript production UI and JSON API from the same origin. SQLite stores rooms, reservations, weekly schedules and calendar exceptions; no account or external service is needed.

## Set up and start

Requires Python 3.12+ and Node.js 22.12+ with npm. Use the environment's configured offline Python and npm caches.

```sh
./setup.sh
./start.sh
```

Open **http://127.0.0.1:8000**. Setup creates `.venv`, installs the declared dependencies with pip and `npm ci --offline`, type-checks TypeScript and builds the UI into `dist/`. The server runs in the foreground; stop it with Ctrl+C. Node is only used during the build.

Runtime settings are environment variables:

```sh
HOST=127.0.0.1 PORT=8080 DATA_DIR=./office-data ./start.sh
```

`HOST` defaults to `127.0.0.1`, `PORT` to `8000`, and `DATA_DIR` to `./data` relative to the calling directory. The server creates the data directory as needed. All persistent runtime state is in `DATA_DIR/rooms.sqlite3` and SQLite's temporary journal files in that directory. Back up that directory while the server is stopped.

## Use and reset

- Register a room with a unique lowercase ID, name and capacity. Rooms cannot be edited or deleted.
- Enter a date, interval and attendee count in **Find a room**, then choose **Book**, enter a title and choose **Confirm booking**.
- Choose a **Reservations date** and **Show reservations** to inspect, cancel or reschedule meetings. **Reschedule** opens the new date/start/end form; after success, the table switches to the new date. Cancelled records remain visible but stop blocking the room.
- Select **Schedule room** and **Show schedule** to see all seven weekdays and saved calendar exceptions. Set **Exception date** and **Exception opening**, then **Save exception**. Use comma-separated intervals such as `09:00-12:00, 14:00-18:00`; empty opening closes the room on that date. Saving again replaces that date’s exception.
- Weekly schedules are edited through `PUT /api/rooms/{room_id}/schedule`; exception deletion uses `DELETE /api/rooms/{room_id}/exceptions/{date}`. These changes are rejected if they would leave an active meeting outside effective opening hours.

All meetings use office wall time in **America/Lima (UTC−05:00)**. Rooms default to 08:00–20:00 every day. A configured weekly schedule can provide multiple intervals or close a weekday; a calendar exception overrides that schedule on one date. Opening intervals must be sorted, non-overlapping and within 06:00–22:00; touching intervals behave as one continuous opening. Meetings must fit the effective opening, use 15-minute increments and last from 15 minutes to 4 hours. Availability searches accept the 06:00–22:00 window and return only rooms open for the entire requested interval. End times are exclusive, so adjacent meetings are allowed. The UI initially shows **2027-03-15**, the main sample date, independently of the machine's clock. Native date/time controls may display in the browser's locale; API values are always ISO dates and 24-hour `HH:MM` times.

On first start, the app imports the unchanged `fixtures/seed.json`. Restarting preserves changes. Data directories from the previous seed are not reseeded or migrated to the evolution seed; reset them to load the new schedules and exceptions. To reset, stop the server, delete the configured data directory, and start again. For the default directory, from the project root:

```sh
rm -rf ./data
./start.sh
```

## Test and build

```sh
npm run build
npm test
```

`npm test` runs pytest's API and real-browser integration tests. Tests create isolated temporary databases and start their own local production server using `start.sh`; they do not touch your application data. Chromium must already be installed for Playwright. The tests automatically use `/home/runner/cache/ms-playwright` when present; elsewhere, point `PLAYWRIGHT_BROWSERS_PATH` at an existing compatible installation. No browser download occurs during setup or tests.

Run just the API tests without Chromium:

```sh
.venv/bin/python -m pytest tests/test_api.py tests/test_evolution.py -q
```

## Implementation

`backend/app.py` contains the API, request validation and SQLite operations. Mutations use `BEGIN IMMEDIATE`, keeping capacity/opening/overlap checks and writes in one transaction even across server workers. Schedule and exception changes check active reservations before committing; failures roll back the entire change. Rescheduling excludes the meeting itself from overlap checks and preserves its ID, title and status. Reads issue no data-changing statements. Reservation IDs are server-generated, checked for uniqueness and retained with cancelled reservations.

`frontend/main.tsx` contains the single-page UI; `frontend/styles.css` provides the responsive layout and visible keyboard focus. Forms use explicit labels, tables have accessible captions, pending requests use a status region, and server messages appear in an alert region. A booking uses the search values that produced its result, even if the search form is subsequently changed.

The API implements the endpoints and exact JSON shapes in `requirements/initial.md` and `requirements/evolution.md`, including effective availability, maximal free intervals, schedule/exception management and partial reservation updates. Example:

```sh
curl 'http://127.0.0.1:8000/api/availability?date=2027-03-15&start=10:00&end=10:30&attendees=4'
```

Request validation rejects missing, unknown, duplicate and malformed fields or query parameters. Error bodies contain `error.code`, `error.message` and `error.field`. Cancelled reservations remain visible, and repeating a cancellation succeeds.

The evolution API adds:

| Method | Path | Body |
|---|---|---|
| GET / PUT | `/api/rooms/{room_id}/schedule` | PUT: `{"weekly":{"monday":[{"start":"08:00","end":"20:00"}],…}}` with all seven weekdays |
| GET | `/api/rooms/{room_id}/exceptions` | — |
| PUT / DELETE | `/api/rooms/{room_id}/exceptions/{date}` | PUT: `{"intervals":[{"start":"09:00","end":"12:00"}]}`; `[]` closes the date |
| PATCH | `/api/reservations/{reservation_id}` | One or more of `room_id`, `date`, `start`, `end`, `attendees` |

The additional conflict codes are `opening_conflict` and `reservation_cancelled` (409); deleting an unknown exception returns `exception_not_found` (404). Every error keeps the existing JSON envelope. Browser tests cover keyboard registration, finding/booking/cancellation, schedule display, exception saving and errors, rescheduling across dates, loading feedback and a mobile layout. API tests also cover strict validation, touching/gapped openings, rollback, restart persistence, read-only requests and concurrent writes.
