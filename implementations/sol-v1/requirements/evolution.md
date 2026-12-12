# Meeting-room reservations — evolution requirements

These requirements extend the initial requirements, which remain in force except where this document replaces a rule. Existing endpoints, fields, error codes, UI names, data and runtime behavior stay compatible.

## Room-specific weekly schedules

- A room may have a weekly schedule: for each weekday (`monday` … `sunday`), zero or more opening intervals `{"start","end"}` using the existing time format. Intervals of one weekday are non-overlapping and are kept sorted by `start`; touching intervals (for example `08:00–12:00` and `12:00–14:00`) are allowed and behave as one continuous opening. A weekday with no interval is closed.
- A schedule body must contain all seven weekdays and nothing else. A missing or unknown weekday, a malformed, unordered or overlapping interval, or an interval outside `06:00`–`22:00` is rejected with `422` `invalid_request` and `field` `weekly`. The same interval rules apply to exceptions, with `field` `intervals`; a malformed exception date is `422` `invalid_request` with `field` `date`.
- A room without a configured schedule keeps the default schedule: `08:00–20:00` every day. A newly registered room has the default schedule.
- The opening-hours rule of the initial requirements now uses the room's effective opening on the reservation date: the whole reservation interval must lie within the effective opening intervals of that date (it may span touching intervals). The 4-hour maximum duration and the 15-minute granularity are unchanged.

| Request | Success |
|---|---|
| `GET /api/rooms/{room_id}/schedule` | `200 {"room_id","weekly":{"monday":[Interval…], …, "sunday":[Interval…]}}` with all seven weekdays; the default schedule is returned for rooms without a configured one |
| `PUT /api/rooms/{room_id}/schedule` body `{"weekly":{…}}` with all seven weekdays | `200` the stored schedule in the same shape |

## Calendar exceptions

- A calendar exception overrides a room's weekly schedule on one date with a list of opening intervals (same rules as one weekday). An empty list closes the room for the whole date.

| Request | Success |
|---|---|
| `GET /api/rooms/{room_id}/exceptions` | `200 {"room_id","exceptions":[{"date","intervals":[Interval…]}…]}` sorted by `date` |
| `PUT /api/rooms/{room_id}/exceptions/{date}` body `{"intervals":[…]}` | `200 {"date","intervals"}`; creates or replaces the exception |
| `DELETE /api/rooms/{room_id}/exceptions/{date}` | `204` with an empty body; the weekly schedule applies again. Unknown exception: `404` `exception_not_found` |

## Effect on existing data

A schedule or exception change must not leave an `active` reservation outside the room's effective opening hours. Such a change is rejected with `409` `opening_conflict` (`field` `null`) and nothing is stored. Cancelled reservations are ignored.

## Rescheduling

| Request | Success |
|---|---|
| `PATCH /api/reservations/{reservation_id}` body with one or more of `room_id`, `date`, `start`, `end`, `attendees` | `200 Reservation` with the new values; `id`, `title` and `status` are unchanged |

- The result must satisfy every rule a new reservation satisfies. Overlap is checked against other active reservations; the reservation never conflicts with its own previous time.
- A cancelled reservation cannot be rescheduled: `409` `reservation_cancelled` (`field` `null`).
- A rejected change leaves the reservation exactly as it was. An empty body or unknown field is `422` `invalid_request`.

## Availability and free intervals

`GET /api/availability` and `GET /api/rooms/{room_id}/free-intervals` use each room's effective opening on the requested date. A room that is not open for the whole requested interval is not available; a room closed on the date has no free intervals. Free intervals never extend beyond effective opening intervals, and touching free time is merged.

Opening intervals in schedules and exceptions lie within `06:00`–`22:00`. An availability query interval must lie within the same `06:00`–`22:00` window and satisfy the duration and granularity rules; otherwise it is rejected with `outside_opening_hours`.

## Data

`fixtures/seed.json` now also contains `schedules` (room id to weekly schedule) and `exceptions` (room id to a list of exceptions) and replaces the previous seed. A data directory created from the previous seed is not migrated; reset it to use the new seed.

## UI

- **Room schedule.** Field `Schedule room` (selection of a room) and a button `Show schedule`. A table lists each weekday with its opening intervals or `Closed`.
- **Exceptions.** Fields `Exception date`, `Exception opening` (text, for example `09:00-12:00, 14:00-18:00`, empty for closed) and a button `Save exception`. Errors appear in the `alert` region.
- **Reschedule.** Active rows in the reservations table have a `Reschedule` button whose accessible name includes the title (for example `Reschedule Weekly sync`). It reveals `New date`, `New start time` and `New end time` fields and a `Confirm reschedule` button. After success the row shows the new values and the `status` region includes `Rescheduled`.
