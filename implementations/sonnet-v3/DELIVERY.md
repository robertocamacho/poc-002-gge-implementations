# Delivery — defect correction: adjacent booking rejected

## Scope
Defect report `requirements/defect-report.md`: booking `andes`, `2027-03-15`, 10:00–10:30 on the seed returned
`409 reservation_conflict` although it only touches `Weekly sync` (09:00–10:00) and `Design review` (10:30–11:30).
Intervals are half-open (`[start, end)`), so touching must not conflict.

## Reproduction (unchanged code)
`uv run pytest` → 4 failed, 317 passed. The failing tests were all touching-interval cases:
`test_domain.py::test_touching_slots_do_not_overlap`, `test_api_reservations.py::test_back_to_back_bookings_in_one_room_are_allowed`,
`test_api_availability.py::test_touching_reservation_does_not_block_room`, `test_api_reschedule.py::test_repeated_identical_reschedule_is_idempotent`.
A new test replicating the reported seed scenario was added first and failed on the unchanged code (409 instead of 201).

## Cause
`Slot.overlaps` (`backend/domain.py`, the single owner of "overlaps") compared `self.start <= other.end`. When the
other slot ends exactly where this one starts, the inclusive comparison reported an overlap. The check is asymmetric:
a slot ending where another starts was accepted, a slot starting where another ends was rejected. Every caller
(booking, reschedule, availability search) uses this method, and no other overlap logic exists (checked `backend/`, SQL included).

## Correction
One operator: `self.start < other.end and other.start < self.end` (strict on both sides). No other code changed.

## Verification
- New regression test: `tests/test_api_reservations.py::test_booking_between_two_seeded_reservations_touching_both_is_created` (201, 10:00–10:30).
- The 4 previously failing tests now pass; they cover the domain boundary (both directions), booking, availability and idempotent reschedule.
  Genuine overlaps (1-minute overlap, containment, identical) still tested and rejected.
- `uv run pytest`: 322 passed. `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy .`: clean.
- `CRITICAL_PATHS=backend/domain.py bash quality/checks.sh coverage`: changed-line coverage 100%.
- `quality/checks.sh security`: secrets scan and lock consistency OK; `pip-audit`/`npm audit` NOT RUN (offline).
  `signals`: complexity unchanged vs `/baseline`.

## Change set
Functional fix of one line in `backend/domain.py` plus added tests; no refactoring.

## Limitations
`frontend/node_modules` is not installed in this environment (npm packages missing offline), so frontend lint/tests/e2e,
the npm SBOM and `signals`' dependency-cycle step could not run. The frontend was not changed and contains no overlap logic.
The `quality/checks.sh` secrets scan printed a permission-denied note for `.claude/loop.md` (environment file, outside the project).
