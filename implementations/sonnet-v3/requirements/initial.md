# Meeting-room reservations — initial requirements

Build a small local web application that a company's office staff use to register meeting rooms, find free rooms and book or cancel them. Data is synthetic. There are no users, logins, permissions, tenants, payments, notifications or external services.

## Domain rules

- **Time.** All dates and times are local to the office in `America/Lima` (UTC−05:00, no daylight saving time). Dates are ISO `YYYY-MM-DD` (years 2000–2099). Times are `HH:MM`, 24-hour, with minutes `00`, `15`, `30` or `45`. A reservation lies within a single date. Behavior never depends on the current date or time of the machine.
- **Intervals are half-open.** A reservation from `start` to `end` occupies `[start, end)`. A reservation ending at `10:00` and another starting at `10:00` in the same room do not overlap.
- **Opening hours.** Every room is bookable from `08:00` to `20:00` every day of the week. A reservation must start at or after the opening time and end at or before the closing time.
- **Duration.** At least 15 minutes and at most 4 hours.
- **Rooms.** A room has an `id` (lowercase letters, digits and single hyphens, 2–32 characters, starting and ending with a letter or digit, for example `andes-2`), a `name` (1–80 characters after trimming surrounding whitespace; stored trimmed) and a `capacity` (integer 1–200). Room ids are unique. Rooms cannot be deleted or edited.
- **Reservations.** A reservation has a server-assigned `id` (string, unique, never reused), `room_id`, `date`, `start`, `end`, `title` (1–120 characters after trimming; stored trimmed), `attendees` (integer ≥ 1) and `status` (`active` or `cancelled`). New reservations are `active`.
- **Capacity.** `attendees` must not exceed the room capacity.
- **No overlap.** Two `active` reservations of the same room never overlap. Cancelled reservations do not block anything.
- **Cancellation.** Cancelling sets the status to `cancelled`. Cancelling an already cancelled reservation succeeds and changes nothing.

## HTTP API

Serve the browser UI at `/` and a JSON API under `/api` from the same origin. Request and response bodies are JSON (`application/json`). Field sets below are exact; field order is irrelevant. Unknown request body fields are invalid.

| Request | Success |
|---|---|
| `GET /api/rooms` | `200 {"rooms":[Room, …]}` sorted by `id` |
| `GET /api/rooms/{room_id}` | `200 Room` |
| `POST /api/rooms` body `{"id","name","capacity"}` | `201 Room` |
| `GET /api/availability?date=D&start=S&end=E&attendees=N` | `200 {"date","start","end","attendees","rooms":[Room, …]}` — all rooms with `capacity ≥ N` that have no `active` reservation overlapping `[S, E)` on `D`, sorted by `id`. All four parameters are required. The interval must satisfy the opening-hours and duration rules. |
| `GET /api/rooms/{room_id}/free-intervals?date=D` | `200 {"room_id","date","intervals":[{"start","end"}, …]}` — the maximal free intervals of that room within opening hours on `D`, in chronological order. Adjacent free time is merged. A fully booked day returns `[]`. |
| `GET /api/reservations?date=D` | `200 {"reservations":[Reservation, …]}` — all reservations on `D` (both statuses), sorted by `room_id`, then `start`, then `id`. `date` is required. Optional `room_id` limits the list to one existing room. |
| `GET /api/reservations/{reservation_id}` | `200 Reservation` |
| `POST /api/reservations` body `{"room_id","date","start","end","title","attendees"}` | `201 Reservation` |
| `POST /api/reservations/{reservation_id}/cancel` (no body or `{}`) | `200 Reservation` |

`Room` is `{"id","name","capacity"}`. `Reservation` is `{"id","room_id","date","start","end","title","attendees","status"}`.

### Errors

Every error response uses its status code and the body `{"error":{"code","message","field"}}`. `message` is a non-empty English sentence for people. `field` names the offending request field or query parameter, or is `null` when no single field applies. Codes are stable identifiers; clients must not depend on messages.

| Situation | Status | `code` | `field` |
|---|---:|---|---|
| Missing, malformed, out-of-range, unknown, repeated or empty parameter or body field; malformed JSON; `start` not before `end` | 422 | `invalid_request` | the field or parameter (`end` when `start` is not before `end`; `null` for a malformed body) |
| Interval outside opening hours or duration rules | 422 | `outside_opening_hours` | `start` or `end` (either is acceptable) |
| `attendees` above room capacity | 422 | `capacity_exceeded` | `attendees` |
| Room id already registered | 409 | `room_exists` | `id` |
| Overlap with an `active` reservation of the same room | 409 | `reservation_conflict` | `null` |
| Unknown room in a path, query or body | 404 | `room_not_found` | `room_id` (or `null` for a path parameter) |
| Unknown reservation | 404 | `reservation_not_found` | `null` |

When several problems exist, reporting any one applicable error is sufficient, except that request validation (`invalid_request`) precedes the other codes. A rejected request changes nothing.

## Browser UI

One page, usable with the keyboard alone, in English. Use visible labels exactly as written (case-sensitive) so they are the accessible names.

- **Rooms.** A table of rooms showing id, name and capacity. A form with fields `Room ID`, `Name`, `Capacity` and a button `Register room`. After success, the room appears in the table.
- **Find a room.** Fields `Date`, `Start time`, `End time`, `Attendees` and a button `Find rooms`. Results are rows of a table, one per available room, each with a button `Book` whose accessible name includes the room name (for example `Book Andes`). Choosing `Book` reveals a `Title` field and a `Confirm booking` button. After success the UI shows a `status` region whose text includes `Booked`.
- **Reservations.** Fields `Reservations date` and a button `Show reservations`. A table lists the date's reservations with room, start, end, title, attendees and status (`active` or `cancelled`). Active rows have a `Cancel` button whose accessible name includes the title (for example `Cancel Weekly sync`). After cancellation the row shows `cancelled`.
- **Feedback.** Use a `status` region containing `Loading` while a request is pending and `No rooms` / `No reservations` for empty results. Show each API error in an `alert` region including the server `message`. A failed request leaves the page usable.

## Data, runtime and delivery

- Provide `setup.sh` and `start.sh` at the project root. `setup.sh` installs declared dependencies with the environment's configured package managers (offline, from the same package cache available during development) and builds the application; it is non-interactive. `start.sh` runs the built application in the foreground without network access, serving `http://$HOST:$PORT` (defaults `127.0.0.1` and `8000`) and storing every piece of mutable data under the directory `$DATA_DIR` (default `./data`, created if missing).
- Persist data in SQLite. When `$DATA_DIR` holds no database, initialize it from `fixtures/seed.json` (supplied; keep it unchanged). Data survives restarts. Deleting `$DATA_DIR` resets the application to the seed on the next start. Reads never change stored data.
- Write an English `README.md` that explains how to set up, start, reset and test the application.
- Use Python with FastAPI for the backend and TypeScript with React for the frontend. Node.js may be used to build the frontend but not to serve it.
