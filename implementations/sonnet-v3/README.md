# Meeting-room reservations

A small local web application for registering meeting rooms, finding free rooms and booking or
cancelling them. Python 3.12 + FastAPI + SQLite on the backend, TypeScript + React on the frontend.
All times are office-local (`America/Lima`, UTC−05:00, no DST); nothing depends on the machine clock.

## Set up, start, reset

```bash
./setup.sh   # uv sync --locked; npm ci; builds the UI into frontend/dist (offline, non-interactive)
./start.sh   # serves http://127.0.0.1:8000 in the foreground (UI at /, JSON API under /api)
```

| Variable   | Default     | Meaning                                                    |
|------------|-------------|------------------------------------------------------------|
| `HOST`     | `127.0.0.1` | Interface to listen on                                     |
| `PORT`     | `8000`      | Port to listen on                                          |
| `DATA_DIR` | `./data`    | Directory holding every piece of mutable data (created)    |

The SQLite database (`$DATA_DIR/meeting-rooms.sqlite3`) is created from `fixtures/seed.json` when the
directory holds none, and survives restarts. **To reset to the seed, stop the server and delete
`$DATA_DIR`.** A data directory created from an older seed (without schedules and exceptions) is not
migrated: reset it. Reads never modify the database file. Node.js is only used to build the UI.

## Test

```bash
uv run pytest                      # backend: unit, API contract, persistence, concurrency
cd frontend
npm test                           # frontend unit/component tests (Vitest + Testing Library)
npm run e2e                        # end-to-end flows (Playwright; starts ../start.sh on a temp data dir)
```

