# Delivery: defect correction — adjacent booking rejected

## Reproduction
On a fresh seed, `POST /api/reservations` with `andes`, `2027-03-15`, `10:00`–`10:30`, title `Client call`,
4 attendees returned `409 reservation_conflict`. Seeded `andes` reservations that day: `Weekly sync`
09:00–10:00 (active), `Design review` 10:30–11:30 (active), `Retrospective` 13:00–14:00 (cancelled).
Reproduced as an automated test (`test_seed_adjacent_booking_between_existing_reservations`), which failed
before the fix with `409`.

## Cause
The overlap check in `Service._check_placement` (`app/service.py`) compared with
`end_time >= :new_start` instead of `end_time > :new_start`. That treated an existing reservation ending
exactly when the new one starts as overlapping, which contradicts the half-open interval rule
`[start, end)`. The check is shared by creation and rescheduling, so both were affected. Availability
(`app/service.py`, `end_time > ?`), free intervals and the opening-conflict check were already correct.

## Correction
One-character change in the SQL predicate: `end_time >= ?` → `end_time > ?`. The comparison is on zero-padded
`HH:MM` text, so lexicographic order equals time order. No other behavior was touched.

## Regression protection (`tests/test_reservations.py`)
- `test_seed_adjacent_booking_between_existing_reservations` — the exact scenario of the report (`201`).
- `test_booking_ending_where_another_starts` — booking ending where another starts, a booking starting where
  another ends, and a genuine 09:45–10:15 overlap still returning `409`.
- `test_reschedule_adjacent_is_not_overlap` — the same rule through `PATCH`.

With the fix temporarily reverted, 6 tests fail: the 3 new ones plus the existing `test_adjacent_is_not_overlap`,
`test_opening_hours_follow_schedule` and one more (cut off in the output I read). All pass with the fix.

## Verification (commands run and results)
- `uv run pytest -q` — 169 passed.
- `uv run ruff check .` — passed; `uv run ruff format --check .` — passed; `uv run mypy .` — no issues.
- `./setup.sh` — succeeded (offline install and frontend build).
- `cd frontend`: `npm run lint`, `npm run typecheck`, `npm run format:check` — clean; `npm test` — 31 passed;
  `npm run e2e` — 2 passed against the built app.

## Known limitations
None new. No remaining failures.
