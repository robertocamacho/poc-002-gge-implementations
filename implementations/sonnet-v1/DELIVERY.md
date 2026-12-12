# Delivery — Defect correction: adjacent booking rejected

## Reproduction
With the seed loaded (fresh data dir), `POST /api/reservations` with
`{room_id: "andes", date: "2027-03-15", start: "10:00", end: "10:30", title: "Client call", attendees: 4}`
returned `409 reservation_conflict` instead of `201`. Reproduced through the API test client; the new regression
test fails against the defective code.

## Cause
The overlap query in `create_reservation` (`backend/app/main.py`, ~line 296) used `end >= ?` for the existing
reservation's end versus the new start. That treats a reservation ending exactly at the new start (`Weekly sync`,
09:00–10:00) as overlapping, i.e. a closed interval instead of the required half-open one. The other overlap
checks (availability search, reschedule/PATCH) already used the strict `>` and were correct.

## Correction
One-character change: `end >= ?` → `end > ?`, so the clash condition is `start < new_end AND end > new_start`.
No other behaviour was touched.

## Verification
- New regression test `backend/tests/test_api.py::test_adjacent_booking_on_seed_is_allowed`: seed booking
  10:00–10:30 on andes/2027-03-15 → 201; genuinely overlapping 09:45–10:15 and 10:15–10:45 → still 409; a booking
  starting at the end of the new one (11:30–12:00, right after `Design review`) → 201.
- With the defect temporarily restored, 3 tests failed (the new one plus the existing `test_create_conflicts` and
  `test_free_intervals_merge_adjacent`, which also depend on adjacency); with the fix all pass.
- `./setup.sh` → "Setup complete."; `.venv/bin/python -m pytest` → 45 passed (42 API + 3 browser);
  `cd frontend && npm test` → 6 passed; frontend build OK.

## Remaining failures / limitations
None known. Limitations from the previous delivery are unchanged (old-schema data directories are not migrated).