Static checks: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy .`; in `frontend/`:
`npm run lint`, `npm run typecheck`, `npm run format:check`. Engineering checks:
`bash quality/checks.sh signals|coverage|security|docs`.

## Layout and responsibilities

| Path | Responsibility | Likely reason to change |
|---|---|---|
| `backend/domain.py` | Rooms, reservations, `Slot` (half-open `[start, end)`), weekly schedules and calendar exceptions (`RoomCalendar`), the single definitions of overlap, effective opening, duration, capacity and free intervals | A booking rule changes |
| `backend/validation.py` | Raw query/body input → typed commands (booking, reschedule, search); every `invalid_request` | A field format or limit changes |
| `backend/schedule_validation.py` | Weekly-schedule and exception bodies → opening intervals (`weekly` / `intervals` fields) | Interval rules change |
| `backend/service.py` | Rooms, availability, booking, rescheduling, cancelling: one atomic use case per operation; order of rule checks | A new operation or rule order |
| `backend/schedule_service.py` | Schedules and exceptions; rejects changes that would strand an active reservation (`opening_conflict`) | Schedule rules change |
| `backend/store.py` | SQLite schema, seeding, transactions, SQL (parameterized) | Storage changes |
| `backend/api.py`, `backend/schedule_api.py` | Routes, wire formats, error code → HTTP status map | The HTTP contract changes |
| `backend/app.py` | Assembly, same-origin protection, error shape, static UI | Cross-cutting HTTP behaviour |
| `frontend/src/api.ts` | Typed API client (the exchange contract) | API contract changes |
| `frontend/src/feedback.tsx` | The page's single `status` / `alert` regions and request tracking | Feedback behaviour |
| `frontend/src/*Section.tsx` | The Rooms, Find a room, Reservations (incl. reschedule) and Room schedule (incl. exceptions) parts of the page | UI flows |
| `frontend/src/i18n/en.ts` | All UI text (one file per language) | Wording or a new language |

## Validation rules the code enforces

- Date `YYYY-MM-DD`, a real calendar date in 2000–2099. Time `HH:MM`, 24 h, minutes `00/15/30/45`.
- Reservation: start before end (else `invalid_request` on `end`), 15 min to 4 h, inside the 06:00–22:00 window
  and entirely within the room's effective opening on its date (default 08:00–20:00 every day),
  `attendees` ≥ 1 and ≤ room capacity, `title` 1–120 characters after trimming (stored trimmed).
- Opening intervals (schedules, exceptions): `HH:MM` on 15 minutes within 06:00–22:00, start before end,
  sorted and non-overlapping; touching intervals are allowed and behave as one. A weekly schedule has
  exactly the seven weekdays (`weekly`); an exception date is a valid date (`date`, also in the path).
- Reschedule (`PATCH`): one or more of `room_id`, `date`, `start`, `end`, `attendees`; the result obeys every
  booking rule; cancelled reservations are `reservation_cancelled`.
- Room: id `[a-z0-9]` with single hyphens, 2–32 characters, starting and ending alphanumeric; name 1–80
  characters after trimming; capacity integer 1–200; ids unique.
- Query/body: unknown, repeated, empty or missing parameters/fields and malformed JSON are
  `invalid_request` (422), and take precedence over every other error.
- Errors always have the shape `{"error":{"code","message","field"}}` (see `backend/errors.py` for codes).
  Besides the codes of the requirements: `forbidden_origin` (403), `not_found` (404, unknown route),
  `method_not_allowed` (405), `internal_error` (500). Evolution codes: `opening_conflict` (409),
  `reservation_cancelled` (409), `exception_not_found` (404).

## Architecture Decisions

1. **Boundary parsers instead of Pydantic request models.** The contract needs exact `field` names for
   repeated/unknown/empty query parameters, `null` for malformed bodies, `end` for `start >= end`, and
   `invalid_request` precedence. Pydantic's own 422 shape would need translating anyway, so
   `validation.py` parses raw input directly. Pydantic is used only for response models.
2. **Overlap is decided in Python (`domain.py`), SQL only filters by date.** One owner for "overlaps" and
   "is free", shared by booking, availability and free intervals, at the cost of loading one day's
   reservations (small data). The alternative, an SQL overlap predicate, would duplicate the rule.
3. **Concurrency by `BEGIN IMMEDIATE` transactions** (check-then-insert is serialized across threads and
   processes; busy timeout 10 s) rather than an in-process lock, which would not protect a second
   process. The default rollback journal is used (not WAL) so reads never touch the database file.
4. **Seeding builds `*.building` and renames** it, so an interrupted first start never leaves a partial DB.
5. **Reservation ids** are `r-NNN` from SQLite's `AUTOINCREMENT` sequence: unique and never reused.
6. **Same-origin protection** is middleware: a state-changing request with an `Origin` different from
   `Host`, or `Sec-Fetch-Site: cross-site`, is rejected (403) before anything is read or changed. No CORS
   headers are ever sent. Requests without these headers (scripts, tests) are accepted.
7. **One `status` and one `alert` region for the whole page**, so there is exactly one place that
   announces Loading, empty results, Booked and API errors. Wording of status messages avoids repeating
   titles and room names that already appear in tables.
8. **Plain text inputs for dates and times** (with format hints) instead of `<input type="date|time">`:
   locale-independent, scriptable, and the server remains the single validator; integer-looking numeric
   fields are sent as numbers, anything else verbatim for the server to reject.

9. **A room's effective opening is owned by `RoomCalendar` in `domain.py`** (exception for the date, else
   the weekday of the date; touching intervals merged). Booking, rescheduling, availability, free intervals
   and the `opening_conflict` check all ask it, so "is open" has one definition. The alternative, per-use-case
   SQL over schedule rows, would duplicate it.
10. **Schedules and exceptions are stored as JSON text** (same shape as the seed and the API) in
    `room_schedules` / `room_exceptions`: they are always read and replaced whole and never queried by
    content, so normalised interval rows would only add joins. A room with no row has the default schedule,
    so reads never write and registering a room needs no extra insert.
11. **`opening_conflict` is decided inside the write transaction** by evaluating the proposed calendar
    against the room's active reservations (all dates for a schedule, one date for an exception), so a
    concurrent booking cannot slip past a schedule change. Booking and rescheduling share
    `_check_placement` so they cannot drift apart.
12. **Reschedule is one `PATCH` use case** that overlays the validated fields on the stored reservation and
    re-runs the booking rules, ignoring the reservation's own id in the overlap check.

## Design Decisions

- A `room_id` given in a body or query that is a non-empty string but names no room (even if it could
  never be a valid id) is `room_not_found`; empty or non-string values are `invalid_request`.
- Path parameters are never format-checked: an unknown id is simply `room_not_found` /
  `reservation_not_found` with `field: null`.
- The room-independent slot rules (06:00–22:00 window, duration) run before the room lookup; then the
  room's opening on the date, capacity, conflict.
- Reschedule: a `start`/`end` that is not before the other, once merged with the stored value, is
  `invalid_request` on `end`. Invalid bodies take precedence over `reservation_cancelled` and 404s.
- An exception on `DELETE` that would strand an active reservation (weekly schedule applies again) is
  `opening_conflict`.
- UI: the `Schedule room` selection also targets `Save exception`; the reschedule form starts from the
  current values and the updated row stays in the table even when moved to another date; opening text
  that is not `start-end` pieces is sent to the server as is, which reports it.
- After a successful booking the UI removes that room from the shown results and reloads the shown
  reservations date silently (if it is the booked date).
